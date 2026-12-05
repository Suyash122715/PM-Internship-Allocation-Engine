"""
Unit Tests for PMIS M6 Stage 1 EXP-09 Model Inference Service
=============================================================
Tests:
- Correct artifact loading & SHA-256 digest validation.
- SHA-256 mismatch rejection on corrupted files.
- Exact 12-feature ordering and schema enforcement.
- Prohibited demographic attribute rejection.
- Authoritative GPA imputation (75.0).
- Raw experience preservation (> 36 months unclipped).
- Location discrete mapping precedence (0/50/450 km).
- Education tier delta and eligibility parity for both eligible and ineligible pairs.
- Role family taxonomy matching & technology cluster umbrella.
- Option A scoring of ineligible choices while strictly preserving ineligibility.
- Guaranteed exclusion of ineligible choices from matching preference construction.
- Empty batch, duplicate pair, missing feature, NaN/Inf handling.
- Deterministic bounded scalar outputs in [0.0, 100.0].
- Sparse batch scoring without dense Cartesian product expansion.
"""

import sys
import os
import tempfile
import pytest
import numpy as np
from pathlib import Path
from dataclasses import dataclass, field
from typing import Tuple, Optional, Dict, Any, List

sys.path.insert(0, os.path.abspath("."))

from src.models.inference_service import (
    CompatibilityScoringService,
    ScoredPairResult,
    ModelArtifactIntegrityError,
    FeatureValidationError,
    DemographicAttributeViolationError,
    APPROVED_FEATURE_NAMES,
    PROHIBITED_FEATURE_NAMES,
    AUTHORITATIVE_GPA_IMPUTATION,
    EXP09_MODEL_APPROVED_SHA256,
    EXP09_PREPROCESSOR_APPROVED_SHA256,
)
from src.allocation.schemas import (
    CandidateProfile,
    InternshipListing,
    EducationTier,
    SocialCategory,
)
from src.allocation.eligibility import EligibilityEngine
from src.allocation.preference_builder import PreferenceBuilder


# =============================================================================
# FIXTURES
# =============================================================================
@pytest.fixture(scope="module")
def scoring_service():
    """Module-level singleton instance of the production scoring service."""
    return CompatibilityScoringService(verify_hashes=True)


def make_test_candidate(
    cand_id: str = "cand_001",
    edu_tier: str = "Graduate_Technical",
    skills: Tuple[str, ...] = ("Python", "SQL"),
    home_district: str = "Bengaluru",
    home_state: str = "Karnataka",
    role_family: Optional[str] = "technology",
    experience_months: int = 48,
    gpa: Optional[float] = 82.5,
    willing_to_relocate: bool = True,
    age: int = 22,
    income: float = 300000.0,
    govt_fam: bool = False,
) -> CandidateProfile:
    return CandidateProfile(
        candidate_id=cand_id,
        age=age,
        annual_family_income_inr=income,
        govt_job_family_member=govt_fam,
        highest_education_level=edu_tier,
        institution_type="Normal",
        degree_name="B.Tech Computer Science",
        social_category="GEN",
        is_aspirational_district=False,
        willing_to_relocate=willing_to_relocate,
        home_state=home_state,
        home_district=home_district,
        primary_skills=skills,
        experience_months=experience_months,
        gpa_or_percentage=gpa,
        role_family_preference=role_family,
    )


def make_test_internship(
    int_id: str = "int_001",
    min_edu_tier: str = "Graduate_Technical",
    required_skills: Tuple[str, ...] = ("Python", "Machine Learning"),
    work_district: str = "Bengaluru",
    work_state: str = "Karnataka",
    is_remote: bool = False,
    role_family: Optional[str] = "data",
    total_openings: int = 3,
) -> InternshipListing:
    return InternshipListing(
        internship_id=int_id,
        organization_name="AI Labs",
        min_education_tier=min_edu_tier,
        total_openings=total_openings,
        work_location_district=work_district,
        work_location_state=work_state,
        is_remote=is_remote,
        required_skills=required_skills,
        role_family=role_family,
    )


