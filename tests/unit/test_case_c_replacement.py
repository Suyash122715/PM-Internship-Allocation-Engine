"""
PMIS Batch 10C Case C Constrained Quota-Aware Replacement Unit & API Tests
==========================================================================
Covers TC-C-01 through TC-C-11 against approved policies POL-C-01..POL-C-05
and deterministic constrained submarket batch matching.
"""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.allocation.service import AllocationService
from src.api.app import create_app
from src.api.config import APIConfig
from src.api.security import Role, create_access_token
from src.database.models import (
    AllocationOffer,
    AllocationSnapshot,
    Base,
    OfferVacancy,
    StudentProfile,
    utc_now,
)
from src.database.replacement_repository import CaseCReplacementRepository
from src.models.inference_service import CompatibilityScoringService
from src.workers.allocation_worker import AllocationWorker


@pytest.fixture
def case_c_env():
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
        jwt_secret_key="batch10-case-c-test-secret-key-0123456789",
        admin_api_key="batch10-case-c-admin-key",
    )
    app = create_app(api_config=cfg, session_factory=Session)
    client = TestClient(app)

    scoring_service = CompatibilityScoringService(verify_hashes=True)
    worker = AllocationWorker(
        session_factory=Session,
        worker_id="batch10-unit-worker",
        scoring_service=scoring_service,
        allocation_service=AllocationService(scoring_service),
    )

    yield {
        "client": client,
        "worker": worker,
        "session_factory": Session,
        "secret": cfg.jwt_secret_key,
        "admin_key": cfg.admin_key if hasattr(cfg, "admin_key") else cfg.admin_api_key,
    }

    Base.metadata.drop_all(engine)
    engine.dispose()


def _jwt(secret: str, role: Role, user_id: str, org_id: str | None = None) -> dict[str, str]:
    token = create_access_token(
        user_id=user_id,
        role=role,
        secret_key=secret,
        organization_id=org_id,
        expires_in_seconds=3600,
    )
    return {"Authorization": f"Bearer {token}"}


def _cand_payload(
    cid: str,
    *,
    category: str = "GEN",
    age: int = 22,
    skills: list[str] | None = None,
    gpa: float = 80.0,
    exp: int = 6,
) -> dict:
    return {
        "candidate_id": cid,
        "age": age,
        "annual_family_income_inr": 250000.0,
        "govt_job_family_member": False,
        "highest_education_level": "Graduate_Technical",
        "institution_type": "Normal",
        "social_category": category,
        "is_aspirational_district": False,
        "willing_to_relocate": True,
        "primary_skills": skills if skills is not None else ["Python"],
        "experience_months": exp,
        "gpa_or_percentage": gpa,
    }


def _int_payload(
    int_id: str,
    *,
    org_name: str = "Org One",
    openings: int = 1,
    quotas: dict[str, int] | None = None,
    skills: list[str] | None = None,
) -> dict:
    return {
        "internship_id": int_id,
        "organization_name": org_name,
        "min_education_tier": "Graduate_Technical",
        "total_openings": openings,
        "is_remote": True,
        "required_skills": skills if skills is not None else ["Python"],
        "social_category_quotas": quotas if quotas is not None else {"GEN": openings},
        "monthly_stipend_inr": 8000.0,
    }


def _run_payload_market(
    env,
    *,
    candidates: list[dict],
    internships: list[dict],
    preferences: list[dict],
    replacement_mode: str = "CONSTRAINED_QUOTA_REFILL",
    max_waves: int = 2,
    ttl_hours: int = 72,
    cutoff_hours: int = 120,
    scenario_overrides: dict | None = None,
    min_cutoff: float = 0.0,
) -> str:
    client = env["client"]
    worker = env["worker"]
    admin_hdr = {"X-API-Key": env["admin_key"]}

    body = {
        "scenario_id": "SCEN-CASE-C-UNIT",
        "data_source": "payload",
        "candidates": candidates,
        "internships": internships,
        "preferences": preferences,
        "min_compatibility_cutoff": min_cutoff,
        "replacement_mode": replacement_mode,
        "max_replacement_waves": max_waves,
        "replacement_ttl_hours": ttl_hours,
        "replacement_cutoff_at": (utc_now() + timedelta(hours=cutoff_hours)).isoformat()
        if replacement_mode == "CONSTRAINED_QUOTA_REFILL"
        else None,
    }
    if scenario_overrides:
        body["scenario_overrides"] = scenario_overrides

    sub = client.post("/api/v1/allocations/runs", headers=admin_hdr, json=body)
    assert sub.status_code == 202, sub.text
    run_id = sub.json()["run_id"]

    claimed = worker.claim_next_run(lease_seconds=30)
    assert claimed is not None and claimed[0] == run_id
    worker.execute_run(run_id=run_id, fencing_token=claimed[1], enable_watchdog=False)
    return run_id


