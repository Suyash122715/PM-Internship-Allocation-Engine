"""
PMIS Allocation Invariant and Stability Validator
=================================================
SIH25033: AI-Based Smart Allocation Engine for PM Internship Scheme
Verifies uniqueness, capacity, eligibility invariants, and checks for blocking pairs.
"""

from __future__ import annotations
from typing import Any, Dict, List, Optional, Set, Tuple, Sequence
from dataclasses import dataclass, field

from src.allocation.schemas import (
    CandidateProfile,
    InternshipListing,
    AllocationScenario,
    MatchResult,
    SocialCategory,
)
from src.allocation.eligibility import EligibilityEngine
from src.allocation.internship_priority import InternshipPriorityEngine, ApplicantPriority
from src.allocation.quota_policy import QuotaChoiceFunction


@dataclass
class BlockingPair:
    candidate_id: str
    internship_id: str
    reason: str


@dataclass
class AllocationValidationReport:
    is_valid: bool
    uniqueness_satisfied: bool
    capacity_satisfied: bool
    eligibility_satisfied: bool
    rationality_satisfied: bool
    is_stable: bool
    violations: List[str] = field(default_factory=list)
    blocking_pairs: List[BlockingPair] = field(default_factory=list)
    horizontal_quota_report: Optional[Dict[str, Any]] = None

    @property
    def summary(self) -> str:
        status = "PASSED" if self.is_valid and self.is_stable else "FAILED"
        return (
            f"Validation {status}: Uniqueness={self.uniqueness_satisfied}, "
            f"Capacity={self.capacity_satisfied}, Eligibility={self.eligibility_satisfied}, "
            f"Rationality={self.rationality_satisfied}, Stable={self.is_stable} "
            f"(Violations: {len(self.violations)}, Blocking Pairs: {len(self.blocking_pairs)})"
        )


