"""
PMIS M6 Database Package
========================
SIH25033: AI-Based Smart Allocation Engine for PM Internship Scheme
Exposes database models, configuration, session utilities, and repositories.
"""

from src.database.config import (
    Base,
    DatabaseConfig,
    get_engine,
    get_session_factory,
    session_scope,
    SessionFactory,
)
from src.database.models import (
    AllocationRun,
    AllocationSnapshot,
    AllocationResult,
    CompatibilityScoreRecord,
    ValidationReportRecord,
    CandidateExplanationRecord,
    OutboxEvent,
    DeadLetterEvent,
    generate_uuid,
    utc_now,
)
from src.database.repository import (
    AllocationRepository,
    OutboxRepository,
    DatabaseRepositoryError,
    RunNotFoundError,
    StaleWorkerFencingError,
)

__all__ = [
    "Base",
    "DatabaseConfig",
    "get_engine",
    "get_session_factory",
    "session_scope",
    "SessionFactory",
    "AllocationRun",
    "AllocationSnapshot",
    "AllocationResult",
    "CompatibilityScoreRecord",
    "ValidationReportRecord",
    "CandidateExplanationRecord",
    "OutboxEvent",
    "DeadLetterEvent",
    "generate_uuid",
    "utc_now",
    "AllocationRepository",
    "OutboxRepository",
    "DatabaseRepositoryError",
    "RunNotFoundError",
    "StaleWorkerFencingError",
]