def test_disabled_default_and_cutoff_validation(case_c_env):
    client = case_c_env["client"]
    admin_hdr = {"X-API-Key": case_c_env["admin_key"]}

    # Missing cutoff when enabling Case C fails POL-C-03 validation
    bad = client.post(
        "/api/v1/allocations/runs",
        headers=admin_hdr,
        json={
            "scenario_id": "SCEN-NO-CUTOFF",
            "data_source": "payload",
            "candidates": [_cand_payload("C1")],
            "internships": [_int_payload("I1")],
            "preferences": [{"candidate_id": "C1", "internship_id": "I1", "preference_rank": 1}],
            "replacement_mode": "CONSTRAINED_QUOTA_REFILL",
        },
    )
    assert bad.status_code == 422

    # Default run has replacement_mode=DISABLED; manual process returns 409 CASE_C_DISABLED
    run_id = _run_payload_market(
        case_c_env,
        candidates=[_cand_payload("C1")],
        internships=[_int_payload("I1")],
        preferences=[{"candidate_id": "C1", "internship_id": "I1", "preference_rank": 1}],
        replacement_mode="DISABLED",
    )
    vacs = client.get(f"/api/v1/allocations/runs/{run_id}/vacancies", headers=admin_hdr)
    assert vacs.status_code == 200
    assert vacs.json()["replacement_mode"] == "DISABLED"

    proc = client.post(f"/api/v1/allocations/runs/{run_id}/replacement/process", headers=admin_hdr)
    assert proc.status_code == 409
    assert proc.json()["error"]["code"] == "CASE_C_DISABLED"