class AllocationValidator:
    """Verifies all mathematical invariants and stability conditions of a matching."""

    def __init__(
        self,
        eligibility_engine: Optional[EligibilityEngine] = None,
        priority_engine: Optional[InternshipPriorityEngine] = None,
    ):
        self.eligibility_engine = eligibility_engine or EligibilityEngine()
        self.priority_engine = priority_engine or InternshipPriorityEngine()

    def validate_invariants(
        self,
        result: MatchResult,
        candidate_preferences: Dict[str, List[str]],
        candidates: Dict[str, CandidateProfile],
        internships: Dict[str, InternshipListing],
    ) -> Tuple[bool, bool, bool, bool, List[str]]:
        """Validates Uniqueness, Capacity, Eligibility, and Individual Rationality."""
        effective_internships = result.active_internships if result.active_internships else internships
        violations: List[str] = []
        uniqueness_ok = True
        capacity_ok = True
        eligibility_ok = True
        rationality_ok = True

        # 1. Uniqueness Invariant: Candidate assigned to at most 1 internship
        assigned_cands: Dict[str, int] = {}
        for cand_id, int_id in result.allocations.items():
            if int_id is not None:
                assigned_cands[cand_id] = assigned_cands.get(cand_id, 0) + 1
                if assigned_cands[cand_id] > 1:
                    uniqueness_ok = False
                    violations.append(f"Uniqueness violation: Candidate {cand_id} assigned multiple times")

        for int_id, cand_list in result.internship_allocations.items():
            if len(cand_list) != len(set(cand_list)):
                uniqueness_ok = False
                violations.append(f"Uniqueness violation: Internship {int_id} contains duplicate candidate entries")

        # 2. Capacity Invariant: Internship assigned <= total_openings
        for int_id, cand_list in result.internship_allocations.items():
            if int_id not in effective_internships:
                capacity_ok = False
                violations.append(f"Capacity violation: Unknown internship {int_id} in results")
                continue
            cap = effective_internships[int_id].total_openings
            if len(cand_list) > cap:
                capacity_ok = False
                violations.append(
                    f"Capacity violation: Internship {int_id} assigned {len(cand_list)} candidates, exceeding capacity {cap}"
                )

        # 3. Individual Rationality & Statutory Eligibility
        for cand_id, int_id in result.allocations.items():
            if int_id is None:
                continue

            if cand_id not in candidates or int_id not in effective_internships:
                eligibility_ok = False
                violations.append(f"Integrity violation: {cand_id} or {int_id} not in entity database")
                continue

            cand = candidates[cand_id]
            listing = effective_internships[int_id]

            # Statutory Eligibility
            elig = self.eligibility_engine.check_pair_eligibility(cand, listing)
            if not elig.is_eligible:
                eligibility_ok = False
                violations.append(
                    f"Eligibility violation: Assigned pair ({cand_id}, {int_id}) is ineligible: {elig.failure_reasons}"
                )

            # Individual Rationality (candidate listed internship as acceptable)
            allowed_prefs = candidate_preferences.get(cand_id, [])
            if int_id not in allowed_prefs:
                rationality_ok = False
                violations.append(
                    f"Rationality violation: Candidate {cand_id} assigned to unacceptable internship {int_id}"
                )

        return uniqueness_ok, capacity_ok, eligibility_ok, rationality_ok, violations

    def check_blocking_pairs_standard(
        self,
        result: MatchResult,
        candidate_preferences: Dict[str, List[str]],
        candidates: Dict[str, CandidateProfile],
        internships: Dict[str, InternshipListing],
        scenario: AllocationScenario,
    ) -> List[BlockingPair]:
        """
        Checks for blocking pairs under standard many-to-one Deferred Acceptance (no quotas).
        A pair (c, j) blocks if:
        1. c strictly prefers j over their assigned match mu(c).
        2. Pair is eligible.
        3. Either j has spare capacity OR j strictly prefers c over at least one of its held candidates.
        """
        blocking_pairs: List[BlockingPair] = []
        effective_internships = result.active_internships if result.active_internships else internships

        # Precompute priority scores for all held candidates
        held_priorities: Dict[str, List[ApplicantPriority]] = {}
        for int_id, cand_list in result.internship_allocations.items():
            listing = effective_internships[int_id]
            h_list: List[ApplicantPriority] = []
            for c in cand_list:
                if c not in candidates:
                    continue
                cand = candidates[c]
                prefs = candidate_preferences.get(c, [])
                rank = prefs.index(int_id) + 1 if int_id in prefs else 5
                p = self.priority_engine.compute_priority_score(cand, listing, rank, scenario)
                h_list.append(p)
            # Sort ascending so held_priorities[0] is the lowest priority held candidate
            h_list.sort(key=lambda x: (x.priority_score, x.tie_breaker))
            held_priorities[int_id] = h_list

        # Check each candidate against all internships they strictly prefer to their assigned match
        for cand_id, assigned_int in result.allocations.items():
            if cand_id not in candidates:
                continue
            cand = candidates[cand_id]
            prefs = candidate_preferences.get(cand_id, [])

            # Find preferred internships
            if assigned_int is None:
                preferred_ints = list(prefs)
            elif assigned_int in prefs:
                curr_idx = prefs.index(assigned_int)
                preferred_ints = prefs[:curr_idx]
            else:
                preferred_ints = []

            for int_id in preferred_ints:
                listing = effective_internships[int_id]
                cap = listing.total_openings
                current_held = result.internship_allocations.get(int_id, [])

                rank = prefs.index(int_id) + 1
                c_priority = self.priority_engine.compute_priority_score(cand, listing, rank, scenario)

                # Check statutory eligibility
                if not self.eligibility_engine.check_pair_eligibility(cand, listing).is_eligible:
                    continue

                # Check minimum cutoff
                if c_priority.compatibility_score < scenario.min_compatibility_cutoff:
                    continue

                # Case A: Internship has spare capacity
                if len(current_held) < cap:
                    blocking_pairs.append(
                        BlockingPair(
                            candidate_id=cand_id,
                            internship_id=int_id,
                            reason=f"Candidate prefers {int_id} and {int_id} has unfilled capacity ({len(current_held)}/{cap})",
                        )
                    )
                    break  # Found highest blocking pair for this candidate

                # Case B: Internship is full, but c has higher priority than lowest held candidate
                if not held_priorities.get(int_id):
                    continue
                lowest_held = held_priorities[int_id][0]
                if (c_priority.priority_score, c_priority.tie_breaker) > (
                    lowest_held.priority_score,
                    lowest_held.tie_breaker,
                ):
                    blocking_pairs.append(
                        BlockingPair(
                            candidate_id=cand_id,
                            internship_id=int_id,
                            reason=(
                                f"Candidate priority ({c_priority.priority_score:.4f}) exceeds "
                                f"lowest held candidate {lowest_held.candidate_id} ({lowest_held.priority_score:.4f})"
                            ),
                        )
                    )
                    break

        return blocking_pairs

    def check_blocking_pairs_quota(
        self,
        result: MatchResult,
        candidate_preferences: Dict[str, List[str]],
        candidates: Dict[str, CandidateProfile],
        internships: Dict[str, InternshipListing],
        scenario: AllocationScenario,
    ) -> List[BlockingPair]:
        """
        Checks for blocking pairs under Quota-Extended Choice Function:
        (c, j) blocks if j >_c mu(c) AND c in Ch_j(mu(j) union {c}).
        """
        blocking_pairs: List[BlockingPair] = []
        effective_internships = result.active_internships if result.active_internships else internships

        for cand_id, assigned_int in result.allocations.items():
            if cand_id not in candidates:
                continue
            cand = candidates[cand_id]
            prefs = candidate_preferences.get(cand_id, [])

            if assigned_int is None:
                preferred_ints = list(prefs)
            elif assigned_int in prefs:
                curr_idx = prefs.index(assigned_int)
                preferred_ints = prefs[:curr_idx]
            else:
                preferred_ints = []

            for int_id in preferred_ints:
                listing = effective_internships[int_id]
                current_held = list(result.internship_allocations.get(int_id, []))

                rank = prefs.index(int_id) + 1
                c_priority = self.priority_engine.compute_priority_score(cand, listing, rank, scenario)

                # Check statutory eligibility
                if not self.eligibility_engine.check_pair_eligibility(cand, listing).is_eligible:
                    continue

                if c_priority.compatibility_score < scenario.min_compatibility_cutoff:
                    continue

                # Build candidate priority pool for mu(j) union {c}
                test_pool: Dict[str, ApplicantPriority] = {cand_id: c_priority}
                for held_id in current_held:
                    held_cand = candidates[held_id]
                    held_prefs = candidate_preferences.get(held_id, [])
                    held_rank = held_prefs.index(int_id) + 1 if int_id in held_prefs else 5
                    p = self.priority_engine.compute_priority_score(held_cand, listing, held_rank, scenario)
                    test_pool[held_id] = p

                choice = QuotaChoiceFunction.select_cohort(
                    test_pool,
                    candidates,
                    listing,
                    enforce_horizontal=scenario.enforce_horizontal_reservations,
                )
                if cand_id in choice.selected_candidates:
                    blocking_pairs.append(
                        BlockingPair(
                            candidate_id=cand_id,
                            internship_id=int_id,
                            reason=f"Candidate c would be selected by {int_id}'s quota choice function over current cohort",
                        )
                    )
                    break

        return blocking_pairs

    def validate_full_matching(
        self,
        result: MatchResult,
        candidate_preferences: Dict[str, List[str]],
        candidates: Dict[str, CandidateProfile],
        internships: Dict[str, InternshipListing],
        scenario: AllocationScenario,
        is_quota_mode: bool = False,
    ) -> AllocationValidationReport:
        """Executes full audit of invariants and stability."""
        effective_internships = result.active_internships if result.active_internships else internships
        uniq, cap, elig, rat, violations = self.validate_invariants(
            result, candidate_preferences, candidates, effective_internships
        )

        if is_quota_mode:
            blocking = self.check_blocking_pairs_quota(
                result, candidate_preferences, candidates, effective_internships, scenario
            )
        else:
            blocking = self.check_blocking_pairs_standard(
                result, candidate_preferences, candidates, effective_internships, scenario
            )

        is_valid = uniq and cap and elig and rat and len(violations) == 0
        is_stable = len(blocking) == 0

        return AllocationValidationReport(
            is_valid=is_valid,
            uniqueness_satisfied=uniq,
            capacity_satisfied=cap,
            eligibility_satisfied=elig,
            rationality_satisfied=rat,
            is_stable=is_stable,
            violations=violations,
            blocking_pairs=blocking,
            horizontal_quota_report=result.horizontal_quota_audit or None,
        )
