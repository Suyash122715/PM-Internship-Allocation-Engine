"""
PMIS Allocation Engine Independent Correctness Audit Test Suite
==============================================================
SIH25033: AI-Based Smart Allocation Engine for PM Internship Scheme
M3.2 Corrective Verification:
- Tests strict preference independence (P(j) _|_ P(c)).
- Tests regression elimination of unapproved aspirational district bonus in core priority.
- Tests Case B Round-2 Deferred Acceptance: reallocation of previously rejected candidates
  and elimination of blocking pairs under active converted quotas.
- Tests Case C: Mode A (Localized refill) vs Mode B (Full rematching).
- Tests Substitutability and Law of Aggregate Demand on Open-Merit-First choice function.
- Tests multiple vacancy conversions, disjoint compartments, and permutation invariance.
"""

import itertools
import pytest
from typing import Dict, List, Tuple

from src.allocation.schemas import (
    CandidateProfile,
    InternshipListing,
    AllocationScenario,
    CandidatePreference,
    EducationTier,
    SocialCategory,
    MatchResult,
    AllocationRecord,
    ReplacementMode,
)
from src.allocation.eligibility import EligibilityEngine
from src.allocation.preference_builder import PreferenceBuilder
from src.allocation.internship_priority import (
    InternshipPriorityEngine,
    MockCompatibilityProvider,
    ApplicantPriority,
)
from src.allocation.deferred_acceptance import DeferredAcceptanceEngine
from src.allocation.quota_policy import QuotaDeferredAcceptanceEngine, QuotaChoiceFunction
from src.allocation.replacement import DeReservationManager, ReplacementManager
from src.allocation.validators import AllocationValidator


# =============================================================================
# FIXTURES & HELPERS
# =============================================================================

def make_cand(cand_id: str, score: float = 75.0, cat: str = "GEN", asp: bool = False, edu: str = "Graduate_Technical") -> CandidateProfile:
    return CandidateProfile(
        candidate_id=cand_id,
        age=22,
        annual_family_income_inr=200000.0,
        govt_job_family_member=False,
        highest_education_level=edu,
        social_category=cat,
        is_aspirational_district=asp,
        primary_skills=("Python",),
    )


def make_intern(int_id: str, cap: int = 1, quotas: Dict[str, int] = None, min_edu: str = "Graduate_Technical") -> InternshipListing:
    return InternshipListing(
        internship_id=int_id,
        organization_name=f"Org {int_id}",
        min_education_tier=min_edu,
        total_openings=cap,
        social_category_quotas=quotas or {"GEN": cap},
        required_skills=("Python",),
    )


# =============================================================================
# AUDIT TEST SUITE (M3.2 CORRECTED BEHAVIOR)
# =============================================================================

