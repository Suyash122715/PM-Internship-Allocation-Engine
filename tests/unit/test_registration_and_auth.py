"""
Batch 12B.1 — Real Candidate & Company Registration, Login & Approval Tests
==========================================================================
Verifies Alembic migration e9f3a5b2d418, transactional registration, PBKDF2
password hashing, JWT login, privilege-escalation blocking, company approval
gating, and cross-organization isolation.
"""

from __future__ import annotations

import os
import tempfile

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.api.app import create_app
from src.api.config import APIConfig
from src.api.security import Role, create_access_token
from src.database.models import Base, Organization, StudentProfile, UserAccount


def _auth_header(secret: str, role: Role, user_id: str, org_id: str | None = None) -> dict:
    tok = create_access_token(
        user_id=user_id,
        role=role,
        secret_key=secret,
        organization_id=org_id,
    )
    return {"Authorization": f"Bearer {tok}"}


@pytest.fixture
def auth_app():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    cfg = APIConfig(database_url="sqlite:///:memory:", env="development", enable_docs=True)
    app = create_app(api_config=cfg, session_factory=Session)
    client = TestClient(app)

    yield {
        "client": client,
        "Session": Session,
        "secret": cfg.jwt_secret_key,
        "api_key": cfg.admin_api_key,
    }

    Base.metadata.drop_all(engine)
    engine.dispose()


def _candidate_payload(**overrides):
    data = {
        "full_name": "Aarav Verma",
        "email": "Aarav.Verma@Example.EDU.in",
        "password": "Password123",
        "confirm_password": "Password123",
        "phone_number": "+91 9876543210",
        "college_university": "Pune Institute of Technology",
        "degree_name": "B.Tech",
        "branch": "Computer Science",
        "graduation_year": 2025,
    }
    data.update(overrides)
    return data


def _company_payload(**overrides):
    data = {
        "company_name": "Acme Robotics Pvt Ltd",
        "official_email": "HR@AcmeRobotics.in",
        "password": "Password123",
        "confirm_password": "Password123",
        "contact_person": "Priya Sharma",
        "phone_number": "+91 9811122233",
        "industry": "Industrial Automation",
        "website": "https://acmerobotics.in",
        "description": "Industrial robotics and manufacturing automation firm.",
    }
    data.update(overrides)
    return data


class TestAlembicRegistrationMigration:
    def test_alembic_e9f3a5b2d418_preserves_existing_students_and_downgrades(self):
        tmp = tempfile.NamedTemporaryFile(suffix="_alembic_12b1.db", delete=False)
        db_path = tmp.name
        tmp.close()

        prev_db_url = os.environ.get("DATABASE_URL")
        db_url = f"sqlite:///{db_path.replace(os.sep, '/')}"
        os.environ["DATABASE_URL"] = db_url
        try:
            alembic_cfg = Config("alembic.ini")
            command.upgrade(alembic_cfg, "d8e2f4a1c309")

            engine = create_engine(db_url, future=True)
            with engine.begin() as conn:
                conn.execute(
                    text(
                        "INSERT INTO student_profiles "
                        "(student_id, full_name, age, annual_family_income_inr, "
                        "govt_job_family_member, highest_education_level, institution_type, "
                        "social_category, willing_to_relocate, primary_skills, experience_months, "
                        "created_at, updated_at) "
                        "VALUES ('STU-PRE-12B1', 'Pre Existing Student', 22, 350000, 0, "
                        "'Graduate_Technical', 'Normal', 'GEN', 1, '[]', 0, "
                        "CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
                    )
                )
            engine.dispose()

            command.upgrade(alembic_cfg, "head")
            engine = create_engine(db_url, future=True)
            insp = inspect(engine)
            assert "organizations" in insp.get_table_names()
            assert "user_accounts" in insp.get_table_names()
            with engine.connect() as conn:
                row = conn.execute(
                    text(
                        "SELECT full_name, age, profile_completed "
                        "FROM student_profiles WHERE student_id = 'STU-PRE-12B1'"
                    )
                ).fetchone()
            assert row is not None
            assert row[0] == "Pre Existing Student"
            assert row[1] == 22
            assert int(row[2]) == 1
            engine.dispose()

            command.downgrade(alembic_cfg, "d8e2f4a1c309")
            engine = create_engine(db_url, future=True)
            insp_after_down = inspect(engine)
            assert "organizations" not in insp_after_down.get_table_names()
            assert "user_accounts" not in insp_after_down.get_table_names()
            with engine.connect() as conn:
                row_down = conn.execute(
                    text(
                        "SELECT full_name, age "
                        "FROM student_profiles WHERE student_id = 'STU-PRE-12B1'"
                    )
                ).fetchone()
            assert row_down == ("Pre Existing Student", 22)
            engine.dispose()

            command.upgrade(alembic_cfg, "head")
        finally:
            if prev_db_url is None:
                os.environ.pop("DATABASE_URL", None)
            else:
                os.environ["DATABASE_URL"] = prev_db_url
            if os.path.exists(db_path):
                try:
                    os.remove(db_path)
                except OSError:
                    pass


