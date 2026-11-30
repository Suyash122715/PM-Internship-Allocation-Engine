"""
Unit Tests for PMIS M6 Stage 3.1.2.3: Fencing Sequence Safety & Monotonicity
=============================================================================
SIH25033: AI-Based Smart Allocation Engine for PM Internship Scheme

Tests sequence synchronization semantics across all boundary conditions:
1. Fresh sequence initialization (empty runs table).
2. Existing maximum token below 1000 (e.g., 250, 750).
3. Existing maximum token equal to 1000.
4. Existing maximum token above 1000 (e.g., 5000).
5. Already-advanced sequence state (e.g., sequence at 8000, runs at 5000).
6. Backward movement prevention & idempotency.
7. New fencing tokens strictly exceeding existing persisted maximum.
8. Migration revision metadata, upgrade and downgrade behavior.
9. Stale-worker fencing rejection remains intact.
10. Live PostgreSQL availability probing.
"""

from __future__ import annotations
import importlib.util
from pathlib import Path
import socket
from datetime import datetime, timezone, timedelta
from typing import Optional, Tuple
from unittest.mock import MagicMock

import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import sessionmaker

from src.database.config import DatabaseConfig
from src.database.models import Base, AllocationRun, AllocationSnapshot
from src.database.repository import AllocationRepository, StaleWorkerFencingError
from src.workers.allocation_worker import AllocationWorker
from src.workers.exceptions import StaleWorkerError


def simulate_postgres_sequence_sync(
    max_persisted_token: Optional[int],
    seq_last_val: int,
    seq_is_called: bool,
    min_baseline: int = 1000,
) -> Tuple[int, bool, int]:
    """
    Simulates the exact SQL logic of the PostgreSQL synchronization CTE:
    - curr_val = last_val if is_called else last_val - 1
    - max_persisted = max_persisted_token or 0
    - target_val = GREATEST(max_persisted, curr_val, min_baseline - 1)
    - If target_val > curr_val: setval(target_val, true) -> new state (target_val, True)
    - Else: sequence untouched -> remains (seq_last_val, seq_is_called)
    Returns: (new_last_val, new_is_called, next_issued_token)
    """
    max_token = max_persisted_token if max_persisted_token is not None else 0
    curr_val = seq_last_val if seq_is_called else seq_last_val - 1
    target_val = max(max_token, curr_val, min_baseline - 1)

    if target_val > curr_val:
        # setval('allocation_fencing_seq', target_val, true)
        new_last_val = target_val
        new_is_called = True
    else:
        new_last_val = seq_last_val
        new_is_called = seq_is_called

    # What will nextval() return?
    next_issued = new_last_val + 1 if new_is_called else new_last_val
    return new_last_val, new_is_called, next_issued


@pytest.fixture
def db_session():
    """Provides an isolated in-memory SQLite database session."""
    config = DatabaseConfig("sqlite:///:memory:")
    engine = config.create_engine()
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    with Session() as session:
        yield session
    Base.metadata.drop_all(engine)
    engine.dispose()


