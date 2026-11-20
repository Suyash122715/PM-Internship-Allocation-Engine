"""
PMIS Quota-Aware Choice Function and Quota-Extended Deferred Acceptance
=======================================================================
SIH25033: AI-Based Smart Allocation Engine for PM Internship Scheme
Implements vertical reservation compartments (Open-Merit-First) with mathematical stability.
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
    SocialCategory,
)
from src.allocation.internship_priority import InternshipPriorityEngine, ApplicantPriority


@dataclass(frozen=True)
class QuotaBreakdown:
    open_merit: int
    category_quotas: Dict[str, int]
    total_capacity: int


@dataclass
class ChoiceFunctionResult:
    selected_candidates: Dict[str, str]  # candidate_id -> assigned compartment ('GEN', 'OBC_NCL', etc.)
    rejected_candidates: List[str]
    unfilled_reserved_seats: Dict[str, int]  # category -> count of unfilled seats


class QuotaChoiceFunction:
    """
    Evaluates choice set under Open-Merit-First Vertical Reservation (Indra Sawhney doctrine).
    Guarantees:
    - Open merit seats filled first strictly by priority score across all candidates.
    - Candidates from reserved categories qualifying on open merit do not deplete reserved quotas.
    - Satisfies Substitutability and the Law of Aggregate Demand (Hafalir et al., 2013).
    """

    @staticmethod
    def extract_quotas(internship: InternshipListing) -> QuotaBreakdown:
        """Parses and balances category quotas against total physical openings."""
        raw_quotas = internship.social_category_quotas or {}
        normalized_quotas: Dict[str, int] = {}
        for cat, count in raw_quotas.items():
            norm_cat = SocialCategory.normalize(cat)
            normalized_quotas[norm_cat] = int(count)

        total_cap = internship.total_openings
        gen_seats = normalized_quotas.get(SocialCategory.GEN.value, 0)
        reserved_sum = sum(v for k, v in normalized_quotas.items() if k != SocialCategory.GEN.value)

        # If GEN is not explicitly specified or capacity exceeds sum, balance with GEN
        if gen_seats + reserved_sum < total_cap:
            gen_seats = total_cap - reserved_sum
            normalized_quotas[SocialCategory.GEN.value] = gen_seats
        elif gen_seats + reserved_sum > total_cap:
            # Scale down proportionally if quotas exceed capacity
            scale = total_cap / float(gen_seats + reserved_sum)
            for k in list(normalized_quotas.keys()):
                normalized_quotas[k] = int(normalized_quotas[k] * scale)
            gen_seats = total_cap - sum(v for k, v in normalized_quotas.items() if k != SocialCategory.GEN.value)
            normalized_quotas[SocialCategory.GEN.value] = max(0, gen_seats)

        return QuotaBreakdown(
            open_merit=normalized_quotas.get(SocialCategory.GEN.value, 0),
            category_quotas={k: v for k, v in normalized_quotas.items() if k != SocialCategory.GEN.value},
            total_capacity=total_cap,
        )

    @classmethod
    def select_cohort(
        cls,
        candidate_pool: Dict[str, ApplicantPriority],
        candidates: Dict[str, CandidateProfile],
        internship: InternshipListing,
    ) -> ChoiceFunctionResult:
        """
        Executes the choice function over an applicant pool.
        
        Order of allocation:
        1. Open Merit: Top candidates by priority score regardless of category.
        2. Reserved Compartments: Top candidates of each category from the remaining pool.
        """
        quota_info = cls.extract_quotas(internship)
        
        # Sort entire pool descending by priority score and tie-breaker
        sorted_pool = sorted(
            candidate_pool.values(),
            key=lambda x: (x.priority_score, x.tie_breaker),
            reverse=True,
        )

        selected: Dict[str, str] = {}
        pool_remaining = list(sorted_pool)

        # Stage 1: Fill Open Merit (GEN) seats
        open_seats = quota_info.open_merit
        open_admitted = pool_remaining[:open_seats]
        for p in open_admitted:
            selected[p.candidate_id] = SocialCategory.GEN.value

        pool_remaining = pool_remaining[open_seats:]

        # Stage 2: Fill Reserved Compartments
        unfilled_reserved: Dict[str, int] = {}
        for cat, target_seats in quota_info.category_quotas.items():
            if target_seats <= 0:
                continue
            # Filter remaining candidates who match this category
            cat_candidates = [
                p for p in pool_remaining
                if SocialCategory.normalize(candidates[p.candidate_id].social_category) == cat
            ]

            admitted_cat = cat_candidates[:target_seats]
            for p in admitted_cat:
                selected[p.candidate_id] = cat
                pool_remaining.remove(p)

            shortfall = target_seats - len(admitted_cat)
            if shortfall > 0:
                unfilled_reserved[cat] = shortfall

        # Remaining candidates in pool are rejected
        rejected = [p.candidate_id for p in pool_remaining]

        return ChoiceFunctionResult(
            selected_candidates=selected,
            rejected_candidates=rejected,
            unfilled_reserved_seats=unfilled_reserved,
        )


class QuotaDeferredAcceptanceEngine:
    """
    Quota-Extended Many-to-One Candidate-Proposing Deferred Acceptance Algorithm.
    Incorporates vertical category compartments with provable stability.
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
        """Executes Quota-Extended Deferred Acceptance."""
        start_time = time.perf_counter()

        # Precompute priority scores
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

        # Held candidates: internship_id -> Dict[candidate_id, ApplicantPriority]
        held: Dict[str, Dict[str, ApplicantPriority]] = {j: {} for j in internships}
        assigned_compartments: Dict[str, Dict[str, str]] = {j: {} for j in internships}

        next_pref_idx: Dict[str, int] = {c: 0 for c in candidates}
        unmatched_queue: deque[str] = deque(
            [c for c in candidate_preferences if len(candidate_preferences[c]) > 0]
        )

        audit_log: List[AuditLogEntry] = []
        step_counter = 0
        round_counter = 0
        total_proposals = 0

        while unmatched_queue:
            round_counter += 1
            proposing_this_round: List[str] = []
            while unmatched_queue:
                proposing_this_round.append(unmatched_queue.popleft())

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

            for int_id, new_proposers in proposals_by_internship.items():
                if int_id not in internships:
                    for c in new_proposers:
                        if next_pref_idx[c] < len(candidate_preferences[c]):
                            unmatched_queue.append(c)
                    continue

                listing = internships[int_id]
                current_pool: Dict[str, ApplicantPriority] = dict(held[int_id])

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
                                details=f"Compatibility score {p.compatibility_score} below cutoff",
                            )
                        )
                        if next_pref_idx[c] < len(candidate_preferences[c]):
                            unmatched_queue.append(c)
                    else:
                        current_pool[c] = p

                # Apply Choice Function with Quotas
                if scenario.enforce_social_reservations:
                    choice_res = QuotaChoiceFunction.select_cohort(current_pool, candidates, listing)
                else:
                    # Fallback to standard open merit
                    sorted_p = sorted(
                        current_pool.values(),
                        key=lambda x: (x.priority_score, x.tie_breaker),
                        reverse=True,
                    )
                    top_k = sorted_p[:listing.total_openings]
                    choice_res = ChoiceFunctionResult(
                        selected_candidates={p.candidate_id: SocialCategory.GEN.value for p in top_k},
                        rejected_candidates=[p.candidate_id for p in sorted_p[listing.total_openings:]],
                        unfilled_reserved_seats={},
                    )

                # Update state
                new_held: Dict[str, ApplicantPriority] = {}
                for c, comp in choice_res.selected_candidates.items():
                    new_held[c] = current_pool[c]
                    assigned_compartments[int_id][c] = comp
                    if c in new_proposers:
                        step_counter += 1
                        audit_log.append(
                            AuditLogEntry(
                                step=step_counter,
                                round_num=round_counter,
                                event_type="TENTATIVE_HOLD",
                                candidate_id=c,
                                internship_id=int_id,
                                details=f"Held under quota compartment '{comp}'",
                            )
                        )

                for c in choice_res.rejected_candidates:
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
                            details="Displaced/rejected under quota choice function evaluation",
                        )
                    )
                    if next_pref_idx[c] < len(candidate_preferences[c]):
                        unmatched_queue.append(c)

                held[int_id] = new_held

        # Finalize Allocations
        allocations: Dict[str, Optional[str]] = {c: None for c in candidates}
        internship_allocations: Dict[str, List[str]] = {j: [] for j in internships}
        allocation_records: List[AllocationRecord] = []
        category_counts: Dict[str, int] = {}

        for int_id, cand_dict in held.items():
            for cand_id, p in cand_dict.items():
                allocations[cand_id] = int_id
                internship_allocations[int_id].append(cand_id)
                comp = assigned_compartments[int_id].get(cand_id, "GEN")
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
                        quota_compartment=comp,
                        is_aspirational=p.is_aspirational,
                    )
                )

        unmatched = [c for c, j in allocations.items() if j is None]
        vacant_seats = {j: internships[j].total_openings - len(internship_allocations[j]) for j in internships}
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
