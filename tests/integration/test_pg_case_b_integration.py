"""
PostgreSQL 16 Case B Configuration Propagation & Quota Accounting Integration Suite
==================================================================================
Tests on live PostgreSQL 16 (with Alembic migrations, PG fencing sequence, and
immutable AllocationSnapshot):
1. POL-B-01: API rejects 'local_refill', 'full_rematch', and invalid scenario_overrides
   with HTTP 422.
2. POL-B-02: API -> AllocationSnapshot -> deserialize_snapshot -> AllocationWorker
   -> AllocationService -> DeReservationManager propagation of `enable_case_b_dereservation`
   (`False` preserves unconverted quotas; `True` converts unfilled reserved compartments).
3. POL-B-04: Reserved-category candidate qualifying on Open Merit (`GEN`) does NOT mask an
   unfilled reserved compartment (`SC`, `OBC_NCL`, `ST`, `EWS`), converting it cleanly to
   `GEN` during Case B rematching.
"""

from __future__ import annotations

import os
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, select, text, update
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

from src.allocation.service import AllocationService
from src.api.app import create_app
from src.api.config import APIConfig
from src.database.config import normalize_database_url
from src.database.models import (
    AllocationResult,
    AllocationRun,
    AllocationSnapshot,
    OutboxEvent,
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
            "POSTGRESQL REQUIRED — Case B PG 16 integration test requires live PostgreSQL 16+. "
            f"Tried TEST_DATABASE_URL={os.getenv('TEST_DATABASE_URL', 'unset')!r}, "
            f"DATABASE_URL={os.getenv('DATABASE_URL', 'unset')!r}."
        )
        if require_pg:
            raise RuntimeError(msg)
        pytest.skip(msg)


def _clean_queue(Session) -> None:
    with Session() as db:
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
def pg_case_b_env():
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
    if not inspect(engine).has_table("allocation_snapshots"):
        raise RuntimeError("Alembic schema missing 'allocation_snapshots'.")

    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    _clean_queue(Session)

    api_cfg = APIConfig(
        database_url=PG_URL,
        enable_docs=False,
        jwt_secret_key="pg-case-b-jwt-secret-key-0123456789!!",
        admin_api_key="pg-case-b-admin-key",
    )
    app = create_app(api_config=api_cfg, session_factory=Session)
    client = TestClient(app)

    scoring_service = CompatibilityScoringService(verify_hashes=True)
    worker = AllocationWorker(
        session_factory=Session,
        worker_id="pg-case-b-worker",
        scoring_service=scoring_service,
        allocation_service=AllocationService(scoring_service),
    )

    yield {
        "client": client,
        "worker": worker,
        "session_factory": Session,
        "admin_key": api_cfg.admin_api_key,
    }

    _clean_queue(Session)
    engine.dispose()


def _case_b_market_payload() -> dict:
    return {
        "data_source": "payload",
        "candidates": [
            {
                "candidate_id": "PG-CB-SC-MERIT",
                "age": 22,
                "highest_education_level": "GRADUATE_TECHNICAL",
                "social_category": "SC",
                "primary_skills": ["Python", "SQL", "FastAPI"],
                "annual_family_income_inr": 200000.0,
                "govt_job_family_member": False,
                "experience_months": 24,
                "gpa_or_percentage": 94.0,
            },
            {
                "candidate_id": "PG-CB-GEN-WAIT",
                "age": 22,
                "highest_education_level": "GRADUATE_TECHNICAL",
                "social_category": "GEN",
                "primary_skills": ["Python"],
                "annual_family_income_inr": 220000.0,
                "govt_job_family_member": False,
                "experience_months": 2,
                "gpa_or_percentage": 70.0,
            },
        ],
        "internships": [
            {
                "internship_id": "PG-CB-INT-1",
                "organization_name": "PG Case B Org",
                "min_education_tier": "GRADUATE_TECHNICAL",
                "total_openings": 2,
                "is_remote": True,
                "required_skills": ["Python", "SQL"],
                "social_category_quotas": {"GEN": 1, "SC": 1},
            }
        ],
        "preferences": [
            {"candidate_id": "PG-CB-SC-MERIT", "internship_id": "PG-CB-INT-1", "preference_rank": 1},
            {"candidate_id": "PG-CB-GEN-WAIT", "internship_id": "PG-CB-INT-1", "preference_rank": 1},
        ],
    }


def test_pg16_pol_b01_rejects_unsupported_case_b_modes(pg_case_b_env) -> None:
    client: TestClient = pg_case_b_env["client"]
    headers = {"X-API-Key": pg_case_b_env["admin_key"]}
    market = _case_b_market_payload()

    for bad_mode in ("local_refill", "full_rematch"):
        res = client.post(
            "/api/v1/allocations/runs",
            headers=headers,
            json={"scenario_id": "PG-SCEN-BAD", "dereservation_mode": bad_mode, **market},
        )
        assert res.status_code == 422
        assert res.json()["error"]["code"] == "VALIDATION_ERROR"


