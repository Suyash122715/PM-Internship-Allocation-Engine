"""sync_allocation_fencing_seq

Revision ID: c2a68b4e1903
Revises: b14c3e8f9210
Create Date: 2026-11-29 22:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.sql import text


# revision identifiers, used by Alembic.
revision: str = 'c2a68b4e1903'
down_revision: Union[str, Sequence[str], None] = 'b14c3e8f9210'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """
    Synchronizes allocation_fencing_seq with the maximum persisted fencing token in allocation_runs.
    Guarantees:
    - Sequence exists.
    - If allocation_runs is empty, sequence starts at minimum baseline (1000).
    - If allocation_runs has tokens <= 1000, next token issued is >= 1000 (strictly > max_token if max_token >= 1000).
    - If allocation_runs has tokens > 1000, next token issued is strictly > max_token.
    - If sequence has already been consumed past max_token and baseline, it is NEVER moved backward.
    - Idempotent: safe to run multiple times.
    """
    bind = op.get_bind()
    if bind is not None and getattr(getattr(bind, "dialect", None), "name", None) == "postgresql":
        # 1. Ensure sequence exists (idempotent)
        op.execute(text("CREATE SEQUENCE IF NOT EXISTS allocation_fencing_seq START WITH 1000"))

        # 2. Synchronize sequence with existing allocation_runs data
        sync_sql = text("""
        WITH seq_info AS (
            SELECT 
                last_value,
                is_called,
                CASE WHEN is_called THEN last_value ELSE last_value - 1 END AS curr_val
            FROM allocation_fencing_seq
        ),
        run_info AS (
            SELECT COALESCE(MAX(fencing_token), 0) AS max_persisted
            FROM allocation_runs
        ),
        calc AS (
            SELECT 
                GREATEST(r.max_persisted, s.curr_val, 999) AS target_val,
                s.curr_val
            FROM seq_info s CROSS JOIN run_info r
        )
        SELECT 
            CASE 
                WHEN target_val > curr_val THEN setval('allocation_fencing_seq', target_val, true)
                ELSE curr_val
            END AS synced_val
        FROM calc;
        """)
        op.execute(sync_sql)


def downgrade() -> None:
    """
    Downgrade for sequence synchronization.
    Note: Sequence synchronization advances the sequence monotonically to match
    persisted state and cannot be safely rolled backward without risking token
    collision. Dropping the sequence entirely is managed by migration b14c3e8f9210.
    """
    pass
