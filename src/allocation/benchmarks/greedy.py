"""
PMIS Matching Mechanism Benchmark: Global Greedy Compatibility Matching
========================================================================
SIH25033: AI-Based Smart Allocation Engine for PM Internship Scheme
Implements one-sided global greedy matching: candidate-internship pairs are ranked
globally in descending order of compatibility score and allocated iteratively.
"""

from __future__ import annotations
import time
from typing import Dict, List, Optional, Tuple, Sequence
from datetime import datetime, timezone

from src.allocation.schemas import (
    CandidateProfile,
    InternshipListing,
    AllocationScenario,
    MatchResult,
    AllocationRecord,
    AuditLogEntry,
)
from src.allocation.internship_priority import (
    InternshipPriorityEngine,
    ApplicantPriority,
)
from src.allocation.eligibility import EligibilityEngine
from src.allocation.benchmarks.base import MatchingMechanism


class GreedyCompatibilityEngine(MatchingMechanism):
    """
    Global Greedy Compatibility Matching Engine.

    Operational Logic:
    1. Collects all acceptable, statutorily eligible candidate-internship pairs (c_i, o_j)
       where o_j in candidate_preferences[c_i].
    2. Computes compatibility score S(c_i, o_j) and deterministic tie-breaker tau(c_i, o_j)
       for each pair.
    3. Sorts all pairs globally descending:
       sort_key = (S(c_i, o_j), tau(c_i, o_j)).
    4. Iteratively allocates pairs:
       - If c_i is not yet allocated AND o_j has unfilled physical capacity:
         c_i is assigned to o_j.
         c_i is marked as allocated (cannot receive any subsequent internship).
         o_j capacity is decremented.
       - Otherwise, the pair is skipped.

    Key Properties:
    - High aggregate compatibility: Maximizes the sum of compatibility scores locally.
    - Preference-blind: Ignores candidate preference ordering (e.g. a pair with score 92 at
      preference rank 5 is preferred over a pair with score 90 at preference rank 1).
    - Severe justified envy: Yields widespread blocking pairs.
    - Quota-blind: Fails to enforce vertical affirmative action compartments.
    """

    def __init__(
        self,
        priority_engine: Optional[InternshipPriorityEngine] = None,
        eligibility_engine: Optional[EligibilityEngine] = None,
    ):
        super().__init__(
            mechanism_id="greedy",
            name="Global Greedy Compatibility Matching",
            description="Global score-maximizing matching without candidate preference ordering or quotas.",
            uses_preferences=False,  # Uses acceptable choices as candidate domain, but ignores preference rank
            uses_quotas=False,
            priority_engine=priority_engine,
            eligibility_engine=eligibility_engine,
        )

    def run_matching(
        self,
        candidate_preferences: Dict[str, List[str]],
        candidates: Dict[str, CandidateProfile],
        internships: Dict[str, InternshipListing],
        scenario: AllocationScenario,
    ) -> MatchResult:
        start_time = time.perf_counter()

        capacities: Dict[str, int] = {j: internships[j].total_openings for j in internships}

        # 1. Build and score all eligible candidate-internship pairs
        pair_pool: List[Tuple[float, int, str, str, int]] = []
        # Structure: (compatibility_score, tie_breaker, candidate_id, internship_id, preference_rank)

        for cand_id, prefs in candidate_preferences.items():
            if cand_id not in candidates:
                continue
            cand = candidates[cand_id]

            for rank_idx, int_id in enumerate(prefs):
                if int_id not in internships:
                    continue
                listing = internships[int_id]

                # Statutory eligibility
                elig = self.eligibility_engine.check_pair_eligibility(cand, listing)
                if not elig.is_eligible:
                    continue

                pref_rank = rank_idx + 1
                p = self.priority_engine.compute_priority_score(cand, listing, pref_rank, scenario)
                if p.compatibility_score < scenario.min_compatibility_cutoff:
                    continue

                pair_pool.append(
                    (p.compatibility_score, p.tie_breaker, cand_id, int_id, pref_rank)
                )

        # 2. Sort pairs globally descending by compatibility score, then descending by deterministic tie-breaker
        pair_pool.sort(key=lambda x: (x[0], x[1]), reverse=True)

        # 3. Greedy sequential assignment
        allocations: Dict[str, Optional[str]] = {c: None for c in candidates}
        internship_allocations: Dict[str, List[str]] = {j: [] for j in internships}
        allocation_records: List[AllocationRecord] = []
        audit_log: List[AuditLogEntry] = []
        step_counter = 0

        for comp_score, tie_breaker, cand_id, int_id, pref_rank in pair_pool:
            # Candidate uniqueness check
            if allocations[cand_id] is not None:
                continue

            # Capacity check
            if len(internship_allocations[int_id]) >= capacities[int_id]:
                continue

            # Assign
            allocations[cand_id] = int_id
            internship_allocations[int_id].append(cand_id)

            cand = candidates[cand_id]
            step_counter += 1
            allocation_records.append(
                AllocationRecord(
                    candidate_id=cand_id,
                    internship_id=int_id,
                    preference_rank=pref_rank,
                    priority_score=comp_score,
                    compatibility_score=comp_score,
                    quota_compartment="GREEDY_OPEN",
                    is_aspirational=cand.is_aspirational_district,
                )
            )

            audit_log.append(
                AuditLogEntry(
                    step=step_counter,
                    round_num=1,
                    event_type="GREEDY_ALLOCATION",
                    candidate_id=cand_id,
                    internship_id=int_id,
                    details=(
                        f"Greedy: Candidate {cand_id} assigned to '{int_id}' (Score: {comp_score:.2f}, "
                        f"Pref Rank: #{pref_rank}, Held: {len(internship_allocations[int_id])}/{capacities[int_id]})"
                    ),
                )
            )

        unmatched = [c for c, j in allocations.items() if j is None]
        vacant = {j: capacities[j] - len(internship_allocations[j]) for j in internships}

        runtime = round(time.perf_counter() - start_time, 6)

        return MatchResult(
            allocations=allocations,
            internship_allocations=internship_allocations,
            allocation_records=allocation_records,
            unmatched_candidates=unmatched,
            vacant_seats=vacant,
            audit_log=audit_log,
            runtime_seconds=runtime,
            rounds_count=1,
            total_proposals=step_counter,
            category_counts={
                cat: sum(1 for c, j in allocations.items() if j is not None and candidates[c].social_category == cat)
                for cat in {candidates[c].social_category for c in candidates}
            },
            active_internships=internships,
        )