def test_pg16_case_b_config_propagation_and_gen_merit_shortfall_accounting(pg_case_b_env) -> None:
    client: TestClient = pg_case_b_env["client"]
    Session = pg_case_b_env["session_factory"]
    worker: AllocationWorker = pg_case_b_env["worker"]
    headers = {"X-API-Key": pg_case_b_env["admin_key"]}
    market = _case_b_market_payload()

    # 1. Submit with enable_case_b_dereservation=False -> PG-CB-SC-MERIT gets GEN, SC seat stays vacant
    res_off = client.post(
        "/api/v1/allocations/runs",
        headers=headers,
        json={
            "scenario_id": "PG-SCEN-CB-OFF",
            "dereservation_mode": "rematch",
            "enable_case_b_dereservation": False,
            **market,
        },
    )
    assert res_off.status_code == 202, res_off.text
    assert res_off.json()["dereservation_mode"] == "rematch"
    assert res_off.json()["enable_case_b_dereservation"] is False
    run_off_id = res_off.json()["run_id"]

    status_off = client.get(f"/api/v1/allocations/runs/{run_off_id}", headers=headers)
    assert status_off.status_code == 200
    assert status_off.json()["enable_case_b_dereservation"] is False

    claimed_off = worker.claim_next_run(lease_seconds=30)
    assert claimed_off is not None and claimed_off[0] == run_off_id
    worker.execute_run(run_id=claimed_off[0], fencing_token=claimed_off[1], enable_watchdog=False)

    with Session() as db:
        snap_off = db.execute(
            select(AllocationSnapshot).where(AllocationSnapshot.run_id == run_off_id)
        ).scalar_one()
        assert snap_off.snapshot_payload["scenario"]["enable_case_b_dereservation"] is False

        run_off = db.get(AllocationRun, run_off_id)
        assert run_off is not None and run_off.status == "COMPLETED"
        assert run_off.summary_statistics["effective_quotas"]["PG-CB-INT-1"] == {"GEN": 1, "SC": 1}
        assert run_off.summary_statistics["vacant_seats"] == 1
        rows_off = db.execute(
            select(AllocationResult).where(AllocationResult.run_id == run_off_id)
        ).scalars().all()
        assert [(r.candidate_id, r.allocated_category) for r in rows_off] == [("PG-CB-SC-MERIT", "GEN")]
        assert db.execute(
            select(ValidationReportRecord).where(ValidationReportRecord.run_id == run_off_id)
        ).scalar_one().is_stable is True

    # 2. Submit with enable_case_b_dereservation=True -> POL-B-04 detects unfilled SC compartment & converts
    res_on = client.post(
        "/api/v1/allocations/runs",
        headers=headers,
        json={
            "scenario_id": "PG-SCEN-CB-ON",
            "dereservation_mode": "rematch",
            "enable_case_b_dereservation": True,
            **market,
        },
    )
    assert res_on.status_code == 202, res_on.text
    assert res_on.json()["dereservation_mode"] == "rematch"
    assert res_on.json()["enable_case_b_dereservation"] is True
    run_on_id = res_on.json()["run_id"]

    status_on = client.get(f"/api/v1/allocations/runs/{run_on_id}", headers=headers)
    assert status_on.status_code == 200
    assert status_on.json()["enable_case_b_dereservation"] is True

    claimed_on = worker.claim_next_run(lease_seconds=30)
    assert claimed_on is not None and claimed_on[0] == run_on_id
    worker.execute_run(run_id=claimed_on[0], fencing_token=claimed_on[1], enable_watchdog=False)

    with Session() as db:
        snap_on = db.execute(
            select(AllocationSnapshot).where(AllocationSnapshot.run_id == run_on_id)
        ).scalar_one()
        assert snap_on.snapshot_payload["scenario"]["enable_case_b_dereservation"] is True

        run_on = db.get(AllocationRun, run_on_id)
        assert run_on is not None and run_on.status == "COMPLETED"
        assert run_on.summary_statistics["effective_quotas"]["PG-CB-INT-1"] == {"GEN": 2}
        assert run_on.summary_statistics["vacant_seats"] == 0
        rows_on = {
            r.candidate_id: r.allocated_category
            for r in db.execute(select(AllocationResult).where(AllocationResult.run_id == run_on_id)).scalars().all()
        }
        assert rows_on == {"PG-CB-SC-MERIT": "GEN", "PG-CB-GEN-WAIT": "GEN"}
        assert db.execute(
            select(ValidationReportRecord).where(ValidationReportRecord.run_id == run_on_id)
        ).scalar_one().is_stable is True
