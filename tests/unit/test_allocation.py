"""
PMIS Allocation Engine Unit Test Suite
======================================
SIH25033: AI-Based Smart Allocation Engine for PM Internship Scheme
Comprehensive unit tests covering all 20 required algorithmic test cases,
invariants, and stability checks.
"""

import pytest
from typing import Dict, List, Tuple

from src.allocation.schemas import (
    CandidateProfile,
    InternshipListing,
    AllocationScenario,
    CompanyVeto,
    CandidatePreference,
    EducationTier,
    SocialCategory,
)
from src.allocation.eligibility import EligibilityEngine
from src.allocation.preference_builder import PreferenceBuilder
from src.allocation.internship_priority import (
    InternshipPriorityEngine,
    MockCompatibilityProvider,
)
from src.allocation.deferred_acceptance import DeferredAcceptanceEngine
from src.allocation.quota_policy import QuotaDeferredAcceptanceEngine, QuotaChoiceFunction
from src.allocation.replacement import DeReservationManager, ReplacementManager
from src.allocation.validators import AllocationValidator


# =============================================================================
# FIXTURE FACTORIES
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
    skills: Tuple[str, ...] = ("Python", "SQL"),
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
        primary_skills=skills,
    )


def make_internship(
    int_id: str,
    cap: int = 1,
    min_edu: str = EducationTier.GRADUATE_TECHNICAL.value,
    org: str = "National Corp",
    skills: Tuple[str, ...] = ("Python",),
    quotas: Dict[str, int] = None,
) -> InternshipListing:
    return InternshipListing(
        internship_id=int_id,
        organization_name=org,
        min_education_tier=min_edu,
        total_openings=cap,
        required_skills=skills,
        social_category_quotas=quotas or {},
    )


def make_scenario(
    scenario_id: str = "test_scen",
    enforce_quotas: bool = False,
    w_comp: float = 0.5,
    w_pref: float = 0.2,
    w_dist: float = 0.3,
    cutoff: float = 0.0,
) -> AllocationScenario:
    return AllocationScenario(
        scenario_id=scenario_id,
        scenario_name="Test Scenario",
        enforce_social_reservations=enforce_quotas,
        objective_weight_compatibility=w_comp,
        objective_weight_preference=w_pref,
        objective_weight_diversity=w_dist,
        min_compatibility_cutoff=cutoff,
    )


# =============================================================================
# 20 REQUIRED TEST CASES
# =============================================================================

