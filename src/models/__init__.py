"""
PMIS Models Module
==================
Exposes production model inference services, exceptions, and feature contracts.
"""

from src.models.inference_service import (
    CompatibilityScoringService,
    ScoredPairResult,
    ModelArtifactIntegrityError,
    FeatureValidationError,
    DemographicAttributeViolationError,
    APPROVED_FEATURE_NAMES,
    PROHIBITED_FEATURE_NAMES,
    AUTHORITATIVE_GPA_IMPUTATION,
)

__all__ = [
    "CompatibilityScoringService",
    "ScoredPairResult",
    "ModelArtifactIntegrityError",
    "FeatureValidationError",
    "DemographicAttributeViolationError",
    "APPROVED_FEATURE_NAMES",
    "PROHIBITED_FEATURE_NAMES",
    "AUTHORITATIVE_GPA_IMPUTATION",
]