def test_tc_c01_c02_c03_decline_expiry_no_eligible_and_rbac(case_c_env):
    client = case_c_env["client"]
    Session = case_c_env["session_factory"]
    secret = case_c_env["secret"]
    admin_hdr = {"X-API-Key": case_c_env["admin_key"]}

    run_id = _run_payload_market(
        case_c_env,
        candidates=[
            _cand_payload("C1", skills=["Python"], gpa=92.0, exp=12),
            _cand_payload("C2", skills=["Python"], gpa=82.0, exp=6),
            _cand_payload("C3", skills=[], gpa=60.0, exp=0),
            _cand_payload("C_INELIG", age=28, skills=["Python"], gpa=95.0, exp=24),
        ],
        internships=[_int_payload("I1", org_name="Org Alpha", openings=1, quotas={"GEN": 1})],
        preferences=[
            {"candidate_id": "C1", "internship_id": "I1", "preference_rank": 1},
            {"candidate_id": "C2", "internship_id": "I1", "preference_rank": 1},
            {"candidate_id": "C3", "internship_id": "I1", "preference_rank": 1},
            {"candidate_id": "C_INELIG", "internship_id": "I1", "preference_rank": 1},
        ],
    )

    with Session() as db:
        wave1 = db.execute(select(AllocationOffer).where(AllocationOffer.run_id == run_id)).scalar_one()
        first_cid = wave1.candidate_id
        other_elig = "C2" if first_cid != "C2" else "C1"

    # RBAC: applicant and employer cannot inspect run vacancies or process replacements
    h_first = _jwt(secret, Role.APPLICANT, first_cid)
    h_emp = _jwt(secret, Role.EMPLOYER, "emp-1", "Org Alpha")
    assert client.get(f"/api/v1/allocations/runs/{run_id}/vacancies", headers=h_first).status_code == 403
    assert client.post(f"/api/v1/allocations/runs/{run_id}/replacement/process", headers=h_emp).status_code == 403

    # TC-C-01: Wave 1 candidate declines -> C2/C3 waitlisted -> highest eligible fills Wave 2
    dec = client.post(
        f"/api/v1/students/me/allocations/{run_id}/offer/decline",
        headers=h_first,
        json={"reason": "Accepted fellowship"},
    )
    assert dec.status_code == 200
    assert dec.json()["status"] == "DECLINED"

    # Worker processes vacancy
    proc = client.post(f"/api/v1/allocations/runs/{run_id}/replacement/process", headers=admin_hdr)
    assert proc.status_code == 200
    assert proc.json()["filled_count"] == 1
    assert proc.json()["exhausted_count"] == 0

    with Session() as db:
        offers = db.execute(select(AllocationOffer).where(AllocationOffer.run_id == run_id)).scalars().all()
        wave2 = next(o for o in offers if o.wave_number == 2)
        assert wave2.candidate_id == other_elig
        assert wave2.replaced_from_offer_id == wave1.offer_id
        assert wave2.candidate_id != "C_INELIG"

    # Student Wave-2 explanation and offer visibility
    h_second = _jwt(secret, Role.APPLICANT, other_elig)
    exp = client.get(f"/api/v1/students/me/allocations/{run_id}", headers=h_second)
    assert exp.status_code == 200
    assert exp.json()["is_matched"] is True
    assert exp.json()["offer_wave_number"] == 2
    assert exp.json()["replaced_from_offer_id"] == wave1.offer_id

    # Duplicate processing is idempotent
    proc2 = client.post(f"/api/v1/allocations/runs/{run_id}/replacement/process", headers=admin_hdr)
    assert proc2.status_code == 200
    assert proc2.json()["processed_vacancies"] == 0

    # TC-C-02 + TC-C-10 wave cap: Force Wave-2 offer past deadline and expire -> wave 3 > max_waves=2 => EXHAUSTED
    with Session() as db:
        w2_row = db.execute(
            select(AllocationOffer).where(AllocationOffer.run_id == run_id, AllocationOffer.candidate_id == other_elig)
        ).scalar_one()
        w2_row.expires_at = utc_now() - timedelta(minutes=10)
        db.commit()

    sweep = client.post(f"/api/v1/allocations/runs/{run_id}/offers/expire", headers=admin_hdr)
    assert sweep.status_code == 200
    assert sweep.json()["expired_count"] == 1

    vac_list = client.get(
        f"/api/v1/allocations/runs/{run_id}/vacancies", headers=admin_hdr
    ).json()["vacancies"]
    assert any(
        v["wave_number"] == 3
        and v["status"] == "EXHAUSTED"
        and v["exhaustion_reason"] == "MAX_WAVES_REACHED"
        for v in vac_list
    )


