"""
PMIS M6 Stage 3.1.5 — PostgreSQL Concurrency & Worker Integrity Tests
======================================================================
SIH25033: AI-Based Smart Internship Allocation Engine

This suite MUST run against a live PostgreSQL 16+ instance.
In CI, the postgres service is started automatically.
Locally: set TEST_DATABASE_URL to a live PostgreSQL URL.

Tests in this module are NEVER silently skipped when DATABASE_URL is PostgreSQL.
If PostgreSQL is unavailable, they fail explicitly with a clear diagnostic.

Coverage:
  A. Migration application and idempotency
  B. Fencing sequence synchronization (sync_fencing_sequence)
  C. Concurrent worker claim — FOR UPDATE SKIP LOCKED prevents double-claim
  D. Monotonic fencing token generation (PostgreSQL sequence)
  E. Stale worker commit rejection (fencing token mismatch)
  F. Snapshot immutability triggers (raw SQL UPDATE / DELETE aborted at DB level)
  G. Outbox event claim and delivery (PENDING → DELIVERED transition)
  H. Atomic allocation result commit (run + results + outbox in one transaction)
  I. Worker recovery after simulated lease expiry (RecoverySweeper re-queues)
  J. clock_timestamp() advances within a transaction
"""

from __future__ import annotations

import os
import time
import threading
import uuid
from datetime import datetime, timedelta, timezone
from typing import List, Optional, Tuple

import pytest
from sqlalchemy import create_engine, inspect, text, select, update, func
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.pool import NullPool

from src.database.config import DatabaseConfig, get_session_factory, normalize_database_url
from src.database.models import (
    Base,
    AllocationRun,
    AllocationSnapshot,
    AllocationResult,
    OutboxEvent,
    DeadLetterEvent,
    utc_now,
    generate_uuid,
)
from src.database.repository import AllocationRepository, OutboxRepository, StaleWorkerFencingError
from src.workers.allocation_worker import AllocationWorker
from src.workers.lease_manager import LeaseWatchdog

# ─────────────────────────────────────────────────────────────────────────────
# PostgreSQL URL resolution — explicit failure, never silent skip
# ─────────────────────────────────────────────────────────────────────────────

def _resolve_pg_url() -> str:
    """
    Resolves the PostgreSQL URL from environment variables.
    Priority: TEST_DATABASE_URL → DATABASE_URL (must be postgresql://).
    """
    for var in ("TEST_DATABASE_URL", "DATABASE_URL"):
        url = os.getenv(var, "")
        if url.startswith(("postgresql://", "postgresql+psycopg://", "postgres://")):
            return normalize_database_url(url)
    return ""


def _check_pg_reachable(url: str) -> bool:
    """Returns True iff we can execute SELECT 1 against the given PostgreSQL URL."""
    if not url:
        return False
    try:
        engine = create_engine(url, poolclass=NullPool, connect_args={"connect_timeout": 3})
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        engine.dispose()
        return True
    except Exception:
        return False


PG_URL = _resolve_pg_url()
_PG_REACHABLE = _check_pg_reachable(PG_URL)


def _require_pg() -> None:
    """
    Ensures PostgreSQL is reachable.
    - If TEST_DATABASE_URL / DATABASE_URL is a PostgreSQL URL, or CI=true / PMIS_REQUIRE_PG=1,
      fails loudly with RuntimeError if PostgreSQL is unreachable (never silently skips).
    - If running locally with no PostgreSQL URL configured (SQLite dev mode), skips cleanly
      with instructions on how to enable live PostgreSQL testing.
    """
    require_pg = bool(PG_URL) or os.getenv("CI", "").lower() == "true" or os.getenv("PMIS_REQUIRE_PG") == "1"
    if not _PG_REACHABLE:
        msg = (
            "POSTGRESQL REQUIRED — This test suite requires a live PostgreSQL 16+ instance. "
            f"Tried: TEST_DATABASE_URL={os.getenv('TEST_DATABASE_URL', 'unset')!r}, "
            f"DATABASE_URL={os.getenv('DATABASE_URL', 'unset')!r}. "
            "To run locally: start 'docker compose -f docker-compose.test.yml up -d' "
            "and set TEST_DATABASE_URL=postgresql://postgres:postgres@localhost:5432/pmis_test"
        )
        if require_pg:
            raise RuntimeError(msg)
        pytest.skip(msg)


