"""
Stage 3.1.5 Operational Readiness Unit Tests
============================================
Verifies:
1. Structured JSON logging format and promotion of run_id, worker_id, fencing_token, failure_category.
2. Automatic redaction of secrets and sensitive candidate PII from logs.
3. /health (liveness) vs /ready (readiness) endpoint behavior, including 503 when tables are missing.
4. Synthetic demo payload isolation (DEMO-SYNTHETIC- prefixes).
"""

from __future__ import annotations

import json
import logging

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.logging_config import PMISJsonFormatter
from src.database.models import Base
from src.api.app import create_app
from src.api.config import APIConfig
from scripts.demo_end_to_end import build_synthetic_demo_payload


class TestStructuredLoggingAndRedaction:

    def test_json_formatter_promotes_structured_fields(self):
        formatter = PMISJsonFormatter()
        record = logging.LogRecord(
            name="pmis.workers.allocation_worker",
            level=logging.INFO,
            pathname=__file__,
            lineno=10,
            msg="Worker claimed allocation run",
            args=(),
            exc_info=None,
        )
        record.run_id = "run-123"
        record.worker_id = "worker-abc"
        record.fencing_token = 1042
        record.failure_category = "NONE"

        rendered = formatter.format(record)
        parsed = json.loads(rendered)
        assert parsed["message"] == "Worker claimed allocation run"
        assert parsed["run_id"] == "run-123"
        assert parsed["worker_id"] == "worker-abc"
        assert parsed["fencing_token"] == 1042
        assert parsed["failure_category"] == "NONE"

    def test_sensitive_secrets_and_pii_are_redacted(self):
        formatter = PMISJsonFormatter()
        record = logging.LogRecord(
            name="pmis.api.security",
            level=logging.WARNING,
            pathname=__file__,
            lineno=20,
            msg="Auth attempt",
            args=(),
            exc_info=None,
        )
        record.admin_api_key = "super-secret-key-should-never-appear"
        record.password = "db-pass-123"
        record.candidate_name = "Real Name"
        record.email = "user@example.com"
        record.database_url = "postgresql://user:secret@host:5432/db"
        record.fencing_token = 555  # fencing_token must NOT be redacted

        rendered = formatter.format(record)
        assert "super-secret-key-should-never-appear" not in rendered
        assert "db-pass-123" not in rendered
        assert "Real Name" not in rendered
        assert "user@example.com" not in rendered
        assert "postgresql://user:secret" not in rendered

        parsed = json.loads(rendered)
        assert parsed["admin_api_key"] == "[REDACTED]"
        assert parsed["password"] == "[REDACTED]"
        assert parsed["candidate_name"] == "[REDACTED]"
        assert parsed["email"] == "[REDACTED]"
        assert parsed["database_url"] == "[REDACTED]"
        assert parsed["fencing_token"] == 555

    def test_configure_logging_handles_swapped_and_closed_stdout(self, capsys):
        import io
        import sys
        from src.logging_config import configure_logging, get_logger

        old_stdout = sys.stdout
        temp_buf = io.StringIO()
        try:
            sys.stdout = temp_buf
            configure_logging(json_output=False)
            sys.stdout = old_stdout
            temp_buf.close()

            buf2 = io.StringIO()
            sys.stdout = buf2
            get_logger("pmis.workers.allocation_worker").info("stream switch ok", run_id="r-log")
            assert "stream switch ok" in buf2.getvalue()
        finally:
            sys.stdout = old_stdout
            configure_logging()
            capsys.readouterr()


class TestHealthAndReadinessProbes:

    def test_ready_returns_200_when_schema_present(self):
        engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(engine)
        Session = sessionmaker(bind=engine)

        app = create_app(
            api_config=APIConfig(database_url="sqlite:///:memory:"),
            session_factory=Session,
        )
        client = TestClient(app)

        h = client.get("/health")
        assert h.status_code == 200
        assert h.json()["status"] == "HEALTHY"
        assert h.json()["database_connected"] is True

        r = client.get("/ready")
        assert r.status_code == 200
        body = r.json()
        assert body["ready"] is True
        assert body["components"]["database"]["status"] == "UP"
        assert body["components"]["database"]["schema_ok"] is True
        assert body["components"]["outbox_queue"]["status"] == "UP"

        engine.dispose()

    def test_ready_returns_503_when_tables_missing(self):
        engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        # Intentionally do NOT call Base.metadata.create_all(engine)
        Session = sessionmaker(bind=engine)

        app = create_app(
            api_config=APIConfig(database_url="sqlite:///:memory:"),
            session_factory=Session,
        )
        client = TestClient(app)

        # /health still responds 200 (process alive & DB reachable)
        h = client.get("/health")
        assert h.status_code == 200

        # /ready must return 503 because required tables are missing
        r = client.get("/ready")
        assert r.status_code == 503
        body = r.json()
        assert body["ready"] is False
        assert body["components"]["database"]["schema_ok"] is False
        assert "allocation_runs" in body["components"]["database"]["missing_tables"]

        engine.dispose()


class TestSyntheticDemoIsolation:

    def test_demo_payload_uses_unmistakable_synthetic_prefixes(self):
        payload = build_synthetic_demo_payload()
        assert payload["scenario_id"].startswith("DEMO-SYNTHETIC-")
        for cand in payload["candidates"]:
            assert cand["candidate_id"].startswith("DEMO-SYNTHETIC-")
        for intern in payload["internships"]:
            assert intern["internship_id"].startswith("DEMO-SYNTHETIC-")
