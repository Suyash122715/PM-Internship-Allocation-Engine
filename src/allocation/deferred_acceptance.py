"""
PMIS Candidate-Proposing Deferred Acceptance Matching Engine
============================================================
SIH25033: AI-Based Smart Allocation Engine for PM Internship Scheme
Implements Many-to-One Deferred Acceptance (Gale–Shapley) with complete audit logging.
"""

from __future__ import annotations
import time
from collections import deque
from typing import Dict, List, Optional, Set, Tuple, Sequence
from dataclasses import dataclass, field

from src.allocation.schemas import (
    CandidateProfile,
    InternshipListing,
    AllocationScenario,
    AllocationRecord,
    AuditLogEntry,
    MatchResult,
)
from src.allocation.internship_priority import InternshipPriorityEngine, ApplicantPriority


class DeferredAcceptanceEngine:
    """
    Standard Many-to-One Candidate-Proposing Deferred Acceptance Algorithm.
    Guarantees:
    - Candidate optimality within the stable set.
    - Strict capacity enforcement (|assigned| <= capacity).
    - Strict uniqueness (each candidate assigned to at most 1 internship).
    - Termination in finite steps.
    - 100% deterministic reproducibility given the same random seed.
    """

    def __init__(self, priority_engine: Optional[InternshipPriorityEngine] = None):
        self.priority_engine = priority_engine or InternshipPriorityEngine()

    def run_matching(
        self,
        candidate_preferences: Dict[str, List[str]],
        candidates: Dict[str, CandidateProfile],
        internships: Dict[str, InternshipListing],
        scenario: AllocationScenario,
    ) -> MatchResult:
        """
        Executes candidate-proposing Gale-Shapley Deferred Acceptance.

        Args:
            candidate_preferences: Clean, pruned dict mapping candidate_id to list of acceptable internship_ids.
            candidates: Dict of CandidateProfile objects.
            internships: Dict of InternshipListing objects.
            scenario: Configuration scenario with weights, quotas, and cutoffs.

        Returns:
            MatchResult containing assignments, audit logs, and metrics.
        """
        start_time = time.perf_counter()

        # 1. Pre-calculate priority scores for all candidate-internship pairs that appear in preferences
        # Key: (internship_id, candidate_id) -> ApplicantPriority
        priority_cache: Dict[Tuple[str, str], ApplicantPriority] = {}
        for cand_id, int_list in candidate_preferences.items():
            if cand_id not in candidates:
                continue
            cand = candidates[cand_id]
            for rank_idx, int_id in enumerate(int_list):
                if int_id not in internships:
                    continue
                listing = internships[int_id]
                pref_rank = rank_idx + 1
                p = self.priority_engine.compute_priority_score(cand, listing, pref_rank, scenario)
                priority_cache[(int_id, cand_id)] = p

        # 2. Tracking structures
        # Held candidates per internship: internship_id -> Dict[candidate_id, ApplicantPriority]
        held: Dict[str, Dict[str, ApplicantPriority]] = {j: {} for j in internships}
        capacities: Dict[str, int] = {j: internships[j].total_openings for j in internships}

        # Proposal queue: index of the next internship the candidate will propose to
        next_pref_idx: Dict[str, int] = {c: 0 for c in candidates}

        # Unmatched queue containing candidates who can propose
        unmatched_queue: deque[str] = deque(
            [c for c in candidate_preferences if len(candidate_preferences[c]) > 0]
        )

        audit_log: List[AuditLogEntry] = []
        step_counter = 0
        round_counter = 0
        total_proposals = 0

        # 3. Main Deferred Acceptance Loop
        while unmatched_queue:
            round_counter += 1
            # Current cohort of proposing candidates for this round
            proposing_this_round: List[str] = []
            while unmatched_queue:
                proposing_this_round.append(unmatched_queue.popleft())

            # Batch proposals by target internship
            proposals_by_internship: Dict[str, List[str]] = {}
            for cand_id in proposing_this_round:
                idx = next_pref_idx[cand_id]
                prefs = candidate_preferences[cand_id]

                if idx < len(prefs):
                    target_int = prefs[idx]
                    next_pref_idx[cand_id] += 1
                    total_proposals += 1
                    proposals_by_internship.setdefault(target_int, []).append(cand_id)

                    step_counter += 1
                    audit_log.append(
                        AuditLogEntry(
                            step=step_counter,
                            round_num=round_counter,
                            event_type="PROPOSAL",
                            candidate_id=cand_id,
                            internship_id=target_int,
                            details=f"Candidate proposed to preference rank {idx + 1}",
                        )
                    )

            # Each receiving internship evaluates incoming proposals alongside current holds
            for int_id, new_proposers in proposals_by_internship.items():
                if int_id not in internships:
                    # Invalid internship; immediately reject all
                    for c in new_proposers:
                        if next_pref_idx[c] < len(candidate_preferences[c]):
                            unmatched_queue.append(c)
                    continue

                cap = capacities[int_id]
                current_pool: Dict[str, ApplicantPriority] = dict(held[int_id])

                # Add new proposals that satisfy the minimum cutoff
                for c in new_proposers:
                    p = priority_cache.get((int_id, c))
                    if p is None:
                        continue
                    if p.compatibility_score < scenario.min_compatibility_cutoff:
                        step_counter += 1
                        audit_log.append(
                            AuditLogEntry(
                                step=step_counter,
                                round_num=round_counter,
                                event_type="REJECTION",
                                candidate_id=c,
                                internship_id=int_id,
                                details=(
                                    f"Compatibility score {p.compatibility_score} below scenario cutoff "
                                    f"{scenario.min_compatibility_cutoff}"
                                ),
                            )
                        )
                        # Re-enqueue if they have remaining preferences
                        if next_pref_idx[c] < len(candidate_preferences[c]):
                            unmatched_queue.append(c)
                    else:
                        current_pool[c] = p

                # If pool fits within capacity, retain all
                if len(current_pool) <= cap:
                    for c in new_proposers:
                        if c in current_pool:
                            step_counter += 1
                            audit_log.append(
                                AuditLogEntry(
                                    step=step_counter,
                                    round_num=round_counter,
                                    event_type="TENTATIVE_HOLD",
                                    candidate_id=c,
                                    internship_id=int_id,
                                    details=f"Tentatively held within capacity ({len(current_pool)}/{cap})",
                                )
                            )
                    held[int_id] = current_pool
                else:
                    # Pool exceeds capacity: sort candidates descending by (priority_score, tie_breaker)
                    sorted_pool = sorted(
                        current_pool.items(),
                        key=lambda item: (item[1].priority_score, item[1].tie_breaker),
                        reverse=True,
                    )

                    new_held = dict(sorted_pool[:cap])
                    rejected = sorted_pool[cap:]

                    # Process tentative holds and rejections
                    for c, p in sorted_pool[:cap]:
                        if c in new_proposers:
                            step_counter += 1
                            audit_log.append(
                                AuditLogEntry(
                                    step=step_counter,
                                    round_num=round_counter,
                                    event_type="TENTATIVE_HOLD",
                                    candidate_id=c,
                                    internship_id=int_id,
                                    details=f"Tentatively held by priority ranking ({p.priority_score:.4f})",
                                )
                            )

                    for c, p in rejected:
                        was_held = c in held[int_id]
                        event = "DISPLACEMENT" if was_held else "REJECTION"
                        step_counter += 1
                        audit_log.append(
                            AuditLogEntry(
                                step=step_counter,
                                round_num=round_counter,
                                event_type=event,
                                candidate_id=c,
                                internship_id=int_id,
                                details=(
                                    f"Displaced/rejected due to capacity limit ({cap}). "
                                    f"Score: {p.priority_score:.4f}, Cutoff: {sorted_pool[cap-1][1].priority_score:.4f}"
                                ),
                            )
                        )
                        # Candidate is now unmatched; can propose to next preference if available
                        if next_pref_idx[c] < len(candidate_preferences[c]):
                            unmatched_queue.append(c)

                    held[int_id] = new_held

        # 4. Finalize Allocations
        allocations: Dict[str, Optional[str]] = {c: None for c in candidates}
        internship_allocations: Dict[str, List[str]] = {j: [] for j in internships}
        allocation_records: List[AllocationRecord] = []
        category_counts: Dict[str, int] = {}

        for int_id, cand_dict in held.items():
            for cand_id, p in cand_dict.items():
                allocations[cand_id] = int_id
                internship_allocations[int_id].append(cand_id)
                cand = candidates[cand_id]
                cat = cand.social_category
                category_counts[cat] = category_counts.get(cat, 0) + 1

                allocation_records.append(
                    AllocationRecord(
                        candidate_id=cand_id,
                        internship_id=int_id,
                        preference_rank=p.preference_rank,
                        priority_score=p.priority_score,
                        compatibility_score=p.compatibility_score,
                        quota_compartment="OPEN_MERIT",
                        is_aspirational=p.is_aspirational,
                    )
                )

        unmatched = [c for c, j in allocations.items() if j is None]
        vacant_seats = {j: capacities[j] - len(internship_allocations[j]) for j in internships}
        runtime_sec = time.perf_counter() - start_time

        return MatchResult(
            allocations=allocations,
            internship_allocations=internship_allocations,
            allocation_records=allocation_records,
            unmatched_candidates=unmatched,
            vacant_seats=vacant_seats,
            audit_log=audit_log,
            runtime_seconds=round(runtime_sec, 4),
            rounds_count=round_counter,
            total_proposals=total_proposals,
            category_counts=category_counts,
        )