# =============================================================================
# 1. ARTIFACT INTEGRITY & HASH VALIDATION TESTS
# =============================================================================
class TestArtifactIntegrity:
    def test_successful_loading_and_hash_verification(self, scoring_service):
        assert scoring_service.model is not None
        assert scoring_service.preprocessor is not None
        assert scoring_service.model_version == "EXP-09"
        assert scoring_service.imputation_values.get("gpa_or_percentage") == 75.0

    def test_missing_model_file_raises_error(self):
        with pytest.raises(ModelArtifactIntegrityError, match="model artifact not found"):
            CompatibilityScoringService(model_path="non_existent_model.cbm")

    def test_missing_preprocessor_file_raises_error(self):
        with pytest.raises(ModelArtifactIntegrityError, match="preprocessor artifact not found"):
            CompatibilityScoringService(preprocessor_path="non_existent_preprocessor.joblib")

    def test_sha256_mismatch_rejection(self, tmp_path):
        # Create a corrupted dummy model file
        corrupt_model = tmp_path / "corrupt_model.cbm"
        corrupt_model.write_bytes(b"tampered model weights content")

        with pytest.raises(ModelArtifactIntegrityError, match="SHA-256 mismatch"):
            CompatibilityScoringService(
                model_path=corrupt_model,
                verify_hashes=True,
                expected_model_sha256=EXP09_MODEL_APPROVED_SHA256,
            )


# =============================================================================
# 2. FEATURE SCHEMA, ORDERING & REJECTION OF PROHIBITED ATTRIBUTES
# =============================================================================
class TestFeatureSchemaAndOrdering:
    def test_exact_12_feature_ordering(self, scoring_service):
        cand = make_test_candidate()
        listing = make_test_internship()
        features = scoring_service.extract_features(cand, listing)

        assert tuple(features.keys()) == APPROVED_FEATURE_NAMES
        assert len(features) == 12

    def test_demographic_attributes_strictly_rejected(self, scoring_service):
        cand = make_test_candidate()
        listing = make_test_internship()
        features = scoring_service.extract_features(cand, listing)

        for barred in PROHIBITED_FEATURE_NAMES:
            bad_features = dict(features)
            bad_features[barred] = "GEN"
            with pytest.raises(DemographicAttributeViolationError, match="Prohibited demographic"):
                scoring_service.validate_features(bad_features)

    def test_missing_feature_key_rejected(self, scoring_service):
        cand = make_test_candidate()
        listing = make_test_internship()
        features = scoring_service.extract_features(cand, listing)
        del features["skill_overlap_ratio"]

        with pytest.raises(FeatureValidationError, match="Missing required features"):
            scoring_service.validate_features(features)

    def test_unapproved_extra_feature_key_rejected(self, scoring_service):
        cand = make_test_candidate()
        listing = make_test_internship()
        features = scoring_service.extract_features(cand, listing)
        features["unapproved_custom_metric"] = 42.0

        with pytest.raises(FeatureValidationError, match="Unapproved feature keys"):
            scoring_service.validate_features(features)

    def test_nan_and_inf_features_rejected(self, scoring_service):
        cand = make_test_candidate()
        listing = make_test_internship()
        features = scoring_service.extract_features(cand, listing)

        features_nan = dict(features, gpa_or_percentage=float("nan"))
        with pytest.raises(FeatureValidationError, match="non-finite value"):
            scoring_service.validate_features(features_nan)

        features_inf = dict(features, location_distance_km=float("inf"))
        with pytest.raises(FeatureValidationError, match="non-finite value"):
            scoring_service.validate_features(features_inf)


