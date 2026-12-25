"""
PMIS Student & Company Portal Application Service
=================================================
Encapsulates server-side ownership enforcement, statutory EligibilityEngine integration,
student profile & ranked preference management (max 5), and company internship CRUD.
"""

from __future__ import annotations
import math
import uuid
from typing import List, Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from src.allocation.eligibility import EligibilityEngine
from src.allocation.schemas import CandidateProfile, InternshipListing
from src.api.errors import APIError
from src.api.schemas.common import PaginationMetadata
from src.api.schemas.portal import (
    CompanyInternshipCreateRequest,
    CompanyInternshipListResponse,
    CompanyInternshipUpdateRequest,
    EligibilityCheckResponse,
    InternshipListingResponse,
    StudentCatalogItemResponse,
    StudentCatalogResponse,
    StudentPreferenceItemResponse,
    StudentPreferencesPutRequest,
    StudentPreferencesResponse,
    StudentProfileResponse,
    StudentProfileUpsertRequest,
)
from src.api.security import Role, UserPrincipal
from src.database.auth_repository import AuthRepository
from src.database.models import InternshipListingRecord, StudentProfile
from src.database.portal_repository import InternshipRepository, StudentRepository


def _is_statutory_profile_complete(profile: StudentProfile) -> bool:
    return (
        profile.age is not None
        and profile.annual_family_income_inr is not None
        and bool(profile.highest_education_level)
    )


def _to_candidate_dataclass(profile: StudentProfile) -> CandidateProfile:
    return CandidateProfile(
        candidate_id=profile.student_id,
        age=int(profile.age or 0),
        annual_family_income_inr=float(profile.annual_family_income_inr or 0.0),
        govt_job_family_member=profile.govt_job_family_member,
        highest_education_level=str(profile.highest_education_level or ""),
        institution_type=profile.institution_type,
        degree_name=profile.degree_name,
        social_category=profile.social_category,
        home_state=profile.home_state,
        home_district=profile.home_district,
        willing_to_relocate=profile.willing_to_relocate,
        primary_skills=tuple(profile.primary_skills or []),
        experience_months=profile.experience_months,
        gpa_or_percentage=profile.gpa_or_percentage,
        role_family_preference=profile.role_family_preference,
        gender=profile.gender,
        pwd_status=bool(profile.pwd_status),
        pwd_type=profile.pwd_type,
        prior_nats_naps=profile.prior_nats_naps,
        active_govt_skill_training=profile.active_govt_skill_training,
        rule07_declaration_source=profile.rule07_declaration_source,
    )


def _to_internship_dataclass(rec: InternshipListingRecord) -> InternshipListing:
    return InternshipListing(
        internship_id=rec.internship_id,
        organization_name=rec.organization_name,
        min_education_tier=rec.min_education_tier,
        total_openings=rec.total_openings,
        work_location_district=rec.work_location_district,
        work_location_state=rec.work_location_state,
        is_remote=rec.is_remote,
        required_skills=tuple(rec.required_skills or []),
        social_category_quotas=dict(rec.social_category_quotas or {}),
        women_reservation_pct=float(
            33.0 if rec.women_reservation_pct is None else rec.women_reservation_pct
        ),
        pwd_reservation_pct=float(
            4.0 if rec.pwd_reservation_pct is None else rec.pwd_reservation_pct
        ),
        monthly_stipend_inr=rec.monthly_stipend_inr,
        role_family=rec.role_family,
    )


def _to_listing_response(rec: InternshipListingRecord) -> InternshipListingResponse:
    return InternshipListingResponse(
        internship_id=rec.internship_id,
        organization_id=rec.organization_id,
        organization_name=rec.organization_name,
        title=rec.title,
        description=rec.description,
        role_family=rec.role_family,
        min_education_tier=rec.min_education_tier,
        total_openings=rec.total_openings,
        work_location_district=rec.work_location_district,
        work_location_state=rec.work_location_state,
        is_remote=rec.is_remote,
        required_skills=list(rec.required_skills or []),
        social_category_quotas=dict(rec.social_category_quotas or {}),
        women_reservation_pct=float(
            33.0 if rec.women_reservation_pct is None else rec.women_reservation_pct
        ),
        pwd_reservation_pct=float(
            4.0 if rec.pwd_reservation_pct is None else rec.pwd_reservation_pct
        ),
        monthly_stipend_inr=rec.monthly_stipend_inr,
        duration_months=rec.duration_months,
        is_active=rec.is_active,
        created_at=rec.created_at.isoformat(),
        updated_at=rec.updated_at.isoformat(),
    )


