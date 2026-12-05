"""
Authentication, Self-Service Registration & Company Approval Pydantic Schemas
=============================================================================
Strict input contracts with `extra="forbid"` to prevent role/tenant privilege
escalation and never expose passwords or hashes in response models.
"""

from __future__ import annotations

import re
from typing import List, Optional
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from src.api.security import Role

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _normalize_and_validate_email(value: str) -> str:
    cleaned = str(value).strip().lower()
    if not cleaned or len(cleaned) > 255 or not _EMAIL_RE.match(cleaned):
        raise ValueError("Invalid email address format.")
    return cleaned


def _require_non_blank(value: str, field_name: str) -> str:
    cleaned = str(value).strip()
    if not cleaned:
        raise ValueError(f"{field_name} must not be blank.")
    return cleaned


def _validate_phone(value: str) -> str:
    cleaned = str(value).strip()
    digits = re.sub(r"\D", "", cleaned)
    if len(digits) < 7 or len(digits) > 15:
        raise ValueError("Phone number must contain between 7 and 15 digits.")
    return cleaned


def _validate_password_strength(password: str) -> str:
    if len(password) < 8 or len(password) > 128:
        raise ValueError("Password must be between 8 and 128 characters long.")
    if not any(ch.isalpha() for ch in password) or not any(ch.isdigit() for ch in password):
        raise ValueError("Password must include at least one letter and one number.")
    return password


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
    approval_status: Optional[str] = None


class CandidateRegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(..., min_length=2, max_length=160)
    email: str = Field(..., min_length=5, max_length=255)
    password: str = Field(..., min_length=8, max_length=128)
    confirm_password: str = Field(..., min_length=8, max_length=128)
    phone_number: str = Field(..., min_length=7, max_length=32)
    college_university: str = Field(..., min_length=2, max_length=160)
    degree_name: str = Field(..., min_length=2, max_length=128)
    branch: str = Field(..., min_length=2, max_length=128)
    graduation_year: int = Field(..., ge=1995, le=2035)

    @field_validator("full_name", "college_university", "degree_name", "branch")
    @classmethod
    def validate_non_blank_strings(cls, v: str, info) -> str:
        return _require_non_blank(v, str(info.field_name))

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        return _normalize_and_validate_email(v)

    @field_validator("phone_number")
    @classmethod
    def validate_phone_number(cls, v: str) -> str:
        return _validate_phone(v)

    @field_validator("password")
    @classmethod
    def validate_password(cls, v: str) -> str:
        return _validate_password_strength(v)

    @model_validator(mode="after")
    def validate_passwords_match(self) -> CandidateRegisterRequest:
        if self.password != self.confirm_password:
            raise ValueError("password and confirm_password do not match.")
        return self


class CandidateRegisterResponse(BaseModel):
    user_id: str
    email: str
    full_name: str
    role: str
    account_status: str
    profile_completed: bool
    college_university: str
    degree_name: str
    branch: str
    graduation_year: int
    message: str


class CompanyRegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    company_name: str = Field(..., min_length=2, max_length=160)
    official_email: str = Field(..., min_length=5, max_length=255)
    password: str = Field(..., min_length=8, max_length=128)
    confirm_password: str = Field(..., min_length=8, max_length=128)
    contact_person: str = Field(..., min_length=2, max_length=160)
    phone_number: str = Field(..., min_length=7, max_length=32)
    industry: str = Field(..., min_length=2, max_length=128)
    website: Optional[str] = Field(default=None, max_length=255)
    description: str = Field(..., min_length=5, max_length=4000)

    @field_validator("company_name", "contact_person", "industry", "description")
    @classmethod
    def validate_non_blank_strings(cls, v: str, info) -> str:
        return _require_non_blank(v, str(info.field_name))

    @field_validator("official_email")
    @classmethod
    def validate_official_email(cls, v: str) -> str:
        return _normalize_and_validate_email(v)

    @field_validator("phone_number")
    @classmethod
    def validate_phone_number(cls, v: str) -> str:
        return _validate_phone(v)

    @field_validator("website")
    @classmethod
    def validate_website(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = str(v).strip()
        if not cleaned:
            return None
        parsed = urlparse(cleaned)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ValueError("Website URL must begin with http:// or https:// and include a valid host.")
        return cleaned

    @field_validator("password")
    @classmethod
    def validate_password(cls, v: str) -> str:
        return _validate_password_strength(v)

    @model_validator(mode="after")
    def validate_passwords_match(self) -> CompanyRegisterRequest:
        if self.password != self.confirm_password:
            raise ValueError("password and confirm_password do not match.")
        return self


class CompanyRegisterResponse(BaseModel):
    user_id: str
    organization_id: str
    company_name: str
    official_email: str
    contact_person: str
    industry: str
    website: Optional[str] = None
    role: str
    approval_status: str
    account_status: str
    message: str


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=1, max_length=128)
    expires_in_seconds: int = Field(default=3600, ge=60, le=86400)

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        return _normalize_and_validate_email(v)


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user_id: str
    email: str
    full_name: str
    role: str
    organization_id: Optional[str] = None
    approval_status: Optional[str] = None


class OrganizationSummaryResponse(BaseModel):
    organization_id: str
    company_name: str
    official_email: str
    contact_person: str
    phone_number: str
    industry: str
    website: Optional[str] = None
    description: str
    approval_status: str
    approved_by: Optional[str] = None
    approved_at: Optional[str] = None
    rejection_reason: Optional[str] = None
    created_at: str


class OrganizationListResponse(BaseModel):
    organizations: List[OrganizationSummaryResponse]


class CompanyRejectRequest(BaseModel):
    reason: Optional[str] = Field(default=None, max_length=500)
