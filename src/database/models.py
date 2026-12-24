"""
PMIS M6 Core Persistence Entity Models
======================================
SIH25033: AI-Based Smart Allocation Engine for PM Internship Scheme
SQLAlchemy 2.0 ORM Declarative Models for Allocation Runs, Snapshots, Results,
Scores, Invariant Validation, Explanations, and Transactional Outbox.
"""

from __future__ import annotations
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    JSON,
    TypeDecorator,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.database.config import Base


class AwareDateTime(TypeDecorator):
    """
    SQLAlchemy TypeDecorator providing robust UTC-aware DateTime across both
    PostgreSQL (native TIMESTAMP WITH TIME ZONE) and SQLite (ISO-8601 strings).
    """
    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: Optional[datetime], dialect: Any) -> Optional[datetime]:
        if value is not None:
            if value.tzinfo is None:
                value = value.replace(tzinfo=timezone.utc)
            else:
                value = value.astimezone(timezone.utc)
        return value

    def process_result_value(self, value: Optional[datetime], dialect: Any) -> Optional[datetime]:
        if value is not None and value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value


def generate_uuid() -> str:
    """Generates a standard UUID4 hex string."""
    return str(uuid.uuid4())


def utc_now() -> datetime:
    """Returns current datetime in UTC timezone."""
    return datetime.now(timezone.utc)


class AllocationRun(Base):
    """
    Primary tracking entity for an allocation engine run lifecycle.
    Manages execution status, worker leasing, and monotonic fencing tokens.
    """
    __tablename__ = "allocation_runs"

    run_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING", index=True)
    worker_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    fencing_token: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True, index=True)
    leased_until: Mapped[Optional[datetime]] = mapped_column(AwareDateTime, nullable=True, index=True)
    heartbeat_at: Mapped[Optional[datetime]] = mapped_column(AwareDateTime, nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    replacement_mode: Mapped[str] = mapped_column(String(32), nullable=False, default="DISABLED")
    max_replacement_waves: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    replacement_ttl_hours: Mapped[int] = mapped_column(Integer, nullable=False, default=72)
    replacement_cutoff_at: Mapped[Optional[datetime]] = mapped_column(AwareDateTime, nullable=True)
    timing_metrics: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    summary_statistics: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(AwareDateTime, nullable=False, default=utc_now)
    completed_at: Mapped[Optional[datetime]] = mapped_column(AwareDateTime, nullable=True)

    # Relationships
    snapshot: Mapped[Optional[AllocationSnapshot]] = relationship(
        "AllocationSnapshot", back_populates="run", cascade="all, delete-orphan", uselist=False
    )
    results: Mapped[List[AllocationResult]] = relationship(
        "AllocationResult", back_populates="run", cascade="all, delete-orphan"
    )
    scores: Mapped[List[CompatibilityScoreRecord]] = relationship(
        "CompatibilityScoreRecord", back_populates="run", cascade="all, delete-orphan"
    )
    validation_report: Mapped[Optional[ValidationReportRecord]] = relationship(
        "ValidationReportRecord", back_populates="run", cascade="all, delete-orphan", uselist=False
    )
    explanations: Mapped[List[CandidateExplanationRecord]] = relationship(
        "CandidateExplanationRecord", back_populates="run", cascade="all, delete-orphan"
    )
    outbox_events: Mapped[List[OutboxEvent]] = relationship(
        "OutboxEvent", back_populates="run", cascade="all, delete-orphan"
    )
    offers: Mapped[List[AllocationOffer]] = relationship(
        "AllocationOffer", back_populates="run", cascade="all, delete-orphan"
    )
    offer_audit_events: Mapped[List[OfferAuditEvent]] = relationship(
        "OfferAuditEvent", back_populates="run", cascade="all, delete-orphan"
    )
    vacancies: Mapped[List[OfferVacancy]] = relationship(
        "OfferVacancy", back_populates="run", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("ix_allocation_runs_lease_check", "status", "leased_until"),
    )


class AllocationSnapshot(Base):
    """
    Immutable frozen snapshot of raw input records for a run.
    Guarantees strict auditability without mutating canonical datasets.
    """
    __tablename__ = "allocation_snapshots"

    snapshot_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("allocation_runs.run_id", ondelete="CASCADE"), unique=True, nullable=False
    )
    input_sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    candidate_count: Mapped[int] = mapped_column(Integer, nullable=False)
    internship_count: Mapped[int] = mapped_column(Integer, nullable=False)
    scenario_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    snapshot_payload: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(AwareDateTime, nullable=False, default=utc_now)

    run: Mapped[AllocationRun] = relationship("AllocationRun", back_populates="snapshot")


