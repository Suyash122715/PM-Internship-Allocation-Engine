"""
Authentication, Registration & Company Approval Service Layer
=============================================================
Handles transactional candidate & company self-registration, password login
issuing HS256 JWTs, principal approval status resolution, and admin approvals.
"""

from __future__ import annotations

import uuid
from typing import Optional

from fastapi import status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.api.errors import APIError
from src.api.schemas.auth import (
    CandidateRegisterRequest,
    CandidateRegisterResponse,
    CompanyRegisterRequest,
    CompanyRegisterResponse,
    LoginRequest,
    LoginResponse,
    OrganizationListResponse,
    OrganizationSummaryResponse,
    WhoAmIResponse,
)
from src.api.security import Role, UserPrincipal, create_access_token, hash_password, verify_password
from src.database.auth_repository import AuthRepository
from src.database.models import Organization


def _to_org_summary(org: Organization) -> OrganizationSummaryResponse:
    return OrganizationSummaryResponse(
        organization_id=org.organization_id,
        company_name=org.company_name,
        official_email=org.official_email,
        contact_person=org.contact_person,
        phone_number=org.phone_number,
        industry=org.industry,
        website=org.website,
        description=org.description,
        approval_status=org.approval_status,
        approved_by=org.approved_by,
        approved_at=org.approved_at.isoformat() if org.approved_at else None,
        rejection_reason=org.rejection_reason,
        created_at=org.created_at.isoformat(),
    )