def test_tc_c04_c05_reserved_compartment_and_case_b_rules(case_c_env):
    client = case_c_env["client"]
    Session = case_c_env["session_factory"]
    secret = case_c_env["secret"]
    admin_hdr = {"X-API-Key": case_c_env["admin_key"]}

    # (a) Strict reserved compartment preservation: I1(GEN=1, SC=1).
    # SC seat declines; unmatched GEN candidate has HIGHER skill fit than SC waitlist candidate -> SC MUST win.
    run_id = _run_payload_market(
        case_c_env,
        candidates=[
            _cand_payload("G1", category="GEN", skills=["Python", "Docker"], gpa=95.0, exp=12),
            _cand_payload("S1", category="SC", skills=["Python", "Docker"], gpa=90.0, exp=10),
            _cand_payload("G2", category="GEN", skills=["Python", "Docker"], gpa=88.0, exp=8),
            _cand_payload("S2", category="SC", skills=[], gpa=62.0, exp=1),
        ],
        internships=[_int_payload("I1", openings=2, quotas={"GEN": 1, "SC": 1}, skills=["Python", "Docker"])],
        preferences=[
            {"candidate_id": "G1", "internship_id": "I1", "preference_rank": 1},
            {"candidate_id": "S1", "internship_id": "I1", "preference_rank": 1},
            {"candidate_id": "G2", "internship_id": "I1", "preference_rank": 1},
            {"candidate_id": "S2", "internship_id": "I1", "preference_rank": 1},
        ],
    )

    with Session() as db:
        sc_offer = db.execute(
            select(AllocationOffer).where(AllocationOffer.run_id == run_id, AllocationOffer.allocated_category == "SC")
        ).scalar_one()
        gen_offer = db.execute(
            select(AllocationOffer).where(AllocationOffer.run_id == run_id, AllocationOffer.allocated_category == "GEN")
        ).scalar_one()
        unmatched_gen = "G1" if gen_offer.candidate_id == "G2" else "G2"

    # Freeze GEN holder as ACCEPTED; SC holder declines
    assert client.post(
        f"/api/v1/students/me/allocations/{run_id}/offer/accept",
        headers=_jwt(secret, Role.APPLICANT, gen_offer.candidate_id),
    ).status_code == 200
    assert client.post(
        f"/api/v1/students/me/allocations/{run_id}/offer/decline",
        headers=_jwt(secret, Role.APPLICANT, sc_offer.candidate_id),
    ).status_code == 200

    proc = client.post(f"/api/v1/allocations/runs/{run_id}/replacement/process", headers=admin_hdr).json()
    assert proc["filled_count"] == 1

    with Session() as db:
        offers = db.execute(select(AllocationOffer).where(AllocationOffer.run_id == run_id)).scalars().all()
        g_held = next(o for o in offers if o.offer_id == gen_offer.offer_id)
        assert g_held.status == "ACCEPTED" and g_held.version == 2
        w2 = next(o for o in offers if o.wave_number == 2)
        assert w2.candidate_id == "S2"
        assert w2.allocated_category == "SC"
        assert all(o.candidate_id != unmatched_gen for o in offers)

    # (b) POL-C-02: No eligible SC candidate -> EXHAUSTED, ZERO automatic Case B conversion
    run_no_sc = _run_payload_market(
        case_c_env,
        candidates=[
            _cand_payload("G1", category="GEN", skills=["Python"], gpa=95.0, exp=12),
            _cand_payload("S1", category="SC", skills=["Python"], gpa=90.0, exp=10),
            _cand_payload("G2", category="GEN", skills=["Python"], gpa=88.0, exp=8),
        ],
        internships=[_int_payload("I1", openings=2, quotas={"GEN": 1, "SC": 1})],
        preferences=[
            {"candidate_id": "G1", "internship_id": "I1", "preference_rank": 1},
            {"candidate_id": "S1", "internship_id": "I1", "preference_rank": 1},
            {"candidate_id": "G2", "internship_id": "I1", "preference_rank": 1},
        ],
    )
    assert client.post(
        f"/api/v1/students/me/allocations/{run_no_sc}/offer/decline",
        headers=_jwt(secret, Role.APPLICANT, "S1"),
    ).status_code == 200

    proc_no_sc = client.post(f"/api/v1/allocations/runs/{run_no_sc}/replacement/process", headers=admin_hdr).json()
    assert proc_no_sc["filled_count"] == 0
    assert proc_no_sc["exhausted_count"] == 1

    # (c) Case B executed in initial run converts unfilled SC -> GEN before Wave 1 offers;
    #     declining that GEN beneficiary seat uses preserved initial-run effective_quotas to fill GEN!
    run_case_b = _run_payload_market(
        case_c_env,
        candidates=[
            _cand_payload("G1", category="GEN", skills=["Python"], gpa=95.0, exp=12),
            _cand_payload("G2", category="GEN", skills=["Python"], gpa=88.0, exp=8),
            _cand_payload("G3", category="GEN", skills=["Python"], gpa=78.0, exp=4),
        ],
        internships=[_int_payload("I1", openings=2, quotas={"GEN": 1, "SC": 1})],
        preferences=[
            {"candidate_id": "G1", "internship_id": "I1", "preference_rank": 1},
            {"candidate_id": "G2", "internship_id": "I1", "preference_rank": 1},
            {"candidate_id": "G3", "internship_id": "I1", "preference_rank": 1},
        ],
    )
    with Session() as db:
        w1_offers = db.execute(select(AllocationOffer).where(AllocationOffer.run_id == run_case_b)).scalars().all()
        assert len(w1_offers) == 2
        decliner = w1_offers[1].candidate_id
        unmatched_g = next(c for c in ("G1", "G2", "G3") if c not in {o.candidate_id for o in w1_offers})

    assert client.post(
        f"/api/v1/students/me/allocations/{run_case_b}/offer/decline",
        headers=_jwt(secret, Role.APPLICANT, decliner),
    ).status_code == 200
    proc_cb = client.post(f"/api/v1/allocations/runs/{run_case_b}/replacement/process", headers=admin_hdr).json()
    assert proc_cb["filled_count"] == 1

    with Session() as db:
        w2 = db.execute(
            select(AllocationOffer).where(AllocationOffer.run_id == run_case_b, AllocationOffer.wave_number == 2)
        ).scalar_one()
        assert w2.candidate_id == unmatched_g
        assert w2.allocated_category == "GEN"