class AllocationResult(Base):
    """
    Discrete matching outcome records mu(c) generated by Quota Deferred Acceptance.
    """
    __tablename__ = "allocation_results"

    result_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("allocation_runs.run_id", ondelete="CASCADE"), nullable=False, index=True
    )
    candidate_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    internship_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    allocated_category: Mapped[str] = mapped_column(String(32), nullable=False)
    is_reassigned: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(AwareDateTime, nullable=False, default=utc_now)

    run: Mapped[AllocationRun] = relationship("AllocationRun", back_populates="results")

    __table_args__ = (
        Index("ix_allocation_results_run_cand", "run_id", "candidate_id"),
        Index("ix_allocation_results_run_int", "run_id", "internship_id"),
    )


class CompatibilityScoreRecord(Base):
    """
    Compatibility score records S_ij produced by EXP-09 for all evaluated stated choices.
    """
    __tablename__ = "compatibility_scores"

    score_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("allocation_runs.run_id", ondelete="CASCADE"), nullable=False, index=True
    )
    candidate_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    internship_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    compatibility_score: Mapped[float] = mapped_column(Float, nullable=False)
    raw_score: Mapped[float] = mapped_column(Float, nullable=False)
    is_eligible: Mapped[bool] = mapped_column(Boolean, nullable=False)
    eligibility_reasons: Mapped[Optional[List[str]]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(AwareDateTime, nullable=False, default=utc_now)

    run: Mapped[AllocationRun] = relationship("AllocationRun", back_populates="scores")

    __table_args__ = (
        Index("ix_compatibility_scores_run_cand_int", "run_id", "candidate_id", "internship_id"),
    )


class ValidationReportRecord(Base):
    """
    Certified mathematical validation report for quota compliance and stability invariants.
    """
    __tablename__ = "validation_reports"

    report_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("allocation_runs.run_id", ondelete="CASCADE"), unique=True, nullable=False
    )
    is_valid: Mapped[bool] = mapped_column(Boolean, nullable=False)
    is_quota_compliant: Mapped[bool] = mapped_column(Boolean, nullable=False)
    is_stable: Mapped[bool] = mapped_column(Boolean, nullable=False)
    has_blocking_pairs: Mapped[bool] = mapped_column(Boolean, nullable=False)
    blocking_pair_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    quota_violations_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    validation_details: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    verified_at: Mapped[datetime] = mapped_column(AwareDateTime, nullable=False, default=utc_now)

    run: Mapped[AllocationRun] = relationship("AllocationRun", back_populates="validation_report")


class CandidateExplanationRecord(Base):
    """
    Natural language decision explanations and rank justifications for candidates.
    """
    __tablename__ = "candidate_explanations"

    explanation_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("allocation_runs.run_id", ondelete="CASCADE"), nullable=False, index=True
    )
    candidate_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    allocated_internship_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    preference_rank: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    narrative: Mapped[str] = mapped_column(Text, nullable=False)
    rejection_reasons: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(AwareDateTime, nullable=False, default=utc_now)

    run: Mapped[AllocationRun] = relationship("AllocationRun", back_populates="explanations")

    __table_args__ = (
        Index("ix_candidate_explanations_run_cand", "run_id", "candidate_id"),
    )


class OutboxEvent(Base):
    """
    Transactional outbox event row guaranteeing at-least-once asynchronous task dispatch.
    """
    __tablename__ = "outbox_events"

    event_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("allocation_runs.run_id", ondelete="CASCADE"), nullable=False, index=True
    )
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    payload: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING", index=True)
    leased_until: Mapped[Optional[datetime]] = mapped_column(AwareDateTime, nullable=True, index=True)
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(AwareDateTime, nullable=False, default=utc_now)
    dispatched_at: Mapped[Optional[datetime]] = mapped_column(AwareDateTime, nullable=True)

    run: Mapped[AllocationRun] = relationship("AllocationRun", back_populates="outbox_events")

    __table_args__ = (
        Index("ix_outbox_events_poll", "status", "created_at"),
    )


class DeadLetterEvent(Base):
    """
    Terminal failure log for exhausted retries or critical unhandled exceptions.
    """
    __tablename__ = "dead_letter_events"

    dead_letter_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    run_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    failure_reason: Mapped[str] = mapped_column(Text, nullable=False)
    retry_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    payload: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    failed_at: Mapped[datetime] = mapped_column(AwareDateTime, nullable=False, default=utc_now)


ACCOUNT_STATUSES = ("ACTIVE", "PENDING_APPROVAL", "REJECTED", "SUSPENDED")
ORGANIZATION_APPROVAL_STATUSES = ("PENDING_APPROVAL", "APPROVED", "REJECTED")


