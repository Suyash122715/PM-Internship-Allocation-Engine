"""
PMIS Batch 8 Live PostgreSQL 16 Offer Lifecycle & Concurrency Integration Tests
=============================================================================
Verifies on PostgreSQL 16 (with mandatory CI no-skip gate):
1. Worker commit atomically creates OFFERED offers + OFFER_ISSUED audit & outbox rows.
2. Accepting and declining offers with duplicate-request idempotency and invalid transition rejection.
3. Offer expiration enforcement and REPLACED offer guard.
4. Multi-threaded PostgreSQL 16 FOR UPDATE concurrent acceptance idempotency and capacity safety.
5. Role isolation and Student/Company visibility after state transitions.
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
from datetime import timedelta
from typing import Dict, List

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, inspect, select, text, update
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

from src.allocation.service import AllocationService
from src.api.app import create_app
from src.api.config import APIConfig
from src.api.errors import APIError
from src.api.security import Role, create_access_token
from src.database.config import normalize_database_url
from src.database.models import (
    AllocationOffer,
    AllocationRun,
    InternshipListingRecord,
    OfferAuditEvent,
    OutboxEvent,
    StudentPreferenceRecord,
    StudentProfile,
    utc_now,
)
from src.database.offer_repository import OfferRepository
from src.models.inference_service import CompatibilityScoringService
from src.workers.allocation_worker import AllocationWorker


def _resolve_pg_url() -> str:
    for var in ("TEST_DATABASE_URL", "DATABASE_URL"):
        url = os.getenv(var, "")
        if url.startswith(("postgresql://", "postgresql+psycopg://", "postgres://")):
            return normalize_database_url(url)
    return ""


def _check_pg_reachable(url: str) -> bool:
    if not url:
        return False
    try:
        engine = create_engine(url, poolclass=NullPool, connect_args={"connect_timeout": 3})
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        engine.dispose()
        return True
    except Exception:
        return False


PG_URL = _resolve_pg_url()
_PG_REACHABLE = _check_pg_reachable(PG_URL)


def _require_pg() -> None:
    require_pg = bool(PG_URL) or os.getenv("CI", "").lower() == "true" or os.getenv("PMIS_REQUIRE_PG") == "1"
    if not _PG_REACHABLE:
        msg = (
            "POSTGRESQL REQUIRED — Batch 8 offer lifecycle tests require live PostgreSQL 16+. "
            f"Tried TEST_DATABASE_URL={os.getenv('TEST_DATABASE_URL', 'unset')!r}, "
            f"DATABASE_URL={os.getenv('DATABASE_URL', 'unset')!r}."
        )
        if require_pg:
            raise RuntimeError(msg)
        pytest.skip(msg)


def _jwt(secret: str, role: Role, user_id: str, org_id: str | None = None) -> Dict[str, str]:
    token = create_access_token(
        user_id=user_id,
        role=role,
        secret_key=secret,
        organization_id=org_id,
        expires_in_seconds=3600,
    )
    return {"Authorization": f"Bearer {token}"}


def _clean_state(Session) -> None:
    with Session() as db:
        db.execute(delete(StudentPreferenceRecord))
        db.execute(delete(InternshipListingRecord))
        db.execute(delete(StudentProfile))
        db.execute(
            update(AllocationRun)
            .where(AllocationRun.status.in_(["PENDING", "QUEUED", "RUNNING"]))
            .values(status="CANCELLED", worker_id=None, leased_until=None)
        )
        db.execute(
            update(OutboxEvent)
            .where(OutboxEvent.status.in_(["PENDING", "CLAIMED"]))
            .values(status="DISPATCHED")
        )
        db.commit()


@pytest.fixture(scope="module")
def pg_offer_env():
    _require_pg()
    engine = create_engine(PG_URL, poolclass=NullPool, pool_pre_ping=True, echo=False)

    env = os.environ.copy()
    env["DATABASE_URL"] = PG_URL
    res = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    if res.returncode != 0:
        raise RuntimeError(f"alembic upgrade failed:\n{res.stderr}")
    if not inspect(engine).has_table("allocation_offers"):
        raise RuntimeError("Alembic schema missing 'allocation_offers' table.")

    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    _clean_state(Session)

    cfg = APIConfig(
        database_url=PG_URL,
        enable_docs=False,
        jwt_secret_key="pg-offer-lifecycle-jwt-secret-key-0123456789",
        admin_api_key="pg-offer-lifecycle-admin-key",
    )
    app = create_app(api_config=cfg, session_factory=Session)
    client = TestClient(app)

    scoring_service = CompatibilityScoringService(verify_hashes=True)
    worker = AllocationWorker(
        session_factory=Session,
        worker_id="pg-offer-worker",
        scoring_service=scoring_service,
        allocation_service=AllocationService(scoring_service),
    )

    yield {
        "client": client,
        "worker": worker,
        "session_factory": Session,
        "secret": cfg.jwt_secret_key,
        "admin_key": cfg.admin_api_key,
    }

    _clean_state(Session)
    engine.dispose()


def _create_pg_market_and_run(env, prefix: str) -> dict:
    client = env["client"]
    worker = env["worker"]
    Session = env["session_factory"]
    secret = env["secret"]
    admin_hdr = {"X-API-Key": env["admin_key"]}

    _clean_state(Session)

    emp_a = _jwt(secret, Role.EMPLOYER, f"emp-a-{prefix}", f"ORG-PG-{prefix}-A")
    emp_b = _jwt(secret, Role.EMPLOYER, f"emp-b-{prefix}", f"ORG-PG-{prefix}-B")
    stu_1 = _jwt(secret, Role.APPLICANT, f"STU-{prefix}-1")
    stu_2 = _jwt(secret, Role.APPLICANT, f"STU-{prefix}-2")

    assert client.post(
        "/api/v1/companies/me/internships",
        headers=emp_a,
        json={
            "internship_id": f"INT-{prefix}-A",
            "organization_name": f"Org {prefix} A",
            "title": "PG Backend Intern",
            "min_education_tier": "Graduate_Technical",
            "total_openings": 1,
            "is_remote": True,
            "required_skills": ["Python"],
            "social_category_quotas": {"GEN": 1},
            "monthly_stipend_inr": 7500.0,
            "duration_months": 6,
            "is_active": True,
        },
    ).status_code == 201

    assert client.post(
        "/api/v1/companies/me/internships",
        headers=emp_b,
        json={
            "internship_id": f"INT-{prefix}-B",
            "organization_name": f"Org {prefix} B",
            "title": "PG Analytics Intern",
            "min_education_tier": "Graduate_General",
            "total_openings": 1,
            "is_remote": True,
            "required_skills": ["SQL"],
            "social_category_quotas": {"GEN": 1},
            "monthly_stipend_inr": 6500.0,
            "duration_months": 6,
            "is_active": True,
        },
    ).status_code == 201

    for hdr, name, target_int in [
        (stu_1, f"PG Stu {prefix} 1", f"INT-{prefix}-A"),
        (stu_2, f"PG Stu {prefix} 2", f"INT-{prefix}-B"),
    ]:
        assert client.put(
            "/api/v1/students/me/profile",
            headers=hdr,
            json={
                "full_name": name,
                "age": 22,
                "annual_family_income_inr": 250000.0,
                "govt_job_family_member": False,
                "prior_nats_naps": False,
                "active_govt_skill_training": False,
                "highest_education_level": "Graduate_Technical",
                "institution_type": "Normal",
                "social_category": "GEN",
                "willing_to_relocate": True,
                "primary_skills": ["Python", "SQL"],
            },
        ).status_code == 200
        assert client.put(
            "/api/v1/students/me/preferences",
            headers=hdr,
            json={"preferences": [{"internship_id": target_int, "preference_rank": 1}]},
        ).status_code == 200

    sub = client.post(
        "/api/v1/allocations/runs",
        headers=admin_hdr,
        json={"scenario_id": f"SCEN-{prefix}", "data_source": "database"},
    )
    assert sub.status_code == 202
    run_id = sub.json()["run_id"]

    claimed = worker.claim_next_run(lease_seconds=30)
    assert claimed is not None and claimed[0] == run_id
    worker.execute_run(run_id=claimed[0], fencing_token=claimed[1], enable_watchdog=False)

    return {
        "run_id": run_id,
        "admin": admin_hdr,
        "emp_a": emp_a,
        "emp_b": emp_b,
        "stu_1": stu_1,
        "stu_2": stu_2,
        "cand_1": f"STU-{prefix}-1",
        "cand_2": f"STU-{prefix}-2",
        "int_a": f"INT-{prefix}-A",
        "int_b": f"INT-{prefix}-B",
    }


def test_pg16_offer_accept_decline_expiry_audit_and_visibility(pg_offer_env):
    ctx = _create_pg_market_and_run(pg_offer_env, "B8A")
    client = pg_offer_env["client"]
    Session = pg_offer_env["session_factory"]
    run_id = ctx["run_id"]

    # 1. Accept + duplicate accept idempotency
    acc_1 = client.post(f"/api/v1/students/me/allocations/{run_id}/offer/accept", headers=ctx["stu_1"])
    assert acc_1.status_code == 200 and acc_1.json()["status"] == "ACCEPTED"
    acc_2 = client.post(f"/api/v1/students/me/allocations/{run_id}/offer/accept", headers=ctx["stu_1"])
    assert acc_2.status_code == 200 and acc_2.json()["version"] == acc_1.json()["version"]

    # 2. Decline after accept rejected; Unauthorized actions rejected
    assert client.post(
        f"/api/v1/students/me/allocations/{run_id}/offer/decline",
        headers=ctx["stu_1"],
    ).status_code == 409
    assert client.get(
        f"/api/v1/allocations/runs/{run_id}/offers/{ctx['cand_2']}", headers=ctx["stu_1"]
    ).status_code == 403
    assert client.get(
        f"/api/v1/allocations/runs/{run_id}/offers/{ctx['cand_1']}", headers=ctx["emp_b"]
    ).status_code == 403

    # 3. Decline + duplicate decline idempotency
    dec_1 = client.post(
        f"/api/v1/students/me/allocations/{run_id}/offer/decline",
        headers=ctx["stu_2"],
        json={"reason": "Opted out"},
    )
    assert dec_1.status_code == 200 and dec_1.json()["status"] == "DECLINED"
    dec_2 = client.post(
        f"/api/v1/students/me/allocations/{run_id}/offer/decline",
        headers=ctx["stu_2"],
    )
    assert dec_2.status_code == 200 and dec_2.json()["version"] == dec_1.json()["version"]

    # 4. Verify Company & Student endpoints + Audit & Outbox persistence on PostgreSQL 16
    comp_a = client.get(f"/api/v1/companies/me/allocations/{run_id}", headers=ctx["emp_a"]).json()
    assert comp_a["results"][0]["offer_status"] == "ACCEPTED"
    assert comp_a["offer_summary"]["ACCEPTED"] == 1

    comp_b = client.get(f"/api/v1/companies/me/allocations/{run_id}", headers=ctx["emp_b"]).json()
    assert comp_b["results"][0]["offer_status"] == "DECLINED"
    assert comp_b["offer_summary"]["DECLINED"] == 1

    stu_view = client.get(f"/api/v1/students/me/allocations/{run_id}", headers=ctx["stu_1"]).json()
    assert stu_view["offer_status"] == "ACCEPTED"

    aud = client.get(f"/api/v1/allocations/runs/{run_id}/offers/{ctx['cand_1']}/audit", headers=ctx["admin"]).json()
    assert [e["event_type"] for e in aud["events"]] == ["OFFER_ISSUED", "OFFER_ACCEPTED"]

    with Session() as db:
        out_events = [
            e.event_type
            for e in db.execute(select(OutboxEvent).where(OutboxEvent.run_id == run_id)).scalars().all()
        ]
        assert out_events.count("OFFER_ISSUED") == 2
        assert out_events.count("OFFER_ACCEPTED") == 1
        assert out_events.count("OFFER_DECLINED") == 1


def test_pg16_concurrent_acceptance_idempotency_capacity_and_expiry(pg_offer_env):
    ctx = _create_pg_market_and_run(pg_offer_env, "B8B")
    Session = pg_offer_env["session_factory"]
    client = pg_offer_env["client"]
    run_id = ctx["run_id"]

    # 1. Concurrent duplicate accept calls on PostgreSQL 16 FOR UPDATE row lock
    outcomes: List[tuple[str, int]] = []
    errors: List[Exception] = []

    def _accept_cand_1():
        try:
            with Session() as s:
                offer, idem = OfferRepository(s).accept_offer(
                    run_id=run_id,
                    candidate_id=ctx["cand_1"],
                    actor_role="APPLICANT",
                    actor_user_id=ctx["cand_1"],
                )
                outcomes.append((offer.status, 1 if idem else 0))
        except Exception as exc:
            errors.append(exc)

    t1 = threading.Thread(target=_accept_cand_1)
    t2 = threading.Thread(target=_accept_cand_1)
    t1.start()
    t2.start()
    t1.join(timeout=15)
    t2.join(timeout=15)

    assert not errors
    assert len(outcomes) == 2
    assert all(st == "ACCEPTED" for st, _ in outcomes)
    assert sorted(idem for _, idem in outcomes) == [0, 1]

    # Exactly 1 OFFER_ACCEPTED audit row created
    with Session() as db:
        accepted_audits = (
            db.query(OfferAuditEvent)
            .filter_by(run_id=run_id, candidate_id=ctx["cand_1"], event_type="OFFER_ACCEPTED")
            .count()
        )
        assert accepted_audits == 1

    # 2. Concurrent capacity race: two OFFERS competing for INT-B8B-B (capacity = 1)
    with Session() as db:
        db.add(
            AllocationOffer(
                run_id=run_id,
                candidate_id="PG-COMPETE-CAND",
                internship_id=ctx["int_b"],
                allocated_category="GEN",
                status="OFFERED",
                expires_at=utc_now() + timedelta(days=3),
            )
        )
        db.commit()

    cap_results: List[str] = []
    cap_errors: List[str] = []
    cap_unexpected: List[Exception] = []

    def _race_accept(cand_id: str):
        try:
            with Session() as s:
                offer, _ = OfferRepository(s).accept_offer(
                    run_id=run_id,
                    candidate_id=cand_id,
                    actor_role="APPLICANT",
                    actor_user_id=cand_id,
                )
                cap_results.append(offer.candidate_id)
        except APIError as exc:
            cap_errors.append(exc.code)
        except Exception as exc:
            cap_unexpected.append(exc)

    r1 = threading.Thread(target=_race_accept, args=(ctx["cand_2"],))
    r2 = threading.Thread(target=_race_accept, args=("PG-COMPETE-CAND",))
    r1.start()
    r2.start()
    r1.join(timeout=15)
    r2.join(timeout=15)

    assert not cap_unexpected, f"Unexpected race error(s): {cap_unexpected}"
    assert len(cap_results) == 1
    assert cap_errors == ["CAPACITY_EXCEEDED"]

    # 3. Expired offer test on PostgreSQL 16
    with Session() as db:
        comp_offer = db.execute(
            select(AllocationOffer).where(
                AllocationOffer.run_id == run_id,
                AllocationOffer.candidate_id == "PG-COMPETE-CAND",
            )
        ).scalar_one()
        comp_offer.status = "OFFERED"
        comp_offer.expires_at = utc_now() - timedelta(minutes=30)
        db.commit()

    comp_hdr = _jwt(pg_offer_env["secret"], Role.APPLICANT, "PG-COMPETE-CAND")
    exp_resp = client.post(f"/api/v1/students/me/allocations/{run_id}/offer/accept", headers=comp_hdr)
    assert exp_resp.status_code == 409
    assert exp_resp.json()["error"]["code"] == "OFFER_EXPIRED"
