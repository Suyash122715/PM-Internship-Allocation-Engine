"""add_case_c_replacement_tables

Revision ID: c4d8e1a2b901
Revises: a9c2e4b7d108
Create Date: 2026-12-04 22:15:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c4d8e1a2b901'
down_revision: Union[str, Sequence[str], None] = 'a9c2e4b7d108'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add Case C configuration columns, offer wave lineage columns, and offer_vacancies table."""
    with op.batch_alter_table('allocation_runs') as batch_op:
        batch_op.add_column(
            sa.Column('replacement_mode', sa.String(length=32), nullable=False, server_default='DISABLED')
        )
        batch_op.add_column(
            sa.Column('max_replacement_waves', sa.Integer(), nullable=False, server_default='2')
        )
        batch_op.add_column(
            sa.Column('replacement_ttl_hours', sa.Integer(), nullable=False, server_default='72')
        )
        batch_op.add_column(
            sa.Column('replacement_cutoff_at', sa.DateTime(timezone=True), nullable=True)
        )

    with op.batch_alter_table('allocation_offers') as batch_op:
        batch_op.add_column(
            sa.Column('wave_number', sa.Integer(), nullable=False, server_default='1')
        )
        batch_op.add_column(
            sa.Column('replaced_from_offer_id', sa.String(length=36), nullable=True)
        )

    op.create_table(
        'offer_vacancies',
        sa.Column('vacancy_id', sa.String(length=36), nullable=False),
        sa.Column('run_id', sa.String(length=36), nullable=False),
        sa.Column('source_offer_id', sa.String(length=36), nullable=False),
        sa.Column('internship_id', sa.String(length=64), nullable=False),
        sa.Column('allocated_category', sa.String(length=32), nullable=False),
        sa.Column('trigger_event', sa.String(length=24), nullable=False),
        sa.Column('wave_number', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(length=24), nullable=False),
        sa.Column('replacement_offer_id', sa.String(length=36), nullable=True),
        sa.Column('exhaustion_reason', sa.String(length=64), nullable=True),
        sa.Column('opened_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('resolved_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['run_id'], ['allocation_runs.run_id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['source_offer_id'], ['allocation_offers.offer_id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('vacancy_id'),
        sa.UniqueConstraint('source_offer_id', name='uq_offer_vacancies_source_offer_id'),
    )
    op.create_index(op.f('ix_offer_vacancies_internship_id'), 'offer_vacancies', ['internship_id'], unique=False)
    op.create_index(op.f('ix_offer_vacancies_run_id'), 'offer_vacancies', ['run_id'], unique=False)
    op.create_index(op.f('ix_offer_vacancies_status'), 'offer_vacancies', ['status'], unique=False)
    op.create_index('ix_offer_vacancies_run_status', 'offer_vacancies', ['run_id', 'status', 'opened_at'], unique=False)


def downgrade() -> None:
    """Drop offer_vacancies table and Case C configuration/lineage columns."""
    op.drop_index('ix_offer_vacancies_run_status', table_name='offer_vacancies')
    op.drop_index(op.f('ix_offer_vacancies_status'), table_name='offer_vacancies')
    op.drop_index(op.f('ix_offer_vacancies_run_id'), table_name='offer_vacancies')
    op.drop_index(op.f('ix_offer_vacancies_internship_id'), table_name='offer_vacancies')
    op.drop_table('offer_vacancies')

    with op.batch_alter_table('allocation_offers') as batch_op:
        batch_op.drop_column('replaced_from_offer_id')
        batch_op.drop_column('wave_number')

    with op.batch_alter_table('allocation_runs') as batch_op:
        batch_op.drop_column('replacement_cutoff_at')
        batch_op.drop_column('replacement_ttl_hours')
        batch_op.drop_column('max_replacement_waves')
        batch_op.drop_column('replacement_mode')
