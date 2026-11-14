"""game sprite slots: integration 'sprite'

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-11 12:00:00
"""
from alembic import op

revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint('ck_placement_integration', 'placements', type_='check')
    op.create_check_constraint('ck_placement_integration', 'placements', "integration in ('widget','asset','remote','sprite')")


def downgrade() -> None:
    op.execute("DELETE FROM placements WHERE integration = 'sprite'")
    op.drop_constraint('ck_placement_integration', 'placements', type_='check')
    op.create_check_constraint('ck_placement_integration', 'placements', "integration in ('widget','asset','remote')")
