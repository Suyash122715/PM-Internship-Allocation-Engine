"""
Allocation Run REST API Route Handlers
======================================
Defines endpoints for allocation run creation, lifecycle tracking, results retrieval,
candidate-facing explanations, and validation reports.
"""

from __future__ import annotations
from typing import Optional

from fastapi import APIRouter, Depends, Header, Query, status

from src.api.schemas.allocation import (
    AllocationOfferResponse,
    AllocationRunSubmitRequest,
    AllocationRunSubmissionResponse,
    AllocationRunStatusResponse,
    AllocationResultsResponse,
    CandidateExplanationResponse,
    AllocationValidationResponse,
    OfferAuditTrailResponse,
    OfferExpirySweepResponse,
    OfferVacancyListResponse,
    ReplacementProcessRequest,
    ReplacementProcessResponse,
)
from src.api.schemas.common import ErrorResponse
from src.api.services.allocation_service import AllocationApiService
from src.api.dependencies import get_allocation_api_service
from src.api.security import (
    UserPrincipal,
    Role,
    authenticate_user,
    require_roles,
)

router = APIRouter(prefix="/allocations", tags=["Allocations"])


@router.post(
    "/runs",
    response_model=AllocationRunSubmissionResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Submit an Allocation Run",
    description="Submits an allocation run into the asynchronous processing queue and transactional outbox.",
    responses={
        400: {"model": ErrorResponse, "description": "Invalid parameter bounds"},
        401: {"model": ErrorResponse, "description": "Missing or invalid credentials"},
        403: {"model": ErrorResponse, "description": "Insufficient permissions (SCHEME_ADMIN only)"},
        409: {"model": ErrorResponse, "description": "Active run collision"},
    },
)
def submit_allocation_run(
    request: AllocationRunSubmitRequest,
    idempotency_key: Optional[str] = Header(None, alias="Idempotency-Key"),
    principal: UserPrincipal = Depends(require_roles(Role.SCHEME_ADMIN)),
    service: AllocationApiService = Depends(get_allocation_api_service),
) -> AllocationRunSubmissionResponse:
    """Submits a new allocation run with snapshotting into the durable queue."""
    return service.submit_allocation_run(request=request, idempotency_key=idempotency_key)


@router.get(
    "/runs/{run_id}",
    response_model=AllocationRunStatusResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Allocation Run Status",
    description="Retrieves the current execution state, timing metrics, and phase progress of an allocation run.",
    responses={
        401: {"model": ErrorResponse, "description": "Missing credentials"},
        404: {"model": ErrorResponse, "description": "Run not found"},
    },
)
def get_run_status(
    run_id: str,
    principal: UserPrincipal = Depends(authenticate_user),
    service: AllocationApiService = Depends(get_allocation_api_service),
) -> AllocationRunStatusResponse:
    """Queries current progress and status for the specified run."""
    return service.get_run_status(run_id)


@router.get(
    "/runs/{run_id}/results",
    response_model=AllocationResultsResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Allocation Results",
    description=(
        "Retrieves paginated allocation outcomes for a successfully completed run. "
        "Only available after atomic commit."
    ),
    responses={
        400: {"model": ErrorResponse, "description": "Run is still in progress or failed"},
        401: {"model": ErrorResponse, "description": "Missing credentials"},
        403: {"model": ErrorResponse, "description": "Forbidden for applicants"},
        404: {"model": ErrorResponse, "description": "Run not found"},
    },
)
def get_run_results(
    run_id: str,
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(50, ge=1, le=200, description="Page size"),
    internship_id: Optional[str] = Query(None, description="Filter by internship listing ID"),
    quota_compartment: Optional[str] = Query(None, description="Filter by allocated quota compartment"),
    principal: UserPrincipal = Depends(require_roles(Role.SCHEME_ADMIN, Role.SYSTEM_AUDITOR, Role.EMPLOYER)),
    service: AllocationApiService = Depends(get_allocation_api_service),
) -> AllocationResultsResponse:
    """Retrieves paginated candidate-internship matching records."""
    return service.get_run_results(
        run_id=run_id,
        principal=principal,
        page=page,
        page_size=page_size,
        internship_id=internship_id,
        quota_compartment=quota_compartment,
    )


