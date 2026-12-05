"""
Unit and Contract Tests for PMIS M6 Stage 3.1.3 REST API Service
=================================================================
SIH25033: AI-Based Smart Allocation Engine for PM Internship Scheme

Covers:
1. Health and OpenAPI specification routes.
2. Authentication and Role-Based Access Control (RBAC).
3. Run submission schema validation and idempotency handling.
4. Run lookup, progress tracking, and not-found handling.
5. Lifecycle-gated result access (unavailable before completion, available after).
6. Candidate privacy boundaries on personalized explanation endpoints.
7. Validation audit report retrieval.
"""

from __future__ import annotations
import uuid
from datetime import datetime, timezone, timedelta
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.database.config import DatabaseConfig, get_session_factory
from src.database.models import (
    Base,
    AllocationRun,
    AllocationSnapshot,
    AllocationResult,
    CandidateExplanationRecord,
    ValidationReportRecord,
    utc_now,
    generate_uuid,
)
from src.database.repository import AllocationRepository
from src.api.app import create_app
from src.api.config import APIConfig


@pytest.fixture
def test_db():
    """Initializes an in-memory SQLite database and test client."""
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

    yield {"client": client, "session_factory": Session, "engine": engine}

    Base.metadata.drop_all(engine)
    engine.dispose()


class TestApiHealthAndDocs:
    """Verifies service health probes and OpenAPI documentation generation."""

    def test_root_health_check(self, test_db):
        client = test_db["client"]
        res = client.get("/health")
        assert res.status_code == 200
        data = res.json()
        assert data["status"] == "HEALTHY"
        assert data["database_connected"] is True
        assert "timestamp" in data

    def test_v1_health_check(self, test_db):
        client = test_db["client"]
        res = client.get("/api/v1/health")
        assert res.status_code == 200
        data = res.json()
        assert data["status"] == "HEALTHY"
        assert data["database_connected"] is True

    def test_openapi_spec_generated(self, test_db):
        client = test_db["client"]
        res = client.get("/openapi.json")
        assert res.status_code == 200
        spec = res.json()
        assert "paths" in spec
        assert "/api/v1/allocations/runs" in spec["paths"]
        assert "/api/v1/allocations/runs/{run_id}" in spec["paths"]
        assert "/api/v1/allocations/runs/{run_id}/results" in spec["paths"]


def _jwt_headers(client, role_str: str, user_id: str = "test-user", org_id: str | None = None) -> dict:
    from src.api.security import Role, create_access_token
    token = create_access_token(
        user_id=user_id,
        role=Role(role_str),
        secret_key=client.app.state.api_config.jwt_secret_key,
        organization_id=org_id,
    )
    return {"Authorization": f"Bearer {token}"}


class TestApiAuthenticationAndRbac:
    """Verifies that all endpoints enforce role-based access control and reject invalid auth."""

    def test_submit_run_requires_auth(self, test_db):
        client = test_db["client"]
        res = client.post("/api/v1/allocations/runs", json={"scenario_id": "TEST"})
        assert res.status_code == 401
        assert "Missing authentication" in res.json()["error"]["message"]

    def test_submit_run_forbidden_for_applicant(self, test_db):
        client = test_db["client"]
        headers = _jwt_headers(client, "APPLICANT", "cand-001")
        res = client.post("/api/v1/allocations/runs", json={"scenario_id": "TEST"}, headers=headers)
        assert res.status_code == 403
        assert "does not have required permissions" in res.json()["error"]["message"]

    def test_submit_run_forbidden_for_employer(self, test_db):
        client = test_db["client"]
        headers = _jwt_headers(client, "EMPLOYER", "emp-001")
        res = client.post("/api/v1/allocations/runs", json={"scenario_id": "TEST"}, headers=headers)
        assert res.status_code == 403

    def test_submit_run_allowed_for_scheme_admin(self, test_db):
        client = test_db["client"]
        headers = _jwt_headers(client, "SCHEME_ADMIN", "admin-1")
        payload = {
            "scenario_id": "SCEN-TEST-2026",
            "objective_weight_compatibility": 0.5,
            "objective_weight_diversity": 0.3,
            "objective_weight_preference": 0.2,
        }
        res = client.post("/api/v1/allocations/runs", json=payload, headers=headers)
        assert res.status_code == 202
        data = res.json()
        assert data["status"] in ("PENDING", "QUEUED")
        assert "run_id" in data

    def test_submit_run_allowed_via_api_key(self, test_db):
        client = test_db["client"]
        headers = {"X-API-Key": client.app.state.api_config.admin_api_key}
        payload = {
            "scenario_id": "SCEN-APIKEY-TEST",
            "objective_weight_compatibility": 0.5,
            "objective_weight_diversity": 0.3,
            "objective_weight_preference": 0.2,
        }
        res = client.post("/api/v1/allocations/runs", json=payload, headers=headers)
        assert res.status_code == 202
        assert "run_id" in res.json()