class TestAllocationEngineAudit:

    def test_audit_01_substitutability_exhaustive_enumeration(self):
        """
        Audit 1: Formally tests Substitutability on QuotaChoiceFunction:
        c in Ch(A U {c'}) and c != c' ==> c in Ch(A).
        """
        cands = {
            "c_gen1": make_cand("c_gen1", cat="GEN"),
            "c_gen2": make_cand("c_gen2", cat="GEN"),
            "c_sc1": make_cand("c_sc1", cat="SC"),
            "c_sc2": make_cand("c_sc2", cat="SC"),
            "c_obc1": make_cand("c_obc1", cat="OBC_NCL"),
            "c_obc2": make_cand("c_obc2", cat="OBC_NCL"),
        }
        priorities = {
            "c_gen1": ApplicantPriority("c_gen1", 90.0, 90.0, 1, False, 1),
            "c_sc1": ApplicantPriority("c_sc1", 85.0, 85.0, 1, False, 2),
            "c_obc1": ApplicantPriority("c_obc1", 80.0, 80.0, 1, False, 3),
            "c_gen2": ApplicantPriority("c_gen2", 75.0, 75.0, 1, False, 4),
            "c_sc2": ApplicantPriority("c_sc2", 70.0, 70.0, 1, False, 5),
            "c_obc2": ApplicantPriority("c_obc2", 65.0, 65.0, 1, False, 6),
        }
        internship = make_intern("j1", cap=3, quotas={"GEN": 1, "SC": 1, "OBC_NCL": 1})

        cand_ids = list(cands.keys())
        violations = []

        for r in range(1, len(cand_ids)):
            for subset_A in itertools.combinations(cand_ids, r):
                pool_A = {cid: priorities[cid] for cid in subset_A}
                res_A = QuotaChoiceFunction.select_cohort(pool_A, cands, internship)
                chosen_A = set(res_A.selected_candidates.keys())

                for c_prime in cand_ids:
                    if c_prime not in subset_A:
                        subset_B = subset_A + (c_prime,)
                        pool_B = {cid: priorities[cid] for cid in subset_B}
                        res_B = QuotaChoiceFunction.select_cohort(pool_B, cands, internship)
                        chosen_B = set(res_B.selected_candidates.keys())

                        for c in chosen_B:
                            if c != c_prime and c not in chosen_A:
                                violations.append((subset_A, c_prime, c))

        assert len(violations) == 0, f"Found {len(violations)} substitutability violations!"

    def test_audit_02_law_of_aggregate_demand_exhaustive(self):
        """
        Audit 2: Formally tests the Law of Aggregate Demand:
        |A| <= |B| ==> |Ch(A)| <= |Ch(B)|.
        """
        cands = {
            "c_gen1": make_cand("c_gen1", cat="GEN"),
            "c_sc1": make_cand("c_sc1", cat="SC"),
            "c_st1": make_cand("c_st1", cat="ST"),
            "c_obc1": make_cand("c_obc1", cat="OBC_NCL"),
            "c_gen2": make_cand("c_gen2", cat="GEN"),
            "c_sc2": make_cand("c_sc2", cat="SC"),
        }
        priorities = {cid: ApplicantPriority(cid, float(90 - i * 5), float(90 - i * 5), 1, False, i) for i, cid in enumerate(cands)}
        internship = make_intern("j1", cap=3, quotas={"GEN": 1, "SC": 1, "ST": 1})

        cand_ids = list(cands.keys())
        lad_violations = []

        for r in range(1, len(cand_ids)):
            for subset_A in itertools.combinations(cand_ids, r):
                pool_A = {cid: priorities[cid] for cid in subset_A}
                res_A = QuotaChoiceFunction.select_cohort(pool_A, cands, internship)
                for c_prime in cand_ids:
                    if c_prime not in subset_A:
                        pool_B = {cid: priorities[cid] for cid in subset_A + (c_prime,)}
                        res_B = QuotaChoiceFunction.select_cohort(pool_B, cands, internship)
                        if len(res_A.selected_candidates) > len(res_B.selected_candidates):
                            lad_violations.append((subset_A, c_prime))

        assert len(lad_violations) == 0, f"Found {len(lad_violations)} LAD violations!"

    def test_audit_03_preference_rank_independence(self):
        """
        Audit 3 (M3.2 Corrected): Proves that changing a candidate's preference rank
        does NOT alter that candidate's internship-side priority score (P(j) _|_ P(c)).
        Truthful reporting is strictly preserved.
        """
        cand = make_cand("c1")
        j1 = make_intern("j1", cap=1)
        scen = AllocationScenario("test", "Test", objective_weight_compatibility=0.5, objective_weight_preference=0.2)
        pe = InternshipPriorityEngine()

        # Compute priority scores across ranks 1 to 5
        p_rank1 = pe.compute_priority_score(cand, j1, preference_rank=1, scenario=scen)
        p_rank2 = pe.compute_priority_score(cand, j1, preference_rank=2, scenario=scen)
        p_rank3 = pe.compute_priority_score(cand, j1, preference_rank=3, scenario=scen)
        p_rank4 = pe.compute_priority_score(cand, j1, preference_rank=4, scenario=scen)
        p_rank5 = pe.compute_priority_score(cand, j1, preference_rank=5, scenario=scen)

        # Invariant: Priority score must be 100% identical regardless of candidate preference rank
        assert p_rank1.priority_score == p_rank2.priority_score
        assert p_rank2.priority_score == p_rank3.priority_score
        assert p_rank3.priority_score == p_rank4.priority_score
        assert p_rank4.priority_score == p_rank5.priority_score

        # Higher compatibility candidate strictly retains higher priority regardless of ranking
        c_high = make_cand("c_high")
        c_low = make_cand("c_low")
        provider = MockCompatibilityProvider(override_scores={("c_high", "j1"): 85.0, ("c_low", "j1"): 75.0})
        pe_mock = InternshipPriorityEngine(compatibility_provider=provider)

        # c_high ranks j1 as choice 5; c_low ranks j1 as choice 1
        p_high = pe_mock.compute_priority_score(c_high, j1, preference_rank=5, scenario=scen)
        p_low = pe_mock.compute_priority_score(c_low, j1, preference_rank=1, scenario=scen)

        assert p_high.priority_score > p_low.priority_score, "Priority order must not invert due to preference rank!"
        assert p_high.priority_score == 85.0
        assert p_low.priority_score == 75.0

    def test_audit_04_aspirational_bonus_removal_regression(self):
        """
        Audit 4 (M3.2 Corrected): Regression test proving that unapproved additive
        aspirational district bonuses cannot influence core internship priority.
        """
        c_asp = make_cand("c_asp", asp=True)
        c_normal = make_cand("c_normal", asp=False)
        j1 = make_intern("j1", cap=1)

        provider = MockCompatibilityProvider(override_scores={("c_asp", "j1"): 50.0, ("c_normal", "j1"): 95.0})
        pe = InternshipPriorityEngine(compatibility_provider=provider)
        scen = AllocationScenario("asp_stress", "Aspirational Stress", enforce_district_priority=True, objective_weight_diversity=0.45)

        p_asp = pe.compute_priority_score(c_asp, j1, preference_rank=1, scenario=scen)
        p_normal = pe.compute_priority_score(c_normal, j1, preference_rank=1, scenario=scen)

        # Invariant: Aspirational district flag must NOT add points to core priority score
        assert p_normal.priority_score > p_asp.priority_score
        assert p_normal.priority_score == 95.0
        assert p_asp.priority_score == 50.0
        # Aspirational attribute is preserved strictly as descriptive metadata
        assert p_asp.is_aspirational is True
        assert p_normal.is_aspirational is False

    def test_audit_05_adversarial_quota_blocking_pair_detection(self):
        """
        Audit 5: Adversarial matching test: Artificially assign an SC seat to a lower-scoring
        SC candidate when a higher-scoring SC candidate wanted it. Validator MUST flag blocking pair!
        """
        c1_sc = make_cand("c1_sc", cat="SC")  # Priority = 85.0
        c2_sc = make_cand("c2_sc", cat="SC")  # Priority = 65.0
        j1 = make_intern("j1", cap=1, quotas={"SC": 1})
        scen = AllocationScenario("test", "Test", enforce_social_reservations=True)

        provider = MockCompatibilityProvider(override_scores={("c1_sc", "j1"): 85.0, ("c2_sc", "j1"): 65.0})
        pe = InternshipPriorityEngine(compatibility_provider=provider)

        bad_result = MatchResult(
            allocations={"c1_sc": None, "c2_sc": "j1"},
            internship_allocations={"j1": ["c2_sc"]},
            allocation_records=[AllocationRecord("c2_sc", "j1", 1, 65.0, 65.0, "SC")],
            unmatched_candidates=["c1_sc"],
            vacant_seats={"j1": 0},
            audit_log=[],
            runtime_seconds=0.01,
            rounds_count=1,
            total_proposals=2,
        )

        validator = AllocationValidator(priority_engine=pe)
        prefs = {"c1_sc": ["j1"], "c2_sc": ["j1"]}
        rep = validator.validate_full_matching(bad_result, prefs, {"c1_sc": c1_sc, "c2_sc": c2_sc}, {"j1": j1}, scen, is_quota_mode=True)

        assert rep.is_stable is False
        assert len(rep.blocking_pairs) >= 1
        assert rep.blocking_pairs[0].candidate_id == "c1_sc"
        assert rep.blocking_pairs[0].internship_id == "j1"

    def test_audit_06_case_b_rematch_reallocation_and_stability(self):
        """
        Audit 6 (M3.2 Corrected): Verifies Case B with Round-2 Deferred Acceptance:
        Previously rejected candidate c1 (Priority 80) who settled for j2 is
        reallocated to j1 upon de-reservation, freeing up j2 for c2.
        Proves ZERO blocking pairs under active converted quotas!
        """
        c0 = make_cand("c0", cat="GEN")
        c1 = make_cand("c1", cat="GEN")
        c2 = make_cand("c2", cat="GEN")

        j1 = make_intern("j1", cap=2, quotas={"GEN": 1, "ST": 1})
        j2 = make_intern("j2", cap=1, quotas={"GEN": 1})

        candidates = {"c0": c0, "c1": c1, "c2": c2}
        internships = {"j1": j1, "j2": j2}
        prefs = {"c0": ["j1"], "c1": ["j1", "j2"], "c2": ["j1", "j2"]}

        provider = MockCompatibilityProvider(override_scores={
            ("c0", "j1"): 95.0,
            ("c1", "j1"): 80.0,
            ("c1", "j2"): 80.0,
            ("c2", "j1"): 75.0,
            ("c2", "j2"): 75.0,
        })
        pe = InternshipPriorityEngine(compatibility_provider=provider)
        qda = QuotaDeferredAcceptanceEngine(priority_engine=pe)
        scen = AllocationScenario("test", "Test", enforce_social_reservations=True)

        res_primary = qda.run_matching(prefs, candidates, internships, scen)
        # Primary: c0 -> j1, c1 -> j2, c2 -> None, j1 has 1 unfilled ST seat
        assert res_primary.allocations["c0"] == "j1"
        assert res_primary.allocations["c1"] == "j2"
        assert res_primary.allocations["c2"] is None

        # Execute Case B with mode="rematch" (Default Globally Stable Mode)
        dm = DeReservationManager(priority_engine=pe)
        res_converted, events = dm.execute_dereservation(
            res_primary, prefs, candidates, internships, scen, mode="rematch"
        )

        # Invariant: c1 must be reallocated to preferred opening j1!
        assert res_converted.allocations["c1"] == "j1"
        assert res_converted.allocations["c0"] == "j1"
        # Invariant: j2 is freed up and awarded to c2!
        assert res_converted.allocations["c2"] == "j2"

        # Validate with active converted quotas (j1 now has GEN: 2, ST: 0)
        validator = AllocationValidator(priority_engine=pe)
        rep = validator.validate_full_matching(
            res_converted, prefs, candidates, res_converted.active_internships, scen, is_quota_mode=True
        )

        # Invariant: ZERO blocking pairs post-conversion!
        assert rep.is_valid is True
        assert rep.is_stable is True
        assert len(rep.blocking_pairs) == 0

    def test_audit_06b_case_b_localized_refill_mode(self):
        """
        Audit 6b: Tests Case B with explicit mode="local_refill".
        Verifies that when policy explicitly requests administrative localized refill,
        it fills from unallocated waitlist and logs that global stability is not guaranteed.
        """
        c0 = make_cand("c0", cat="GEN")
        c1 = make_cand("c1", cat="GEN")
        c2 = make_cand("c2", cat="GEN")
        j1 = make_intern("j1", cap=2, quotas={"GEN": 1, "ST": 1})
        j2 = make_intern("j2", cap=1, quotas={"GEN": 1})

        candidates = {"c0": c0, "c1": c1, "c2": c2}
        internships = {"j1": j1, "j2": j2}
        prefs = {"c0": ["j1"], "c1": ["j1", "j2"], "c2": ["j1"]}

        provider = MockCompatibilityProvider(override_scores={
            ("c0", "j1"): 95.0, ("c1", "j1"): 80.0, ("c1", "j2"): 80.0, ("c2", "j1"): 75.0,
        })
        pe = InternshipPriorityEngine(compatibility_provider=provider)
        qda = QuotaDeferredAcceptanceEngine(priority_engine=pe)
        scen = AllocationScenario("test", "Test", enforce_social_reservations=True)

        res_primary = qda.run_matching(prefs, candidates, internships, scen)
        dm = DeReservationManager(priority_engine=pe)

        res_refill, events = dm.execute_dereservation(
            res_primary, prefs, candidates, internships, scen, mode="local_refill"
        )

        # In local refill, c1 remains at j2, and converted seat is given to unallocated c2
        assert res_refill.allocations["c1"] == "j2"
        assert res_refill.allocations["c2"] == "j1"

    def test_audit_07_case_c_localized_vs_full_rematch(self):
        """
        Audit 7 (M3.2 Corrected): Tests Case C across both explicit modes:
        - Mode A (LOCAL_REFILL): preserves existing matches, stability_guaranteed = False
        - Mode B (FULL_REMATCH): reruns DA, stability_guaranteed = True
        """
        c1 = make_cand("c1")
        c2 = make_cand("c2")
        c3 = make_cand("c3")
        j1 = make_intern("j1", cap=1)
        j2 = make_intern("j2", cap=1)
        scen = AllocationScenario("test", "Test")

        provider = MockCompatibilityProvider(override_scores={
            ("c1", "j1"): 90.0,
            ("c2", "j1"): 80.0, ("c2", "j2"): 80.0,
            ("c3", "j2"): 70.0,
        })
        pe = InternshipPriorityEngine(compatibility_provider=provider)
        da = DeferredAcceptanceEngine(priority_engine=pe)

        prefs = {"c1": ["j1"], "c2": ["j1", "j2"], "c3": ["j2"]}
        candidates = {"c1": c1, "c2": c2, "c3": c3}
        internships = {"j1": j1, "j2": j2}

        # Primary: c1 -> j1, c2 -> j2, c3 -> None
        res_primary = da.run_matching(prefs, candidates, internships, scen)
        assert res_primary.allocations["c1"] == "j1"
        assert res_primary.allocations["c2"] == "j2"
        assert res_primary.allocations["c3"] is None

        # Candidate c1 departs
        rm = ReplacementManager(priority_engine=pe)

        # Test Mode A: Localized refill (c2 remains at j2, j1 goes unfilled because c3 only applied to j2)
        res_local, ev_local = rm.process_cancellation_and_refill(
            res_primary, "c1", "WITHDRAWAL", prefs, candidates, internships, scen, mode=ReplacementMode.LOCAL_REFILL
        )
        assert ev_local.mode == ReplacementMode.LOCAL_REFILL.value
        assert ev_local.stability_guaranteed is False

        # Test Mode B: Full Rematching (c2 gets their top preference j1, freeing j2 for c3!)
        res_rematch, ev_rematch = rm.process_cancellation_and_refill(
            res_primary, "c1", "WITHDRAWAL", prefs, candidates, internships, scen, mode=ReplacementMode.FULL_REMATCH
        )
        assert ev_rematch.mode == ReplacementMode.FULL_REMATCH.value
        assert ev_rematch.stability_guaranteed is True
        assert res_rematch.allocations["c1"] is None
        assert res_rematch.allocations["c2"] == "j1"
        assert res_rematch.allocations["c3"] == "j2"

        # Validate stability of rematch outcome over active candidates
        active_cands = {k: v for k, v in candidates.items() if k != "c1"}
        active_prefs = {k: v for k, v in prefs.items() if k != "c1"}
        validator = AllocationValidator(priority_engine=pe)
        rep = validator.validate_full_matching(res_rematch, active_prefs, active_cands, internships, scen)
        assert rep.is_valid is True
        assert rep.is_stable is True

    def test_audit_08_multiple_vacancy_conversions(self):
        """
        Audit 8: Tests Case B when an internship has multiple unfilled reserved seats (e.g. 1 SC + 1 ST).
        """
        c1 = make_cand("c1", cat="GEN")
        c2 = make_cand("c2", cat="GEN")
        c3 = make_cand("c3", cat="GEN")
        j1 = make_intern("j1", cap=3, quotas={"GEN": 1, "SC": 1, "ST": 1})
        scen = AllocationScenario("test", "Test", enforce_social_reservations=True)

        prefs = {"c1": ["j1"], "c2": ["j1"], "c3": ["j1"]}
        qda = QuotaDeferredAcceptanceEngine()
        res1 = qda.run_matching(prefs, {"c1": c1, "c2": c2, "c3": c3}, {"j1": j1}, scen)

        # 1 allocated to GEN, 2 vacant (SC, ST)
        assert len(res1.internship_allocations["j1"]) == 1
        assert res1.vacant_seats["j1"] == 2

        # Convert both vacancies
        dm = DeReservationManager()
        res2, events = dm.execute_dereservation(res1, prefs, {"c1": c1, "c2": c2, "c3": c3}, {"j1": j1}, scen)

        assert len(res2.internship_allocations["j1"]) == 3
        assert res2.vacant_seats["j1"] == 0
        assert len(events) == 2
        converted_cats = {e.original_category for e in events}
        assert converted_cats == {"SC", "ST"}

    def test_audit_09_candidate_disjoint_seat_compartments(self):
        """
        Audit 9: Formal invariant check: Candidate is never counted in multiple seat compartments.
        """
        c1_sc = make_cand("c1_sc", cat="SC")
        c2_sc = make_cand("c2_sc", cat="SC")
        j1 = make_intern("j1", cap=2, quotas={"GEN": 1, "SC": 1})
        scen = AllocationScenario("test", "Test", enforce_social_reservations=True)

        qda = QuotaDeferredAcceptanceEngine()
        res = qda.run_matching({"c1_sc": ["j1"], "c2_sc": ["j1"]}, {"c1_sc": c1_sc, "c2_sc": c2_sc}, {"j1": j1}, scen)

        compartments = [r.quota_compartment for r in res.allocation_records]
        assert len(compartments) == 2
        assert set(compartments) == {"GEN", "SC"}
        cand_ids = [r.candidate_id for r in res.allocation_records]
        assert len(cand_ids) == len(set(cand_ids))

    def test_audit_10_permutation_invariance_under_row_shuffling(self):
        """
        Audit 10: Ensures matching outcome is invariant to candidate submission order (permutation invariance).
        """
        c1 = make_cand("c1")
        c2 = make_cand("c2")
        c3 = make_cand("c3")
        j1 = make_intern("j1", cap=1)
        scen = AllocationScenario("test", "Test")

        provider = MockCompatibilityProvider(override_scores={("c1", "j1"): 80.0, ("c2", "j1"): 80.0, ("c3", "j1"): 80.0})
        pe = InternshipPriorityEngine(compatibility_provider=provider, master_seed=42)
        da = DeferredAcceptanceEngine(priority_engine=pe)

        prefs_a = {"c1": ["j1"], "c2": ["j1"], "c3": ["j1"]}
        res_a = da.run_matching(prefs_a, {"c1": c1, "c2": c2, "c3": c3}, {"j1": j1}, scen)

        prefs_b = {"c3": ["j1"], "c1": ["j1"], "c2": ["j1"]}
        res_b = da.run_matching(prefs_b, {"c1": c1, "c2": c2, "c3": c3}, {"j1": j1}, scen)

        assert res_a.allocations == res_b.allocations
        assert res_a.internship_allocations == res_b.internship_allocations
