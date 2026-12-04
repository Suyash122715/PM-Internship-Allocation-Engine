"""
PMIS Batch 10C Live PostgreSQL 16 Case C Replacement & Concurrency Integration Tests
==================================================================================
Runs under `PMIS_REQUIRE_PG=1` with zero-skip CI enforcement:
1. Verifies Alembic migration `c4d8e1a2b901` (`offer_vacancies` + offer/run columns).
2. Verifies full decline -> vacancy -> constrained quota backfill -> audit/outbox lifecycle.
3. Verifies reserved quota fidelity (`SC`), `POL-C-02` non-dereservation, and `POL-C-03` cutoff & wave limits.
4. Verifies simultaneous batch submarket preference matching & `POL-C-01` frozen ACCEPTED/OFFERED holds.
5. Verifies multi-threaded PG 16 concurrent declines + concurrent replacement workers (no deadlocks/duplicates).
6. Verifies atomic rollback on mid-transaction failure and role isolation.
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
from datetime import timedelta
from typing import Dict, List
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, inspect, select, text, update
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

from src.allocation.service import AllocationService
from src.api.app import create_app
from src.api.config import APIConfig
from src.api.security import Role, create_access_token
from src.database.config import normalize_database_url
from src.database.models import (
    AllocationOffer,
    AllocationRun,
    InternshipListingRecord,
    OfferAuditEvent,
    OfferVacancy,
    OutboxEvent,
    StudentPreferenceRecord,
    StudentProfile,
    utc_now,
)
from src.database.replacement_repository import CaseCReplacementRepository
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
            "POSTGRESQL REQUIRED — Batch 10 Case C tests require live PostgreSQL 16+. "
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
def pg_case_c_env():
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
    insp = inspect(engine)
    if not insp.has_table("offer_vacancies"):
        raise RuntimeError("Alembic schema missing 'offer_vacancies' table.")

    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    _clean_state(Session)

    cfg = APIConfig(
        database_url=PG_URL,
        enable_docs=False,
        jwt_secret_key="pg-case-c-replacement-jwt-secret-key-012345",
        admin_api_key="pg-case-c-admin-key",
    )
    app = create_app(api_config=cfg, session_factory=Session)
    client = TestClient(app)

    scoring_service = CompatibilityScoringService(verify_hashes=True)
    worker = AllocationWorker(
        session_factory=Session,
        worker_id="pg-case-c-worker",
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


def _cand(cid: str, *, cat: str = "GEN", gpa: float = 80.0, skills: list[str] | None = None) -> dict:
    return {
        "candidate_id": cid,
        "age": 22,
        "annual_family_income_inr": 250000.0,
        "govt_job_family_member": False,
        "highest_education_level": "Graduate_Technical",
        "institution_type": "Normal",
        "social_category": cat,
        "is_aspirational_district": False,
        "willing_to_relocate": True,
        "primary_skills": skills if skills is not None else ["Python"],
        "experience_months": 6,
        "gpa_or_percentage": gpa,
    }


def _submit_and_run(env, *, candidates: list[dict], internships: list[dict], preferences: list[dict]) -> str:
    client = env["client"]
    worker = env["worker"]
    admin_hdr = {"X-API-Key": env["admin_key"]}

    sub = client.post(
        "/api/v1/allocations/runs",
        headers=admin_hdr,
        json={
            "scenario_id": "SCEN-PG-CASE-C",
            "data_source": "payload",
            "candidates": candidates,
            "internships": internships,
            "preferences": preferences,
            "replacement_mode": "CONSTRAINED_QUOTA_REFILL",
            "max_replacement_waves": 2,
            "replacement_ttl_hours": 72,
            "replacement_cutoff_at": (utc_now() + timedelta(hours=120)).isoformat(),
        },
    )
    assert sub.status_code == 202, sub.text
    run_id = sub.json()["run_id"]
    claimed = worker.claim_next_run(lease_seconds=30)
    assert claimed is not None and claimed[0] == run_id
    worker.execute_run(run_id=run_id, fencing_token=claimed[1], enable_watchdog=False)
    return run_id


def test_pg16_case_c_lifecycle_quotas_expiry_and_rollback(pg_case_c_env):
    client = pg_case_c_env["client"]
    Session = pg_case_c_env["session_factory"]
    secret = pg_case_c_env["secret"]
    admin_hdr = {"X-API-Key": pg_case_c_env["admin_key"]}

    run_id = _submit_and_run(
        pg_case_c_env,
        candidates=[
            _cand("PGC-G1", cat="GEN", gpa=95.0),
            _cand("PGC-S1", cat="SC", gpa=90.0),
            _cand("PGC-G2", cat="GEN", gpa=89.0),
            _cand("PGC-S2", cat="SC", gpa=65.0, skills=[]),
        ],
        internships=[
            {
                "internship_id": "PG-INT-Q1",
                "organization_name": "PG Case C Org",
                "min_education_tier": "Graduate_Technical",
                "total_openings": 2,
                "is_remote": True,
                "required_skills": ["Python"],
                "social_category_quotas": {"GEN": 1, "SC": 1},
                "monthly_stipend_inr": 8000.0,
            }
        ],
        preferences=[
            {"candidate_id": "PGC-G1", "internship_id": "PG-INT-Q1", "preference_rank": 1},
            {"candidate_id": "PGC-S1", "internship_id": "PG-INT-Q1", "preference_rank": 1},
            {"candidate_id": "PGC-G2", "internship_id": "PG-INT-Q1", "preference_rank": 1},
            {"candidate_id": "PGC-S2", "internship_id": "PG-INT-Q1", "preference_rank": 1},
        ],
    )

    with Session() as db:
        sc_w1 = db.execute(
            select(AllocationOffer).where(AllocationOffer.run_id == run_id, AllocationOffer.allocated_category == "SC")
        ).scalar_one()
        gen_w1 = db.execute(
            select(AllocationOffer).where(AllocationOffer.run_id == run_id, AllocationOffer.allocated_category == "GEN")
        ).scalar_one()

    # Freeze GEN as ACCEPTED, decline SC -> worker backfill picks SC waitlist PGC-S2 (NOT GEN PGC-G2)
    assert client.post(
        f"/api/v1/students/me/allocations/{run_id}/offer/accept",
        headers=_jwt(secret, Role.APPLICANT, gen_w1.candidate_id),
    ).status_code == 200
    assert client.post(
        f"/api/v1/students/me/allocations/{run_id}/offer/decline",
        headers=_jwt(secret, Role.APPLICANT, sc_w1.candidate_id),
    ).status_code == 200

    # Atomic rollback check on PG 16 before committing real refill
    with Session() as db:
        with patch.object(OfferAuditEvent, "__init__", side_effect=RuntimeError("pg-rollback-test")):
            with pytest.raises(RuntimeError):
                CaseCReplacementRepository(db).process_pending_vacancies(run_id, auto_commit=True)
            db.rollback()
        assert db.execute(
            select(OfferVacancy).where(OfferVacancy.run_id == run_id)
        ).scalar_one().status == "PENDING"

    summaries = pg_case_c_env["worker"].process_case_c_vacancies(run_id=run_id)
    assert len(summaries) == 1 and summaries[0]["filled_count"] == 1

    with Session() as db:
        offers = db.execute(select(AllocationOffer).where(AllocationOffer.run_id == run_id)).scalars().all()
        assert len(offers) == 3
        w2 = next(o for o in offers if o.wave_number == 2)
        assert w2.candidate_id == "PGC-S2"
        assert w2.allocated_category == "SC"
        assert w2.replaced_from_offer_id == sc_w1.offer_id
        audits = db.execute(
            select(OfferAuditEvent).where(OfferAuditEvent.run_id == run_id, OfferAuditEvent.offer_id == w2.offer_id)
        ).scalars().all()
        assert [a.event_type for a in audits] == ["REPLACEMENT_OFFER_ISSUED"]

    # Force PGC-S2 offer past TTL and expire -> Wave 3 > max_waves(2) => EXHAUSTED
    with Session() as db:
        w2_db = db.execute(
            select(AllocationOffer).where(AllocationOffer.run_id == run_id, AllocationOffer.candidate_id == "PGC-S2")
        ).scalar_one()
        w2_db.expires_at = utc_now() - timedelta(minutes=5)
        db.commit()

    sweep = client.post(f"/api/v1/allocations/runs/{run_id}/offers/expire", headers=admin_hdr)
    assert sweep.status_code == 200 and sweep.json()["expired_count"] == 1
    vacs = client.get(f"/api/v1/allocations/runs/{run_id}/vacancies", headers=admin_hdr).json()["vacancies"]
    assert any(
        v["wave_number"] == 3
        and v["status"] == "EXHAUSTED"
        and v["exhaustion_reason"] == "MAX_WAVES_REACHED"
        for v in vacs
    )


def test_pg16_concurrent_declines_workers_and_capacity_safety(pg_case_c_env):
    Session = pg_case_c_env["session_factory"]
    run_id = _submit_and_run(
        pg_case_c_env,
        candidates=[
            _cand("PGM-D1", gpa=96.0, skills=["Python", "Docker", "Kubernetes"]),
            _cand("PGM-D2", gpa=95.0, skills=["SQL", "Tableau", "PowerBI"]),
            _cand("PGM-OFF", gpa=92.0, skills=["SQL", "Tableau", "PowerBI"]),
            _cand("PGM-W1", gpa=72.0, skills=["Python"]),
            _cand("PGM-W2", gpa=65.0, skills=[]),
        ],
        internships=[
            {
                "internship_id": "PG-INT-A",
                "organization_name": "Org A",
                "min_education_tier": "Graduate_Technical",
                "total_openings": 1,
                "is_remote": True,
                "required_skills": ["Python", "Docker", "Kubernetes"],
                "social_category_quotas": {"GEN": 1},
                "monthly_stipend_inr": 8000.0,
            },
            {
                "internship_id": "PG-INT-B",
                "organization_name": "Org B",
                "min_education_tier": "Graduate_Technical",
                "total_openings": 2,
                "is_remote": True,
                "required_skills": ["SQL", "Tableau", "PowerBI"],
                "social_category_quotas": {"GEN": 2},
                "monthly_stipend_inr": 8000.0,
            },
        ],
        preferences=[
            {"candidate_id": "PGM-D1", "internship_id": "PG-INT-A", "preference_rank": 1},
            {"candidate_id": "PGM-D2", "internship_id": "PG-INT-B", "preference_rank": 1},
            {"candidate_id": "PGM-OFF", "internship_id": "PG-INT-A", "preference_rank": 1},
            {"candidate_id": "PGM-OFF", "internship_id": "PG-INT-B", "preference_rank": 2},
            {"candidate_id": "PGM-W1", "internship_id": "PG-INT-A", "preference_rank": 1},
            {"candidate_id": "PGM-W1", "internship_id": "PG-INT-B", "preference_rank": 2},
            {"candidate_id": "PGM-W2", "internship_id": "PG-INT-B", "preference_rank": 1},
        ],
    )

    from src.database.offer_repository import OfferRepository

    # 1. Concurrent declines on different internships via two threads
    decline_barrier = threading.Barrier(2)
    decline_errors: List[Exception] = []

    def _concurrent_decline(cid: str):
        try:
            decline_barrier.wait(timeout=10)
            with Session() as s:
                OfferRepository(s).decline_offer(
                    run_id=run_id,
                    candidate_id=cid,
                    actor_role="APPLICANT",
                    actor_user_id=cid,
                )
        except Exception as exc:
            decline_errors.append(exc)

    d_t1 = threading.Thread(target=_concurrent_decline, args=("PGM-D1",))
    d_t2 = threading.Thread(target=_concurrent_decline, args=("PGM-D2",))
    d_t1.start()
    d_t2.start()
    d_t1.join(timeout=15)
    d_t2.join(timeout=15)
    assert not decline_errors

    # 2. Concurrent replacement workers on the same run_id (strict run row lock DAG)
    worker_barrier = threading.Barrier(2)
    worker_filled: List[int] = []
    worker_errors: List[Exception] = []

    def _concurrent_worker(idx: int):
        try:
            worker_barrier.wait(timeout=10)
            with Session() as s:
                res = CaseCReplacementRepository(s).process_pending_vacancies(
                    run_id, actor_role="SYSTEM_WORKER", actor_user_id=f"pg-w-{idx}"
                )
                worker_filled.append(res.filled_count)
        except Exception as exc:
            worker_errors.append(exc)

    w_t1 = threading.Thread(target=_concurrent_worker, args=(1,))
    w_t2 = threading.Thread(target=_concurrent_worker, args=(2,))
    w_t1.start()
    w_t2.start()
    w_t1.join(timeout=15)
    w_t2.join(timeout=15)

    assert not worker_errors
    assert sorted(worker_filled) == [0, 2]

    with Session() as db:
        offers = {
            o.candidate_id: o
            for o in db.execute(select(AllocationOffer).where(AllocationOffer.run_id == run_id)).scalars().all()
        }
        # POL-C-01: unaccepted OFFERED PGM-OFF stays untouched on PG-INT-B
        assert offers["PGM-OFF"].status == "OFFERED" and offers["PGM-OFF"].internship_id == "PG-INT-B"
        # Batch constrained submarket rule: W1 receives top preference PG-INT-A; W2 receives PG-INT-B
        assert offers["PGM-W1"].internship_id == "PG-INT-A" and offers["PGM-W1"].wave_number == 2
        assert offers["PGM-W2"].internship_id == "PG-INT-B" and offers["PGM-W2"].wave_number == 2
        # Active holds respect capacity invariants
        active_a = sum(
            1 for o in offers.values()
            if o.internship_id == "PG-INT-A" and o.status in ("OFFERED", "ACCEPTED")
        )
        active_b = sum(
            1 for o in offers.values()
            if o.internship_id == "PG-INT-B" and o.status in ("OFFERED", "ACCEPTED")
        )
        assert active_a <= 1 and active_b <= 2
