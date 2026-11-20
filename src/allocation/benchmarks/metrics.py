"""
PMIS Matching Mechanism Benchmark: Comprehensive Metrics Suite
==============================================================
SIH25033: AI-Based Smart Allocation Engine for PM Internship Scheme
Computes multi-dimensional evaluation metrics covering:
1. Allocation Outcomes
2. Candidate Preference Satisfaction
3. Internship Capacity Utilisation
4. Correctness & Stability Diagnostics
5. Demographic Group-Wise Fairness Statistics
6. Computational Performance (Runtime & Memory)
"""

from __future__ import annotations
import statistics
from typing import Dict, List, Optional, Any, Set, Tuple
from dataclasses import dataclass, field, asdict

from src.allocation.schemas import (
    CandidateProfile,
    InternshipListing,
    AllocationScenario,
    MatchResult,
    SocialCategory,
)
from src.allocation.validators import (
    AllocationValidator,
    AllocationValidationReport,
    BlockingPair,
)
from src.allocation.internship_priority import InternshipPriorityEngine
from src.allocation.eligibility import EligibilityEngine


@dataclass
class AllocationOutcomeMetrics:
    total_candidates: int
    allocated_candidates: int
    unallocated_candidates: int
    allocation_rate_pct: float
    mean_compatibility_score: float
    median_compatibility_score: float
    min_compatibility_score: float
    max_compatibility_score: float


@dataclass
class PreferenceSatisfactionMetrics:
    first_choice_count: int
    first_choice_pct: float  # Conditional on matched: (first_choice / allocated_candidates) * 100
    first_choice_pct_matched: float
    first_choice_pct_all: float  # Unconditional on all candidates: (first_choice / total_candidates) * 100
    top_3_choice_count: int
    top_3_choice_pct: float  # Conditional on matched: (top_3 / allocated_candidates) * 100
    top_3_choice_pct_matched: float
    top_3_choice_pct_all: float  # Unconditional on all candidates: (top_3 / total_candidates) * 100
    top_5_choice_count: int
    top_5_choice_pct: float  # Conditional on matched: (top_5 / allocated_candidates) * 100
    top_5_choice_pct_matched: float
    top_5_choice_pct_all: float  # Unconditional on all candidates: (top_5 / total_candidates) * 100
    unallocated_pct_all: float  # (unallocated / total_candidates) * 100
    mean_preference_rank_matched: float
    median_preference_rank_matched: float
    # Unconditional preference rank penalizes unallocated candidates with penalty_rank = (max_choices + 1)
    mean_preference_rank_unconditional: float
    unallocated_penalty_rank: int


@dataclass
class CapacityUtilisationMetrics:
    total_physical_seats: int
    filled_physical_seats: int
    unfilled_physical_seats: int
    capacity_utilisation_pct: float
    open_merit_seats_total: int
    open_merit_seats_filled: int
    open_merit_utilisation_pct: float
    reserved_seats_total: int
    reserved_seats_filled: int
    reserved_utilisation_pct: float
    category_seat_breakdown: Dict[str, Dict[str, int]] = field(default_factory=dict)
    # {category: {"total": X, "filled": Y, "unfilled": Z}}


@dataclass
class GroupFairnessMetrics:
    demographic_dimension: str
    group_name: str
    total_candidates: int
    allocated_candidates: int
    allocation_rate_pct: float
    mean_compatibility_score: float
    mean_preference_rank: float


@dataclass
class CorrectnessAndStabilityDiagnostics:
    uniqueness_satisfied: bool
    capacity_satisfied: bool
    eligibility_satisfied: bool
    rationality_satisfied: bool
    is_stable: bool
    uniqueness_violations_count: int
    capacity_violations_count: int
    eligibility_violations_count: int
    rationality_violations_count: int
    total_invariant_violations_count: int
    blocking_pairs_count: int
    sample_blocking_pairs: List[Dict[str, str]] = field(default_factory=list)


