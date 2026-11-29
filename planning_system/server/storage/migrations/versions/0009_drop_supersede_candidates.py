"""drop supersede_candidates: supersede, never replace, with no candidate / trial / confirmation step (build log #100).
content_reviews keeps its candidate_id column: legacy trial rows keep their data and are ignored.

Revision ID: 0009_drop_supersede_candidates
Revises: 0008_content_status
Create Date: 2026-11-28 23:30:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0009_drop_supersede_candidates'
down_revision = '0008_content_status'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_index('ix_supersede_candidates_project_status', table_name='supersede_candidates')
    op.drop_index(op.f('ix_supersede_candidates_new_reference_id'), table_name='supersede_candidates')
    op.drop_index(op.f('ix_supersede_candidates_old_reference_id'), table_name='supersede_candidates')
    op.drop_table('supersede_candidates')


def downgrade() -> None:
    op.create_table('supersede_candidates',
    sa.Column('id', sa.Text(), nullable=False),
    sa.Column('project_id', sa.BigInteger(), nullable=False),
    sa.Column('old_reference_id', sa.Text(), nullable=False),
    sa.Column('new_reference_id', sa.Text(), nullable=False),
    sa.Column('kind', sa.Text(), nullable=False),
    sa.Column('found_by', sa.Text(), nullable=False),
    sa.Column('status', sa.Text(), nullable=False),
    sa.Column('proposed_by', sa.Text(), nullable=True),
    sa.Column('reason', sa.Text(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('decided_by', sa.Text(), nullable=True),
    sa.Column('decided_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('request_node_id', sa.BigInteger(), nullable=True),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_supersede_candidates_old_reference_id'), 'supersede_candidates', ['old_reference_id'],
                    unique=False)
    op.create_index(op.f('ix_supersede_candidates_new_reference_id'), 'supersede_candidates', ['new_reference_id'],
                    unique=False)
    op.create_index('ix_supersede_candidates_project_status', 'supersede_candidates', ['project_id', 'status'],
                    unique=False)