class TestRunSubmissionValidationAndIdempotency:
    """Verifies payload validation constraints and idempotency guarantees."""

    def test_invalid_weights_sum_rejected(self, test_db):
        client = test_db["client"]
        headers = _jwt_headers(client, "SCHEME_ADMIN")
        payload = {
            "scenario_id": "SCEN-INVALID",
            "objective_weight_compatibility": 0.6,
            "objective_weight_diversity": 0.6,
            "objective_weight_preference": 0.2,  # sum = 1.4 != 1.0
        }
        res = client.post("/api/v1/allocations/runs", json=payload, headers=headers)
        assert res.status_code == 422
        assert res.json()["error"]["code"] == "VALIDATION_ERROR"

    def test_invalid_dereservation_mode_rejected(self, test_db):
        client = test_db["client"]
        headers = _jwt_headers(client, "SCHEME_ADMIN")
        for bad_mode in ("unsupported_mode", "local_refill", "full_rematch"):
            payload = {
                "scenario_id": "SCEN-INVALID",
                "dereservation_mode": bad_mode,
                "objective_weight_compatibility": 0.5,
                "objective_weight_diversity": 0.3,
                "objective_weight_preference": 0.2,
            }
            res = client.post("/api/v1/allocations/runs", json=payload, headers=headers)
            assert res.status_code == 422
            assert res.json()["error"]["code"] == "VALIDATION_ERROR"

    def test_idempotent_submission_returns_same_run(self, test_db):
        client = test_db["client"]
        headers = {**_jwt_headers(client, "SCHEME_ADMIN"), "Idempotency-Key": "unique-idemp-key-12345"}
        payload = {
            "scenario_id": "SCEN-IDEMP",
            "objective_weight_compatibility": 0.5,
            "objective_weight_diversity": 0.3,
            "objective_weight_preference": 0.2,
        }
        # First submission
        res1 = client.post("/api/v1/allocations/runs", json=payload, headers=headers)
        assert res1.status_code == 202
        run_id_1 = res1.json()["run_id"]

        # Duplicate submission with same Idempotency-Key
        res2 = client.post("/api/v1/allocations/runs", json=payload, headers=headers)
        assert res2.status_code == 202
        run_id_2 = res2.json()["run_id"]

        # Must return identical run_id without duplicate run creation
        assert run_id_1 == run_id_2


class TestRunStatusAndLookup:
    """Verifies run lookup, progress calculation, and 404 responses."""

    def test_get_existing_run_status(self, test_db):
        client = test_db["client"]
        headers = _jwt_headers(client, "SCHEME_ADMIN")
        payload = {
            "scenario_id": "SCEN-STATUS-TEST",
            "objective_weight_compatibility": 0.5,
            "objective_weight_diversity": 0.3,
            "objective_weight_preference": 0.2,
        }
        submit_res = client.post("/api/v1/allocations/runs", json=payload, headers=headers)
        run_id = submit_res.json()["run_id"]

        # Query status
        res = client.get(f"/api/v1/allocations/runs/{run_id}", headers=headers)
        assert res.status_code == 200
        data = res.json()
        assert data["run_id"] == run_id
        assert data["status"] in ("PENDING", "QUEUED")
        assert data["progress_percent"] in (5, 10)
        assert "submitted_at" in data

    def test_get_nonexistent_run_returns_404(self, test_db):
        client = test_db["client"]
        headers = _jwt_headers(client, "SCHEME_ADMIN")
        res = client.get("/api/v1/allocations/runs/non-existent-uuid-99999", headers=headers)
        assert res.status_code == 404
        assert res.json()["error"]["code"] == "RUN_NOT_FOUND"


class TestLifecycleGatedResultAccess:
    """Verifies that allocation results are unavailable before completion and accessible once committed."""

    def test_results_unavailable_while_run_is_pending_or_running(self, test_db):
        client = test_db["client"]
        headers = _jwt_headers(client, "SCHEME_ADMIN")
        # Create a run in PENDING status
        submit_res = client.post(
            "/api/v1/allocations/runs",
            json={
                "scenario_id": "SCEN-IN-PROGRESS",
                "objective_weight_compatibility": 0.5,
                "objective_weight_diversity": 0.3,
                "objective_weight_preference": 0.2,
            },
            headers=headers,
        )
        run_id = submit_res.json()["run_id"]

        # Attempt to fetch results
        res = client.get(f"/api/v1/allocations/runs/{run_id}/results", headers=headers)
        assert res.status_code == 400
        assert res.json()["error"]["code"] == "RUN_STILL_IN_PROGRESS"

    def test_results_available_after_run_completion(self, test_db):
        client = test_db["client"]
        Session = test_db["session_factory"]
        admin_headers = _jwt_headers(client, "SCHEME_ADMIN")

        # Manually insert a completed run with results in the test database
        with Session() as session:
            run_id = "test-completed-run-1"
            run = AllocationRun(
                run_id=run_id,
                status="COMPLETED",
                completed_at=utc_now(),
                summary_statistics={"total_candidates": 2, "matched_candidates": 2, "unmatched_candidates": 0},
            )
            session.add(run)

            # Add two results
            r1 = AllocationResult(
                run_id=run_id,
                candidate_id="C-1",
                internship_id="I-101",
                allocated_category="GEN",
                is_reassigned=False,
            )
            r2 = AllocationResult(
                run_id=run_id,
                candidate_id="C-2",
                internship_id="I-102",
                allocated_category="SC",
                is_reassigned=False,
            )
            session.add_all([r1, r2])
            session.commit()

        # Query results
        res = client.get(f"/api/v1/allocations/runs/{run_id}/results", headers=admin_headers)
        assert res.status_code == 200
        data = res.json()
        assert data["run_id"] == run_id
        assert len(data["results"]) == 2
        assert data["pagination"]["total_records"] == 2
        assert data["pagination"]["current_page"] == 1

        # Test filtering by internship_id
        res_filter = client.get(
            f"/api/v1/allocations/runs/{run_id}/results?internship_id=I-101",
            headers=admin_headers,
        )
        assert res_filter.status_code == 200
        filter_data = res_filter.json()
        assert len(filter_data["results"]) == 1
        assert filter_data["results"][0]["internship_id"] == "I-101"


