"""add_rule07_and_horizontal_reservation_fields

Revision ID: f1b2c3d4e506
Revises: e9f3a5b2d418
Create Date: 2026-12-23 23:28:00.000000

Adds nullable RULE-07 declarations (prior_nats_naps, active_govt_skill_training,
rule07_declaration_source) and horizontal reservation attributes (gender, pwd_status,
pwd_type on student_profiles; women_reservation_pct, pwd_reservation_pct on
internship_listings).

Legacy rows intentionally retain NULL for prior_nats_naps and
active_govt_skill_training so unknown RULE-07 status is never silently coerced
to False.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "f1b2c3d4e506"
down_revision: Union[str, Sequence[str], None] = "e9f3a5b2d418"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("student_profiles", schema=None) as batch_op:
        batch_op.add_column(sa.Column("prior_nats_naps", sa.Boolean(), nullable=True))
        batch_op.add_column(sa.Column("active_govt_skill_training", sa.Boolean(), nullable=True))
        batch_op.add_column(sa.Column("rule07_declaration_source", sa.String(length=32), nullable=True))
        batch_op.add_column(sa.Column("gender", sa.String(length=16), nullable=True))
        batch_op.add_column(
            sa.Column("pwd_status", sa.Boolean(), nullable=False, server_default=sa.false())
        )
        batch_op.add_column(sa.Column("pwd_type", sa.String(length=64), nullable=True))

    with op.batch_alter_table("internship_listings", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                "women_reservation_pct",
                sa.Float(),
                nullable=False,
                server_default=sa.text("33.0"),
            )
        )
        batch_op.add_column(
            sa.Column(
                "pwd_reservation_pct",
                sa.Float(),
                nullable=False,
                server_default=sa.text("4.0"),
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("internship_listings", schema=None) as batch_op:
        batch_op.drop_column("pwd_reservation_pct")
        batch_op.drop_column("women_reservation_pct")

    with op.batch_alter_table("student_profiles", schema=None) as batch_op:
        batch_op.drop_column("pwd_type")
        batch_op.drop_column("pwd_status")
        batch_op.drop_column("gender")
        batch_op.drop_column("rule07_declaration_source")
        batch_op.drop_column("active_govt_skill_training")
        batch_op.drop_column("prior_nats_naps")
