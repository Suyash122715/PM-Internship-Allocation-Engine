"""
End-to-End API and Background Worker Integration Test
=====================================================
SIH25033: AI-Based Smart Allocation Engine for PM Internship Scheme

Verifies the complete asynchronous lifecycle:
1. Client submits allocation run via POST /api/v1/allocations/runs.
2. API creates AllocationRun and immutable AllocationSnapshot in database.
3. API status reflects QUEUED/PENDING; results endpoint blocks with 400 RUN_STILL_IN_PROGRESS.
4. Background AllocationWorker claims run using atomic locking and monotonic fencing token.
5. Worker processes full matching pipeline and atomically commits results.
6. API status transitions to COMPLETED.
7. Client successfully retrieves committed results, validation report, and candidate explanations.
"""

from __future__ import annotations
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.database.config import DatabaseConfig, get_session_factory
from src.database.models import Base
from src.api.app import create_app
from src.api.config import APIConfig
from src.workers.allocation_worker import AllocationWorker
from src.allocation.service import AllocationService
from src.models.inference_service import CompatibilityScoringService


@pytest.fixture
def api_worker_env():
    """Sets up an isolated database, API test client, and worker environment."""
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
    worker = AllocationWorker(
        session_factory=Session,
        worker_id="integration-worker-01",
        scoring_service=scoring_service,
        allocation_service=allocation_service,
    )

    yield {
        "client": client,
        "worker": worker,
        "session_factory": Session,
    }

    Base.metadata.drop_all(engine)
    engine.dispose()


class TestApiWorkerEndToEndLifecycle:
    """Verifies end-to-end flow from HTTP submission through background worker execution to results retrieval."""

    def test_full_lifecycle_submission_to_results(self, api_worker_env):
        client = api_worker_env["client"]
        worker = api_worker_env["worker"]
        headers = {"X-API-Key": client.app.state.api_config.admin_api_key}

        # 1. Define complete market state payload
        payload = {
            "scenario_id": "SCEN-E2E-2026",
            "objective_weight_compatibility": 0.5,
            "objective_weight_diversity": 0.3,
            "objective_weight_preference": 0.2,
            "dereservation_mode": "rematch",
            "candidates": [
                {
                    "candidate_id": "CAND-01",
                    "highest_education_level": "GRADUATE_TECHNICAL",
                    "social_category": "GEN",
                    "primary_skills": ["Python", "SQL"],
                    "annual_family_income_inr": 300000.0,
                    "govt_job_family_member": False,
                },
                {
                    "candidate_id": "CAND-02",
                    "highest_education_level": "GRADUATE_TECHNICAL",
                    "social_category": "SC",
                    "primary_skills": ["Python", "Machine Learning"],
                    "annual_family_income_inr": 200000.0,
                    "govt_job_family_member": False,
                },
            ],
            "internships": [
                {
                    "internship_id": "INT-01",
                    "organization_name": "Tech Corp",
                    "min_education_tier": "GRADUATE_TECHNICAL",
                    "total_openings": 2,
                    "required_skills": ["Python"],
                    "social_category_quotas": {"GEN": 1, "SC": 1},
                }
            ],
            "preferences": [
                {"candidate_id": "CAND-01", "internship_id": "INT-01", "preference_rank": 1},
                {"candidate_id": "CAND-02", "internship_id": "INT-01", "preference_rank": 1},
            ],
        }

        # 2. Step 1: Submit run via API
        sub_res = client.post("/api/v1/allocations/runs", json=payload, headers=headers)
        assert sub_res.status_code == 202
        sub_data = sub_res.json()
        run_id = sub_data["run_id"]
        assert sub_data["status"] in ("PENDING", "QUEUED")
        assert f"/api/v1/allocations/runs/{run_id}" in sub_data["status_url"]

        # 3. Step 2: Poll status before worker runs
        status_res = client.get(f"/api/v1/allocations/runs/{run_id}", headers=headers)
        assert status_res.status_code == 200
        assert status_res.json()["status"] in ("PENDING", "QUEUED")

        # 4. Step 3: Verify results are blocked while in progress
        blocked_res = client.get(f"/api/v1/allocations/runs/{run_id}/results", headers=headers)
        assert blocked_res.status_code == 400
        assert blocked_res.json()["error"]["code"] == "RUN_STILL_IN_PROGRESS"

        # 5. Step 4: Worker claims the run from the database
        claim_result = worker.claim_next_run(lease_seconds=30)
        assert claim_result is not None
        claimed_run_id, fencing_token = claim_result
        assert claimed_run_id == run_id
        assert fencing_token is not None

        # 6. Step 5: Worker executes the run and commits results atomically
        execution_summary = worker.execute_run(
            run_id=claimed_run_id,
            fencing_token=fencing_token,
            enable_watchdog=False,  # in-process synchronous execution
        )
        assert execution_summary["status"] == "COMPLETED"

        # 7. Step 6: Poll status after completion
        completed_status_res = client.get(f"/api/v1/allocations/runs/{run_id}", headers=headers)
        assert completed_status_res.status_code == 200
        status_data = completed_status_res.json()
        assert status_data["status"] == "COMPLETED"
        assert status_data["progress_percent"] == 100
        assert status_data["completed_at"] is not None

        # 8. Step 7: Retrieve committed allocation results
        results_res = client.get(f"/api/v1/allocations/runs/{run_id}/results", headers=headers)
        assert results_res.status_code == 200
        results_data = results_res.json()
        assert results_data["run_id"] == run_id
        assert len(results_data["results"]) == 2
        allocated_candidate_ids = {r["candidate_id"] for r in results_data["results"]}
        assert "CAND-01" in allocated_candidate_ids
        assert "CAND-02" in allocated_candidate_ids

        # 9. Step 8: Retrieve candidate explanation
        from src.api.security import Role, create_access_token
        cand_token = create_access_token(
            user_id="CAND-01",
            role=Role.APPLICANT,
            secret_key=client.app.state.api_config.jwt_secret_key,
        )
        cand_headers = {"Authorization": f"Bearer {cand_token}"}
        exp_res = client.get(
            f"/api/v1/allocations/runs/{run_id}/candidates/CAND-01/explanation",
            headers=cand_headers,
        )
        assert exp_res.status_code == 200
        exp_data = exp_res.json()
        assert exp_data["candidate_id"] == "CAND-01"
        assert exp_data["is_matched"] is True
        assert exp_data["assigned_internship_id"] == "INT-01"
        assert "allocated" in exp_data["narrative"].lower() or "matched" in exp_data["narrative"].lower()

        # 10. Step 9: Retrieve validation report
        val_res = client.get(f"/api/v1/allocations/runs/{run_id}/validation", headers=headers)
        assert val_res.status_code == 200
        val_data = val_res.json()
        assert val_data["run_id"] == run_id
        assert val_data["is_valid"] is True
        assert val_data["is_quota_compliant"] is True
        assert val_data["is_stable"] is True
        assert val_data["blocking_pair_count"] == 0