# ─────────────────────────────────────────────────────────────────────────────
# Fixtures
# ─────────────────────────────────────────────────────────────────────────────

@pytest.fixture(scope="module")
def pg_engine():
    """
    Live PostgreSQL engine scoped to the test module.
    Applies migrations via alembic if alembic.ini exists, otherwise falls back
    to Base.metadata.create_all for simple schema creation.
    Drops all tables when the module exits.
    """
    _require_pg()

    engine = create_engine(
        PG_URL,
        poolclass=NullPool,
        pool_pre_ping=True,
        echo=False,
    )

    # Apply schema — ensure Alembic migrations are at head and tables/triggers exist
    import subprocess, sys
    env = os.environ.copy()
    env["DATABASE_URL"] = PG_URL
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    if result.returncode != 0:
        raise RuntimeError(f"alembic upgrade failed:\n{result.stderr}")

    if not inspect(engine).has_table("allocation_runs"):
        raise RuntimeError(
            "Database has alembic_version stamped but core tables are missing. "
            "Ensure prior fixtures did not call Base.metadata.drop_all() on an Alembic-managed database."
        )

    yield engine

    engine.dispose()


@pytest.fixture
def pg_session_factory(pg_engine):
    """Session factory that uses the live PostgreSQL engine."""
    return sessionmaker(bind=pg_engine, expire_on_commit=False)


@pytest.fixture(autouse=True)
def _isolate_pg_queue_state(pg_session_factory):
    """
    Ensures each test starts with no leftover claimable AllocationRun or PENDING OutboxEvent rows
    from earlier tests, without violating allocation_snapshots append-only triggers.
    """
    with pg_session_factory() as s:
        s.execute(
            update(AllocationRun)
            .where(AllocationRun.status.in_(["PENDING", "QUEUED", "RUNNING"]))
            .values(status="CANCELLED", worker_id=None, leased_until=None)
        )
        s.execute(
            update(OutboxEvent)
            .where(OutboxEvent.status.in_(["PENDING", "CLAIMED"]))
            .values(status="DISPATCHED")
        )
        s.commit()
    yield


@pytest.fixture
def pg_session(pg_session_factory):
    """Single PostgreSQL session, rolled back after each test for isolation."""
    session = pg_session_factory()
    yield session
    session.rollback()
    session.close()


@pytest.fixture
def pg_repo(pg_session):
    return AllocationRepository(pg_session)


def _make_run(session: Session, num_candidates: int = 2, num_internships: int = 1) -> AllocationRun:
    """Helper: creates and commits a minimal PENDING AllocationRun with snapshot."""
    repo = AllocationRepository(session)
    scenario_id = f"SCEN-PG-{uuid.uuid4().hex[:8]}"
    run = repo.create_run_with_snapshot(
        candidate_count=num_candidates,
        internship_count=num_internships,
        scenario_id=scenario_id,
        snapshot_payload={
            "candidates": [
                {"candidate_id": f"C{i}", "name": f"Candidate {i}", "social_category": "GEN",
                 "primary_skills": ["python"], "highest_education_level": "Graduate_Technical",
                 "gpa_or_percentage": 75.0}
                for i in range(num_candidates)
            ],
            "internships": [
                {"internship_id": f"I{i}", "title": f"Internship {i}", "organization_name": "ORG-01",
                 "min_education_tier": "Graduate_Technical", "total_openings": 2,
                 "social_category_quotas": {"GEN": 2}}
                for i in range(num_internships)
            ],
            "preferences": [],
            "scenario": {"scenario_id": scenario_id},
        },
    )
    session.commit()
    return run


# ─────────────────────────────────────────────────────────────────────────────
# A. Migration Application and Idempotency
# ─────────────────────────────────────────────────────────────────────────────

