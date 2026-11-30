"""
PMIS M6 Stage 2: Integrated Allocation Pipeline Tests
=====================================================
SIH25033: AI-Based Smart Allocation Engine for PM Internship Scheme
Validates the complete integration between CompatibilityScoringService (EXP-09)
and the M3.2 allocation engine.

Required Integration Tests:
1. Real inference provider replacing mock provider.
2. End-to-end scoring-to-allocation execution.
3. Education-ineligible choices receiving scores but never entering matching.
4. Capacity constraints (|assigned| <= capacity).
5. Candidate uniqueness (at most 1 seat per candidate).
6. Internship priority ordering.
7. Candidate preference rank independence (w_pref = 0).
8. Deterministic tie-breaking reproducibility.
9. Quota compliance under Open-Merit-First choice function.
10. Blocking-pair validation under supported modes.
11. Empty candidate or internship inputs.
12. Candidates with no eligible preferences.
13. Internships with zero available capacity.
14. Missing or malformed input records.
15. Repeated execution with identical inputs.
"""

import sys
import os
import pytest
from pathlib import Path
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
)
from src.allocation.service import (
    AllocationService,
    IntegratedAllocationResult,
    PipelineTimingMetrics,
)
from src.allocation.internship_priority import (
    InternshipPriorityEngine,
    MockCompatibilityProvider,
    ApplicantPriority,
)
from src.allocation.validators import AllocationValidator
from src.models.inference_service import (
    CompatibilityScoringService,
    ScoredPairResult,
    EXP09_MODEL_APPROVED_SHA256,
    EXP09_PREPROCESSOR_APPROVED_SHA256,
)


# =============================================================================
# SYNTHETIC TEST FIXTURES FACTORY (NEVER TOUCHES FROZEN TEST PARQUET)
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
    gpa: float = 82.5,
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
    scenario_id: str = "scen_test_integration",
    enforce_quotas: bool = False,
    cutoff: float = 0.0,
    w_comp: float = 1.0,
    w_pref: float = 0.0,
    w_dist: float = 0.0,
) -> AllocationScenario:
    return AllocationScenario(
        scenario_id=scenario_id,
        scenario_name="Stage 2 Test Scenario",
        enforce_social_reservations=enforce_quotas,
        objective_weight_compatibility=w_comp,
        objective_weight_preference=w_pref,
        objective_weight_diversity=w_dist,
        min_compatibility_cutoff=cutoff,
    )


# =============================================================================
# INTEGRATION TEST SUITE
# =============================================================================

@pytest.fixture(scope="module")
def scoring_service():
    """Shared verified CompatibilityScoringService instance."""
    return CompatibilityScoringService(verify_hashes=True)


@pytest.fixture(scope="module")
def allocation_service(scoring_service):
    """AllocationService configured with verified EXP-09 scoring service."""
    return AllocationService(scoring_service=scoring_service, master_seed=20261013)


