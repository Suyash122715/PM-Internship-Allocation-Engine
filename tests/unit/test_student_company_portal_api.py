"""
Student & Company Core Portal API Tests (Batch 6)
=================================================
Tests server-side RBAC, multi-tenant organization isolation, Alembic schema
migration, EligibilityEngine integration, and ranked preference persistence.
"""

from __future__ import annotations
import os
import tempfile

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.api.app import create_app
from src.api.config import APIConfig
from src.api.security import Role, create_access_token
from src.database.models import Base


def _auth_header(secret: str, role: Role, user_id: str, org_id: str | None = None) -> dict:
    tok = create_access_token(
        user_id=user_id,
        role=role,
        secret_key=secret,
        organization_id=org_id,
    )
    return {"Authorization": f"Bearer {tok}"}


@pytest.fixture
def portal_app():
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

    yield {"client": client, "secret": cfg.jwt_secret_key, "api_key": cfg.admin_api_key}

    Base.metadata.drop_all(engine)
    engine.dispose()


class TestAlembicPortalMigration:
    def test_alembic_upgrade_and_downgrade_sqlite(self):
        tmp = tempfile.NamedTemporaryFile(suffix="_alembic_b6.db", delete=False)
        db_path = tmp.name
        tmp.close()

        prev_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = f"sqlite:///{db_path.replace(os.sep, '/')}"
        try:
            alembic_cfg = Config("alembic.ini")
            command.upgrade(alembic_cfg, "head")
            command.downgrade(alembic_cfg, "e4f891a2b3c4")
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


class TestCompanyPortalEndpoints:
    def test_employer_crud_and_tenant_ownership_enforcement(self, portal_app):
        client = portal_app["client"]
        secret = portal_app["secret"]

        emp_alpha = _auth_header(secret, Role.EMPLOYER, "recruiter-alpha", "ORG-ALPHA")
        emp_beta = _auth_header(secret, Role.EMPLOYER, "recruiter-beta", "ORG-BETA")
        applicant = _auth_header(secret, Role.APPLICANT, "STU-001")
        auditor = _auth_header(secret, Role.SYSTEM_AUDITOR, "AUD-001")

        # Non-employer roles cannot access /companies/me/internships
        assert client.get("/api/v1/companies/me/internships", headers=applicant).status_code == 403
        assert client.get("/api/v1/companies/me/internships", headers=auditor).status_code == 403

        # Create valid listing under ORG-ALPHA
        create_res = client.post(
            "/api/v1/companies/me/internships",
            json={
                "internship_id": "INT-ALPHA-01",
                "organization_name": "Demo Alpha Corp",
                "title": "Python Backend Trainee",
                "description": "Synthetic demo opening",
                "min_education_tier": "Graduate_Technical",
                "total_openings": 3,
                "work_location_district": "Pune",
                "work_location_state": "Maharashtra",
                "is_remote": False,
                "required_skills": ["Python", "SQL"],
                "social_category_quotas": {"GEN": 2, "SC": 1},
                "monthly_stipend_inr": 6000,
                "duration_months": 6,
            },
            headers=emp_alpha,
        )
        assert create_res.status_code == 201
        created = create_res.json()
        assert created["organization_id"] == "ORG-ALPHA"
        assert created["internship_id"] == "INT-ALPHA-01"

        # Invalid quota sum > total_openings rejected (422)
        bad_quota = client.post(
            "/api/v1/companies/me/internships",
            json={
                "organization_name": "Demo Alpha Corp",
                "title": "Bad Quota Role",
                "min_education_tier": "12th_Pass",
                "total_openings": 2,
                "social_category_quotas": {"GEN": 2, "SC": 1},
            },
            headers=emp_alpha,
        )
        assert bad_quota.status_code == 422

        # ORG-BETA sees 0 listings from ORG-ALPHA
        beta_list = client.get("/api/v1/companies/me/internships", headers=emp_beta)
        assert beta_list.status_code == 200
        assert beta_list.json()["internships"] == []

        # ORG-BETA cannot modify ORG-ALPHA's listing (403)
        cross_update = client.put(
            "/api/v1/companies/me/internships/INT-ALPHA-01",
            json={"title": "Hijacked Title"},
            headers=emp_beta,
        )
        assert cross_update.status_code == 403

        # ORG-ALPHA can update own listing
        upd_res = client.put(
            "/api/v1/companies/me/internships/INT-ALPHA-01",
            json={"total_openings": 4, "title": "Python & FastAPI Trainee"},
            headers=emp_alpha,
        )
        assert upd_res.status_code == 200
        assert upd_res.json()["total_openings"] == 4
        assert upd_res.json()["title"] == "Python & FastAPI Trainee"