# =============================================================================
# 3. FEATURE VALUE PARITY AND DOMAIN EXTRACTION RULES
# =============================================================================
class TestFeatureExtractionParity:
    def test_authoritative_gpa_imputation(self, scoring_service):
        # Candidate with None GPA -> imputed from serialized preprocessor (75.0)
        cand_none = make_test_candidate(gpa=None)
        listing = make_test_internship()
        assert scoring_service.extract_features(cand_none, listing)["gpa_or_percentage"] == 75.0

        # Candidate with NaN GPA -> imputed from serialized preprocessor (75.0)
        cand_nan = make_test_candidate(gpa=float("nan"))
        assert scoring_service.extract_features(cand_nan, listing)["gpa_or_percentage"] == 75.0

        # Explicit 0.0 GPA -> preserved as 0.0 (never treated as missing)
        cand_zero = make_test_candidate(gpa=0.0)
        assert scoring_service.extract_features(cand_zero, listing)["gpa_or_percentage"] == 0.0

        # Explicit valid GPA -> preserved without alteration
        cand_valid = make_test_candidate(gpa=88.4)
        assert scoring_service.extract_features(cand_valid, listing)["gpa_or_percentage"] == 88.4

    def test_raw_experience_unclipped_above_36_months(self, scoring_service):
        # Candidate with 60 months (5 years) experience
        cand = make_test_candidate(experience_months=60)
        listing = make_test_internship()
        features = scoring_service.extract_features(cand, listing)

        # Must NOT be clipped to 36 months
        assert features["experience_months"] == 60.0

    def test_location_discrete_mapping_precedence(self, scoring_service):
        # Case A: Same District
        cand_local = make_test_candidate(home_district="Pune", home_state="Maharashtra")
        int_local = make_test_internship(work_district="Pune", work_state="Maharashtra", is_remote=False)
        feat_local = scoring_service.extract_features(cand_local, int_local)
        assert feat_local["is_same_district"] == 1.0
        assert feat_local["is_same_state"] == 1.0
        assert feat_local["location_distance_km"] == 0.0

        # Case B: Same State, Different District
        cand_regional = make_test_candidate(home_district="Nagpur", home_state="Maharashtra")
        feat_regional = scoring_service.extract_features(cand_regional, int_local)
        assert feat_regional["is_same_district"] == 0.0
        assert feat_regional["is_same_state"] == 1.0
        assert feat_regional["location_distance_km"] == 50.0

        # Case C: Different State (Interstate)
        cand_distant = make_test_candidate(home_district="Jaipur", home_state="Rajasthan")
        feat_distant = scoring_service.extract_features(cand_distant, int_local)
        assert feat_distant["is_same_district"] == 0.0
        assert feat_distant["is_same_state"] == 0.0
        assert feat_distant["location_distance_km"] == 450.0

        # Case D: Remote Role (Distance = 0.0)
        int_remote = make_test_internship(work_district="Pune", work_state="Maharashtra", is_remote=True)
        feat_remote = scoring_service.extract_features(cand_distant, int_remote)
        assert feat_remote["is_remote"] == 1.0
        assert feat_remote["location_distance_km"] == 0.0

    def test_required_skill_coverage_not_jaccard(self, scoring_service):
        # Candidate has 5 skills, listing requires 2 skills. Candidate matches 2 out of 2.
        cand = make_test_candidate(skills=("Python", "SQL", "Docker", "Java", "C++"))
        listing = make_test_internship(required_skills=("Python", "SQL"))
        feat = scoring_service.extract_features(cand, listing)

        # Required skill coverage = 2/2 = 1.0 (100%)
        # Jaccard would be 2/5 = 0.40
        assert feat["skill_overlap_ratio"] == 1.0

    def test_education_parity_eligible_and_ineligible(self, scoring_service):
        # Eligible: Candidate (Graduate_Technical, rank 6) vs Internship (Polytechnic, rank 4)
        c_elig = make_test_candidate(edu_tier="Graduate_Technical")
        i_floor = make_test_internship(min_edu_tier="Polytechnic_Diploma")
        f_elig = scoring_service.extract_features(c_elig, i_floor)

        assert f_elig["education_tier_delta"] == 2.0
        assert f_elig["is_education_eligible"] == 1.0

        # Ineligible: Candidate (10th_Pass, rank 1) vs Internship (Graduate_Technical, rank 6)
        c_inelig = make_test_candidate(edu_tier="10th_Pass")
        i_tech = make_test_internship(min_edu_tier="Graduate_Technical")
        f_inelig = scoring_service.extract_features(c_inelig, i_tech)

        assert f_inelig["education_tier_delta"] == -5.0
        assert f_inelig["is_education_eligible"] == 0.0

    def test_role_family_taxonomy_and_tech_umbrella(self, scoring_service):
        # Exact match
        c_retail = make_test_candidate(role_family="retail")
        i_retail = make_test_internship(role_family="retail")
        assert scoring_service.extract_features(c_retail, i_retail)["is_role_family_match"] == 1.0

        # Tech umbrella: "technology" candidate matches "backend" internship
        c_tech = make_test_candidate(role_family="technology")
        i_back = make_test_internship(role_family="backend")
        assert scoring_service.extract_features(c_tech, i_back)["is_role_family_match"] == 1.0

        # Tech umbrella: "it" candidate matches "data" internship
        c_it = make_test_candidate(role_family="it")
        i_data = make_test_internship(role_family="data")
        assert scoring_service.extract_features(c_it, i_data)["is_role_family_match"] == 1.0

        # Disjoint: "retail" candidate does not match "manufacturing" internship
        i_mfg = make_test_internship(role_family="manufacturing")
        assert scoring_service.extract_features(c_retail, i_mfg)["is_role_family_match"] == 0.0

        # Missing / blank / whitespace role families never produce false matches
        c_blank = make_test_candidate(role_family="   ")
        i_blank = make_test_internship(role_family="")
        c_none = make_test_candidate(role_family=None)
        i_none = make_test_internship(role_family=None)
        assert scoring_service.extract_features(c_blank, i_blank)["is_role_family_match"] == 0.0
        assert scoring_service.extract_features(c_none, i_none)["is_role_family_match"] == 0.0
        assert scoring_service.extract_features(c_tech, i_none)["is_role_family_match"] == 0.0
        assert scoring_service.extract_features(c_none, i_back)["is_role_family_match"] == 0.0