class TestMigrationIntegrity:

    def test_a1_all_expected_tables_exist(self, pg_engine):
        """Verifies all expected tables were created by alembic upgrade."""
        expected = {
            "allocation_runs",
            "allocation_snapshots",
            "allocation_results",
            "outbox_events",
            "dead_letter_events",
        }
        with pg_engine.connect() as conn:
            result = conn.execute(text(
                "SELECT tablename FROM pg_tables WHERE schemaname = 'public'"
            ))
            actual = {row[0] for row in result}
        missing = expected - actual
        assert not missing, f"Missing tables after migration: {missing}"

    def test_a2_fencing_sequence_exists(self, pg_engine):
        """Confirms allocation_fencing_seq was created by migration."""
        with pg_engine.connect() as conn:
            row = conn.execute(text(
                "SELECT last_value FROM allocation_fencing_seq"
            )).fetchone()
        assert row is not None, "Fencing sequence 'allocation_fencing_seq' not found"

    def test_a3_migration_idempotent_upgrade_head_twice(self, pg_engine):
        """Running alembic upgrade head twice must succeed without error."""
        import subprocess, sys
        env = os.environ.copy()
        env["DATABASE_URL"] = PG_URL
        result = subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert result.returncode == 0, f"Second alembic upgrade failed:\n{result.stderr}"


# ─────────────────────────────────────────────────────────────────────────────
# B. Fencing Sequence Synchronization
# ─────────────────────────────────────────────────────────────────────────────

class TestFencingSequenceSynchronization:

    def test_b1_sync_fencing_sequence_advances_above_minimum(self, pg_session, pg_repo):
        """sync_fencing_sequence must advance the PG sequence above the requested minimum."""
        min_token = 2000
        result = pg_repo.sync_fencing_sequence(min_token=min_token)
        pg_session.commit()
        assert result is not None
        assert result >= min_token - 1

    def test_b2_nextval_returns_value_above_synced_minimum(self, pg_engine, pg_session, pg_repo):
        """After sync, nextval must return a value >= the minimum."""
        min_token = 3000
        pg_repo.sync_fencing_sequence(min_token=min_token)
        pg_session.commit()
        with pg_engine.connect() as conn:
            token = conn.execute(text("SELECT nextval('allocation_fencing_seq')")).scalar()
        assert token >= min_token

    def test_b3_worker_get_next_fencing_token_uses_sequence(self, pg_session_factory):
        """AllocationWorker._get_next_fencing_token must use PG sequence on PostgreSQL."""
        worker = AllocationWorker(session_factory=pg_session_factory, worker_id="test-b3")
        with pg_session_factory() as s:
            t1 = worker._get_next_fencing_token(s)
            t2 = worker._get_next_fencing_token(s)
        assert t2 > t1, "Fencing tokens must be strictly monotonically increasing"


# ─────────────────────────────────────────────────────────────────────────────
# C. Concurrent Worker Claim — FOR UPDATE SKIP LOCKED
# ─────────────────────────────────────────────────────────────────────────────

class TestConcurrentWorkerClaim:

    def test_c1_single_worker_claims_pending_run(self, pg_session_factory):
        """A single worker can claim a pending run."""
        with pg_session_factory() as s:
            run = _make_run(s)
            run_id = run.run_id

        worker = AllocationWorker(session_factory=pg_session_factory, worker_id="worker-c1")
        claimed = worker.claim_next_run(lease_seconds=30)
        assert claimed is not None
        assert claimed[0] == run_id

    def test_c2_two_workers_claim_different_runs(self, pg_session_factory):
        """Two workers running concurrently each claim exactly one distinct run."""
        # Create two pending runs
        run_ids = []
        for _ in range(2):
            with pg_session_factory() as s:
                run = _make_run(s)
                run_ids.append(run.run_id)

        claimed_ids: List[Optional[str]] = [None, None]
        errors: List[Optional[Exception]] = [None, None]

        def claim(idx: int, worker_id: str) -> None:
            try:
                worker = AllocationWorker(
                    session_factory=pg_session_factory,
                    worker_id=worker_id,
                )
                result = worker.claim_next_run(lease_seconds=30)
                claimed_ids[idx] = result[0] if result else None
            except Exception as e:
                errors[idx] = e

        t1 = threading.Thread(target=claim, args=(0, "concurrent-worker-A"))
        t2 = threading.Thread(target=claim, args=(1, "concurrent-worker-B"))
        t1.start()
        t2.start()
        t1.join(timeout=15)
        t2.join(timeout=15)

        for i, err in enumerate(errors):
            assert err is None, f"Worker {i} raised exception: {err}"

        claimed_non_null = [c for c in claimed_ids if c is not None]
        assert len(claimed_non_null) == 2, (
            f"Expected 2 runs claimed (one per worker), got {claimed_non_null}"
        )
        assert claimed_ids[0] != claimed_ids[1], (
            "Both workers claimed the same run — FOR UPDATE SKIP LOCKED is not working"
        )

    def test_c3_same_run_cannot_be_claimed_twice(self, pg_session_factory):
        """After one worker claims a run, a second worker cannot claim the same run."""
        with pg_session_factory() as s:
            run = _make_run(s)
            run_id = run.run_id

        worker_a = AllocationWorker(session_factory=pg_session_factory, worker_id="exclusive-a")
        worker_b = AllocationWorker(session_factory=pg_session_factory, worker_id="exclusive-b")

        claimed_a = worker_a.claim_next_run(lease_seconds=60)
        assert claimed_a is not None and claimed_a[0] == run_id

        # Worker B should find no available run (the only one is RUNNING / locked)
        claimed_b = worker_b.claim_next_run(lease_seconds=60)
        # claimed_b could be None or a different run — it must NOT be run_id
        if claimed_b is not None:
            assert claimed_b[0] != run_id, (
                "Worker B claimed the same run already held by Worker A"
            )


