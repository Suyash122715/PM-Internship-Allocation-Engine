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
from src.api.security import Role, create_access_token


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
            cors_origins=["https://pmis.example.gov.in"],
        )
        assert cfg.env == "production"
        assert cfg.enable_docs is False  # Docs disabled by default in production
        assert cfg.cors_origins == ["https://pmis.example.gov.in"]

    def test_production_startup_rejects_missing_cors_origins(self):
        with pytest.raises(ValueError, match="PMIS_CORS_ORIGINS"):
            APIConfig(
                env="production",
                admin_api_key="strong-production-api-key-at-least-32-chars-long",
                jwt_secret_key="strong-production-jwt-secret-at-least-32-chars",
            )

    def test_cors_rejects_wildcard_and_invalid_origins(self):
        with pytest.raises(ValueError, match="wildcard"):
            APIConfig(
                env="production",
                admin_api_key="strong-production-api-key-at-least-32-chars-long",
                jwt_secret_key="strong-production-jwt-secret-at-least-32-chars",
                cors_origins=["*"],
            )
        with pytest.raises(ValueError, match="invalid origin"):
            APIConfig(
                env="development",
                cors_origins=["not-a-url"],
            )
        with pytest.raises(ValueError, match="must not include a path"):
            APIConfig(
                env="development",
                cors_origins=["https://pmis.example.gov.in/admin"],
            )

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

    yield {"client": client, "run_id": run_id, "jwt_secret": api_cfg.jwt_secret_key, "api_key": api_cfg.admin_api_key}

    Base.metadata.drop_all(engine)
    engine.dispose()


def _jwt_headers(secret: str, role: Role, user_id: str, org_id: str | None = None, ttl: int = 3600) -> dict:
    token = create_access_token(
        user_id=user_id,
        role=role,
        secret_key=secret,
        organization_id=org_id,
        expires_in_seconds=ttl,
    )
    return {"Authorization": f"Bearer {token}"}


class TestMultiTenantEmployerIsolation:
    """Verifies that employers can only view their own organization's records."""

    def test_employer_only_receives_own_internships(self, security_test_db):
        client = security_test_db["client"]
        run_id = security_test_db["run_id"]
        secret = security_test_db["jwt_secret"]

        # Employer Alpha requests results
        headers = _jwt_headers(secret, Role.EMPLOYER, "emp-alpha", "ORG-ALPHA")
        res = client.get(f"/api/v1/allocations/runs/{run_id}/results", headers=headers)
        assert res.status_code == 200
        data = res.json()
        assert len(data["results"]) == 2
        for item in data["results"]:
            assert item["internship_id"] == "ORG-ALPHA"

    def test_employer_cross_tenant_access_rejected(self, security_test_db):
        client = security_test_db["client"]
        run_id = security_test_db["run_id"]
        secret = security_test_db["jwt_secret"]

        # Employer Alpha attempts to query Employer Beta's internship
        headers = _jwt_headers(secret, Role.EMPLOYER, "emp-alpha", "ORG-ALPHA")
        res = client.get(f"/api/v1/allocations/runs/{run_id}/results?internship_id=ORG-BETA", headers=headers)
        assert res.status_code == 403
        assert "belonging to another organization" in res.json()["error"]["message"]

    def test_employer_without_organization_id_rejected(self, security_test_db):
        client = security_test_db["client"]
        run_id = security_test_db["run_id"]
        secret = security_test_db["jwt_secret"]

        # Employer without organization_id claim
        headers = _jwt_headers(secret, Role.EMPLOYER, "emp-no-org", None)
        res = client.get(f"/api/v1/allocations/runs/{run_id}/results", headers=headers)
        assert res.status_code == 403
        assert "lacks organization_id context" in res.json()["error"]["message"]


class TestApplicantPrivacyIsolation:
    """Verifies candidate explanation privacy boundaries."""

    def test_applicant_cannot_access_peer_candidate_explanation(self, security_test_db):
        client = security_test_db["client"]
        run_id = security_test_db["run_id"]
        secret = security_test_db["jwt_secret"]

        # Applicant C-ALPHA-1 attempts to read C-BETA-1
        headers = _jwt_headers(secret, Role.APPLICANT, "C-ALPHA-1")
        res = client.get(
            f"/api/v1/allocations/runs/{run_id}/candidates/C-BETA-1/explanation",
            headers=headers,
        )
        assert res.status_code == 403
        assert "not authorized" in res.json()["error"]["message"]

    def test_applicant_can_access_own_candidate_explanation(self, security_test_db):
        client = security_test_db["client"]
        run_id = security_test_db["run_id"]
        secret = security_test_db["jwt_secret"]

        headers = _jwt_headers(secret, Role.APPLICANT, "C-ALPHA-1")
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
        secret = security_test_db["jwt_secret"]

        headers = _jwt_headers(secret, Role.EMPLOYER, "emp-alpha", "ORG-ALPHA")
        res = client.get(
            f"/api/v1/allocations/runs/{run_id}/candidates/C-ALPHA-1/explanation",
            headers=headers,
        )
        assert res.status_code == 403


