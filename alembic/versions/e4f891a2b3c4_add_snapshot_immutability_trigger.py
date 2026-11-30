"""add_snapshot_immutability_trigger

Revision ID: e4f891a2b3c4
Revises: c2a68b4e1903
Create Date: 2026-11-29 23:45:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e4f891a2b3c4'
down_revision: Union[str, Sequence[str], None] = 'c2a68b4e1903'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """
    Installs database-level triggers to enforce append-only immutability
    on the allocation_snapshots table against raw SQL updates and deletions.
    Supports both PostgreSQL (plpgsql function/trigger) and SQLite (native triggers).
    """
    bind = op.get_bind()
    dialect = getattr(getattr(bind, "dialect", None), "name", None) if bind is not None else None

    if dialect == "postgresql":
        # 1. PostgreSQL PL/pgSQL Function and Trigger
        op.execute("""
        CREATE OR REPLACE FUNCTION pmis_prevent_snapshot_mutation()
        RETURNS TRIGGER AS $$
        BEGIN
            RAISE EXCEPTION 'Database Violation: allocation_snapshots records are immutable and append-only. Modification or deletion is strictly prohibited.'
                USING ERRCODE = 'integrity_constraint_violation';
        END;
        $$ LANGUAGE plpgsql;
        """)

        op.execute("""
        DROP TRIGGER IF EXISTS trg_immutable_allocation_snapshots ON allocation_snapshots;
        CREATE TRIGGER trg_immutable_allocation_snapshots
        BEFORE UPDATE OR DELETE ON allocation_snapshots
        FOR EACH ROW
        EXECUTE FUNCTION pmis_prevent_snapshot_mutation();
        """)

    elif dialect == "sqlite":
        # 2. SQLite Native Triggers
        op.execute("""
        CREATE TRIGGER IF NOT EXISTS trg_immutable_allocation_snapshots_update
        BEFORE UPDATE ON allocation_snapshots
        BEGIN
            SELECT RAISE(ABORT, 'Database Violation: allocation_snapshots records are immutable. Modification is strictly prohibited.');
        END;
        """)

        op.execute("""
        CREATE TRIGGER IF NOT EXISTS trg_immutable_allocation_snapshots_delete
        BEFORE DELETE ON allocation_snapshots
        BEGIN
            SELECT RAISE(ABORT, 'Database Violation: allocation_snapshots records are immutable. Deletion is strictly prohibited.');
        END;
        """)


def downgrade() -> None:
    """Removes database-level triggers from allocation_snapshots."""
    bind = op.get_bind()
    dialect = getattr(getattr(bind, "dialect", None), "name", None) if bind is not None else None

    if dialect == "postgresql":
        op.execute("DROP TRIGGER IF EXISTS trg_immutable_allocation_snapshots ON allocation_snapshots;")
        op.execute("DROP FUNCTION IF EXISTS pmis_prevent_snapshot_mutation();")
    elif dialect == "sqlite":
        op.execute("DROP TRIGGER IF EXISTS trg_immutable_allocation_snapshots_update;")
        op.execute("DROP TRIGGER IF EXISTS trg_immutable_allocation_snapshots_delete;")