def test_tc_c06_pol_c01_batch_submarket_and_pol_c05_onboarding_recheck(case_c_env):
    client = case_c_env["client"]
    Session = case_c_env["session_factory"]
    secret = case_c_env["secret"]
    admin_hdr = {"X-API-Key": case_c_env["admin_key"]}

    # Simultaneous vacancies at I1 and I2 + an OFFERED holder on I2 (C_OFF) who ranked I1 #1:
    # - POL-C-01: C_OFF must NOT be upgraded/superseded from I2.
    # - Batch rule: Unmatched W1 ranked [I1 #1, I2 #2]; W2 ranked [I2 #1].
    #   Force I2 to decline FIRST so its source_offer_id/opened_at is earlier than I1 -> batch matching
    #   must STILL give W1 preference #1 (I1) and W2 (I2)!
    run_id = _run_payload_market(
        case_c_env,
        candidates=[
            _cand_payload("C_I1_TOP", skills=["Python", "Docker", "Kubernetes"], gpa=96.0, exp=12),
            _cand_payload("C_ACC", skills=["Python", "Docker", "Kubernetes"], gpa=92.0, exp=10),
            _cand_payload("C_I2_DEC", skills=["SQL", "Tableau", "PowerBI"], gpa=94.0, exp=12),
            _cand_payload("C_OFF", skills=["SQL", "Tableau", "PowerBI"], gpa=90.0, exp=9),
            _cand_payload("W1", skills=["Python"], gpa=72.0, exp=2),
            _cand_payload("W2", skills=[], gpa=65.0, exp=0),
        ],
        internships=[
            _int_payload("I1", openings=2, quotas={"GEN": 2}, skills=["Python", "Docker", "Kubernetes"]),
            _int_payload("I2", openings=2, quotas={"GEN": 2}, skills=["SQL", "Tableau", "PowerBI"]),
        ],
        preferences=[
            {"candidate_id": "C_I1_TOP", "internship_id": "I1", "preference_rank": 1},
            {"candidate_id": "C_ACC", "internship_id": "I1", "preference_rank": 1},
            {"candidate_id": "C_I2_DEC", "internship_id": "I2", "preference_rank": 1},
            {"candidate_id": "C_OFF", "internship_id": "I1", "preference_rank": 1},
            {"candidate_id": "C_OFF", "internship_id": "I2", "preference_rank": 2},
            {"candidate_id": "W1", "internship_id": "I1", "preference_rank": 1},
            {"candidate_id": "W1", "internship_id": "I2", "preference_rank": 2},
            {"candidate_id": "W2", "internship_id": "I2", "preference_rank": 1},
        ],
    )

    # C_ACC accepts I1 (permanently frozen); C_OFF stays unaccepted OFFERED on I2.
    assert client.post(
        f"/api/v1/students/me/allocations/{run_id}/offer/accept",
        headers=_jwt(secret, Role.APPLICANT, "C_ACC"),
    ).status_code == 200

    # I2 seat declines FIRST, then I1 seat declines SECOND before batch replacement runs
    assert client.post(
        f"/api/v1/students/me/allocations/{run_id}/offer/decline",
        headers=_jwt(secret, Role.APPLICANT, "C_I2_DEC"),
    ).status_code == 200
    assert client.post(
        f"/api/v1/students/me/allocations/{run_id}/offer/decline",
        headers=_jwt(secret, Role.APPLICANT, "C_I1_TOP"),
    ).status_code == 200

    proc = client.post(f"/api/v1/allocations/runs/{run_id}/replacement/process", headers=admin_hdr).json()
    assert proc["filled_count"] == 2

    with Session() as db:
        offers = {
            o.candidate_id: o
            for o in db.execute(select(AllocationOffer).where(AllocationOffer.run_id == run_id)).scalars().all()
        }
        assert offers["C_ACC"].status == "ACCEPTED" and offers["C_ACC"].internship_id == "I1"
        assert (
            offers["C_OFF"].status == "OFFERED"
            and offers["C_OFF"].internship_id == "I2"
            and offers["C_OFF"].wave_number == 1
        )
        assert offers["W1"].internship_id == "I1" and offers["W1"].wave_number == 2
        assert offers["W2"].internship_id == "I2" and offers["W2"].wave_number == 2

    # POL-C-05 optional onboarding check & TC-C-11 rollback test
    run_p5 = _run_payload_market(
        case_c_env,
        candidates=[
            _cand_payload("A1", skills=["Python"], gpa=92.0),
            _cand_payload("A2", skills=["Python"], gpa=82.0),
        ],
        internships=[_int_payload("I1", openings=1, quotas={"GEN": 1})],
        preferences=[
            {"candidate_id": "A1", "internship_id": "I1", "preference_rank": 1},
            {"candidate_id": "A2", "internship_id": "I1", "preference_rank": 1},
        ],
    )
    assert client.post(
        f"/api/v1/students/me/allocations/{run_p5}/offer/decline",
        headers=_jwt(secret, Role.APPLICANT, "A1"),
    ).status_code == 200

    # Live profile updated to age 27 -> optional onboarding validation blocks A2 without mutating snapshot!
    with Session() as db:
        db.add(
            StudentProfile(
                student_id="A2",
                full_name="Aged Out",
                age=27,
                annual_family_income_inr=100000.0,
                govt_job_family_member=False,
                highest_education_level="Graduate_Technical",
                institution_type="Normal",
                social_category="GEN",
                willing_to_relocate=True,
                primary_skills=["Python"],
                experience_months=0,
                gpa_or_percentage=82.0,
            )
        )
        snap_before = db.execute(
            select(AllocationSnapshot).where(AllocationSnapshot.run_id == run_p5)
        ).scalar_one().input_sha256
        db.commit()

    # TC-C-11 Rollback guard: raise midway through commit and assert zero partial writes
    with Session() as db:
        with patch.object(CaseCReplacementRepository, "_mark_vacancy_exhausted", side_effect=RuntimeError("boom")):
            with pytest.raises(RuntimeError):
                CaseCReplacementRepository(db).process_pending_vacancies(
                    run_p5, enable_onboarding_recheck=True, auto_commit=True
                )
            db.rollback()

        assert db.execute(
            select(OfferVacancy).where(OfferVacancy.run_id == run_p5)
        ).scalar_one().status == "PENDING"

    # Normal onboarding check exhausts vacancy and preserves frozen snapshot
    proc_p5 = client.post(
        f"/api/v1/allocations/runs/{run_p5}/replacement/process",
        headers=admin_hdr,
        json={"enable_onboarding_recheck": True},
    ).json()
    assert proc_p5["filled_count"] == 0
    assert proc_p5["exhausted_count"] == 1

    with Session() as db:
        snap_after = db.execute(
            select(AllocationSnapshot).where(AllocationSnapshot.run_id == run_p5)
        ).scalar_one().input_sha256
        assert snap_after == snap_before