class TestCryptographicAuthenticationAndRoleElevationPrevention:
    """Proves clients cannot self-assign roles, tamper with JWTs, or elevate privileges."""

    def test_unsigned_role_headers_rejected(self, security_test_db):
        client = security_test_db["client"]
        run_id = security_test_db["run_id"]
        res = client.get(
            f"/api/v1/allocations/runs/{run_id}",
            headers={"X-User-Role": "SCHEME_ADMIN", "X-User-Id": "attacker"},
        )
        assert res.status_code == 401

    def test_unsigned_legacy_bearer_colon_token_rejected(self, security_test_db):
        client = security_test_db["client"]
        run_id = security_test_db["run_id"]
        res = client.get(
            f"/api/v1/allocations/runs/{run_id}",
            headers={"Authorization": "Bearer SCHEME_ADMIN:attacker:ORG-ALPHA"},
        )
        assert res.status_code == 401

    def test_tampered_jwt_signature_rejected(self, security_test_db):
        client = security_test_db["client"]
        run_id = security_test_db["run_id"]
        secret = security_test_db["jwt_secret"]
        token = create_access_token(user_id="C-ALPHA-1", role=Role.APPLICANT, secret_key=secret)
        header_b64, _payload_b64, sig_b64 = token.split(".")
        import base64, json, time
        forged_payload = base64.urlsafe_b64encode(
            json.dumps({"sub": "attacker", "role": "SCHEME_ADMIN", "exp": int(time.time()) + 3600}).encode()
        ).rstrip(b"=").decode()
        tampered = f"{header_b64}.{forged_payload}.{sig_b64}"
        res = client.get(
            f"/api/v1/allocations/runs/{run_id}",
            headers={"Authorization": f"Bearer {tampered}"},
        )
        assert res.status_code == 401

    def test_expired_jwt_rejected(self, security_test_db):
        client = security_test_db["client"]
        run_id = security_test_db["run_id"]
        secret = security_test_db["jwt_secret"]
        import base64, hashlib, hmac, json, time
        header_b64 = base64.urlsafe_b64encode(b'{"alg":"HS256","typ":"JWT"}').rstrip(b"=").decode()
        payload_b64 = base64.urlsafe_b64encode(
            json.dumps({"sub": "admin", "role": "SCHEME_ADMIN", "exp": int(time.time()) - 10}).encode()
        ).rstrip(b"=").decode()
        sig = hmac.new(secret.encode(), f"{header_b64}.{payload_b64}".encode(), hashlib.sha256).digest()
        sig_b64 = base64.urlsafe_b64encode(sig).rstrip(b"=").decode()
        res = client.get(
            f"/api/v1/allocations/runs/{run_id}",
            headers={"Authorization": f"Bearer {header_b64}.{payload_b64}.{sig_b64}"},
        )
        assert res.status_code == 401

    def test_non_admin_cannot_mint_elevated_token(self, security_test_db):
        client = security_test_db["client"]
        secret = security_test_db["jwt_secret"]
        for role in (Role.APPLICANT, Role.EMPLOYER, Role.SYSTEM_AUDITOR):
            headers = _jwt_headers(secret, role, "user-1", "ORG-ALPHA" if role == Role.EMPLOYER else None)
            res = client.post(
                "/api/v1/auth/token",
                json={"user_id": "attacker", "role": "SCHEME_ADMIN"},
                headers=headers,
            )
            assert res.status_code == 403

    def test_admin_api_key_can_mint_scoped_jwt_and_verify_whoami(self, security_test_db):
        client = security_test_db["client"]
        api_key = security_test_db["api_key"]
        res = client.post(
            "/api/v1/auth/token",
            json={"user_id": "emp-alpha", "role": "EMPLOYER", "organization_id": "ORG-ALPHA"},
            headers={"X-API-Key": api_key},
        )
        assert res.status_code == 200
        token = res.json()["access_token"]
        me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert me.status_code == 200
        assert me.json() == {"user_id": "emp-alpha", "role": "EMPLOYER", "organization_id": "ORG-ALPHA"}


class TestCorsAllowlistEnforcement:
    """Verifies CORS middleware allows configured origins and rejects untrusted origins."""

    def test_cors_allows_configured_origin_and_rejects_untrusted_origin(self):
        engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
            future=True,
        )
        Base.metadata.create_all(engine)
        Session = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

        cfg = APIConfig(
            env="production",
            database_url="sqlite:///:memory:",
            admin_api_key="strong-production-api-key-at-least-32-chars-long",
            jwt_secret_key="strong-production-jwt-secret-at-least-32-chars",
            cors_origins=["https://pmis.example.gov.in"],
        )
        app = create_app(api_config=cfg, session_factory=Session)
        client = TestClient(app)

        allowed_res = client.options(
            "/health",
            headers={
                "Origin": "https://pmis.example.gov.in",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert allowed_res.status_code == 200
        assert allowed_res.headers.get("access-control-allow-origin") == "https://pmis.example.gov.in"

        rejected_res = client.options(
            "/health",
            headers={
                "Origin": "https://evil-attacker.example.com",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert rejected_res.headers.get("access-control-allow-origin") is None

        Base.metadata.drop_all(engine)
        engine.dispose()