class TestCandidateRegistrationAndLogin:
    def test_candidate_registration_persists_user_and_profile_without_exposing_secrets(self, auth_app):
        client = auth_app["client"]
        Session = auth_app["Session"]

        resp = client.post("/api/v1/auth/register/candidate", json=_candidate_payload())
        assert resp.status_code == 201, resp.text
        body = resp.json()
        assert body["email"] == "aarav.verma@example.edu.in"
        assert body["role"] == "APPLICANT"
        assert body["account_status"] == "ACTIVE"
        assert body["profile_completed"] is False
        assert "password" not in body
        assert "password_hash" not in body

        with Session() as db:
            account = db.execute(
                select(UserAccount).where(UserAccount.email == "aarav.verma@example.edu.in")
            ).scalar_one()
            assert account.password_hash.startswith("pbkdf2_sha256$600000$")
            assert "Password123" not in account.password_hash

            profile = db.execute(
                select(StudentProfile).where(StudentProfile.student_id == account.user_id)
            ).scalar_one()
            assert profile.college_university == "Pune Institute of Technology"
            assert profile.degree_name == "B.Tech"
            assert profile.branch == "Computer Science"
            assert profile.graduation_year == 2025
            assert profile.profile_completed is False
            assert profile.age is None

        # Duplicate normalized email rejected
        dup_resp = client.post(
            "/api/v1/auth/register/candidate",
            json=_candidate_payload(email="aarav.verma@example.edu.in"),
        )
        assert dup_resp.status_code == 409
        assert dup_resp.json()["error"]["code"] == "DUPLICATE_EMAIL"

        # Login with registered email + password
        login_resp = client.post(
            "/api/v1/auth/login",
            json={"email": "aarav.verma@example.edu.in", "password": "Password123"},
        )
        assert login_resp.status_code == 200, login_resp.text
        login_data = login_resp.json()
        assert login_data["role"] == "APPLICANT"
        assert login_data["user_id"] == body["user_id"]
        assert "password" not in login_data
        assert "password_hash" not in login_data

        token_headers = {"Authorization": f"Bearer {login_data['access_token']}"}
        me_resp = client.get("/api/v1/auth/me", headers=token_headers)
        assert me_resp.status_code == 200
        assert me_resp.json()["role"] == "APPLICANT"

        profile_resp = client.get("/api/v1/students/me/profile", headers=token_headers)
        assert profile_resp.status_code == 200
        assert profile_resp.json()["profile_completed"] is False
        assert profile_resp.json()["age"] is None

        # Candidate finishes statutory onboarding profile
        put_resp = client.put(
            "/api/v1/students/me/profile",
            headers=token_headers,
            json={
                "full_name": "Aarav Verma",
                "age": 22,
                "annual_family_income_inr": 350000,
                "govt_job_family_member": False,
                "prior_nats_naps": False,
                "active_govt_skill_training": False,
                "highest_education_level": "Graduate_Technical",
                "institution_type": "Normal",
                "degree_name": "B.Tech",
                "social_category": "GEN",
                "home_state": "Maharashtra",
                "home_district": "Pune",
                "willing_to_relocate": True,
                "primary_skills": ["Python", "SQL"],
                "experience_months": 3,
                "gpa_or_percentage": 82.5,
                "role_family_preference": "Data",
            },
        )
        assert put_resp.status_code == 200, put_resp.text
        assert put_resp.json()["profile_completed"] is True
        assert put_resp.json()["statutory_eligible"] is True

        # Wrong password rejected
        bad_login = client.post(
            "/api/v1/auth/login",
            json={"email": "aarav.verma@example.edu.in", "password": "WrongPassword1"},
        )
        assert bad_login.status_code == 401
        assert bad_login.json()["error"]["code"] == "INVALID_CREDENTIALS"

    def test_candidate_validation_and_privilege_escalation_blocked(self, auth_app):
        client = auth_app["client"]

        assert (
            client.post("/api/v1/auth/register/candidate", json=_candidate_payload(email="not-an-email")).status_code
            == 422
        )
        assert (
            client.post("/api/v1/auth/register/candidate", json=_candidate_payload(password="weak")).status_code == 422
        )
        assert (
            client.post(
                "/api/v1/auth/register/candidate",
                json=_candidate_payload(confirm_password="OtherPassword1"),
            ).status_code
            == 422
        )
        assert (
            client.post("/api/v1/auth/register/candidate", json=_candidate_payload(full_name="   ")).status_code == 422
        )

        # Client cannot inject role / privilege fields
        escalation = _candidate_payload()
        escalation["role"] = "SCHEME_ADMIN"
        esc_resp = client.post("/api/v1/auth/register/candidate", json=escalation)
        assert esc_resp.status_code == 422