def test_worker_crash_isolation_and_restart_recovery(case_c_env):
    client = case_c_env["client"]
    Session = case_c_env["session_factory"]
    secret = case_c_env["secret"]
    worker = case_c_env["worker"]

    run_id = _run_payload_market(
        case_c_env,
        candidates=[
            _cand_payload("WR-1", skills=["Python"], gpa=92.0),
            _cand_payload("WR-2", skills=["Python"], gpa=80.0),
        ],
        internships=[_int_payload("I1", openings=1, quotas={"GEN": 1})],
        preferences=[
            {"candidate_id": "WR-1", "internship_id": "I1", "preference_rank": 1},
            {"candidate_id": "WR-2", "internship_id": "I1", "preference_rank": 1},
        ],
    )
    assert client.post(
        f"/api/v1/students/me/allocations/{run_id}/offer/decline",
        headers=_jwt(secret, Role.APPLICANT, "WR-1"),
    ).status_code == 200

    # Simulate transient worker crash before commit -> isolate error without partial rows
    with patch.object(CaseCReplacementRepository, "process_pending_vacancies", side_effect=RuntimeError("crash")):
        summaries_err = worker.process_case_c_vacancies()
        assert summaries_err == []

    # Worker restart recovers cleanly and refills PENDING vacancy once
    summaries_ok = worker.process_case_c_vacancies()
    assert len(summaries_ok) == 1
    assert summaries_ok[0]["filled_count"] == 1
    with Session() as db:
        v = db.execute(select(OfferVacancy).where(OfferVacancy.run_id == run_id)).scalar_one()
        assert v.status == "FILLED"
        w2 = db.execute(
            select(AllocationOffer).where(AllocationOffer.run_id == run_id, AllocationOffer.candidate_id == "WR-2")
        ).scalar_one()
        assert w2.wave_number == 2