class TestStage2AllocationIntegration:
    """Comprehensive test suite for M6 Stage 2 integrated allocation pipeline."""

    # -------------------------------------------------------------------------
    # 1. Real inference provider replacing mock provider
    # -------------------------------------------------------------------------
    def test_01_real_inference_provider_replaces_mock_provider(self, allocation_service):
        """Verifies that AllocationService uses the verified CatBoost EXP-09 model, not mock."""
        assert isinstance(allocation_service.scoring_service, CompatibilityScoringService)
        assert allocation_service.priority_engine.compatibility_provider == allocation_service.scoring_service
        assert not isinstance(allocation_service.priority_engine.compatibility_provider, MockCompatibilityProvider)

        c = make_candidate("c_test", skills=("Python", "SQL"))
        j = make_internship("j_test", skills=("Python", "SQL"))
        score = allocation_service.scoring_service.get_compatibility_score(c, j)

        # Real model outputs a continuous floating point score in [0.0, 100.0]
        assert isinstance(score, float)
        assert 0.0 <= score <= 100.0

    # -------------------------------------------------------------------------
    # 2. End-to-end scoring-to-allocation execution
    # -------------------------------------------------------------------------
    def test_02_end_to_end_scoring_to_allocation_execution(self, allocation_service):
        """Executes full pipeline: Ingestion -> Option A Scoring -> Filtering -> DA -> Validation -> Explanations."""
        c1 = make_candidate("c1", skills=("Python", "SQL"), gpa=85.0)
        c2 = make_candidate("c2", skills=("Python",), gpa=70.0)
        j1 = make_internship("j1", cap=1, skills=("Python", "SQL"))

        candidates = {"c1": c1, "c2": c2}
        internships = {"j1": j1}
        raw_prefs = [
            CandidatePreference("c1", "j1", 1),
            CandidatePreference("c2", "j1", 1),
        ]
        scenario = make_scenario(enforce_quotas=False)

        res = allocation_service.run_allocation_pipeline(
            candidates=candidates,
            internships=internships,
            raw_preferences=raw_prefs,
            scenario=scenario,
            generate_explanations=True,
            validate_matching=True,
        )

        assert isinstance(res, IntegratedAllocationResult)
        assert res.match_result is not None
        assert res.validation_report is not None
        assert res.validation_report.is_valid is True
        assert res.validation_report.is_stable is True

        # Check that scored choices are recorded
        assert ("c1", "j1") in res.scored_choices
        assert ("c2", "j1") in res.scored_choices

        # c1 has higher skill overlap and higher GPA -> should win j1
        assert res.match_result.allocations["c1"] == "j1"
        assert res.match_result.allocations["c2"] is None

        # Check explanations
        assert res.candidate_explanations is not None
        assert "c1" in res.candidate_explanations
        assert "c2" in res.candidate_explanations
        assert "successfully allocated" in res.candidate_explanations["c1"].narrative
        assert "unmatched" in res.candidate_explanations["c2"].narrative

    # -------------------------------------------------------------------------
    # 3. Education-ineligible choices receive scores but never enter matching
    # -------------------------------------------------------------------------
    def test_03_education_ineligible_choices_receive_scores_and_pruned(self, allocation_service):
        """Under Option A, education-ineligible choices receive real scores but are pruned before DA."""
        # c_under is 10th Pass applying to Graduate Technical internship
        c_under = make_candidate(
            "c_under",
            edu=EducationTier.TENTH_PASS.value,
            degree="Secondary School",
            skills=("Python",),
        )
        j_grad = make_internship(
            "j_grad",
            cap=1,
            min_edu=EducationTier.GRADUATE_TECHNICAL.value,
            skills=("Python",),
        )

        candidates = {"c_under": c_under}
        internships = {"j_grad": j_grad}
        raw_prefs = [CandidatePreference("c_under", "j_grad", 1)]
        scenario = make_scenario()

        res = allocation_service.run_allocation_pipeline(
            candidates=candidates,
            internships=internships,
            raw_preferences=raw_prefs,
            scenario=scenario,
        )

        pair_key = ("c_under", "j_grad")
        assert pair_key in res.scored_choices
        scored_result = res.scored_choices[pair_key]

        # 1. Received a valid model prediction
        assert isinstance(scored_result.compatibility_score, float)
        assert 0.0 <= scored_result.compatibility_score <= 100.0

        # 2. Correctly tagged as statutorily ineligible
        assert scored_result.is_eligible is False
        assert any("education tier" in r.lower() for r in scored_result.eligibility_reasons)

        # 3. Preference list is EMPTY - never entered matching
        assert res.preference_build_result.candidate_preferences["c_under"] == []
        assert res.match_result.allocations["c_under"] is None
        assert res.match_result.internship_allocations["j_grad"] == []
        assert res.match_result.vacant_seats["j_grad"] == 1

        # 4. Pruned record exists with audit justification
        assert len(res.preference_build_result.pruned_records) == 1
        pruned = res.preference_build_result.pruned_records[0]
        assert pruned.candidate_id == "c_under"
        assert pruned.internship_id == "j_grad"

    # -------------------------------------------------------------------------
    # 4. Capacity constraints
    # -------------------------------------------------------------------------
    def test_04_capacity_constraints_strictly_enforced(self, allocation_service):
        """3 candidates apply for an internship with capacity 2. Exactly 2 matched, 1 unmatched."""
        c1 = make_candidate("c1", gpa=90.0)
        c2 = make_candidate("c2", gpa=80.0)
        c3 = make_candidate("c3", gpa=70.0)
        j1 = make_internship("j1", cap=2)

        candidates = {c.candidate_id: c for c in [c1, c2, c3]}
        internships = {"j1": j1}
        raw_prefs = [
            CandidatePreference("c1", "j1", 1),
            CandidatePreference("c2", "j1", 1),
            CandidatePreference("c3", "j1", 1),
        ]
        scenario = make_scenario()

        res = allocation_service.run_allocation_pipeline(
            candidates=candidates,
            internships=internships,
            raw_preferences=raw_prefs,
            scenario=scenario,
        )

        assert len(res.match_result.internship_allocations["j1"]) == 2
        assert res.match_result.vacant_seats["j1"] == 0
        assert res.validation_report.capacity_satisfied is True

    # -------------------------------------------------------------------------
    # 5. Candidate uniqueness
    # -------------------------------------------------------------------------
    def test_05_candidate_uniqueness_invariant(self, allocation_service):
        """A candidate applies to 3 internships. Must be matched to at most 1."""
        c1 = make_candidate("c1")
        j1 = make_internship("j1", cap=1)
        j2 = make_internship("j2", cap=1)
        j3 = make_internship("j3", cap=1)

        candidates = {"c1": c1}
        internships = {"j1": j1, "j2": j2, "j3": j3}
        raw_prefs = [
            CandidatePreference("c1", "j1", 1),
            CandidatePreference("c1", "j2", 2),
            CandidatePreference("c1", "j3", 3),
        ]
        scenario = make_scenario()

        res = allocation_service.run_allocation_pipeline(
            candidates=candidates,
            internships=internships,
            raw_preferences=raw_prefs,
            scenario=scenario,
        )

        matched_ints = [j for j, cands in res.match_result.internship_allocations.items() if "c1" in cands]
        assert len(matched_ints) == 1
        assert res.match_result.allocations["c1"] == "j1"
        assert res.validation_report.uniqueness_satisfied is True

    # -------------------------------------------------------------------------
    # 6. Internship priority ordering
    # -------------------------------------------------------------------------
    def test_06_internship_priority_ordering(self, allocation_service):
        """Candidate with higher EXP-09 compatibility score wins over lower compatibility candidate."""
        # c_high has full skill overlap, high experience, high GPA
        c_high = make_candidate(
            "c_high",
            skills=("Python", "Machine Learning", "SQL"),
            experience_months=24.0,
            gpa=95.0,
        )
        # c_low has minimal skill overlap, 0 experience, 60 GPA
        c_low = make_candidate(
            "c_low",
            skills=("Excel",),
            experience_months=0.0,
            gpa=60.0,
        )
        j_target = make_internship(
            "j_target",
            cap=1,
            skills=("Python", "Machine Learning"),
        )

        candidates = {"c_high": c_high, "c_low": c_low}
        internships = {"j_target": j_target}
        raw_prefs = [
            CandidatePreference("c_high", "j_target", 1),
            CandidatePreference("c_low", "j_target", 1),
        ]
        scenario = make_scenario()

        res = allocation_service.run_allocation_pipeline(
            candidates=candidates,
            internships=internships,
            raw_preferences=raw_prefs,
            scenario=scenario,
        )

        score_high = res.scored_choices[("c_high", "j_target")].compatibility_score
        score_low = res.scored_choices[("c_low", "j_target")].compatibility_score
        assert score_high > score_low

        assert res.match_result.allocations["c_high"] == "j_target"
        assert res.match_result.allocations["c_low"] is None

    # -------------------------------------------------------------------------
    # 7. Candidate preference rank independence (w_pref = 0)
    # -------------------------------------------------------------------------
    def test_07_preference_rank_independence_when_w_pref_zero(self, allocation_service):
        """Candidate ranking internship as 3rd choice beats candidate ranking it 1st if compatibility is higher."""
        c_rank1 = make_candidate("c_rank1", skills=("Excel",), gpa=62.0)
        c_rank3 = make_candidate("c_rank3", skills=("Python", "Machine Learning"), gpa=92.0)

        j_popular = make_internship("j_popular", cap=1, skills=("Python", "Machine Learning"))
        j_other1 = make_internship("j_other1", cap=0)
        j_other2 = make_internship("j_other2", cap=0)

        candidates = {"c_rank1": c_rank1, "c_rank3": c_rank3}
        internships = {"j_popular": j_popular, "j_other1": j_other1, "j_other2": j_other2}

        # c_rank1 ranks j_popular as choice 1
        # c_rank3 ranks j_other1 (1), j_other2 (2), j_popular (3)
        # Note: other internships have capacity 0, forcing c_rank3 to be rejected and propose to choice 3
        raw_prefs = [
            CandidatePreference("c_rank1", "j_popular", 1),
            CandidatePreference("c_rank3", "j_other1", 1),
            CandidatePreference("c_rank3", "j_other2", 2),
            CandidatePreference("c_rank3", "j_popular", 3),
        ]

        scenario = make_scenario(w_comp=1.0, w_pref=0.0)

        res = allocation_service.run_allocation_pipeline(
            candidates=candidates,
            internships=internships,
            raw_preferences=raw_prefs,
            scenario=scenario,
        )

        # c_rank3 should displace or beat c_rank1 despite being 3rd preference
        assert res.match_result.allocations["c_rank3"] == "j_popular"
        assert res.match_result.allocations["c_rank1"] is None

    # -------------------------------------------------------------------------
    # 8. Deterministic tie-breaking reproducibility
    # -------------------------------------------------------------------------
    def test_08_deterministic_tie_breaking(self, allocation_service):
        """When candidates have identical compatibility scores, CRC32 tie-breaker decides deterministically."""
        # Identical candidates
        c1 = make_candidate("c_ident_1", gpa=80.0, skills=("Python",))
        c2 = make_candidate("c_ident_2", gpa=80.0, skills=("Python",))
        j1 = make_internship("j1", cap=1, skills=("Python",))

        candidates = {"c_ident_1": c1, "c_ident_2": c2}
        internships = {"j1": j1}
        raw_prefs = [
            CandidatePreference("c_ident_1", "j1", 1),
            CandidatePreference("c_ident_2", "j1", 1),
        ]
        scenario = make_scenario()

        res1 = allocation_service.run_allocation_pipeline(candidates, internships, raw_prefs, scenario)
        res2 = allocation_service.run_allocation_pipeline(candidates, internships, raw_prefs, scenario)

        winner1 = res1.match_result.allocations["c_ident_1"] or res1.match_result.allocations["c_ident_2"]
        winner2 = res2.match_result.allocations["c_ident_1"] or res2.match_result.allocations["c_ident_2"]

        assert winner1 == "j1"
        assert winner2 == "j1"
        assert res1.match_result.allocations == res2.match_result.allocations

    # -------------------------------------------------------------------------
    # 9. Quota compliance under Open-Merit-First choice function
    # -------------------------------------------------------------------------
    def test_09_quota_compliance_and_open_merit_first(self, allocation_service):
        """Validates Indra Sawhney doctrine: Open Merit filled first, then reserved compartments."""
        # 4 seats: 2 Open Merit (GEN), 1 OBC_NCL, 1 SC
        j_quota = make_internship(
            "j_quota",
            cap=4,
            quotas={"GEN": 2, "OBC_NCL": 1, "SC": 1},
            skills=("Python",),
        )

        # Candidates:
        # c_sc_top: SC with top compatibility (should get Open Merit, NOT deplete SC quota)
        # c_gen: GEN with good compatibility (gets 2nd Open Merit)
        # c_sc_second: SC with lower compatibility (gets reserved SC seat)
        # c_obc: OBC with lower compatibility (gets reserved OBC seat)
        c_sc_top = make_candidate("c_sc_top", cat=SocialCategory.SC.value, gpa=95.0, skills=("Python",))
        c_gen = make_candidate("c_gen", cat=SocialCategory.GEN.value, gpa=90.0, skills=("Python",))
        c_sc_second = make_candidate("c_sc_second", cat=SocialCategory.SC.value, gpa=75.0, skills=("Python",))
        c_obc = make_candidate("c_obc", cat=SocialCategory.OBC_NCL.value, gpa=72.0, skills=("Python",))
        c_gen_unmatched = make_candidate("c_gen_unmatched", cat=SocialCategory.GEN.value, gpa=70.0, skills=("Python",))

        candidates = {c.candidate_id: c for c in [c_sc_top, c_gen, c_sc_second, c_obc, c_gen_unmatched]}
        internships = {"j_quota": j_quota}
        raw_prefs = [
            CandidatePreference("c_sc_top", "j_quota", 1),
            CandidatePreference("c_gen", "j_quota", 1),
            CandidatePreference("c_sc_second", "j_quota", 1),
            CandidatePreference("c_obc", "j_quota", 1),
            CandidatePreference("c_gen_unmatched", "j_quota", 1),
        ]
        scenario = make_scenario(enforce_quotas=True)

        res = allocation_service.run_allocation_pipeline(
            candidates=candidates,
            internships=internships,
            raw_preferences=raw_prefs,
            scenario=scenario,
        )

        assert res.match_result.allocations["c_sc_top"] == "j_quota"
        assert res.match_result.allocations["c_gen"] == "j_quota"
        assert res.match_result.allocations["c_sc_second"] == "j_quota"
        assert res.match_result.allocations["c_obc"] == "j_quota"
        assert res.match_result.allocations["c_gen_unmatched"] is None

        # Verify quota compartments
        recs = {r.candidate_id: r.quota_compartment for r in res.match_result.allocation_records}
        assert recs["c_sc_top"] == "GEN"      # Qualified on Open Merit
        assert recs["c_gen"] == "GEN"         # Qualified on Open Merit
        assert recs["c_sc_second"] == "SC"    # Filled reserved SC compartment
        assert recs["c_obc"] == "OBC_NCL"     # Filled reserved OBC compartment

    # -------------------------------------------------------------------------
    # 10. Blocking-pair validation under supported modes
    # -------------------------------------------------------------------------
    def test_10_blocking_pair_validation_under_supported_modes(self, allocation_service):
        """Verifies zero blocking pairs in both standard DA and Quota DA with Case B."""
        c1 = make_candidate("c1", gpa=88.0)
        c2 = make_candidate("c2", gpa=82.0)
        j1 = make_internship("j1", cap=1)
        j2 = make_internship("j2", cap=1)

        candidates = {"c1": c1, "c2": c2}
        internships = {"j1": j1, "j2": j2}
        raw_prefs = [
            CandidatePreference("c1", "j1", 1),
            CandidatePreference("c1", "j2", 2),
            CandidatePreference("c2", "j1", 1),
            CandidatePreference("c2", "j2", 2),
        ]

        # Standard DA
        scen_std = make_scenario(enforce_quotas=False)
        res_std = allocation_service.run_allocation_pipeline(candidates, internships, raw_prefs, scen_std)
        assert res_std.validation_report.is_stable is True
        assert len(res_std.validation_report.blocking_pairs) == 0

        # Quota DA
        scen_quota = make_scenario(enforce_quotas=True)
        res_quota = allocation_service.run_allocation_pipeline(candidates, internships, raw_prefs, scen_quota)
        assert res_quota.validation_report.is_stable is True
        assert len(res_quota.validation_report.blocking_pairs) == 0

    # -------------------------------------------------------------------------
    # 11. Empty candidate or internship inputs
    # -------------------------------------------------------------------------
    def test_11_empty_candidate_or_internship_inputs(self, allocation_service):
        """Pipeline handles empty candidates, empty internships, or empty preferences gracefully."""
        scenario = make_scenario()

        # Empty candidates
        res_empty_c = allocation_service.run_allocation_pipeline({}, {"j1": make_internship("j1")}, [], scenario)
        assert len(res_empty_c.match_result.allocations) == 0
        assert res_empty_c.timing_metrics.candidates_count == 0

        # Empty internships
        res_empty_j = allocation_service.run_allocation_pipeline({"c1": make_candidate("c1")}, {}, [], scenario)
        assert len(res_empty_j.match_result.allocations) == 1
        assert res_empty_j.match_result.allocations["c1"] is None

        # Empty preferences
        c1 = make_candidate("c1")
        j1 = make_internship("j1")
        res_empty_p = allocation_service.run_allocation_pipeline({"c1": c1}, {"j1": j1}, [], scenario)
        assert res_empty_p.match_result.allocations["c1"] is None
        assert res_empty_p.match_result.vacant_seats["j1"] == 1

    # -------------------------------------------------------------------------
    # 12. Candidates with no eligible preferences
    # -------------------------------------------------------------------------
    def test_12_candidates_with_no_eligible_preferences(self, allocation_service):
        """Candidate disqualified on income/age has all preferences pruned and remains unmatched."""
        c_inelig = make_candidate(
            "c_inelig",
            age=32,  # Statutory age limit exceeded (RULE-01)
            income=1500000.0,  # Income threshold exceeded (RULE-02)
        )
        j1 = make_internship("j1", cap=1)

        candidates = {"c_inelig": c_inelig}
        internships = {"j1": j1}
        raw_prefs = [CandidatePreference("c_inelig", "j1", 1)]
        scenario = make_scenario()

        res = allocation_service.run_allocation_pipeline(candidates, internships, raw_prefs, scenario)

        assert res.preference_build_result.candidate_preferences["c_inelig"] == []
        assert res.match_result.allocations["c_inelig"] is None
        assert "c_inelig" in res.match_result.unmatched_candidates
        assert len(res.preference_build_result.pruned_records) == 1
        assert any("age" in r.lower() or "rule-01" in r.lower() for r in res.preference_build_result.pruned_records[0].rejection_reasons)

    # -------------------------------------------------------------------------
    # 13. Internships with zero available capacity
    # -------------------------------------------------------------------------
    def test_13_internships_with_zero_available_capacity(self, allocation_service):
        """Internship with 0 capacity accepts 0 proposals."""
        c1 = make_candidate("c1")
        j_zero = make_internship("j_zero", cap=0)

        candidates = {"c1": c1}
        internships = {"j_zero": j_zero}
        raw_prefs = [CandidatePreference("c1", "j_zero", 1)]
        scenario = make_scenario()

        res = allocation_service.run_allocation_pipeline(candidates, internships, raw_prefs, scenario)

        assert res.match_result.allocations["c1"] is None
        assert res.match_result.internship_allocations["j_zero"] == []
        assert res.match_result.vacant_seats["j_zero"] == 0

    # -------------------------------------------------------------------------
    # 14. Missing or malformed input records
    # -------------------------------------------------------------------------
    def test_14_missing_or_malformed_input_records(self, allocation_service):
        """Preferences referring to ghost candidate IDs or ghost internship IDs are cleanly pruned."""
        c1 = make_candidate("c1")
        j1 = make_internship("j1")

        candidates = {"c1": c1}
        internships = {"j1": j1}
        raw_prefs = [
            CandidatePreference("c_ghost", "j1", 1),      # Non-existent candidate
            CandidatePreference("c1", "j_ghost", 1),      # Non-existent internship
            CandidatePreference("c1", "j1", 2),           # Valid choice
        ]
        scenario = make_scenario()

        res = allocation_service.run_allocation_pipeline(candidates, internships, raw_prefs, scenario)

        # c_ghost pruned
        assert any(p.candidate_id == "c_ghost" for p in res.preference_build_result.pruned_records)
        # j_ghost pruned
        assert any(p.internship_id == "j_ghost" for p in res.preference_build_result.pruned_records)
        # Valid choice c1 -> j1 succeeded
        assert res.match_result.allocations["c1"] == "j1"

    # -------------------------------------------------------------------------
    # 15. Repeated execution with identical inputs
    # -------------------------------------------------------------------------
    def test_15_repeated_execution_with_identical_inputs(self, allocation_service):
        """Running the full integrated pipeline twice on identical data produces identical outputs."""
        c1 = make_candidate("c1", gpa=85.0)
        c2 = make_candidate("c2", gpa=80.0)
        j1 = make_internship("j1", cap=1)
        j2 = make_internship("j2", cap=1)

        candidates = {"c1": c1, "c2": c2}
        internships = {"j1": j1, "j2": j2}
        raw_prefs = [
            CandidatePreference("c1", "j1", 1),
            CandidatePreference("c1", "j2", 2),
            CandidatePreference("c2", "j1", 1),
            CandidatePreference("c2", "j2", 2),
        ]
        scenario = make_scenario()

        run1 = allocation_service.run_allocation_pipeline(candidates, internships, raw_prefs, scenario)
        run2 = allocation_service.run_allocation_pipeline(candidates, internships, raw_prefs, scenario)

        assert run1.match_result.allocations == run2.match_result.allocations
        assert run1.match_result.internship_allocations == run2.match_result.internship_allocations
        for pair_key, res1_pair in run1.scored_choices.items():
            res2_pair = run2.scored_choices[pair_key]
            assert res1_pair.compatibility_score == res2_pair.compatibility_score
            assert res1_pair.is_eligible == res2_pair.is_eligible