class TestStudentPortalEndpoints:
    def _seed_listings(self, client: TestClient, secret: str):
        emp = _auth_header(secret, Role.EMPLOYER, "emp-1", "ORG-DEMO")
        listings = [
            {
                "internship_id": f"INT-DEMO-{i}",
                "organization_name": "Demo Org",
                "title": f"Internship Option {i}",
                "min_education_tier": "Graduate_Technical" if i < 6 else "12th_Pass",
                "total_openings": 2,
                "work_location_state": "Maharashtra",
                "required_skills": ["Python", "SQL"],
                "social_category_quotas": {"GEN": 1, "SC": 1},
                "monthly_stipend_inr": 5000,
                "duration_months": 6,
            }
            for i in range(1, 7)
        ]
        # Add one requiring Graduate_Technical while student later tests ITI ineligibility
        for payload in listings:
            r = client.post("/api/v1/companies/me/internships", json=payload, headers=emp)
            assert r.status_code == 201

    def test_student_profile_catalog_eligibility_and_ranked_preferences(self, portal_app):
        client = portal_app["client"]
        secret = portal_app["secret"]
        self._seed_listings(client, secret)

        stu_headers = _auth_header(secret, Role.APPLICANT, "DEMO-STU-01")
        emp_headers = _auth_header(secret, Role.EMPLOYER, "emp-1", "ORG-DEMO")

        # Employers cannot access student endpoints (403)
        assert client.get("/api/v1/students/me/profile", headers=emp_headers).status_code == 403
        assert client.get("/api/v1/students/me/preferences", headers=emp_headers).status_code == 403

        # Profile missing initially -> 404
        assert client.get("/api/v1/students/me/profile", headers=stu_headers).status_code == 404

        # Save eligible profile (ITI tier initially to test RULE-02 floor rejection)
        prof_iti = client.put(
            "/api/v1/students/me/profile",
            json={
                "full_name": "Demo Student",
                "age": 22,
                "annual_family_income_inr": 300000,
                "govt_job_family_member": False,
                "prior_nats_naps": False,
                "active_govt_skill_training": False,
                "highest_education_level": "ITI",
                "social_category": "GEN",
                "home_state": "Maharashtra",
                "home_district": "Pune",
                "primary_skills": ["Python", "SQL"],
            },
            headers=stu_headers,
        )
        assert prof_iti.status_code == 200
        assert prof_iti.json()["statutory_eligible"] is True

        # Eligibility check for INT-DEMO-1 (requires Graduate_Technical) fails RULE-02
        elig_fail = client.get("/api/v1/students/me/eligibility/INT-DEMO-1", headers=stu_headers)
        assert elig_fail.status_code == 200
        assert elig_fail.json()["is_eligible"] is False
        assert any("RULE-02" in reason for reason in elig_fail.json()["failure_reasons"])

        # Attempting to save ineligible internship in preferences fails (422)
        pref_inelig = client.put(
            "/api/v1/students/me/preferences",
            json={"preferences": [{"internship_id": "INT-DEMO-1", "preference_rank": 1}]},
            headers=stu_headers,
        )
        assert pref_inelig.status_code == 422

        # Upgrade profile to Graduate_Technical
        prof_grad = client.put(
            "/api/v1/students/me/profile",
            json={
                "full_name": "Demo Student",
                "age": 22,
                "annual_family_income_inr": 300000,
                "govt_job_family_member": False,
                "prior_nats_naps": False,
                "active_govt_skill_training": False,
                "highest_education_level": "Graduate_Technical",
                "social_category": "GEN",
                "home_state": "Maharashtra",
                "home_district": "Pune",
                "primary_skills": ["Python", "SQL"],
            },
            headers=stu_headers,
        )
        assert prof_grad.status_code == 200

        # Catalog returns eligibility status for all 6 active listings
        cat = client.get("/api/v1/students/me/internships?eligible_only=true", headers=stu_headers)
        assert cat.status_code == 200
        assert cat.json()["profile_complete"] is True
        assert len(cat.json()["internships"]) == 6
        assert all(item["is_eligible"] is True for item in cat.json()["internships"])

        # Attempting to save 6 preferences rejected (max 5)
        too_many = client.put(
            "/api/v1/students/me/preferences",
            json={
                "preferences": [
                    {"internship_id": f"INT-DEMO-{i}", "preference_rank": i}
                    for i in range(1, 7)
                ]
            },
            headers=stu_headers,
        )
        assert too_many.status_code == 422

        # Save 3 valid ranked preferences
        save_res = client.put(
            "/api/v1/students/me/preferences",
            json={
                "preferences": [
                    {"internship_id": "INT-DEMO-2", "preference_rank": 1},
                    {"internship_id": "INT-DEMO-1", "preference_rank": 2},
                    {"internship_id": "INT-DEMO-3", "preference_rank": 3},
                ]
            },
            headers=stu_headers,
        )
        assert save_res.status_code == 200
        saved = save_res.json()["preferences"]
        assert [p["internship_id"] for p in saved] == ["INT-DEMO-2", "INT-DEMO-1", "INT-DEMO-3"]
        assert [p["preference_rank"] for p in saved] == [1, 2, 3]

        # Re-read persisted preferences
        read_res = client.get("/api/v1/students/me/preferences", headers=stu_headers)
        assert read_res.status_code == 200
        assert [p["internship_id"] for p in read_res.json()["preferences"]] == [
            "INT-DEMO-2",
            "INT-DEMO-1",
            "INT-DEMO-3",
        ]
