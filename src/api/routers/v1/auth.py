"""
Authentication, Self-Service Registration & Company Approval Endpoints
======================================================================
Provides:
- POST /api/v1/auth/register/candidate: Real transactional student registration.
- POST /api/v1/auth/register/company: Real transactional company registration (PENDING_APPROVAL).
- POST /api/v1/auth/login: Email/password login returning a cryptographically signed HS256 Bearer JWT.
- GET  /api/v1/auth/companies: Admin-only directory of registered companies.
- POST /api/v1/auth/companies/{organization_id}/approve: Admin-only approval transition.
- POST /api/v1/auth/companies/{organization_id}/reject: Admin-only rejection transition.
- POST /api/v1/auth/token: Exchanges a valid admin credential (X-API-Key or
  SCHEME_ADMIN Bearer JWT) for a cryptographically signed HS256 Bearer JWT.
- GET  /api/v1/auth/me: Returns the verified principal for the caller's token/key.
"""

from __future__ import annotations
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status

from src.api.dependencies import get_auth_api_service
from src.api.schemas.auth import (
    CandidateRegisterRequest,
    CandidateRegisterResponse,
    CompanyRegisterRequest,
    CompanyRegisterResponse,
    CompanyRejectRequest,
    LoginRequest,
    LoginResponse,
    OrganizationListResponse,
    OrganizationSummaryResponse,
    TokenIssueRequest,
    TokenIssueResponse,
    WhoAmIResponse,
)
from src.api.security import (
    Role,
    UserPrincipal,
    authenticate_user,
    create_access_token,
    require_roles,
)
from src.api.services.auth_service import AuthApiService

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/register/candidate",
    response_model=CandidateRegisterResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register Candidate Account",
    description="Creates a persisted APPLICANT account and initial StudentProfile transactionally.",
)
def register_candidate(
    body: CandidateRegisterRequest,
    service: AuthApiService = Depends(get_auth_api_service),
) -> CandidateRegisterResponse:
    return service.register_candidate(body)


@router.post(
    "/register/company",
    response_model=CompanyRegisterResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register Partner Company & Employer Account",
    description=(
        "Creates an Organization (PENDING_APPROVAL) and scoped EMPLOYER UserAccount transactionally. "
        "Requires SCHEME_ADMIN approval before creating internships."
    ),
)
def register_company(
    body: CompanyRegisterRequest,
    service: AuthApiService = Depends(get_auth_api_service),
) -> CompanyRegisterResponse:
    return service.register_company(body)


@router.post(
    "/login",
    response_model=LoginResponse,
    status_code=status.HTTP_200_OK,
    summary="Authenticate Registered User with Email & Password",
    description="Verifies hashed password and issues a signed HS256 Bearer JWT scoped to the stored role and org.",
)
def login_with_password(
    body: LoginRequest,
    service: AuthApiService = Depends(get_auth_api_service),
) -> LoginResponse:
    return service.login(body)


@router.get(
    "/companies",
    response_model=OrganizationListResponse,
    status_code=status.HTTP_200_OK,
    summary="List Registered Partner Companies (Admin Only)",
)
def list_registered_companies(
    approval_status: Optional[str] = Query(default=None, description="Filter by PENDING_APPROVAL, APPROVED, REJECTED"),
    _admin: UserPrincipal = Depends(require_roles(Role.SCHEME_ADMIN)),
    service: AuthApiService = Depends(get_auth_api_service),
) -> OrganizationListResponse:
    return service.list_companies(approval_status=approval_status)


@router.post(
    "/companies/{organization_id}/approve",
    response_model=OrganizationSummaryResponse,
    status_code=status.HTTP_200_OK,
    summary="Approve Registered Partner Company (Admin Only)",
)
def approve_registered_company(
    organization_id: str,
    admin: UserPrincipal = Depends(require_roles(Role.SCHEME_ADMIN)),
    service: AuthApiService = Depends(get_auth_api_service),
) -> OrganizationSummaryResponse:
    return service.approve_company(admin, organization_id)


@router.post(
    "/companies/{organization_id}/reject",
    response_model=OrganizationSummaryResponse,
    status_code=status.HTTP_200_OK,
    summary="Reject Registered Partner Company (Admin Only)",
)
def reject_registered_company(
    organization_id: str,
    body: Optional[CompanyRejectRequest] = None,
    admin: UserPrincipal = Depends(require_roles(Role.SCHEME_ADMIN)),
    service: AuthApiService = Depends(get_auth_api_service),
) -> OrganizationSummaryResponse:
    reason = body.reason if body else None
    return service.reject_company(admin, organization_id, reason=reason)


@router.post(
    "/token",
    response_model=TokenIssueResponse,
    status_code=status.HTTP_200_OK,
    summary="Issue Signed Scoped Access Token",
    description="Requires SCHEME_ADMIN authentication (via X-API-Key or admin JWT) to mint a signed HS256 JWT.",
)
def issue_token(
    body: TokenIssueRequest,
    request: Request,
    _admin: UserPrincipal = Depends(require_roles(Role.SCHEME_ADMIN)),
) -> TokenIssueResponse:
    if body.role == Role.EMPLOYER and not (body.organization_id and body.organization_id.strip()):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="organization_id is required when issuing an EMPLOYER token.",
        )

    cfg = getattr(request.app.state, "api_config", None)
    jwt_secret = getattr(cfg, "jwt_secret_key", None) or ""
    token = create_access_token(
        user_id=body.user_id.strip(),
        role=body.role,
        secret_key=jwt_secret,
        organization_id=body.organization_id.strip() if body.organization_id else None,
        expires_in_seconds=body.expires_in_seconds,
    )
    return TokenIssueResponse(
        access_token=token,
        expires_in=body.expires_in_seconds,
        user_id=body.user_id.strip(),
        role=body.role.value,
        organization_id=body.organization_id.strip() if body.organization_id else None,
    )


@router.get(
    "/me",
    response_model=WhoAmIResponse,
    response_model_exclude_unset=True,
    status_code=status.HTTP_200_OK,
    summary="Inspect Verified Principal",
    description="Validates the caller's X-API-Key or Bearer JWT and returns the verified identity.",
)
def whoami(
    request: Request,
    principal: UserPrincipal = Depends(authenticate_user),
) -> WhoAmIResponse:
    if principal.organization_id:
        session_factory = getattr(request.app.state, "session_factory", None)
        if session_factory is not None:
            session = session_factory()
            try:
                cfg = getattr(request.app.state, "api_config", None)
                jwt_secret = getattr(cfg, "jwt_secret_key", None) or ""
                return AuthApiService(session=session, jwt_secret_key=jwt_secret).get_whoami(principal)
            finally:
                session.close()
    return WhoAmIResponse(
        user_id=principal.user_id,
        role=principal.role.value,
        organization_id=principal.organization_id,
    )
