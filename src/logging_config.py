"""
PMIS Structured Logging Configuration
======================================
SIH25033: AI-Based Smart Internship Allocation Engine

Provides structured JSON logging for the PMIS service and worker processes.
Ensures:
- Allocation run ID, worker ID, fencing token, and failure category are always
  included in relevant log records.
- Sensitive candidate data (names, contact info, social category) is never logged.
- API secrets, JWT keys, and database credentials are never logged.
- Log level is configurable via PMIS_LOG_LEVEL environment variable.

Usage:
    from src.logging_config import get_logger, configure_logging
    configure_logging()
    logger = get_logger(__name__)
    logger.info("Worker claimed run", run_id=run_id, worker_id=worker_id,
                fencing_token=token, lease_seconds=30)
"""

from __future__ import annotations

import json
import logging
import os
import sys
import traceback
from datetime import datetime, timezone
from typing import Any, Dict, Optional


# ─────────────────────────────────────────────────────────────────────────────
# Fields that must NEVER appear in log output
# ─────────────────────────────────────────────────────────────────────────────

_REDACTED_FIELDS = frozenset({
    # API secrets
    "admin_api_key",
    "api_key",
    "jwt_secret",
    "jwt_secret_key",
    "pmis_admin_api_key",
    "pmis_jwt_secret",
    "password",
    "secret",
    "token",          # auth tokens — not fencing tokens (use fencing_token key instead)
    "authorization",
    # Sensitive candidate PII
    "candidate_name",
    "name",
    "email",
    "phone",
    "mobile",
    "address",
    "aadhar",
    "pan",
    "bank_account",
    "income",
    "income_certificate",
    # DB credentials
    "database_url",
    "db_url",
    "db_password",
    "connection_string",
})


def _sanitize(record_dict: Dict[str, Any]) -> Dict[str, Any]:
    """Recursively redact known-sensitive keys from a log record dict."""
    sanitized: Dict[str, Any] = {}
    for k, v in record_dict.items():
        if k.lower() in _REDACTED_FIELDS:
            sanitized[k] = "[REDACTED]"
        elif isinstance(v, dict):
            sanitized[k] = _sanitize(v)
        else:
            sanitized[k] = v
    return sanitized


# ─────────────────────────────────────────────────────────────────────────────
# JSON Formatter
# ─────────────────────────────────────────────────────────────────────────────

class PMISJsonFormatter(logging.Formatter):
    """
    Formats log records as single-line JSON objects.
    Structured fields (run_id, worker_id, fencing_token, etc.) are promoted to
    top-level JSON keys for easy parsing by log aggregators (Loki, Datadog, etc.).
    """

    _STANDARD_KEYS = frozenset({
        "name", "msg", "args", "levelname", "levelno", "pathname",
        "filename", "module", "exc_info", "exc_text", "stack_info",
        "lineno", "funcName", "created", "msecs", "relativeCreated",
        "thread", "threadName", "processName", "process", "message",
        "taskName",
    })

    def format(self, record: logging.LogRecord) -> str:  # noqa: A003
        message = record.getMessage()

        log_entry: Dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": message,
        }

        # Promote structured extra fields
        for key, value in record.__dict__.items():
            if key not in self._STANDARD_KEYS and not key.startswith("_"):
                log_entry[key] = value

        # Include exception info if present
        if record.exc_info:
            log_entry["exception"] = traceback.format_exception(*record.exc_info)

        log_entry = _sanitize(log_entry)
        return json.dumps(log_entry, default=str, ensure_ascii=False)


# ─────────────────────────────────────────────────────────────────────────────
# Human-Readable Formatter (for development/console)
# ─────────────────────────────────────────────────────────────────────────────

class PMISConsoleFormatter(logging.Formatter):
    """
    Human-readable log format for local development:
    [TIMESTAMP] LEVEL    logger.name  — message  {key=value, ...}
    """

    LEVEL_COLORS = {
        "DEBUG": "\033[36m",  # Cyan
        "INFO": "\033[32m",  # Green
        "WARNING": "\033[33m",  # Yellow
        "ERROR": "\033[31m",  # Red
        "CRITICAL": "\033[1;31m",  # Bold Red
    }
    RESET = "\033[0m"

    _STANDARD_KEYS = PMISJsonFormatter._STANDARD_KEYS

    def format(self, record: logging.LogRecord) -> str:  # noqa: A003
        ts = datetime.fromtimestamp(record.created, tz=timezone.utc).strftime("%H:%M:%S.%f")[:-3]
        color = self.LEVEL_COLORS.get(record.levelname, "")
        level_str = f"{color}{record.levelname:<8}{self.RESET}"

        extras = {
            k: v for k, v in record.__dict__.items()
            if k not in self._STANDARD_KEYS and not k.startswith("_")
        }
        extras = _sanitize(extras)
        extra_str = "  " + "  ".join(f"{k}={v!r}" for k, v in extras.items()) if extras else ""

        base = f"[{ts}] {level_str} {record.name:<40} {record.getMessage()}{extra_str}"

        if record.exc_info:
            base += "\n" + self.formatException(record.exc_info)
        return base


