"""
Stage 3.1.4 End-to-End Hardening & Recovery Integration Test
============================================================
SIH25033: AI-Based Smart Allocation Engine for PM Internship Scheme

Verifies:
1. API submission with idempotency.
2. Worker crash, lease expiration, and RecoverySweeper re-queuing.
3. Monotonic fencing token progression and stale worker commit rejection.
4. Second worker completion and atomic single-transaction commit.
5. Accurate statutory reservation scope in validation audit report.
6. Multi-tenant employer result isolation.
7. Candidate privacy protection.
"""

from __future__ import annotations
from datetime import datetime, timezone, timedelta
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.database.models import Base
from src.api.app import create_app
from src.api.config import APIConfig
from src.workers.allocation_worker import AllocationWorker
from src.workers.lease_manager import RecoverySweeper
from src.allocation.service import AllocationService
from src.models.inference_service import CompatibilityScoringService
from src.workers.exceptions import StaleWorkerError


@pytest.fixture
def hardening_env():
    """Provides an isolated database environment, API client, worker, and sweeper."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    api_cfg = APIConfig(database_url="sqlite:///:memory:", enable_docs=True)
    app = create_app(api_config=api_cfg, session_factory=Session)
    client = TestClient(app)

    scoring_service = CompatibilityScoringService(verify_hashes=True)
    allocation_service = AllocationService(scoring_service)

    worker_1 = AllocationWorker(
        session_factory=Session,
        worker_id="worker-crash-prone",
        scoring_service=scoring_service,
        allocation_service=allocation_service,
    )
    worker_2 = AllocationWorker(
        session_factory=Session,
        worker_id="worker-recovery",
        scoring_service=scoring_service,
        allocation_service=allocation_service,
    )
    sweeper = RecoverySweeper(session_factory=Session, max_retries=3)

    yield {
        "client": client,
        "worker_1": worker_1,
        "worker_2": worker_2,
        "sweeper": sweeper,
        "session_factory": Session,
    }

    Base.metadata.drop_all(engine)
    engine.dispose()


class TestEndToEndHardeningAndCrashRecovery:
    """Tests run submission, crash recovery, fencing enforcement, and result retrieval."""

    def test_complete_hardened_lifecycle(self, hardening_env):
        client = hardening_env["client"]
        worker_1 = hardening_env["worker_1"]
        worker_2 = hardening_env["worker_2"]
        sweeper = hardening_env["sweeper"]
        admin_headers = {"X-API-Key": client.app.state.api_config.admin_api_key}

        t0 = datetime.now(timezone.utc)

        # 1. Submit allocation run with Idempotency-Key
        payload = {
            "scenario_id": "SCEN-HARDENED-2026",
            "objective_weight_compatibility": 0.5,
            "objective_weight_diversity": 0.3,
            "objective_weight_preference": 0.2,
            "dereservation_mode": "rematch",
            "candidates": [
                {
                    "candidate_id": "C-HARD-1",
                    "highest_education_level": "GRADUATE_TECHNICAL",
                    "social_category": "GEN",
                    "primary_skills": ["Python", "SQL"],
                    "annual_family_income_inr": 300000.0,
                    "govt_job_family_member": False,
                },
                {
                    "candidate_id": "C-HARD-2",
                    "highest_education_level": "GRADUATE_TECHNICAL",
                    "social_category": "SC",
                    "primary_skills": ["Python", "Machine Learning"],
                    "annual_family_income_inr": 200000.0,
                    "govt_job_family_member": False,
                },
            ],
            "internships": [
                {
                    "internship_id": "ORG-TECH",
                    "organization_name": "Tech Org",
                    "min_education_tier": "GRADUATE_TECHNICAL",
                    "total_openings": 2,
                    "required_skills": ["Python"],
                    "social_category_quotas": {"GEN": 2},
                }
            ],
            "preferences": [
                {"candidate_id": "C-HARD-1", "internship_id": "ORG-TECH", "preference_rank": 1},
                {"candidate_id": "C-HARD-2", "internship_id": "ORG-TECH", "preference_rank": 1},
            ],
        }

        idemp_headers = {**admin_headers, "Idempotency-Key": "idemp-crash-test-001"}
        sub_res = client.post("/api/v1/allocations/runs", json=payload, headers=idemp_headers)
        assert sub_res.status_code == 202
        run_id = sub_res.json()["run_id"]

        # Duplicate submission verifies idempotency
        dup_res = client.post("/api/v1/allocations/runs", json=payload, headers=idemp_headers)
        assert dup_res.status_code == 202
        assert dup_res.json()["run_id"] == run_id

        # 2. Worker 1 claims run at t0
        claim_1 = worker_1.claim_next_run(lease_seconds=30)
        assert claim_1 is not None
        claimed_id_1, token_1 = claim_1
        assert claimed_id_1 == run_id

        # 3. Simulate Worker 1 crashing: time advances past lease expiry (t0 + 35s)
        t_crashed = t0 + timedelta(seconds=35)

        # 4. RecoverySweeper runs and sweeps the expired run back to QUEUED
        swept_ids = sweeper.sweep_expired_runs(now=t_crashed)
        assert run_id in swept_ids

        # 5. Worker 2 claims the recovered run with a NEW, strictly higher fencing token
        claim_2 = worker_2.claim_next_run(lease_seconds=30)
        assert claim_2 is not None
        claimed_id_2, token_2 = claim_2
        assert claimed_id_2 == run_id
        assert token_2 > token_1

        # 6. Crashed Worker 1 attempts to commit with stale token_1 -> rejected with StaleWorkerError!
        with pytest.raises(StaleWorkerError):
            worker_1.execute_run(
                run_id=run_id,
                fencing_token=token_1,  # Superseded token!
                now=t_crashed + timedelta(seconds=5),
                enable_watchdog=False,
            )

        # 7. Worker 2 executes run and commits results atomically
        summary = worker_2.execute_run(
            run_id=run_id,
            fencing_token=token_2,
            enable_watchdog=False,
        )
        assert summary["status"] == "COMPLETED"

        # 8. Check Status via API
        status_res = client.get(f"/api/v1/allocations/runs/{run_id}", headers=admin_headers)
        assert status_res.status_code == 200
        assert status_res.json()["status"] == "COMPLETED"

        # 9. Verify Validation Report explicitly states vertical quota scope
        val_res = client.get(f"/api/v1/allocations/runs/{run_id}/validation", headers=admin_headers)
        assert val_res.status_code == 200
        val_data = val_res.json()
        assert val_data["is_valid"] is True
        assert val_data["is_quota_compliant"] is True
        assert "Vertical Social Category Quotas" in val_data["statutory_reservation_scope"]
        assert "Horizontal reservations" in val_data["statutory_reservation_scope"]

        from src.api.security import Role, create_access_token
        jwt_secret = client.app.state.api_config.jwt_secret_key

        # 10. Multi-Tenant Employer Result Access:
        # Employer ORG-TECH can view results
        emp_token = create_access_token(
            user_id="emp-tech", role=Role.EMPLOYER, organization_id="ORG-TECH", secret_key=jwt_secret
        )
        emp_headers = {"Authorization": f"Bearer {emp_token}"}
        emp_res = client.get(f"/api/v1/allocations/runs/{run_id}/results", headers=emp_headers)
        assert emp_res.status_code == 200
        assert len(emp_res.json()["results"]) == 2

        # Employer ORG-OTHER attempting to view results -> blocked
        other_token = create_access_token(
            user_id="emp-other", role=Role.EMPLOYER, organization_id="ORG-OTHER", secret_key=jwt_secret
        )
        other_emp_headers = {"Authorization": f"Bearer {other_token}"}
        other_emp_res = client.get(f"/api/v1/allocations/runs/{run_id}/results", headers=other_emp_headers)
        assert other_emp_res.status_code == 200
        assert len(other_emp_res.json()["results"]) == 0  # Zero results belonging to ORG-OTHER

        # Employer ORG-OTHER attempting to query ORG-TECH's listings explicitly -> 403 Forbidden
        cross_res = client.get(f"/api/v1/allocations/runs/{run_id}/results?internship_id=ORG-TECH", headers=other_emp_headers)
        assert cross_res.status_code == 403

        # 11. Candidate Privacy Check:
        cand_token = create_access_token(user_id="C-HARD-1", role=Role.APPLICANT, secret_key=jwt_secret)
        cand_headers = {"Authorization": f"Bearer {cand_token}"}
        own_exp = client.get(f"/api/v1/allocations/runs/{run_id}/candidates/C-HARD-1/explanation", headers=cand_headers)
        assert own_exp.status_code == 200
        assert own_exp.json()["candidate_id"] == "C-HARD-1"

        peer_exp = client.get(f"/api/v1/allocations/runs/{run_id}/candidates/C-HARD-2/explanation", headers=cand_headers)
        assert peer_exp.status_code == 403
