"""
Authentication & Token Issuance Endpoints
=========================================
Provides:
- POST /api/v1/auth/token: Exchanges a valid admin credential (X-API-Key or
  SCHEME_ADMIN Bearer JWT) for a cryptographically signed HS256 Bearer JWT
  scoped to a requested role, user_id, and optional organization_id.
- GET /api/v1/auth/me: Returns the verified principal for the caller's token/key.
"""

from __future__ import annotations
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from src.api.security import (
    Role,
    UserPrincipal,
    authenticate_user,
    create_access_token,
    require_roles,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


class TokenIssueRequest(BaseModel):
    user_id: str = Field(..., min_length=1, max_length=128)
    role: Role
    organization_id: Optional[str] = Field(default=None, max_length=128)
    expires_in_seconds: int = Field(default=3600, ge=60, le=86400)


class TokenIssueResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user_id: str
    role: str
    organization_id: Optional[str] = None


class WhoAmIResponse(BaseModel):
    user_id: str
    role: str
    organization_id: Optional[str] = None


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
    status_code=status.HTTP_200_OK,
    summary="Inspect Verified Principal",
    description="Validates the caller's X-API-Key or Bearer JWT and returns the verified identity.",
)
def whoami(principal: UserPrincipal = Depends(authenticate_user)) -> WhoAmIResponse:
    return WhoAmIResponse(
        user_id=principal.user_id,
        role=principal.role.value,
        organization_id=principal.organization_id,
    )
