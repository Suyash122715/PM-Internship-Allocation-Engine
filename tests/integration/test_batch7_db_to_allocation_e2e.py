"""
Batch 7 End-to-End Integration Tests: Persisted Company/Student Portal -> Allocation Snapshot -> Worker -> Portal Outcomes
=======================================================================================================================
Verifies the complete database-backed flow across real FastAPI endpoints, SQLAlchemy models,
immutable AllocationSnapshot hashing, AllocationWorker execution, preference lock enforcement,
student matched/unmatched outcomes, and multi-listing employer tenant isolation.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.allocation.service import AllocationService
from src.api.app import create_app
from src.api.config import APIConfig
from src.api.security import Role, create_access_token
from src.database.models import AllocationSnapshot, Base
from src.models.inference_service import CompatibilityScoringService
from src.workers.allocation_worker import AllocationWorker


@pytest.fixture
def batch7_env():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    api_cfg = APIConfig(
        database_url="sqlite:///:memory:",
        enable_docs=False,
        jwt_secret_key="batch7-test-jwt-secret-key-0123456789",
        admin_api_key="batch7-admin-api-key",
    )
    app = create_app(api_config=api_cfg, session_factory=Session)
    client = TestClient(app)

    scoring_service = CompatibilityScoringService(verify_hashes=True)
    allocation_service = AllocationService(scoring_service)
    worker = AllocationWorker(
        session_factory=Session,
        worker_id="batch7-worker-1",
        scoring_service=scoring_service,
        allocation_service=allocation_service,
    )

    yield {
        "client": client,
        "worker": worker,
        "session_factory": Session,
        "jwt_secret": api_cfg.jwt_secret_key,
        "admin_key": api_cfg.admin_api_key,
    }

    Base.metadata.drop_all(engine)
    engine.dispose()


def _auth_headers(secret: str, role: Role, user_id: str, org_id: str | None = None) -> dict[str, str]:
    token = create_access_token(
        user_id=user_id,
        role=role,
        secret_key=secret,
        organization_id=org_id,
        expires_in_seconds=3600,
    )
    return {"Authorization": f"Bearer {token}"}


def test_full_db_company_student_to_allocation_and_portal_outcomes(batch7_env):
    client = batch7_env["client"]
    worker = batch7_env["worker"]
    Session = batch7_env["session_factory"]
    secret = batch7_env["jwt_secret"]
    admin_headers = {"X-API-Key": batch7_env["admin_key"]}

    emp_alpha_headers = _auth_headers(secret, Role.EMPLOYER, "emp-alpha-user", "ORG-ALPHA")
    emp_beta_headers = _auth_headers(secret, Role.EMPLOYER, "emp-beta-user", "ORG-BETA")
    stu_1_headers = _auth_headers(secret, Role.APPLICANT, "STU-B7-001")
    stu_2_headers = _auth_headers(secret, Role.APPLICANT, "STU-B7-002")

    # 1. Company Alpha creates two active listings + one inactive draft listing
    res_a1 = client.post(
        "/api/v1/companies/me/internships",
        headers=emp_alpha_headers,
        json={
            "internship_id": "INT-ALPHA-TECH",
            "organization_name": "Alpha Systems Pvt Ltd",
            "title": "Python Backend Intern",
            "description": "Backend engineering internship",
            "min_education_tier": "Graduate_Technical",
            "total_openings": 1,
            "work_location_district": "Pune",
            "work_location_state": "Maharashtra",
            "is_remote": False,
            "required_skills": ["Python", "SQL", "FastAPI"],
            "social_category_quotas": {"GEN": 1},
            "monthly_stipend_inr": 7000.0,
            "duration_months": 6,
            "is_active": True,
        },
    )
    assert res_a1.status_code == 201, res_a1.text

    res_a2 = client.post(
        "/api/v1/companies/me/internships",
        headers=emp_alpha_headers,
        json={
            "internship_id": "INT-ALPHA-OPS",
            "organization_name": "Alpha Systems Pvt Ltd",
            "title": "Operations Trainee",
            "description": "Operations role",
            "min_education_tier": "Graduate_General",
            "total_openings": 1,
            "work_location_district": "Mumbai",
            "work_location_state": "Maharashtra",
            "is_remote": True,
            "required_skills": ["Excel", "Communication"],
            "social_category_quotas": {"GEN": 1},
            "monthly_stipend_inr": 5000.0,
            "duration_months": 6,
            "is_active": True,
        },
    )
    assert res_a2.status_code == 201, res_a2.text

    res_a_draft = client.post(
        "/api/v1/companies/me/internships",
        headers=emp_alpha_headers,
        json={
            "internship_id": "INT-ALPHA-DRAFT",
            "organization_name": "Alpha Systems Pvt Ltd",
            "title": "Unpublished Draft Role",
            "description": "Inactive role must not enter allocation snapshot",
            "min_education_tier": "Graduate_General",
            "total_openings": 2,
            "is_remote": True,
            "required_skills": ["Python"],
            "social_category_quotas": {"GEN": 2},
            "monthly_stipend_inr": 5000.0,
            "duration_months": 6,
            "is_active": False,
        },
    )
    assert res_a_draft.status_code == 201, res_a_draft.text

    # Company Beta creates an unrelated listing
    res_b1 = client.post(
        "/api/v1/companies/me/internships",
        headers=emp_beta_headers,
        json={
            "internship_id": "INT-BETA-GEN",
            "organization_name": "Beta Logistics Ltd",
            "title": "Supply Chain Intern",
            "description": "Supply chain role",
            "min_education_tier": "Graduate_General",
            "total_openings": 1,
            "is_remote": True,
            "required_skills": ["Excel"],
            "social_category_quotas": {"GEN": 1},
            "monthly_stipend_inr": 5500.0,
            "duration_months": 6,
            "is_active": True,
        },
    )
    assert res_b1.status_code == 201, res_b1.text

    # 2. Student 1 & Student 2 create statutory-eligible profiles
    for hdr, name, gpa, skills in [
        (stu_1_headers, "Aarav Sharma", 88.0, ["Python", "SQL", "FastAPI"]),
        (stu_2_headers, "Priya Verma", 70.0, ["Communication"]),
    ]:
        prof_res = client.put(
            "/api/v1/students/me/profile",
            headers=hdr,
            json={
                "full_name": name,
                "age": 22,
                "annual_family_income_inr": 240000.0,
                "govt_job_family_member": False,
            "prior_nats_naps": False,
            "active_govt_skill_training": False,
                "prior_nats_naps": False,
                "active_govt_skill_training": False,
                "highest_education_level": "Graduate_Technical",
                "institution_type": "Normal",
                "degree_name": "B.Tech",
                "social_category": "GEN",
                "home_state": "Maharashtra",
                "home_district": "Pune",
                "willing_to_relocate": True,
                "primary_skills": skills,
                "experience_months": 6,
                "gpa_or_percentage": gpa,
            },
        )
        assert prof_res.status_code == 200, prof_res.text
        assert prof_res.json()["statutory_eligible"] is True

    # 3. Student catalog only shows active listings
    cat_res = client.get("/api/v1/students/me/internships?eligible_only=true", headers=stu_1_headers)
    assert cat_res.status_code == 200
    cat_ids = {item["internship_id"] for item in cat_res.json()["internships"]}
    assert {"INT-ALPHA-TECH", "INT-ALPHA-OPS", "INT-BETA-GEN"}.issubset(cat_ids)
    assert "INT-ALPHA-DRAFT" not in cat_ids

    # 4. Both students rank ONLY INT-ALPHA-TECH (#1) so 1 student matches and 1 stays unmatched
    for hdr in (stu_1_headers, stu_2_headers):
        pref_res = client.put(
            "/api/v1/students/me/preferences",
            headers=hdr,
            json={"preferences": [{"internship_id": "INT-ALPHA-TECH", "preference_rank": 1}]},
        )
        assert pref_res.status_code == 200, pref_res.text
        assert pref_res.json()["locked_by_run_id"] is None

    # 5. Admin launches DB-backed allocation run (without inline JSON)
    submit_res = client.post(
        "/api/v1/allocations/runs",
        headers={**admin_headers, "Idempotency-Key": "batch7-db-run-001"},
        json={
            "scenario_id": "SCEN-BATCH7-DB-2026",
            "data_source": "database",
            "dereservation_mode": "rematch",
            "generate_explanations": True,
            "validate_matching": True,
            "master_seed": 42,
            "min_compatibility_cutoff": 0.0,
            "objective_weight_compatibility": 0.5,
            "objective_weight_diversity": 0.3,
            "objective_weight_preference": 0.2,
        },
    )
    assert submit_res.status_code == 202, submit_res.text
    run_id = submit_res.json()["run_id"]

    # 6. Verify immutable snapshot content includes active DB listings and student preferences
    with Session() as db:
        snap = db.execute(
            select(AllocationSnapshot).where(AllocationSnapshot.run_id == run_id)
        ).scalar_one()
        assert snap.candidate_count == 2
        assert snap.internship_count == 3  # 3 active listings; draft excluded
        assert snap.snapshot_payload["data_source"] == "database"
        snap_int_ids = {i["internship_id"] for i in snap.snapshot_payload["internships"]}
        assert snap_int_ids == {"INT-ALPHA-TECH", "INT-ALPHA-OPS", "INT-BETA-GEN"}
        assert len(snap.snapshot_payload["preferences"]) == 2

    # 7. Verify preferences are LOCKED after snapshot commit (409 PREFERENCES_LOCKED)
    lock_get = client.get("/api/v1/students/me/preferences", headers=stu_1_headers)
    assert lock_get.status_code == 200
    assert lock_get.json()["locked_by_run_id"] == run_id

    lock_put = client.put(
        "/api/v1/students/me/preferences",
        headers=stu_1_headers,
        json={"preferences": [{"internship_id": "INT-ALPHA-OPS", "preference_rank": 1}]},
    )
    assert lock_put.status_code == 409
    assert lock_put.json()["error"]["code"] == "PREFERENCES_LOCKED"

    # 8. Execute AllocationWorker on the DB-backed snapshot
    claim = worker.claim_next_run(lease_seconds=30)
    assert claim is not None
    claimed_run_id, fencing_token = claim
    assert claimed_run_id == run_id
    worker.execute_run(
        run_id=claimed_run_id,
        fencing_token=fencing_token,
        enable_watchdog=False,
    )

    status_res = client.get(f"/api/v1/allocations/runs/{run_id}", headers=admin_headers)
    assert status_res.status_code == 200
    assert status_res.json()["status"] == "COMPLETED"

    # 9. Admin committed results & validation report
    admin_results = client.get(f"/api/v1/allocations/runs/{run_id}/results", headers=admin_headers)
    assert admin_results.status_code == 200
    admin_body = admin_results.json()
    assert admin_body["total_candidates"] == 2
    assert admin_body["matched_candidates"] == 1
    assert admin_body["unmatched_candidates"] == 1
    assert admin_body["total_openings"] == 3
    assert admin_body["vacant_seats"] == 2
    assert len(admin_body["results"]) == 1
    matched_row = admin_body["results"][0]
    assert matched_row["internship_id"] == "INT-ALPHA-TECH"
    assert matched_row["preference_rank"] == 1
    assert matched_row["compatibility_score"] is not None

    matched_cand_id = matched_row["candidate_id"]
    unmatched_cand_id = ({"STU-B7-001", "STU-B7-002"} - {matched_cand_id}).pop()

    val_res = client.get(f"/api/v1/allocations/runs/{run_id}/validation", headers=admin_headers)
    assert val_res.status_code == 200
    val_json = val_res.json()
    assert val_json["is_valid"] is True
    assert val_json["is_quota_compliant"] is True
    assert val_json["is_stable"] is True

    # 10. Student outcome verification via both explanation & dedicated /students/me/allocations endpoint
    matched_hdrs = stu_1_headers if matched_cand_id == "STU-B7-001" else stu_2_headers
    unmatched_hdrs = stu_2_headers if matched_cand_id == "STU-B7-001" else stu_1_headers

    exp_matched = client.get(
        f"/api/v1/students/me/allocations/{run_id}",
        headers=matched_hdrs,
    )
    assert exp_matched.status_code == 200
    em = exp_matched.json()
    assert em["is_matched"] is True
    assert em["assigned_internship_id"] == "INT-ALPHA-TECH"
    assert em["assigned_organization"] == "Alpha Systems Pvt Ltd"
    assert em["assigned_preference_rank"] == 1
    assert em["compatibility_score"] is not None

    exp_unmatched = client.get(
        f"/api/v1/students/me/allocations/{run_id}",
        headers=unmatched_hdrs,
    )
    assert exp_unmatched.status_code == 200
    eu = exp_unmatched.json()
    assert eu["is_matched"] is False
    assert eu["assigned_internship_id"] is None
    assert len(eu["narrative"]) > 10

    # 11. Company Alpha sees candidate allocated to INT-ALPHA-TECH via /companies/me/allocations endpoint
    comp_alpha_res = client.get(f"/api/v1/companies/me/allocations/{run_id}", headers=emp_alpha_headers)
    assert comp_alpha_res.status_code == 200
    comp_alpha_items = comp_alpha_res.json()["results"]
    assert len(comp_alpha_items) == 1
    assert comp_alpha_items[0]["candidate_id"] == matched_cand_id
    assert comp_alpha_items[0]["internship_id"] == "INT-ALPHA-TECH"
    assert comp_alpha_items[0]["compatibility_score"] is not None
    # Company does not receive student's private preference ranking order
    assert comp_alpha_items[0]["preference_rank"] is None

    # Company Alpha can filter specifically by its owned internship ID
    comp_alpha_filtered = client.get(
        f"/api/v1/allocations/runs/{run_id}/results?internship_id=INT-ALPHA-TECH",
        headers=emp_alpha_headers,
    )
    assert comp_alpha_filtered.status_code == 200
    assert len(comp_alpha_filtered.json()["results"]) == 1

    # Company Alpha is blocked (403) from Company Beta's internship
    comp_alpha_cross = client.get(
        f"/api/v1/allocations/runs/{run_id}/results?internship_id=INT-BETA-GEN",
        headers=emp_alpha_headers,
    )
    assert comp_alpha_cross.status_code == 403

    # 12. Company Beta sees 0 results from Alpha and is blocked (403) on Alpha's internship ID
    comp_beta_res = client.get(f"/api/v1/allocations/runs/{run_id}/results", headers=emp_beta_headers)
    assert comp_beta_res.status_code == 200
    assert comp_beta_res.json()["results"] == []

    comp_beta_cross = client.get(
        f"/api/v1/allocations/runs/{run_id}/results?internship_id=INT-ALPHA-TECH",
        headers=emp_beta_headers,
    )
    assert comp_beta_cross.status_code == 403


def test_explicit_database_mode_rejects_empty_tables(batch7_env):
    client = batch7_env["client"]
    admin_headers = {"X-API-Key": batch7_env["admin_key"]}

    res = client.post(
        "/api/v1/allocations/runs",
        headers=admin_headers,
        json={
            "scenario_id": "SCEN-EMPTY-DB",
            "data_source": "database",
            "dereservation_mode": "rematch",
            "objective_weight_compatibility": 0.5,
            "objective_weight_diversity": 0.3,
            "objective_weight_preference": 0.2,
        },
    )
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "EMPTY_DATABASE_MARKET"


def test_ineligible_student_excluded_and_post_snapshot_portal_edits_isolated(batch7_env):
    client = batch7_env["client"]
    worker = batch7_env["worker"]
    secret = batch7_env["jwt_secret"]
    admin_headers = {"X-API-Key": batch7_env["admin_key"]}

    emp_hdr = _auth_headers(secret, Role.EMPLOYER, "emp-iso", "ORG-ISO")
    stu_elig = _auth_headers(secret, Role.APPLICANT, "STU-ELIG-ISO")
    stu_inelig = _auth_headers(secret, Role.APPLICANT, "STU-INELIG-ISO")

    assert client.post(
        "/api/v1/companies/me/internships",
        headers=emp_hdr,
        json={
            "internship_id": "INT-ISO-1",
            "organization_name": "Original Org Name",
            "title": "ISO Engineer",
            "min_education_tier": "Graduate_Technical",
            "total_openings": 2,
            "is_remote": True,
            "required_skills": ["Python"],
            "social_category_quotas": {"GEN": 2},
            "monthly_stipend_inr": 6000.0,
            "duration_months": 6,
            "is_active": True,
        },
    ).status_code == 201

    assert client.put(
        "/api/v1/students/me/profile",
        headers=stu_elig,
        json={
            "full_name": "Eligible Student",
            "age": 22,
            "annual_family_income_inr": 200000.0,
            "govt_job_family_member": False,
            "prior_nats_naps": False,
            "active_govt_skill_training": False,
            "highest_education_level": "Graduate_Technical",
            "institution_type": "Normal",
            "social_category": "GEN",
            "willing_to_relocate": True,
            "primary_skills": ["Python"],
        },
    ).status_code == 200

    assert client.put(
        "/api/v1/students/me/profile",
        headers=stu_inelig,
        json={
            "full_name": "Ineligible Student",
            "age": 22,
            "annual_family_income_inr": 950000.0,
            "govt_job_family_member": False,
            "prior_nats_naps": False,
            "active_govt_skill_training": False,
            "highest_education_level": "Graduate_Technical",
            "institution_type": "Normal",
            "social_category": "GEN",
            "willing_to_relocate": True,
            "primary_skills": ["Python"],
        },
    ).status_code == 200

    assert client.put(
        "/api/v1/students/me/preferences",
        headers=stu_elig,
        json={"preferences": [{"internship_id": "INT-ISO-1", "preference_rank": 1}]},
    ).status_code == 200

    sub = client.post(
        "/api/v1/allocations/runs",
        headers=admin_headers,
        json={"scenario_id": "SCEN-ISO", "data_source": "database"},
    )
    assert sub.status_code == 202
    run_id = sub.json()["run_id"]

    # Mutate internship listing AFTER snapshot commit
    assert client.put(
        "/api/v1/companies/me/internships/INT-ISO-1",
        headers=emp_hdr,
        json={"organization_name": "Mutated Org Name", "total_openings": 9, "is_active": False},
    ).status_code == 200

    claim = worker.claim_next_run(lease_seconds=30)
    assert claim is not None and claim[0] == run_id
    worker.execute_run(run_id=claim[0], fencing_token=claim[1], enable_watchdog=False)

    # Committed outcome reflects original snapshot (1 eligible student, 2 openings, Original Org Name)
    stu_out = client.get(f"/api/v1/students/me/allocations/{run_id}", headers=stu_elig)
    assert stu_out.status_code == 200
    assert stu_out.json()["is_matched"] is True
    assert stu_out.json()["assigned_organization"] == "Original Org Name"

    comp_out = client.get(f"/api/v1/companies/me/allocations/{run_id}", headers=emp_hdr)
    assert comp_out.status_code == 200
    assert comp_out.json()["total_candidates"] == 1
    assert comp_out.json()["total_openings"] == 2
    assert comp_out.json()["vacant_seats"] == 1

    # Cross-student access blocked with 403
    assert client.get(
        f"/api/v1/allocations/runs/{run_id}/candidates/STU-ELIG-ISO/explanation",
        headers=stu_inelig,
    ).status_code == 403
