"""node_content.author: who wrote each content item; only the author (or admin) may replace it (build log #87)

Revision ID: 0007_content_author
Revises: 0006_review_reviewed_with
Create Date: 2026-11-28 21:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0007_content_author'
down_revision = '0006_review_reviewed_with'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('node_content', sa.Column('author', sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column('node_content', 'author')