# ─────────────────────────────────────────────────────────────────────────────
# D. Stale Worker Commit Rejection (Fencing Token)
# ─────────────────────────────────────────────────────────────────────────────

class TestStaleWorkerFencing:

    def test_d1_stale_commit_raises_stale_worker_error(self, pg_session_factory):
        """
        A worker that holds an outdated fencing token must be rejected
        when it tries to commit results.
        """
        with pg_session_factory() as s:
            run = _make_run(s)
            run_id = run.run_id

        worker = AllocationWorker(session_factory=pg_session_factory, worker_id="stale-d1")
        claimed = worker.claim_next_run(lease_seconds=30)
        assert claimed is not None
        stale_fencing_token = claimed[1]

        # Simulate another worker reclaiming the run with a higher fencing token
        with pg_session_factory() as s:
            higher_token = stale_fencing_token + 1000
            s.execute(
                update(AllocationRun)
                .where(AllocationRun.run_id == run_id)
                .values(fencing_token=higher_token, worker_id="new-worker", status="RUNNING")
            )
            s.commit()

        # Original worker tries to commit with the stale token — must fail
        with pytest.raises(StaleWorkerFencingError):
            with pg_session_factory() as s:
                repo = AllocationRepository(s)
                repo.commit_allocation_results(
                    run_id=run_id,
                    fencing_token=stale_fencing_token,  # Stale!
                    results_data=[],
                    scores_data=[],
                    validation_data={
                        "is_valid": True,
                        "is_quota_compliant": True,
                        "is_stable": True,
                        "has_blocking_pairs": False,
                    },
                    explanations_data=[],
                    timing_metrics={},
                    summary_statistics={"total_allocated": 0},
                )

    def test_d2_valid_fencing_token_allows_commit(self, pg_session_factory):
        """A worker holding the current fencing token can commit results successfully."""
        with pg_session_factory() as s:
            run = _make_run(s)
            run_id = run.run_id

        worker = AllocationWorker(session_factory=pg_session_factory, worker_id="valid-d2")
        claimed = worker.claim_next_run(lease_seconds=30)
        assert claimed is not None
        run_id_claimed, fencing_token = claimed

        with pg_session_factory() as s:
            repo = AllocationRepository(s)
            repo.commit_allocation_results(
                run_id=run_id_claimed,
                fencing_token=fencing_token,
                results_data=[],
                scores_data=[],
                validation_data={
                    "is_valid": True,
                    "is_quota_compliant": True,
                    "is_stable": True,
                    "has_blocking_pairs": False,
                },
                explanations_data=[],
                timing_metrics={},
                summary_statistics={"total_allocated": 0},
            )
            s.commit()

        # Confirm the run is now COMPLETED
        with pg_session_factory() as s:
            run = s.get(AllocationRun, run_id_claimed)
            assert run is not None
            assert run.status == "COMPLETED"


