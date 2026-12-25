"""
PostgreSQL 16 End-to-End Portal-to-Allocation Integration Test Suite
=====================================================================
Tests the full persisted workflow against live PostgreSQL 16:
Company CRUD -> Student profile & statutory eligibility -> Student ranked preferences ->
Immutable DB-backed AllocationSnapshot -> Post-snapshot portal mutation isolation ->
AllocationWorker (FOR UPDATE SKIP LOCKED + PG fencing sequence + EXP-09 + DA) ->
Student outcome endpoint (/api/v1/students/me/allocations/{run_id}) &
Company roster endpoint (/api/v1/companies/me/allocations/{run_id}) + role isolation.
"""

from __future__ import annotations

import os
import subprocess
import sys
from typing import Dict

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
    AllocationResult,
    AllocationRun,
    AllocationSnapshot,
    CandidateExplanationRecord,
    CompatibilityScoreRecord,
    InternshipListingRecord,
    OutboxEvent,
    StudentPreferenceRecord,
    StudentProfile,
    ValidationReportRecord,
)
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
            "POSTGRESQL REQUIRED — This portal-to-allocation integration test requires live PostgreSQL 16+. "
            f"Tried TEST_DATABASE_URL={os.getenv('TEST_DATABASE_URL', 'unset')!r}, "
            f"DATABASE_URL={os.getenv('DATABASE_URL', 'unset')!r}."
        )
        if require_pg:
            raise RuntimeError(msg)
        pytest.skip(msg)


def _jwt_headers(secret: str, role: Role, user_id: str, org_id: str | None = None) -> Dict[str, str]:
    token = create_access_token(
        user_id=user_id,
        role=role,
        secret_key=secret,
        organization_id=org_id,
        expires_in_seconds=3600,
    )
    return {"Authorization": f"Bearer {token}"}


def _clean_portal_and_queue(Session) -> None:
    """Clears mutable portal tables and cancels prior queue items without violating snapshot triggers."""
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
def pg_portal_env():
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
    if not inspect(engine).has_table("student_profiles"):
        raise RuntimeError("Alembic schema missing expected portal table 'student_profiles'.")

    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    _clean_portal_and_queue(Session)

    api_cfg = APIConfig(
        database_url=PG_URL,
        enable_docs=False,
        jwt_secret_key="pg-portal-e2e-jwt-secret-key-0123456789",
        admin_api_key="pg-portal-e2e-admin-key",
    )
    app = create_app(api_config=api_cfg, session_factory=Session)
    client = TestClient(app)

    scoring_service = CompatibilityScoringService(verify_hashes=True)
    allocation_service = AllocationService(scoring_service)
    worker = AllocationWorker(
        session_factory=Session,
        worker_id="pg-portal-e2e-worker",
        scoring_service=scoring_service,
        allocation_service=allocation_service,
    )

    yield {
        "client": client,
        "worker": worker,
        "session_factory": Session,
        "jwt_secret": api_cfg.jwt_secret_key,
        "admin_key": api_cfg.admin_api_key,
    }

    _clean_portal_and_queue(Session)
    engine.dispose()


