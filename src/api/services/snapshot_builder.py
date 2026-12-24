"""
PMIS Database Snapshot Builder & Preference Lock Helpers
========================================================
Bridges persisted StudentProfile, InternshipListingRecord, and StudentPreferenceRecord
tables into deterministic, immutable AllocationSnapshot payloads matching the allocation
pipeline schemas without modifying the protected allocation engine.
"""

from __future__ import annotations
import math
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.allocation.eligibility import EligibilityEngine
from src.allocation.schemas import CandidateProfile, EducationTier, SocialCategory
from src.api.errors import APIError
from src.database.models import (
    AllocationRun,
    AllocationSnapshot,
    InternshipListingRecord,
    StudentPreferenceRecord,
    StudentProfile,
)


@dataclass(frozen=True)
class SnapshotMarketBuildResult:
    """Deterministic market lists and provenance produced for an allocation run."""

    candidates: List[Dict[str, Any]]
    internships: List[Dict[str, Any]]
    preferences: List[Dict[str, Any]]
    data_source: str


def _normalize_optional_role_family(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    cleaned = str(value).strip().lower()
    return cleaned if cleaned else None


def _clean_optional_gpa(value: Optional[float]) -> Optional[float]:
    if value is None:
        return None
    parsed = float(value)
    return None if math.isnan(parsed) else parsed


def _validate_and_serialize_candidate(
    profile: StudentProfile,
    eligibility_engine: EligibilityEngine,
) -> Optional[Dict[str, Any]]:
    # Registered students who have not yet completed statutory onboarding are skipped until ready
    if (
        profile.age is None
        or profile.annual_family_income_inr is None
        or not profile.highest_education_level
    ):
        return None
    if int(profile.age) < 1 or int(profile.age) > 100:
        raise APIError(
            message=f"Student profile '{profile.student_id}' has invalid age={profile.age}.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code="INVALID_STUDENT_PROFILE",
        )
    if float(profile.annual_family_income_inr) < 0.0:
        raise APIError(
            message=f"Student profile '{profile.student_id}' has negative annual_family_income_inr.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code="INVALID_STUDENT_PROFILE",
        )
    if EducationTier.tier_rank(profile.highest_education_level) == 0:
        raise APIError(
            message=(
                f"Student profile '{profile.student_id}' has unsupported "
                f"highest_education_level='{profile.highest_education_level}'."
            ),
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code="INVALID_STUDENT_PROFILE",
        )

    social_cat = SocialCategory.normalize(profile.social_category or "GEN")
    gpa_val = _clean_optional_gpa(profile.gpa_or_percentage)
    rf_pref = _normalize_optional_role_family(profile.role_family_preference)
    cand_dc = CandidateProfile(
        candidate_id=profile.student_id,
        age=int(profile.age),
        annual_family_income_inr=float(profile.annual_family_income_inr),
        govt_job_family_member=bool(profile.govt_job_family_member),
        highest_education_level=str(profile.highest_education_level),
        institution_type=profile.institution_type or "Normal",
        degree_name=profile.degree_name,
        social_category=social_cat,
        home_state=profile.home_state,
        home_district=profile.home_district,
        willing_to_relocate=bool(profile.willing_to_relocate),
        primary_skills=tuple(profile.primary_skills or []),
        experience_months=int(profile.experience_months or 0),
        gpa_or_percentage=gpa_val,
        role_family_preference=rf_pref,
        gender=profile.gender,
        pwd_status=bool(profile.pwd_status),
        pwd_type=profile.pwd_type,
        prior_nats_naps=profile.prior_nats_naps,
        active_govt_skill_training=profile.active_govt_skill_training,
        rule07_declaration_source=profile.rule07_declaration_source,
    )
    if not eligibility_engine.check_candidate_statutory_eligibility(
        cand_dc,
        require_rule07_declaration=True,
    ).is_eligible:
        return None

    return {
        "candidate_id": profile.student_id,
        "age": int(profile.age),
        "annual_family_income_inr": float(profile.annual_family_income_inr),
        "govt_job_family_member": bool(profile.govt_job_family_member),
        "highest_education_level": str(profile.highest_education_level),
        "institution_type": profile.institution_type or "Normal",
        "degree_name": profile.degree_name,
        "social_category": social_cat,
        "is_aspirational_district": False,
        "willing_to_relocate": bool(profile.willing_to_relocate),
        "home_state": profile.home_state,
        "home_district": profile.home_district,
        "gender": profile.gender,
        "pwd_status": bool(profile.pwd_status),
        "pwd_type": profile.pwd_type,
        "prior_nats_naps": profile.prior_nats_naps,
        "active_govt_skill_training": profile.active_govt_skill_training,
        "rule07_declaration_source": profile.rule07_declaration_source,
        "primary_skills": list(profile.primary_skills or []),
        "experience_months": int(profile.experience_months or 0),
        "gpa_or_percentage": gpa_val,
        "role_family_preference": rf_pref,
    }


def _validate_and_serialize_listing(rec: InternshipListingRecord) -> Dict[str, Any]:
    if int(rec.total_openings) < 1:
        raise APIError(
            message=f"Active internship listing '{rec.internship_id}' has invalid total_openings={rec.total_openings}.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code="INVALID_INTERNSHIP_LISTING",
        )

    if EducationTier.tier_rank(rec.min_education_tier) == 0:
        raise APIError(
            message=(
                f"Active internship listing '{rec.internship_id}' has unsupported "
                f"min_education_tier='{rec.min_education_tier}'."
            ),
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code="INVALID_INTERNSHIP_LISTING",
        )

    quotas: Dict[str, int] = {}
    for raw_cat, raw_count in (rec.social_category_quotas or {}).items():
        cat = SocialCategory.normalize(raw_cat)
        count = int(raw_count)
        if count < 0:
            raise APIError(
                message=f"Active internship listing '{rec.internship_id}' has negative quota for '{cat}'.",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="INVALID_INTERNSHIP_LISTING",
            )
        quotas[cat] = quotas.get(cat, 0) + count

    if sum(quotas.values()) > int(rec.total_openings):
        raise APIError(
            message=(
                f"Active internship listing '{rec.internship_id}' has quota sum {sum(quotas.values())} "
                f"exceeding total_openings {rec.total_openings}."
            ),
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code="INVALID_INTERNSHIP_LISTING",
        )

    return {
        "internship_id": rec.internship_id,
        "organization_name": rec.organization_name,
        "min_education_tier": rec.min_education_tier,
        "total_openings": int(rec.total_openings),
        "work_location_district": rec.work_location_district,
        "work_location_state": rec.work_location_state,
        "is_remote": bool(rec.is_remote),
        "required_skills": list(rec.required_skills or []),
        "social_category_quotas": quotas,
        "women_reservation_pct": float(
            33.0 if rec.women_reservation_pct is None else rec.women_reservation_pct
        ),
        "pwd_reservation_pct": float(
            4.0 if rec.pwd_reservation_pct is None else rec.pwd_reservation_pct
        ),
        "monthly_stipend_inr": float(rec.monthly_stipend_inr),
        "role_family": _normalize_optional_role_family(rec.role_family),
    }


def _load_database_market(
    session: Session,
    *,
    candidate_ids_filter: Optional[Sequence[str]] = None,
    internship_ids_filter: Optional[Sequence[str]] = None,
    require_non_empty: bool = False,
) -> SnapshotMarketBuildResult:
    cand_stmt = select(StudentProfile).order_by(StudentProfile.student_id.asc())
    if candidate_ids_filter:
        cand_stmt = cand_stmt.where(StudentProfile.student_id.in_(list(candidate_ids_filter)))
    profiles = session.execute(cand_stmt).scalars().all()

    int_stmt = (
        select(InternshipListingRecord)
        .where(InternshipListingRecord.is_active.is_(True))
        .order_by(InternshipListingRecord.internship_id.asc())
    )
    if internship_ids_filter:
        int_stmt = int_stmt.where(InternshipListingRecord.internship_id.in_(list(internship_ids_filter)))
    listings = session.execute(int_stmt).scalars().all()

    eligibility_engine = EligibilityEngine()
    candidates_raw: List[Dict[str, Any]] = []
    for p in profiles:
        serialized = _validate_and_serialize_candidate(p, eligibility_engine)
        if serialized is not None:
            candidates_raw.append(serialized)

    internships_raw = [_validate_and_serialize_listing(r) for r in listings]

    if require_non_empty and (not candidates_raw or not internships_raw):
        raise APIError(
            message=(
                "Database-backed allocation requires at least one statutorily eligible student profile "
                "and one active company internship listing."
            ),
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code="EMPTY_DATABASE_MARKET",
            details=[
                f"student_profiles_found={len(profiles)}",
                f"eligible_students_found={len(candidates_raw)}",
                f"active_internships_found={len(internships_raw)}",
            ],
        )

    cand_id_set = {c["candidate_id"] for c in candidates_raw}
    int_id_set = {i["internship_id"] for i in internships_raw}

    preferences_raw: List[Dict[str, Any]] = []
    if cand_id_set and int_id_set:
        pref_stmt = (
            select(StudentPreferenceRecord)
            .where(
                StudentPreferenceRecord.student_id.in_(sorted(cand_id_set)),
                StudentPreferenceRecord.internship_id.in_(sorted(int_id_set)),
            )
            .order_by(
                StudentPreferenceRecord.student_id.asc(),
                StudentPreferenceRecord.preference_rank.asc(),
            )
        )
        pref_rows = session.execute(pref_stmt).scalars().all()

        # Re-number contiguously per candidate in case an inactive listing was filtered out.
        per_candidate_rank: Dict[str, int] = {}
        for pref in pref_rows:
            next_rank = per_candidate_rank.get(pref.student_id, 0) + 1
            per_candidate_rank[pref.student_id] = next_rank
            preferences_raw.append(
                {
                    "candidate_id": pref.student_id,
                    "internship_id": pref.internship_id,
                    "preference_rank": next_rank,
                }
            )

    source_tag = "database" if (candidates_raw or internships_raw or preferences_raw or require_non_empty) else "empty"
    return SnapshotMarketBuildResult(
        candidates=candidates_raw,
        internships=internships_raw,
        preferences=preferences_raw,
        data_source=source_tag,
    )


def build_market_payload_from_request(
    session: Session,
    *,
    data_source: str,
    candidates: Optional[List[Dict[str, Any]]],
    internships: Optional[List[Dict[str, Any]]],
    preferences: Optional[List[Dict[str, Any]]],
    candidate_ids_filter: Optional[List[str]] = None,
    internship_ids_filter: Optional[List[str]] = None,
) -> SnapshotMarketBuildResult:
    """
    Resolves the allocation run's market payload from either the explicit request body
    or persisted StudentProfile / InternshipListingRecord / StudentPreferenceRecord rows.
    """
    mode = (data_source or "auto").lower().strip()
    has_explicit_payload = (
        candidates is not None or internships is not None or preferences is not None
    )

    if mode == "payload" or (mode == "auto" and has_explicit_payload):
        return SnapshotMarketBuildResult(
            candidates=candidates or [],
            internships=internships or [],
            preferences=preferences or [],
            data_source="payload",
        )

    if mode in ("database", "auto"):
        return _load_database_market(
            session,
            candidate_ids_filter=candidate_ids_filter,
            internship_ids_filter=internship_ids_filter,
            require_non_empty=(mode == "database"),
        )

    raise APIError(
        message=f"Unsupported data_source '{data_source}'. Expected 'auto', 'database', or 'payload'.",
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        code="INVALID_DATA_SOURCE",
    )


def find_locking_run_for_student_preferences(session: Session, student_id: str) -> Optional[str]:
    """
    Returns the run_id of a non-FAILED database-backed AllocationSnapshot that already
    committed the student's preferences (or an active in-flight run including the student),
    or None if preferences may be updated.
    """
    stmt = (
        select(AllocationSnapshot.run_id, AllocationRun.status, AllocationSnapshot.snapshot_payload)
        .join(AllocationRun, AllocationRun.run_id == AllocationSnapshot.run_id)
        .where(AllocationRun.status != "FAILED")
        .order_by(AllocationSnapshot.created_at.desc())
    )
    for run_id, run_status, payload in session.execute(stmt).all():
        if not isinstance(payload, dict) or payload.get("data_source") != "database":
            continue
        pref_candidates = {
            p.get("candidate_id")
            for p in (payload.get("preferences") or [])
            if isinstance(p, dict)
        }
        snap_candidates = {
            c.get("candidate_id")
            for c in (payload.get("candidates") or [])
            if isinstance(c, dict)
        }
        if student_id in pref_candidates:
            return run_id
        if run_status in ("PENDING", "QUEUED", "RUNNING") and student_id in snap_candidates:
            return run_id
    return None
