"""
PMIS Allocation Explanations and Audit Report Generator
=======================================================
SIH25033: AI-Based Smart Allocation Engine for PM Internship Scheme
Produces candidate-facing decision rationales and comprehensive executive audit reports.
"""

from __future__ import annotations
from typing import Dict, List, Optional, Tuple, Sequence, Any
from dataclasses import dataclass, field

from src.allocation.schemas import (
    CandidateProfile,
    InternshipListing,
    AllocationScenario,
    MatchResult,
    AllocationRecord,
)
from src.allocation.preference_builder import PreferenceBuildResult
from src.allocation.validators import AllocationValidationReport


@dataclass
class CandidateExplanation:
    candidate_id: str
    assigned_internship_id: Optional[str]
    assigned_organization: Optional[str]
    assigned_preference_rank: Optional[int]
    quota_compartment: Optional[str]
    priority_score: Optional[float]
    compatibility_score: Optional[float]
    narrative: str
    rejection_details: List[Dict[str, Any]] = field(default_factory=list)


class ExplanationGenerator:
    """Generates transparent, auditable natural-language explanations of allocation outcomes."""

    def __init__(
        self,
        candidates: Dict[str, CandidateProfile],
        internships: Dict[str, InternshipListing],
        scenario: AllocationScenario,
    ):
        self.candidates = candidates
        self.internships = internships
        self.scenario = scenario

    def explain_candidate(
        self,
        candidate_id: str,
        result: MatchResult,
        pref_build_result: PreferenceBuildResult,
        raw_preferences: Dict[str, List[str]],
    ) -> CandidateExplanation:
        """Constructs an individual narrative explaining the candidate's matching result."""
        cand = self.candidates[candidate_id]
        assigned_int = result.allocations.get(candidate_id)

        # Retrieve allocation record if matched
        record: Optional[AllocationRecord] = None
        for r in result.allocation_records:
            if r.candidate_id == candidate_id:
                record = r
                break

        rejection_details: List[Dict[str, Any]] = []

        # 1. Check if candidate had any pruned preferences
        for p in pref_build_result.pruned_records:
            if p.candidate_id == candidate_id:
                rejection_details.append({
                    "internship_id": p.internship_id,
                    "preference_rank": p.preference_rank,
                    "stage": "PRE_MATCHING_ELIGIBILITY_FILTER",
                    "reason": "; ".join(p.rejection_reasons),
                })

        # 2. Check higher preferences that candidate applied to but was rejected from
        stated_prefs = raw_preferences.get(candidate_id, [])
        assigned_rank = record.preference_rank if record else None

        for rank_idx, int_id in enumerate(stated_prefs):
            rank = rank_idx + 1
            if assigned_rank is not None and rank >= assigned_rank:
                break  # Don't explain lower-ranked preferences than what they got

            # If already noted as pruned, skip duplicate
            if any(d["internship_id"] == int_id for d in rejection_details):
                continue

            # Look through audit logs to find why candidate was displaced/rejected
            reason_found = None
            for entry in result.audit_log:
                if entry.candidate_id == candidate_id and entry.internship_id == int_id:
                    if entry.event_type in ("REJECTION", "DISPLACEMENT"):
                        reason_found = entry.details
                        break

            rejection_details.append({
                "internship_id": int_id,
                "preference_rank": rank,
                "stage": "DEFERRED_ACCEPTANCE_ROUNDS",
                "reason": reason_found or "Capacity exhausted by applicants with higher priority scores",
            })

        # 3. Construct Narrative
        if assigned_int is not None and record is not None:
            listing = self.internships[assigned_int]
            narrative = (
                f"Candidate {candidate_id} was successfully allocated to preference #{record.preference_rank}: "
                f"'{listing.organization_name}' (Internship ID: {assigned_int}). "
                f"The allocation was awarded under the '{record.quota_compartment}' compartment based on a "
                f"composite priority score of {record.priority_score:.2f} (Compatibility Fit: {record.compatibility_score:.1f}/100"
            )
            if record.is_aspirational:
                narrative += ", including affirmative geographic weighting for Aspirational District youth"
            narrative += ")."
        else:
            narrative = (
                f"Candidate {candidate_id} was unmatched in this allocation round. "
                f"All stated preference choices were either statutorily ineligible or filled by higher-priority applicants."
            )

        return CandidateExplanation(
            candidate_id=candidate_id,
            assigned_internship_id=assigned_int,
            assigned_organization=self.internships[assigned_int].organization_name if assigned_int else None,
            assigned_preference_rank=assigned_rank,
            quota_compartment=record.quota_compartment if record else None,
            priority_score=record.priority_score if record else None,
            compatibility_score=record.compatibility_score if record else None,
            narrative=narrative,
            rejection_details=rejection_details,
        )

    def generate_market_report(
        self,
        result: MatchResult,
        validation_report: AllocationValidationReport,
    ) -> Dict[str, Any]:
        """Generates a structured executive statistical summary of the allocation run."""
        total_candidates = len(self.candidates)
        total_internships = len(self.internships)
        total_seats = sum(listing.total_openings for listing in self.internships.values())
        total_allocated = len(result.allocation_records)
        total_unmatched = len(result.unmatched_candidates)
        utilization_pct = (total_allocated / total_seats * 100.0) if total_seats > 0 else 0.0

        # Preference rank distribution
        rank_distribution: Dict[int, int] = {}
        for r in result.allocation_records:
            rank_distribution[r.preference_rank] = rank_distribution.get(r.preference_rank, 0) + 1

        avg_rank = (
            sum(r.preference_rank for r in result.allocation_records) / total_allocated
            if total_allocated > 0 else 0.0
        )
        avg_priority = (
            sum(r.priority_score for r in result.allocation_records) / total_allocated
            if total_allocated > 0 else 0.0
        )
        avg_compat = (
            sum(r.compatibility_score for r in result.allocation_records) / total_allocated
            if total_allocated > 0 else 0.0
        )

        return {
            "scenario_id": self.scenario.scenario_id,
            "scenario_name": self.scenario.scenario_name,
            "market_summary": {
                "total_candidates": total_candidates,
                "total_internships": total_internships,
                "total_available_seats": total_seats,
                "total_allocated": total_allocated,
                "total_unmatched": total_unmatched,
                "seat_utilization_pct": round(utilization_pct, 2),
                "runtime_seconds": result.runtime_seconds,
                "algorithm_rounds": result.rounds_count,
                "total_proposals": result.total_proposals,
            },
            "welfare_metrics": {
                "average_preference_rank": round(avg_rank, 2),
                "average_priority_score": round(avg_priority, 2),
                "average_compatibility_score": round(avg_compat, 2),
                "rank_distribution": rank_distribution,
            },
            "category_representation": result.category_counts,
            "audit_and_validation": {
                "is_valid": validation_report.is_valid,
                "is_stable": validation_report.is_stable,
                "uniqueness_satisfied": validation_report.uniqueness_satisfied,
                "capacity_satisfied": validation_report.capacity_satisfied,
                "eligibility_satisfied": validation_report.eligibility_satisfied,
                "rationality_satisfied": validation_report.rationality_satisfied,
                "violation_count": len(validation_report.violations),
                "blocking_pairs_count": len(validation_report.blocking_pairs),
                "violations": validation_report.violations[:10],
                "blocking_pairs": [
                    {"candidate": bp.candidate_id, "internship": bp.internship_id, "reason": bp.reason}
                    for bp in validation_report.blocking_pairs[:10]
                ],
            },
        }