# =============================================================================
# 4. OPTION A: SCORING INELIGIBLE CHOICES & PRESERVING ELIGIBILITY SEPARATION
# =============================================================================
class TestOptionAScoringAndEligibilitySeparation:
    def test_ineligible_choice_receives_valid_score_while_remaining_ineligible(self, scoring_service):
        # 10th pass candidate applying for Graduate Technical internship (Ineligible on tier)
        c_inelig = make_test_candidate(cand_id="cand_inelig", edu_tier="10th_Pass")
        i_grad = make_test_internship(int_id="int_grad", min_edu_tier="Graduate_Technical")

        # Evaluate eligibility via statutory engine
        ee = EligibilityEngine()
        elig = ee.check_pair_eligibility(c_inelig, i_grad)
        assert not elig.is_eligible

        # Score choice under Option A
        res = scoring_service.score_pair(
            candidate=c_inelig,
            internship=i_grad,
            is_eligible=elig.is_eligible,
            eligibility_reasons=elig.failure_reasons,
        )

        # Verification: Choice receives a valid score, but is_eligible is False
        assert 0.0 <= res.compatibility_score <= 100.0
        assert res.is_eligible is False
        assert len(res.eligibility_reasons) > 0
        assert "RULE-02" in res.eligibility_reasons[0]

    def test_ineligible_choices_prevented_from_entering_matching_preferences(self, scoring_service):
        # Verify that Option A scores both, but PreferenceBuilder strictly prunes ineligibles
        c_cand = make_test_candidate(cand_id="cand_test", edu_tier="10th_Pass")
        i_valid = make_test_internship(int_id="int_valid", min_edu_tier="10th_Pass")
        i_invalid = make_test_internship(int_id="int_invalid", min_edu_tier="Graduate_Technical")

        cands_dict = {c_cand.candidate_id: c_cand}
        ints_dict = {i_valid.internship_id: i_valid, i_invalid.internship_id: i_invalid}

        stated_choices = [
            (c_cand, i_valid, True, ()),
            (c_cand, i_invalid, False, ("Candidate education tier does not meet required minimum",)),
        ]

        # 1. Option A Scores both choices
        scored_dict = scoring_service.score_candidate_choices_batch(stated_choices)
        assert len(scored_dict) == 2
        assert scored_dict[(c_cand.candidate_id, i_valid.internship_id)].is_eligible is True
        assert scored_dict[(c_cand.candidate_id, i_invalid.internship_id)].is_eligible is False

        # 2. PreferenceBuilder prunes the ineligible choice from matching preferences
        from src.allocation.schemas import CandidatePreference
        raw_prefs = [
            CandidatePreference(candidate_id=c_cand.candidate_id, internship_id=i_valid.internship_id, preference_rank=1),
            CandidatePreference(candidate_id=c_cand.candidate_id, internship_id=i_invalid.internship_id, preference_rank=2),
        ]

        pb = PreferenceBuilder(eligibility_engine=EligibilityEngine())
        pref_result = pb.build_preferences(raw_prefs, cands_dict, ints_dict)

        # Only the eligible internship appears in matching preferences
        assert pref_result.candidate_preferences[c_cand.candidate_id] == [i_valid.internship_id]
        # Ineligible choice is safely recorded in pruned audit records
        assert len(pref_result.pruned_records) == 1
        assert pref_result.pruned_records[0].internship_id == i_invalid.internship_id


