"""
PMIS Matching Mechanism Benchmark: Vanilla Candidate-Proposing Deferred Acceptance
===================================================================================
SIH25033: AI-Based Smart Allocation Engine for PM Internship Scheme
Implements standard multi-seat Gale–Shapley Deferred Acceptance without affirmative
action quotas or de-reservation rules.
"""

from __future__ import annotations
import time
from typing import Dict, List, Optional, Tuple, Sequence

from src.allocation.schemas import (
    CandidateProfile,
    InternshipListing,
    AllocationScenario,
    MatchResult,
)
from src.allocation.internship_priority import InternshipPriorityEngine
from src.allocation.eligibility import EligibilityEngine
from src.allocation.deferred_acceptance import DeferredAcceptanceEngine
from src.allocation.benchmarks.base import MatchingMechanism


class VanillaDAEngine(MatchingMechanism):
    """
    Vanilla Candidate-Proposing Deferred Acceptance Matching Engine.

    Operational Logic:
    1. Reuses standard DeferredAcceptanceEngine with candidate proposal queues.
    2. Proposes in descending order of candidate preference list:
       o_(1) > o_(2) > ... > o_(k).
    3. Internships tentatively hold top C_j candidates strictly by priority score
       (pure compatibility fit) and deterministic tie-breaker.
    4. Rejected candidates proceed to propose to their subsequent preferences.
    5. No affirmative action quotas (social category compartments) or Case B de-reservation
       are enforced.

    Key Properties:
    - Candidate-optimal stable matching: Guaranteed zero standard blocking pairs under
      standard responsiveness preferences without quotas.
    - Strategy-proof for candidates: Truthful preference reporting is a dominant strategy.
    - Quota non-compliant: Fails to enforce statutory affirmative action reservations
      (SC, ST, OBC, EWS quotas).
    """

    def __init__(
        self,
        priority_engine: Optional[InternshipPriorityEngine] = None,
        eligibility_engine: Optional[EligibilityEngine] = None,
    ):
        super().__init__(
            mechanism_id="vanilla_da",
            name="Vanilla Candidate-Proposing Deferred Acceptance",
            description="Standard Gale–Shapley multi-seat DA without affirmative quotas or de-reservation.",
            uses_preferences=True,
            uses_quotas=False,
            priority_engine=priority_engine,
            eligibility_engine=eligibility_engine,
        )
        self.da_engine = DeferredAcceptanceEngine(priority_engine=self.priority_engine)

    def run_matching(
        self,
        candidate_preferences: Dict[str, List[str]],
        candidates: Dict[str, CandidateProfile],
        internships: Dict[str, InternshipListing],
        scenario: AllocationScenario,
    ) -> MatchResult:
        # Run matching using standard Deferred Acceptance without quotas
        return self.da_engine.run_matching(
            candidate_preferences=candidate_preferences,
            candidates=candidates,
            internships=internships,
            scenario=scenario,
        )
