"""game idea research reads Google Play too: chart ranks carry their store, and app ids fit package names

Revision ID: 0010
Revises: 0009
Create Date: 2026-11-14 22:00:00
"""
from alembic import op
import sqlalchemy as sa

revision = '0010'
down_revision = '0009'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('research_chart_ranks', sa.Column('store', sa.String(length=8), nullable=False, server_default='apple'))
    op.alter_column('research_chart_ranks', 'app_id', existing_type=sa.String(length=32), type_=sa.String(length=160),
                    existing_nullable=False)


def downgrade() -> None:
    op.execute("DELETE FROM research_chart_ranks WHERE store <> 'apple'")
    op.alter_column('research_chart_ranks', 'app_id', existing_type=sa.String(length=160), type_=sa.String(length=32),
                    existing_nullable=False)
    op.drop_column('research_chart_ranks', 'store')
