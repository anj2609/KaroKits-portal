"""brands: also_covers, asset types outside the brand's industry that it also supplies

Revision ID: 0012
Revises: 0011
Create Date: 2026-11-15 12:00:00
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0012'
down_revision = '0011'
branch_labels = None
depends_on = None

_json = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    op.add_column('brands', sa.Column('also_covers', _json, server_default='[]', nullable=False))


def downgrade() -> None:
    op.drop_column('brands', 'also_covers')
