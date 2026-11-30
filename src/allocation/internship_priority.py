"""
PMIS Internship Priority Generator and Compatibility Provider Interface
========================================================================
SIH25033: AI-Based Smart Allocation Engine for PM Internship Scheme
Computes composite internship priority scores with deterministic tie-breaking.
"""

from __future__ import annotations
import zlib
from abc import ABC, abstractmethod
from typing import Dict, List, Optional, Tuple, Protocol, Sequence
from dataclasses import dataclass

from src.allocation.schemas import (
    CandidateProfile,
    InternshipListing,
    AllocationScenario,
    CandidatePreference,
    EducationTier,
)


class CompatibilityScoreProvider(Protocol):
    """Abstract protocol for providing pairwise candidate-internship compatibility scores S_ij."""

    def get_compatibility_score(self, candidate: CandidateProfile, internship: InternshipListing) -> float:
        """Returns a scalar compatibility score in [0.0, 100.0]."""
        ...


class MockCompatibilityProvider:
    """
    Deterministic mock compatibility provider for milestone testing.
    Calculates a transparent, reproducible score based on:
    - Jaccard skill overlap (up to 40 pts)
    - Education tier margin (up to 30 pts)
    - District locality (up to 15 pts)
    - Willingness to relocate (up to 15 pts)
    """

    def __init__(self, override_scores: Optional[Dict[Tuple[str, str], float]] = None):
        self.override_scores: Dict[Tuple[str, str], float] = override_scores or {}

    def get_compatibility_score(self, candidate: CandidateProfile, internship: InternshipListing) -> float:
        pair_key = (candidate.candidate_id, internship.internship_id)
        if pair_key in self.override_scores:
            return float(self.override_scores[pair_key])

        # 1. Skill overlap (0 to 40 pts)
        cand_skills = {s.lower().strip() for s in candidate.primary_skills}
        req_skills = {s.lower().strip() for s in internship.required_skills}
        if req_skills:
            overlap = len(cand_skills.intersection(req_skills)) / len(req_skills)
            skill_score = overlap * 40.0
        else:
            skill_score = 30.0

        # 2. Education tier delta (0 to 30 pts)
        cand_rank = EducationTier.tier_rank(candidate.highest_education_level)
        req_rank = EducationTier.tier_rank(internship.min_education_tier)
        delta = cand_rank - req_rank
        if delta >= 0:
            edu_score = min(30.0, 20.0 + delta * 5.0)
        else:
            edu_score = 0.0

        # 3. Location / District (0 to 15 pts)
        if internship.is_remote:
            loc_score = 15.0
        elif candidate.home_district and internship.work_location_district:
            if candidate.home_district.lower().strip() == internship.work_location_district.lower().strip():
                loc_score = 15.0
            elif candidate.home_state and internship.work_location_state and (
                candidate.home_state.lower().strip() == internship.work_location_state.lower().strip()
            ):
                loc_score = 10.0
            else:
                loc_score = 5.0
        else:
            loc_score = 5.0

        # 4. Relocation willingness (0 to 15 pts)
        reloc_score = 15.0 if candidate.willing_to_relocate or internship.is_remote else 5.0

        total = skill_score + edu_score + loc_score + reloc_score
        return float(min(100.0, max(0.0, total)))


@dataclass(frozen=True)
class ApplicantPriority:
    candidate_id: str
    priority_score: float
    compatibility_score: float
    preference_rank: int
    is_aspirational: bool
    tie_breaker: int

    @property
    def composite_key(self) -> Tuple[float, int]:
        """Descending sort key: higher score first, higher tie_breaker on ties."""
        return (self.priority_score, self.tie_breaker)


class InternshipPriorityEngine:
    """Computes transparent, auditable priority rankings of applicants for internships."""

    def __init__(
        self,
        compatibility_provider: Optional[CompatibilityScoreProvider] = None,
        master_seed: int = 42,
    ):
        self.compatibility_provider = compatibility_provider or MockCompatibilityProvider()
        self.master_seed = master_seed

    def compute_tie_breaker(self, candidate_id: str, internship_id: str) -> int:
        """
        Computes a deterministic 32-bit CRC32 checksum for reproducible tie-breaking.
        
        Mathematical and Algorithmic Characterization:
        - Non-cryptographic: CRC32 is an error-detecting cyclic redundancy code,
          not a cryptographically secure hash function.
        - Not collision-free: The 32-bit output space has a 50% collision probability
          at approximately 65,536 evaluations (birthday paradox).
        - Multiple Tie-Breaking (MTB): Because the input string incorporates both
          candidate_id and internship_id (raw = f"{candidate_id}:{internship_id}:{master_seed}"),
          tie-breaking orderings are generated independently per internship rather than
          via a single global permutation (Single Tie-Breaking / STB).
        """
        raw = f"{candidate_id}:{internship_id}:{self.master_seed}".encode("utf-8")
        return int(zlib.crc32(raw))

    def compute_priority_score(
        self,
        candidate: CandidateProfile,
        internship: InternshipListing,
        preference_rank: int,
        scenario: AllocationScenario,
    ) -> ApplicantPriority:
        """
        Computes composite internship priority score.
        
        M3.2 Corrective Implementation:
        - Candidate preference rank is completely removed from employer priority (w_pref = 0).
          Employer priority is strictly independent of candidate preference rank (P(j) _|_ P(c)),
          restoring dominant-strategy incentive compatibility (truthfulness) in Deferred Acceptance.
        - Unapproved additive aspirational district bonuses are removed from core priority scoring.
        - Deterministic non-cryptographic tie-breaking (Multiple Tie-Breaking via CRC32)
          is strictly preserved.
        """
        comp_score = self.compatibility_provider.get_compatibility_score(candidate, internship)

        # Core priority score is based purely on objective candidate-internship compatibility fit
        priority_score = float(comp_score)
        tie_breaker = self.compute_tie_breaker(candidate.candidate_id, internship.internship_id)

        return ApplicantPriority(
            candidate_id=candidate.candidate_id,
            priority_score=round(priority_score, 4),
            compatibility_score=round(comp_score, 4),
            preference_rank=int(preference_rank),
            is_aspirational=candidate.is_aspirational_district,
            tie_breaker=tie_breaker,
        )

    def rank_applicants(
        self,
        applicants: Sequence[CandidateProfile],
        internship: InternshipListing,
        candidate_ranks: Dict[str, int],
        scenario: AllocationScenario,
    ) -> List[ApplicantPriority]:
        """Ranks a cohort of applicants strictly by priority score and tie-breaker."""
        priorities: List[ApplicantPriority] = []
        for cand in applicants:
            rank = candidate_ranks.get(cand.candidate_id, 5)
            p = self.compute_priority_score(cand, internship, rank, scenario)
            # Check cutoff filter
            if p.compatibility_score >= scenario.min_compatibility_cutoff:
                priorities.append(p)

        # Sort descending by priority_score, then descending by deterministic tie_breaker
        priorities.sort(key=lambda x: (x.priority_score, x.tie_breaker), reverse=True)
        return priorities
