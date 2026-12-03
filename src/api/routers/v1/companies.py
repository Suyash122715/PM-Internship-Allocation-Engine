"""
Company Portal REST API Route Handlers
======================================
Defines endpoints for authenticated EMPLOYER users to list, create, and update
internship openings strictly scoped to their server-verified organization_id.
"""

from __future__ import annotations
from typing import Optional

from fastapi import APIRouter, Depends, Query, status

from src.api.dependencies import get_allocation_api_service, get_portal_api_service
from src.api.schemas.allocation import AllocationResultsResponse
from src.api.schemas.portal import (
    CompanyInternshipCreateRequest,
    CompanyInternshipListResponse,
    CompanyInternshipUpdateRequest,
    InternshipListingResponse,
)
from src.api.security import Role, UserPrincipal, require_roles
from src.api.services.allocation_service import AllocationApiService
from src.api.services.portal_service import PortalApiService

router = APIRouter(prefix="/companies", tags=["Companies"])


@router.get(
    "/me/internships",
    response_model=CompanyInternshipListResponse,
    status_code=status.HTTP_200_OK,
    summary="List Own Organization Internships",
)
def list_company_internships(
    include_inactive: bool = Query(True),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    principal: UserPrincipal = Depends(require_roles(Role.EMPLOYER)),
    service: PortalApiService = Depends(get_portal_api_service),
) -> CompanyInternshipListResponse:
    return service.list_company_internships(
        principal,
        include_inactive=include_inactive,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/me/internships",
    response_model=InternshipListingResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create Internship Listing for Own Organization",
)
def create_company_internship(
    request: CompanyInternshipCreateRequest,
    principal: UserPrincipal = Depends(require_roles(Role.EMPLOYER)),
    service: PortalApiService = Depends(get_portal_api_service),
) -> InternshipListingResponse:
    return service.create_company_internship(principal, request)


@router.put(
    "/me/internships/{internship_id}",
    response_model=InternshipListingResponse,
    status_code=status.HTTP_200_OK,
    summary="Update Own Organization Internship Listing",
)
def update_company_internship(
    internship_id: str,
    request: CompanyInternshipUpdateRequest,
    principal: UserPrincipal = Depends(require_roles(Role.EMPLOYER)),
    service: PortalApiService = Depends(get_portal_api_service),
) -> InternshipListingResponse:
    return service.update_company_internship(principal, internship_id, request)


@router.get(
    "/me/allocations/{run_id}",
    response_model=AllocationResultsResponse,
    status_code=status.HTTP_200_OK,
    summary="Get Organization-Scoped Allocation Roster",
)
def get_company_allocation_roster(
    run_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
    internship_id: Optional[str] = Query(None, description="Optional filter for a specific owned internship_id"),
    principal: UserPrincipal = Depends(require_roles(Role.EMPLOYER)),
    service: AllocationApiService = Depends(get_allocation_api_service),
) -> AllocationResultsResponse:
    return service.get_run_results(
        run_id=run_id,
        principal=principal,
        page=page,
        page_size=page_size,
        internship_id=internship_id,
    )
