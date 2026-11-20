"""
PMIS Matching Mechanism Benchmark Runner
========================================
SIH25033: AI-Based Smart Allocation Engine for PM Internship Scheme
Executes all four matching mechanisms (FCFS, Greedy, Vanilla DA, PMIS) over
identical candidate cohorts and compiles comparative reports.
"""

from __future__ import annotations
import tracemalloc
import time
from typing import Dict, List, Optional, Any, Sequence

from src.allocation.schemas import (
    CandidateProfile,
    InternshipListing,
    AllocationScenario,
    CandidatePreference,
    MatchResult,
)
from src.allocation.preference_builder import PreferenceBuilder
from src.allocation.eligibility import EligibilityEngine
from src.allocation.internship_priority import InternshipPriorityEngine, MockCompatibilityProvider
from src.allocation.benchmarks.base import MatchingMechanism
from src.allocation.benchmarks.fcfs import FirstComeFirstServedEngine
from src.allocation.benchmarks.greedy import GreedyCompatibilityEngine
from src.allocation.benchmarks.vanilla_da import VanillaDAEngine
from src.allocation.benchmarks.pmis_engine import PMISMatchingEngine
from src.allocation.benchmarks.metrics import (
    BenchmarkMetricsCalculator,
    MechanismBenchmarkReport,
)


class BenchmarkRunner:
    """
    Orchestrates comparative benchmarking across matching mechanisms.
    Guarantees strict input parity and evaluates correctness and stability.
    """

    def __init__(
        self,
        priority_engine: Optional[InternshipPriorityEngine] = None,
        eligibility_engine: Optional[EligibilityEngine] = None,
        master_seed: int = 42,
    ):
        self.master_seed = master_seed
        self.priority_engine = priority_engine or InternshipPriorityEngine(master_seed=master_seed)
        self.eligibility_engine = eligibility_engine or EligibilityEngine()
        self.metrics_calculator = BenchmarkMetricsCalculator(
            priority_engine=self.priority_engine,
            eligibility_engine=self.eligibility_engine,
        )

        # Initialize all 4 mechanisms sharing identical engines and seed
        self.mechanisms: Dict[str, MatchingMechanism] = {
            "fcfs": FirstComeFirstServedEngine(
                priority_engine=self.priority_engine,
                eligibility_engine=self.eligibility_engine,
            ),
            "greedy": GreedyCompatibilityEngine(
                priority_engine=self.priority_engine,
                eligibility_engine=self.eligibility_engine,
            ),
            "vanilla_da": VanillaDAEngine(
                priority_engine=self.priority_engine,
                eligibility_engine=self.eligibility_engine,
            ),
            "pmis": PMISMatchingEngine(
                priority_engine=self.priority_engine,
                eligibility_engine=self.eligibility_engine,
                dereservation_mode="rematch",
            ),
        }

    def evaluate_scenario(
        self,
        candidates: Dict[str, CandidateProfile],
        internships: Dict[str, InternshipListing],
        candidate_preferences: Dict[str, List[str]],
        scenario: AllocationScenario,
    ) -> Dict[str, MechanismBenchmarkReport]:
        """
        Runs all four mechanisms on the exact same market cohort and scenario.

        Returns:
            Dict mapping mechanism_id -> MechanismBenchmarkReport
        """
        scenario_reports: Dict[str, MechanismBenchmarkReport] = {}

        for mech_id, mechanism in self.mechanisms.items():
            # Memory and runtime profiling
            tracemalloc.start()
            start_wall = time.perf_counter()

            # Execute matching
            result: MatchResult = mechanism.run_matching(
                candidate_preferences=candidate_preferences,
                candidates=candidates,
                internships=internships,
                scenario=scenario,
            )

            wall_runtime = time.perf_counter() - start_wall
            current_mem, peak_mem = tracemalloc.get_traced_memory()
            tracemalloc.stop()

            peak_mem_kb = peak_mem / 1024.0

            # Override runtime if mechanism tracked it internal or use wall clock
            if result.runtime_seconds <= 0.0:
                result.runtime_seconds = wall_runtime

            # Stability definition:
            # - Vanilla DA: standard stability (no quotas)
            # - PMIS: quota-aware stability under active choice function / converted quotas
            # - FCFS & Greedy: diagnostics under standard stability (neither guarantees stability)
            is_quota_mode = (mech_id == "pmis" and scenario.enforce_social_reservations)

            report = self.metrics_calculator.calculate_metrics(
                mechanism_id=mech_id,
                mechanism_name=mechanism.name,
                result=result,
                candidate_preferences=candidate_preferences,
                candidates=candidates,
                internships=internships,
                scenario=scenario,
                peak_memory_kb=peak_mem_kb,
                is_quota_mode=is_quota_mode,
            )
            scenario_reports[mech_id] = report

        return scenario_reports
