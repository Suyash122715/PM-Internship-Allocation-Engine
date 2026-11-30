"""
PMIS Allocation Engine Package
==============================
SIH25033: AI-Based Smart Allocation Engine for PM Internship Scheme
Exposes core modules for eligibility, preference generation, Deferred Acceptance,
quota policy, replacement handling, validation, and explainability.
"""

from src.allocation.schemas import (
    EducationTier,
    SocialCategory,
    CandidateProfile,
    InternshipListing,
    AllocationScenario,
    CompanyVeto,
    CandidatePreference,
    AllocationRecord,
    AuditLogEntry,
    MatchResult,
)
from src.allocation.eligibility import EligibilityEngine, EligibilityResult
from src.allocation.preference_builder import PreferenceBuilder, PreferenceBuildResult
from src.allocation.internship_priority import (
    InternshipPriorityEngine,
    MockCompatibilityProvider,
    CompatibilityScoreProvider,
    ApplicantPriority,
)
from src.allocation.deferred_acceptance import DeferredAcceptanceEngine
from src.allocation.quota_policy import (
    QuotaChoiceFunction,
    QuotaDeferredAcceptanceEngine,
    QuotaBreakdown,
    ChoiceFunctionResult,
)
from src.allocation.replacement import (
    DeReservationManager,
    ReplacementManager,
    DeReservationEvent,
    ReplacementEvent,
)
from src.allocation.validators import (
    AllocationValidator,
    AllocationValidationReport,
    BlockingPair,
)
from src.allocation.explanations import ExplanationGenerator, CandidateExplanation
from src.allocation.service import (
    AllocationService,
    IntegratedAllocationResult,
    PipelineTimingMetrics,
)

__all__ = [
    "EducationTier",
    "SocialCategory",
    "CandidateProfile",
    "InternshipListing",
    "AllocationScenario",
    "CompanyVeto",
    "CandidatePreference",
    "AllocationRecord",
    "AuditLogEntry",
    "MatchResult",
    "EligibilityEngine",
    "EligibilityResult",
    "PreferenceBuilder",
    "PreferenceBuildResult",
    "InternshipPriorityEngine",
    "MockCompatibilityProvider",
    "CompatibilityScoreProvider",
    "ApplicantPriority",
    "DeferredAcceptanceEngine",
    "QuotaChoiceFunction",
    "QuotaDeferredAcceptanceEngine",
    "QuotaBreakdown",
    "ChoiceFunctionResult",
    "DeReservationManager",
    "ReplacementManager",
    "DeReservationEvent",
    "ReplacementEvent",
    "AllocationValidator",
    "AllocationValidationReport",
    "BlockingPair",
    "ExplanationGenerator",
    "CandidateExplanation",
    "AllocationService",
    "IntegratedAllocationResult",
    "PipelineTimingMetrics",
]