def test_pg16_full_portal_to_allocation_e2e_and_immutability(pg_portal_env):
    client = pg_portal_env["client"]
    worker = pg_portal_env["worker"]
    Session = pg_portal_env["session_factory"]
    secret = pg_portal_env["jwt_secret"]
    admin_headers = {"X-API-Key": pg_portal_env["admin_key"]}

    emp_alpha = _jwt_headers(secret, Role.EMPLOYER, "pg-emp-alpha", "ORG-PG-ALPHA")
    emp_beta = _jwt_headers(secret, Role.EMPLOYER, "pg-emp-beta", "ORG-PG-BETA")
    stu_1 = _jwt_headers(secret, Role.APPLICANT, "PG-STU-001")
    stu_2 = _jwt_headers(secret, Role.APPLICANT, "PG-STU-002")
    stu_inelig = _jwt_headers(secret, Role.APPLICANT, "PG-STU-INELIG")

    # 1. Company Alpha creates 2 active listings + 1 inactive draft; Company Beta creates 1 active listing
    assert client.post(
        "/api/v1/companies/me/internships",
        headers=emp_alpha,
        json={
            "internship_id": "INT-PG-TECH",
            "organization_name": "Alpha Corp PG",
            "title": "Backend ML Intern",
            "description": "FastAPI & ML",
            "min_education_tier": "Graduate_Technical",
            "total_openings": 1,
            "work_location_district": "Pune",
            "work_location_state": "Maharashtra",
            "is_remote": False,
            "required_skills": ["Python", "SQL", "FastAPI"],
            "social_category_quotas": {"GEN": 1},
            "monthly_stipend_inr": 8000.0,
            "duration_months": 6,
            "is_active": True,
        },
    ).status_code == 201

    assert client.post(
        "/api/v1/companies/me/internships",
        headers=emp_alpha,
        json={
            "internship_id": "INT-PG-DATA",
            "organization_name": "Alpha Corp PG",
            "title": "Analytics Trainee",
            "description": "Unfilled second opening check",
            "min_education_tier": "Graduate_General",
            "total_openings": 2,
            "is_remote": True,
            "required_skills": ["Excel", "SQL"],
            "social_category_quotas": {"GEN": 1, "SC": 1},
            "monthly_stipend_inr": 6000.0,
            "duration_months": 6,
            "is_active": True,
        },
    ).status_code == 201

    assert client.post(
        "/api/v1/companies/me/internships",
        headers=emp_alpha,
        json={
            "internship_id": "INT-PG-DRAFT",
            "organization_name": "Alpha Corp PG",
            "title": "Inactive Draft",
            "description": "Must stay out of snapshot",
            "min_education_tier": "Graduate_General",
            "total_openings": 3,
            "is_remote": True,
            "required_skills": ["Python"],
            "social_category_quotas": {"GEN": 3},
            "monthly_stipend_inr": 5000.0,
            "duration_months": 6,
            "is_active": False,
        },
    ).status_code == 201

    assert client.post(
        "/api/v1/companies/me/internships",
        headers=emp_beta,
        json={
            "internship_id": "INT-PG-BETA",
            "organization_name": "Beta Works PG",
            "title": "Supply Chain Intern",
            "description": "Other organization listing",
            "min_education_tier": "Graduate_General",
            "total_openings": 1,
            "is_remote": True,
            "required_skills": ["Excel"],
            "social_category_quotas": {"GEN": 1},
            "monthly_stipend_inr": 5500.0,
            "duration_months": 6,
            "is_active": True,
        },
    ).status_code == 201

    # 2. Create 2 eligible students + 1 statutorily ineligible student (govt job family member)
    for hdr, name, gpa, skills in [
        (stu_1, "PG Candidate One", 90.0, ["Python", "SQL", "FastAPI"]),
        (stu_2, "PG Candidate Two", 68.0, ["Communication"]),
    ]:
        p = client.put(
            "/api/v1/students/me/profile",
            headers=hdr,
            json={
                "full_name": name,
                "age": 22,
                "annual_family_income_inr": 250000.0,
                "govt_job_family_member": False,
            "prior_nats_naps": False,
            "active_govt_skill_training": False,
                "prior_nats_naps": False,
                "active_govt_skill_training": False,
                "highest_education_level": "Graduate_Technical",
                "institution_type": "Normal",
                "degree_name": "B.Tech",
                "social_category": "GEN",
                "home_state": "Maharashtra",
                "home_district": "Pune",
                "willing_to_relocate": True,
                "primary_skills": skills,
                "experience_months": 6,
                "gpa_or_percentage": gpa,
            },
        )
        assert p.status_code == 200 and p.json()["statutory_eligible"] is True

    inelig_prof = client.put(
        "/api/v1/students/me/profile",
        headers=stu_inelig,
        json={
            "full_name": "Ineligible Student",
            "age": 22,
            "annual_family_income_inr": 250000.0,
            "govt_job_family_member": True,
            "prior_nats_naps": False,
            "active_govt_skill_training": False,
            "highest_education_level": "Graduate_Technical",
            "institution_type": "Normal",
            "social_category": "GEN",
            "willing_to_relocate": True,
            "primary_skills": ["Python"],
        },
    )
    assert inelig_prof.status_code == 200 and inelig_prof.json()["statutory_eligible"] is False

    # 3. Verify catalog visibility, pair eligibility, and ranked preference persistence
    cat = client.get("/api/v1/students/me/internships?eligible_only=true", headers=stu_1)
    assert cat.status_code == 200
    assert {i["internship_id"] for i in cat.json()["internships"]} == {
        "INT-PG-TECH",
        "INT-PG-DATA",
        "INT-PG-BETA",
    }

    assert client.get("/api/v1/students/me/eligibility/INT-PG-TECH", headers=stu_1).json()["is_eligible"] is True
    assert client.get("/api/v1/students/me/eligibility/INT-PG-TECH", headers=stu_inelig).json()["is_eligible"] is False

    assert client.put(
        "/api/v1/students/me/preferences",
        headers=stu_inelig,
        json={"preferences": [{"internship_id": "INT-PG-TECH", "preference_rank": 1}]},
    ).status_code == 422

    for hdr in (stu_1, stu_2):
        pref_save = client.put(
            "/api/v1/students/me/preferences",
            headers=hdr,
            json={"preferences": [{"internship_id": "INT-PG-TECH", "preference_rank": 1}]},
        )
        assert pref_save.status_code == 200

    # 4. Submit database-backed allocation run
    sub = client.post(
        "/api/v1/allocations/runs",
        headers={**admin_headers, "Idempotency-Key": "pg-portal-e2e-001"},
        json={
            "scenario_id": "SCEN-PG16-PORTAL-2026",
            "data_source": "database",
            "dereservation_mode": "rematch",
            "generate_explanations": True,
            "validate_matching": True,
            "master_seed": 42,
            "min_compatibility_cutoff": 0.0,
            "objective_weight_compatibility": 0.5,
            "objective_weight_diversity": 0.3,
            "objective_weight_preference": 0.2,
        },
    )
    assert sub.status_code == 202, sub.text
    run_id = sub.json()["run_id"]

    # 5. Inspect immutable snapshot persisted in PostgreSQL 16
    with Session() as db:
        snap = db.execute(select(AllocationSnapshot).where(AllocationSnapshot.run_id == run_id)).scalar_one()
        assert snap.candidate_count == 2  # Ineligible student excluded
        assert snap.internship_count == 3  # Inactive draft excluded
        assert snap.snapshot_payload["data_source"] == "database"
        assert {c["candidate_id"] for c in snap.snapshot_payload["candidates"]} == {"PG-STU-001", "PG-STU-002"}
        assert {i["internship_id"] for i in snap.snapshot_payload["internships"]} == {
            "INT-PG-TECH",
            "INT-PG-DATA",
            "INT-PG-BETA",
        }
        assert len(snap.snapshot_payload["preferences"]) == 2
        orig_sha = snap.input_sha256

    # 6. Modify portal records AFTER snapshot creation — must NOT alter the committed run inputs
    assert client.put(
        "/api/v1/companies/me/internships/INT-PG-TECH",
        headers=emp_alpha,
        json={
            "organization_name": "MUTATED AFTER SNAPSHOT",
            "total_openings": 10,
            "is_active": False,
        },
    ).status_code == 200

    assert client.put(
        "/api/v1/students/me/profile",
        headers=stu_2,
        json={
            "full_name": "PG Candidate Two Mutated",
            "age": 22,
            "annual_family_income_inr": 250000.0,
            "govt_job_family_member": False,
            "prior_nats_naps": False,
            "active_govt_skill_training": False,
            "highest_education_level": "Graduate_Technical",
            "institution_type": "Normal",
            "social_category": "GEN",
            "willing_to_relocate": True,
            "primary_skills": ["Python", "SQL", "FastAPI"],
            "experience_months": 24,
            "gpa_or_percentage": 99.0,
        },
    ).status_code == 200

    # Student preference rewrite is blocked (409 PREFERENCES_LOCKED)
    assert client.put(
        "/api/v1/students/me/preferences",
        headers=stu_1,
        json={"preferences": [{"internship_id": "INT-PG-DATA", "preference_rank": 1}]},
    ).status_code == 409

    # Snapshot remains unchanged in PostgreSQL 16
    with Session() as db:
        snap_check = db.execute(select(AllocationSnapshot).where(AllocationSnapshot.run_id == run_id)).scalar_one()
        assert snap_check.input_sha256 == orig_sha
        tech_item = [i for i in snap_check.snapshot_payload["internships"] if i["internship_id"] == "INT-PG-TECH"][0]
        assert tech_item["total_openings"] == 1
        assert tech_item["organization_name"] == "Alpha Corp PG"

    # 7. Real AllocationWorker claims and processes snapshot on PostgreSQL 16
    claimed = worker.claim_next_run(lease_seconds=30)
    assert claimed is not None and claimed[0] == run_id
    worker.execute_run(run_id=claimed[0], fencing_token=claimed[1], enable_watchdog=False)

    # 8. Verify PostgreSQL 16 committed records & unfilled openings representation
    with Session() as db:
        run_row = db.get(AllocationRun, run_id)
        assert run_row is not None and run_row.status == "COMPLETED"
        assert db.query(AllocationResult).filter_by(run_id=run_id).count() == 1
        assert db.query(CompatibilityScoreRecord).filter_by(run_id=run_id).count() == 2
        assert db.query(CandidateExplanationRecord).filter_by(run_id=run_id).count() == 2
        assert db.query(ValidationReportRecord).filter_by(run_id=run_id).one().is_valid is True

    admin_results = client.get(f"/api/v1/allocations/runs/{run_id}/results", headers=admin_headers)
    assert admin_results.status_code == 200
    body = admin_results.json()
    assert body["total_candidates"] == 2
    assert body["matched_candidates"] == 1
    assert body["unmatched_candidates"] == 1
    assert body["total_openings"] == 4  # Snapshot had 1 + 2 + 1 = 4 openings (NOT mutated 10!)
    assert body["vacant_seats"] == 3  # 3 unfilled openings preserved accurately

    matched_id = body["results"][0]["candidate_id"]
    unmatched_id = ({"PG-STU-001", "PG-STU-002"} - {matched_id}).pop()

    # 9. Student endpoint outcomes (matched + explicit unmatched + snapshot organization name preserved)
    matched_hdr = stu_1 if matched_id == "PG-STU-001" else stu_2
    unmatched_hdr = stu_2 if matched_id == "PG-STU-001" else stu_1

    s_matched = client.get(f"/api/v1/students/me/allocations/{run_id}", headers=matched_hdr)
    assert s_matched.status_code == 200
    assert s_matched.json()["is_matched"] is True
    assert s_matched.json()["assigned_internship_id"] == "INT-PG-TECH"
    assert s_matched.json()["assigned_organization"] == "Alpha Corp PG"
    assert s_matched.json()["assigned_preference_rank"] == 1

    s_unmatched = client.get(f"/api/v1/students/me/allocations/{run_id}", headers=unmatched_hdr)
    assert s_unmatched.status_code == 200
    assert s_unmatched.json()["is_matched"] is False
    assert s_unmatched.json()["assigned_internship_id"] is None

    # 10. Company endpoint org-scoped roster + cross-tenant / cross-student isolation
    c_alpha = client.get(f"/api/v1/companies/me/allocations/{run_id}", headers=emp_alpha)
    assert c_alpha.status_code == 200
    alpha_data = c_alpha.json()
    assert len(alpha_data["results"]) == 1
    assert alpha_data["results"][0]["candidate_id"] == matched_id
    assert alpha_data["results"][0]["internship_id"] == "INT-PG-TECH"
    assert alpha_data["results"][0]["compatibility_score"] is not None
    assert alpha_data["results"][0]["preference_rank"] is None
    assert alpha_data["total_openings"] == 4
    assert alpha_data["vacant_seats"] == 3

    c_beta = client.get(f"/api/v1/companies/me/allocations/{run_id}", headers=emp_beta)
    assert c_beta.status_code == 200
    assert c_beta.json()["results"] == []

    # Cross-org 403
    assert client.get(
        f"/api/v1/companies/me/allocations/{run_id}?internship_id=INT-PG-TECH",
        headers=emp_beta,
    ).status_code == 403

    # Cross-student 403
    assert client.get(
        f"/api/v1/allocations/runs/{run_id}/candidates/{matched_id}/explanation",
        headers=unmatched_hdr,
    ).status_code == 403