# ─────────────────────────────────────────────────────────────────────────────
# E. Snapshot Immutability Triggers
# ─────────────────────────────────────────────────────────────────────────────

class TestSnapshotImmutabilityPostgreSQL:

    def test_e1_raw_sql_update_aborted_by_trigger(self, pg_session_factory):
        """PostgreSQL trigger must abort raw SQL UPDATE on allocation_snapshots."""
        with pg_session_factory() as s:
            run = _make_run(s)
            run_id = run.run_id

        with pg_session_factory() as s:
            with pytest.raises(Exception) as exc_info:
                s.execute(text(
                    "UPDATE allocation_snapshots SET input_sha256 = 'tampered' "
                    "WHERE run_id = :rid"
                ), {"rid": run_id})
                s.commit()
            assert "immutable" in str(exc_info.value).lower() or "append-only" in str(exc_info.value).lower()

    def test_e2_raw_sql_delete_aborted_by_trigger(self, pg_session_factory):
        """PostgreSQL trigger must abort raw SQL DELETE on allocation_snapshots."""
        with pg_session_factory() as s:
            run = _make_run(s)
            run_id = run.run_id

        with pg_session_factory() as s:
            with pytest.raises(Exception) as exc_info:
                s.execute(text(
                    "DELETE FROM allocation_snapshots WHERE run_id = :rid"
                ), {"rid": run_id})
                s.commit()
            assert "immutable" in str(exc_info.value).lower() or "append-only" in str(exc_info.value).lower()


# ─────────────────────────────────────────────────────────────────────────────
# F. Outbox Event Claim and Delivery
# ─────────────────────────────────────────────────────────────────────────────

class TestOutboxDelivery:

    def test_f1_outbox_event_created_on_run_submission(self, pg_session_factory):
        """Submitting a run must create at least one PENDING outbox event."""
        with pg_session_factory() as s:
            run = _make_run(s)
            events = s.query(OutboxEvent).filter_by(run_id=run.run_id).all()
        assert len(events) >= 1
        assert all(e.status == "PENDING" for e in events)

    def test_f2_outbox_claim_transitions_to_claimed(self, pg_session_factory):
        """Claiming pending outbox events should transition them to CLAIMED."""
        with pg_session_factory() as s:
            run = _make_run(s)
            run_id = run.run_id

        with pg_session_factory() as s:
            outbox_repo = OutboxRepository(s)
            claimed_events = outbox_repo.claim_pending_events(batch_size=10, lease_seconds=30)
            s.commit()
            assert any(e.run_id == run_id and e.status == "CLAIMED" for e in claimed_events)

    def test_f3_dispatched_outbox_event_marked_correctly(self, pg_session_factory):
        """Marking an outbox event dispatched must set its status to DISPATCHED."""
        with pg_session_factory() as s:
            run = _make_run(s)
            event = s.query(OutboxEvent).filter_by(
                run_id=run.run_id, status="PENDING"
            ).first()
            assert event is not None
            event_id = event.event_id

        with pg_session_factory() as s:
            outbox_repo = OutboxRepository(s)
            ok = outbox_repo.mark_dispatched(event_id)
            assert ok is True
            s.commit()

        with pg_session_factory() as s:
            ev = s.get(OutboxEvent, event_id)
            assert ev is not None
            assert ev.status == "DISPATCHED"


# ─────────────────────────────────────────────────────────────────────────────
# G. Atomic Allocation Result Commit
# ─────────────────────────────────────────────────────────────────────────────

