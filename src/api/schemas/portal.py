"""
Student & Company Portal Request and Response Schemas
=====================================================
Defines strict Pydantic v2 contracts for student profiles, ranked preferences
(up to 5), statutory eligibility checks, and company-owned internship listings.
"""

from __future__ import annotations
from typing import Dict, List, Optional
from pydantic import BaseModel, Field, field_validator, model_validator

from src.allocation.schemas import EducationTier, SocialCategory
from src.api.schemas.common import PaginationMetadata

VALID_EDUCATION_TIERS = {tier.value for tier in EducationTier}
VALID_SOCIAL_CATEGORIES = {cat.value for cat in SocialCategory}


def _normalize_education_tier(value: str) -> str:
    cleaned = str(value).strip()
    for tier in VALID_EDUCATION_TIERS:
        if cleaned.lower() == tier.lower():
            return tier
    raise ValueError(
        f"Invalid education tier '{value}'. Must be one of: {sorted(VALID_EDUCATION_TIERS)}."
    )


def _normalize_social_category(value: str) -> str:
    cleaned = str(value).upper().strip().replace("-", "_").replace(" ", "_")
    if cleaned not in VALID_SOCIAL_CATEGORIES:
        raise ValueError(
            f"Invalid social_category '{value}'. Must be one of: {sorted(VALID_SOCIAL_CATEGORIES)}."
        )
    return cleaned


def _clean_skill_list(skills: List[str]) -> List[str]:
    seen = set()
    cleaned: List[str] = []
    for item in skills:
        s = str(item).strip()
        if s and s.lower() not in seen:
            seen.add(s.lower())
            cleaned.append(s)
    return cleaned


