"""
Live PostgreSQL Production Integration Test Suite
==================================================
SIH25033: AI-Based Smart Allocation Engine for PM Internship Scheme

This test suite executes against an active PostgreSQL 16+ instance.
To run:
    docker run -d --name pmis-pg -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=pmis_test -p 5432:5432 postgres:16-alpine
    set TEST_DATABASE_URL=postgresql://postgres:postgres@localhost:5432/pmis_test
    pytest tests/integration/test_postgresql_production_integration.py -v

If a live PostgreSQL instance is not reachable, this suite skips cleanly with an honest report.
"""

from __future__ import annotations
import os
import socket
import pytest
from sqlalchemy import create_engine, inspect, select, text, update
from sqlalchemy.orm import sessionmaker

from src.database.config import DatabaseConfig, get_session_factory
from src.database.models import Base, AllocationRun, AllocationSnapshot
from src.database.repository import AllocationRepository
from src.workers.allocation_worker import AllocationWorker
from src.workers.lease_manager import LeaseWatchdog


def check_postgres_connection(db_url: str) -> bool:
    """Attempts a lightweight TCP and SQL ping against the target PostgreSQL URL."""
    try:
        engine = create_engine(db_url, connect_args={"connect_timeout": 2})
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        engine.dispose()
        return True
    except Exception:
        return False


DEFAULT_PG_URL = os.getenv("TEST_DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/pmis_test")


@pytest.fixture(scope="module")
def pg_live_engine():
    """Provides a PostgreSQL engine if live instance is reachable; fails loudly in CI/PG mode."""
    if not check_postgres_connection(DEFAULT_PG_URL):
        msg = (
            f"Live PostgreSQL instance unavailable at '{DEFAULT_PG_URL}'. "
            "PostgreSQL runtime concurrency and trigger tests require a live PG instance. "
            "Run 'docker run -d -p 5432:5432 -e POSTGRES_PASSWORD=postgres postgres:16-alpine' to enable."
        )
        if os.getenv("CI", "").lower() == "true" or os.getenv("PMIS_REQUIRE_PG") == "1":
            raise RuntimeError(f"POSTGRESQL REQUIRED: {msg}")
        pytest.skip(msg)

    engine = create_engine(DEFAULT_PG_URL, pool_pre_ping=True)
    had_schema = inspect(engine).has_table("allocation_runs")
    if not had_schema:
        Base.metadata.create_all(engine)
    yield engine
    if not had_schema:
        Base.metadata.drop_all(engine)
    engine.dispose()


class TestPostgreSQLLiveConcurrencyAndGuards:
    """Live PostgreSQL validation tests (only executed when PostgreSQL is active)."""

    def test_live_sequence_synchronization(self, pg_live_engine):
        Session = sessionmaker(bind=pg_live_engine)
        with Session() as session:
            repo = AllocationRepository(session)
            synced = repo.sync_fencing_sequence(min_token=1000)
            assert synced is not None
            assert synced >= 999

            worker = AllocationWorker(session_factory=Session)
            token = worker._get_next_fencing_token(session)
            assert token >= 1000

    def test_live_skip_locked_claiming(self, pg_live_engine):
        Session = sessionmaker(bind=pg_live_engine)
        with Session() as session:
            session.execute(
                update(AllocationRun)
                .where(AllocationRun.status.in_(["PENDING", "QUEUED"]))
                .values(status="CANCELLED")
            )
            repo = AllocationRepository(session)
            run = repo.create_run_with_snapshot(1, 1, "S-PG", {"key": "val"})
            session.commit()

            worker = AllocationWorker(session_factory=Session, worker_id="pg-worker-1")
            claimed = worker.claim_next_run(lease_seconds=30)
            assert claimed is not None
            assert claimed[0] == run.run_id

    def test_live_clock_timestamp_evaluates_wall_clock(self, pg_live_engine):
        with pg_live_engine.connect() as conn:
            t1 = conn.execute(text("SELECT clock_timestamp()")).scalar()
            import time
            time.sleep(0.01)
            t2 = conn.execute(text("SELECT clock_timestamp()")).scalar()
            assert t2 > t1
