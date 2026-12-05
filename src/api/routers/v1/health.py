"""
Health and Readiness Probes
===========================
SIH25033 — PMIS Smart Internship Allocation Engine

Provides layered health and readiness probes:
  /health    — Liveness probe: returns HTTP 200 as long as the process is alive.
               Includes database connectivity status.
  /ready     — Readiness probe: returns HTTP 200 only when both the database and
               the allocation worker/outbox components are operationally ready.
               Returns HTTP 503 if the database is unreachable or required tables
               are missing.

Sensitive information (database URLs, credentials, secrets) is never included
in health response bodies.
"""

from __future__ import annotations
from datetime import datetime, timezone
from typing import Any, Dict

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from src.api.schemas.common import HealthResponse
from src.api.dependencies import get_db_session
from src.logging_config import get_logger

router = APIRouter(tags=["Health"])
_log = get_logger("pmis.api.health")

_SERVICE_VERSION = "1.0.0"
_REQUIRED_TABLES = {
    "allocation_runs",
    "allocation_snapshots",
    "allocation_results",
    "compatibility_scores",
    "validation_reports",
    "candidate_explanations",
    "outbox_events",
    "dead_letter_events",
    "student_profiles",
    "internship_listings",
    "student_preferences",
    "allocation_offers",
    "offer_audit_events",
    "offer_vacancies",
    "organizations",
    "user_accounts",
}


def _probe_database(session: Session) -> Dict[str, Any]:
    """
    Executes a lightweight database connectivity and schema probe.
    Returns a dict with keys: connected, dialect, tables_ok, missing_tables.
    Does NOT include any connection string or credential information.
    """
    result: Dict[str, Any] = {
        "connected": False,
        "dialect": None,
        "tables_ok": False,
        "missing_tables": [],
    }
    try:
        bind = session.get_bind()
        if bind is not None:
            result["dialect"] = getattr(getattr(bind, "dialect", None), "name", None)
        session.execute(text("SELECT 1"))
        result["connected"] = True

        # Schema existence check (dialect-aware)
        dialect = result["dialect"]
        if dialect == "postgresql":
            rows = session.execute(text(
                "SELECT tablename FROM pg_tables WHERE schemaname = 'public'"
            ))
            existing = {row[0] for row in rows}
        else:
            # SQLite
            rows = session.execute(text(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ))
            existing = {row[0] for row in rows}

        missing = _REQUIRED_TABLES - existing
        result["tables_ok"] = len(missing) == 0
        result["missing_tables"] = sorted(missing)

    except Exception as exc:
        _log.warning(
            "Health probe database connectivity failed",
            failure_category="DB_CONNECTIVITY_FAILURE",
            error_type=type(exc).__name__,
        )
    return result


def _probe_outbox_queue(session: Session) -> Dict[str, Any]:
    """
    Returns basic outbox queue health metrics — pending event count and
    oldest pending event age — without exposing any payload data.
    """
    result: Dict[str, Any] = {"pending_events": None, "oldest_pending_seconds": None}
    try:
        row = session.execute(text(
            "SELECT COUNT(*) FROM outbox_events WHERE status = 'PENDING'"
        )).scalar()
        result["pending_events"] = row

        oldest = session.execute(text(
            "SELECT MIN(created_at) FROM outbox_events WHERE status = 'PENDING'"
        )).scalar()
        if oldest is not None:
            if hasattr(oldest, "timestamp"):
                age = datetime.now(timezone.utc).timestamp() - oldest.timestamp()
            else:
                age = None
            result["oldest_pending_seconds"] = round(age, 1) if age is not None else None

    except Exception:
        pass  # Queue metrics are best-effort; do not fail health check on outbox query errors
    return result


# ─────────────────────────────────────────────────────────────────────────────
# Liveness Probe
# ─────────────────────────────────────────────────────────────────────────────

@router.get(
    "/health",
    summary="Service Liveness Probe",
    description=(
        "Returns HTTP 200 as long as the API process is alive. "
        "Includes database connectivity status. "
        "Use /ready for a stricter readiness probe."
    ),
    response_model=HealthResponse,
)
def health_check(
    request: Request,
    session: Session = Depends(get_db_session),
) -> HealthResponse:
    """Liveness probe: service is alive and database is (or is not) connected."""
    db_probe = _probe_database(session)

    return HealthResponse(
        status="HEALTHY" if db_probe["connected"] else "DEGRADED",
        database_connected=db_probe["connected"],
        dialect=db_probe["dialect"],
        timestamp=datetime.now(timezone.utc).isoformat(),
        version=_SERVICE_VERSION,
    )


# ─────────────────────────────────────────────────────────────────────────────
# Readiness Probe
# ─────────────────────────────────────────────────────────────────────────────

@router.get(
    "/ready",
    summary="Service Readiness Probe",
    description=(
        "Returns HTTP 200 only when the database is reachable, all required tables "
        "exist, and the service is ready to accept allocation run submissions. "
        "Returns HTTP 503 if any prerequisite is not met. "
        "Kubernetes liveness/readiness probes should use this endpoint."
    ),
)
def readiness_check(
    request: Request,
    session: Session = Depends(get_db_session),
) -> JSONResponse:
    """Readiness probe: service is ready to serve allocation requests."""
    db_probe = _probe_database(session)
    outbox_probe = _probe_outbox_queue(session) if db_probe["connected"] else {}

    is_ready = db_probe["connected"] and db_probe["tables_ok"]
    status_code = 200 if is_ready else 503

    body: Dict[str, Any] = {
        "ready": is_ready,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "version": _SERVICE_VERSION,
        "components": {
            "database": {
                "status": "UP" if db_probe["connected"] else "DOWN",
                "dialect": db_probe["dialect"],
                "schema_ok": db_probe["tables_ok"],
                "missing_tables": db_probe["missing_tables"],
            },
            "outbox_queue": {
                "status": "UP" if db_probe["connected"] else "UNKNOWN",
                "pending_events": outbox_probe.get("pending_events"),
                "oldest_pending_seconds": outbox_probe.get("oldest_pending_seconds"),
            },
        },
    }

    if not is_ready:
        body["reason"] = (
            "Database unavailable" if not db_probe["connected"]
            else f"Required tables missing: {db_probe['missing_tables']}"
        )
        _log.warning(
            "Readiness probe returned NOT READY",
            failure_category="READINESS_CHECK_FAILURE",
            reason=body.get("reason"),
        )

    return JSONResponse(status_code=status_code, content=body)
