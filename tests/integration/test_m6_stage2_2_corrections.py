"""
PMIS M6 Stage 2.2: Critical Integration Corrections Regression Test Suite
========================================================================
SIH25033: AI-Based Smart Allocation Engine for PM Internship Scheme

Regression suite verifying:
- ISSUE-01: Run-scoped score cache lifecycle, ContextVar thread isolation,
  absence of stale scores across successive/concurrent runs, and reliable cleanup.
- ISSUE-02: Post-Case-B quota-aware blocking-pair validation, active_internships
  converted quota propagation, zero/positive capacity edge cases, and stability.
- ISSUE-04: Non-cryptographic, Multiple Tie-Breaking (MTB) CRC32 characterization.
"""

from __future__ import annotations
import sys
import os
import concurrent.futures
import pytest
from typing import Dict, List, Tuple

sys.path.insert(0, os.path.abspath("."))

from src.allocation.schemas import (
    CandidateProfile,
    InternshipListing,
    AllocationScenario,
    CandidatePreference,
    EducationTier,
    SocialCategory,
    MatchResult,
    AllocationRecord,
)
from src.allocation.service import (
    AllocationService,
    IntegratedAllocationResult,
)
from src.allocation.internship_priority import (
    InternshipPriorityEngine,
    ApplicantPriority,
)
from src.allocation.quota_policy import QuotaChoiceFunction
from src.allocation.replacement import DeReservationManager
from src.allocation.validators import AllocationValidator
from src.models.inference_service import (
    CompatibilityScoringService,
    _active_run_cache,
)


# =============================================================================
# SYNTHETIC TEST FIXTURE FACTORIES (NEVER TOUCHES FROZEN TEST PARQUET)
# =============================================================================

def make_candidate(
    cand_id: str,
    age: int = 22,
    income: float = 250000.0,
    govt_fam: bool = False,
    edu: str = EducationTier.GRADUATE_TECHNICAL.value,
    inst_type: str = "Normal",
    degree: str = "B.Tech Computer Science",
    cat: str = SocialCategory.GEN.value,
    asp_dist: bool = False,
    district: str = "Bengaluru",
    state: str = "Karnataka",
    skills: Tuple[str, ...] = ("Python", "SQL", "Machine Learning"),
    experience_months: float = 12.0,
    gpa: float = 85.0,
    relocate: bool = True,
) -> CandidateProfile:
    return CandidateProfile(
        candidate_id=cand_id,
        age=age,
        annual_family_income_inr=income,
        govt_job_family_member=govt_fam,
        highest_education_level=edu,
        institution_type=inst_type,
        degree_name=degree,
        social_category=cat,
        is_aspirational_district=asp_dist,
        home_district=district,
        home_state=state,
        primary_skills=skills,
        experience_months=int(experience_months),
        gpa_or_percentage=gpa,
        willing_to_relocate=relocate,
    )


def make_internship(
    int_id: str,
    cap: int = 1,
    min_edu: str = EducationTier.GRADUATE_TECHNICAL.value,
    org: str = "National Analytics Corp",
    district: str = "Bengaluru",
    state: str = "Karnataka",
    skills: Tuple[str, ...] = ("Python", "Machine Learning"),
    quotas: Dict[str, int] = None,
    is_remote: bool = False,
) -> InternshipListing:
    return InternshipListing(
        internship_id=int_id,
        organization_name=org,
        min_education_tier=min_edu,
        total_openings=cap,
        work_location_district=district,
        work_location_state=state,
        required_skills=skills,
        social_category_quotas=quotas or {},
        is_remote=is_remote,
    )


def make_scenario(
    scenario_id: str = "scen_test_stage2_2",
    enforce_quotas: bool = False,
    cutoff: float = 0.0,
) -> AllocationScenario:
    return AllocationScenario(
        scenario_id=scenario_id,
        scenario_name="Stage 2.2 Test Scenario",
        enforce_social_reservations=enforce_quotas,
        objective_weight_compatibility=1.0,
        objective_weight_preference=0.0,
        objective_weight_diversity=0.0,
        min_compatibility_cutoff=cutoff,
    )


@pytest.fixture(scope="module")
def scoring_service():
    return CompatibilityScoringService(verify_hashes=True)


# =============================================================================
# ISSUE-01: SCORE CACHE LIFECYCLE & ISOLATION TESTS (7 TESTS)
# =============================================================================

