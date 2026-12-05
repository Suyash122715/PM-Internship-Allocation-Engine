"""
Authentication, User Account & Organization Persistence Repository
================================================================
Encapsulates atomic registration persistence for candidates (UserAccount +
StudentProfile) and companies (Organization + UserAccount), email lookups,
and SCHEME_ADMIN organization approval transitions.
"""

from __future__ import annotations

from datetime import datetime
from typing import List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.database.models import Organization, StudentProfile, UserAccount, utc_now


class AuthRepository:
    """Persistence repository for UserAccount and Organization workflows."""

    def __init__(self, session: Session):
        self.session = session

    def get_user_by_email(self, email: str) -> Optional[UserAccount]:
        stmt = select(UserAccount).where(UserAccount.email == email.strip().lower())
        return self.session.execute(stmt).scalar_one_or_none()

    def get_user_by_id(self, user_id: str) -> Optional[UserAccount]:
        stmt = select(UserAccount).where(UserAccount.user_id == user_id)
        return self.session.execute(stmt).scalar_one_or_none()

    def get_organization_by_id(self, organization_id: str) -> Optional[Organization]:
        stmt = select(Organization).where(Organization.organization_id == organization_id)
        return self.session.execute(stmt).scalar_one_or_none()

    def get_organization_by_email(self, official_email: str) -> Optional[Organization]:
        stmt = select(Organization).where(
            Organization.official_email == official_email.strip().lower()
        )
        return self.session.execute(stmt).scalar_one_or_none()

    def list_organizations(
        self,
        *,
        approval_status: Optional[str] = None,
    ) -> List[Organization]:
        stmt = select(Organization).order_by(Organization.created_at.desc())
        if approval_status:
            stmt = stmt.where(Organization.approval_status == approval_status.strip().upper())
        return list(self.session.execute(stmt).scalars().all())

    def create_candidate_account_and_profile(
        self,
        *,
        user_id: str,
        email: str,
        password_hash: str,
        full_name: str,
        phone_number: str,
        college_university: str,
        degree_name: str,
        branch: str,
        graduation_year: int,
        now: Optional[datetime] = None,
    ) -> Tuple[UserAccount, StudentProfile]:
        ts = now or utc_now()
        user = UserAccount(
            user_id=user_id,
            email=email,
            password_hash=password_hash,
            full_name=full_name,
            phone_number=phone_number,
            role="APPLICANT",
            organization_id=None,
            account_status="ACTIVE",
            created_at=ts,
            updated_at=ts,
        )
        profile = StudentProfile(
            student_id=user_id,
            full_name=full_name,
            email=email,
            phone_number=phone_number,
            college_university=college_university,
            degree_name=degree_name,
            branch=branch,
            graduation_year=graduation_year,
            profile_completed=False,
            age=None,
            annual_family_income_inr=None,
            govt_job_family_member=False,
            highest_education_level=None,
            institution_type="Normal",
            social_category="GEN",
            willing_to_relocate=True,
            primary_skills=[],
            experience_months=0,
            gpa_or_percentage=None,
            role_family_preference=None,
            created_at=ts,
            updated_at=ts,
        )
        self.session.add(user)
        self.session.add(profile)
        self.session.flush()
        return user, profile

    def create_organization_and_employer(
        self,
        *,
        organization_id: str,
        user_id: str,
        company_name: str,
        official_email: str,
        password_hash: str,
        contact_person: str,
        phone_number: str,
        industry: str,
        website: Optional[str],
        description: str,
        now: Optional[datetime] = None,
    ) -> Tuple[Organization, UserAccount]:
        ts = now or utc_now()
        org = Organization(
            organization_id=organization_id,
            company_name=company_name,
            official_email=official_email,
            contact_person=contact_person,
            phone_number=phone_number,
            industry=industry,
            website=website,
            description=description,
            approval_status="PENDING_APPROVAL",
            created_at=ts,
            updated_at=ts,
        )
        user = UserAccount(
            user_id=user_id,
            email=official_email,
            password_hash=password_hash,
            full_name=contact_person,
            phone_number=phone_number,
            role="EMPLOYER",
            organization_id=organization_id,
            account_status="PENDING_APPROVAL",
            created_at=ts,
            updated_at=ts,
        )
        self.session.add(org)
        self.session.add(user)
        self.session.flush()
        return org, user

    def approve_organization(
        self,
        org: Organization,
        *,
        admin_user_id: str,
        now: Optional[datetime] = None,
    ) -> Organization:
        ts = now or utc_now()
        org.approval_status = "APPROVED"
        org.approved_by = admin_user_id
        org.approved_at = ts
        org.rejection_reason = None
        org.updated_at = ts

        users = self.session.execute(
            select(UserAccount).where(UserAccount.organization_id == org.organization_id)
        ).scalars().all()
        for user in users:
            user.account_status = "ACTIVE"
            user.updated_at = ts

        self.session.flush()
        return org

    def reject_organization(
        self,
        org: Organization,
        *,
        admin_user_id: str,
        reason: Optional[str] = None,
        now: Optional[datetime] = None,
    ) -> Organization:
        ts = now or utc_now()
        org.approval_status = "REJECTED"
        org.approved_by = admin_user_id
        org.approved_at = ts
        org.rejection_reason = reason.strip() if reason and reason.strip() else "Rejected by Scheme Admin"
        org.updated_at = ts

        users = self.session.execute(
            select(UserAccount).where(UserAccount.organization_id == org.organization_id)
        ).scalars().all()
        for user in users:
            user.account_status = "REJECTED"
            user.updated_at = ts

        self.session.flush()
        return org