class PortalApiService:
    """Application service for Student and Company portal workflows."""

    def __init__(self, session: Session):
        self.session = session
        self.student_repo = StudentRepository(session)
        self.internship_repo = InternshipRepository(session)
        self.auth_repo = AuthRepository(session)
        self.eligibility_engine = EligibilityEngine()

    # ── STUDENT WORKFLOWS ─────────────────────────────────────────────────────

    def get_student_profile(self, principal: UserPrincipal) -> StudentProfileResponse:
        profile = self.student_repo.get_profile(principal.user_id)
        if profile is None:
            raise APIError(
                message=f"Student profile not found for '{principal.user_id}'. Please save your profile first.",
                status_code=status.HTTP_404_NOT_FOUND,
                code="STUDENT_PROFILE_NOT_FOUND",
            )
        return self._build_profile_response(profile)

    def upsert_student_profile(
        self,
        principal: UserPrincipal,
        request: StudentProfileUpsertRequest,
    ) -> StudentProfileResponse:
        profile = self.student_repo.upsert_profile(
            principal.user_id,
            {
                "full_name": request.full_name,
                "age": request.age,
                "annual_family_income_inr": request.annual_family_income_inr,
                "govt_job_family_member": request.govt_job_family_member,
                "highest_education_level": request.highest_education_level,
                "institution_type": request.institution_type,
                "degree_name": request.degree_name.strip() if request.degree_name else None,
                "social_category": request.social_category,
                "home_state": request.home_state.strip() if request.home_state else None,
                "home_district": request.home_district.strip() if request.home_district else None,
                "willing_to_relocate": request.willing_to_relocate,
                "primary_skills": list(request.primary_skills),
                "experience_months": request.experience_months,
                "gpa_or_percentage": request.gpa_or_percentage,
                "role_family_preference": request.role_family_preference,
                "prior_nats_naps": request.prior_nats_naps,
                "active_govt_skill_training": request.active_govt_skill_training,
                "rule07_declaration_source": "SELF_DECLARED",
                "gender": request.gender.strip() if request.gender else None,
                "pwd_status": bool(request.pwd_status),
                "pwd_type": request.pwd_type.strip() if request.pwd_type else None,
                "profile_completed": True,
            },
        )
        self.session.commit()
        return self._build_profile_response(profile)

    def _build_profile_response(self, profile: StudentProfile) -> StudentProfileResponse:
        rule07_unknown = (
            profile.prior_nats_naps is None or profile.active_govt_skill_training is None
        )
        if _is_statutory_profile_complete(profile):
            cand = _to_candidate_dataclass(profile)
            stat = self.eligibility_engine.check_candidate_statutory_eligibility(
                cand,
                require_rule07_declaration=True,
            )
            stat_eligible = stat.is_eligible
            stat_reasons = list(stat.failure_reasons)
            completed = True
        else:
            stat_eligible = False
            stat_reasons = [
                (
                    "PROFILE_INCOMPLETE: Complete age, annual family income, "
                    "and highest education tier to evaluate eligibility."
                )
            ]
            if rule07_unknown:
                stat_reasons.append(
                    "RULE-07 declaration required: prior NATS/NAPS apprenticeship and active "
                    "government skill training declarations are unknown."
                )
            completed = False

        return StudentProfileResponse(
            student_id=profile.student_id,
            full_name=profile.full_name,
            email=profile.email,
            phone_number=profile.phone_number,
            college_university=profile.college_university,
            branch=profile.branch,
            graduation_year=profile.graduation_year,
            profile_completed=completed,
            age=profile.age,
            annual_family_income_inr=profile.annual_family_income_inr,
            govt_job_family_member=profile.govt_job_family_member,
            highest_education_level=profile.highest_education_level,
            institution_type=profile.institution_type,
            degree_name=profile.degree_name,
            social_category=profile.social_category,
            home_state=profile.home_state,
            home_district=profile.home_district,
            willing_to_relocate=profile.willing_to_relocate,
            primary_skills=list(profile.primary_skills or []),
            experience_months=profile.experience_months,
            gpa_or_percentage=profile.gpa_or_percentage,
            role_family_preference=profile.role_family_preference,
            prior_nats_naps=profile.prior_nats_naps,
            active_govt_skill_training=profile.active_govt_skill_training,
            rule07_declaration_source=profile.rule07_declaration_source,
            rule07_requires_declaration=rule07_unknown,
            gender=profile.gender,
            pwd_status=bool(profile.pwd_status),
            pwd_type=profile.pwd_type,
            statutory_eligible=stat_eligible,
            statutory_failure_reasons=stat_reasons,
            updated_at=profile.updated_at.isoformat(),
        )

    def list_student_catalog(
        self,
        principal: UserPrincipal,
        *,
        search: Optional[str] = None,
        state: Optional[str] = None,
        remote_only: Optional[bool] = None,
        eligible_only: bool = False,
        page: int = 1,
        page_size: int = 25,
    ) -> StudentCatalogResponse:
        profile = self.student_repo.get_profile(principal.user_id)
        is_profile_complete = profile is not None and _is_statutory_profile_complete(profile)
        cand = _to_candidate_dataclass(profile) if (profile is not None and is_profile_complete) else None

        # Fetch all matching active listings first when eligible_only filtering applies
        raw_rows, raw_total = self.internship_repo.list_active_catalog(
            search=search,
            state=state,
            remote_only=remote_only,
            page=1 if eligible_only else page,
            page_size=10000 if eligible_only else page_size,
        )

        items: List[StudentCatalogItemResponse] = []
        for rec in raw_rows:
            is_elig: Optional[bool] = None
            reasons: List[str] = []
            if cand is not None:
                res = self.eligibility_engine.check_pair_eligibility(
                    cand,
                    _to_internship_dataclass(rec),
                    require_rule07_declaration=True,
                )
                is_elig = res.is_eligible
                reasons = list(res.failure_reasons)
            if eligible_only and cand is not None and not is_elig:
                continue
            items.append(
                StudentCatalogItemResponse(
                    internship_id=rec.internship_id,
                    organization_name=rec.organization_name,
                    title=rec.title,
                    description=rec.description,
                    role_family=rec.role_family,
                    min_education_tier=rec.min_education_tier,
                    total_openings=rec.total_openings,
                    work_location_district=rec.work_location_district,
                    work_location_state=rec.work_location_state,
                    is_remote=rec.is_remote,
                    required_skills=list(rec.required_skills or []),
                    monthly_stipend_inr=rec.monthly_stipend_inr,
                    duration_months=rec.duration_months,
                    is_eligible=is_elig,
                    eligibility_reasons=reasons,
                )
            )

        if eligible_only and cand is not None:
            total_records = len(items)
            offset = (page - 1) * page_size
            items = items[offset : offset + page_size]
        else:
            total_records = raw_total

        total_pages = math.ceil(total_records / page_size) if total_records > 0 else 0
        return StudentCatalogResponse(
            profile_complete=is_profile_complete,
            internships=items,
            pagination=PaginationMetadata(
                current_page=page,
                page_size=page_size,
                total_pages=total_pages,
                total_records=total_records,
            ),
        )

    def check_student_eligibility(
        self,
        principal: UserPrincipal,
        internship_id: str,
    ) -> EligibilityCheckResponse:
        profile = self.student_repo.get_profile(principal.user_id)
        if profile is None or not _is_statutory_profile_complete(profile):
            raise APIError(
                message="Student profile must be completed before checking internship eligibility.",
                status_code=status.HTTP_400_BAD_REQUEST,
                code="PROFILE_REQUIRED",
            )

        listing = self.internship_repo.get_by_id(internship_id)
        if listing is None or not listing.is_active:
            raise APIError(
                message=f"Active internship listing '{internship_id}' not found.",
                status_code=status.HTTP_404_NOT_FOUND,
                code="INTERNSHIP_NOT_FOUND",
            )

        result = self.eligibility_engine.check_pair_eligibility(
            _to_candidate_dataclass(profile),
            _to_internship_dataclass(listing),
        )
        return EligibilityCheckResponse(
            student_id=principal.user_id,
            internship_id=listing.internship_id,
            is_eligible=result.is_eligible,
            failure_reasons=list(result.failure_reasons),
        )

    def get_student_preferences(self, principal: UserPrincipal) -> StudentPreferencesResponse:
        profile = self.student_repo.get_profile(principal.user_id)
        cand = (
            _to_candidate_dataclass(profile)
            if (profile is not None and _is_statutory_profile_complete(profile))
            else None
        )
        records = self.student_repo.get_preferences(principal.user_id)

        items: List[StudentPreferenceItemResponse] = []
        for rec in records:
            listing = rec.internship
            if listing is None:
                continue
            if cand is not None:
                elig = self.eligibility_engine.check_pair_eligibility(
                    cand, _to_internship_dataclass(listing)
                )
                is_elig = elig.is_eligible
                reasons = list(elig.failure_reasons)
            else:
                is_elig = False
                reasons = ["Student profile required for eligibility evaluation."]

            items.append(
                StudentPreferenceItemResponse(
                    preference_rank=rec.preference_rank,
                    internship_id=listing.internship_id,
                    title=listing.title,
                    organization_name=listing.organization_name,
                    role_family=listing.role_family,
                    work_location_district=listing.work_location_district,
                    work_location_state=listing.work_location_state,
                    is_remote=listing.is_remote,
                    min_education_tier=listing.min_education_tier,
                    monthly_stipend_inr=listing.monthly_stipend_inr,
                    duration_months=listing.duration_months,
                    is_active=listing.is_active,
                    is_eligible=is_elig,
                    eligibility_reasons=reasons,
                )
            )
        from src.api.services.snapshot_builder import find_locking_run_for_student_preferences

        locked_by_run_id = find_locking_run_for_student_preferences(self.session, principal.user_id)
        return StudentPreferencesResponse(
            student_id=principal.user_id,
            locked_by_run_id=locked_by_run_id,
            preferences=items,
        )

    def save_student_preferences(
        self,
        principal: UserPrincipal,
        request: StudentPreferencesPutRequest,
    ) -> StudentPreferencesResponse:
        profile = self.student_repo.get_profile(principal.user_id)
        if profile is None or not _is_statutory_profile_complete(profile):
            raise APIError(
                message="Student profile must be completed before saving preferences.",
                status_code=status.HTTP_400_BAD_REQUEST,
                code="PROFILE_REQUIRED",
            )

        from src.api.services.snapshot_builder import find_locking_run_for_student_preferences

        locking_run_id = find_locking_run_for_student_preferences(self.session, principal.user_id)
        if locking_run_id is not None:
            raise APIError(
                message=(
                    f"Ranked preferences are locked because they were committed into allocation snapshot "
                    f"for run '{locking_run_id}'. Submit a new cycle only when unlocked or failed."
                ),
                status_code=status.HTTP_409_CONFLICT,
                code="PREFERENCES_LOCKED",
            )

        sorted_entries = sorted(request.preferences, key=lambda e: e.preference_rank)
        ordered_ids = [e.internship_id.strip() for e in sorted_entries]
        listings_map = self.internship_repo.get_by_ids(ordered_ids)

        cand = _to_candidate_dataclass(profile)
        ineligible_details: List[str] = []

        for iid in ordered_ids:
            listing = listings_map.get(iid)
            if listing is None or not listing.is_active:
                raise APIError(
                    message=f"Active internship listing '{iid}' was not found.",
                    status_code=status.HTTP_404_NOT_FOUND,
                    code="INTERNSHIP_NOT_FOUND",
                )
            elig = self.eligibility_engine.check_pair_eligibility(
                cand,
                _to_internship_dataclass(listing),
                require_rule07_declaration=True,
            )
            if not elig.is_eligible:
                ineligible_details.append(f"{iid}: {'; '.join(elig.failure_reasons)}")

        if ineligible_details:
            raise APIError(
                message="Ineligible internship(s) cannot be saved in ranked preferences under statutory rules.",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="ELIGIBILITY_FAILED",
                details=ineligible_details,
            )

        self.student_repo.replace_preferences(principal.user_id, ordered_ids)
        self.session.commit()
        return self.get_student_preferences(principal)

    # ── COMPANY WORKFLOWS ─────────────────────────────────────────────────────

    @staticmethod
    def _require_employer_org(principal: UserPrincipal) -> str:
        if principal.role != Role.EMPLOYER or not principal.organization_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Forbidden: Employer principal lacks verified organization_id context.",
            )
        return principal.organization_id

    def _require_approved_employer(self, principal: UserPrincipal) -> str:
        org_id = self._require_employer_org(principal)
        org = self.auth_repo.get_organization_by_id(org_id)
        if org is not None and org.approval_status != "APPROVED":
            raise APIError(
                message=(
                    f"Organization '{org.company_name}' ({org_id}) has status '{org.approval_status}' "
                    "and requires SCHEME_ADMIN approval before creating or updating internships."
                ),
                status_code=status.HTTP_403_FORBIDDEN,
                code="COMPANY_NOT_APPROVED",
            )
        return org_id

    def list_company_internships(
        self,
        principal: UserPrincipal,
        *,
        include_inactive: bool = True,
        page: int = 1,
        page_size: int = 25,
    ) -> CompanyInternshipListResponse:
        org_id = self._require_employer_org(principal)
        rows, total = self.internship_repo.list_by_organization(
            org_id,
            include_inactive=include_inactive,
            page=page,
            page_size=page_size,
        )
        total_pages = math.ceil(total / page_size) if total > 0 else 0
        return CompanyInternshipListResponse(
            organization_id=org_id,
            internships=[_to_listing_response(r) for r in rows],
            pagination=PaginationMetadata(
                current_page=page,
                page_size=page_size,
                total_pages=total_pages,
                total_records=total,
            ),
        )

    def create_company_internship(
        self,
        principal: UserPrincipal,
        request: CompanyInternshipCreateRequest,
    ) -> InternshipListingResponse:
        org_id = self._require_approved_employer(principal)
        target_id = (
            request.internship_id.strip()
            if request.internship_id
            else f"INT-{org_id[:12]}-{uuid.uuid4().hex[:8]}".upper()
        )
        if self.internship_repo.get_by_id(target_id) is not None:
            raise APIError(
                message=f"Internship ID '{target_id}' already exists.",
                status_code=status.HTTP_409_CONFLICT,
                code="INTERNSHIP_CONFLICT",
            )

        rec = self.internship_repo.create_listing(
            {
                "internship_id": target_id,
                "organization_id": org_id,
                "organization_name": request.organization_name,
                "title": request.title,
                "description": request.description.strip(),
                "role_family": request.role_family,
                "min_education_tier": request.min_education_tier,
                "total_openings": request.total_openings,
                "work_location_district": request.work_location_district.strip()
                if request.work_location_district
                else None,
                "work_location_state": request.work_location_state.strip()
                if request.work_location_state
                else None,
                "is_remote": request.is_remote,
                "required_skills": list(request.required_skills),
                "social_category_quotas": dict(request.social_category_quotas),
                "women_reservation_pct": float(request.women_reservation_pct),
                "pwd_reservation_pct": float(request.pwd_reservation_pct),
                "monthly_stipend_inr": request.monthly_stipend_inr,
                "duration_months": request.duration_months,
                "is_active": request.is_active,
            }
        )
        self.session.commit()
        return _to_listing_response(rec)

    def update_company_internship(
        self,
        principal: UserPrincipal,
        internship_id: str,
        request: CompanyInternshipUpdateRequest,
    ) -> InternshipListingResponse:
        org_id = self._require_approved_employer(principal)
        rec = self.internship_repo.get_by_id(internship_id)
        if rec is None:
            raise APIError(
                message=f"Internship listing '{internship_id}' not found.",
                status_code=status.HTTP_404_NOT_FOUND,
                code="INTERNSHIP_NOT_FOUND",
            )
        if rec.organization_id != org_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Forbidden: You cannot modify an internship listing belonging to another organization.",
            )

        updates = request.model_dump(exclude_unset=True)
        for str_field in ("organization_name", "title", "description", "work_location_district", "work_location_state"):
            if str_field in updates and isinstance(updates[str_field], str):
                updates[str_field] = updates[str_field].strip()

        new_openings = int(updates.get("total_openings", rec.total_openings))
        new_quotas = dict(updates.get("social_category_quotas", rec.social_category_quotas or {}))
        if sum(new_quotas.values()) > new_openings:
            raise APIError(
                message=(
                    f"Sum of social_category_quotas ({sum(new_quotas.values())}) "
                    f"cannot exceed total_openings ({new_openings})."
                ),
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="QUOTA_CAPACITY_CONFLICT",
            )

        updated = self.internship_repo.update_listing(rec, updates)
        self.session.commit()
        return _to_listing_response(updated)
