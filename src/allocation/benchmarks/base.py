"""
PMIS Matching Mechanism Benchmark: Base Architecture & Interfaces
==================================================================
SIH25033: AI-Based Smart Allocation Engine for PM Internship Scheme
Provides the abstract base class and common contracts for all matching mechanisms.
"""

from __future__ import annotations
from abc import ABC, abstractmethod
from typing import Dict, List, Optional, Tuple, Any
from dataclasses import dataclass, field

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
    MockCompatibilityProvider,
    CompatibilityScoreProvider,
)
from src.allocation.eligibility import EligibilityEngine


class MatchingMechanism(ABC):
    """
    Abstract Base Class for all matching mechanisms evaluated in Milestone M4.
    Ensures all algorithms operate over identical input signatures and return
    standardized MatchResult objects for apples-to-apples comparison.
    """

    def __init__(
        self,
        mechanism_id: str,
        name: str,
        description: str,
        uses_preferences: bool,
        uses_quotas: bool,
        priority_engine: Optional[InternshipPriorityEngine] = None,
        eligibility_engine: Optional[EligibilityEngine] = None,
    ):
        self.mechanism_id = mechanism_id
        self.name = name
        self.description = description
        self.uses_preferences = uses_preferences
        self.uses_quotas = uses_quotas
        self.priority_engine = priority_engine or InternshipPriorityEngine()
        self.eligibility_engine = eligibility_engine or EligibilityEngine()

    @abstractmethod
    def run_matching(
        self,
        candidate_preferences: Dict[str, List[str]],
        candidates: Dict[str, CandidateProfile],
        internships: Dict[str, InternshipListing],
        scenario: AllocationScenario,
    ) -> MatchResult:
        """
        Executes matching on identical inputs.

        Args:
            candidate_preferences: Mapping of candidate_id -> list of acceptable internship_ids in ranked order.
            candidates: Dict of CandidateProfile objects.
            internships: Dict of InternshipListing objects.
            scenario: Active AllocationScenario containing policies, weights, and cutoffs.

        Returns:
            MatchResult containing assignments, audit logs, and metrics.
        """
        raise NotImplementedError