# =============================================================================
# 5. BATCH INFERENCE, BOUNDS, DETERMINISM & ERROR HANDLING
# =============================================================================
class TestBatchInferenceAndErrorHandling:
    def test_empty_batch_handling(self, scoring_service):
        res = scoring_service.score_batch([])
        assert res == {}

    def test_duplicate_pair_in_batch_raises_error(self, scoring_service):
        cand = make_test_candidate()
        listing = make_test_internship()
        features = scoring_service.extract_features(cand, listing)

        batch = [
            (cand.candidate_id, listing.internship_id, features, True, ()),
            (cand.candidate_id, listing.internship_id, features, True, ()),
        ]

        with pytest.raises(FeatureValidationError, match="Duplicate pair detected"):
            scoring_service.score_batch(batch)

    def test_output_bounds_and_determinism(self, scoring_service):
        cand = make_test_candidate()
        listing = make_test_internship()
        features = scoring_service.extract_features(cand, listing)

        res1 = scoring_service.score_features_single("c1", "i1", features)
        res2 = scoring_service.score_features_single("c1", "i1", features)

        assert 0.0 <= res1.compatibility_score <= 100.0
        assert res1.compatibility_score == res2.compatibility_score
        assert res1.raw_score == res2.raw_score

    def test_sparse_batch_scoring_without_cartesian_expansion(self, scoring_service):
        # 3 candidates with 2 stated choices each (Total = 6 pairs, NOT 3 x 2 = 6 dense, but e.g. 5 cands x 10 jobs = 50 vs 10 pairs)
        cands = [make_test_candidate(f"c_{i}") for i in range(5)]
        internships = [make_test_internship(f"int_{j}") for j in range(10)]

        # Sparse selection: each candidate lists only 2 internships (Total 10 pairs, NOT 50)
        sparse_choices = []
        for i, c in enumerate(cands):
            # Propose to int_i and int_(i+1)
            sparse_choices.append((c, internships[i % 10], True, ()))
            sparse_choices.append((c, internships[(i + 1) % 10], True, ()))

        assert len(sparse_choices) == 10  # Sparse: 10 pairs, dense would be 50

        results = scoring_service.score_candidate_choices_batch(sparse_choices)
        assert len(results) == 10
        for pair_key, scored in results.items():
            assert 0.0 <= scored.compatibility_score <= 100.0
            assert scored.is_eligible is True

    def test_compatibility_score_provider_protocol_compliance(self, scoring_service):
        cand = make_test_candidate()
        listing = make_test_internship()

        score = scoring_service.get_compatibility_score(cand, listing)
        assert isinstance(score, float)
        assert 0.0 <= score <= 100.0
