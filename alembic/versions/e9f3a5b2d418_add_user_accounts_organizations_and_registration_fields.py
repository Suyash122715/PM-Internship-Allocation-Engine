"""add_user_accounts_organizations_and_registration_fields

Revision ID: e9f3a5b2d418
Revises: d8e2f4a1c309
Create Date: 2026-12-05 22:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "e9f3a5b2d418"
down_revision: Union[str, Sequence[str], None] = "d8e2f4a1c309"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create organizations & user_accounts tables and extend student_profiles for registration."""
    op.create_table(
        "organizations",
        sa.Column("organization_id", sa.String(length=64), nullable=False),
        sa.Column("company_name", sa.String(length=160), nullable=False),
        sa.Column("official_email", sa.String(length=255), nullable=False),
        sa.Column("contact_person", sa.String(length=160), nullable=False),
        sa.Column("phone_number", sa.String(length=32), nullable=False),
        sa.Column("industry", sa.String(length=128), nullable=False),
        sa.Column("website", sa.String(length=255), nullable=True),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("approval_status", sa.String(length=32), nullable=False),
        sa.Column("approved_by", sa.String(length=64), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("organization_id"),
        sa.UniqueConstraint("official_email"),
    )
    op.create_index(op.f("ix_organizations_official_email"), "organizations", ["official_email"], unique=True)
    op.create_index(op.f("ix_organizations_approval_status"), "organizations", ["approval_status"], unique=False)

    op.create_table(
        "user_accounts",
        sa.Column("user_id", sa.String(length=64), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("full_name", sa.String(length=160), nullable=False),
        sa.Column("phone_number", sa.String(length=32), nullable=True),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("organization_id", sa.String(length=64), nullable=True),
        sa.Column("account_status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.organization_id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("user_id"),
        sa.UniqueConstraint("email"),
    )
    op.create_index(op.f("ix_user_accounts_email"), "user_accounts", ["email"], unique=True)
    op.create_index(op.f("ix_user_accounts_role"), "user_accounts", ["role"], unique=False)
    op.create_index(op.f("ix_user_accounts_organization_id"), "user_accounts", ["organization_id"], unique=False)
    op.create_index(op.f("ix_user_accounts_account_status"), "user_accounts", ["account_status"], unique=False)

    with op.batch_alter_table("student_profiles") as batch_op:
        batch_op.add_column(sa.Column("email", sa.String(length=255), nullable=True))
        batch_op.add_column(sa.Column("phone_number", sa.String(length=32), nullable=True))
        batch_op.add_column(sa.Column("college_university", sa.String(length=160), nullable=True))
        batch_op.add_column(sa.Column("branch", sa.String(length=128), nullable=True))
        batch_op.add_column(sa.Column("graduation_year", sa.Integer(), nullable=True))
        batch_op.add_column(
            sa.Column("profile_completed", sa.Boolean(), nullable=False, server_default=sa.text("true"))
        )
        batch_op.alter_column("age", existing_type=sa.Integer(), nullable=True)
        batch_op.alter_column("annual_family_income_inr", existing_type=sa.Float(), nullable=True)
        batch_op.alter_column("highest_education_level", existing_type=sa.String(length=64), nullable=True)
        batch_op.create_unique_constraint("uq_student_profiles_email", ["email"])

    op.create_index(op.f("ix_student_profiles_email"), "student_profiles", ["email"], unique=True)


def downgrade() -> None:
    """Revert student_profiles registration columns and drop user_accounts & organizations tables."""
    op.drop_index(op.f("ix_student_profiles_email"), table_name="student_profiles")
    op.execute(
        sa.text(
            "DELETE FROM student_profiles "
            "WHERE age IS NULL OR annual_family_income_inr IS NULL OR highest_education_level IS NULL"
        )
    )
    with op.batch_alter_table("student_profiles") as batch_op:
        batch_op.drop_constraint("uq_student_profiles_email", type_="unique")
        batch_op.alter_column("highest_education_level", existing_type=sa.String(length=64), nullable=False)
        batch_op.alter_column("annual_family_income_inr", existing_type=sa.Float(), nullable=False)
        batch_op.alter_column("age", existing_type=sa.Integer(), nullable=False)
        batch_op.drop_column("profile_completed")
        batch_op.drop_column("graduation_year")
        batch_op.drop_column("branch")
        batch_op.drop_column("college_university")
        batch_op.drop_column("phone_number")
        batch_op.drop_column("email")

    op.drop_index(op.f("ix_user_accounts_account_status"), table_name="user_accounts")
    op.drop_index(op.f("ix_user_accounts_organization_id"), table_name="user_accounts")
    op.drop_index(op.f("ix_user_accounts_role"), table_name="user_accounts")
    op.drop_index(op.f("ix_user_accounts_email"), table_name="user_accounts")
    op.drop_table("user_accounts")

    op.drop_index(op.f("ix_organizations_approval_status"), table_name="organizations")
    op.drop_index(op.f("ix_organizations_official_email"), table_name="organizations")
    op.drop_table("organizations")
