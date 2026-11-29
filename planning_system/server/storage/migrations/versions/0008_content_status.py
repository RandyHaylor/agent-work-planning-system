"""node_content.status (open / resolved / withdrawn) and status_note (the note item that closed it) (build log #89)

Revision ID: 0008_content_status
Revises: 0007_content_author
Create Date: 2026-11-28 21:30:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0008_content_status'
down_revision = '0007_content_author'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('node_content', sa.Column('status', sa.Text(), nullable=False, server_default='open'))
    op.add_column('node_content', sa.Column('status_note', sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column('node_content', 'status_note')
    op.drop_column('node_content', 'status')
