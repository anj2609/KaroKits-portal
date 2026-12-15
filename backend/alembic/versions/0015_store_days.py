"""store days: the Game Hub's official Google Play and App Store numbers, and each store's last import

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-15 12:00:00
"""
from alembic import op
import sqlalchemy as sa

revision = '0015'
down_revision = '0014'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'store_days',
        sa.Column('store', sa.String(length=16), primary_key=True),
        sa.Column('day', sa.Date(), primary_key=True),
        sa.Column('country', sa.String(length=8), primary_key=True),
        sa.Column('downloads', sa.Integer(), nullable=True),
        sa.Column('redownloads', sa.Integer(), nullable=True),
        sa.Column('updates', sa.Integer(), nullable=True),
        sa.Column('uninstalls', sa.Integer(), nullable=True),
        sa.Column('active_devices', sa.Integer(), nullable=True),
        sa.Column('imported_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("store in ('play','app_store')", name='ck_store_day_store'),
    )
    op.create_table(
        'store_imports',
        sa.Column('store', sa.String(length=16), primary_key=True),
        sa.Column('at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('ok', sa.Boolean(), nullable=False),
        sa.Column('message', sa.Text(), nullable=False),
        sa.Column('last_ok_at', sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_table('store_imports')
    op.drop_table('store_days')
