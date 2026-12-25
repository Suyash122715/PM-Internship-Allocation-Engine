"""
PostgreSQL 16 Live ML Feature Parity & GPA Preprocessing Integration Tests
==========================================================================
Verifies against real PostgreSQL 16 + Alembic head (`d8e2f4a1c309`):
- Nullable `student_profiles.gpa_or_percentage` and `role_family` schema columns.
- Portal API -> PostgreSQL persistence -> immutable snapshot -> deserialization ->
  AllocationWorker -> EXP-09 real inference parity (`is_role_family_match` and 75.0 median GPA).
"""

from __future__ import annotations

import os
import subprocess
import sys
from typing import Any, Dict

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
    AllocationRun,
    AllocationSnapshot,
    CompatibilityScoreRecord,
    InternshipListingRecord,
    OutboxEvent,
    StudentPreferenceRecord,
    StudentProfile,
)
from src.models.inference_service import APPROVED_FEATURE_NAMES, CompatibilityScoringService
from src.workers.allocation_worker import AllocationWorker
from src.workers.snapshot_validator import deserialize_snapshot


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
    require_pg = (
        bool(PG_URL)
        or os.getenv("CI", "").lower() == "true"
        or os.getenv("PMIS_REQUIRE_PG") == "1"
    )
    if not _PG_REACHABLE:
        msg = (
            "POSTGRESQL REQUIRED — This ML feature parity integration test requires live PostgreSQL 16+. "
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
def pg_parity_env():
    _require_pg()
    engine = create_engine(PG_URL, poolclass=NullPool, pool_pre_ping=True, echo=False)

    env = os.environ.copy()
    env["DATABASE_URL"] = PG_URL
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], env=env, check=True)

    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    _clean_portal_and_queue(Session)

    api_cfg = APIConfig(
        database_url=PG_URL,
        enable_docs=False,
        jwt_secret_key="pg-b12b-parity-jwt-secret-key-0123456789",
        admin_api_key="pg-b12b-admin-api-key",
    )
    app = create_app(api_config=api_cfg, session_factory=Session)
    client = TestClient(app)
    scoring = CompatibilityScoringService(verify_hashes=True)
    worker = AllocationWorker(
        session_factory=Session,
        worker_id="pg-b12b-worker-1",
        scoring_service=scoring,
        allocation_service=AllocationService(scoring_service=scoring),
    )

    yield {
        "engine": engine,
        "client": client,
        "worker": worker,
        "scoring": scoring,
        "session_factory": Session,
        "jwt_secret": api_cfg.jwt_secret_key,
        "admin_headers": {"X-API-Key": api_cfg.admin_api_key},
    }

    _clean_portal_and_queue(Session)
    engine.dispose()


