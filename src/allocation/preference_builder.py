"""
PMIS Candidate Preference Builder
=================================
SIH25033: AI-Based Smart Allocation Engine for PM Internship Scheme
Extracts, validates, and prunes candidate preference rankings ensuring zero ineligible options.
"""

from __future__ import annotations
from typing import Dict, List, Optional, Tuple, Sequence
from dataclasses import dataclass, field

from src.allocation.schemas import CandidateProfile, InternshipListing, CandidatePreference
from src.allocation.eligibility import EligibilityEngine, EligibilityResult


@dataclass
class PrunedPreferenceRecord:
    candidate_id: str
    internship_id: str
    preference_rank: int
    rejection_reasons: Tuple[str, ...]


@dataclass
class PreferenceBuildResult:
    candidate_preferences: Dict[str, List[str]]  # candidate_id -> list of acceptable internship_ids
    pruned_records: List[PrunedPreferenceRecord] = field(default_factory=list)
    total_raw_preferences: int = 0
    total_accepted_preferences: int = 0
    total_pruned_preferences: int = 0


class PreferenceBuilder:
    """Constructs strict candidate preference lists with statutory eligibility pruning."""

    def __init__(self, eligibility_engine: Optional[EligibilityEngine] = None):
        self.eligibility_engine = eligibility_engine or EligibilityEngine()

    def build_preferences(
        self,
        raw_preferences: Sequence[CandidatePreference],
        candidates: Dict[str, CandidateProfile],
        internships: Dict[str, InternshipListing],
        max_choices: int = 5,
    ) -> PreferenceBuildResult:
        """
        Builds validated, pruned preference lists for all candidates.
        
        Args:
            raw_preferences: Stated preferences with preference_rank (1 to 5).
            candidates: Dict mapping candidate_id to CandidateProfile.
            internships: Dict mapping internship_id to InternshipListing.
            max_choices: Statutory limit on applications (default 5, RULE-11).
            
        Returns:
            PreferenceBuildResult containing clean candidate_preferences dict and pruning audit records.
        """
        # Group raw preferences by candidate
        cand_raw: Dict[str, List[CandidatePreference]] = {}
        for pref in raw_preferences:
            cand_raw.setdefault(pref.candidate_id, []).append(pref)

        candidate_preferences: Dict[str, List[str]] = {}
        pruned_records: List[PrunedPreferenceRecord] = []
        total_raw = len(raw_preferences)
        total_accepted = 0

        for cand_id, prefs in cand_raw.items():
            if cand_id not in candidates:
                for p in prefs:
                    pruned_records.append(
                        PrunedPreferenceRecord(
                            candidate_id=cand_id,
                            internship_id=p.internship_id,
                            preference_rank=p.preference_rank,
                            rejection_reasons=("Candidate profile not found in registered database",)
                        )
                    )
                continue

            candidate = candidates[cand_id]
            # Sort by stated preference rank ascending (rank 1 is top preference)
            sorted_prefs = sorted(prefs, key=lambda x: x.preference_rank)[:max_choices]

            clean_list: List[str] = []
            seen_internships = set()

            for p in sorted_prefs:
                int_id = p.internship_id
                if int_id not in internships:
                    pruned_records.append(
                        PrunedPreferenceRecord(
                            candidate_id=cand_id,
                            internship_id=int_id,
                            preference_rank=p.preference_rank,
                            rejection_reasons=("Internship listing not found or inactive",)
                        )
                    )
                    continue

                if int_id in seen_internships:
                    continue  # duplicate prevention

                internship = internships[int_id]
                elig = self.eligibility_engine.check_pair_eligibility(candidate, internship)

                if elig.is_eligible:
                    clean_list.append(int_id)
                    seen_internships.add(int_id)
                    total_accepted += 1
                else:
                    pruned_records.append(
                        PrunedPreferenceRecord(
                            candidate_id=cand_id,
                            internship_id=int_id,
                            preference_rank=p.preference_rank,
                            rejection_reasons=elig.failure_reasons
                        )
                    )

            candidate_preferences[cand_id] = clean_list

        # Ensure all registered candidates have an entry (even if empty)
        for cand_id in candidates:
            if cand_id not in candidate_preferences:
                candidate_preferences[cand_id] = []

        return PreferenceBuildResult(
            candidate_preferences=candidate_preferences,
            pruned_records=pruned_records,
            total_raw_preferences=total_raw,
            total_accepted_preferences=total_accepted,
            total_pruned_preferences=len(pruned_records),
        )
