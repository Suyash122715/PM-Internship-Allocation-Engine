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
    run_id: Mapped[str] = mapped_column(String(36), ForeignKey("allocation_runs.run_id", ondelete="CASCADE"), unique=True, nullable=False)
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
    run_id: Mapped[str] = mapped_column(String(36), ForeignKey("allocation_runs.run_id", ondelete="CASCADE"), nullable=False, index=True)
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
    run_id: Mapped[str] = mapped_column(String(36), ForeignKey("allocation_runs.run_id", ondelete="CASCADE"), nullable=False, index=True)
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
    run_id: Mapped[str] = mapped_column(String(36), ForeignKey("allocation_runs.run_id", ondelete="CASCADE"), unique=True, nullable=False)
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
    run_id: Mapped[str] = mapped_column(String(36), ForeignKey("allocation_runs.run_id", ondelete="CASCADE"), nullable=False, index=True)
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
    run_id: Mapped[str] = mapped_column(String(36), ForeignKey("allocation_runs.run_id", ondelete="CASCADE"), nullable=False, index=True)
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