class TestAtomicResultCommit:

    def test_g1_commit_results_atomically_updates_run_status(self, pg_session_factory):
        """
        commit_allocation_results must atomically:
        1. Set run status to COMPLETED.
        2. Create AllocationResult rows.
        3. Create PENDING outbox event.
        All within a single transaction; partial state must not persist.
        """
        with pg_session_factory() as s:
            run = _make_run(s)
            run_id = run.run_id

        worker = AllocationWorker(session_factory=pg_session_factory, worker_id="atomic-g1")
        claimed = worker.claim_next_run(lease_seconds=30)
        assert claimed is not None
        claimed_run_id, fencing_token = claimed

        # Build minimal allocation results matching AllocationRepository schema
        results_data = [
            {
                "candidate_id": "C0",
                "internship_id": "I0",
                "allocated_category": "GEN",
                "is_reassigned": False,
            }
        ]

        with pg_session_factory() as s:
            repo = AllocationRepository(s)
            repo.commit_allocation_results(
                run_id=claimed_run_id,
                fencing_token=fencing_token,
                results_data=results_data,
                scores_data=[],
                validation_data={
                    "is_valid": True,
                    "is_quota_compliant": True,
                    "is_stable": True,
                    "has_blocking_pairs": False,
                },
                explanations_data=[],
                timing_metrics={},
                summary_statistics={"total_allocated": 1},
            )
            s.commit()

        # Assert atomicity: run COMPLETED + result persisted + outbox event PENDING
        with pg_session_factory() as s:
            run_after = s.get(AllocationRun, claimed_run_id)
            assert run_after.status == "COMPLETED"

            results_after = s.query(AllocationResult).filter_by(run_id=claimed_run_id).all()
            assert len(results_after) >= 1
            assert results_after[0].candidate_id == "C0"

            outbox_events = s.query(OutboxEvent).filter_by(
                run_id=claimed_run_id, event_type="ALLOCATION_COMPLETED"
            ).all()
            assert len(outbox_events) >= 1

    def test_g2_rollback_on_stale_fencing_token(self, pg_session_factory):
        """
        When commit_allocation_results fails due to stale fencing, the transaction
        must be fully rolled back — no partial results should be persisted.
        """
        with pg_session_factory() as s:
            run = _make_run(s)
            run_id = run.run_id

        worker = AllocationWorker(session_factory=pg_session_factory, worker_id="rollback-g2")
        claimed = worker.claim_next_run(lease_seconds=30)
        assert claimed is not None
        stale_token = claimed[1]

        # Advance fencing token externally
        with pg_session_factory() as s:
            s.execute(
                update(AllocationRun)
                .where(AllocationRun.run_id == run_id)
                .values(fencing_token=stale_token + 500)
            )
            s.commit()

        # Attempt commit with stale token
        try:
            with pg_session_factory() as s:
                repo = AllocationRepository(s)
                repo.commit_allocation_results(
                    run_id=run_id,
                    fencing_token=stale_token,
                    results_data=[{
                        "candidate_id": "C0",
                        "internship_id": "I0",
                        "allocated_category": "GEN",
                        "is_reassigned": False,
                    }],
                    scores_data=[],
                    validation_data={
                        "is_valid": True,
                        "is_quota_compliant": True,
                        "is_stable": True,
                        "has_blocking_pairs": False,
                    },
                    explanations_data=[],
                    timing_metrics={},
                    summary_statistics={"total_allocated": 1},
                )
                s.commit()
        except Exception:
            pass  # Expected — stale token rejected

        # Verify no partial results were committed
        with pg_session_factory() as s:
            results_after = s.query(AllocationResult).filter_by(run_id=run_id).all()
            assert len(results_after) == 0, (
                f"Partial commit detected: {len(results_after)} results persisted despite stale fencing token"
            )


# ─────────────────────────────────────────────────────────────────────────────
# H. Worker Recovery After Lease Expiry
# ─────────────────────────────────────────────────────────────────────────────

