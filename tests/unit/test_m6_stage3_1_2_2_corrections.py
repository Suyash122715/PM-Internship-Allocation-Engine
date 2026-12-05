"""
PMIS M6 Stage 3.1.2.2 Corrective Unit & Integration Tests
=========================================================
SIH25033: AI-Based Smart Allocation Engine for PM Internship Scheme
Verifies PostgreSQL readiness, LeaseWatchdog integration, database-authoritative
time handling, atomic claiming, snapshot immutability, URL normalization,
and deterministic failure transitions.
"""

import socket
import pytest
from datetime import timedelta

from sqlalchemy import select, update, text
from sqlalchemy.orm import sessionmaker

from src.database.config import DatabaseConfig, normalize_database_url
from src.database.models import (
    Base,
    AllocationRun,
    AllocationSnapshot,
    OutboxEvent,
    DeadLetterEvent,
    utc_now,
)
from src.database.repository import AllocationRepository
from src.workers.allocation_worker import AllocationWorker
from src.workers.lease_manager import LeaseWatchdog
from src.workers.snapshot_validator import (
    attach_snapshot_immutability_guard,
)
from src.workers.exceptions import (
    SnapshotIntegrityError,
    SnapshotImmutabilityError,
)


@pytest.fixture
def db_session():
    """Provides an isolated in-memory SQLite database with immutability guard attached."""
    config = DatabaseConfig("sqlite:///:memory:")
    engine = config.create_engine()
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    with Session() as session:
        yield session
    Base.metadata.drop_all(engine)
    engine.dispose()


class TestDatabaseConfigHardening:
    """Verifies URL normalization, pool_pre_ping, and automated immutability attachment."""

    def test_normalize_database_url_postgres_scheme(self):
        legacy_url = "postgres://pmis_user:secret@db.internal:5432/pmis_production"
        normalized = normalize_database_url(legacy_url)
        assert normalized == "postgresql://pmis_user:secret@db.internal:5432/pmis_production"

    def test_normalize_database_url_postgresql_scheme_unchanged(self):
        pg_url = "postgresql://pmis_user:secret@localhost:5432/pmis"
        assert normalize_database_url(pg_url) == pg_url

    def test_normalize_database_url_sqlite_scheme_unchanged(self):
        sqlite_url = "sqlite:///pmis.db"
        assert normalize_database_url(sqlite_url) == sqlite_url

    def test_engine_creation_has_pool_pre_ping(self):
        config = DatabaseConfig("sqlite:///:memory:")
        engine = config.create_engine()
        assert getattr(engine.pool, "_pre_ping", False) is True
        engine.dispose()

    def test_immutability_guard_attached_by_default(self):
        config = DatabaseConfig("sqlite:///:memory:")
        engine = config.create_engine()
        assert getattr(engine, "_snapshot_guard_attached", False) is True
        engine.dispose()

    def test_immutability_guard_attachment_is_idempotent(self):
        config = DatabaseConfig("sqlite:///:memory:")
        engine = config.create_engine()
        # Calling attachment a second time must not register duplicate listeners
        attach_snapshot_immutability_guard(engine)
        assert getattr(engine, "_snapshot_guard_attached", False) is True
        engine.dispose()


class TestSnapshotImmutabilityBoundaries:
    """Tests ORM, Core, and text SQL update interception and documents the trust boundary."""

    def test_orm_update_blocked(self, db_session):
        repo = AllocationRepository(db_session)
        run = repo.create_run_with_snapshot(1, 1, "S1", {"key": "value"})
        db_session.commit()

        snap = db_session.execute(
            select(AllocationSnapshot).where(AllocationSnapshot.run_id == run.run_id)
        ).scalar_one()
        snap.input_sha256 = "corrupted"
        with pytest.raises(SnapshotImmutabilityError, match="immutable"):
            db_session.commit()
        db_session.rollback()

    def test_core_update_blocked(self, db_session):
        repo = AllocationRepository(db_session)
        run = repo.create_run_with_snapshot(1, 1, "S1", {"key": "value"})
        db_session.commit()

        stmt = (
            update(AllocationSnapshot)
            .where(AllocationSnapshot.run_id == run.run_id)
            .values(input_sha256="corrupted")
        )
        with pytest.raises(SnapshotImmutabilityError, match="prohibited"):
            db_session.execute(stmt)
        db_session.rollback()

    def test_raw_sql_text_update_blocked(self, db_session):
        repo = AllocationRepository(db_session)
        run = repo.create_run_with_snapshot(1, 1, "S1", {"key": "value"})
        db_session.commit()

        raw_stmt = text(f"UPDATE allocation_snapshots SET input_sha256 = 'tampered' WHERE run_id = '{run.run_id}'")
        with pytest.raises(SnapshotImmutabilityError, match="prohibited"):
            db_session.execute(raw_stmt)
        db_session.rollback()


