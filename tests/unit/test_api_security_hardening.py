"""
Security Hardening Tests for PMIS M6 Stage 3.1.4
================================================
SIH25033: AI-Based Smart Allocation Engine for PM Internship Scheme

Tests:
1. Production secret requirements (rejects insecure/default/short secrets).
2. Development/test environment tolerance.
3. Multi-tenant employer isolation on results endpoints.
4. Cross-applicant isolation on explanation endpoints.
5. Role enforcement across all endpoints.
"""

from __future__ import annotations
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.database.models import (
    Base,
    AllocationRun,
    AllocationResult,
    CandidateExplanationRecord,
    utc_now,
)
from src.api.app import create_app
from src.api.config import APIConfig


class TestProductionSecretsEnforcement:
    """Verifies that production mode rejects insecure or default secrets."""

    def test_production_startup_rejects_default_admin_secret(self):
        with pytest.raises(ValueError, match="Production startup rejected: PMIS_ADMIN_API_KEY"):
            APIConfig(
                env="production",
                admin_api_key="pmis-admin-secret-key",  # Known insecure key
                jwt_secret_key="a" * 32,
            )

    def test_production_startup_rejects_short_jwt_secret(self):
        with pytest.raises(ValueError, match="Production startup rejected: PMIS_JWT_SECRET"):
            APIConfig(
                env="production",
                admin_api_key="b" * 32,
                jwt_secret_key="too-short-key",
            )

    def test_production_startup_succeeds_with_strong_secrets(self):
        cfg = APIConfig(
            env="production",
            admin_api_key="strong-production-api-key-at-least-32-chars-long",
            jwt_secret_key="strong-production-jwt-secret-at-least-32-chars",
        )
        assert cfg.env == "production"
        assert cfg.enable_docs is False  # Docs disabled by default in production

    def test_development_mode_allows_test_keys(self):
        cfg = APIConfig(env="development")
        assert cfg.admin_api_key == "test-admin-key"
        assert cfg.enable_docs is True


@pytest.fixture
def security_test_db():
    """Sets up an isolated SQLite database populated with multi-tenant data."""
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

    # Seed run and results
    with Session() as session:
        run_id = "run-sec-test-1"
        run = AllocationRun(run_id=run_id, status="COMPLETED", completed_at=utc_now())
        session.add(run)

        # Employer 1 results (Org: ORG-ALPHA)
        r1 = AllocationResult(run_id=run_id, candidate_id="C-ALPHA-1", internship_id="ORG-ALPHA", allocated_category="GEN")
        r2 = AllocationResult(run_id=run_id, candidate_id="C-ALPHA-2", internship_id="ORG-ALPHA", allocated_category="SC")

        # Employer 2 results (Org: ORG-BETA)
        r3 = AllocationResult(run_id=run_id, candidate_id="C-BETA-1", internship_id="ORG-BETA", allocated_category="GEN")

        # Explanations
        e1 = CandidateExplanationRecord(run_id=run_id, candidate_id="C-ALPHA-1", allocated_internship_id="ORG-ALPHA", preference_rank=1, narrative="Matched to Alpha")
        e2 = CandidateExplanationRecord(run_id=run_id, candidate_id="C-BETA-1", allocated_internship_id="ORG-BETA", preference_rank=1, narrative="Matched to Beta")

        session.add_all([r1, r2, r3, e1, e2])
        session.commit()

    yield {"client": client, "run_id": run_id}

    Base.metadata.drop_all(engine)
    engine.dispose()


class TestMultiTenantEmployerIsolation:
    """Verifies that employers can only view their own organization's records."""

    def test_employer_only_receives_own_internships(self, security_test_db):
        client = security_test_db["client"]
        run_id = security_test_db["run_id"]

        # Employer Alpha requests results
        headers = {"X-User-Role": "EMPLOYER", "X-User-Id": "emp-alpha", "X-Organization-Id": "ORG-ALPHA"}
        res = client.get(f"/api/v1/allocations/runs/{run_id}/results", headers=headers)
        assert res.status_code == 200
        data = res.json()
        assert len(data["results"]) == 2
        for item in data["results"]:
            assert item["internship_id"] == "ORG-ALPHA"

    def test_employer_cross_tenant_access_rejected(self, security_test_db):
        client = security_test_db["client"]
        run_id = security_test_db["run_id"]

        # Employer Alpha attempts to query Employer Beta's internship
        headers = {"X-User-Role": "EMPLOYER", "X-User-Id": "emp-alpha", "X-Organization-Id": "ORG-ALPHA"}
        res = client.get(f"/api/v1/allocations/runs/{run_id}/results?internship_id=ORG-BETA", headers=headers)
        assert res.status_code == 403
        assert "belonging to another organization" in res.json()["error"]["message"]

    def test_employer_without_organization_id_rejected(self, security_test_db):
        client = security_test_db["client"]
        run_id = security_test_db["run_id"]

        # Employer without X-Organization-Id
        headers = {"X-User-Role": "EMPLOYER", "X-User-Id": "emp-no-org"}
        res = client.get(f"/api/v1/allocations/runs/{run_id}/results", headers=headers)
        assert res.status_code == 403
        assert "lacks organization_id context" in res.json()["error"]["message"]


class TestApplicantPrivacyIsolation:
    """Verifies candidate explanation privacy boundaries."""

    def test_applicant_cannot_access_peer_candidate_explanation(self, security_test_db):
        client = security_test_db["client"]
        run_id = security_test_db["run_id"]

        # Applicant C-ALPHA-1 attempts to read C-BETA-1
        headers = {"X-User-Role": "APPLICANT", "X-User-Id": "C-ALPHA-1"}
        res = client.get(
            f"/api/v1/allocations/runs/{run_id}/candidates/C-BETA-1/explanation",
            headers=headers,
        )
        assert res.status_code == 403
        assert "not authorized" in res.json()["error"]["message"]

    def test_applicant_can_access_own_candidate_explanation(self, security_test_db):
        client = security_test_db["client"]
        run_id = security_test_db["run_id"]

        headers = {"X-User-Role": "APPLICANT", "X-User-Id": "C-ALPHA-1"}
        res = client.get(
            f"/api/v1/allocations/runs/{run_id}/candidates/C-ALPHA-1/explanation",
            headers=headers,
        )
        assert res.status_code == 200
        data = res.json()
        assert data["candidate_id"] == "C-ALPHA-1"
        assert data["assigned_internship_id"] == "ORG-ALPHA"

    def test_employer_cannot_access_candidate_explanations(self, security_test_db):
        client = security_test_db["client"]
        run_id = security_test_db["run_id"]

        headers = {"X-User-Role": "EMPLOYER", "X-User-Id": "emp-alpha", "X-Organization-Id": "ORG-ALPHA"}
        res = client.get(
            f"/api/v1/allocations/runs/{run_id}/candidates/C-ALPHA-1/explanation",
            headers=headers,
        )
        assert res.status_code == 403
