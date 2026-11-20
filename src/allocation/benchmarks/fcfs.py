"""
PMIS Matching Mechanism Benchmark: First-Come-First-Served (FCFS)
=================================================================
SIH25033: AI-Based Smart Allocation Engine for PM Internship Scheme
Implements naive sequential portal matching: candidates are processed in a deterministic
arrival order and immediately assigned to their highest-ranked available opening.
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


class FirstComeFirstServedEngine(MatchingMechanism):
    """
    First-Come-First-Served (FCFS) Matching Engine.

    Operational Logic:
    1. Candidates are queued in deterministic arrival order (sorted candidate_id by default,
       representing portal application timestamp order).
    2. Each candidate is sequentially evaluated across their submitted preference list:
       o_(1) > o_(2) > ... > o_(k).
    3. The candidate is assigned to the FIRST internship on their list that:
       a) Passes statutory eligibility (age, income, education tier, premier institute veto).
       b) Meets minimum compatibility cutoff (S_ij >= cutoff).
       c) Has remaining unfilled capacity (len(assigned) < total_openings).
    4. Once assigned, the allocation is immediate, final, and irrevocable (no displacement).
    5. If all choices are full or ineligible, the candidate remains unallocated.

    Key Properties:
    - Non-stable: Creates extensive blocking pairs (justified envy by later high-merit candidates).
    - Arrival-dependent: Highly unfair to qualified applicants arriving later in the queue.
    - Quota-blind: Does not partition capacity by social category or reserve floors.
    """

    def __init__(
        self,
        priority_engine: Optional[InternshipPriorityEngine] = None,
        eligibility_engine: Optional[EligibilityEngine] = None,
        arrival_order: Optional[Sequence[str]] = None,
    ):
        super().__init__(
            mechanism_id="fcfs",
            name="First-Come-First-Served (FCFS)",
            description="Sequential arrival-order matching without displacement or affirmative quotas.",
            uses_preferences=True,
            uses_quotas=False,
            priority_engine=priority_engine,
            eligibility_engine=eligibility_engine,
        )
        self.arrival_order = list(arrival_order) if arrival_order is not None else None

    def run_matching(
        self,
        candidate_preferences: Dict[str, List[str]],
        candidates: Dict[str, CandidateProfile],
        internships: Dict[str, InternshipListing],
        scenario: AllocationScenario,
    ) -> MatchResult:
        start_time = time.perf_counter()

        # Deterministic queue ordering: explicit arrival order if provided, else sorted candidate_ids
        if self.arrival_order is not None:
            queue = [c for c in self.arrival_order if c in candidates]
            # Append any missing candidates sorted
            missing = sorted([c for c in candidates if c not in queue])
            queue.extend(missing)
        else:
            queue = sorted(list(candidates.keys()))

        allocations: Dict[str, Optional[str]] = {c: None for c in candidates}
        internship_allocations: Dict[str, List[str]] = {j: [] for j in internships}
        capacities: Dict[str, int] = {j: internships[j].total_openings for j in internships}
        allocation_records: List[AllocationRecord] = []
        audit_log: List[AuditLogEntry] = []
        step_counter = 0

        for cand_id in queue:
            cand = candidates[cand_id]
            prefs = candidate_preferences.get(cand_id, [])

            for rank_idx, int_id in enumerate(prefs):
                if int_id not in internships:
                    continue
                listing = internships[int_id]

                # Check available capacity
                if len(internship_allocations[int_id]) >= capacities[int_id]:
                    continue

                # Check statutory eligibility
                elig = self.eligibility_engine.check_pair_eligibility(cand, listing)
                if not elig.is_eligible:
                    continue

                # Check compatibility cutoff
                pref_rank = rank_idx + 1
                p = self.priority_engine.compute_priority_score(cand, listing, pref_rank, scenario)
                if p.compatibility_score < scenario.min_compatibility_cutoff:
                    continue

                # Allocate immediately
                allocations[cand_id] = int_id
                internship_allocations[int_id].append(cand_id)

                step_counter += 1
                allocation_records.append(
                    AllocationRecord(
                        candidate_id=cand_id,
                        internship_id=int_id,
                        preference_rank=pref_rank,
                        priority_score=p.priority_score,
                        compatibility_score=p.compatibility_score,
                        quota_compartment="FCFS_OPEN",
                        is_aspirational=cand.is_aspirational_district,
                    )
                )

                audit_log.append(
                    AuditLogEntry(
                        step=step_counter,
                        round_num=1,
                        event_type="FCFS_ALLOCATION",
                        candidate_id=cand_id,
                        internship_id=int_id,
                        details=(
                            f"FCFS: Candidate {cand_id} assigned to choice #{pref_rank} '{int_id}' "
                            f"(Comp: {p.compatibility_score:.2f}, Capacity: {len(internship_allocations[int_id])}/{capacities[int_id]})"
                        ),
                    )
                )
                break  # Stop checking further preferences for this candidate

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