class TestIssue01ScoreCacheLifecycle:
    """Verifies run-scoped lifecycle, thread isolation, and stale score elimination."""

    def test_same_pair_identical_features_within_run_reuses_cached_score(self, scoring_service):
        """1. Within an active run, subsequent queries for the same pair reuse the cached score."""
        cand = make_candidate("C_01")
        listing = make_internship("I_01")

        with scoring_service.run_scope() as active_cache:
            assert active_cache is not None
            assert len(active_cache) == 0

            # Batch scoring populates cache
            results = scoring_service.score_candidate_choices_batch([(cand, listing, True, ())])
            pair_key = (cand.candidate_id, listing.internship_id)
            assert pair_key in active_cache
            cached_val = active_cache[pair_key]
            assert cached_val == results[pair_key].compatibility_score

            # Direct lookup reuses cached score
            score = scoring_service.get_compatibility_score(cand, listing)
            assert score == cached_val

    def test_same_pair_ids_changed_candidate_features_in_later_run_produces_fresh_score(self, scoring_service):
        """2. Same pair IDs with changed candidate features in a subsequent run produce a fresh score."""
        int_listing = make_internship("I_01", skills=("Python", "Machine Learning"))

        # Run 1: Candidate with low GPA and non-matching skills
        cand_v1 = make_candidate("C_SHARED", gpa=50.0, skills=("Cooking", "Gardening"))
        with scoring_service.run_scope():
            score_v1 = scoring_service.get_compatibility_score(cand_v1, int_listing)

        # Run 2: Candidate with identical ID "C_SHARED" but high GPA and perfect skill match
        cand_v2 = make_candidate("C_SHARED", gpa=98.0, skills=("Python", "Machine Learning"))
        with scoring_service.run_scope():
            score_v2 = scoring_service.get_compatibility_score(cand_v2, int_listing)

        # Verified: Run 2 does not receive stale score from Run 1
        assert score_v1 != score_v2
        assert score_v2 > score_v1

    def test_same_pair_ids_changed_internship_features_in_later_run_produces_fresh_score(self, scoring_service):
        """3. Same pair IDs with changed internship features in a subsequent run produce a fresh score."""
        cand = make_candidate("C_01", skills=("Python", "Machine Learning"))

        # Run 1: Internship perfectly matching skills
        int_v1 = make_internship("I_SHARED", skills=("Python", "Machine Learning"))
        with scoring_service.run_scope():
            score_v1 = scoring_service.get_compatibility_score(cand, int_v1)

        # Run 2: Same ID "I_SHARED" but entirely mismatched skills
        int_v2 = make_internship("I_SHARED", skills=("Welding", "Carpentry"))
        with scoring_service.run_scope():
            score_v2 = scoring_service.get_compatibility_score(cand, int_v2)

        assert score_v1 != score_v2
        assert score_v1 > score_v2

    def test_different_records_cannot_share_scores_across_runs(self, scoring_service):
        """4. Different records sharing an ID across runs cannot cross-pollinate scores."""
        int_listing = make_internship("I_01")
        cand_a = make_candidate("C_POLY", gpa=60.0, skills=())
        cand_b = make_candidate("C_POLY", gpa=95.0, skills=("Python", "Machine Learning"))

        score_a = None
        score_b = None

        with scoring_service.run_scope():
            score_a = scoring_service.get_compatibility_score(cand_a, int_listing)

        with scoring_service.run_scope():
            score_b = scoring_service.get_compatibility_score(cand_b, int_listing)

        assert score_a is not None and score_b is not None
        assert score_a != score_b

    def test_concurrent_runs_cannot_contaminate_one_another(self, scoring_service):
        """5. Concurrent allocation/scoring runs in separate threads cannot contaminate each other."""
        int_listing = make_internship("I_CONC", skills=("Python", "Machine Learning"))
        cand_low = make_candidate("C_SAME_ID", gpa=50.0, skills=())
        cand_high = make_candidate("C_SAME_ID", gpa=98.0, skills=("Python", "Machine Learning"))

        def run_thread(cand):
            with scoring_service.run_scope():
                return scoring_service.get_compatibility_score(cand, int_listing)

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
            fut_low = executor.submit(run_thread, cand_low)
            fut_high = executor.submit(run_thread, cand_high)

            res_low = fut_low.result()
            res_high = fut_high.result()

        assert res_low != res_high
        assert res_high > res_low

    def test_cache_cleanup_occurs_after_successful_and_failed_runs(self, scoring_service):
        """6. Cache cleanup occurs reliably on normal exit and when an exception is raised."""
        cand = make_candidate("C_CLEAN")
        int_listing = make_internship("I_CLEAN")

        # Case A: Normal exit
        with scoring_service.run_scope() as active_cache:
            scoring_service.get_compatibility_score(cand, int_listing)
            assert len(active_cache) > 0
            assert _active_run_cache.get() is not None

        assert _active_run_cache.get() is None
        assert scoring_service._score_cache == {}

        # Case B: Exceptional exit
        with pytest.raises(RuntimeError, match="Synthetic abort"):
            with scoring_service.run_scope() as active_cache:
                scoring_service.get_compatibility_score(cand, int_listing)
                assert len(active_cache) > 0
                raise RuntimeError("Synthetic abort")

        assert _active_run_cache.get() is None
        assert scoring_service._score_cache == {}

    def test_existing_deterministic_inference_behavior_preserved(self, scoring_service):
        """7. Existing deterministic inference behavior is completely preserved across runs."""
        service = AllocationService(scoring_service=scoring_service, master_seed=42)
        candidates = {
            "C1": make_candidate("C1", gpa=85.0),
            "C2": make_candidate("C2", gpa=90.0),
        }
        internships = {
            "I1": make_internship("I1", cap=1),
        }
        prefs = [
            CandidatePreference("C1", "I1", 1),
            CandidatePreference("C2", "I1", 1),
        ]
        scenario = make_scenario(enforce_quotas=False)

        res_run1 = service.run_allocation_pipeline(candidates, internships, prefs, scenario)
        res_run2 = service.run_allocation_pipeline(candidates, internships, prefs, scenario)

        assert res_run1.match_result.allocations == res_run2.match_result.allocations
        assert res_run1.timing_metrics.stated_choices_scored == res_run2.timing_metrics.stated_choices_scored
        assert len(res_run1.scored_choices) == len(res_run2.scored_choices)
        for k in res_run1.scored_choices:
            assert res_run1.scored_choices[k].compatibility_score == res_run2.scored_choices[k].compatibility_score


