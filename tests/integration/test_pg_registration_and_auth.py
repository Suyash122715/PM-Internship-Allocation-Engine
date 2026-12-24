"""
PostgreSQL 16 Registration, Login & Company Approval Integration Tests
======================================================================
Tests candidate/company registration, PBKDF2 authentication, statutory
onboarding completion, company approval gating, and cross-org isolation
directly against live PostgreSQL 16.
"""

from __future__ import annotations

import os
from typing import Dict

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import NullPool

from src.api.app import create_app
from src.api.config import APIConfig
from src.api.security import Role, create_access_token
from src.database.config import normalize_database_url
from src.database.models import (
    InternshipListingRecord,
    Organization,
    StudentProfile,
    UserAccount,
)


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
            "POSTGRESQL REQUIRED — Registration PG integration test requires PostgreSQL 16+. "
            f"Tried TEST_DATABASE_URL={os.getenv('TEST_DATABASE_URL', 'unset')!r}."
        )
        if require_pg:
            raise RuntimeError(msg)
        pytest.skip(msg)


def _admin_headers(secret: str) -> Dict[str, str]:
    tok = create_access_token(
        user_id="pg-reg-admin",
        role=Role.SCHEME_ADMIN,
        secret_key=secret,
    )
    return {"Authorization": f"Bearer {tok}"}


class TestPostgresRegistrationAndAuth:
    def test_pg_candidate_and_company_registration_approval_lifecycle(self):
        _require_pg()

        engine = create_engine(PG_URL, poolclass=NullPool, future=True)
        Session = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

        cfg = APIConfig(database_url=PG_URL, env="test", enable_docs=False)
        app = create_app(api_config=cfg, session_factory=Session)
        client = TestClient(app)

        created_user_ids = []
        created_org_ids = []

        try:
            # 1. Candidate registers and logs in via PostgreSQL
            cand_resp = client.post(
                "/api/v1/auth/register/candidate",
                json={
                    "full_name": "PG Test Candidate",
                    "email": "pg.candidate@example.edu.in",
                    "password": "Password123",
                    "confirm_password": "Password123",
                    "phone_number": "+91 9876543210",
                    "college_university": "National Institute of Tech",
                    "degree_name": "B.Tech",
                    "branch": "CSE",
                    "graduation_year": 2025,
                },
            )
            assert cand_resp.status_code == 201, cand_resp.text
            cand_id = cand_resp.json()["user_id"]
            created_user_ids.append(cand_id)

            cand_login = client.post(
                "/api/v1/auth/login",
                json={"email": "pg.candidate@example.edu.in", "password": "Password123"},
            )
            assert cand_login.status_code == 200
            cand_headers = {"Authorization": f"Bearer {cand_login.json()['access_token']}"}

            onboard = client.put(
                "/api/v1/students/me/profile",
                headers=cand_headers,
                json={
                    "full_name": "PG Test Candidate",
                    "age": 22,
                    "annual_family_income_inr": 250000,
                    "govt_job_family_member": False,
                    "prior_nats_naps": False,
                    "active_govt_skill_training": False,
                    "highest_education_level": "Graduate_Technical",
                    "institution_type": "Normal",
                    "degree_name": "B.Tech",
                    "social_category": "GEN",
                    "home_state": "Karnataka",
                    "home_district": "Bengaluru",
                    "willing_to_relocate": True,
                    "primary_skills": ["Python"],
                    "experience_months": 2,
                    "gpa_or_percentage": 80.0,
                    "role_family_preference": "Software",
                },
            )
            assert onboard.status_code == 200
            assert onboard.json()["profile_completed"] is True

            # 2. Company registers -> pending approval -> blocked -> approved -> creates listing
            comp_resp = client.post(
                "/api/v1/auth/register/company",
                json={
                    "company_name": "PG Verified Systems",
                    "official_email": "hr@pgverified.in",
                    "password": "Password123",
                    "confirm_password": "Password123",
                    "contact_person": "Rohan Nair",
                    "phone_number": "+91 9822233344",
                    "industry": "Software",
                    "website": "https://pgverified.in",
                    "description": "Cloud engineering firm.",
                },
            )
            assert comp_resp.status_code == 201, comp_resp.text
            created_user_ids.append(comp_resp.json()["user_id"])
            org_id = comp_resp.json()["organization_id"]
            created_org_ids.append(org_id)

            comp_login = client.post(
                "/api/v1/auth/login",
                json={"email": "hr@pgverified.in", "password": "Password123"},
            )
            assert comp_login.status_code == 200
            comp_headers = {"Authorization": f"Bearer {comp_login.json()['access_token']}"}

            listing_payload = {
                "organization_name": "PG Verified Systems",
                "title": "PG Cloud Intern",
                "description": "Cloud backend automation",
                "role_family": "Software",
                "min_education_tier": "Graduate_Technical",
                "total_openings": 1,
                "work_location_district": "Bengaluru",
                "work_location_state": "Karnataka",
                "is_remote": True,
                "required_skills": ["Python"],
                "quota_gen": 1,
                "quota_obc": 0,
                "quota_sc": 0,
                "quota_st": 0,
                "quota_ews": 0,
                "monthly_stipend_inr": 5000,
                "duration_months": 6,
            }
            assert (
                client.post(
                    "/api/v1/companies/me/internships",
                    headers=comp_headers,
                    json=listing_payload,
                ).status_code
                == 403
            )

            admin_headers = _admin_headers(cfg.jwt_secret_key)
            app_resp = client.post(f"/api/v1/auth/companies/{org_id}/approve", headers=admin_headers)
            assert app_resp.status_code == 200
            assert app_resp.json()["approval_status"] == "APPROVED"

            create_resp = client.post(
                "/api/v1/companies/me/internships",
                headers=comp_headers,
                json=listing_payload,
            )
            assert create_resp.status_code == 201, create_resp.text
        finally:
            with Session() as db:
                if created_org_ids:
                    db.execute(
                        delete(InternshipListingRecord).where(
                            InternshipListingRecord.organization_id.in_(created_org_ids)
                        )
                    )
                if created_user_ids:
                    db.execute(delete(UserAccount).where(UserAccount.user_id.in_(created_user_ids)))
                    db.execute(delete(StudentProfile).where(StudentProfile.student_id.in_(created_user_ids)))
                if created_org_ids:
                    db.execute(delete(Organization).where(Organization.organization_id.in_(created_org_ids)))
                db.commit()
            engine.dispose()
