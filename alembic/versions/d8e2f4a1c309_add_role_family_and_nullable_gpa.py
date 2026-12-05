"""add_role_family_and_nullable_gpa

Revision ID: d8e2f4a1c309
Revises: c4d8e1a2b901
Create Date: 2026-12-05 18:50:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "d8e2f4a1c309"
down_revision: Union[str, Sequence[str], None] = "c4d8e1a2b901"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add role-family columns and make student_profiles.gpa_or_percentage nullable."""
    with op.batch_alter_table("student_profiles") as batch_op:
        batch_op.add_column(
            sa.Column("role_family_preference", sa.String(length=64), nullable=True)
        )
        batch_op.alter_column(
            "gpa_or_percentage",
            existing_type=sa.Float(),
            nullable=True,
        )

    with op.batch_alter_table("internship_listings") as batch_op:
        batch_op.add_column(
            sa.Column("role_family", sa.String(length=64), nullable=True)
        )


def downgrade() -> None:
    """Remove role-family columns and restore non-null student_profiles.gpa_or_percentage."""
    with op.batch_alter_table("internship_listings") as batch_op:
        batch_op.drop_column("role_family")

    op.execute(
        sa.text(
            "UPDATE student_profiles SET gpa_or_percentage = 75.0 "
            "WHERE gpa_or_percentage IS NULL"
        )
    )
    with op.batch_alter_table("student_profiles") as batch_op:
        batch_op.alter_column(
            "gpa_or_percentage",
            existing_type=sa.Float(),
            nullable=False,
        )
        batch_op.drop_column("role_family_preference")