class TestCompanyRegistrationApprovalAndIsolation:
    def test_company_registration_pending_approval_admin_workflow_and_isolation(self, auth_app):
        client = auth_app["client"]
        secret = auth_app["secret"]
        admin_headers = _auth_header(secret, Role.SCHEME_ADMIN, "admin-01")
        applicant_headers = _auth_header(secret, Role.APPLICANT, "stu-01")

        # Privilege escalation on company registration blocked
        esc = _company_payload()
        esc["role"] = "SCHEME_ADMIN"
        esc["approval_status"] = "APPROVED"
        assert client.post("/api/v1/auth/register/company", json=esc).status_code == 422

        # Register Company A
        reg_a = client.post("/api/v1/auth/register/company", json=_company_payload())
        assert reg_a.status_code == 201, reg_a.text
        comp_a = reg_a.json()
        assert comp_a["role"] == "EMPLOYER"
        assert comp_a["approval_status"] == "PENDING_APPROVAL"
        assert "password" not in comp_a
        assert "password_hash" not in comp_a
        org_a_id = comp_a["organization_id"]

        # Duplicate company email rejected
        assert client.post("/api/v1/auth/register/company", json=_company_payload()).status_code == 409

        # Login as pending employer succeeds with PENDING_APPROVAL metadata
        login_a = client.post(
            "/api/v1/auth/login",
            json={"email": "hr@acmerobotics.in", "password": "Password123"},
        )
        assert login_a.status_code == 200, login_a.text
        token_a = login_a.json()["access_token"]
        headers_a = {"Authorization": f"Bearer {token_a}"}
        assert login_a.json()["approval_status"] == "PENDING_APPROVAL"

        # Pending employer cannot post internships or run allocations
        internship_payload = {
            "organization_name": "Acme Robotics Pvt Ltd",
            "title": "Robotics Intern",
            "description": "Industrial vision pipelines",
            "role_family": "Software",
            "min_education_tier": "Graduate_Technical",
            "total_openings": 2,
            "work_location_district": "Pune",
            "work_location_state": "Maharashtra",
            "is_remote": False,
            "required_skills": ["Python"],
            "quota_gen": 2,
            "quota_obc": 0,
            "quota_sc": 0,
            "quota_st": 0,
            "quota_ews": 0,
            "monthly_stipend_inr": 6000,
            "duration_months": 6,
        }
        blocked_create = client.post(
            "/api/v1/companies/me/internships",
            headers=headers_a,
            json=internship_payload,
        )
        assert blocked_create.status_code == 403
        assert blocked_create.json()["error"]["code"] == "COMPANY_NOT_APPROVED"

        blocked_run = client.post(
            "/api/v1/allocations/runs",
            headers=headers_a,
            json={},
        )
        assert blocked_run.status_code == 403

        # Non-admin users cannot list or approve registered companies
        assert client.get("/api/v1/auth/companies", headers=headers_a).status_code == 403
        assert client.post(f"/api/v1/auth/companies/{org_a_id}/approve", headers=applicant_headers).status_code == 403

        # SCHEME_ADMIN lists and approves Company A
        list_resp = client.get("/api/v1/auth/companies?approval_status=PENDING_APPROVAL", headers=admin_headers)
        assert list_resp.status_code == 200
        assert any(o["organization_id"] == org_a_id for o in list_resp.json()["organizations"])

        app_resp = client.post(f"/api/v1/auth/companies/{org_a_id}/approve", headers=admin_headers)
        assert app_resp.status_code == 200
        assert app_resp.json()["approval_status"] == "APPROVED"

        # Now approved employer creates internship cleanly
        created = client.post(
            "/api/v1/companies/me/internships",
            headers=headers_a,
            json=internship_payload,
        )
        assert created.status_code == 201, created.text
        internship_a_id = created.json()["internship_id"]

        # Register + approve Company B to verify cross-organization isolation
        reg_b = client.post(
            "/api/v1/auth/register/company",
            json=_company_payload(
                company_name="Beta Cloud Labs",
                official_email="ops@betacloud.in",
                website="https://betacloud.in",
            ),
        )
        assert reg_b.status_code == 201
        org_b_id = reg_b.json()["organization_id"]
        assert client.post(f"/api/v1/auth/companies/{org_b_id}/approve", headers=admin_headers).status_code == 200
        login_b = client.post(
            "/api/v1/auth/login",
            json={"email": "ops@betacloud.in", "password": "Password123"},
        )
        headers_b = {"Authorization": f"Bearer {login_b.json()['access_token']}"}

        cross_update = client.put(
            f"/api/v1/companies/me/internships/{internship_a_id}",
            headers=headers_b,
            json={"title": "Hijacked Title"},
        )
        assert cross_update.status_code == 403

        # Register Company C and reject it -> login blocked
        reg_c = client.post(
            "/api/v1/auth/register/company",
            json=_company_payload(
                company_name="Gamma Rejected Co",
                official_email="team@gammaco.in",
                website="https://gammaco.in",
            ),
        )
        assert reg_c.status_code == 201
        org_c_id = reg_c.json()["organization_id"]
        rej_resp = client.post(
            f"/api/v1/auth/companies/{org_c_id}/reject",
            headers=admin_headers,
            json={"reason": "Invalid GST registration"},
        )
        assert rej_resp.status_code == 200
        assert rej_resp.json()["approval_status"] == "REJECTED"

        rejected_login = client.post(
            "/api/v1/auth/login",
            json={"email": "team@gammaco.in", "password": "Password123"},
        )
        assert rejected_login.status_code == 403
        assert rejected_login.json()["error"]["code"] == "COMPANY_REJECTED"
        with auth_app["Session"]() as db:
            org_c = db.execute(select(Organization).where(Organization.organization_id == org_c_id)).scalar_one()
            assert org_c.rejection_reason == "Invalid GST registration"


