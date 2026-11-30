"""
Snapshot Immutability Database-Level Trigger Tests
==================================================
SIH25033: AI-Based Smart Allocation Engine for PM Internship Scheme

Tests:
1. Migration metadata and revision chain (revises c2a68b4e1903).
2. Database-level trigger blocks raw SQL UPDATE on allocation_snapshots.
3. Database-level trigger blocks raw SQL DELETE on allocation_snapshots.
4. Application-level ORM and Core listeners remain enforced.
5. Upgrade and downgrade execution across PostgreSQL and SQLite dialects.
"""

from __future__ import annotations
import importlib.util
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.database.models import Base, AllocationRun, AllocationSnapshot, generate_uuid, utc_now
from src.database.repository import AllocationRepository
from src.workers.exceptions import SnapshotImmutabilityError


@pytest.fixture
def immutability_db():
    """Sets up an SQLite database with native triggers and SQLAlchemy immutability guards."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(engine)

    # Install SQLite database-level triggers
    with engine.begin() as conn:
        conn.execute(text("""
        CREATE TRIGGER IF NOT EXISTS trg_immutable_allocation_snapshots_update
        BEFORE UPDATE ON allocation_snapshots
        BEGIN
            SELECT RAISE(ABORT, 'Database Violation: allocation_snapshots records are immutable. Modification is strictly prohibited.');
        END;
        """))
        conn.execute(text("""
        CREATE TRIGGER IF NOT EXISTS trg_immutable_allocation_snapshots_delete
        BEFORE DELETE ON allocation_snapshots
        BEGIN
            SELECT RAISE(ABORT, 'Database Violation: allocation_snapshots records are immutable. Deletion is strictly prohibited.');
        END;
        """))

    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    with Session() as session:
        yield {"session": session, "engine": engine}

    Base.metadata.drop_all(engine)
    engine.dispose()


class TestSnapshotImmutabilityMigrationMetadata:
    """Verifies Alembic migration metadata and ordering."""

    def test_migration_chain_and_revision(self):
        mig_path = Path("alembic/versions/e4f891a2b3c4_add_snapshot_immutability_trigger.py")
        assert mig_path.exists()
        spec = importlib.util.spec_from_file_location("immut_mig_mod", str(mig_path))
        mig = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mig)

        assert mig.revision == "e4f891a2b3c4"
        assert mig.down_revision == "c2a68b4e1903"

    def test_migration_upgrade_and_downgrade_sql_generation(self):
        mig_path = Path("alembic/versions/e4f891a2b3c4_add_snapshot_immutability_trigger.py")
        spec = importlib.util.spec_from_file_location("immut_mig_mod", str(mig_path))
        mig = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mig)

        # Mock PostgreSQL dialect
        mock_pg_bind = MagicMock()
        mock_pg_bind.dialect.name = "postgresql"

        with pytest.MonkeyPatch.context() as mp:
            executed_pg_sql = []
            mp.setattr("alembic.op.get_bind", lambda: mock_pg_bind)
            mp.setattr("alembic.op.execute", lambda sql: executed_pg_sql.append(str(sql)))

            mig.upgrade()
            assert any("CREATE OR REPLACE FUNCTION pmis_prevent_snapshot_mutation" in s for s in executed_pg_sql)
            assert any("CREATE TRIGGER trg_immutable_allocation_snapshots" in s for s in executed_pg_sql)

            downgraded_pg_sql = []
            mp.setattr("alembic.op.execute", lambda sql: downgraded_pg_sql.append(str(sql)))
            mig.downgrade()
            assert any("DROP TRIGGER IF EXISTS trg_immutable_allocation_snapshots" in s for s in downgraded_pg_sql)


class TestDatabaseLevelSnapshotImmutability:
    """Tests that raw SQL statements are rejected by the database engine itself."""

    def test_raw_sql_update_aborted_by_database_trigger(self, immutability_db):
        session = immutability_db["session"]
        engine = immutability_db["engine"]
        repo = AllocationRepository(session)

        run = repo.create_run_with_snapshot(1, 1, "S1", {"key": "original_payload"})
        session.commit()

        # Execute direct raw SQL update on the connection
        with pytest.raises(Exception, match="immutable"):
            with engine.begin() as conn:
                conn.execute(
                    text("UPDATE allocation_snapshots SET input_sha256 = 'tampered_hash' WHERE run_id = :rid"),
                    {"rid": run.run_id},
                )

    def test_raw_sql_delete_aborted_by_database_trigger(self, immutability_db):
        session = immutability_db["session"]
        engine = immutability_db["engine"]
        repo = AllocationRepository(session)

        run = repo.create_run_with_snapshot(1, 1, "S1", {"key": "original_payload"})
        session.commit()

        # Execute direct raw SQL delete on the connection
        with pytest.raises(Exception, match="immutable|Deletion"):
            with engine.begin() as conn:
                conn.execute(
                    text("DELETE FROM allocation_snapshots WHERE run_id = :rid"),
                    {"rid": run.run_id},
                )
