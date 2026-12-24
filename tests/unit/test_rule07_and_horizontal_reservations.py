"""
Tests for Phase 1B: RULE-07 (NATS/NAPS & Active Govt Skill Training) and
Compartmentalized Horizontal Reservations (Women 33%, PwD 4%).

Covers approved policy decisions D1–D6:
- D1: Two explicit boolean fields (prior_nats_naps, active_govt_skill_training);
      unknown/NULL never silently passes statutory eligibility on DB flows.
- D2: floor(compartment_seats * reservation_percentage / 100) per vertical compartment.
- D3: Overlapping Women + PwD eligibility counts toward both horizontal targets.
- D4: No cross-category spillover; merit fallback inside same compartment + audit shortfall.
- D5: enforce_horizontal_reservations=False by default (backward compatible).
- D6: Case B recomputes horizontal targets on converted GEN compartment in Round 2.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.allocation.eligibility import EligibilityEngine
from src.allocation.internship_priority import ApplicantPriority, InternshipPriorityEngine
from src.allocation.quota_policy import (
    QuotaChoiceFunction,
    QuotaDeferredAcceptanceEngine,
    compute_horizontal_targets,
)
from src.allocation.replacement import DeReservationManager
from src.allocation.schemas import (
    AllocationScenario,
    CandidateProfile,
    InternshipListing,
)
from src.allocation.validators import AllocationValidator
from src.api.services.snapshot_builder import _validate_and_serialize_candidate
from src.database.models import (
    AllocationOffer,
    AllocationResult,
    AllocationRun,
    AllocationSnapshot,
    Base,
    CompatibilityScoreRecord,
    OfferVacancy,
    StudentProfile,
    ValidationReportRecord,
)
from src.database.replacement_repository import CaseCReplacementRepository
from src.workers.snapshot_validator import compute_payload_sha256, deserialize_snapshot


def _cand(
    cid: str,
    *,
    social_category: str = "GEN",
    gender: str = "Male",
    pwd_status: bool = False,
    prior_nats_naps: bool | None = False,
    active_govt_skill_training: bool | None = False,
) -> CandidateProfile:
    return CandidateProfile(
        candidate_id=cid,
        age=22,
        annual_family_income_inr=250000.0,
        govt_job_family_member=False,
        highest_education_level="Graduate_Technical",
        social_category=social_category,
        gender=gender,
        pwd_status=pwd_status,
        prior_nats_naps=prior_nats_naps,
        active_govt_skill_training=active_govt_skill_training,
    )


def _priority(cid: str, iid: str, score: float, rank: int = 1) -> ApplicantPriority:
    return ApplicantPriority(
        candidate_id=cid,
        priority_score=score,
        compatibility_score=score,
        preference_rank=rank,
        is_aspirational=False,
        tie_breaker=1000,
    )


class TestRule07EligibilityAndUnknownLegacyProfiles:
    def test_prior_nats_naps_true_disqualifies(self):
        eng = EligibilityEngine()
        res = eng.check_candidate_statutory_eligibility(_cand("C1", prior_nats_naps=True))
        assert res.is_eligible is False
        assert any("RULE-07" in r and "NATS/NAPS" in r for r in res.failure_reasons)

    def test_active_govt_skill_training_true_disqualifies(self):
        eng = EligibilityEngine()
        res = eng.check_candidate_statutory_eligibility(_cand("C2", active_govt_skill_training=True))
        assert res.is_eligible is False
        assert any("RULE-07" in r and "skill training" in r for r in res.failure_reasons)

    def test_unknown_rule07_rejected_when_declaration_required(self):
        eng = EligibilityEngine()
        res = eng.check_candidate_statutory_eligibility(
            _cand("C3", prior_nats_naps=None, active_govt_skill_training=None),
            require_rule07_declaration=True,
        )
        assert res.is_eligible is False
        assert len(res.failure_reasons) == 2

    def test_both_false_passes_rule07(self):
        eng = EligibilityEngine()
        res = eng.check_candidate_statutory_eligibility(
            _cand("C4", prior_nats_naps=False, active_govt_skill_training=False),
            require_rule07_declaration=True,
        )
        assert res.is_eligible is True

    def test_snapshot_builder_excludes_legacy_null_rule07_profile(self):
        engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
            future=True,
        )
        Base.metadata.create_all(engine)
        sf = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

        with sf() as db:
            db.add(
                StudentProfile(
                    student_id="LEGACY-01",
                    full_name="Legacy Unknown",
                    age=22,
                    annual_family_income_inr=200000.0,
                    govt_job_family_member=False,
                    highest_education_level="Graduate_Technical",
                    social_category="GEN",
                    prior_nats_naps=None,
                    active_govt_skill_training=None,
                )
            )
            db.commit()
            prof = db.execute(select(StudentProfile)).scalar_one()
            serialized = _validate_and_serialize_candidate(prof, EligibilityEngine())
            assert serialized is None
        engine.dispose()

    def test_historical_snapshot_deserializes_with_horizontal_flag_false(self):
        payload = {
            "candidates": [
                {
                    "candidate_id": "HIST-C1",
                    "age": 22,
                    "annual_family_income_inr": 250000.0,
                    "govt_job_family_member": False,
                    "highest_education_level": "Graduate_Technical",
                    "social_category": "GEN",
                }
            ],
            "internships": [
                {
                    "internship_id": "HIST-I1",
                    "organization_name": "Hist Org",
                    "min_education_tier": "Graduate_Technical",
                    "total_openings": 2,
                    "social_category_quotas": {"GEN": 2},
                }
            ],
            "preferences": [{"candidate_id": "HIST-C1", "internship_id": "HIST-I1", "preference_rank": 1}],
            "scenario": {"scenario_id": "OLD-SCEN"},
        }
        snap = AllocationSnapshot(run_id="hist-run-1", snapshot_payload=payload)
        cands, ints, _prefs, scen = deserialize_snapshot(snap)
        assert scen.enforce_horizontal_reservations is False
        assert cands["HIST-C1"].prior_nats_naps is None
        assert ints["HIST-I1"].women_reservation_pct == 33.0
        assert ints["HIST-I1"].pwd_reservation_pct == 4.0


class TestHorizontalReservationsD2ToD6:
    def test_floor_rounding_examples_d2(self):
        assert compute_horizontal_targets(1, 33.0, 4.0) == (0, 0)
        assert compute_horizontal_targets(3, 33.0, 4.0) == (0, 0)
        assert compute_horizontal_targets(4, 33.0, 4.0) == (1, 0)
        assert compute_horizontal_targets(10, 33.0, 4.0) == (3, 0)
        assert compute_horizontal_targets(25, 33.0, 4.0) == (8, 1)

    def test_feature_flag_disabled_preserves_vertical_only_behavior_d5(self):
        listing = InternshipListing(
            internship_id="INT-1",
            organization_name="Org",
            min_education_tier="Graduate_Technical",
            total_openings=4,
            social_category_quotas={"GEN": 4},
            women_reservation_pct=33.0,  # floor(4 * 0.33) = 1
        )
        cands = {
            "M1": _cand("M1", gender="Male"),
            "M2": _cand("M2", gender="Male"),
            "M3": _cand("M3", gender="Male"),
            "M4": _cand("M4", gender="Male"),
            "F1": _cand("F1", gender="Female"),
        }
        pool = {
            "M1": _priority("M1", "INT-1", 95),
            "M2": _priority("M2", "INT-1", 90),
            "M3": _priority("M3", "INT-1", 85),
            "M4": _priority("M4", "INT-1", 80),
            "F1": _priority("F1", "INT-1", 70),
        }
        res_off = QuotaChoiceFunction.select_cohort(pool, cands, listing, enforce_horizontal=False)
        assert set(res_off.selected_candidates.keys()) == {"M1", "M2", "M3", "M4"}

        res_on = QuotaChoiceFunction.select_cohort(pool, cands, listing, enforce_horizontal=True)
        assert set(res_on.selected_candidates.keys()) == {"M1", "M2", "M3", "F1"}
        assert res_on.horizontal_shortfalls["GEN"]["women_held"] == 1
        assert res_on.horizontal_shortfalls["GEN"]["women_shortfall"] == 0

    def test_overlapping_woman_pwd_counts_toward_both_targets_d3(self):
        listing = InternshipListing(
            internship_id="INT-OVERLAP",
            organization_name="Org",
            min_education_tier="Graduate_Technical",
            total_openings=4,
            social_category_quotas={"GEN": 4},
            women_reservation_pct=25.0,  # floor(4 * 0.25) = 1
            pwd_reservation_pct=25.0,    # floor(4 * 0.25) = 1
        )
        cands = {
            "M1": _cand("M1", gender="Male", pwd_status=False),
            "M2": _cand("M2", gender="Male", pwd_status=False),
            "M3": _cand("M3", gender="Male", pwd_status=False),
            "M4": _cand("M4", gender="Male", pwd_status=False),
            "FPWD": _cand("FPWD", gender="Female", pwd_status=True),
        }
        pool = {
            "M1": _priority("M1", "INT-OVERLAP", 95),
            "M2": _priority("M2", "INT-OVERLAP", 90),
            "M3": _priority("M3", "INT-OVERLAP", 85),
            "M4": _priority("M4", "INT-OVERLAP", 80),
            "FPWD": _priority("FPWD", "INT-OVERLAP", 60),
        }
        res = QuotaChoiceFunction.select_cohort(pool, cands, listing, enforce_horizontal=True)
        assert set(res.selected_candidates.keys()) == {"M1", "M2", "M3", "FPWD"}
        info = res.horizontal_shortfalls["GEN"]
        assert info["women_held"] == 1 and info["women_shortfall"] == 0
        assert info["pwd_held"] == 1 and info["pwd_shortfall"] == 0

    def test_shortfall_fills_same_compartment_without_spillover_d4(self):
        listing = InternshipListing(
            internship_id="INT-SHORT",
            organization_name="Org",
            min_education_tier="Graduate_Technical",
            total_openings=4,
            social_category_quotas={"GEN": 2, "SC": 2},
            women_reservation_pct=50.0,  # GEN target=1, SC target=1
            pwd_reservation_pct=0.0,
        )
        cands = {
            "GF1": _cand("GF1", social_category="GEN", gender="Female"),
            "GF2": _cand("GF2", social_category="GEN", gender="Female"),
            "SCM1": _cand("SCM1", social_category="SC", gender="Male"),
            "SCM2": _cand("SCM2", social_category="SC", gender="Male"),
        }
        pool = {
            "GF1": _priority("GF1", "INT-SHORT", 90),
            "GF2": _priority("GF2", "INT-SHORT", 85),
            "SCM1": _priority("SCM1", "INT-SHORT", 70),
            "SCM2": _priority("SCM2", "INT-SHORT", 65),
        }
        res = QuotaChoiceFunction.select_cohort(pool, cands, listing, enforce_horizontal=True)
        # All 4 seats filled (no artificial vacancy, no spillover across GEN/SC)
        assert len(res.selected_candidates) == 4
        assert res.horizontal_shortfalls["SC"]["women_target"] == 1
        assert res.horizontal_shortfalls["SC"]["women_held"] == 0
        assert res.horizontal_shortfalls["SC"]["women_shortfall"] == 1

    def test_case_b_recomputes_horizontal_targets_on_expanded_gen_d6(self):
        listing = InternshipListing(
            internship_id="INT-CB",
            organization_name="Org",
            min_education_tier="Graduate_Technical",
            total_openings=4,
            social_category_quotas={"GEN": 2, "ST": 2},
            women_reservation_pct=33.0,
            pwd_reservation_pct=0.0,
        )
        cands = {
            "M1": _cand("M1", social_category="GEN", gender="Male"),
            "M2": _cand("M2", social_category="GEN", gender="Male"),
            "M3": _cand("M3", social_category="GEN", gender="Male"),
            "F1": _cand("F1", social_category="GEN", gender="Female"),
            "M4": _cand("M4", social_category="GEN", gender="Male"),
        }
        prefs = {cid: ["INT-CB"] for cid in cands}
        scores = {"M1": 95, "M2": 90, "M3": 85, "M4": 80, "F1": 70}

        class _StaticProvider:
            def get_compatibility_score(self, c, i):
                return float(scores[c.candidate_id])

        prio = InternshipPriorityEngine(compatibility_provider=_StaticProvider())
        scen = AllocationScenario(
            scenario_id="SCEN-CB-HORIZ",
            scenario_name="Case B + Horizontal",
            enforce_social_reservations=True,
            enforce_horizontal_reservations=True,
            dereservation_mode="rematch",
            enable_case_b_dereservation=True,
        )
        da = QuotaDeferredAcceptanceEngine(priority_engine=prio)
        round1 = da.run_matching(prefs, cands, {"INT-CB": listing}, scen)
        assert len(round1.internship_allocations["INT-CB"]) == 2
        assert round1.vacant_seats["INT-CB"] == 2

        mgr = DeReservationManager(priority_engine=prio)
        round2, events = mgr.execute_dereservation(
            round1, prefs, cands, {"INT-CB": listing}, scen, mode="rematch"
        )
        assert len(events) >= 1
        assert len(round2.internship_allocations["INT-CB"]) == 4
        # After ST(2) -> GEN(4), floor(4 * 0.33) = 1 Woman target must be satisfied by F1
        assert "F1" in round2.internship_allocations["INT-CB"]
        gen_audit = round2.horizontal_quota_audit["internships"]["INT-CB"]["GEN"]
        assert gen_audit["compartment_seats"] == 4
        assert gen_audit["women_target"] == 1
        assert gen_audit["women_held"] == 1

        val = AllocationValidator(priority_engine=prio).validate_full_matching(
            round2, prefs, cands, {"INT-CB": listing}, scen, is_quota_mode=True
        )
        assert val.is_valid is True
        assert val.is_stable is True
        assert val.horizontal_quota_report is not None
        assert val.horizontal_quota_report["enforced"] is True


def _seed_case_c_horizontal_run(
    sf,
    *,
    run_id: str,
    enforce_horizontal: bool,
    waitlist_candidates: list[dict],
    scores_by_cand: dict[str, float],
    wave1_report: dict | None,
    with_sc_vacancy: bool = False,
):
    now = datetime(2026, 12, 24, 6, 0, 0, tzinfo=timezone.utc)
    cutoff = now + timedelta(days=7)

    base_cands = [
        {
            "candidate_id": "HOLD-ACCEPTED",
            "age": 22,
            "annual_family_income_inr": 200000.0,
            "govt_job_family_member": False,
            "highest_education_level": "Graduate_Technical",
            "social_category": "GEN",
            "gender": "Male",
            "pwd_status": False,
            "prior_nats_naps": False,
            "active_govt_skill_training": False,
        },
        {
            "candidate_id": "HOLD-OFFERED",
            "age": 22,
            "annual_family_income_inr": 200000.0,
            "govt_job_family_member": False,
            "highest_education_level": "Graduate_Technical",
            "social_category": "GEN",
            "gender": "Male",
            "pwd_status": False,
            "prior_nats_naps": False,
            "active_govt_skill_training": False,
        },
        {
            "candidate_id": "DECLINED-1",
            "age": 22,
            "annual_family_income_inr": 200000.0,
            "govt_job_family_member": False,
            "highest_education_level": "Graduate_Technical",
            "social_category": "GEN",
            "gender": "Female",
            "pwd_status": False,
            "prior_nats_naps": False,
            "active_govt_skill_training": False,
        },
    ]
    if with_sc_vacancy:
        base_cands.append(
            {
                "candidate_id": "DECLINED-SC",
                "age": 22,
                "annual_family_income_inr": 200000.0,
                "govt_job_family_member": False,
                "highest_education_level": "Graduate_Technical",
                "social_category": "SC",
                "gender": "Male",
                "pwd_status": False,
                "prior_nats_naps": False,
                "active_govt_skill_training": False,
            }
        )
    all_cands = base_cands + waitlist_candidates
    quotas = {"GEN": 3, "SC": 1} if with_sc_vacancy else {"GEN": 3}
    total_openings = 4 if with_sc_vacancy else 3

    payload = {
        "candidates": all_cands,
        "internships": [
            {
                "internship_id": "INT-C-HORIZ",
                "organization_name": "Case C Org",
                "min_education_tier": "Graduate_Technical",
                "total_openings": total_openings,
                "social_category_quotas": quotas,
                "women_reservation_pct": 34.0,  # floor(3 * 0.34) = 1
                "pwd_reservation_pct": 0.0,
            }
        ],
        "preferences": [
            {"candidate_id": c["candidate_id"], "internship_id": "INT-C-HORIZ", "preference_rank": 1}
            for c in all_cands
        ],
        "scenario": {
            "scenario_id": "SCEN-CASE-C-HORIZ",
            "enforce_social_reservations": True,
            "enforce_horizontal_reservations": enforce_horizontal,
            "dereservation_mode": "rematch",
            "enable_case_b_dereservation": False,
        },
    }
    sha = compute_payload_sha256(payload)

    with sf() as db:
        db.add(
            AllocationRun(
                run_id=run_id,
                status="COMPLETED",
                replacement_mode="CONSTRAINED_QUOTA_REFILL",
                max_replacement_waves=2,
                replacement_ttl_hours=72,
                replacement_cutoff_at=cutoff,
            )
        )
        db.add(
            AllocationSnapshot(
                run_id=run_id,
                input_sha256=sha,
                candidate_count=len(all_cands),
                internship_count=1,
                scenario_id="SCEN-CASE-C-HORIZ",
                snapshot_payload=payload,
            )
        )
        for c in all_cands:
            db.add(
                CompatibilityScoreRecord(
                    run_id=run_id,
                    candidate_id=c["candidate_id"],
                    internship_id="INT-C-HORIZ",
                    compatibility_score=float(scores_by_cand.get(c["candidate_id"], 80.0)),
                    raw_score=float(scores_by_cand.get(c["candidate_id"], 80.0)),
                    is_eligible=True,
                )
            )
        # Wave-1 results & offers
        for cid, comp, off_status in (
            ("HOLD-ACCEPTED", "GEN", "ACCEPTED"),
            ("HOLD-OFFERED", "GEN", "OFFERED"),
            ("DECLINED-1", "GEN", "DECLINED"),
        ):
            r = AllocationResult(
                run_id=run_id,
                candidate_id=cid,
                internship_id="INT-C-HORIZ",
                allocated_category=comp,
                is_reassigned=False,
            )
            db.add(r)
            db.flush()
            off_id = f"off-{run_id}-{cid}"
            db.add(
                AllocationOffer(
                    offer_id=off_id,
                    run_id=run_id,
                    result_id=r.result_id,
                    candidate_id=cid,
                    internship_id="INT-C-HORIZ",
                    allocated_category=comp,
                    status=off_status,
                    wave_number=1,
                    version=1,
                )
            )
            if off_status == "DECLINED":
                db.add(
                    OfferVacancy(
                        vacancy_id=f"vac-{run_id}-gen",
                        run_id=run_id,
                        source_offer_id=off_id,
                        internship_id="INT-C-HORIZ",
                        allocated_category="GEN",
                        wave_number=2,
                        status="PENDING",
                        trigger_event="OFFER_DECLINED",
                        opened_at=now,
                    )
                )
        if with_sc_vacancy:
            r_sc = AllocationResult(
                run_id=run_id,
                candidate_id="DECLINED-SC",
                internship_id="INT-C-HORIZ",
                allocated_category="SC",
                is_reassigned=False,
            )
            db.add(r_sc)
            db.flush()
            off_sc = f"off-{run_id}-DECLINED-SC"
            db.add(
                AllocationOffer(
                    offer_id=off_sc,
                    run_id=run_id,
                    result_id=r_sc.result_id,
                    candidate_id="DECLINED-SC",
                    internship_id="INT-C-HORIZ",
                    allocated_category="SC",
                    status="DECLINED",
                    wave_number=1,
                    version=1,
                )
            )
            db.add(
                OfferVacancy(
                    vacancy_id=f"vac-{run_id}-sc",
                    run_id=run_id,
                    source_offer_id=off_sc,
                    internship_id="INT-C-HORIZ",
                    allocated_category="SC",
                    wave_number=2,
                    status="PENDING",
                    trigger_event="OFFER_DECLINED",
                    opened_at=now,
                )
            )

        details = {"violations": []}
        if wave1_report is not None:
            details["horizontal_quota_report"] = wave1_report
        db.add(
            ValidationReportRecord(
                run_id=run_id,
                is_valid=True,
                is_quota_compliant=True,
                is_stable=True,
                has_blocking_pairs=False,
                blocking_pair_count=0,
                quota_violations_count=0,
                validation_details=details,
            )
        )
        db.commit()
    return now


class TestCaseCHorizontalReservationAudit:
    def test_case_c_forwards_flag_freezes_holds_preserves_wave1_and_records_wave2_deficit(self):
        engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
            future=True,
        )
        Base.metadata.create_all(engine)
        sf = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

        original_wave1 = {
            "enforced": True,
            "internships": {
                "INT-C-HORIZ": {
                    "GEN": {
                        "compartment_seats": 3,
                        "women_target": 1,
                        "women_held": 1,
                        "women_shortfall": 0,
                        "pwd_target": 0,
                        "pwd_held": 0,
                        "pwd_shortfall": 0,
                        "dual_eligible_overlap_held": 0,
                    }
                }
            },
        }
        now = _seed_case_c_horizontal_run(
            sf,
            run_id="run-cc-horiz-on",
            enforce_horizontal=True,
            waitlist_candidates=[
                {
                    "candidate_id": "WL-MALE",
                    "age": 22,
                    "annual_family_income_inr": 200000.0,
                    "govt_job_family_member": False,
                    "highest_education_level": "Graduate_Technical",
                    "social_category": "GEN",
                    "gender": "Male",
                    "pwd_status": False,
                    "prior_nats_naps": False,
                    "active_govt_skill_training": False,
                },
            ],
            scores_by_cand={"WL-MALE": 88.0},
            wave1_report=original_wave1,
            with_sc_vacancy=True,
        )

        # Override internship women_reservation_pct to 34% so floor(3 * 0.34) = 1 target on GEN
        with sf() as db:
            snap = db.execute(
                select(AllocationSnapshot).where(AllocationSnapshot.run_id == "run-cc-horiz-on")
            ).scalar_one()
            # Re-create with 34.0% directly via clean run instead of mutating immutable snapshot
            assert snap is not None

        # Use a fresh run with 34% women_reservation_pct to trigger a genuine deficit (floor(3*0.34)=1)
        run_id = "run-cc-horiz-deficit"
        with sf() as db:
            Base.metadata.drop_all(engine)
            Base.metadata.create_all(engine)
        now = _seed_case_c_horizontal_run(
            sf,
            run_id=run_id,
            enforce_horizontal=True,
            waitlist_candidates=[
                {
                    "candidate_id": "WL-MALE",
                    "age": 22,
                    "annual_family_income_inr": 200000.0,
                    "govt_job_family_member": False,
                    "highest_education_level": "Graduate_Technical",
                    "social_category": "GEN",
                    "gender": "Male",
                    "pwd_status": False,
                    "prior_nats_naps": False,
                    "active_govt_skill_training": False,
                },
            ],
            scores_by_cand={"WL-MALE": 88.0},
            wave1_report=original_wave1,
            with_sc_vacancy=True,
        )

        with sf() as db:
            repo = CaseCReplacementRepository(db)
            summary = repo.process_pending_vacancies(run_id, now=now + timedelta(minutes=5))
            # GEN vacancy filled by WL-MALE (no artificial vacancy); SC vacancy EXHAUSTED (no spillover)
            assert summary.filled_count == 1
            assert summary.exhausted_count == 1

            # Existing ACCEPTED and OFFERED holds remain completely frozen
            offers = {
                o.candidate_id: o
                for o in db.execute(
                    select(AllocationOffer).where(AllocationOffer.run_id == run_id)
                )
                .scalars()
                .all()
            }
            assert offers["HOLD-ACCEPTED"].status == "ACCEPTED"
            assert offers["HOLD-OFFERED"].status == "OFFERED"
            assert offers["WL-MALE"].status == "OFFERED"
            assert offers["WL-MALE"].allocated_category == "GEN"
            assert offers["WL-MALE"].wave_number == 2

            # Wave-1 original report preserved intact; Wave-2 audit recorded separately
            val_rep = db.execute(
                select(ValidationReportRecord).where(ValidationReportRecord.run_id == run_id)
            ).scalar_one()
            assert val_rep.validation_details["horizontal_quota_report"] == original_wave1
            wave_audits = val_rep.validation_details["replacement_wave_horizontal_audits"]
            assert len(wave_audits) == 1
            assert wave_audits[0]["enforced"] is True
            assert wave_audits[0]["wave_numbers"] == [2]
            assert wave_audits[0]["submarket_horizontal_audit"]["enforced"] is True
            post_gen = wave_audits[0]["post_replacement_internships"]["INT-C-HORIZ"]["GEN"]
            assert post_gen["active_offer_count"] == 3
            assert post_gen["women_target"] == 1
            assert post_gen["women_held"] == 0
            assert post_gen["women_shortfall"] == 1
        engine.dispose()

    def test_case_c_disabled_horizontal_preserves_existing_audit_shape(self):
        engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
            future=True,
        )
        Base.metadata.create_all(engine)
        sf = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

        run_id = "run-cc-horiz-off"
        now = _seed_case_c_horizontal_run(
            sf,
            run_id=run_id,
            enforce_horizontal=False,
            waitlist_candidates=[
                {
                    "candidate_id": "WL-M2",
                    "age": 22,
                    "annual_family_income_inr": 200000.0,
                    "govt_job_family_member": False,
                    "highest_education_level": "Graduate_Technical",
                    "social_category": "GEN",
                    "gender": "Male",
                    "pwd_status": False,
                    "prior_nats_naps": False,
                    "active_govt_skill_training": False,
                }
            ],
            scores_by_cand={"WL-M2": 82.0},
            wave1_report=None,
            with_sc_vacancy=False,
        )

        with sf() as db:
            repo = CaseCReplacementRepository(db)
            summary = repo.process_pending_vacancies(run_id, now=now + timedelta(minutes=5))
            assert summary.filled_count == 1
            val_rep = db.execute(
                select(ValidationReportRecord).where(ValidationReportRecord.run_id == run_id)
            ).scalar_one()
            assert "replacement_wave_horizontal_audits" not in val_rep.validation_details
            assert "horizontal_quota_report" not in val_rep.validation_details
        engine.dispose()