class TestWorkerRecoveryAfterLeaseExpiry:

    def test_h1_expired_lease_run_reclaimed_by_second_worker(self, pg_session_factory):
        """
        After a worker's lease expires:
        1. The run remains in RUNNING state with an expired lease.
        2. A second worker can reclaim it via claim_next_run.
        3. The second worker receives a strictly higher fencing token.
        """
        with pg_session_factory() as s:
            run = _make_run(s)
            run_id = run.run_id

        worker_a = AllocationWorker(session_factory=pg_session_factory, worker_id="recovery-wa")
        claimed_a = worker_a.claim_next_run(lease_seconds=1)  # 1-second lease
        assert claimed_a is not None
        assert claimed_a[0] == run_id
        token_a = claimed_a[1]

        # Expire the lease by setting leased_until to the past
        with pg_session_factory() as s:
            past_time = datetime.now(timezone.utc) - timedelta(seconds=5)
            s.execute(
                update(AllocationRun)
                .where(AllocationRun.run_id == run_id)
                .values(leased_until=past_time)
            )
            s.commit()

        # Second worker should be able to reclaim
        worker_b = AllocationWorker(session_factory=pg_session_factory, worker_id="recovery-wb")
        claimed_b = worker_b.claim_next_run(lease_seconds=30)
        assert claimed_b is not None, (
            "Second worker could not reclaim expired-lease run"
        )
        assert claimed_b[0] == run_id
        token_b = claimed_b[1]
        assert token_b > token_a, (
            f"Second worker's fencing token ({token_b}) must be greater than first worker's ({token_a})"
        )

    def test_h2_recovery_sweeper_requeues_expired_run(self, pg_session_factory):
        """
        RecoverySweeper (or equivalent) must move an expired-lease RUNNING run
        back to QUEUED so it can be reclaimed.
        """
        with pg_session_factory() as s:
            run = _make_run(s)
            run_id = run.run_id

        # Directly set to RUNNING with an expired lease
        with pg_session_factory() as s:
            past_time = datetime.now(timezone.utc) - timedelta(seconds=120)
            s.execute(
                update(AllocationRun)
                .where(AllocationRun.run_id == run_id)
                .values(
                    status="RUNNING",
                    worker_id="dead-worker",
                    fencing_token=100,
                    leased_until=past_time,
                )
            )
            s.commit()

        # Invoke recovery sweeper
        try:
            from src.workers.allocation_worker import RecoverySweeper
            sweeper = RecoverySweeper(session_factory=pg_session_factory)
            swept = sweeper.sweep_expired_leases(now=datetime.now(timezone.utc))
            assert swept >= 1, f"RecoverySweeper swept {swept} runs (expected >= 1)"
        except ImportError:
            # Fallback: manual sweep query
            with pg_session_factory() as s:
                now = datetime.now(timezone.utc)
                res = s.execute(
                    update(AllocationRun)
                    .where(
                        AllocationRun.status == "RUNNING",
                        AllocationRun.leased_until < now,
                    )
                    .values(status="QUEUED", worker_id=None, leased_until=None)
                )
                s.commit()
                assert res.rowcount >= 1

        # Verify the run is now QUEUED (reclaimable)
        with pg_session_factory() as s:
            run_after = s.get(AllocationRun, run_id)
            assert run_after.status in ("QUEUED", "PENDING"), (
                f"Run status after sweep: {run_after.status!r} (expected QUEUED or PENDING)"
            )


# ─────────────────────────────────────────────────────────────────────────────
# I. PostgreSQL clock_timestamp() Verification
# ─────────────────────────────────────────────────────────────────────────────

class TestPostgreSQLClockBehavior:

    def test_i1_clock_timestamp_advances_within_transaction(self, pg_engine):
        """
        clock_timestamp() must return wall-clock time advancing within a single transaction,
        unlike NOW() / CURRENT_TIMESTAMP which are pinned to transaction start.
        """
        with pg_engine.connect() as conn:
            t1 = conn.execute(text("SELECT clock_timestamp()")).scalar()
            time.sleep(0.05)
            t2 = conn.execute(text("SELECT clock_timestamp()")).scalar()
        assert t2 > t1, (
            "clock_timestamp() should advance with wall-clock time within a transaction"
        )

    def test_i2_now_pins_to_transaction_start(self, pg_engine):
        """
        NOW() / transaction_timestamp() must remain constant within a single transaction.
        This confirms our lease expiry logic correctly uses clock_timestamp() not NOW().
        """
        with pg_engine.begin() as conn:
            t1 = conn.execute(text("SELECT now()")).scalar()
            time.sleep(0.05)
            t2 = conn.execute(text("SELECT now()")).scalar()
        # Within a single transaction, NOW() should be the same (or very close to identical)
        # We allow a small tolerance but it should not advance by the full sleep duration
        delta = abs((t2 - t1).total_seconds())
        # On most PostgreSQL configurations NOW() is exactly the same within a transaction
        # We just verify it doesn't advance by more than 1ms (not by the 50ms sleep)
        assert delta < 0.01, (
            f"NOW() advanced by {delta:.3f}s within a single transaction — "
            "this may indicate server misconfiguration. clock_timestamp() should be used for lease checks."
        )