class TestCandidateExplanationPrivacy:
    """Verifies that applicants can only access their own explanations while admins can access all."""

    def test_applicant_cannot_access_other_candidate_explanation(self, test_db):
        client = test_db["client"]
        Session = test_db["session_factory"]

        with Session() as session:
            run_id = "test-run-exp-1"
            run = AllocationRun(run_id=run_id, status="COMPLETED")
            session.add(run)
            exp = CandidateExplanationRecord(
                run_id=run_id,
                candidate_id="C-TARGET",
                allocated_internship_id="I-50",
                preference_rank=1,
                narrative="Matched to 1st choice.",
            )
            session.add(exp)
            session.commit()

        # Applicant C-INTRUDER attempts to access C-TARGET
        headers = _jwt_headers(client, "APPLICANT", "C-INTRUDER")
        res = client.get(
            f"/api/v1/allocations/runs/{run_id}/candidates/C-TARGET/explanation",
            headers=headers,
        )
        assert res.status_code == 403
        assert "not authorized" in res.json()["error"]["message"]

    def test_applicant_can_access_own_explanation(self, test_db):
        client = test_db["client"]
        Session = test_db["session_factory"]

        with Session() as session:
            run_id = "test-run-exp-2"
            run = AllocationRun(run_id=run_id, status="COMPLETED")
            session.add(run)
            exp = CandidateExplanationRecord(
                run_id=run_id,
                candidate_id="C-SELF",
                allocated_internship_id="I-99",
                preference_rank=2,
                narrative="Matched to 2nd choice under Open Merit.",
            )
            session.add(exp)
            session.commit()

        # Applicant C-SELF accesses own record
        headers = _jwt_headers(client, "APPLICANT", "C-SELF")
        res = client.get(
            f"/api/v1/allocations/runs/{run_id}/candidates/C-SELF/explanation",
            headers=headers,
        )
        assert res.status_code == 200
        data = res.json()
        assert data["candidate_id"] == "C-SELF"
        assert data["is_matched"] is True
        assert data["assigned_internship_id"] == "I-99"
        assert "2nd choice" in data["narrative"]

    def test_admin_can_access_any_candidate_explanation(self, test_db):
        client = test_db["client"]
        Session = test_db["session_factory"]

        with Session() as session:
            run_id = "test-run-exp-3"
            run = AllocationRun(run_id=run_id, status="COMPLETED")
            session.add(run)
            exp = CandidateExplanationRecord(
                run_id=run_id,
                candidate_id="C-ANY",
                allocated_internship_id=None,
                preference_rank=None,
                narrative="Unmatched due to capacity limits.",
            )
            session.add(exp)
            session.commit()

        headers = _jwt_headers(client, "SCHEME_ADMIN")
        res = client.get(
            f"/api/v1/allocations/runs/{run_id}/candidates/C-ANY/explanation",
            headers=headers,
        )
        assert res.status_code == 200
        assert res.json()["is_matched"] is False


class TestValidationReportEndpoint:
    """Verifies that mathematical stability and compliance audits can be retrieved."""

    def test_get_validation_report_for_completed_run(self, test_db):
        client = test_db["client"]
        Session = test_db["session_factory"]

        with Session() as session:
            run_id = "test-run-val-1"
            run = AllocationRun(run_id=run_id, status="COMPLETED")
            session.add(run)
            val = ValidationReportRecord(
                run_id=run_id,
                is_valid=True,
                is_quota_compliant=True,
                is_stable=True,
                has_blocking_pairs=False,
                blocking_pair_count=0,
                quota_violations_count=0,
                validation_details={"tested_pairs": 50},
            )
            session.add(val)
            session.commit()

        headers = _jwt_headers(client, "SCHEME_ADMIN")
        res = client.get(f"/api/v1/allocations/runs/{run_id}/validation", headers=headers)
        assert res.status_code == 200
        data = res.json()
        assert data["run_id"] == run_id
        assert data["is_valid"] is True
        assert data["is_stable"] is True
        assert data["blocking_pair_count"] == 0