class Organization(Base):
    """
    Registered partner employer organization participating in PMIS.
    Requires explicit SCHEME_ADMIN approval before creating internships.
    """
    __tablename__ = "organizations"

    organization_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    company_name: Mapped[str] = mapped_column(String(160), nullable=False)
    official_email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True, index=True)
    contact_person: Mapped[str] = mapped_column(String(160), nullable=False)
    phone_number: Mapped[str] = mapped_column(String(32), nullable=False)
    industry: Mapped[str] = mapped_column(String(128), nullable=False)
    website: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    approval_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="PENDING_APPROVAL", index=True
    )
    approved_by: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    approved_at: Mapped[Optional[datetime]] = mapped_column(AwareDateTime, nullable=True)
    rejection_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(AwareDateTime, nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(AwareDateTime, nullable=False, default=utc_now)

    users: Mapped[List[UserAccount]] = relationship("UserAccount", back_populates="organization")


class UserAccount(Base):
    """
    Registered portal authentication account (APPLICANT or EMPLOYER).
    Reuses existing JWT UserPrincipal (`user_id`, `role`, `organization_id`) semantics.
    """
    __tablename__ = "user_accounts"

    user_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    phone_number: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    role: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    organization_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("organizations.organization_id", ondelete="SET NULL"), nullable=True, index=True
    )
    account_status: Mapped[str] = mapped_column(String(32), nullable=False, default="ACTIVE", index=True)
    created_at: Mapped[datetime] = mapped_column(AwareDateTime, nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(AwareDateTime, nullable=False, default=utc_now)

    organization: Mapped[Optional[Organization]] = relationship("Organization", back_populates="users")


class StudentProfile(Base):
    """
    Registered student / applicant profile persisted for statutory eligibility checks
    and preference submission. Distinct from allocation_snapshots.
    """
    __tablename__ = "student_profiles"

    student_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, unique=True, index=True)
    phone_number: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    college_university: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    branch: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    graduation_year: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    profile_completed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    age: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    annual_family_income_inr: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    govt_job_family_member: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    highest_education_level: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    institution_type: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, default="Normal")
    degree_name: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    social_category: Mapped[str] = mapped_column(String(32), nullable=False, default="GEN")
    home_state: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    home_district: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    willing_to_relocate: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    primary_skills: Mapped[List[str]] = mapped_column(JSON, nullable=False, default=list)
    experience_months: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    gpa_or_percentage: Mapped[Optional[float]] = mapped_column(Float, nullable=True, default=None)
    role_family_preference: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, default=None)
    prior_nats_naps: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True, default=None)
    active_govt_skill_training: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True, default=None)
    rule07_declaration_source: Mapped[Optional[str]] = mapped_column(String(32), nullable=True, default=None)
    gender: Mapped[Optional[str]] = mapped_column(String(16), nullable=True, default=None)
    pwd_status: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    pwd_type: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, default=None)
    created_at: Mapped[datetime] = mapped_column(AwareDateTime, nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(AwareDateTime, nullable=False, default=utc_now)

    preferences: Mapped[List[StudentPreferenceRecord]] = relationship(
        "StudentPreferenceRecord",
        back_populates="student",
        cascade="all, delete-orphan",
        order_by="StudentPreferenceRecord.preference_rank.asc()",
    )


class InternshipListingRecord(Base):
    """
    Employer-owned internship listing participating in the PMIS catalog.
    Organization ownership is enforced strictly via organization_id.
    """
    __tablename__ = "internship_listings"

    internship_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    organization_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    organization_name: Mapped[str] = mapped_column(String(160), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    role_family: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, default=None)
    min_education_tier: Mapped[str] = mapped_column(String(64), nullable=False)
    total_openings: Mapped[int] = mapped_column(Integer, nullable=False)
    work_location_district: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    work_location_state: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    is_remote: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    required_skills: Mapped[List[str]] = mapped_column(JSON, nullable=False, default=list)
    social_category_quotas: Mapped[Dict[str, int]] = mapped_column(JSON, nullable=False, default=dict)
    women_reservation_pct: Mapped[float] = mapped_column(Float, nullable=False, default=33.0)
    pwd_reservation_pct: Mapped[float] = mapped_column(Float, nullable=False, default=4.0)
    monthly_stipend_inr: Mapped[float] = mapped_column(Float, nullable=False, default=5000.0)
    duration_months: Mapped[int] = mapped_column(Integer, nullable=False, default=6)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(AwareDateTime, nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(AwareDateTime, nullable=False, default=utc_now)

    __table_args__ = (
        Index("ix_internship_listings_org_active", "organization_id", "is_active"),
    )


class StudentPreferenceRecord(Base):
    """
    Ranked candidate preference choice (up to 5 per student).
    """
    __tablename__ = "student_preferences"

    preference_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    student_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("student_profiles.student_id", ondelete="CASCADE"), nullable=False, index=True
    )
    internship_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("internship_listings.internship_id", ondelete="CASCADE"), nullable=False, index=True
    )
    preference_rank: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(AwareDateTime, nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(AwareDateTime, nullable=False, default=utc_now)

    student: Mapped[StudentProfile] = relationship("StudentProfile", back_populates="preferences")
    internship: Mapped[InternshipListingRecord] = relationship("InternshipListingRecord")

    __table_args__ = (
        UniqueConstraint("student_id", "internship_id", name="uq_student_pref_internship"),
        UniqueConstraint("student_id", "preference_rank", name="uq_student_pref_rank"),
    )


OFFER_STATUSES = ("OFFERED", "ACCEPTED", "DECLINED", "EXPIRED", "REPLACED")
REPLACEMENT_MODES = ("DISABLED", "CONSTRAINED_QUOTA_REFILL")
VACANCY_STATUSES = ("PENDING", "FILLED", "EXHAUSTED", "CANCELLED")


class AllocationOffer(Base):
    """
    Post-allocation offer lifecycle record tracking candidate decision state,
    acceptance deadline, capacity commitment, replacement wave, and audit version.
    """
    __tablename__ = "allocation_offers"

    offer_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("allocation_runs.run_id", ondelete="CASCADE"), nullable=False, index=True
    )
    result_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("allocation_results.result_id", ondelete="CASCADE"), nullable=True
    )
    candidate_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    internship_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    allocated_category: Mapped[str] = mapped_column(String(32), nullable=False, default="GEN")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="OFFERED", index=True)
    expires_at: Mapped[Optional[datetime]] = mapped_column(AwareDateTime, nullable=True, index=True)
    decided_at: Mapped[Optional[datetime]] = mapped_column(AwareDateTime, nullable=True)
    decision_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    superseded_by_offer_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    wave_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    replaced_from_offer_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(AwareDateTime, nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(AwareDateTime, nullable=False, default=utc_now)

    run: Mapped[AllocationRun] = relationship("AllocationRun", back_populates="offers")
    audit_events: Mapped[List[OfferAuditEvent]] = relationship(
        "OfferAuditEvent",
        back_populates="offer",
        cascade="all, delete-orphan",
        order_by="OfferAuditEvent.audit_id.asc()",
    )

    __table_args__ = (
        UniqueConstraint("run_id", "candidate_id", name="uq_allocation_offers_run_cand"),
        Index("ix_allocation_offers_run_int_status", "run_id", "internship_id", "status"),
    )


class OfferAuditEvent(Base):
    """
    Append-only audit log recording every allocation offer lifecycle state transition.
    """
    __tablename__ = "offer_audit_events"

    audit_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    offer_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("allocation_offers.offer_id", ondelete="CASCADE"), nullable=False, index=True
    )
    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("allocation_runs.run_id", ondelete="CASCADE"), nullable=False, index=True
    )
    candidate_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    internship_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    previous_status: Mapped[Optional[str]] = mapped_column(String(24), nullable=True)
    new_status: Mapped[str] = mapped_column(String(24), nullable=False)
    actor_role: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_user_id: Mapped[str] = mapped_column(String(64), nullable=False)
    reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    metadata_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(AwareDateTime, nullable=False, default=utc_now)

    offer: Mapped[AllocationOffer] = relationship("AllocationOffer", back_populates="audit_events")
    run: Mapped[AllocationRun] = relationship("AllocationRun", back_populates="offer_audit_events")


class OfferVacancy(Base):
    """
    Idempotent Case C vacancy ledger keyed uniquely by source_offer_id.
    Prevents duplicate replacement creation across retried declines/expiries.
    """
    __tablename__ = "offer_vacancies"

    vacancy_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    run_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("allocation_runs.run_id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_offer_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("allocation_offers.offer_id", ondelete="CASCADE"), nullable=False, unique=True
    )
    internship_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    allocated_category: Mapped[str] = mapped_column(String(32), nullable=False)
    trigger_event: Mapped[str] = mapped_column(String(24), nullable=False)
    wave_number: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="PENDING", index=True)
    replacement_offer_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    exhaustion_reason: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    opened_at: Mapped[datetime] = mapped_column(AwareDateTime, nullable=False, default=utc_now)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(AwareDateTime, nullable=True)

    run: Mapped[AllocationRun] = relationship("AllocationRun", back_populates="vacancies")

    __table_args__ = (
        Index("ix_offer_vacancies_run_status", "run_id", "status", "opened_at"),
    )