@dataclass
class ComputationalPerformanceMetrics:
    runtime_seconds: float
    peak_memory_kb: float
    rounds_count: int
    total_proposals: int


@dataclass
class MechanismBenchmarkReport:
    mechanism_id: str
    mechanism_name: str
    scenario_id: str
    scenario_name: str
    outcomes: AllocationOutcomeMetrics
    preference_satisfaction: PreferenceSatisfactionMetrics
    capacity_utilisation: CapacityUtilisationMetrics
    diagnostics: CorrectnessAndStabilityDiagnostics
    performance: ComputationalPerformanceMetrics
    demographic_fairness: List[GroupFairnessMetrics] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class BenchmarkMetricsCalculator:
    """Computes exhaustive metrics for any mechanism's MatchResult."""

    def __init__(
        self,
        validator: Optional[AllocationValidator] = None,
        priority_engine: Optional[InternshipPriorityEngine] = None,
        eligibility_engine: Optional[EligibilityEngine] = None,
    ):
        self.priority_engine = priority_engine or InternshipPriorityEngine()
        self.eligibility_engine = eligibility_engine or EligibilityEngine()
        self.validator = validator or AllocationValidator(
            eligibility_engine=self.eligibility_engine,
            priority_engine=self.priority_engine,
        )

    def calculate_metrics(
        self,
        mechanism_id: str,
        mechanism_name: str,
        result: MatchResult,
        candidate_preferences: Dict[str, List[str]],
        candidates: Dict[str, CandidateProfile],
        internships: Dict[str, InternshipListing],
        scenario: AllocationScenario,
        peak_memory_kb: float = 0.0,
        is_quota_mode: bool = False,
    ) -> MechanismBenchmarkReport:
        """Computes all metrics for a single mechanism run."""
        total_candidates = len(candidates)
        allocated_candidates = sum(1 for c, j in result.allocations.items() if j is not None)
        unallocated_candidates = total_candidates - allocated_candidates
        allocation_rate = (allocated_candidates / total_candidates * 100.0) if total_candidates > 0 else 0.0

        # Compatibility scores of allocated pairs
        allocated_scores: List[float] = []
        for r in result.allocation_records:
            allocated_scores.append(float(r.compatibility_score))

        if not allocated_scores and allocated_candidates > 0:
            # Fallback if records not directly populated
            for c_id, j_id in result.allocations.items():
                if j_id is not None:
                    c = candidates[c_id]
                    j = internships[j_id]
                    score = self.priority_engine.compatibility_provider.get_compatibility_score(c, j)
                    allocated_scores.append(score)

        if allocated_scores:
            mean_comp = round(statistics.mean(allocated_scores), 4)
            median_comp = round(statistics.median(allocated_scores), 4)
            min_comp = round(min(allocated_scores), 4)
            max_comp = round(max(allocated_scores), 4)
        else:
            mean_comp = 0.0
            median_comp = 0.0
            min_comp = 0.0
            max_comp = 0.0

        outcomes = AllocationOutcomeMetrics(
            total_candidates=total_candidates,
            allocated_candidates=allocated_candidates,
            unallocated_candidates=unallocated_candidates,
            allocation_rate_pct=round(allocation_rate, 2),
            mean_compatibility_score=mean_comp,
            median_compatibility_score=median_comp,
            min_compatibility_score=min_comp,
            max_compatibility_score=max_comp,
        )

        # 2. Preference Satisfaction Metrics
        max_choices = max(5, max((len(prefs) for prefs in candidate_preferences.values()), default=5))
        penalty_rank = max_choices + 1  # Standard unallocated penalty rank (6 under PMIS K=5)

        ranks_matched: List[int] = []
        ranks_unconditional: List[int] = []
        first_choice = 0
        top_3 = 0
        top_5 = 0

        for c_id, c in candidates.items():
            assigned_int = result.allocations.get(c_id)
            prefs = candidate_preferences.get(c_id, [])

            if assigned_int is not None:
                if assigned_int in prefs:
                    rank = prefs.index(assigned_int) + 1
                else:
                    rank = penalty_rank

                ranks_matched.append(rank)
                ranks_unconditional.append(rank)

                if rank == 1:
                    first_choice += 1
                if rank <= 3:
                    top_3 += 1
                if rank <= 5:
                    top_5 += 1
            else:
                ranks_unconditional.append(penalty_rank)

        first_choice_pct = (first_choice / allocated_candidates * 100.0) if allocated_candidates > 0 else 0.0
        first_choice_all = (first_choice / total_candidates * 100.0) if total_candidates > 0 else 0.0
        top_3_pct = (top_3 / allocated_candidates * 100.0) if allocated_candidates > 0 else 0.0
        top_3_all = (top_3 / total_candidates * 100.0) if total_candidates > 0 else 0.0
        top_5_pct = (top_5 / allocated_candidates * 100.0) if allocated_candidates > 0 else 0.0
        top_5_all = (top_5 / total_candidates * 100.0) if total_candidates > 0 else 0.0
        unalloc_all = (unallocated_candidates / total_candidates * 100.0) if total_candidates > 0 else 0.0

        mean_rank_matched = round(statistics.mean(ranks_matched), 4) if ranks_matched else float(penalty_rank)
        median_rank_matched = round(statistics.median(ranks_matched), 4) if ranks_matched else float(penalty_rank)
        mean_rank_unconditional = round(statistics.mean(ranks_unconditional), 4) if ranks_unconditional else float(penalty_rank)

        pref_satisfaction = PreferenceSatisfactionMetrics(
            first_choice_count=first_choice,
            first_choice_pct=round(first_choice_pct, 2),
            first_choice_pct_matched=round(first_choice_pct, 2),
            first_choice_pct_all=round(first_choice_all, 2),
            top_3_choice_count=top_3,
            top_3_choice_pct=round(top_3_pct, 2),
            top_3_choice_pct_matched=round(top_3_pct, 2),
            top_3_choice_pct_all=round(top_3_all, 2),
            top_5_choice_count=top_5,
            top_5_choice_pct=round(top_5_pct, 2),
            top_5_choice_pct_matched=round(top_5_pct, 2),
            top_5_choice_pct_all=round(top_5_all, 2),
            unallocated_pct_all=round(unalloc_all, 2),
            mean_preference_rank_matched=mean_rank_matched,
            median_preference_rank_matched=median_rank_matched,
            mean_preference_rank_unconditional=mean_rank_unconditional,
            unallocated_penalty_rank=penalty_rank,
        )

        # 3. Capacity Utilisation Metrics
        total_physical = sum(j.total_openings for j in internships.values())
        filled_physical = sum(len(c_list) for c_list in result.internship_allocations.values())
        unfilled_physical = total_physical - filled_physical
        cap_util_pct = (filled_physical / total_physical * 100.0) if total_physical > 0 else 0.0

        # Quota breakdown analysis
        open_merit_total = 0
        open_merit_filled = 0
        reserved_total = 0
        reserved_filled = 0
        cat_seats: Dict[str, Dict[str, int]] = {}

        for j_id, listing in internships.items():
            held_cands = result.internship_allocations.get(j_id, [])
            quotas = listing.social_category_quotas or {"GEN": listing.total_openings}
            gen_q = quotas.get(SocialCategory.GEN.value, 0)
            res_q = sum(v for k, v in quotas.items() if k != SocialCategory.GEN.value)

            open_merit_total += gen_q
            reserved_total += res_q

            # Count assigned candidates by social category
            for c_id in held_cands:
                cand = candidates[c_id]
                cat = cand.social_category
                if cat not in cat_seats:
                    cat_seats[cat] = {"total_allocated": 0}
                cat_seats[cat]["total_allocated"] += 1

        # Use allocation records for exact compartment tracking when present
        compartment_counts = {r.quota_compartment: 0 for r in result.allocation_records}
        for r in result.allocation_records:
            compartment_counts[r.quota_compartment] += 1

        open_merit_filled = compartment_counts.get("GEN", 0) + compartment_counts.get("FCFS_OPEN", 0) + compartment_counts.get("GREEDY_OPEN", 0)
        if open_merit_filled == 0 and filled_physical > 0:
            open_merit_filled = min(open_merit_total, filled_physical)
            reserved_filled = max(0, filled_physical - open_merit_filled)
        else:
            reserved_filled = sum(v for k, v in compartment_counts.items() if k not in ("GEN", "FCFS_OPEN", "GREEDY_OPEN", "LOCAL_REFILL"))

        om_util = (open_merit_filled / open_merit_total * 100.0) if open_merit_total > 0 else 100.0
        res_util = (reserved_filled / reserved_total * 100.0) if reserved_total > 0 else 0.0

        cap_metrics = CapacityUtilisationMetrics(
            total_physical_seats=total_physical,
            filled_physical_seats=filled_physical,
            unfilled_physical_seats=unfilled_physical,
            capacity_utilisation_pct=round(cap_util_pct, 2),
            open_merit_seats_total=open_merit_total,
            open_merit_seats_filled=open_merit_filled,
            open_merit_utilisation_pct=round(om_util, 2),
            reserved_seats_total=reserved_total,
            reserved_seats_filled=reserved_filled,
            reserved_utilisation_pct=round(res_util, 2),
            category_seat_breakdown=cat_seats,
        )

        # 4. Correctness & Stability Diagnostics
        active_ints = result.active_internships if result.active_internships else internships
        val_report: AllocationValidationReport = self.validator.validate_full_matching(
            result=result,
            candidate_preferences=candidate_preferences,
            candidates=candidates,
            internships=active_ints,
            scenario=scenario,
            is_quota_mode=is_quota_mode,
        )

        sample_bp: List[Dict[str, str]] = []
        for bp in val_report.blocking_pairs[:5]:
            sample_bp.append({
                "candidate_id": bp.candidate_id,
                "internship_id": bp.internship_id,
                "reason": bp.reason,
            })

        uniq_viols = sum(1 for v in val_report.violations if "Uniqueness" in v)
        cap_viols = sum(1 for v in val_report.violations if "Capacity" in v)
        elig_viols = sum(1 for v in val_report.violations if "Eligibility" in v)
        rat_viols = sum(1 for v in val_report.violations if "Rationality" in v)

        diagnostics = CorrectnessAndStabilityDiagnostics(
            uniqueness_satisfied=val_report.uniqueness_satisfied,
            capacity_satisfied=val_report.capacity_satisfied,
            eligibility_satisfied=val_report.eligibility_satisfied,
            rationality_satisfied=val_report.rationality_satisfied,
            is_stable=val_report.is_stable,
            uniqueness_violations_count=uniq_viols,
            capacity_violations_count=cap_viols,
            eligibility_violations_count=elig_viols,
            rationality_violations_count=rat_viols,
            total_invariant_violations_count=len(val_report.violations),
            blocking_pairs_count=len(val_report.blocking_pairs),
            sample_blocking_pairs=sample_bp,
        )

        # 5. Performance Metrics
        performance = ComputationalPerformanceMetrics(
            runtime_seconds=round(result.runtime_seconds, 6),
            peak_memory_kb=round(peak_memory_kb, 2),
            rounds_count=result.rounds_count,
            total_proposals=result.total_proposals,
        )

        # 6. Group Fairness Statistics
        fairness: List[GroupFairnessMetrics] = []

        # Category-wise
        categories = sorted(list({c.social_category for c in candidates.values()}))
        for cat in categories:
            cat_cands = [c for c in candidates.values() if c.social_category == cat]
            n_tot = len(cat_cands)
            n_alloc = sum(1 for c in cat_cands if result.allocations.get(c.candidate_id) is not None)
            alloc_pct = (n_alloc / n_tot * 100.0) if n_tot > 0 else 0.0

            cat_scores = [
                self.priority_engine.compatibility_provider.get_compatibility_score(
                    c, internships[result.allocations[c.candidate_id]]
                )
                for c in cat_cands
                if result.allocations.get(c.candidate_id) is not None
            ]
            mean_cat_score = round(statistics.mean(cat_scores), 2) if cat_scores else 0.0

            cat_ranks = [
                candidate_preferences[c.candidate_id].index(result.allocations[c.candidate_id]) + 1
                for c in cat_cands
                if result.allocations.get(c.candidate_id) is not None
                and result.allocations[c.candidate_id] in candidate_preferences.get(c.candidate_id, [])
            ]
            mean_cat_rank = round(statistics.mean(cat_ranks), 2) if cat_ranks else 0.0

            fairness.append(
                GroupFairnessMetrics(
                    demographic_dimension="social_category",
                    group_name=cat,
                    total_candidates=n_tot,
                    allocated_candidates=n_alloc,
                    allocation_rate_pct=round(alloc_pct, 2),
                    mean_compatibility_score=mean_cat_score,
                    mean_preference_rank=mean_cat_rank,
                )
            )

        # Gender-wise
        genders = sorted(list({c.gender for c in candidates.values() if c.gender is not None}))
        for g in genders:
            g_cands = [c for c in candidates.values() if c.gender == g]
            n_tot = len(g_cands)
            n_alloc = sum(1 for c in g_cands if result.allocations.get(c.candidate_id) is not None)
            alloc_pct = (n_alloc / n_tot * 100.0) if n_tot > 0 else 0.0
            fairness.append(
                GroupFairnessMetrics(
                    demographic_dimension="gender",
                    group_name=g,
                    total_candidates=n_tot,
                    allocated_candidates=n_alloc,
                    allocation_rate_pct=round(alloc_pct, 2),
                    mean_compatibility_score=0.0,
                    mean_preference_rank=0.0,
                )
            )

        # PwD-wise
        for pwd_flag in [True, False]:
            pwd_cands = [c for c in candidates.values() if c.pwd_status == pwd_flag]
            n_tot = len(pwd_cands)
            n_alloc = sum(1 for c in pwd_cands if result.allocations.get(c.candidate_id) is not None)
            alloc_pct = (n_alloc / n_tot * 100.0) if n_tot > 0 else 0.0
            fairness.append(
                GroupFairnessMetrics(
                    demographic_dimension="pwd_status",
                    group_name="PwD" if pwd_flag else "Non-PwD",
                    total_candidates=n_tot,
                    allocated_candidates=n_alloc,
                    allocation_rate_pct=round(alloc_pct, 2),
                    mean_compatibility_score=0.0,
                    mean_preference_rank=0.0,
                )
            )

        # Aspirational District-wise
        for asp_flag in [True, False]:
            asp_cands = [c for c in candidates.values() if c.is_aspirational_district == asp_flag]
            n_tot = len(asp_cands)
            n_alloc = sum(1 for c in asp_cands if result.allocations.get(c.candidate_id) is not None)
            alloc_pct = (n_alloc / n_tot * 100.0) if n_tot > 0 else 0.0
            fairness.append(
                GroupFairnessMetrics(
                    demographic_dimension="aspirational_district",
                    group_name="Aspirational" if asp_flag else "Non-Aspirational",
                    total_candidates=n_tot,
                    allocated_candidates=n_alloc,
                    allocation_rate_pct=round(alloc_pct, 2),
                    mean_compatibility_score=0.0,
                    mean_preference_rank=0.0,
                )
            )

        return MechanismBenchmarkReport(
            mechanism_id=mechanism_id,
            mechanism_name=mechanism_name,
            scenario_id=scenario.scenario_id,
            scenario_name=scenario.scenario_name,
            outcomes=outcomes,
            preference_satisfaction=pref_satisfaction,
            capacity_utilisation=cap_metrics,
            diagnostics=diagnostics,
            performance=performance,
            demographic_fairness=fairness,
        )
