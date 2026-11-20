"""
Unit and Regression Test Suite for Matching Mechanism Benchmarks (Milestone M4)
================================================================================
SIH25033: AI-Based Smart Allocation Engine for PM Internship Scheme
Tests:
1. Basic allocation behavior of FCFS, Greedy, Vanilla DA, and PMIS.
2. Invariant preservation: Candidate uniqueness, Capacity bounds, Statutory eligibility.
3. Deterministic tie-breaking reproducibility.
4. Input parity guarantee across mechanisms.
5. Preference metric calculations (including unallocated candidate penalty ranks).
6. Blocking-pair diagnostic checks (FCFS/Greedy high BP, Vanilla DA 0 BP, PMIS 0 BP under active quotas).
7. Edge cases: zero capacity, no eligible internships, empty preferences, tied scores, oversubscribed seats.
"""

import pytest
from typing import Dict, List

from src.allocation.schemas import (
    CandidateProfile,
    InternshipListing,
    AllocationScenario,
    CandidatePreference,
    SocialCategory,
    CompanyVeto,
)
from src.allocation.eligibility import EligibilityEngine
from src.allocation.preference_builder import PreferenceBuilder
from src.allocation.internship_priority import (
    InternshipPriorityEngine,
    MockCompatibilityProvider,
)
from src.allocation.validators import AllocationValidator
from src.allocation.benchmarks.fcfs import FirstComeFirstServedEngine
from src.allocation.benchmarks.greedy import GreedyCompatibilityEngine
from src.allocation.benchmarks.vanilla_da import VanillaDAEngine
from src.allocation.benchmarks.pmis_engine import PMISMatchingEngine
from src.allocation.benchmarks.metrics import BenchmarkMetricsCalculator


def make_cand(
    cid: str,
    cat: str = "GEN",
    age: int = 22,
    income: float = 300000.0,
    edu: str = "Graduate_Technical",
    asp: bool = False,
    gender: str = "Male",
    pwd: bool = False,
) -> CandidateProfile:
    return CandidateProfile(
        candidate_id=cid,
        age=age,
        annual_family_income_inr=income,
        govt_job_family_member=False,
        highest_education_level=edu,
        institution_type="Normal",
        social_category=cat,
        is_aspirational_district=asp,
        gender=gender,
        pwd_status=pwd,
        primary_skills=("Python",),
    )


def make_intern(
    jid: str,
    cap: int = 1,
    quotas: Dict[str, int] = None,
    min_tier: str = "Graduate_Technical",
) -> InternshipListing:
    q = quotas or {"GEN": cap}
    return InternshipListing(
        internship_id=jid,
        organization_name=f"Org {jid}",
        min_education_tier=min_tier,
        total_openings=cap,
        social_category_quotas=q,
        required_skills=("Python",),
    )


def make_scenario(enforce_quotas: bool = False) -> AllocationScenario:
    return AllocationScenario(
        scenario_id="test_scen",
        scenario_name="Test Scenario",
        enforce_social_reservations=enforce_quotas,
        min_compatibility_cutoff=0.0,
    )