def _normalize_optional_role_family(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    cleaned = str(value).strip().lower()
    return cleaned if cleaned else None


class StudentProfileUpsertRequest(BaseModel):
    """Payload to create or update the authenticated student's own profile."""

    full_name: str = Field(..., min_length=1, max_length=160)
    age: int = Field(..., ge=14, le=100)
    annual_family_income_inr: float = Field(..., ge=0.0)
    govt_job_family_member: bool = Field(default=False)
    highest_education_level: str = Field(..., description="One of PMIS EducationTier values")
    institution_type: Optional[str] = Field(default="Normal", max_length=64)
    degree_name: Optional[str] = Field(default=None, max_length=128)
    social_category: str = Field(default="GEN")
    home_state: Optional[str] = Field(default=None, max_length=64)
    home_district: Optional[str] = Field(default=None, max_length=64)
    willing_to_relocate: bool = Field(default=True)
    primary_skills: List[str] = Field(default_factory=list, max_length=30)
    experience_months: int = Field(default=0, ge=0, le=240)
    gpa_or_percentage: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    role_family_preference: Optional[str] = Field(default=None, max_length=64)
    prior_nats_naps: bool = Field(
        ...,
        description="RULE-07: Explicit declaration whether candidate completed prior NATS/NAPS apprenticeship",
    )
    active_govt_skill_training: bool = Field(
        ...,
        description="RULE-07: Explicit declaration whether candidate is currently enrolled in govt skill training",
    )
    gender: Optional[str] = Field(default=None, max_length=16)
    pwd_status: bool = Field(default=False)
    pwd_type: Optional[str] = Field(default=None, max_length=64)

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("full_name must not be blank.")
        return s

    @field_validator("highest_education_level")
    @classmethod
    def validate_education_level(cls, v: str) -> str:
        return _normalize_education_tier(v)

    @field_validator("social_category")
    @classmethod
    def validate_social_category(cls, v: str) -> str:
        return _normalize_social_category(v)

    @field_validator("primary_skills")
    @classmethod
    def validate_skills(cls, v: List[str]) -> List[str]:
        return _clean_skill_list(v)

    @field_validator("role_family_preference")
    @classmethod
    def validate_role_family_preference(cls, v: Optional[str]) -> Optional[str]:
        return _normalize_optional_role_family(v)


class StudentProfileResponse(BaseModel):
    """Persisted student profile with statutory eligibility summary."""

    student_id: str
    full_name: str
    email: Optional[str] = None
    phone_number: Optional[str] = None
    college_university: Optional[str] = None
    branch: Optional[str] = None
    graduation_year: Optional[int] = None
    profile_completed: bool = True
    age: Optional[int] = None
    annual_family_income_inr: Optional[float] = None
    govt_job_family_member: bool
    highest_education_level: Optional[str] = None
    institution_type: Optional[str] = None
    degree_name: Optional[str] = None
    social_category: str
    home_state: Optional[str] = None
    home_district: Optional[str] = None
    willing_to_relocate: bool
    primary_skills: List[str]
    experience_months: int
    gpa_or_percentage: Optional[float] = None
    role_family_preference: Optional[str] = None
    prior_nats_naps: Optional[bool] = None
    active_govt_skill_training: Optional[bool] = None
    rule07_declaration_source: Optional[str] = None
    rule07_requires_declaration: bool = False
    gender: Optional[str] = None
    pwd_status: bool = False
    pwd_type: Optional[str] = None
    statutory_eligible: bool
    statutory_failure_reasons: List[str] = Field(default_factory=list)
    updated_at: str


class CompanyInternshipCreateRequest(BaseModel):
    """Payload for an EMPLOYER to create an internship listing under its own organization_id."""

    internship_id: Optional[str] = Field(default=None, min_length=3, max_length=64)
    organization_name: str = Field(..., min_length=1, max_length=160)
    title: str = Field(..., min_length=2, max_length=160)
    description: str = Field(default="", max_length=4000)
    role_family: Optional[str] = Field(default=None, max_length=64)
    min_education_tier: str = Field(...)
    total_openings: int = Field(..., ge=1, le=5000)
    work_location_district: Optional[str] = Field(default=None, max_length=64)
    work_location_state: Optional[str] = Field(default=None, max_length=64)
    is_remote: bool = Field(default=False)
    required_skills: List[str] = Field(default_factory=list, max_length=30)
    social_category_quotas: Dict[str, int] = Field(default_factory=dict)
    women_reservation_pct: float = Field(default=33.0, ge=0.0, le=100.0)
    pwd_reservation_pct: float = Field(default=4.0, ge=0.0, le=100.0)
    monthly_stipend_inr: float = Field(default=5000.0, ge=0.0)
    duration_months: int = Field(default=6, ge=1, le=36)
    is_active: bool = Field(default=True)

    @field_validator("organization_name", "title")
    @classmethod
    def validate_non_blank(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("Field must not be blank.")
        return s

    @field_validator("min_education_tier")
    @classmethod
    def validate_min_education(cls, v: str) -> str:
        return _normalize_education_tier(v)

    @field_validator("required_skills")
    @classmethod
    def validate_req_skills(cls, v: List[str]) -> List[str]:
        return _clean_skill_list(v)

    @field_validator("role_family")
    @classmethod
    def validate_role_family(cls, v: Optional[str]) -> Optional[str]:
        return _normalize_optional_role_family(v)

    @field_validator("social_category_quotas")
    @classmethod
    def validate_quotas(cls, v: Dict[str, int]) -> Dict[str, int]:
        normalized: Dict[str, int] = {}
        for k, count in v.items():
            cat = _normalize_social_category(k)
            if count < 0:
                raise ValueError(f"Quota count for '{cat}' must be >= 0.")
            normalized[cat] = int(count)
        return normalized

    @model_validator(mode="after")
    def validate_quota_sum_within_openings(self) -> CompanyInternshipCreateRequest:
        quota_sum = sum(self.social_category_quotas.values())
        if quota_sum > self.total_openings:
            raise ValueError(
                f"Sum of social_category_quotas ({quota_sum}) cannot exceed total_openings ({self.total_openings})."
            )
        return self


class CompanyInternshipUpdateRequest(BaseModel):
    """Payload for an EMPLOYER to update an existing listing belonging to its organization_id."""

    organization_name: Optional[str] = Field(default=None, min_length=1, max_length=160)
    title: Optional[str] = Field(default=None, min_length=2, max_length=160)
    description: Optional[str] = Field(default=None, max_length=4000)
    role_family: Optional[str] = Field(default=None, max_length=64)
    min_education_tier: Optional[str] = Field(default=None)
    total_openings: Optional[int] = Field(default=None, ge=1, le=5000)
    work_location_district: Optional[str] = Field(default=None, max_length=64)
    work_location_state: Optional[str] = Field(default=None, max_length=64)
    is_remote: Optional[bool] = Field(default=None)
    required_skills: Optional[List[str]] = Field(default=None, max_length=30)
    social_category_quotas: Optional[Dict[str, int]] = Field(default=None)
    women_reservation_pct: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    pwd_reservation_pct: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    monthly_stipend_inr: Optional[float] = Field(default=None, ge=0.0)
    duration_months: Optional[int] = Field(default=None, ge=1, le=36)
    is_active: Optional[bool] = Field(default=None)

    @field_validator("min_education_tier")
    @classmethod
    def validate_min_education(cls, v: Optional[str]) -> Optional[str]:
        return _normalize_education_tier(v) if v is not None else None

    @field_validator("required_skills")
    @classmethod
    def validate_req_skills(cls, v: Optional[List[str]]) -> Optional[List[str]]:
        return _clean_skill_list(v) if v is not None else None

    @field_validator("role_family")
    @classmethod
    def validate_role_family(cls, v: Optional[str]) -> Optional[str]:
        return _normalize_optional_role_family(v)

    @field_validator("social_category_quotas")
    @classmethod
    def validate_quotas(cls, v: Optional[Dict[str, int]]) -> Optional[Dict[str, int]]:
        if v is None:
            return None
        normalized: Dict[str, int] = {}
        for k, count in v.items():
            cat = _normalize_social_category(k)
            if count < 0:
                raise ValueError(f"Quota count for '{cat}' must be >= 0.")
            normalized[cat] = int(count)
        return normalized


class InternshipListingResponse(BaseModel):
    """Persisted internship listing owned by an employer organization."""

    internship_id: str
    organization_id: str
    organization_name: str
    title: str
    description: str
    role_family: Optional[str] = None
    min_education_tier: str
    total_openings: int
    work_location_district: Optional[str] = None
    work_location_state: Optional[str] = None
    is_remote: bool
    required_skills: List[str]
    social_category_quotas: Dict[str, int]
    women_reservation_pct: float = 33.0
    pwd_reservation_pct: float = 4.0
    monthly_stipend_inr: float
    duration_months: int
    is_active: bool
    created_at: str
    updated_at: str


class CompanyInternshipListResponse(BaseModel):
    """Paginated organization-scoped internship directory."""

    organization_id: str
    internships: List[InternshipListingResponse]
    pagination: PaginationMetadata


class StudentCatalogItemResponse(BaseModel):
    """Catalog opening paired with server-evaluated statutory eligibility (separate from ML compatibility)."""

    internship_id: str
    organization_name: str
    title: str
    description: str
    role_family: Optional[str] = None
    min_education_tier: str
    total_openings: int
    work_location_district: Optional[str] = None
    work_location_state: Optional[str] = None
    is_remote: bool
    required_skills: List[str]
    monthly_stipend_inr: float
    duration_months: int
    is_eligible: Optional[bool] = None
    eligibility_reasons: List[str] = Field(default_factory=list)


class StudentCatalogResponse(BaseModel):
    """Paginated student internship catalog response."""

    profile_complete: bool
    internships: List[StudentCatalogItemResponse]
    pagination: PaginationMetadata


class EligibilityCheckResponse(BaseModel):
    """Detailed statutory eligibility verification for a candidate-internship pair."""

    student_id: str
    internship_id: str
    is_eligible: bool
    failure_reasons: List[str] = Field(default_factory=list)
    statutory_scope: str = Field(
        default=(
            "Evaluated using EligibilityEngine statutory rules (RULE-01..RULE-06). "
            "Separate from advisory ML compatibility prediction; horizontal reservations remain deferred."
        )
    )


class StudentPreferenceEntry(BaseModel):
    """Single ranked internship entry submitted by a student."""

    internship_id: str = Field(..., min_length=1, max_length=64)
    preference_rank: int = Field(..., ge=1, le=5)


class StudentPreferencesPutRequest(BaseModel):
    """Ranked preference list (maximum 5 entries, sequential ranks 1..N)."""

    preferences: List[StudentPreferenceEntry] = Field(..., max_length=5)

    @model_validator(mode="after")
    def validate_unique_and_sequential(self) -> StudentPreferencesPutRequest:
        seen_ids = set()
        seen_ranks = set()
        for entry in self.preferences:
            iid = entry.internship_id.strip()
            if not iid:
                raise ValueError("internship_id must not be blank.")
            if iid in seen_ids:
                raise ValueError(f"Duplicate internship_id '{iid}' in preferences.")
            if entry.preference_rank in seen_ranks:
                raise ValueError(f"Duplicate preference_rank '{entry.preference_rank}' in preferences.")
            seen_ids.add(iid)
            seen_ranks.add(entry.preference_rank)

        expected_ranks = set(range(1, len(self.preferences) + 1))
        if seen_ranks != expected_ranks:
            raise ValueError(
                f"Preference ranks must be contiguous starting at 1 "
                f"(expected {sorted(expected_ranks)}, got {sorted(seen_ranks)})."
            )
        return self


class StudentPreferenceItemResponse(BaseModel):
    """Persisted preference joined with internship summary."""

    preference_rank: int
    internship_id: str
    title: str
    organization_name: str
    role_family: Optional[str] = None
    work_location_district: Optional[str] = None
    work_location_state: Optional[str] = None
    is_remote: bool
    min_education_tier: str
    monthly_stipend_inr: float
    duration_months: int
    is_active: bool
    is_eligible: bool
    eligibility_reasons: List[str] = Field(default_factory=list)


class StudentPreferencesResponse(BaseModel):
    """Student's persisted preference list."""

    student_id: str
    max_preferences: int = 5
    locked_by_run_id: Optional[str] = None
    preferences: List[StudentPreferenceItemResponse]
