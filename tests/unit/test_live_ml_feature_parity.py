"""
Live ML Feature Parity & Inference Consistency Tests (Batch 12B)
=================================================================
Verifies end-to-end feature parity across:
StudentProfile / InternshipListingRecord ORM -> Portal API -> AllocationSnapshot ->
deserialize_snapshot() -> CandidateProfile / InternshipListing -> AllocationService ->
CompatibilityScoringService (EXP-09) & PMISPreprocessor alignment.
"""

from __future__ import annotations

import os
import tempfile
from typing import Any, Dict

import pandas as pd
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.allocation.service import AllocationService
from src.api.app import create_app
from src.api.config import APIConfig
from src.api.security import Role, create_access_token
from src.database.models import (
    AllocationSnapshot,
    Base,
    CompatibilityScoreRecord,
    StudentProfile,
)
from src.models.inference_service import APPROVED_FEATURE_NAMES, CompatibilityScoringService
from src.workers.allocation_worker import AllocationWorker
from src.workers.snapshot_validator import deserialize_snapshot


def _auth_header(secret: str, role: Role, user_id: str, org_id: str | None = None) -> Dict[str, str]:
    tok = create_access_token(
        user_id=user_id,
        role=role,
        secret_key=secret,
        organization_id=org_id,
    )
    return {"Authorization": f"Bearer {tok}"}


@pytest.fixture
def live_parity_env():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    cfg = APIConfig(
        database_url="sqlite:///:memory:",
        enable_docs=False,
        jwt_secret_key="batch12b-test-jwt-secret-key-0123456789",
        admin_api_key="batch12b-admin-api-key",
    )
    app = create_app(api_config=cfg, session_factory=Session)
    client = TestClient(app)

    scoring_service = CompatibilityScoringService(verify_hashes=True)
    allocation_service = AllocationService(scoring_service=scoring_service)
    worker = AllocationWorker(
        session_factory=Session,
        worker_id="batch12b-worker",
        scoring_service=scoring_service,
        allocation_service=allocation_service,
    )

    yield {
        "client": client,
        "worker": worker,
        "scoring": scoring_service,
        "session_factory": Session,
        "jwt_secret": cfg.jwt_secret_key,
        "admin_headers": {"X-API-Key": cfg.admin_api_key},
    }

    Base.metadata.drop_all(engine)
    engine.dispose()


class TestAlembicBatch12BMigration:
    def test_alembic_upgrade_downgrade_handles_nullable_gpa_and_role_family(self):
        tmp = tempfile.NamedTemporaryFile(suffix="_alembic_b12b.db", delete=False)
        db_path = tmp.name
        tmp.close()

        prev_db_url = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = f"sqlite:///{db_path.replace(os.sep, '/')}"
        try:
            cfg = Config("alembic.ini")
            command.upgrade(cfg, "head")

            engine = create_engine(os.environ["DATABASE_URL"], future=True)
            insp = inspect(engine)
            stu_cols = {col["name"]: col for col in insp.get_columns("student_profiles")}
            int_cols = {col["name"]: col for col in insp.get_columns("internship_listings")}
            assert "role_family_preference" in stu_cols
            assert stu_cols["gpa_or_percentage"]["nullable"] is True
            assert "role_family" in int_cols
            engine.dispose()

            # Ensure downgrade cleans NULL GPAs safely and restores c4d8e1a2b901 cleanly
            command.downgrade(cfg, "c4d8e1a2b901")
            command.upgrade(cfg, "head")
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