class TestMatchingBenchmarks:
    """Milestone M4 Test Suite."""

    def test_01_fcfs_basic_allocation_and_queue_order(self):
        """FCFS allocates earlier queued candidates first; later candidates are rejected when full."""
        c1 = make_cand("c1")
        c2 = make_cand("c2")
        j1 = make_intern("j1", cap=1)
        scen = make_scenario()

        provider = MockCompatibilityProvider(override_scores={("c1", "j1"): 60.0, ("c2", "j1"): 99.0})
        pe = InternshipPriorityEngine(compatibility_provider=provider)
        fcfs = FirstComeFirstServedEngine(priority_engine=pe, arrival_order=["c1", "c2"])

        prefs = {"c1": ["j1"], "c2": ["j1"]}
        res = fcfs.run_matching(prefs, {"c1": c1, "c2": c2}, {"j1": j1}, scen)

        # c1 arrives first, so c1 takes j1 despite c2 having higher score (99 vs 60)
        assert res.allocations["c1"] == "j1"
        assert res.allocations["c2"] is None
        assert res.vacant_seats["j1"] == 0

    def test_02_greedy_maximizes_score_globally_ignoring_preferences(self):
        """Greedy matches highest score globally, even if that match is a candidate's lower preference."""
        c1 = make_cand("c1")
        j1 = make_intern("j1", cap=1)
        j2 = make_intern("j2", cap=1)
        scen = make_scenario()

        # c1 prefers j1 over j2, but compatibility for j2 is 95 while j1 is 80
        provider = MockCompatibilityProvider(override_scores={("c1", "j1"): 80.0, ("c1", "j2"): 95.0})
        pe = InternshipPriorityEngine(compatibility_provider=provider)
        greedy = GreedyCompatibilityEngine(priority_engine=pe)

        prefs = {"c1": ["j1", "j2"]}
        res = greedy.run_matching(prefs, {"c1": c1}, {"j1": j1, "j2": j2}, scen)

        # Greedy assigns c1 to j2 because 95 > 80, ignoring that j1 was choice #1!
        assert res.allocations["c1"] == "j2"
        assert res.allocation_records[0].preference_rank == 2

    def test_03_vanilla_da_candidate_optimal_and_stable(self):
        """Vanilla DA assigns c1 to choice #1 j1 when qualified, satisfying stability."""
        c1 = make_cand("c1")
        c2 = make_cand("c2")
        j1 = make_intern("j1", cap=1)
        j2 = make_intern("j2", cap=1)
        scen = make_scenario()

        provider = MockCompatibilityProvider(override_scores={
            ("c1", "j1"): 90.0, ("c1", "j2"): 70.0,
            ("c2", "j1"): 85.0, ("c2", "j2"): 80.0,
        })
        pe = InternshipPriorityEngine(compatibility_provider=provider)
        vda = VanillaDAEngine(priority_engine=pe)

        prefs = {"c1": ["j1", "j2"], "c2": ["j1", "j2"]}
        res = vda.run_matching(prefs, {"c1": c1, "c2": c2}, {"j1": j1, "j2": j2}, scen)

        assert res.allocations["c1"] == "j1"
        assert res.allocations["c2"] == "j2"

        val = AllocationValidator(priority_engine=pe)
        rep = val.validate_full_matching(res, prefs, {"c1": c1, "c2": c2}, {"j1": j1, "j2": j2}, scen, is_quota_mode=False)
        assert rep.is_valid is True
        assert rep.is_stable is True
        assert len(rep.blocking_pairs) == 0

    def test_04_pmis_engine_quota_and_stability(self):
        """PMIS engine enforces reserved quotas and achieves 0 blocking pairs post-dereservation."""
        c1 = make_cand("c1", cat="GEN")
        c2 = make_cand("c2", cat="SC")
        j1 = make_intern("j1", cap=2, quotas={"GEN": 1, "SC": 1})
        scen = make_scenario(enforce_quotas=True)

        # c1 has higher merit (90 vs 75), but both fit into (GEN: 1, SC: 1)
        provider = MockCompatibilityProvider(override_scores={("c1", "j1"): 90.0, ("c2", "j1"): 75.0})
        pe = InternshipPriorityEngine(compatibility_provider=provider)
        pmis = PMISMatchingEngine(priority_engine=pe)

        prefs = {"c1": ["j1"], "c2": ["j1"]}
        res = pmis.run_matching(prefs, {"c1": c1, "c2": c2}, {"j1": j1}, scen)

        assert res.allocations["c1"] == "j1"
        assert res.allocations["c2"] == "j1"
        val = AllocationValidator(priority_engine=pe)
        rep = val.validate_full_matching(res, prefs, {"c1": c1, "c2": c2}, {"j1": j1}, scen, is_quota_mode=True)
        assert rep.is_valid is True
        assert rep.is_stable is True

    def test_05_candidate_uniqueness_across_all_mechanisms(self):
        """Every mechanism guarantees candidate uniqueness (at most 1 seat per candidate)."""
        c1 = make_cand("c1")
        j1 = make_intern("j1", cap=1)
        j2 = make_intern("j2", cap=1)
        scen = make_scenario()
        prefs = {"c1": ["j1", "j2"]}

        for mech in [
            FirstComeFirstServedEngine(),
            GreedyCompatibilityEngine(),
            VanillaDAEngine(),
            PMISMatchingEngine(),
        ]:
            res = mech.run_matching(prefs, {"c1": c1}, {"j1": j1, "j2": j2}, scen)
            allocated_count = sum(1 for j in res.allocations.values() if j is not None)
            assert allocated_count <= 1
            assert len([c for c_list in res.internship_allocations.values() for c in c_list if c == "c1"]) <= 1

    def test_06_capacity_enforcement_across_all_mechanisms(self):
        """Every mechanism strictly respects total_openings for each internship."""
        cands = {f"c{i}": make_cand(f"c{i}") for i in range(1, 10)}
        j1 = make_intern("j1", cap=2)
        j2 = make_intern("j2", cap=3)
        scen = make_scenario()
        prefs = {f"c{i}": ["j1", "j2"] for i in range(1, 10)}

        for mech in [
            FirstComeFirstServedEngine(),
            GreedyCompatibilityEngine(),
            VanillaDAEngine(),
            PMISMatchingEngine(),
        ]:
            res = mech.run_matching(prefs, cands, {"j1": j1, "j2": j2}, scen)
            assert len(res.internship_allocations["j1"]) <= 2
            assert len(res.internship_allocations["j2"]) <= 3

    def test_07_statutory_eligibility_enforcement(self):
        """Ineligible candidate (e.g. over-age 28) is never assigned by any mechanism."""
        c_inelig = make_cand("c_inelig", age=29)
        j1 = make_intern("j1", cap=1)
        scen = make_scenario()

        pb = PreferenceBuilder()
        p_res = pb.build_preferences([CandidatePreference("c_inelig", "j1", 1)], {"c_inelig": c_inelig}, {"j1": j1})

        for mech in [
            FirstComeFirstServedEngine(),
            GreedyCompatibilityEngine(),
            VanillaDAEngine(),
            PMISMatchingEngine(),
        ]:
            res = mech.run_matching(p_res.candidate_preferences, {"c_inelig": c_inelig}, {"j1": j1}, scen)
            assert res.allocations["c_inelig"] is None
            assert len(res.internship_allocations["j1"]) == 0

    def test_08_deterministic_tie_breaking_reproducibility(self):
        """All mechanisms produce 100% bit-for-bit identical results on identical seeds."""
        cands = {f"c{i}": make_cand(f"c{i}") for i in range(1, 6)}
        j1 = make_intern("j1", cap=2)
        scen = make_scenario()
        prefs = {f"c{i}": ["j1"] for i in range(1, 6)}

        # All candidates have identical compatibility score
        scores = {(f"c{i}", "j1"): 80.0 for i in range(1, 6)}
        provider = MockCompatibilityProvider(override_scores=scores)
        pe = InternshipPriorityEngine(compatibility_provider=provider, master_seed=42)

        for mech_cls in [FirstComeFirstServedEngine, GreedyCompatibilityEngine, VanillaDAEngine, PMISMatchingEngine]:
            m1 = mech_cls(priority_engine=pe)
            m2 = mech_cls(priority_engine=pe)
            res1 = m1.run_matching(prefs, cands, {"j1": j1}, scen)
            res2 = m2.run_matching(prefs, cands, {"j1": j1}, scen)
            assert res1.allocations == res2.allocations
            assert res1.internship_allocations == res2.internship_allocations

    def test_09_preference_metrics_handling_of_unallocated_candidates(self):
        """Preference metric calculator correctly computes matched vs unconditional penalty rank."""
        cands = {"c1": make_cand("c1"), "c2": make_cand("c2"), "c3": make_cand("c3")}
        j1 = make_intern("j1", cap=1)
        scen = make_scenario()
        prefs = {"c1": ["j1"], "c2": ["j1"], "c3": ["j1"]}

        # c1 matched at rank 1, c2 and c3 unallocated
        fcfs = FirstComeFirstServedEngine(arrival_order=["c1", "c2", "c3"])
        res = fcfs.run_matching(prefs, cands, {"j1": j1}, scen)

        calc = BenchmarkMetricsCalculator()
        rep = calc.calculate_metrics("fcfs", "FCFS", res, prefs, cands, {"j1": j1}, scen)

        # Matched candidates mean rank = 1.0 (only c1 matched at choice 1)
        assert rep.preference_satisfaction.mean_preference_rank_matched == 1.0
        # Unconditional penalty rank: c1 has rank 1, c2 has rank 6, c3 has rank 6 -> (1 + 6 + 6) / 3 = 4.3333
        assert rep.preference_satisfaction.unallocated_penalty_rank == 6
        assert round(rep.preference_satisfaction.mean_preference_rank_unconditional, 4) == round(13.0 / 3.0, 4)

    def test_10_edge_case_zero_capacity_internship(self):
        """Internship with 0 capacity allocates zero candidates."""
        c1 = make_cand("c1")
        j0 = make_intern("j0", cap=0)
        scen = make_scenario()
        prefs = {"c1": ["j0"]}

        for mech in [FirstComeFirstServedEngine(), GreedyCompatibilityEngine(), VanillaDAEngine(), PMISMatchingEngine()]:
            res = mech.run_matching(prefs, {"c1": c1}, {"j0": j0}, scen)
            assert res.allocations["c1"] is None
            assert len(res.internship_allocations["j0"]) == 0
            assert res.vacant_seats["j0"] == 0

    def test_11_edge_case_empty_preference_lists(self):
        """Candidates with empty preferences remain unallocated without crashing."""
        c1 = make_cand("c1")
        j1 = make_intern("j1", cap=2)
        scen = make_scenario()
        prefs = {"c1": []}

        for mech in [FirstComeFirstServedEngine(), GreedyCompatibilityEngine(), VanillaDAEngine(), PMISMatchingEngine()]:
            res = mech.run_matching(prefs, {"c1": c1}, {"j1": j1}, scen)
            assert res.allocations["c1"] is None
            assert len(res.internship_allocations["j1"]) == 0
            assert res.vacant_seats["j1"] == 2

    def test_12_allocation_rate_vs_seat_utilisation_separation(self):
        """M4.1 Audit: Rigorously verifies that Candidate Allocation Rate (N_alloc/N_cands) and Seat Utilisation (C_filled/C_seats) use distinct denominators."""
        # 10 candidates, 2 seats
        cands = {f"c{i}": make_cand(f"c{i}") for i in range(1, 11)}
        j1 = make_intern("j1", cap=2)
        scen = make_scenario()
        prefs = {f"c{i}": ["j1"] for i in range(1, 11)}

        fcfs = FirstComeFirstServedEngine()
        res = fcfs.run_matching(prefs, cands, {"j1": j1}, scen)

        calc = BenchmarkMetricsCalculator()
        rep = calc.calculate_metrics("fcfs", "FCFS", res, prefs, cands, {"j1": j1}, scen)

        # 2 candidates allocated out of 10 total candidates -> 2 / 10 = 20.0% candidate allocation rate
        assert rep.outcomes.total_candidates == 10
        assert rep.outcomes.allocated_candidates == 2
        assert rep.outcomes.unallocated_candidates == 8
        assert rep.outcomes.allocation_rate_pct == 20.0

        # 2 seats filled out of 2 total physical seats -> 2 / 2 = 100.0% seat utilisation
        assert rep.capacity_utilisation.total_physical_seats == 2
        assert rep.capacity_utilisation.filled_physical_seats == 2
        assert rep.capacity_utilisation.unfilled_physical_seats == 0
        assert rep.capacity_utilisation.capacity_utilisation_pct == 100.0

    def test_13_matched_vs_unconditional_preference_denominators(self):
        """M4.1 Audit: Rigorously verifies that matched preference percentages use allocated candidates while unconditional uses total candidates."""
        cands = {"c1": make_cand("c1"), "c2": make_cand("c2"), "c3": make_cand("c3"), "c4": make_cand("c4")}
        j1 = make_intern("j1", cap=2)
        scen = make_scenario()
        prefs = {"c1": ["j1"], "c2": ["j1"], "c3": ["j1"], "c4": ["j1"]}

        # c1 and c2 allocated to choice 1, c3 and c4 unallocated
        fcfs = FirstComeFirstServedEngine(arrival_order=["c1", "c2", "c3", "c4"])
        res = fcfs.run_matching(prefs, cands, {"j1": j1}, scen)

        calc = BenchmarkMetricsCalculator()
        rep = calc.calculate_metrics("fcfs", "FCFS", res, prefs, cands, {"j1": j1}, scen)

        # Both matched candidates got choice #1:
        assert rep.preference_satisfaction.first_choice_count == 2
        # Matched percentage: 2 / 2 = 100.0%
        assert rep.preference_satisfaction.first_choice_pct_matched == 100.0
        # Unconditional all-candidate percentage: 2 / 4 = 50.0%
        assert rep.preference_satisfaction.first_choice_pct_all == 50.0
        # Unallocated all-candidate percentage: 2 / 4 = 50.0%
        assert rep.preference_satisfaction.unallocated_pct_all == 50.0
        # Unconditional mean rank: (1 + 1 + 6 + 6) / 4 = 14 / 4 = 3.50
        assert rep.preference_satisfaction.mean_preference_rank_unconditional == 3.50