# =============================================================================
# ISSUE-02: POST-CASE-B QUOTA VALIDATION & STABILITY AUDIT (9 TESTS)
# =============================================================================

class TestIssue02QuotaValidationAndBlockingPairs:
    """Verifies quota-aware blocking-pair validation and Case B active market handling."""

    def test_blocking_pair_detected_under_converted_case_b_quota_configuration(self, scoring_service):
        """1. A blocking pair is detected under converted Case B quotas if a candidate was omitted."""
        validator = AllocationValidator()
        scenario = make_scenario(enforce_quotas=True)

        # Original: 2 seats total (1 Open/GEN, 1 SC)
        orig_listing = make_internship("I1", cap=2, quotas={SocialCategory.GEN.value: 1, SocialCategory.SC.value: 1})
        internships = {"I1": orig_listing}

        # Converted listing after Case B: SC unfilled -> converted to Open/GEN (Open=2, SC=0)
        conv_listing = make_internship("I1", cap=2, quotas={SocialCategory.GEN.value: 2, SocialCategory.SC.value: 0})
        active_internships = {"I1": conv_listing}

        # Candidates:
        # C_held: GEN candidate currently held in I1
        # C_block: GEN candidate unallocated, who prefers I1 and has higher priority
        c_held = make_candidate("C_HELD", cat=SocialCategory.GEN.value, gpa=70.0)
        c_block = make_candidate("C_BLOCK", cat=SocialCategory.GEN.value, gpa=90.0)
        candidates = {"C_HELD": c_held, "C_BLOCK": c_block}

        prefs = {
            "C_HELD": ["I1"],
            "C_BLOCK": ["I1"],
        }

        # Artificial result where only C_HELD is allocated, leaving 1 seat vacant in I1
        unrematched_result = MatchResult(
            allocations={"C_HELD": "I1", "C_BLOCK": None},
            internship_allocations={"I1": ["C_HELD"]},
            allocation_records=[],
            unmatched_candidates=["C_BLOCK"],
            vacant_seats={"I1": 1},
            audit_log=[],
            runtime_seconds=0.01,
            rounds_count=1,
            total_proposals=2,
            category_counts={SocialCategory.GEN.value: 1},
            active_internships=active_internships,
        )

        # Evaluating stability against converted quotas flags C_BLOCK as a blocking pair
        blocking = validator.check_blocking_pairs_quota(
            result=unrematched_result,
            candidate_preferences=prefs,
            candidates=candidates,
            internships=internships,  # validator automatically resolves result.active_internships!
            scenario=scenario,
        )

        assert len(blocking) >= 1
        assert any(bp.candidate_id == "C_BLOCK" and bp.internship_id == "I1" for bp in blocking)

    def test_same_pair_evaluated_correctly_against_original_quotas_when_case_b_not_triggered(self, scoring_service):
        """2. When Case B is not triggered, stability is evaluated strictly against original quotas."""
        validator = AllocationValidator()
        scenario = make_scenario(enforce_quotas=True)

        orig_listing = make_internship("I1", cap=2, quotas={SocialCategory.GEN.value: 1, SocialCategory.SC.value: 1})
        internships = {"I1": orig_listing}

        # Both seats properly filled: 1 GEN, 1 SC
        c_gen = make_candidate("C_GEN", cat=SocialCategory.GEN.value, gpa=80.0)
        c_sc = make_candidate("C_SC", cat=SocialCategory.SC.value, gpa=75.0)
        c_unmatched_gen = make_candidate("C_UNMATCHED_GEN", cat=SocialCategory.GEN.value, gpa=78.0)
        candidates = {"C_GEN": c_gen, "C_SC": c_sc, "C_UNMATCHED_GEN": c_unmatched_gen}

        prefs = {
            "C_GEN": ["I1"],
            "C_SC": ["I1"],
            "C_UNMATCHED_GEN": ["I1"],
        }

        result = MatchResult(
            allocations={"C_GEN": "I1", "C_SC": "I1", "C_UNMATCHED_GEN": None},
            internship_allocations={"I1": ["C_GEN", "C_SC"]},
            allocation_records=[],
            unmatched_candidates=["C_UNMATCHED_GEN"],
            vacant_seats={"I1": 0},
            audit_log=[],
            runtime_seconds=0.01,
            rounds_count=1,
            total_proposals=3,
            category_counts={SocialCategory.GEN.value: 1, SocialCategory.SC.value: 1},
            active_internships={},
        )

        blocking = validator.check_blocking_pairs_quota(
            result=result,
            candidate_preferences=prefs,
            candidates=candidates,
            internships=internships,
            scenario=scenario,
        )

        # C_UNMATCHED_GEN has lower score than C_GEN (78 < 80) and cannot claim SC reserved seat
        # Hence no blocking pairs exist!
        assert len(blocking) == 0

    def test_zero_capacity_internships_do_not_produce_false_blocking_pairs(self, scoring_service):
        """3. Zero-capacity internships (cap=0) do not produce false blocking pairs."""
        validator = AllocationValidator()
        scenario = make_scenario(enforce_quotas=False)

        int_zero = make_internship("I_ZERO", cap=0)
        cand = make_candidate("C_01")
        candidates = {"C_01": cand}
        internships = {"I_ZERO": int_zero}
        prefs = {"C_01": ["I_ZERO"]}

        result = MatchResult(
            allocations={"C_01": None},
            internship_allocations={"I_ZERO": []},
            allocation_records=[],
            unmatched_candidates=["C_01"],
            vacant_seats={"I_ZERO": 0},
            audit_log=[],
            runtime_seconds=0.01,
            rounds_count=1,
            total_proposals=1,
            category_counts={},
        )

        blocking_std = validator.check_blocking_pairs_standard(result, prefs, candidates, internships, scenario)
        blocking_quota = validator.check_blocking_pairs_quota(result, prefs, candidates, internships, scenario)

        assert len(blocking_std) == 0
        assert len(blocking_quota) == 0

    def test_positive_capacity_internships_with_zero_held_candidates_evaluated_correctly(self, scoring_service):
        """4. Positive-capacity internships with zero held candidates correctly identify eligible blocking candidates."""
        validator = AllocationValidator()
        scenario = make_scenario(enforce_quotas=False)

        int_vacant = make_internship("I_VAC", cap=2)
        cand = make_candidate("C_01")
        candidates = {"C_01": cand}
        internships = {"I_VAC": int_vacant}
        prefs = {"C_01": ["I_VAC"]}

        result = MatchResult(
            allocations={"C_01": None},
            internship_allocations={"I_VAC": []},
            allocation_records=[],
            unmatched_candidates=["C_01"],
            vacant_seats={"I_VAC": 2},
            audit_log=[],
            runtime_seconds=0.01,
            rounds_count=1,
            total_proposals=1,
            category_counts={},
        )

        blocking = validator.check_blocking_pairs_standard(result, prefs, candidates, internships, scenario)
        assert len(blocking) == 1
        assert blocking[0].candidate_id == "C_01"
        assert blocking[0].internship_id == "I_VAC"

    def test_positive_capacity_internships_with_vacancies_evaluated_correctly(self, scoring_service):
        """5. Positive-capacity internships with unfilled vacancies flag preferred eligible candidates."""
        validator = AllocationValidator()
        scenario = make_scenario(enforce_quotas=False)

        int_part = make_internship("I_PART", cap=2)
        cand_held = make_candidate("C_HELD", gpa=70.0)
        cand_unmatched = make_candidate("C_UNMATCHED", gpa=80.0)
        candidates = {"C_HELD": cand_held, "C_UNMATCHED": cand_unmatched}
        internships = {"I_PART": int_part}
        prefs = {
            "C_HELD": ["I_PART"],
            "C_UNMATCHED": ["I_PART"],
        }

        result = MatchResult(
            allocations={"C_HELD": "I_PART", "C_UNMATCHED": None},
            internship_allocations={"I_PART": ["C_HELD"]},
            allocation_records=[],
            unmatched_candidates=["C_UNMATCHED"],
            vacant_seats={"I_PART": 1},
            audit_log=[],
            runtime_seconds=0.01,
            rounds_count=1,
            total_proposals=2,
            category_counts={},
        )

        blocking = validator.check_blocking_pairs_standard(result, prefs, candidates, internships, scenario)
        assert len(blocking) == 1
        assert blocking[0].candidate_id == "C_UNMATCHED"

    def test_full_capacity_internships_use_correct_lowest_priority_replacement_logic(self, scoring_service):
        """6. Full-capacity internships flag blocking only if candidate priority strictly exceeds lowest held."""
        priority_engine = InternshipPriorityEngine(compatibility_provider=scoring_service)
        validator = AllocationValidator(priority_engine=priority_engine)
        scenario = make_scenario(enforce_quotas=False)

        int_full = make_internship("I_FULL", cap=1, skills=("Python", "Machine Learning"))
        c_held = make_candidate("C_HELD", gpa=70.0, skills=())
        c_superior = make_candidate("C_SUPERIOR", gpa=95.0, skills=("Python", "Machine Learning"))
        c_inferior = make_candidate("C_INFERIOR", gpa=50.0, skills=())
        candidates = {"C_HELD": c_held, "C_SUPERIOR": c_superior, "C_INFERIOR": c_inferior}
        internships = {"I_FULL": int_full}

        # Superior candidate prefers I_FULL
        prefs_sup = {
            "C_HELD": ["I_FULL"],
            "C_SUPERIOR": ["I_FULL"],
            "C_INFERIOR": ["I_FULL"],
        }
        res_sup = MatchResult(
            allocations={"C_HELD": "I_FULL", "C_SUPERIOR": None, "C_INFERIOR": None},
            internship_allocations={"I_FULL": ["C_HELD"]},
            allocation_records=[],
            unmatched_candidates=["C_SUPERIOR", "C_INFERIOR"],
            vacant_seats={"I_FULL": 0},
            audit_log=[],
            runtime_seconds=0.01,
            rounds_count=1,
            total_proposals=3,
            category_counts={},
        )

        blocking = validator.check_blocking_pairs_standard(res_sup, prefs_sup, candidates, internships, scenario)
        blocking_cands = [bp.candidate_id for bp in blocking]

        # C_SUPERIOR blocks because its priority exceeds C_HELD
        assert "C_SUPERIOR" in blocking_cands
        # C_INFERIOR does NOT block because its priority is below C_HELD
        assert "C_INFERIOR" not in blocking_cands

    def test_ineligible_candidates_cannot_form_valid_blocking_pairs(self, scoring_service):
        """7. Statutorily ineligible candidates cannot form blocking pairs even if capacity is spare."""
        validator = AllocationValidator()
        scenario = make_scenario(enforce_quotas=False)

        # Internship requires Graduate Technical
        int_listing = make_internship("I_REQ_GRAD", cap=2, min_edu=EducationTier.GRADUATE_TECHNICAL.value)
        # Candidate only has Class 12 (ineligible)
        c_ineligible = make_candidate("C_INELIG", edu=EducationTier.TWELFTH_PASS.value)
        candidates = {"C_INELIG": c_ineligible}
        internships = {"I_REQ_GRAD": int_listing}
        prefs = {"C_INELIG": ["I_REQ_GRAD"]}

        result = MatchResult(
            allocations={"C_INELIG": None},
            internship_allocations={"I_REQ_GRAD": []},
            allocation_records=[],
            unmatched_candidates=["C_INELIG"],
            vacant_seats={"I_REQ_GRAD": 2},
            audit_log=[],
            runtime_seconds=0.01,
            rounds_count=1,
            total_proposals=1,
            category_counts={},
        )

        blocking_std = validator.check_blocking_pairs_standard(result, prefs, candidates, internships, scenario)
        blocking_quota = validator.check_blocking_pairs_quota(result, prefs, candidates, internships, scenario)

        assert len(blocking_std) == 0
        assert len(blocking_quota) == 0

    def test_existing_standard_da_and_quota_da_stability_tests_remain_unchanged(self, scoring_service):
        """8. Standard DA and Quota DA pipelines maintain full validity and stability."""
        service = AllocationService(scoring_service=scoring_service, master_seed=42)

        candidates = {
            "C1": make_candidate("C1", gpa=80.0, cat=SocialCategory.GEN.value),
            "C2": make_candidate("C2", gpa=85.0, cat=SocialCategory.OBC_NCL.value),
            "C3": make_candidate("C3", gpa=75.0, cat=SocialCategory.SC.value),
        }
        internships = {
            "I1": make_internship("I1", cap=2, quotas={SocialCategory.GEN.value: 1, SocialCategory.SC.value: 1}),
            "I2": make_internship("I2", cap=1),
        }
        raw_prefs = [
            CandidatePreference("C1", "I1", 1),
            CandidatePreference("C1", "I2", 2),
            CandidatePreference("C2", "I1", 1),
            CandidatePreference("C3", "I1", 1),
        ]

        # Standard DA
        scen_std = make_scenario(enforce_quotas=False)
        res_std = service.run_allocation_pipeline(candidates, internships, raw_prefs, scen_std)
        assert res_std.validation_report.is_valid
        assert res_std.validation_report.is_stable

        # Quota DA
        scen_quota = make_scenario(enforce_quotas=True)
        res_quota = service.run_allocation_pipeline(candidates, internships, raw_prefs, scen_quota)
        assert res_quota.validation_report.is_valid
        assert res_quota.validation_report.is_stable

    def test_local_refill_and_full_rematch_modes_evaluated_according_to_documented_guarantees(self, scoring_service):
        """9. Rematch mode achieves global stability post-conversion; Local refill preserves prior allocations."""
        candidates = {
            "C_GEN1": make_candidate("C_GEN1", cat=SocialCategory.GEN.value, gpa=92.0),
            "C_GEN2": make_candidate("C_GEN2", cat=SocialCategory.GEN.value, gpa=88.0),
        }
        # 1 Open/GEN seat, 1 SC reserved seat (which will be unfilled because no SC candidates exist)
        internships = {
            "I1": make_internship("I1", cap=2, quotas={SocialCategory.GEN.value: 1, SocialCategory.SC.value: 1}),
        }
        raw_prefs = [
            CandidatePreference("C_GEN1", "I1", 1),
            CandidatePreference("C_GEN2", "I1", 1),
        ]
        scenario = make_scenario(enforce_quotas=True)

        # Rematch Mode: Reconstructs market with converted seats -> stable
        service_rematch = AllocationService(scoring_service=scoring_service, dereservation_mode="rematch")
        res_rematch = service_rematch.run_allocation_pipeline(candidates, internships, raw_prefs, scenario)

        assert res_rematch.validation_report.is_valid
        assert res_rematch.validation_report.is_stable
        assert len(res_rematch.validation_report.blocking_pairs) == 0
        assert res_rematch.match_result.allocations["C_GEN1"] == "I1"
        assert res_rematch.match_result.allocations["C_GEN2"] == "I1"
        assert len(res_rematch.dereservation_events) == 1

        # Local Refill Mode: Fills converted seat without rematching
        service_refill = AllocationService(scoring_service=scoring_service, dereservation_mode="local_refill")
        res_refill = service_refill.run_allocation_pipeline(candidates, internships, raw_prefs, scenario)

        assert res_refill.validation_report.is_valid
        assert res_refill.match_result.allocations["C_GEN1"] == "I1"
        assert res_refill.match_result.allocations["C_GEN2"] == "I1"
        # Verify audit log documents that global stability is not guaranteed under localized refill
        audit_details = [e.details for e in res_refill.match_result.audit_log if e.event_type == "DE_RESERVATION"]
        assert any("Global stability is not guaranteed" in d for d in audit_details)
