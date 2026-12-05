"""
PMIS M6 Stage 1: EXP-09 Production Compatibility Model Inference Service
========================================================================
SIH25033: AI-Based Smart Allocation Engine for PM Internship Scheme
Implements production inference service for the selected CatBoost compatibility
model (EXP-09, w_LLM = 0.25) under strict Option A governance:
1. Scores stated candidate-internship choices using the approved 12-feature contract.
2. Preserves strict separation between compatibility scoring and eligibility.
3. Cryptographically validates model and preprocessor artifacts before loading.
4. Enforces the scalar compatibility clipping contract S(c, j) in [0.0, 100.0].
5. Supports sparse batch evaluation without dense Cartesian expansion.
"""

from __future__ import annotations
import os
import sys
import hashlib
import contextvars
from contextlib import contextmanager
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Sequence, Any, Union
from dataclasses import dataclass, field

import joblib
import numpy as np
import pandas as pd
from catboost import CatBoostRegressor

# Context variable scoping the active cache dictionary to the current execution context/thread
_active_run_cache: contextvars.ContextVar[Optional[Dict[Tuple[str, str], float]]] = contextvars.ContextVar(
    "pmis_active_run_cache", default=None
)

# -----------------------------------------------------------------------------
# APPROVED ARTIFACT BASELINE DIGESTS & PATHS
# -----------------------------------------------------------------------------
EXP09_MODEL_RELATIVE_PATH = Path("experiments/final_models/EXP-09-LLM-WEIGHT-025/model.cbm")
EXP09_PREPROCESSOR_RELATIVE_PATH = Path("experiments/final_models/EXP-09-LLM-WEIGHT-025/preprocessor.joblib")

EXP09_MODEL_APPROVED_SHA256 = "f2f3c88ff920851dbe133a60b1a48ce50b1b40744d83666fe08396bd7f94cdb9"
EXP09_PREPROCESSOR_APPROVED_SHA256 = "00481da4905c7151cb3535bc24bbfa3e49b78f043667a6d9881d34597e4fd32c"

AUTHORITATIVE_GPA_IMPUTATION = 75.0

# -----------------------------------------------------------------------------
# APPROVED FEATURE CONTRACT & ORDERING (EXACTLY 12 FEATURES)
# -----------------------------------------------------------------------------
APPROVED_FEATURE_NAMES: Tuple[str, ...] = (
    "skill_overlap_ratio",
    "education_tier_delta",
    "is_education_eligible",
    "location_distance_km",
    "is_same_district",
    "is_same_state",
    "is_role_family_match",
    "willing_to_relocate",
    "experience_months",
    "gpa_or_percentage",
    "is_remote",
    "total_openings",
)

PROHIBITED_FEATURE_NAMES: Tuple[str, ...] = (
    "social_category",
    "gender",
    "pwd_status",
    "pwd_type",
    "annual_family_income_inr",
    "govt_job_family_member",
    "rural_background",
    "is_aspirational_district",
    "caste",
    "religion",
    "candidate_id",
    "internship_id",
    "pair_id",
    "full_name",
    "date_of_birth",
    "age",
)

EDUCATION_TIER_ORDINAL: Dict[str, int] = {
    "10th_Pass": 1,
    "12th_Pass": 2,
    "ITI": 3,
    "Polytechnic_Diploma": 4,
    "Graduate_General": 5,
    "Graduate_Technical": 6,
}

TECHNOLOGY_ROLE_FAMILIES: frozenset[str] = frozenset({
    "backend",
    "frontend",
    "fullstack",
    "data",
    "devops",
    "mobile",
    "it",
    "technology",
    "product",
})


# -----------------------------------------------------------------------------
# CUSTOM EXCEPTIONS
# -----------------------------------------------------------------------------
class ModelArtifactIntegrityError(Exception):
    """Raised when model weights or preprocessor are missing or fail cryptographic digest verification."""
    pass


class FeatureValidationError(Exception):
    """Raised when an inference feature vector is malformed, missing required keys, or contains non-finite values."""
    pass