class TestLiveRoleFamilyAndAll12FeatureParity:
    def test_end_to_end_role_family_reaches_exp09_and_matches_preprocessor(self, live_parity_env):
        client = live_parity_env["client"]
        worker = live_parity_env["worker"]
        scoring: CompatibilityScoringService = live_parity_env["scoring"]
        Session = live_parity_env["session_factory"]
        secret = live_parity_env["jwt_secret"]
        admin_headers = live_parity_env["admin_headers"]

        emp = _auth_header(secret, Role.EMPLOYER, "emp-rf", "ORG-RF")
        stu_exact = _auth_header(secret, Role.APPLICANT, "STU-RF-EXACT")
        stu_umbrella = _auth_header(secret, Role.APPLICANT, "STU-RF-UMBRELLA")
        stu_mismatch = _auth_header(secret, Role.APPLICANT, "STU-RF-MISMATCH")

        res_int = client.post(
            "/api/v1/companies/me/internships",
            headers=emp,
            json={
                "internship_id": "INT-RF-BACKEND",
                "organization_name": "Org Role Family",
                "title": "Backend Intern",
                "description": "API backend engineering",
                "role_family": "  Backend ",
                "min_education_tier": "Graduate_Technical",
                "total_openings": 1,
                "work_location_district": "Pune",
                "work_location_state": "Maharashtra",
                "is_remote": False,
                "required_skills": ["Python", "SQL"],
                "social_category_quotas": {"GEN": 1},
            },
        )
        assert res_int.status_code == 201
        assert res_int.json()["role_family"] == "backend"

        # Three candidates identical across 11 features; differ ONLY by role_family_preference
        profiles = [
            (stu_exact, "Exact Backend", "backend"),
            (stu_umbrella, "Tech Umbrella", "TECHNOLOGY"),
            (stu_mismatch, "Retail Mismatch", "retail"),
        ]
        for hdr, name, rf in profiles:
            p_res = client.put(
                "/api/v1/students/me/profile",
                headers=hdr,
                json={
                    "full_name": name,
                    "age": 22,
                    "annual_family_income_inr": 250000.0,
                    "govt_job_family_member": False,
                    "prior_nats_naps": False,
                    "active_govt_skill_training": False,
                    "highest_education_level": "Graduate_Technical",
                    "institution_type": "Normal",
                    "social_category": "GEN",
                    "home_state": "Maharashtra",
                    "home_district": "Nagpur",
                    "willing_to_relocate": True,
                    "primary_skills": ["Python"],
                    "experience_months": 12,
                    "gpa_or_percentage": 84.0,
                    "role_family_preference": rf,
                },
            )
            assert p_res.status_code == 200
            assert p_res.json()["role_family_preference"] == rf.strip().lower()
            pref_res = client.put(
                "/api/v1/students/me/preferences",
                headers=hdr,
                json={"preferences": [{"internship_id": "INT-RF-BACKEND", "preference_rank": 1}]},
            )
            assert pref_res.status_code == 200

        # Confirm catalog & preference item expose internship role_family
        cat = client.get("/api/v1/students/me/internships", headers=stu_exact)
        assert cat.status_code == 200
        assert cat.json()["internships"][0]["role_family"] == "backend"
        saved_prefs = client.get("/api/v1/students/me/preferences", headers=stu_exact)
        assert saved_prefs.json()["preferences"][0]["role_family"] == "backend"

        sub = client.post(
            "/api/v1/allocations/runs",
            headers={**admin_headers, "Idempotency-Key": "b12b-role-family-01"},
            json={"data_source": "database", "dereservation_mode": "rematch", "master_seed": 42},
        )
        assert sub.status_code == 202
        run_id = sub.json()["run_id"]

        with Session() as db:
            snap = db.execute(select(AllocationSnapshot).where(AllocationSnapshot.run_id == run_id)).scalar_one()
            cand_rf_by_id = {
                c["candidate_id"]: c["role_family_preference"] for c in snap.snapshot_payload["candidates"]
            }
            assert cand_rf_by_id == {
                "STU-RF-EXACT": "backend",
                "STU-RF-UMBRELLA": "technology",
                "STU-RF-MISMATCH": "retail",
            }
            assert snap.snapshot_payload["internships"][0]["role_family"] == "backend"

            c_dc, i_dc, _, _ = deserialize_snapshot(snap)
            int_obj = i_dc["INT-RF-BACKEND"]
            assert int_obj.role_family == "backend"

            # Verify ALL 12 extracted features for exact match & cross-check PMISPreprocessor.transform()
            feats_exact = scoring.extract_features(c_dc["STU-RF-EXACT"], int_obj)
            feats_umbrella = scoring.extract_features(c_dc["STU-RF-UMBRELLA"], int_obj)
            feats_mismatch = scoring.extract_features(c_dc["STU-RF-MISMATCH"], int_obj)

            assert tuple(feats_exact.keys()) == APPROVED_FEATURE_NAMES
            assert feats_exact == {
                "skill_overlap_ratio": 0.5,
                "education_tier_delta": 0.0,
                "is_education_eligible": 1.0,
                "location_distance_km": 50.0,
                "is_same_district": 0.0,
                "is_same_state": 1.0,
                "is_role_family_match": 1.0,
                "willing_to_relocate": 1.0,
                "experience_months": 12.0,
                "gpa_or_percentage": 84.0,
                "is_remote": 0.0,
                "total_openings": 1.0,
            }
            assert feats_umbrella["is_role_family_match"] == 1.0
            assert feats_mismatch["is_role_family_match"] == 0.0

            # Cross-check live feature matrix against serialized PMISPreprocessor.transform()
            pairs_df = pd.DataFrame(
                [
                    {
                        "pair_id": "p1",
                        "candidate_id": "STU-RF-EXACT",
                        "internship_id": "INT-RF-BACKEND",
                        "skill_overlap_ratio": feats_exact["skill_overlap_ratio"],
                        "education_tier_delta": feats_exact["education_tier_delta"],
                        "is_education_eligible": feats_exact["is_education_eligible"],
                        "location_distance_km": feats_exact["location_distance_km"],
                        "is_same_district": feats_exact["is_same_district"],
                        "is_same_state": feats_exact["is_same_state"],
                        "is_role_family_match": feats_exact["is_role_family_match"],
                    }
                ]
            )
            cands_df = pd.DataFrame(
                [
                    {
                        "candidate_id": "STU-RF-EXACT",
                        "experience_months": c_dc["STU-RF-EXACT"].experience_months,
                        "gpa_or_percentage": c_dc["STU-RF-EXACT"].gpa_or_percentage,
                        "willing_to_relocate": c_dc["STU-RF-EXACT"].willing_to_relocate,
                    }
                ]
            )
            ints_df = pd.DataFrame(
                [
                    {
                        "internship_id": "INT-RF-BACKEND",
                        "is_remote": int_obj.is_remote,
                        "total_openings": int_obj.total_openings,
                    }
                ]
            )
            X_prep, _, _ = scoring.preprocessor.transform(pairs_df, cands_df, ints_df)
            for col in APPROVED_FEATURE_NAMES:
                assert float(X_prep.iloc[0][col]) == pytest.approx(feats_exact[col])

        claimed = worker.claim_next_run(lease_seconds=30)
        assert claimed is not None and claimed[0] == run_id
        worker.execute_run(run_id=claimed[0], fencing_token=claimed[1], enable_watchdog=False)

        with Session() as db:
            score_rows = {
                r.candidate_id: r.compatibility_score
                for r in db.execute(
                    select(CompatibilityScoreRecord).where(CompatibilityScoreRecord.run_id == run_id)
                )
                .scalars()
                .all()
            }
            assert score_rows["STU-RF-EXACT"] == pytest.approx(score_rows["STU-RF-UMBRELLA"])
            assert score_rows["STU-RF-EXACT"] > score_rows["STU-RF-MISMATCH"]