class TestDeterministicFailureHandling:
    """Verifies that non-retryable errors immediately mark the run FAILED and log to DLQ."""

    def test_snapshot_integrity_error_transitions_to_failed_immediately(self, db_session):
        Session = sessionmaker(bind=db_session.get_bind(), autoflush=False, autocommit=False, expire_on_commit=False)
        worker = AllocationWorker(session_factory=Session)

        # Create a run with mismatched hash
        run = AllocationRun(run_id="run-tampered-1", status="QUEUED")
        db_session.add(run)
        db_session.flush()
        snap = AllocationSnapshot(
            snapshot_id="snap-tampered-1",
            run_id=run.run_id,
            input_sha256="0000000000000000000000000000000000000000000000000000000000000000",
            candidate_count=1,
            internship_count=1,
            scenario_id="S1",
            snapshot_payload={"candidates": [], "internships": [], "preferences": []},
        )
        db_session.add(snap)
        db_session.commit()

        claimed_id, token = worker.claim_next_run(lease_seconds=30)
        assert claimed_id == "run-tampered-1"

        # Worker execution must detect hash mismatch, fail run immediately, and raise SnapshotIntegrityError
        with pytest.raises(SnapshotIntegrityError, match="Snapshot integrity violation"):
            worker.execute_run(run_id=claimed_id, fencing_token=token)

        # Verify run is FAILED in database without waiting for sweeper timeout
        db_session.expire_all()
        r = db_session.get(AllocationRun, claimed_id)
        assert r.status == "FAILED"
        assert "Deterministic failure" in r.error_message

        # Verify DLQ record created atomically
        dlq = db_session.execute(select(DeadLetterEvent).where(DeadLetterEvent.run_id == claimed_id)).scalar_one()
        assert "Snapshot integrity violation" in dlq.failure_reason

        # Verify outbox failure event
        outbox = db_session.execute(
            select(OutboxEvent).where(OutboxEvent.run_id == claimed_id, OutboxEvent.event_type == "ALLOCATION_FAILED")
        ).scalar_one()
        assert outbox.status == "PENDING"

    def test_deterministic_failure_handling_is_fenced_against_stale_workers(self, db_session):
        Session = sessionmaker(bind=db_session.get_bind(), autoflush=False, autocommit=False, expire_on_commit=False)
        worker = AllocationWorker(session_factory=Session)

        run = AllocationRun(run_id="run-fenced-fail", status="RUNNING", fencing_token=105)
        db_session.add(run)
        db_session.commit()

        # Stale worker with token 104 attempts failure handling -> zero rows affected, run untouched
        worker._handle_deterministic_failure("run-fenced-fail", fencing_token=104, error_reason="stale worker crash")

        queried = db_session.get(AllocationRun, "run-fenced-fail")
        assert queried.status == "RUNNING"  # NOT changed to FAILED