class TestAllocationEngine:

    def test_01_one_candidate_one_internship(self):
        """Test 1: Single candidate matched to single opening."""
        c1 = make_candidate("c1")
        j1 = make_internship("j1", cap=1)
        scen = make_scenario()

        pb = PreferenceBuilder()
        p_res = pb.build_preferences([CandidatePreference("c1", "j1", 1)], {"c1": c1}, {"j1": j1})

        da = DeferredAcceptanceEngine()
        res = da.run_matching(p_res.candidate_preferences, {"c1": c1}, {"j1": j1}, scen)

        assert res.allocations["c1"] == "j1"
        assert res.internship_allocations["j1"] == ["c1"]
        assert len(res.unmatched_candidates) == 0

    def test_02_multiple_candidates_competing_one_seat(self):
        """Test 2: Two candidates compete for one seat; higher priority candidate wins."""
        c1 = make_candidate("c1")
        c2 = make_candidate("c2")
        j1 = make_internship("j1", cap=1)
        scen = make_scenario()

        # Mock higher compatibility score for c2
        provider = MockCompatibilityProvider(override_scores={("c1", "j1"): 60.0, ("c2", "j1"): 90.0})
        pe = InternshipPriorityEngine(compatibility_provider=provider)
        da = DeferredAcceptanceEngine(priority_engine=pe)

        prefs = {"c1": ["j1"], "c2": ["j1"]}
        res = da.run_matching(prefs, {"c1": c1, "c2": c2}, {"j1": j1}, scen)

        assert res.allocations["c2"] == "j1"
        assert res.allocations["c1"] is None
        assert "c1" in res.unmatched_candidates

    def test_03_internship_capacity_greater_than_one(self):
        """Test 3: Capacity = 2; both candidates accommodated."""
        c1 = make_candidate("c1")
        c2 = make_candidate("c2")
        j1 = make_internship("j1", cap=2)
        scen = make_scenario()

        prefs = {"c1": ["j1"], "c2": ["j1"]}
        da = DeferredAcceptanceEngine()
        res = da.run_matching(prefs, {"c1": c1, "c2": c2}, {"j1": j1}, scen)

        assert res.allocations["c1"] == "j1"
        assert res.allocations["c2"] == "j1"
        assert set(res.internship_allocations["j1"]) == {"c1", "c2"}
        assert res.vacant_seats["j1"] == 0

    def test_04_candidate_multiple_preferences(self):
        """Test 4: Candidate ranks j1 and j2; matched to top choice when available."""
        c1 = make_candidate("c1")
        j1 = make_internship("j1", cap=1)
        j2 = make_internship("j2", cap=1)
        scen = make_scenario()

        prefs = {"c1": ["j1", "j2"]}
        da = DeferredAcceptanceEngine()
        res = da.run_matching(prefs, {"c1": c1}, {"j1": j1, "j2": j2}, scen)

        assert res.allocations["c1"] == "j1"
        assert res.allocations.get("c1") != "j2"

    def test_05_rejection_and_acceptance_by_second_choice(self):
        """Test 5: c1 rejected from choice 1 (j1) by c2, then accepted at choice 2 (j2)."""
        c1 = make_candidate("c1")
        c2 = make_candidate("c2")
        j1 = make_internship("j1", cap=1)
        j2 = make_internship("j2", cap=1)
        scen = make_scenario()

        provider = MockCompatibilityProvider(override_scores={
            ("c1", "j1"): 60.0,
            ("c2", "j1"): 90.0,
            ("c1", "j2"): 75.0,
        })
        pe = InternshipPriorityEngine(compatibility_provider=provider)
        da = DeferredAcceptanceEngine(priority_engine=pe)

        prefs = {"c1": ["j1", "j2"], "c2": ["j1"]}
        res = da.run_matching(prefs, {"c1": c1, "c2": c2}, {"j1": j1, "j2": j2}, scen)

        assert res.allocations["c2"] == "j1"
        assert res.allocations["c1"] == "j2"
        # Check audit log contains displacement/rejection at j1
        rejections = [e for e in res.audit_log if e.candidate_id == "c1" and e.internship_id == "j1" and e.event_type in ("REJECTION", "DISPLACEMENT")]
        assert len(rejections) >= 1

    def test_06_candidate_no_eligible_internships(self):
        """Test 6: Candidate holds tier '10th_Pass', internship requires 'Graduate_Technical'."""
        c1 = make_candidate("c1", edu=EducationTier.TENTH_PASS.value)
        j1 = make_internship("j1", min_edu=EducationTier.GRADUATE_TECHNICAL.value)

        pb = PreferenceBuilder()
        p_res = pb.build_preferences([CandidatePreference("c1", "j1", 1)], {"c1": c1}, {"j1": j1})

        # Pair must be pruned before matching
        assert p_res.candidate_preferences["c1"] == []
        assert len(p_res.pruned_records) == 1
        assert "RULE-02" in p_res.pruned_records[0].rejection_reasons[0]

    def test_07_internship_no_eligible_candidates(self):
        """Test 7: No candidates are eligible; internship seats remain vacant."""
        c1 = make_candidate("c1", age=28)  # Age > 24
        j1 = make_internship("j1", cap=3)
        scen = make_scenario()

        pb = PreferenceBuilder()
        p_res = pb.build_preferences([CandidatePreference("c1", "j1", 1)], {"c1": c1}, {"j1": j1})

        da = DeferredAcceptanceEngine()
        res = da.run_matching(p_res.candidate_preferences, {"c1": c1}, {"j1": j1}, scen)

        assert res.allocations["c1"] is None
        assert res.vacant_seats["j1"] == 3

    def test_08_internship_capacity_exhaustion(self):
        """Test 8: 5 candidates apply for 2 seats; exactly 2 allocated, 3 rejected."""
        cands = {f"c{i}": make_candidate(f"c{i}") for i in range(1, 6)}
        j1 = make_internship("j1", cap=2)
        scen = make_scenario()

        scores = {("c1", "j1"): 90.0, ("c2", "j1"): 80.0, ("c3", "j1"): 70.0, ("c4", "j1"): 60.0, ("c5", "j1"): 50.0}
        provider = MockCompatibilityProvider(override_scores=scores)
        pe = InternshipPriorityEngine(compatibility_provider=provider)
        da = DeferredAcceptanceEngine(priority_engine=pe)

        prefs = {f"c{i}": ["j1"] for i in range(1, 6)}
        res = da.run_matching(prefs, cands, {"j1": j1}, scen)

        assert len(res.internship_allocations["j1"]) == 2
        assert set(res.internship_allocations["j1"]) == {"c1", "c2"}
        assert len(res.unmatched_candidates) == 3

    def test_09_equal_compatibility_scores(self):
        """Test 9: Equal compatibility scores resolved deterministically without crashing."""
        c1 = make_candidate("c1")
        c2 = make_candidate("c2")
        j1 = make_internship("j1", cap=1)
        scen = make_scenario()

        provider = MockCompatibilityProvider(override_scores={("c1", "j1"): 80.0, ("c2", "j1"): 80.0})
        pe = InternshipPriorityEngine(compatibility_provider=provider)
        da = DeferredAcceptanceEngine(priority_engine=pe)

        prefs = {"c1": ["j1"], "c2": ["j1"]}
        res = da.run_matching(prefs, {"c1": c1, "c2": c2}, {"j1": j1}, scen)

        assert len(res.internship_allocations["j1"]) == 1
        winner = res.internship_allocations["j1"][0]
        assert winner in ("c1", "c2")

    def test_10_deterministic_tie_breaking(self):
        """Test 10: Run twice with identical inputs; output must be 100% identical."""
        c1 = make_candidate("c1")
        c2 = make_candidate("c2")
        j1 = make_internship("j1", cap=1)
        scen = make_scenario()

        provider = MockCompatibilityProvider(override_scores={("c1", "j1"): 80.0, ("c2", "j1"): 80.0})
        pe = InternshipPriorityEngine(compatibility_provider=provider, master_seed=20261013)
        da = DeferredAcceptanceEngine(priority_engine=pe)

        res1 = da.run_matching({"c1": ["j1"], "c2": ["j1"]}, {"c1": c1, "c2": c2}, {"j1": j1}, scen)
        res2 = da.run_matching({"c1": ["j1"], "c2": ["j1"]}, {"c1": c1, "c2": c2}, {"j1": j1}, scen)

        assert res1.allocations == res2.allocations
        assert res1.internship_allocations == res2.internship_allocations

    def test_11_company_veto(self):
        """Test 11: Candidate holding IIT degree rejected by statutory company veto."""
        c1 = make_candidate("c1", inst_type="IIT Bombay")
        j1 = make_internship("j1", cap=1)

        veto = CompanyVeto(
            veto_id="v1",
            internship_id=None,
            rule_type="premier_institute_statutory_exclusion",
            rule_parameters={"active": True},
            is_hard_veto=True,
            legal_justification="IIT exclusion statutory under PMIS",
        )
        ee = EligibilityEngine(vetoes=[veto])
        pb = PreferenceBuilder(eligibility_engine=ee)
        p_res = pb.build_preferences([CandidatePreference("c1", "j1", 1)], {"c1": c1}, {"j1": j1})

        assert p_res.candidate_preferences["c1"] == []
        assert len(p_res.pruned_records) == 1

    def test_12_candidate_withdrawal_and_replacement(self):
        """Test 12: Case C candidate withdrawal refills seat with next eligible applicant."""
        c1 = make_candidate("c1")
        c2 = make_candidate("c2")
        j1 = make_internship("j1", cap=1)
        scen = make_scenario()

        provider = MockCompatibilityProvider(override_scores={("c1", "j1"): 90.0, ("c2", "j1"): 70.0})
        pe = InternshipPriorityEngine(compatibility_provider=provider)
        da = DeferredAcceptanceEngine(priority_engine=pe)

        prefs = {"c1": ["j1"], "c2": ["j1"]}
        res = da.run_matching(prefs, {"c1": c1, "c2": c2}, {"j1": j1}, scen)

        assert res.allocations["c1"] == "j1"
        assert res.allocations["c2"] is None

        # Case C: Candidate c1 withdraws
        rm = ReplacementManager(priority_engine=pe)
        updated_res, event = rm.process_cancellation_and_refill(
            current_result=res,
            departing_candidate_id="c1",
            reason="WITHDRAWAL",
            candidate_preferences=prefs,
            candidates={"c1": c1, "c2": c2},
            internships={"j1": j1},
            scenario=scen,
        )

        assert updated_res.allocations["c1"] is None
        assert updated_res.allocations["c2"] == "j1"
        assert event.replacement_candidate_id == "c2"
        assert event.seat_restored is True

    def test_13_reserved_seat_vacancy(self):
        """Test 13: Internship has ST reserved seat but no ST candidates apply; seat remains vacant."""
        c1 = make_candidate("c1", cat=SocialCategory.GEN.value)
        c2 = make_candidate("c2", cat=SocialCategory.GEN.value)
        j1 = make_internship("j1", cap=2, quotas={"GEN": 1, "ST": 1})
        scen = make_scenario(enforce_quotas=True)

        qda = QuotaDeferredAcceptanceEngine()
        prefs = {"c1": ["j1"], "c2": ["j1"]}
        res = qda.run_matching(prefs, {"c1": c1, "c2": c2}, {"j1": j1}, scen)

        # GEN seat filled by one candidate; ST seat remains unfilled
        assert len(res.internship_allocations["j1"]) == 1
        assert res.vacant_seats["j1"] == 1

    def test_14_case_b_dereservation_conversion(self):
        """Test 14: Case B conversion converts unfilled ST seat to Open Merit and allocates c2."""
        c1 = make_candidate("c1", cat=SocialCategory.GEN.value)
        c2 = make_candidate("c2", cat=SocialCategory.GEN.value)
        j1 = make_internship("j1", cap=2, quotas={"GEN": 1, "ST": 1})
        scen = make_scenario(enforce_quotas=True)

        qda = QuotaDeferredAcceptanceEngine()
        prefs = {"c1": ["j1"], "c2": ["j1"]}
        res = qda.run_matching(prefs, {"c1": c1, "c2": c2}, {"j1": j1}, scen)

        # Before de-reservation: 1 allocated, 1 vacant
        assert len(res.internship_allocations["j1"]) == 1

        # Execute Case B de-reservation
        dm = DeReservationManager()
        res_converted, events = dm.execute_dereservation(
            res, prefs, {"c1": c1, "c2": c2}, {"j1": j1}, scen
        )

        assert len(res_converted.internship_allocations["j1"]) == 2
        assert res_converted.vacant_seats["j1"] == 0
        assert len(events) == 1
        assert events[0].original_category == "ST"
        assert events[0].beneficiary_candidate_id in ("c1", "c2")

    def test_15_candidate_competing_open_and_reserved(self):
        """Test 15: High-scoring SC candidate takes Open Merit seat, allowing second SC candidate into reserved seat."""
        c1_sc = make_candidate("c1_sc", cat=SocialCategory.SC.value)
        c2_sc = make_candidate("c2_sc", cat=SocialCategory.SC.value)
        c3_gen = make_candidate("c3_gen", cat=SocialCategory.GEN.value)
        j1 = make_internship("j1", cap=2, quotas={"GEN": 1, "SC": 1})
        scen = make_scenario(enforce_quotas=True)

        provider = MockCompatibilityProvider(override_scores={
            ("c1_sc", "j1"): 95.0,   # Top score overall -> Open Merit
            ("c3_gen", "j1"): 80.0,  # Second score
            ("c2_sc", "j1"): 70.0,   # Third score -> Takes SC reserved seat!
        })
        pe = InternshipPriorityEngine(compatibility_provider=provider)
        qda = QuotaDeferredAcceptanceEngine(priority_engine=pe)

        prefs = {"c1_sc": ["j1"], "c2_sc": ["j1"], "c3_gen": ["j1"]}
        res = qda.run_matching(prefs, {"c1_sc": c1_sc, "c2_sc": c2_sc, "c3_gen": c3_gen}, {"j1": j1}, scen)

        # Both SC candidates must be admitted! c1 in GEN, c2 in SC
        assert res.allocations["c1_sc"] == "j1"
        assert res.allocations["c2_sc"] == "j1"
        assert res.allocations["c3_gen"] is None

        # Verify quota compartments
        rec1 = next(r for r in res.allocation_records if r.candidate_id == "c1_sc")
        rec2 = next(r for r in res.allocation_records if r.candidate_id == "c2_sc")
        assert rec1.quota_compartment == "GEN"
        assert rec2.quota_compartment == "SC"

    def test_16_duplicate_proposal_prevention(self):
        """Test 16: Duplicate preferences in candidate submission pruned cleanly."""
        c1 = make_candidate("c1")
        j1 = make_internship("j1", cap=1)

        raw = [CandidatePreference("c1", "j1", 1), CandidatePreference("c1", "j1", 2)]
        pb = PreferenceBuilder()
        p_res = pb.build_preferences(raw, {"c1": c1}, {"j1": j1})

        assert p_res.candidate_preferences["c1"] == ["j1"]

    def test_17_candidate_uniqueness_invariant(self):
        """Test 17: Candidate is allocated to at most 1 internship across the market."""
        cands = {f"c{i}": make_candidate(f"c{i}") for i in range(1, 4)}
        ints = {f"j{i}": make_internship(f"j{i}", cap=2) for i in range(1, 4)}
        scen = make_scenario()

        prefs = {
            "c1": ["j1", "j2", "j3"],
            "c2": ["j2", "j1"],
            "c3": ["j3", "j1", "j2"],
        }
        da = DeferredAcceptanceEngine()
        res = da.run_matching(prefs, cands, ints, scen)

        validator = AllocationValidator()
        uniq, cap, elig, rat, violations = validator.validate_invariants(res, prefs, cands, ints)

        assert uniq is True
        assert len(violations) == 0

    def test_18_capacity_invariant(self):
        """Test 18: No internship exceeds its configured physical capacity."""
        cands = {f"c{i}": make_candidate(f"c{i}") for i in range(1, 10)}
        j1 = make_internship("j1", cap=3)
        scen = make_scenario()

        prefs = {f"c{i}": ["j1"] for i in range(1, 10)}
        da = DeferredAcceptanceEngine()
        res = da.run_matching(prefs, cands, {"j1": j1}, scen)

        validator = AllocationValidator()
        uniq, cap, elig, rat, violations = validator.validate_invariants(res, prefs, cands, {"j1": j1})

        assert cap is True
        assert len(res.internship_allocations["j1"]) == 3

    def test_19_eligibility_invariant(self):
        """Test 19: All matched pairs strictly satisfy statutory requirements."""
        c1 = make_candidate("c1", income=750000.0)  # Eligible
        c2 = make_candidate("c2", income=950000.0)  # Ineligible
        j1 = make_internship("j1", cap=2)
        scen = make_scenario()

        pb = PreferenceBuilder()
        p_res = pb.build_preferences(
            [CandidatePreference("c1", "j1", 1), CandidatePreference("c2", "j1", 1)],
            {"c1": c1, "c2": c2},
            {"j1": j1},
        )

        da = DeferredAcceptanceEngine()
        res = da.run_matching(p_res.candidate_preferences, {"c1": c1, "c2": c2}, {"j1": j1}, scen)

        validator = AllocationValidator()
        report = validator.validate_full_matching(res, p_res.candidate_preferences, {"c1": c1, "c2": c2}, {"j1": j1}, scen)

        assert report.eligibility_satisfied is True
        assert res.allocations["c1"] == "j1"
        assert res.allocations["c2"] is None

    def test_20_stability_validation_blocking_pairs(self):
        """Test 20: Deferred Acceptance matching has zero blocking pairs."""
        cands = {f"c{i}": make_candidate(f"c{i}") for i in range(1, 5)}
        ints = {f"j{i}": make_internship(f"j{i}", cap=1) for i in range(1, 4)}
        scen = make_scenario()

        # Complex cross preferences
        prefs = {
            "c1": ["j1", "j2"],
            "c2": ["j2", "j1"],
            "c3": ["j1", "j3"],
            "c4": ["j3", "j2"],
        }
        scores = {
            ("c1", "j1"): 85.0, ("c1", "j2"): 70.0,
            ("c2", "j1"): 90.0, ("c2", "j2"): 80.0,
            ("c3", "j1"): 75.0, ("c3", "j3"): 65.0,
            ("c4", "j2"): 88.0, ("c4", "j3"): 92.0,
        }
        provider = MockCompatibilityProvider(override_scores=scores)
        pe = InternshipPriorityEngine(compatibility_provider=provider)
        da = DeferredAcceptanceEngine(priority_engine=pe)

        res = da.run_matching(prefs, cands, ints, scen)

        validator = AllocationValidator(priority_engine=pe)
        report = validator.validate_full_matching(res, prefs, cands, ints, scen)

        assert report.is_valid is True
        assert report.is_stable is True
        assert len(report.blocking_pairs) == 0