class TestAdminApiKeyRegression:
    """Covers PMIS_ADMIN_API_KEY and X-API-Key regression scenarios alongside Batch 12B.1 auth."""

    def test_valid_env_api_key_grants_admin_access_even_without_db_for_whoami(self, monkeypatch):
        monkeypatch.setenv("PMIS_ENV", "development")
        monkeypatch.setenv("PMIS_ADMIN_API_KEY", "env-admin-key-998877665544332211  ")

        engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
            future=True,
        )
        Base.metadata.create_all(engine)
        Session = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

        app = create_app(api_config=APIConfig(database_url="sqlite:///:memory:", env="development"),
                         session_factory=Session)
        client = TestClient(app)

        # Correct key via lowercase x-api-key grants admin access across admin endpoints
        headers = {"x-api-key": "env-admin-key-998877665544332211"}
        me_resp = client.get("/api/v1/auth/me", headers=headers)
        assert me_resp.status_code == 200
        assert me_resp.json() == {
            "user_id": "admin-service",
            "role": "SCHEME_ADMIN",
            "organization_id": None,
        }

        assert client.get("/api/v1/auth/companies", headers=headers).status_code == 200
        tok_resp = client.post(
            "/api/v1/auth/token",
            headers=headers,
            json={"user_id": "admin-jwt-user", "role": "SCHEME_ADMIN"},
        )
        assert tok_resp.status_code == 200
        assert client.post("/api/v1/allocations/runs", headers=headers, json={}).status_code == 202

        # /api/v1/auth/me stays stateless for X-API-Key even if session_factory is absent
        saved_sf = app.state.session_factory
        app.state.session_factory = None
        try:
            stateless_me = client.get("/api/v1/auth/me", headers=headers)
            assert stateless_me.status_code == 200
            assert stateless_me.json()["role"] == "SCHEME_ADMIN"
        finally:
            app.state.session_factory = saved_sf

        Base.metadata.drop_all(engine)
        engine.dispose()

    def test_wrong_and_missing_api_key_rejected_and_rbac_preserved(self, auth_app):
        client = auth_app["client"]
        api_key = auth_app["api_key"]
        secret = auth_app["secret"]

        # Incorrect and whitespace-only API keys -> 401
        assert client.get("/api/v1/auth/me", headers={"x-api-key": "wrong-key"}).status_code == 401
        assert client.get("/api/v1/auth/me", headers={"x-api-key": "   "}).status_code == 401
        assert client.get("/api/v1/auth/companies", headers={"x-api-key": "wrong-key"}).status_code == 401
        assert client.post("/api/v1/allocations/runs", headers={"x-api-key": "wrong-key"}, json={}).status_code == 401

        # Missing credentials -> 401
        assert client.get("/api/v1/auth/me").status_code == 401
        assert client.get("/api/v1/auth/companies").status_code == 401
        assert client.post("/api/v1/allocations/runs", json={}).status_code == 401

        # Register real candidate and company, verify X-API-Key coexists cleanly without interfering
        cand_reg = client.post("/api/v1/auth/register/candidate", json=_candidate_payload())
        assert cand_reg.status_code == 201
        comp_reg = client.post("/api/v1/auth/register/company", json=_company_payload())
        assert comp_reg.status_code == 201
        org_id = comp_reg.json()["organization_id"]

        cand_login = client.post(
            "/api/v1/auth/login",
            json={"email": "aarav.verma@example.edu.in", "password": "Password123"},
        )
        assert cand_login.status_code == 200
        stu_headers = {"Authorization": f"Bearer {cand_login.json()['access_token']}"}

        comp_login = client.post(
            "/api/v1/auth/login",
            json={"email": "hr@acmerobotics.in", "password": "Password123"},
        )
        assert comp_login.status_code == 200
        emp_headers = {"Authorization": f"Bearer {comp_login.json()['access_token']}"}

        # Student & Employer JWTs cannot access admin endpoints -> 403
        for non_admin in (stu_headers, emp_headers):
            assert client.get("/api/v1/auth/companies", headers=non_admin).status_code == 403
            assert client.post(f"/api/v1/auth/companies/{org_id}/approve", headers=non_admin).status_code == 403
            assert client.post(f"/api/v1/auth/companies/{org_id}/reject", headers=non_admin).status_code == 403
            assert (
                client.post(
                    "/api/v1/auth/token",
                    headers=non_admin,
                    json={"user_id": "esc", "role": "SCHEME_ADMIN"},
                ).status_code
                == 403
            )
            assert client.post("/api/v1/allocations/runs", headers=non_admin, json={}).status_code == 403

        # Admin X-API-Key approves company cleanly and does not leak key in response
        api_key_headers = {"x-api-key": api_key}
        approve_res = client.post(f"/api/v1/auth/companies/{org_id}/approve", headers=api_key_headers)
        assert approve_res.status_code == 200
        assert approve_res.json()["approval_status"] == "APPROVED"
        assert api_key not in approve_res.text

        # Valid SCHEME_ADMIN JWT also grants admin access according to existing policy
        admin_jwt_headers = _auth_header(secret, Role.SCHEME_ADMIN, "scheme-admin-01")
        assert client.get("/api/v1/auth/companies", headers=admin_jwt_headers).status_code == 200
        assert client.post("/api/v1/allocations/runs", headers=admin_jwt_headers, json={}).status_code == 202
