"""add_student_company_core_tables

Revision ID: f7a1c3d9e204
Revises: e4f891a2b3c4
Create Date: 2026-12-01 18:55:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f7a1c3d9e204'
down_revision: Union[str, Sequence[str], None] = 'e4f891a2b3c4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create student_profiles, internship_listings, and student_preferences tables."""
    op.create_table(
        'student_profiles',
        sa.Column('student_id', sa.String(length=64), nullable=False),
        sa.Column('full_name', sa.String(length=160), nullable=False),
        sa.Column('age', sa.Integer(), nullable=False),
        sa.Column('annual_family_income_inr', sa.Float(), nullable=False),
        sa.Column('govt_job_family_member', sa.Boolean(), nullable=False),
        sa.Column('highest_education_level', sa.String(length=64), nullable=False),
        sa.Column('institution_type', sa.String(length=64), nullable=True),
        sa.Column('degree_name', sa.String(length=128), nullable=True),
        sa.Column('social_category', sa.String(length=32), nullable=False),
        sa.Column('home_state', sa.String(length=64), nullable=True),
        sa.Column('home_district', sa.String(length=64), nullable=True),
        sa.Column('willing_to_relocate', sa.Boolean(), nullable=False),
        sa.Column('primary_skills', sa.JSON(), nullable=False),
        sa.Column('experience_months', sa.Integer(), nullable=False),
        sa.Column('gpa_or_percentage', sa.Float(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('student_id'),
    )

    op.create_table(
        'internship_listings',
        sa.Column('internship_id', sa.String(length=64), nullable=False),
        sa.Column('organization_id', sa.String(length=64), nullable=False),
        sa.Column('organization_name', sa.String(length=160), nullable=False),
        sa.Column('title', sa.String(length=160), nullable=False),
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('min_education_tier', sa.String(length=64), nullable=False),
        sa.Column('total_openings', sa.Integer(), nullable=False),
        sa.Column('work_location_district', sa.String(length=64), nullable=True),
        sa.Column('work_location_state', sa.String(length=64), nullable=True),
        sa.Column('is_remote', sa.Boolean(), nullable=False),
        sa.Column('required_skills', sa.JSON(), nullable=False),
        sa.Column('social_category_quotas', sa.JSON(), nullable=False),
        sa.Column('monthly_stipend_inr', sa.Float(), nullable=False),
        sa.Column('duration_months', sa.Integer(), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint('internship_id'),
    )
    op.create_index(op.f('ix_internship_listings_organization_id'), 'internship_listings', ['organization_id'], unique=False)
    op.create_index(op.f('ix_internship_listings_is_active'), 'internship_listings', ['is_active'], unique=False)
    op.create_index('ix_internship_listings_org_active', 'internship_listings', ['organization_id', 'is_active'], unique=False)

    op.create_table(
        'student_preferences',
        sa.Column('preference_id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('student_id', sa.String(length=64), nullable=False),
        sa.Column('internship_id', sa.String(length=64), nullable=False),
        sa.Column('preference_rank', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['internship_id'], ['internship_listings.internship_id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['student_id'], ['student_profiles.student_id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('preference_id'),
        sa.UniqueConstraint('student_id', 'internship_id', name='uq_student_pref_internship'),
        sa.UniqueConstraint('student_id', 'preference_rank', name='uq_student_pref_rank'),
    )
    op.create_index(op.f('ix_student_preferences_student_id'), 'student_preferences', ['student_id'], unique=False)
    op.create_index(op.f('ix_student_preferences_internship_id'), 'student_preferences', ['internship_id'], unique=False)


def downgrade() -> None:
    """Drop student_preferences, internship_listings, and student_profiles tables."""
    op.drop_index(op.f('ix_student_preferences_internship_id'), table_name='student_preferences')
    op.drop_index(op.f('ix_student_preferences_student_id'), table_name='student_preferences')
    op.drop_table('student_preferences')

    op.drop_index('ix_internship_listings_org_active', table_name='internship_listings')
    op.drop_index(op.f('ix_internship_listings_is_active'), table_name='internship_listings')
    op.drop_index(op.f('ix_internship_listings_organization_id'), table_name='internship_listings')
    op.drop_table('internship_listings')

    op.drop_table('student_profiles')
