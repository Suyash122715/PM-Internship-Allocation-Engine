"""
PMIS Batch 8 Offer Lifecycle Unit & API Integration Tests (SQLite / In-Memory)
==============================================================================
Verifies offer state transitions (OFFERED -> ACCEPTED | DECLINED | EXPIRED | REPLACED),
idempotency, capacity protection, unauthorized access rejection, audit/outbox trails,
and student/company endpoint visibility.
"""

from __future__ import annotations

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.allocation.service import AllocationService
from src.api.app import create_app
from src.api.config import APIConfig
from src.api.security import Role, create_access_token
from src.database.models import (
    AllocationOffer,
    Base,
    OutboxEvent,
    utc_now,
)
from src.models.inference_service import CompatibilityScoringService
from src.workers.allocation_worker import AllocationWorker


@pytest.fixture
def offer_env():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    cfg = APIConfig(
        database_url="sqlite:///:memory:",
        enable_docs=False,
        jwt_secret_key="batch8-offer-test-secret-key-0123456789",
        admin_api_key="batch8-offer-admin-key",
    )
    app = create_app(api_config=cfg, session_factory=Session)
    client = TestClient(app)

    scoring_service = CompatibilityScoringService(verify_hashes=True)
    worker = AllocationWorker(
        session_factory=Session,
        worker_id="batch8-unit-worker",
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

    Base.metadata.drop_all(engine)
    engine.dispose()


def _jwt(secret: str, role: Role, user_id: str, org_id: str | None = None) -> dict[str, str]:
    token = create_access_token(
        user_id=user_id,
        role=role,
        secret_key=secret,
        organization_id=org_id,
        expires_in_seconds=3600,
    )
    return {"Authorization": f"Bearer {token}"}


def _seed_completed_two_student_run(env) -> dict:
    client = env["client"]
    worker = env["worker"]
    secret = env["secret"]
    admin_hdr = {"X-API-Key": env["admin_key"]}

    emp_a = _jwt(secret, Role.EMPLOYER, "emp-a", "ORG-OFR-A")
    emp_b = _jwt(secret, Role.EMPLOYER, "emp-b", "ORG-OFR-B")
    stu_1 = _jwt(secret, Role.APPLICANT, "OFR-STU-1")
    stu_2 = _jwt(secret, Role.APPLICANT, "OFR-STU-2")

    assert client.post(
        "/api/v1/companies/me/internships",
        headers=emp_a,
        json={
            "internship_id": "INT-OFR-A1",
            "organization_name": "Alpha Offer Org",
            "title": "Software Intern",
            "min_education_tier": "Graduate_Technical",
            "total_openings": 1,
            "is_remote": True,
            "required_skills": ["Python"],
            "social_category_quotas": {"GEN": 1},
            "monthly_stipend_inr": 7000.0,
            "duration_months": 6,
            "is_active": True,
        },
    ).status_code == 201

    assert client.post(
        "/api/v1/companies/me/internships",
        headers=emp_b,
        json={
            "internship_id": "INT-OFR-B1",
            "organization_name": "Beta Offer Org",
            "title": "Data Intern",
            "min_education_tier": "Graduate_General",
            "total_openings": 1,
            "is_remote": True,
            "required_skills": ["SQL"],
            "social_category_quotas": {"GEN": 1},
            "monthly_stipend_inr": 6000.0,
            "duration_months": 6,
            "is_active": True,
        },
    ).status_code == 201

    for hdr, name, int_id in [
        (stu_1, "Student One", "INT-OFR-A1"),
        (stu_2, "Student Two", "INT-OFR-B1"),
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
            json={"preferences": [{"internship_id": int_id, "preference_rank": 1}]},
        ).status_code == 200

    sub = client.post(
        "/api/v1/allocations/runs",
        headers=admin_hdr,
        json={"scenario_id": "SCEN-OFFER-TEST", "data_source": "database"},
    )
    assert sub.status_code == 202
    run_id = sub.json()["run_id"]

    claim = worker.claim_next_run(lease_seconds=30)
    assert claim is not None
    worker.execute_run(run_id=claim[0], fencing_token=claim[1], enable_watchdog=False)
    return {
        "run_id": run_id,
        "admin": admin_hdr,
        "emp_a": emp_a,
        "emp_b": emp_b,
        "stu_1": stu_1,
        "stu_2": stu_2,
    }


def test_accept_decline_idempotency_audit_and_portal_visibility(offer_env):
    ctx = _seed_completed_two_student_run(offer_env)
    client = offer_env["client"]
    Session = offer_env["session_factory"]
    run_id = ctx["run_id"]

    # Initial state is OFFERED with expires_at and OFFER_ISSUED audit + outbox
    o1 = client.get(f"/api/v1/students/me/allocations/{run_id}/offer", headers=ctx["stu_1"])
    assert o1.status_code == 200
    assert o1.json()["status"] == "OFFERED"
    assert o1.json()["expires_at"] is not None

    # Accept offer & verify idempotency
    a1 = client.post(f"/api/v1/students/me/allocations/{run_id}/offer/accept", headers=ctx["stu_1"])
    assert a1.status_code == 200
    assert a1.json()["status"] == "ACCEPTED"
    assert a1.json()["version"] == 2
    assert a1.json()["decided_at"] is not None

    a1_dup = client.post(f"/api/v1/students/me/allocations/{run_id}/offer/accept", headers=ctx["stu_1"])
    assert a1_dup.status_code == 200
    assert a1_dup.json()["status"] == "ACCEPTED"
    assert a1_dup.json()["version"] == 2

    # Accepted offer cannot be declined
    bad_decline = client.post(
        f"/api/v1/students/me/allocations/{run_id}/offer/decline",
        headers=ctx["stu_1"],
        json={"reason": "Changed mind"},
    )
    assert bad_decline.status_code == 409
    assert bad_decline.json()["error"]["code"] == "OFFER_ALREADY_ACCEPTED"

    # Student 2 declines with reason & duplicate decline is idempotent
    d1 = client.post(
        f"/api/v1/students/me/allocations/{run_id}/offer/decline",
        headers=ctx["stu_2"],
        json={"reason": "Accepted academic program"},
    )
    assert d1.status_code == 200
    assert d1.json()["status"] == "DECLINED"
    assert d1.json()["decision_reason"] == "Accepted academic program"
    assert d1.json()["version"] == 2

    d1_dup = client.post(
        f"/api/v1/students/me/allocations/{run_id}/offer/decline",
        headers=ctx["stu_2"],
        json={"reason": "Duplicate"},
    )
    assert d1_dup.status_code == 200
    assert d1_dup.json()["version"] == 2

    # Declined offer cannot be accepted
    bad_accept = client.post(f"/api/v1/students/me/allocations/{run_id}/offer/accept", headers=ctx["stu_2"])
    assert bad_accept.status_code == 409
    assert bad_accept.json()["error"]["code"] == "OFFER_ALREADY_DECLINED"

    # Audit trail & outbox reflect exactly 1 transition each (no duplicates)
    aud1 = client.get(f"/api/v1/allocations/runs/{run_id}/offers/OFR-STU-1/audit", headers=ctx["stu_1"])
    assert aud1.status_code == 200
    assert [e["event_type"] for e in aud1.json()["events"]] == ["OFFER_ISSUED", "OFFER_ACCEPTED"]

    with Session() as db:
        outbox_types = [
            e.event_type
            for e in db.execute(select(OutboxEvent).where(OutboxEvent.run_id == run_id)).scalars().all()
        ]
        assert outbox_types.count("OFFER_ACCEPTED") == 1
        assert outbox_types.count("OFFER_DECLINED") == 1

    # Student and Company endpoints reflect updated offer states
    stu_view = client.get(f"/api/v1/students/me/allocations/{run_id}", headers=ctx["stu_1"]).json()
    assert stu_view["offer_status"] == "ACCEPTED"

    comp_a_view = client.get(f"/api/v1/companies/me/allocations/{run_id}", headers=ctx["emp_a"]).json()
    assert comp_a_view["results"][0]["offer_status"] == "ACCEPTED"
    assert comp_a_view["offer_summary"]["ACCEPTED"] == 1

    comp_b_view = client.get(f"/api/v1/companies/me/allocations/{run_id}", headers=ctx["emp_b"]).json()
    assert comp_b_view["results"][0]["offer_status"] == "DECLINED"
    assert comp_b_view["offer_summary"]["DECLINED"] == 1

    # Unauthorized cross-student & cross-employer & non-applicant decisions rejected with 403
    assert client.get(
        f"/api/v1/allocations/runs/{run_id}/offers/OFR-STU-2", headers=ctx["stu_1"]
    ).status_code == 403
    assert client.get(
        f"/api/v1/allocations/runs/{run_id}/offers/OFR-STU-1/audit", headers=ctx["stu_2"]
    ).status_code == 403
    assert client.get(
        f"/api/v1/allocations/runs/{run_id}/offers/OFR-STU-1", headers=ctx["emp_b"]
    ).status_code == 403
    assert client.post(
        f"/api/v1/students/me/allocations/{run_id}/offer/accept", headers=ctx["emp_a"]
    ).status_code == 403


def test_expired_superseded_and_capacity_guard(offer_env):
    ctx = _seed_completed_two_student_run(offer_env)
    client = offer_env["client"]
    Session = offer_env["session_factory"]
    run_id = ctx["run_id"]

    # Force OFR-STU-1 past deadline and verify rejection + audit event + admin sweep for OFR-STU-2
    past = utc_now() - timedelta(hours=2)
    with Session() as db:
        o1 = db.execute(
            select(AllocationOffer).where(AllocationOffer.run_id == run_id, AllocationOffer.candidate_id == "OFR-STU-1")
        ).scalar_one()
        o2 = db.execute(
            select(AllocationOffer).where(AllocationOffer.run_id == run_id, AllocationOffer.candidate_id == "OFR-STU-2")
        ).scalar_one()
        o1.expires_at = past
        o2.expires_at = past
        db.commit()

    exp_res = client.post(f"/api/v1/students/me/allocations/{run_id}/offer/accept", headers=ctx["stu_1"])
    assert exp_res.status_code == 409
    assert exp_res.json()["error"]["code"] == "OFFER_EXPIRED"

    sweep = client.post(f"/api/v1/allocations/runs/{run_id}/offers/expire", headers=ctx["admin"])
    assert sweep.status_code == 200
    assert sweep.json()["expired_count"] == 1

    # Verify REPLACED offer cannot be accepted and capacity guard blocks overcommitment
    with Session() as db:
        o2 = db.execute(
            select(AllocationOffer).where(AllocationOffer.run_id == run_id, AllocationOffer.candidate_id == "OFR-STU-2")
        ).scalar_one()
        o2.status = "REPLACED"
        o2.expires_at = utc_now() + timedelta(days=3)
        db.commit()

    rep_res = client.post(f"/api/v1/students/me/allocations/{run_id}/offer/accept", headers=ctx["stu_2"])
    assert rep_res.status_code == 409
    assert rep_res.json()["error"]["code"] == "OFFER_SUPERSEDED"

    # Simulate an extra competing offer on INT-OFR-A1 (capacity 1) when an accepted offer already holds seat
    with Session() as db:
        o1 = db.execute(
            select(AllocationOffer).where(AllocationOffer.run_id == run_id, AllocationOffer.candidate_id == "OFR-STU-1")
        ).scalar_one()
        o1.status = "ACCEPTED"
        o1.expires_at = utc_now() + timedelta(days=3)
        db.add(
            AllocationOffer(
                run_id=run_id,
                candidate_id="OFR-EXTRA-C",
                internship_id="INT-OFR-A1",
                allocated_category="GEN",
                status="OFFERED",
                expires_at=utc_now() + timedelta(days=3),
            )
        )
        db.commit()

    extra_hdr = _jwt(offer_env["secret"], Role.APPLICANT, "OFR-EXTRA-C")
    cap_res = client.post(f"/api/v1/students/me/allocations/{run_id}/offer/accept", headers=extra_hdr)
    assert cap_res.status_code == 409
    assert cap_res.json()["error"]["code"] == "CAPACITY_EXCEEDED"
