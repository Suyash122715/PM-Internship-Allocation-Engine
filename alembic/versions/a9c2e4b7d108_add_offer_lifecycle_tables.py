"""add_offer_lifecycle_tables

Revision ID: a9c2e4b7d108
Revises: f7a1c3d9e204
Create Date: 2026-12-03 22:40:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a9c2e4b7d108'
down_revision: Union[str, Sequence[str], None] = 'f7a1c3d9e204'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create allocation_offers and offer_audit_events tables for offer lifecycle management."""
    op.create_table(
        'allocation_offers',
        sa.Column('offer_id', sa.String(length=36), nullable=False),
        sa.Column('run_id', sa.String(length=36), nullable=False),
        sa.Column('result_id', sa.Integer(), nullable=True),
        sa.Column('candidate_id', sa.String(length=64), nullable=False),
        sa.Column('internship_id', sa.String(length=64), nullable=False),
        sa.Column('allocated_category', sa.String(length=32), nullable=False),
        sa.Column('status', sa.String(length=24), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('decided_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('decision_reason', sa.Text(), nullable=True),
        sa.Column('superseded_by_offer_id', sa.String(length=36), nullable=True),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['result_id'], ['allocation_results.result_id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['run_id'], ['allocation_runs.run_id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('offer_id'),
        sa.UniqueConstraint('run_id', 'candidate_id', name='uq_allocation_offers_run_cand'),
    )
    op.create_index(op.f('ix_allocation_offers_candidate_id'), 'allocation_offers', ['candidate_id'], unique=False)
    op.create_index(op.f('ix_allocation_offers_expires_at'), 'allocation_offers', ['expires_at'], unique=False)
    op.create_index(op.f('ix_allocation_offers_internship_id'), 'allocation_offers', ['internship_id'], unique=False)
    op.create_index(op.f('ix_allocation_offers_run_id'), 'allocation_offers', ['run_id'], unique=False)
    op.create_index(op.f('ix_allocation_offers_status'), 'allocation_offers', ['status'], unique=False)
    op.create_index('ix_allocation_offers_run_int_status', 'allocation_offers', ['run_id', 'internship_id', 'status'], unique=False)

    op.create_table(
        'offer_audit_events',
        sa.Column('audit_id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('offer_id', sa.String(length=36), nullable=False),
        sa.Column('run_id', sa.String(length=36), nullable=False),
        sa.Column('candidate_id', sa.String(length=64), nullable=False),
        sa.Column('internship_id', sa.String(length=64), nullable=False),
        sa.Column('event_type', sa.String(length=40), nullable=False),
        sa.Column('previous_status', sa.String(length=24), nullable=True),
        sa.Column('new_status', sa.String(length=24), nullable=False),
        sa.Column('actor_role', sa.String(length=32), nullable=False),
        sa.Column('actor_user_id', sa.String(length=64), nullable=False),
        sa.Column('reason', sa.Text(), nullable=True),
        sa.Column('metadata_json', sa.JSON(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['offer_id'], ['allocation_offers.offer_id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['run_id'], ['allocation_runs.run_id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('audit_id'),
    )
    op.create_index(op.f('ix_offer_audit_events_candidate_id'), 'offer_audit_events', ['candidate_id'], unique=False)
    op.create_index(op.f('ix_offer_audit_events_event_type'), 'offer_audit_events', ['event_type'], unique=False)
    op.create_index(op.f('ix_offer_audit_events_internship_id'), 'offer_audit_events', ['internship_id'], unique=False)
    op.create_index(op.f('ix_offer_audit_events_offer_id'), 'offer_audit_events', ['offer_id'], unique=False)
    op.create_index(op.f('ix_offer_audit_events_run_id'), 'offer_audit_events', ['run_id'], unique=False)


def downgrade() -> None:
    """Drop offer_audit_events and allocation_offers tables."""
    op.drop_index(op.f('ix_offer_audit_events_run_id'), table_name='offer_audit_events')
    op.drop_index(op.f('ix_offer_audit_events_offer_id'), table_name='offer_audit_events')
    op.drop_index(op.f('ix_offer_audit_events_internship_id'), table_name='offer_audit_events')
    op.drop_index(op.f('ix_offer_audit_events_event_type'), table_name='offer_audit_events')
    op.drop_index(op.f('ix_offer_audit_events_candidate_id'), table_name='offer_audit_events')
    op.drop_table('offer_audit_events')

    op.drop_index('ix_allocation_offers_run_int_status', table_name='allocation_offers')
    op.drop_index(op.f('ix_allocation_offers_status'), table_name='allocation_offers')
    op.drop_index(op.f('ix_allocation_offers_run_id'), table_name='allocation_offers')
    op.drop_index(op.f('ix_allocation_offers_internship_id'), table_name='allocation_offers')
    op.drop_index(op.f('ix_allocation_offers_expires_at'), table_name='allocation_offers')
    op.drop_index(op.f('ix_allocation_offers_candidate_id'), table_name='allocation_offers')
    op.drop_table('allocation_offers')
