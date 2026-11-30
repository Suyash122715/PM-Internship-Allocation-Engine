"""add_allocation_fencing_seq

Revision ID: b14c3e8f9210
Revises: 5fcb7fd544ea
Create Date: 2026-11-25 18:55:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b14c3e8f9210'
down_revision: Union[str, Sequence[str], None] = '5fcb7fd544ea'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Creates allocation_fencing_seq for PostgreSQL if not already existing."""
    bind = op.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        op.execute("CREATE SEQUENCE IF NOT EXISTS allocation_fencing_seq START WITH 1000")


def downgrade() -> None:
    """Drops allocation_fencing_seq on PostgreSQL."""
    bind = op.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        op.execute("DROP SEQUENCE IF EXISTS allocation_fencing_seq")