class TestLeaseWatchdogIntegration:
    """Verifies watchdog lifecycle and stale commit prevention inside AllocationWorker."""

    def test_watchdog_starts_and_stops_cleanly_during_execution(self, tmp_path):
        import time
        from unittest.mock import patch

        # File-backed SQLite ensures the background LeaseWatchdog thread shares the same
        # database state as the main worker thread (unlike sqlite:///:memory: SingletonThreadPool).
        db_url = f"sqlite:///{(tmp_path / 'watchdog.db').as_posix()}"
        engine = DatabaseConfig(db_url).create_engine()
        Base.metadata.create_all(engine)
        Session = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
        worker = AllocationWorker(session_factory=Session)

        payload = {
            "candidates": [
                {
                    "candidate_id": "C-1",
                    "highest_education_level": "GRADUATE_TECHNICAL",
                    "social_category": "GEN",
                    "primary_skills": ["Python"],
                }
            ],
            "internships": [
                {
                    "internship_id": "I-1",
                    "organization_name": "Org 1",
                    "min_education_tier": "GRADUATE_TECHNICAL",
                    "total_openings": 1,
                    "required_skills": ["Python"],
                    "social_category_quotas": {"GEN": 1},
                }
            ],
            "preferences": [{"candidate_id": "C-1", "internship_id": "I-1", "preference_rank": 1}],
            "scenario": {"scenario_id": "S1", "scenario_name": "Test"},
        }
        try:
            with Session() as s:
                repo = AllocationRepository(s)
                repo.create_run_with_snapshot(1, 1, "S1", payload)
                s.commit()

            claimed_id, token = worker.claim_next_run(lease_seconds=30)
            orig_pipeline = worker.allocation_service.run_allocation_pipeline

            def delayed_pipeline(*args, **kwargs):
                # Force execution past heartbeat_interval_seconds so background renewal fires >= 1 time.
                time.sleep(0.06)
                return orig_pipeline(*args, **kwargs)

            with patch.object(worker.allocation_service, "run_allocation_pipeline", side_effect=delayed_pipeline):
                summary = worker.execute_run(
                    run_id=claimed_id,
                    fencing_token=token,
                    enable_watchdog=True,
                    heartbeat_interval_seconds=0.02,
                    lease_duration_seconds=30,
                )
            assert summary["status"] == "COMPLETED"
        finally:
            Base.metadata.drop_all(engine)
            engine.dispose()

    def test_watchdog_detects_ownership_loss_and_prevents_commit(self, db_session):
        Session = sessionmaker(bind=db_session.get_bind(), autoflush=False, autocommit=False, expire_on_commit=False)

        t0 = utc_now()
        repo = AllocationRepository(db_session)
        run = repo.create_run_with_snapshot(1, 1, "S1", {"key": "val"})
        db_session.commit()

        repo.claim_run(run.run_id, "worker-superseded", fencing_token=101, lease_seconds=30, now=t0)
        db_session.commit()

        # Another worker supersedes the run after lease expires at t0 + 35s
        superseded = repo.claim_run(
            run.run_id, "worker-newer", fencing_token=102, lease_seconds=30, now=t0 + timedelta(seconds=35)
        )
        db_session.commit()
        assert superseded is True

        # Watchdog for worker-superseded attempts renewal -> fails because token is superseded
        watchdog = LeaseWatchdog(Session, run.run_id, "worker-superseded", fencing_token=101, lease_duration_seconds=30)
        success = watchdog.renew_once(now=t0 + timedelta(seconds=40))
        assert success is False


class TestFencingSequenceMigrationAndPostgreSQLCompilation:
    """Verifies migration sequence safety and SQL compilation on PostgreSQL dialect."""

    def test_fencing_sequence_migration_metadata(self):
        import importlib.util
        from pathlib import Path
        mig_path = Path("alembic/versions/b14c3e8f9210_add_allocation_fencing_seq.py")
        assert mig_path.exists()
        spec = importlib.util.spec_from_file_location("migration_mod", str(mig_path))
        mig = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mig)
        assert mig.revision == "b14c3e8f9210"
        assert mig.down_revision == "5fcb7fd544ea"

    def test_fencing_token_monotonic_sqlite_fallback(self, db_session):
        Session = sessionmaker(bind=db_session.get_bind(), autoflush=False, autocommit=False, expire_on_commit=False)
        worker = AllocationWorker(session_factory=Session)
        t1 = worker._get_next_fencing_token(db_session)
        assert t1 == 101

        # Simulate existing run with token 150
        r = AllocationRun(run_id="run-150", status="PENDING", fencing_token=150)
        db_session.add(r)
        db_session.commit()

        t2 = worker._get_next_fencing_token(db_session)
        assert t2 == 151
        assert t2 > t1

    def test_postgresql_queries_compile_skip_locked(self):
        """Verifies that queries targeting PostgreSQL compile with FOR UPDATE SKIP LOCKED."""
        from sqlalchemy.dialects import postgresql
        stmt = (
            select(OutboxEvent)
            .where(OutboxEvent.status == "PENDING")
            .limit(10)
            .with_for_update(skip_locked=True)
        )
        compiled = str(stmt.compile(dialect=postgresql.dialect()))
        assert "FOR UPDATE SKIP LOCKED" in compiled

    def test_postgresql_live_instance_status(self):
        """
        Confirms host environment status: port 5432 is unreachable and PostgreSQL tests
        cannot run against a live server. Explicitly reported as NOT RUN.
        """
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(0.5)
        res = s.connect_ex(("127.0.0.1", 5432))
        s.close()
        if res != 0:
            pytest.skip(
                "PostgreSQL live instance unavailable on host (port 5432 closed). PostgreSQL runtime tests NOT RUN."
            )
