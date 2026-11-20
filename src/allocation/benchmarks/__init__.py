"""
PMIS Matching Mechanism Benchmarking Package
============================================
SIH25033: AI-Based Smart Allocation Engine for PM Internship Scheme
Exports benchmark mechanisms, metrics calculators, and runners.
"""

from src.allocation.benchmarks.base import MatchingMechanism
from src.allocation.benchmarks.fcfs import FirstComeFirstServedEngine
from src.allocation.benchmarks.greedy import GreedyCompatibilityEngine
from src.allocation.benchmarks.vanilla_da import VanillaDAEngine
from src.allocation.benchmarks.pmis_engine import PMISMatchingEngine
from src.allocation.benchmarks.metrics import (
    BenchmarkMetricsCalculator,
    MechanismBenchmarkReport,
    AllocationOutcomeMetrics,
    PreferenceSatisfactionMetrics,
    CapacityUtilisationMetrics,
    GroupFairnessMetrics,
    CorrectnessAndStabilityDiagnostics,
    ComputationalPerformanceMetrics,
)
from src.allocation.benchmarks.runner import BenchmarkRunner

__all__ = [
    "MatchingMechanism",
    "FirstComeFirstServedEngine",
    "GreedyCompatibilityEngine",
    "VanillaDAEngine",
    "PMISMatchingEngine",
    "BenchmarkMetricsCalculator",
    "MechanismBenchmarkReport",
    "AllocationOutcomeMetrics",
    "PreferenceSatisfactionMetrics",
    "CapacityUtilisationMetrics",
    "GroupFairnessMetrics",
    "CorrectnessAndStabilityDiagnostics",
    "ComputationalPerformanceMetrics",
    "BenchmarkRunner",
]