class TestGpaPreprocessingParityEndToEnd:
    def test_null_omitted_zero_and_valid_gpa_end_to_end(self, live_parity_env):
        client = live_parity_env["client"]
        worker = live_parity_env["worker"]
        scoring: CompatibilityScoringService = live_parity_env["scoring"]
        Session = live_parity_env["session_factory"]
        secret = live_parity_env["jwt_secret"]
        admin_headers = live_parity_env["admin_headers"]

        emp = _auth_header(secret, Role.EMPLOYER, "emp-gpa", "ORG-GPA")
        stu_omitted = _auth_header(secret, Role.APPLICANT, "STU-GPA-OMIT")
        stu_null = _auth_header(secret, Role.APPLICANT, "STU-GPA-NULL")
        stu_75 = _auth_header(secret, Role.APPLICANT, "STU-GPA-75")
        stu_zero = _auth_header(secret, Role.APPLICANT, "STU-GPA-ZERO")
        stu_valid = _auth_header(secret, Role.APPLICANT, "STU-GPA-91")

        assert (
            client.post(
                "/api/v1/companies/me/internships",
                headers=emp,
                json={
                    "internship_id": "INT-GPA-01",
                    "organization_name": "GPA Parity Org",
                    "title": "ML Intern",
                    "min_education_tier": "Graduate_Technical",
                    "total_openings": 1,
                    "required_skills": ["Python"],
                    "social_category_quotas": {"GEN": 1},
                },
            ).status_code
            == 201
        )

        # Build candidates differing strictly by how GPA is supplied
        payload_specs: list[tuple[Dict[str, str], str, Any]] = [
            (stu_omitted, "Omitted GPA", "__OMIT__"),
            (stu_null, "Null GPA", None),
            (stu_75, "Median 75 GPA", 75.0),
            (stu_zero, "Zero GPA", 0.0),
            (stu_valid, "Valid 91.5 GPA", 91.5),
        ]
        for hdr, name, gpa_spec in payload_specs:
            body: Dict[str, Any] = {
                "full_name": name,
                "age": 22,
                "annual_family_income_inr": 250000.0,
                "govt_job_family_member": False,
                "prior_nats_naps": False,
                "active_govt_skill_training": False,
                "highest_education_level": "Graduate_Technical",
                "social_category": "GEN",
                "primary_skills": ["Python"],
                "experience_months": 6,
            }
            if gpa_spec != "__OMIT__":
                body["gpa_or_percentage"] = gpa_spec
            res = client.put("/api/v1/students/me/profile", headers=hdr, json=body)
            assert res.status_code == 200
            expected_saved = None if gpa_spec in ("__OMIT__", None) else gpa_spec
            assert res.json()["gpa_or_percentage"] == expected_saved
            assert (
                client.put(
                    "/api/v1/students/me/preferences",
                    headers=hdr,
                    json={"preferences": [{"internship_id": "INT-GPA-01", "preference_rank": 1}]},
                ).status_code
                == 200
            )

        with Session() as db:
            db_gpas = {
                row.student_id: row.gpa_or_percentage
                for row in db.execute(select(StudentProfile)).scalars().all()
            }
            assert db_gpas == {
                "STU-GPA-OMIT": None,
                "STU-GPA-NULL": None,
                "STU-GPA-75": 75.0,
                "STU-GPA-ZERO": 0.0,
                "STU-GPA-91": 91.5,
            }

        sub = client.post(
            "/api/v1/allocations/runs",
            headers={**admin_headers, "Idempotency-Key": "b12b-gpa-parity-01"},
            json={"data_source": "database", "dereservation_mode": "rematch", "master_seed": 42},
        )
        assert sub.status_code == 202
        run_id = sub.json()["run_id"]

        with Session() as db:
            snap = db.execute(select(AllocationSnapshot).where(AllocationSnapshot.run_id == run_id)).scalar_one()
            snap_gpas = {c["candidate_id"]: c["gpa_or_percentage"] for c in snap.snapshot_payload["candidates"]}
            assert snap_gpas == {
                "STU-GPA-OMIT": None,
                "STU-GPA-NULL": None,
                "STU-GPA-75": 75.0,
                "STU-GPA-ZERO": 0.0,
                "STU-GPA-91": 91.5,
            }

            c_dc, i_dc, _, _ = deserialize_snapshot(snap)
            assert c_dc["STU-GPA-OMIT"].gpa_or_percentage is None
            assert c_dc["STU-GPA-NULL"].gpa_or_percentage is None
            assert c_dc["STU-GPA-75"].gpa_or_percentage == 75.0
            assert c_dc["STU-GPA-ZERO"].gpa_or_percentage == 0.0
            assert c_dc["STU-GPA-91"].gpa_or_percentage == 91.5

            int_obj = i_dc["INT-GPA-01"]
            assert scoring.extract_features(c_dc["STU-GPA-OMIT"], int_obj)["gpa_or_percentage"] == 75.0
            assert scoring.extract_features(c_dc["STU-GPA-NULL"], int_obj)["gpa_or_percentage"] == 75.0
            assert scoring.extract_features(c_dc["STU-GPA-75"], int_obj)["gpa_or_percentage"] == 75.0
            assert scoring.extract_features(c_dc["STU-GPA-ZERO"], int_obj)["gpa_or_percentage"] == 0.0
            assert scoring.extract_features(c_dc["STU-GPA-91"], int_obj)["gpa_or_percentage"] == 91.5

        captured_features: Dict[str, Dict[str, float]] = {}
        orig_score_batch = scoring.score_batch

        def spy_score_batch(batch_items):
            for c_id, _i_id, feat_dict, _is_elig, _reasons in batch_items:
                captured_features[c_id] = dict(feat_dict)
            return orig_score_batch(batch_items)

        scoring.score_batch = spy_score_batch  # type: ignore[method-assign]
        try:
            claimed = worker.claim_next_run(lease_seconds=30)
            assert claimed is not None and claimed[0] == run_id
            worker.execute_run(run_id=claimed[0], fencing_token=claimed[1], enable_watchdog=False)
        finally:
            scoring.score_batch = orig_score_batch  # type: ignore[method-assign]

        assert captured_features["STU-GPA-OMIT"]["gpa_or_percentage"] == 75.0
        assert captured_features["STU-GPA-NULL"]["gpa_or_percentage"] == 75.0
        assert captured_features["STU-GPA-75"]["gpa_or_percentage"] == 75.0
        assert captured_features["STU-GPA-ZERO"]["gpa_or_percentage"] == 0.0
        assert captured_features["STU-GPA-91"]["gpa_or_percentage"] == 91.5

        with Session() as db:
            score_rows = {
                r.candidate_id: r.compatibility_score
                for r in db.execute(
                    select(CompatibilityScoreRecord).where(CompatibilityScoreRecord.run_id == run_id)
                )
                .scalars()
                .all()
            }
            # Omitted and explicit NULL must score identically to authoritative 75.0 median
            assert score_rows["STU-GPA-OMIT"] == pytest.approx(score_rows["STU-GPA-75"])
            assert score_rows["STU-GPA-NULL"] == pytest.approx(score_rows["STU-GPA-75"])

    def test_legacy_snapshot_missing_new_fields_deserializes_to_authoritative_defaults(self, live_parity_env):
        scoring: CompatibilityScoringService = live_parity_env["scoring"]
        legacy_snapshot = AllocationSnapshot(
            snapshot_id="snap-legacy-b12b",
            run_id="run-legacy-b12b",
            input_sha256="0" * 64,
            candidate_count=2,
            internship_count=1,
            scenario_id="SCEN-LEGACY",
            snapshot_payload={
                "candidates": [
                    {
                        "candidate_id": "LEG-C1",
                        "age": 22,
                        "annual_family_income_inr": 250000.0,
                        "govt_job_family_member": False,
                        "prior_nats_naps": False,
                        "active_govt_skill_training": False,
                        "highest_education_level": "Graduate_Technical",
                        "primary_skills": ["Python"],
                        "gpa_or_percentage": 0.0,
                    },
                    {
                        "candidate_id": "LEG-C2",
                        "age": 22,
                        "annual_family_income_inr": 250000.0,
                        "govt_job_family_member": False,
                        "prior_nats_naps": False,
                        "active_govt_skill_training": False,
                        "highest_education_level": "Graduate_Technical",
                        "primary_skills": ["Python"],
                    },
                ],
                "internships": [
                    {
                        "internship_id": "LEG-I1",
                        "organization_name": "Legacy Org",
                        "min_education_tier": "Graduate_Technical",
                        "total_openings": 1,
                        "required_skills": ["Python"],
                    }
                ],
                "preferences": [],
                "scenario": {},
            },
        )
        c_dc, i_dc, _, _ = deserialize_snapshot(legacy_snapshot)
        assert c_dc["LEG-C1"].gpa_or_percentage == 0.0
        assert c_dc["LEG-C2"].gpa_or_percentage is None
        assert c_dc["LEG-C2"].role_family_preference is None
        assert i_dc["LEG-I1"].role_family is None
        assert scoring.extract_features(c_dc["LEG-C1"], i_dc["LEG-I1"])["gpa_or_percentage"] == 0.0
        assert scoring.extract_features(c_dc["LEG-C2"], i_dc["LEG-I1"])["gpa_or_percentage"] == 75.0
        assert scoring.extract_features(c_dc["LEG-C2"], i_dc["LEG-I1"])["is_role_family_match"] == 0.0
