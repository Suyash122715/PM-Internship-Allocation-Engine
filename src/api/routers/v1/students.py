"""
Student Portal REST API Route Handlers
======================================
Defines endpoints for authenticated APPLICANT users to manage their own profile,
browse active internships, query statutory eligibility, and save up to 5 ranked preferences.
"""

from __future__ import annotations
from typing import Optional

from fastapi import APIRouter, Body, Depends, Query, status

from src.api.dependencies import get_allocation_api_service, get_portal_api_service
from src.api.schemas.allocation import (
    AllocationOfferResponse,
    CandidateExplanationResponse,
    OfferDeclineRequest,
)
from src.api.schemas.portal import (
    EligibilityCheckResponse,
    StudentCatalogResponse,
    StudentPreferencesPutRequest,
    StudentPreferencesResponse,
    StudentProfileResponse,
    StudentProfileUpsertRequest,
)
from src.api.security import Role, UserPrincipal, require_roles
from src.api.services.allocation_service import AllocationApiService
from src.api.services.portal_service import PortalApiService

router = APIRouter(prefix="/students", tags=["Students"])


@router.get(
    "/me/profile",
    response_model=StudentProfileResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Authenticated Student Profile",
)
def get_my_profile(
    principal: UserPrincipal = Depends(require_roles(Role.APPLICANT)),
    service: PortalApiService = Depends(get_portal_api_service),
) -> StudentProfileResponse:
    return service.get_student_profile(principal)


@router.put(
    "/me/profile",
    response_model=StudentProfileResponse,
    status_code=status.HTTP_200_OK,
    summary="Create or Update Authenticated Student Profile",
)
def upsert_my_profile(
    request: StudentProfileUpsertRequest,
    principal: UserPrincipal = Depends(require_roles(Role.APPLICANT)),
    service: PortalApiService = Depends(get_portal_api_service),
) -> StudentProfileResponse:
    return service.upsert_student_profile(principal, request)


@router.get(
    "/me/internships",
    response_model=StudentCatalogResponse,
    status_code=status.HTTP_200_OK,
    summary="Browse Active Internship Catalog with Statutory Eligibility",
)
def list_catalog_for_student(
    search: Optional[str] = Query(None, description="Search title, organization, ID, or skill"),
    state: Optional[str] = Query(None, description="Filter by work location state"),
    remote_only: Optional[bool] = Query(None, description="Filter remote internships only"),
    eligible_only: bool = Query(False, description="Return only statutorily eligible internships"),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    principal: UserPrincipal = Depends(require_roles(Role.APPLICANT)),
    service: PortalApiService = Depends(get_portal_api_service),
) -> StudentCatalogResponse:
    return service.list_student_catalog(
        principal,
        search=search,
        state=state,
        remote_only=remote_only,
        eligible_only=eligible_only,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/me/eligibility/{internship_id}",
    response_model=EligibilityCheckResponse,
    status_code=status.HTTP_200_OK,
    summary="Check Statutory Eligibility for an Internship",
)
def check_my_eligibility(
    internship_id: str,
    principal: UserPrincipal = Depends(require_roles(Role.APPLICANT)),
    service: PortalApiService = Depends(get_portal_api_service),
) -> EligibilityCheckResponse:
    return service.check_student_eligibility(principal, internship_id)


@router.get(
    "/me/preferences",
    response_model=StudentPreferencesResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Saved Ranked Preferences",
)
def get_my_preferences(
    principal: UserPrincipal = Depends(require_roles(Role.APPLICANT)),
    service: PortalApiService = Depends(get_portal_api_service),
) -> StudentPreferencesResponse:
    return service.get_student_preferences(principal)


@router.put(
    "/me/preferences",
    response_model=StudentPreferencesResponse,
    status_code=status.HTTP_200_OK,
    summary="Save Ranked Preferences (Max 5)",
)
def save_my_preferences(
    request: StudentPreferencesPutRequest,
    principal: UserPrincipal = Depends(require_roles(Role.APPLICANT)),
    service: PortalApiService = Depends(get_portal_api_service),
) -> StudentPreferencesResponse:
    return service.save_student_preferences(principal, request)


@router.get(
    "/me/allocations/{run_id}",
    response_model=CandidateExplanationResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Authenticated Student's Allocation Outcome",
)
def get_my_allocation_outcome(
    run_id: str,
    principal: UserPrincipal = Depends(require_roles(Role.APPLICANT)),
    service: AllocationApiService = Depends(get_allocation_api_service),
) -> CandidateExplanationResponse:
    return service.get_candidate_explanation(
        run_id=run_id,
        candidate_id=principal.user_id,
        principal=principal,
    )


@router.get(
    "/me/allocations/{run_id}/offer",
    response_model=AllocationOfferResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Authenticated Student's Offer Lifecycle Record",
)
def get_my_offer(
    run_id: str,
    principal: UserPrincipal = Depends(require_roles(Role.APPLICANT)),
    service: AllocationApiService = Depends(get_allocation_api_service),
) -> AllocationOfferResponse:
    return service.get_offer_for_principal(run_id, principal.user_id, principal)


@router.post(
    "/me/allocations/{run_id}/offer/accept",
    response_model=AllocationOfferResponse,
    status_code=status.HTTP_200_OK,
    summary="Accept Authenticated Student's Actionable Offer",
)
def accept_my_offer(
    run_id: str,
    principal: UserPrincipal = Depends(require_roles(Role.APPLICANT)),
    service: AllocationApiService = Depends(get_allocation_api_service),
) -> AllocationOfferResponse:
    return service.accept_student_offer(run_id=run_id, principal=principal)


@router.post(
    "/me/allocations/{run_id}/offer/decline",
    response_model=AllocationOfferResponse,
    status_code=status.HTTP_200_OK,
    summary="Decline Authenticated Student's Actionable Offer",
)
def decline_my_offer(
    run_id: str,
    request: Optional[OfferDeclineRequest] = Body(default=None),
    principal: UserPrincipal = Depends(require_roles(Role.APPLICANT)),
    service: AllocationApiService = Depends(get_allocation_api_service),
) -> AllocationOfferResponse:
    return service.decline_student_offer(
        run_id=run_id,
        principal=principal,
        reason=request.reason if request else None,
    )