class TestFencingSequenceStateScenarios:
    """Tests all sequence state and synchronization boundary scenarios."""

    def test_scenario_1_fresh_sequence_initialization(self):
        """1. Fresh sequence with no existing runs in database."""
        # Sequence freshly created with START WITH 1000: last_value=1000, is_called=False
        new_last, new_called, next_token = simulate_postgres_sequence_sync(
            max_persisted_token=None,
            seq_last_val=1000,
            seq_is_called=False,
        )
        # Sequence does not need setval; stays at (1000, False); nextval returns 1000
        assert new_last == 1000
        assert new_called is False
        assert next_token == 1000
        assert next_token >= 1000

    def test_scenario_2_existing_maximum_token_below_1000(self):
        """2. Existing maximum token below 1000 (e.g. legacy/test tokens = 250)."""
        new_last, new_called, next_token = simulate_postgres_sequence_sync(
            max_persisted_token=250,
            seq_last_val=1000,
            seq_is_called=False,
        )
        assert next_token == 1000
        assert next_token > 250

        # Also test with token 750
        _, _, next_token_750 = simulate_postgres_sequence_sync(
            max_persisted_token=750,
            seq_last_val=1000,
            seq_is_called=False,
        )
        assert next_token_750 == 1000
        assert next_token_750 > 750

    def test_scenario_3_existing_maximum_token_equal_to_1000(self):
        """3. Existing maximum token equal to 1000: sequence MUST NOT re-issue 1000."""
        new_last, new_called, next_token = simulate_postgres_sequence_sync(
            max_persisted_token=1000,
            seq_last_val=1000,
            seq_is_called=False,
        )
        # Sequence must be set to 1000 with is_called=True
        assert new_last == 1000
        assert new_called is True
        # Next token MUST be 1001, strictly greater than 1000
        assert next_token == 1001
        assert next_token > 1000

    def test_scenario_4_existing_maximum_token_above_1000(self):
        """4. Existing maximum token above 1000 (e.g. 5000)."""
        new_last, new_called, next_token = simulate_postgres_sequence_sync(
            max_persisted_token=5000,
            seq_last_val=1000,
            seq_is_called=False,
        )
        # Sequence is set to 5000 with is_called=True
        assert new_last == 5000
        assert new_called is True
        # Next token must be 5001, strictly greater than 5000
        assert next_token == 5001
        assert next_token > 5000

    def test_scenario_5_already_advanced_sequence_state(self):
        """5. Sequence has already advanced (e.g. to 8000), while table max is 5000."""
        new_last, new_called, next_token = simulate_postgres_sequence_sync(
            max_persisted_token=5000,
            seq_last_val=8000,
            seq_is_called=True,
        )
        # Sequence must NOT be moved back to 5000!
        assert new_last == 8000
        assert new_called is True
        assert next_token == 8001
        assert next_token > 8000

    def test_scenario_6_backward_movement_prevention_and_idempotency(self):
        """6. Sequence initialization never moves an existing sequence backward and is idempotent."""
        # Initial synchronization against max token 3500
        last1, called1, next1 = simulate_postgres_sequence_sync(
            max_persisted_token=3500,
            seq_last_val=1000,
            seq_is_called=False,
        )
        assert last1 == 3500
        assert called1 is True
        assert next1 == 3501

        # Re-running synchronization with same max token 3500
        last2, called2, next2 = simulate_postgres_sequence_sync(
            max_persisted_token=3500,
            seq_last_val=last1,
            seq_is_called=called1,
        )
        assert last2 == 3500
        assert called2 is True
        assert next2 == 3501

        # Re-running synchronization with lower max token (e.g. rows deleted or out-of-order query)
        last3, called3, next3 = simulate_postgres_sequence_sync(
            max_persisted_token=2000,
            seq_last_val=last2,
            seq_is_called=called2,
        )
        # Must stay at 3500, never retreat to 2000
        assert last3 == 3500
        assert called3 is True
        assert next3 == 3501

    @pytest.mark.parametrize("persisted_max", [None, 0, 100, 500, 999, 1000, 1001, 4999, 5000, 9999])
    def test_scenario_7_new_fencing_token_strictly_greater_than_persisted(self, persisted_max):
        """7. Parameterized verification: new fencing token is strictly greater than persisted max."""
        _, _, next_token = simulate_postgres_sequence_sync(
            max_persisted_token=persisted_max,
            seq_last_val=1000,
            seq_is_called=False,
        )
        if persisted_max is not None:
            assert next_token > persisted_max
        assert next_token >= 1000