class AuthApiService:
    """Application service managing user accounts, registrations, login, and org approvals."""

    def __init__(self, session: Session, jwt_secret_key: str):
        self.session = session
        self.jwt_secret_key = jwt_secret_key
        self.repo = AuthRepository(session)

    def register_candidate(self, request: CandidateRegisterRequest) -> CandidateRegisterResponse:
        if self.repo.get_user_by_email(request.email) is not None:
            raise APIError(
                message=f"An account with email '{request.email}' is already registered.",
                status_code=status.HTTP_409_CONFLICT,
                code="DUPLICATE_EMAIL",
            )

        user_id = f"STU-{uuid.uuid4().hex[:12].upper()}"
        pwd_hash = hash_password(request.password)

        try:
            user, profile = self.repo.create_candidate_account_and_profile(
                user_id=user_id,
                email=request.email,
                password_hash=pwd_hash,
                full_name=request.full_name,
                phone_number=request.phone_number,
                college_university=request.college_university,
                degree_name=request.degree_name,
                branch=request.branch,
                graduation_year=request.graduation_year,
            )
            self.session.commit()
        except IntegrityError as exc:
            self.session.rollback()
            raise APIError(
                message=f"An account or student profile with email '{request.email}' already exists.",
                status_code=status.HTTP_409_CONFLICT,
                code="DUPLICATE_EMAIL",
            ) from exc

        return CandidateRegisterResponse(
            user_id=user.user_id,
            email=user.email,
            full_name=user.full_name,
            role=Role.APPLICANT.value,
            account_status=user.account_status,
            profile_completed=bool(profile.profile_completed),
            college_university=profile.college_university or request.college_university,
            degree_name=profile.degree_name or request.degree_name,
            branch=profile.branch or request.branch,
            graduation_year=int(profile.graduation_year or request.graduation_year),
            message="Candidate registration successful. Please sign in and complete your statutory onboarding profile.",
        )

    def register_company(self, request: CompanyRegisterRequest) -> CompanyRegisterResponse:
        if (
            self.repo.get_user_by_email(request.official_email) is not None
            or self.repo.get_organization_by_email(request.official_email) is not None
        ):
            raise APIError(
                message=f"A company or user account with email '{request.official_email}' is already registered.",
                status_code=status.HTTP_409_CONFLICT,
                code="DUPLICATE_EMAIL",
            )

        org_id = f"ORG-{uuid.uuid4().hex[:12].upper()}"
        user_id = f"EMP-{uuid.uuid4().hex[:12].upper()}"
        pwd_hash = hash_password(request.password)

        try:
            org, user = self.repo.create_organization_and_employer(
                organization_id=org_id,
                user_id=user_id,
                company_name=request.company_name,
                official_email=request.official_email,
                password_hash=pwd_hash,
                contact_person=request.contact_person,
                phone_number=request.phone_number,
                industry=request.industry,
                website=request.website,
                description=request.description,
            )
            self.session.commit()
        except IntegrityError as exc:
            self.session.rollback()
            raise APIError(
                message=f"A company or user account with email '{request.official_email}' already exists.",
                status_code=status.HTTP_409_CONFLICT,
                code="DUPLICATE_EMAIL",
            ) from exc

        return CompanyRegisterResponse(
            user_id=user.user_id,
            organization_id=org.organization_id,
            company_name=org.company_name,
            official_email=org.official_email,
            contact_person=org.contact_person,
            industry=org.industry,
            website=org.website,
            role=Role.EMPLOYER.value,
            approval_status=org.approval_status,
            account_status=user.account_status,
            message=(
                "Company registration submitted with status PENDING_APPROVAL. "
                "A SCHEME_ADMIN must approve your organization before you can create internships."
            ),
        )

    def login(self, request: LoginRequest) -> LoginResponse:
        user = self.repo.get_user_by_email(request.email)
        if user is None or not verify_password(request.password, user.password_hash):
            raise APIError(
                message="Invalid email or password.",
                status_code=status.HTTP_401_UNAUTHORIZED,
                code="INVALID_CREDENTIALS",
            )

        if user.account_status == "SUSPENDED":
            raise APIError(
                message="This account has been suspended.",
                status_code=status.HTTP_403_FORBIDDEN,
                code="ACCOUNT_SUSPENDED",
            )

        approval_status: Optional[str] = None
        if user.organization_id:
            org = self.repo.get_organization_by_id(user.organization_id)
            if org is not None:
                approval_status = org.approval_status
                if org.approval_status == "REJECTED":
                    raise APIError(
                        message=(
                            f"Organization '{org.company_name}' registration was rejected"
                            f"{': ' + org.rejection_reason if org.rejection_reason else '.'}"
                        ),
                        status_code=status.HTTP_403_FORBIDDEN,
                        code="COMPANY_REJECTED",
                    )

        role = Role(user.role)
        token = create_access_token(
            user_id=user.user_id,
            role=role,
            secret_key=self.jwt_secret_key,
            organization_id=user.organization_id,
            expires_in_seconds=request.expires_in_seconds,
        )
        return LoginResponse(
            access_token=token,
            expires_in=request.expires_in_seconds,
            user_id=user.user_id,
            email=user.email,
            full_name=user.full_name,
            role=role.value,
            organization_id=user.organization_id,
            approval_status=approval_status,
        )

    def get_whoami(self, principal: UserPrincipal) -> WhoAmIResponse:
        approval_status: Optional[str] = None
        if principal.organization_id:
            org = self.repo.get_organization_by_id(principal.organization_id)
            if org is not None:
                approval_status = org.approval_status
        if approval_status is not None:
            return WhoAmIResponse(
                user_id=principal.user_id,
                role=principal.role.value,
                organization_id=principal.organization_id,
                approval_status=approval_status,
            )
        return WhoAmIResponse(
            user_id=principal.user_id,
            role=principal.role.value,
            organization_id=principal.organization_id,
        )

    def list_companies(self, *, approval_status: Optional[str] = None) -> OrganizationListResponse:
        rows = self.repo.list_organizations(approval_status=approval_status)
        return OrganizationListResponse(organizations=[_to_org_summary(o) for o in rows])

    def approve_company(self, principal: UserPrincipal, organization_id: str) -> OrganizationSummaryResponse:
        org = self.repo.get_organization_by_id(organization_id)
        if org is None:
            raise APIError(
                message=f"Organization '{organization_id}' not found.",
                status_code=status.HTTP_404_NOT_FOUND,
                code="ORGANIZATION_NOT_FOUND",
            )
        updated = self.repo.approve_organization(org, admin_user_id=principal.user_id)
        self.session.commit()
        return _to_org_summary(updated)

    def reject_company(
        self,
        principal: UserPrincipal,
        organization_id: str,
        *,
        reason: Optional[str] = None,
    ) -> OrganizationSummaryResponse:
        org = self.repo.get_organization_by_id(organization_id)
        if org is None:
            raise APIError(
                message=f"Organization '{organization_id}' not found.",
                status_code=status.HTTP_404_NOT_FOUND,
                code="ORGANIZATION_NOT_FOUND",
            )
        updated = self.repo.reject_organization(org, admin_user_id=principal.user_id, reason=reason)
        self.session.commit()
        return _to_org_summary(updated)