@router.get(
    "/runs/{run_id}/candidates/{candidate_id}/explanation",
    response_model=CandidateExplanationResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Candidate Allocation Explanation",
    description="Retrieves a candidate's personalized allocation narrative and preference consideration breakdown.",
    responses={
        400: {"model": ErrorResponse, "description": "Run is still in progress or failed"},
        401: {"model": ErrorResponse, "description": "Missing credentials"},
        403: {"model": ErrorResponse, "description": "Applicant attempting to access another candidate's explanation"},
        404: {"model": ErrorResponse, "description": "Explanation or run not found"},
    },
)
def get_candidate_explanation(
    run_id: str,
    candidate_id: str,
    principal: UserPrincipal = Depends(require_roles(Role.APPLICANT, Role.SCHEME_ADMIN, Role.SYSTEM_AUDITOR)),
    service: AllocationApiService = Depends(get_allocation_api_service),
) -> CandidateExplanationResponse:
    """Retrieves personalized explanation for the candidate."""
    return service.get_candidate_explanation(
        run_id=run_id,
        candidate_id=candidate_id,
        principal=principal,
    )


@router.get(
    "/runs/{run_id}/validation",
    response_model=AllocationValidationResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Allocation Validation Report",
    description=(
        "Retrieves mathematical stability, quota compliance, and blocking pair audit reports "
        "for a completed run."
    ),
    responses={
        400: {"model": ErrorResponse, "description": "Run is still in progress or failed"},
        401: {"model": ErrorResponse, "description": "Missing credentials"},
        403: {"model": ErrorResponse, "description": "Requires SCHEME_ADMIN or SYSTEM_AUDITOR"},
        404: {"model": ErrorResponse, "description": "Report or run not found"},
    },
)
def get_run_validation(
    run_id: str,
    principal: UserPrincipal = Depends(require_roles(Role.SCHEME_ADMIN, Role.SYSTEM_AUDITOR)),
    service: AllocationApiService = Depends(get_allocation_api_service),
) -> AllocationValidationResponse:
    """Retrieves validation report certifying match stability and statutory compliance."""
    return service.get_run_validation(run_id)


@router.get(
    "/runs/{run_id}/offers/{candidate_id}",
    response_model=AllocationOfferResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Offer Status for Candidate in Run",
)
def get_offer_status(
    run_id: str,
    candidate_id: str,
    principal: UserPrincipal = Depends(
        require_roles(Role.APPLICANT, Role.EMPLOYER, Role.SCHEME_ADMIN, Role.SYSTEM_AUDITOR)
    ),
    service: AllocationApiService = Depends(get_allocation_api_service),
) -> AllocationOfferResponse:
    return service.get_offer_for_principal(run_id, candidate_id, principal)


@router.get(
    "/runs/{run_id}/offers/{candidate_id}/audit",
    response_model=OfferAuditTrailResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Offer Lifecycle Audit Trail",
)
def get_offer_audit_trail(
    run_id: str,
    candidate_id: str,
    principal: UserPrincipal = Depends(
        require_roles(Role.APPLICANT, Role.EMPLOYER, Role.SCHEME_ADMIN, Role.SYSTEM_AUDITOR)
    ),
    service: AllocationApiService = Depends(get_allocation_api_service),
) -> OfferAuditTrailResponse:
    return service.get_offer_audit_for_principal(run_id, candidate_id, principal)


@router.post(
    "/runs/{run_id}/offers/expire",
    response_model=OfferExpirySweepResponse,
    status_code=status.HTTP_200_OK,
    summary="Expire Overdue Actionable Offers for Run",
)
def expire_overdue_offers(
    run_id: str,
    principal: UserPrincipal = Depends(require_roles(Role.SCHEME_ADMIN)),
    service: AllocationApiService = Depends(get_allocation_api_service),
) -> OfferExpirySweepResponse:
    return service.expire_overdue_offers_for_run(run_id, principal)


@router.get(
    "/runs/{run_id}/vacancies",
    response_model=OfferVacancyListResponse,
    status_code=status.HTTP_200_OK,
    summary="List Case C Vacancy Ledger for Allocation Run",
)
def list_run_vacancies(
    run_id: str,
    principal: UserPrincipal = Depends(require_roles(Role.SCHEME_ADMIN, Role.SYSTEM_AUDITOR)),
    service: AllocationApiService = Depends(get_allocation_api_service),
) -> OfferVacancyListResponse:
    return service.list_run_vacancies(run_id)


@router.post(
    "/runs/{run_id}/replacement/process",
    response_model=ReplacementProcessResponse,
    status_code=status.HTTP_200_OK,
    summary="Process Pending Case C Vacancies via Constrained Quota-Aware Refill",
)
def process_run_replacements(
    run_id: str,
    request: Optional[ReplacementProcessRequest] = None,
    principal: UserPrincipal = Depends(require_roles(Role.SCHEME_ADMIN)),
    service: AllocationApiService = Depends(get_allocation_api_service),
) -> ReplacementProcessResponse:
    recheck = bool(request.enable_onboarding_recheck) if request else False
    return service.process_run_replacements(run_id, principal, enable_onboarding_recheck=recheck)