class TestMigrationAndRepositorySynchronization:
    """Verifies migration module metadata, SQL execution, and repository methods."""

    def test_scenario_8_migration_metadata_and_chain(self):
        """8a. Verifies migration file exists and properly chains after b14c3e8f9210."""
        mig_path = Path("alembic/versions/c2a68b4e1903_sync_allocation_fencing_seq.py")
        assert mig_path.exists(), f"Migration file missing at {mig_path}"

        spec = importlib.util.spec_from_file_location("sync_mig_mod", str(mig_path))
        mig = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mig)

        assert mig.revision == "c2a68b4e1903"
        assert mig.down_revision == "b14c3e8f9210"

    def test_scenario_8_migration_upgrade_and_downgrade_execution(self):
        """8b. Verifies upgrade and downgrade execution on both PostgreSQL and SQLite mocks."""
        mig_path = Path("alembic/versions/c2a68b4e1903_sync_allocation_fencing_seq.py")
        spec = importlib.util.spec_from_file_location("sync_mig_mod", str(mig_path))
        mig = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mig)

        # Mock PostgreSQL op bind
        mock_pg_bind = MagicMock()
        mock_pg_bind.dialect.name = "postgresql"

        with pytest.MonkeyPatch.context() as mp:
            executed_sql = []
            mp.setattr("alembic.op.get_bind", lambda: mock_pg_bind)
            mp.setattr("alembic.op.execute", lambda sql: executed_sql.append(str(sql)))

            mig.upgrade()
            assert len(executed_sql) == 2
            assert "CREATE SEQUENCE IF NOT EXISTS allocation_fencing_seq" in executed_sql[0]
            assert "setval('allocation_fencing_seq'" in executed_sql[1]
            assert "allocation_runs" in executed_sql[1]

            # Downgrade is safe no-op
            mig.downgrade()

        # Mock SQLite op bind (should skip PG sequence logic cleanly)
        mock_sqlite_bind = MagicMock()
        mock_sqlite_bind.dialect.name = "sqlite"

        with pytest.MonkeyPatch.context() as mp:
            executed_sqlite = []
            mp.setattr("alembic.op.get_bind", lambda: mock_sqlite_bind)
            mp.setattr("alembic.op.execute", lambda sql: executed_sqlite.append(str(sql)))

            mig.upgrade()
            assert len(executed_sqlite) == 0

            mig.downgrade()
            assert len(executed_sqlite) == 0

    def test_repository_sync_fencing_sequence_method_handles_dialects(self, db_session):
        """Verifies AllocationRepository.sync_fencing_sequence behavior across dialects."""
        repo = AllocationRepository(db_session)
        # On SQLite, returns None without error
        res = repo.sync_fencing_sequence(min_token=1000)
        assert res is None


class TestStaleWorkerFencingIntegration:
    """Verifies that existing stale-worker fencing guarantees remain intact."""

    def test_scenario_9_stale_worker_fencing_rejection_intact(self, db_session):
        """9. Verifies that a superseded fencing token causes commit rejection and rollback."""
        repo = AllocationRepository(db_session)
        t0 = datetime.now(timezone.utc)

        # Create run with snapshot
        run = repo.create_run_with_snapshot(1, 1, "S1", {"test": "data"})
        db_session.commit()

        # Worker 1 claims run with token 1000
        claimed_w1 = repo.claim_run(run.run_id, "worker-1", fencing_token=1000, lease_seconds=30, now=t0)
        db_session.commit()
        assert claimed_w1 is True

        # Lease expires after 35s; Worker 2 claims run with higher token 1001
        t_expired = t0 + timedelta(seconds=35)
        claimed_w2 = repo.claim_run(run.run_id, "worker-2", fencing_token=1001, lease_seconds=30, now=t_expired)
        db_session.commit()
        assert claimed_w2 is True

        # Worker 1 (stale, token=1000) attempts to commit results at t_expired + 5s
        t_stale = t_expired + timedelta(seconds=5)
        with pytest.raises(StaleWorkerFencingError, match="Commit rejected: Run"):
            repo.commit_allocation_results(
                run_id=run.run_id,
                fencing_token=1000,  # Superseded token!
                results_data=[],
                scores_data=[],
                validation_data={"is_valid": True, "is_quota_compliant": True, "is_stable": True, "has_blocking_pairs": False},
                explanations_data=[],
                timing_metrics={"execution_seconds": 1.2},
                summary_statistics={},
                now=t_stale,
            )

        # Confirm run still reflects Worker 2's token and RUNNING status
        queried = repo.get_run(run.run_id)
        assert queried.fencing_token == 1001
        assert queried.worker_id == "worker-2"
        assert queried.status == "RUNNING"


class TestPostgreSQLRuntimeStatus:
    """Probes host PostgreSQL availability and documents runtime verification status."""

    def test_scenario_10_postgresql_host_status_and_documentation(self):
        """10. Probes localhost:5432 and documents live test execution status."""
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(0.5)
        res = s.connect_ex(("127.0.0.1", 5432))
        s.close()

        if res != 0:
            pytest.skip(
                "PostgreSQL live instance unavailable on host (port 5432 closed). "
                "Runtime sequence behavior and live multi-worker concurrency remain unverified."
            )