# ─────────────────────────────────────────────────────────────────────────────
# Logging Setup
# ─────────────────────────────────────────────────────────────────────────────

class _DynamicStdoutHandler(logging.StreamHandler):  # type: ignore[type-arg]
    """StreamHandler that resolves sys.stdout dynamically so swapped/closed capture streams never fail."""

    def emit(self, record: logging.LogRecord) -> None:
        current_stdout = sys.stdout
        if current_stdout is None or getattr(current_stdout, "closed", False):
            return
        self.stream = current_stdout
        super().emit(record)


def configure_logging(
    level: Optional[str] = None,
    json_output: Optional[bool] = None,
) -> None:
    """
    Configures root PMIS logging.

    Args:
        level: Log level string (DEBUG/INFO/WARNING/ERROR). Defaults to
               PMIS_LOG_LEVEL env var, then INFO.
        json_output: If True, emit JSON lines. If False, emit human-readable output.
                     Defaults to True when PMIS_ENV=production or LOG_FORMAT=json.
    """
    log_level_str = (level or os.getenv("PMIS_LOG_LEVEL", "INFO")).upper()
    log_level = getattr(logging, log_level_str, logging.INFO)

    env = os.getenv("PMIS_ENV", "development").lower().strip()
    if env == "prod":
        env = "production"
    log_format = os.getenv("LOG_FORMAT", "")

    use_json = json_output if json_output is not None else (
        env == "production" or log_format.lower() == "json"
    )

    formatter: logging.Formatter = PMISJsonFormatter() if use_json else PMISConsoleFormatter()

    # Configure the PMIS namespace loggers without caching closed capture streams
    for logger_name in ("pmis", "src"):
        lgr = logging.getLogger(logger_name)
        lgr.setLevel(log_level)
        dynamic_handlers = [h for h in lgr.handlers if isinstance(h, _DynamicStdoutHandler)]
        if dynamic_handlers:
            for existing in dynamic_handlers:
                existing.setLevel(log_level)
                existing.setFormatter(formatter)
        elif not lgr.handlers:
            handler = _DynamicStdoutHandler(sys.stdout)
            handler.setLevel(log_level)
            handler.setFormatter(formatter)
            lgr.addHandler(handler)
        lgr.propagate = False

    # Suppress noisy third-party loggers
    for noisy in ("sqlalchemy.engine", "sqlalchemy.pool", "uvicorn.access"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def get_logger(name: str) -> "PMISLogger":
    """Returns a PMISLogger wrapping the standard Python logger for the given name."""
    return PMISLogger(logging.getLogger(name))


# ─────────────────────────────────────────────────────────────────────────────
# PMISLogger — Structured Logging Wrapper
# ─────────────────────────────────────────────────────────────────────────────

class PMISLogger:
    """
    Thin wrapper around a standard Python Logger that supports structured
    keyword arguments promoted to extra fields in the log record.

    Example:
        logger.info("Worker claimed run",
                    run_id="abc123", worker_id="worker-01",
                    fencing_token=42, lease_seconds=30)
    """

    def __init__(self, logger: logging.Logger) -> None:
        self._logger = logger

    def _log(self, level: int, message: str, **kwargs: Any) -> None:
        self._logger.log(level, message, extra=kwargs, stacklevel=3)

    def debug(self, message: str, **kwargs: Any) -> None:
        self._log(logging.DEBUG, message, **kwargs)

    def info(self, message: str, **kwargs: Any) -> None:
        self._log(logging.INFO, message, **kwargs)

    def warning(self, message: str, **kwargs: Any) -> None:
        self._log(logging.WARNING, message, **kwargs)

    def error(self, message: str, **kwargs: Any) -> None:
        self._log(logging.ERROR, message, **kwargs)

    def critical(self, message: str, **kwargs: Any) -> None:
        self._log(logging.CRITICAL, message, **kwargs)

    def exception(self, message: str, **kwargs: Any) -> None:
        self._logger.exception(message, extra=kwargs, stacklevel=2)