def test_pg16_live_ml_feature_parity_role_family_and_gpa(pg_parity_env):
    engine = pg_parity_env["engine"]
    client = pg_parity_env["client"]
    worker = pg_parity_env["worker"]
    scoring: CompatibilityScoringService = pg_parity_env["scoring"]
    Session = pg_parity_env["session_factory"]
    secret = pg_parity_env["jwt_secret"]
    admin_headers = pg_parity_env["admin_headers"]

    # Confirm migrated schema in live PostgreSQL 16
    insp = inspect(engine)
    stu_cols = {c["name"]: c for c in insp.get_columns("student_profiles")}
    int_cols = {c["name"]: c for c in insp.get_columns("internship_listings")}
    assert "role_family_preference" in stu_cols
    assert stu_cols["gpa_or_percentage"]["nullable"] is True
    assert "role_family" in int_cols

    emp = _jwt_headers(secret, Role.EMPLOYER, "pg-emp-b12b", "ORG-PG-B12B")
    stu_match_omit_gpa = _jwt_headers(secret, Role.APPLICANT, "PG-B12B-MATCH-OMIT")
    stu_match_75_gpa = _jwt_headers(secret, Role.APPLICANT, "PG-B12B-MATCH-75")
    stu_mismatch = _jwt_headers(secret, Role.APPLICANT, "PG-B12B-MISMATCH")
    stu_zero_gpa = _jwt_headers(secret, Role.APPLICANT, "PG-B12B-ZERO-GPA")

    assert (
        client.post(
            "/api/v1/companies/me/internships",
            headers=emp,
            json={
                "internship_id": "INT-PG-B12B",
                "organization_name": "PG Parity Tech",
                "title": "Data Engineering Trainee",
                "role_family": "data",
                "min_education_tier": "Graduate_Technical",
                "total_openings": 1,
                "work_location_district": "Pune",
                "work_location_state": "Maharashtra",
                "is_remote": False,
                "required_skills": ["Python", "SQL"],
                "social_category_quotas": {"GEN": 1},
            },
        ).status_code
        == 201
    )

    specs: list[tuple[Dict[str, str], str, str, Any]] = [
        (stu_match_omit_gpa, "PG Tech Omitted GPA", "technology", "__OMIT__"),
        (stu_match_75_gpa, "PG Tech Median 75", "technology", 75.0),
        (stu_mismatch, "PG Retail Median 75", "retail", 75.0),
        (stu_zero_gpa, "PG Tech Zero GPA", "technology", 0.0),
    ]
    for hdr, name, rf, gpa_spec in specs:
        payload: Dict[str, Any] = {
            "full_name": name,
            "age": 22,
            "annual_family_income_inr": 250000.0,
            "govt_job_family_member": False,
            "prior_nats_naps": False,
            "active_govt_skill_training": False,
            "highest_education_level": "Graduate_Technical",
            "social_category": "GEN",
            "home_state": "Maharashtra",
            "home_district": "Pune",
            "willing_to_relocate": True,
            "primary_skills": ["Python"],
            "experience_months": 6,
            "role_family_preference": rf,
        }
        if gpa_spec != "__OMIT__":
            payload["gpa_or_percentage"] = gpa_spec
        assert client.put("/api/v1/students/me/profile", headers=hdr, json=payload).status_code == 200
        assert (
            client.put(
                "/api/v1/students/me/preferences",
                headers=hdr,
                json={"preferences": [{"internship_id": "INT-PG-B12B", "preference_rank": 1}]},
            ).status_code
            == 200
        )

    sub = client.post(
        "/api/v1/allocations/runs",
        headers={**admin_headers, "Idempotency-Key": "pg-b12b-parity-001"},
        json={"data_source": "database", "dereservation_mode": "rematch", "master_seed": 42},
    )
    assert sub.status_code == 202
    run_id = sub.json()["run_id"]

    with Session() as db:
        snap = db.execute(select(AllocationSnapshot).where(AllocationSnapshot.run_id == run_id)).scalar_one()
        c_dc, i_dc, _, _ = deserialize_snapshot(snap)
        int_obj = i_dc["INT-PG-B12B"]
        assert int_obj.role_family == "data"
        assert c_dc["PG-B12B-MATCH-OMIT"].gpa_or_percentage is None
        assert c_dc["PG-B12B-ZERO-GPA"].gpa_or_percentage == 0.0

        f_omit = scoring.extract_features(c_dc["PG-B12B-MATCH-OMIT"], int_obj)
        f_75 = scoring.extract_features(c_dc["PG-B12B-MATCH-75"], int_obj)
        f_mis = scoring.extract_features(c_dc["PG-B12B-MISMATCH"], int_obj)
        f_zero = scoring.extract_features(c_dc["PG-B12B-ZERO-GPA"], int_obj)
        assert tuple(f_omit.keys()) == APPROVED_FEATURE_NAMES
        assert f_omit["gpa_or_percentage"] == 75.0
        assert f_omit["is_role_family_match"] == 1.0
        assert f_75["gpa_or_percentage"] == 75.0
        assert f_mis["is_role_family_match"] == 0.0
        assert f_zero["gpa_or_percentage"] == 0.0

    claimed = worker.claim_next_run(lease_seconds=30)
    assert claimed is not None and claimed[0] == run_id
    worker.execute_run(run_id=claimed[0], fencing_token=claimed[1], enable_watchdog=False)

    with Session() as db:
        scores = {
            r.candidate_id: r.compatibility_score
            for r in db.execute(
                select(CompatibilityScoreRecord).where(CompatibilityScoreRecord.run_id == run_id)
            )
            .scalars()
            .all()
        }
        assert scores["PG-B12B-MATCH-OMIT"] == pytest.approx(scores["PG-B12B-MATCH-75"])
        assert scores["PG-B12B-MATCH-75"] > scores["PG-B12B-MISMATCH"]
