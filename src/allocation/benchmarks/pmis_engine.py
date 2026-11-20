"""
PMIS Matching Mechanism Benchmark: PMIS Quota-Extended Allocation Engine
========================================================================
SIH25033: AI-Based Smart Allocation Engine for PM Internship Scheme
Encapsulates the complete M3.2 PMIS matching engine: Open-Merit-First
Quota Deferred Acceptance combined with Case B Round-2 de-reservation rematching.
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
from src.allocation.replacement import DeReservationEvent, DeReservationManager
from src.allocation.quota_policy import QuotaDeferredAcceptanceEngine
from src.allocation.benchmarks.base import MatchingMechanism


class PMISMatchingEngine(MatchingMechanism):
    """
    PMIS Quota-Extended Deferred Acceptance Engine (Milestone M3.2).

    Operational Logic:
    1. Primary Round: Executes QuotaDeferredAcceptanceEngine with Open-Merit-First
       choice functions (Indra Sawhney doctrine). Fills Open Merit capacity strictly
       by compatibility score across all candidates, then fills reserved compartments
       (SC, ST, OBC_NCL, EWS) from remaining category applicants.
    2. Case B De-reservation Reconciliation: If scenario.enforce_social_reservations
       is enabled and unfilled reserved seats remain after category applicants are exhausted:
       - Unfilled reserved seats are converted to Open Merit capacity.
       - Round-2 Rematching (mode="rematch") is executed on the active reconstructed market.
       - Candidates previously rejected from preferred openings who settled for lower choices
         can re-propose to newly opened Open Merit capacity, freeing up downstream seats.
    3. Guarantees zero blocking pairs under active converted quotas.

    Key Properties:
    - Quota-compliant & affirmative: Strictly enforces statutory affirmative action floors.
    - Stable under active converted quotas: Eliminates justified envy.
    - Candidate-optimal within affirmative action policy constraints.
    - Decoupled priority scoring (w_pref = 0) protects strategy-proofness.
    """

    def __init__(
        self,
        priority_engine: Optional[InternshipPriorityEngine] = None,
        eligibility_engine: Optional[EligibilityEngine] = None,
        dereservation_mode: str = "rematch",  # "rematch" (default, globally stable) or "local_refill"
    ):
        super().__init__(
            mechanism_id="pmis",
            name="PMIS Quota-Extended Allocation Engine",
            description="Quota-Extended Deferred Acceptance with Open-Merit-First choice and Round-2 Rematching.",
            uses_preferences=True,
            uses_quotas=True,
            priority_engine=priority_engine,
            eligibility_engine=eligibility_engine,
        )
        self.dereservation_mode = dereservation_mode
        self.quota_engine = QuotaDeferredAcceptanceEngine(priority_engine=self.priority_engine)
        self.dereservation_manager = DeReservationManager(priority_engine=self.priority_engine)
        self.last_dereservation_events: List[DeReservationEvent] = []

    def run_matching(
        self,
        candidate_preferences: Dict[str, List[str]],
        candidates: Dict[str, CandidateProfile],
        internships: Dict[str, InternshipListing],
        scenario: AllocationScenario,
    ) -> MatchResult:
        # Step 1: Execute Quota Deferred Acceptance
        primary_result = self.quota_engine.run_matching(
            candidate_preferences=candidate_preferences,
            candidates=candidates,
            internships=internships,
            scenario=scenario,
        )

        # Step 2: Execute Case B De-reservation if scenario enables affirmative reservations
        if scenario.enforce_social_reservations:
            final_result, events = self.dereservation_manager.execute_dereservation(
                current_result=primary_result,
                candidate_preferences=candidate_preferences,
                candidates=candidates,
                internships=internships,
                scenario=scenario,
                mode=self.dereservation_mode,
            )
            self.last_dereservation_events = events
            return final_result
        else:
            self.last_dereservation_events = []
            return primary_result