class DemographicAttributeViolationError(FeatureValidationError):
    """Raised when prohibited demographic or affirmative action attributes are passed to model inference."""
    pass


# -----------------------------------------------------------------------------
# DOMAIN DTOs FOR INFERENCE RESULTS
# -----------------------------------------------------------------------------
@dataclass(frozen=True)
class ScoredPairResult:
    """
    Immutable representation of an inference scoring result for a candidate-internship choice.
    Strictly preserves eligibility status independent of compatibility score.
    """
    candidate_id: str
    internship_id: str
    compatibility_score: float             # Clipped production score in [0.0, 100.0]
    raw_score: float                       # Unconstrained raw model prediction
    is_eligible: bool                      # Preserved from Level 1 eligibility engine (NEVER OVERRIDDEN BY ML SCORE)
    eligibility_reasons: Tuple[str, ...] = field(default_factory=tuple)
    model_version: str = "EXP-09"
    features: Optional[Dict[str, float]] = None


# -----------------------------------------------------------------------------
# CORE INFERENCE SERVICE
# -----------------------------------------------------------------------------
class CompatibilityScoringService:
    """
    Production scoring service encapsulating the EXP-09 CatBoost compatibility model.
    Guarantees:
    - Zero modification to trained model or preprocessor.
    - Cryptographic SHA-256 verification of weights on startup.
    - Strict enforcement of the approved 12-feature schema and order.
    - Exact preservation of eligibility gating (ineligible pairs remain ineligible).
    - Hard bounded scalar output contract: S(c, j) in [0.0, 100.0].
    - High-throughput sparse batch inference without Cartesian expansion.
    """

    def __init__(
        self,
        model_path: Optional[Union[str, Path]] = None,
        preprocessor_path: Optional[Union[str, Path]] = None,
        verify_hashes: bool = True,
        expected_model_sha256: Optional[str] = None,
        expected_prep_sha256: Optional[str] = None,
    ):
        base_dir = Path(__file__).resolve().parent.parent.parent

        self.model_path = Path(model_path) if model_path else (base_dir / EXP09_MODEL_RELATIVE_PATH)
        self.preprocessor_path = Path(preprocessor_path) if preprocessor_path else (base_dir / EXP09_PREPROCESSOR_RELATIVE_PATH)

        self.expected_model_sha256 = expected_model_sha256 or EXP09_MODEL_APPROVED_SHA256
        self.expected_prep_sha256 = expected_prep_sha256 or EXP09_PREPROCESSOR_APPROVED_SHA256
        self.verify_hashes = verify_hashes

        self.model: Optional[CatBoostRegressor] = None
        self.preprocessor: Any = None
        self.imputation_values: Dict[str, float] = {}
        self.model_version = "EXP-09"

        self._load_artifacts()

    @staticmethod
    def compute_sha256(filepath: Path) -> str:
        """Computes hexadecimal SHA-256 digest of a binary file."""
        h = hashlib.sha256()
        with open(filepath, "rb") as f:
            while chunk := f.read(65536):
                h.update(chunk)
        return h.hexdigest()

    def _load_artifacts(self) -> None:
        """Validates filesystem presence, verifies hashes, and loads model and preprocessor."""
        # 1. Existence Check
        if not self.model_path.exists():
            raise ModelArtifactIntegrityError(f"EXP-09 model artifact not found at: {self.model_path}")
        if not self.preprocessor_path.exists():
            raise ModelArtifactIntegrityError(f"EXP-09 preprocessor artifact not found at: {self.preprocessor_path}")

        # 2. Cryptographic Digest Verification
        if self.verify_hashes:
            actual_model_sha256 = self.compute_sha256(self.model_path)
            if actual_model_sha256 != self.expected_model_sha256:
                raise ModelArtifactIntegrityError(
                    f"EXP-09 model artifact SHA-256 mismatch!\n"
                    f"  Expected: {self.expected_model_sha256}\n"
                    f"  Actual:   {actual_model_sha256}"
                )

            actual_prep_sha256 = self.compute_sha256(self.preprocessor_path)
            if actual_prep_sha256 != self.expected_prep_sha256:
                raise ModelArtifactIntegrityError(
                    f"EXP-09 preprocessor artifact SHA-256 mismatch!\n"
                    f"  Expected: {self.expected_prep_sha256}\n"
                    f"  Actual:   {actual_prep_sha256}"
                )

        # 3. Load Preprocessor
        try:
            self.preprocessor = joblib.load(self.preprocessor_path)
            self.imputation_values = getattr(self.preprocessor, "imputation_values", {})
        except Exception as e:
            raise ModelArtifactIntegrityError(f"Failed to load preprocessor artifact: {e}") from e

        # Assert authoritative GPA imputation
        gpa_val = self.imputation_values.get("gpa_or_percentage")
        if gpa_val is None or abs(float(gpa_val) - AUTHORITATIVE_GPA_IMPUTATION) > 1e-4:
            raise ModelArtifactIntegrityError(
                f"Preprocessor imputation value for gpa_or_percentage is {gpa_val}, "
                f"expected authoritative value {AUTHORITATIVE_GPA_IMPUTATION}"
            )

        # 4. Load Model
        try:
            self.model = CatBoostRegressor()
            self.model.load_model(str(self.model_path))
        except Exception as e:
            raise ModelArtifactIntegrityError(f"Failed to load CatBoost model: {e}") from e

    @property
    def authoritative_gpa_imputation(self) -> float:
        """
        Returns the GPA imputation scalar read directly from the loaded serialized
        EXP-09 preprocessor artifact (`preprocessor.joblib`).
        """
        prep_vals = getattr(self.preprocessor, "imputation_values", None)
        if isinstance(prep_vals, dict) and "gpa_or_percentage" in prep_vals:
            return float(prep_vals["gpa_or_percentage"])
        return float(self.imputation_values.get("gpa_or_percentage", AUTHORITATIVE_GPA_IMPUTATION))

    # -------------------------------------------------------------------------
    # FEATURE GENERATION FROM DOMAIN OBJECTS
    # -------------------------------------------------------------------------
    def extract_features(
        self,
        candidate: Any,
        internship: Any,
    ) -> Dict[str, float]:
        """
        Transforms candidate and internship domain objects into the exact 12 approved features.
        Adheres strictly to the canonical M5.2 training logic:
        - Required-skill coverage (NOT Jaccard).
        - 6-tier ordinal education delta and eligibility step.
        - Canonical discrete distance mapping: {0.0, 50.0, 450.0} km.
        - Canonical role family match with technology cluster umbrella.
        - Raw experience unclipped (preserves values > 36 months).
        - Authoritative GPA imputation (75.0) for missing values.
        """
        # 1. Skill Overlap Ratio (Required-Skill Coverage)
        cand_skills_raw = getattr(candidate, "primary_skills", ()) or ()
        req_skills_raw = getattr(internship, "required_skills", ()) or ()

        cand_skills = {str(s).strip().lower() for s in cand_skills_raw if s and str(s).strip()}
        req_skills = {str(s).strip().lower() for s in req_skills_raw if s and str(s).strip()}

        if not req_skills:
            skill_overlap_ratio = 0.20  # Canonical baseline fallback when listing has no specified skills
        else:
            skill_overlap_ratio = len(cand_skills.intersection(req_skills)) / float(len(req_skills))

        # 2. Education Tier Delta & Eligibility
        cand_edu = getattr(candidate, "highest_education_level", "")
        int_min_edu = getattr(internship, "min_education_tier", "")

        cand_rank = EDUCATION_TIER_ORDINAL.get(str(cand_edu), 1)
        int_rank = EDUCATION_TIER_ORDINAL.get(str(int_min_edu), 1)

        edu_delta = float(cand_rank - int_rank)
        is_edu_eligible = 1.0 if edu_delta >= 0.0 else 0.0

        # 3. Location & Geography
        is_remote = 1.0 if bool(getattr(internship, "is_remote", False)) else 0.0

        c_dist = getattr(candidate, "home_district", None)
        i_dist = getattr(internship, "work_location_district", None)
        c_state = getattr(candidate, "home_state", None)
        i_state = getattr(internship, "work_location_state", None)

        is_same_district = 0.0
        if not bool(is_remote) and c_dist and i_dist and str(c_dist).strip().lower() == str(i_dist).strip().lower():
            is_same_district = 1.0

        is_same_state = 0.0
        if not bool(is_remote) and c_state and i_state and str(c_state).strip().lower() == str(i_state).strip().lower():
            is_same_state = 1.0

        if bool(is_remote) or is_same_district == 1.0:
            dist_km = 0.0
        elif is_same_state == 1.0:
            dist_km = 50.0
        else:
            dist_km = 450.0

        # 4. Role Family Match
        c_rf = getattr(candidate, "role_family_preference", None)
        i_rf = getattr(internship, "role_family", None)

        c_norm = ""
        if c_rf is not None and not (isinstance(c_rf, float) and np.isnan(c_rf)):
            c_norm = str(c_rf).strip().lower()
        i_norm = ""
        if i_rf is not None and not (isinstance(i_rf, float) and np.isnan(i_rf)):
            i_norm = str(i_rf).strip().lower()

        is_rf_match = 0.0
        if c_norm and i_norm:
            if c_norm == i_norm:
                is_rf_match = 1.0
            elif c_norm in ("it", "technology") and i_norm in TECHNOLOGY_ROLE_FAMILIES:
                is_rf_match = 1.0

        # 5. Mobility & Candidate Attributes
        willing_reloc = 1.0 if bool(getattr(candidate, "willing_to_relocate", False)) else 0.0

        # Raw experience: strictly unclipped to preserve training parity
        exp_raw = getattr(candidate, "experience_months", 0)
        exp_months = float(exp_raw) if exp_raw is not None and not np.isnan(float(exp_raw)) else 0.0

        # GPA imputed strictly from the loaded serialized preprocessor (75.0 median)
        gpa_raw = getattr(candidate, "gpa_or_percentage", None)
        if gpa_raw is None or pd.isna(gpa_raw) or np.isnan(float(gpa_raw)):
            gpa = self.authoritative_gpa_imputation
        else:
            gpa = float(gpa_raw)

        # Capacity
        openings_raw = getattr(internship, "total_openings", 1)
        total_openings = float(max(1, int(openings_raw)))

        return {
            "skill_overlap_ratio": float(skill_overlap_ratio),
            "education_tier_delta": float(edu_delta),
            "is_education_eligible": float(is_edu_eligible),
            "location_distance_km": float(dist_km),
            "is_same_district": float(is_same_district),
            "is_same_state": float(is_same_state),
            "is_role_family_match": float(is_rf_match),
            "willing_to_relocate": float(willing_reloc),
            "experience_months": float(exp_months),
            "gpa_or_percentage": float(gpa),
            "is_remote": float(is_remote),
            "total_openings": float(total_openings),
        }

    # -------------------------------------------------------------------------
    # FEATURE VALIDATION & SANITIZATION
    # -------------------------------------------------------------------------
    def validate_features(self, features: Dict[str, Any]) -> np.ndarray:
        """
        Validates feature names, prohibits demographic attributes, checks finite values,
        and constructs an ordered 1D numpy array of shape (12,) with dtype float32.
        """
        if not isinstance(features, dict):
            raise FeatureValidationError(f"Features must be a dictionary, got {type(features).__name__}")

        # 1. Prohibited Demographic Check
        for barred in PROHIBITED_FEATURE_NAMES:
            if barred in features:
                raise DemographicAttributeViolationError(
                    f"Prohibited demographic/protected attribute '{barred}' detected in model feature input! "
                    f"Model inference must remain strictly demographically blind."
                )

        # 2. Check for Missing or Extra Features
        missing_keys = [k for k in APPROVED_FEATURE_NAMES if k not in features]
        if missing_keys:
            raise FeatureValidationError(f"Missing required features: {missing_keys}")

        extra_keys = [k for k in features if k not in APPROVED_FEATURE_NAMES]
        if extra_keys:
            raise FeatureValidationError(f"Unapproved feature keys detected: {extra_keys}")

        # 3. Type Conversion & Finite Check
        row = np.empty(len(APPROVED_FEATURE_NAMES), dtype=np.float32)
        for idx, key in enumerate(APPROVED_FEATURE_NAMES):
            val = features[key]
            if val is None or np.isnan(val) or np.isinf(val):
                raise FeatureValidationError(f"Feature '{key}' contains non-finite value: {val}")
            try:
                row[idx] = np.float32(val)
            except (ValueError, TypeError) as e:
                raise FeatureValidationError(f"Could not convert feature '{key}' value '{val}' to float32: {e}") from e

        return row

    # -------------------------------------------------------------------------
    # INFERENCE METHODS (SINGLE PAIR & SPARSE BATCH)
    # -------------------------------------------------------------------------
    def score_features_single(
        self,
        candidate_id: str,
        internship_id: str,
        features: Dict[str, Any],
        is_eligible: bool = True,
        eligibility_reasons: Sequence[str] = (),
    ) -> ScoredPairResult:
        """
        Scores a single pair from a pre-validated feature dictionary.
        Returns a ScoredPairResult preserving eligibility status and clipping the score to [0, 100].
        """
        feature_row = self.validate_features(features)
        X = feature_row.reshape(1, -1)

        raw_pred = float(self.model.predict(X)[0])
        clipped_score = float(np.clip(raw_pred, 0.0, 100.0))

        return ScoredPairResult(
            candidate_id=candidate_id,
            internship_id=internship_id,
            compatibility_score=round(clipped_score, 4),
            raw_score=round(raw_pred, 4),
            is_eligible=is_eligible,
            eligibility_reasons=tuple(eligibility_reasons),
            model_version=self.model_version,
            features=dict(features),
        )

    def score_pair(
        self,
        candidate: Any,
        internship: Any,
        is_eligible: bool = True,
        eligibility_reasons: Sequence[str] = (),
    ) -> ScoredPairResult:
        """
        Extracts features from domain objects and returns a scored pair result.
        """
        c_id = str(getattr(candidate, "candidate_id", "unknown_cand"))
        i_id = str(getattr(internship, "internship_id", "unknown_int"))

        features = self.extract_features(candidate, internship)
        return self.score_features_single(
            candidate_id=c_id,
            internship_id=i_id,
            features=features,
            is_eligible=is_eligible,
            eligibility_reasons=eligibility_reasons,
        )

    def score_batch(
        self,
        batch_items: Sequence[Tuple[str, str, Dict[str, Any], bool, Sequence[str]]],
    ) -> Dict[Tuple[str, str], ScoredPairResult]:
        """
        Executes vectorized batch scoring on a sparse sequence of candidate-internship choices.
        
        Args:
            batch_items: Sequence of tuples (candidate_id, internship_id, features_dict, is_eligible, eligibility_reasons).
            
        Returns:
            Sparse dictionary mapping (candidate_id, internship_id) -> ScoredPairResult.
            
        Raises:
            FeatureValidationError: On duplicate pairs, malformed features, or non-finite numbers.
            DemographicAttributeViolationError: On prohibited demographic fields.
        """
        if not batch_items:
            return {}

        n_items = len(batch_items)
        X_matrix = np.empty((n_items, len(APPROVED_FEATURE_NAMES)), dtype=np.float32)
        pair_keys = set()
        metadata_list = []

        for idx, (c_id, i_id, feat_dict, is_elig, reasons) in enumerate(batch_items):
            pair_key = (c_id, i_id)
            if pair_key in pair_keys:
                raise FeatureValidationError(f"Duplicate pair detected in batch scoring: {pair_key}")
            pair_keys.add(pair_key)

            row = self.validate_features(feat_dict)
            X_matrix[idx, :] = row
            metadata_list.append((c_id, i_id, feat_dict, is_elig, tuple(reasons)))

        # Vectorized batch prediction via CatBoost C++
        raw_preds = self.model.predict(X_matrix)
        clipped_scores = np.clip(raw_preds, 0.0, 100.0)

        active_cache = _active_run_cache.get()
        results: Dict[Tuple[str, str], ScoredPairResult] = {}
        for idx, (c_id, i_id, feat_dict, is_elig, reasons) in enumerate(metadata_list):
            raw_p = float(raw_preds[idx])
            clip_p = float(clipped_scores[idx])
            pair_key = (c_id, i_id)
            rounded_score = round(clip_p, 4)
            if active_cache is not None:
                active_cache[pair_key] = rounded_score

            results[pair_key] = ScoredPairResult(
                candidate_id=c_id,
                internship_id=i_id,
                compatibility_score=rounded_score,
                raw_score=round(raw_p, 4),
                is_eligible=is_elig,
                eligibility_reasons=reasons,
                model_version=self.model_version,
                features=feat_dict,
            )

        return results

    def score_candidate_choices_batch(
        self,
        stated_choices: Sequence[Tuple[Any, Any, bool, Sequence[str]]],
    ) -> Dict[Tuple[str, str], ScoredPairResult]:
        """
        Option A Batch Scoring:
        Scores all stated candidate choices (both eligible and ineligible).
        
        Args:
            stated_choices: Sequence of (candidate, internship, is_eligible, eligibility_reasons)
        """
        if not stated_choices:
            return {}

        batch_tuples = []
        for cand, int_listing, is_elig, reasons in stated_choices:
            c_id = str(getattr(cand, "candidate_id", "unknown_cand"))
            i_id = str(getattr(int_listing, "internship_id", "unknown_int"))
            feat_dict = self.extract_features(cand, int_listing)
            batch_tuples.append((c_id, i_id, feat_dict, is_elig, reasons))

        return self.score_batch(batch_tuples)

    # -------------------------------------------------------------------------
    # COMPATIBILITY SCORE PROVIDER PROTOCOL & RUN-SCOPED CACHE LIFECYCLE
    # -------------------------------------------------------------------------
    @contextmanager
    def run_scope(self):
        """
        Context manager defining a single allocation run score cache lifecycle.
        Within this context, scored pairs are cached in a thread-safe / context-isolated
        cache for O(1) lookup during Deferred Acceptance and validation.
        Upon exit (successful or exceptional), the cache is cleared and token reset.
        """
        token = _active_run_cache.set({})
        try:
            yield _active_run_cache.get()
        finally:
            active = _active_run_cache.get()
            if active is not None:
                active.clear()
            _active_run_cache.reset(token)

    @property
    def _score_cache(self) -> Dict[Tuple[str, str], float]:
        """
        Provides property access to the active run's cache.
        Returns the active cache if inside run_scope(), or an empty transient dict if outside.
        """
        active = _active_run_cache.get()
        if active is not None:
            return active
        return {}

    def get_compatibility_score(self, candidate: Any, internship: Any) -> float:
        """
        Fulfills the CompatibilityScoreProvider protocol in src.allocation.internship_priority.
        Returns a scalar compatibility score in [0.0, 100.0].
        Checks active run-scoped cache first for O(1) retrieval during matching.
        """
        active_cache = _active_run_cache.get()
        c_id = getattr(candidate, "candidate_id", None)
        i_id = getattr(internship, "internship_id", None)
        if active_cache is not None and c_id is not None and i_id is not None:
            pair_key = (str(c_id), str(i_id))
            if pair_key in active_cache:
                return active_cache[pair_key]

        res = self.score_pair(candidate, internship)
        if active_cache is not None and c_id is not None and i_id is not None:
            active_cache[(str(c_id), str(i_id))] = res.compatibility_score
        return res.compatibility_score

    def clear_cache(self) -> None:
        """Clears the active run score cache if inside a run scope."""
        active_cache = _active_run_cache.get()
        if active_cache is not None:
            active_cache.clear()
