"""hub games: games published to the Game Hub from AdForge, downloaded by the hub without a store release

Revision ID: 0013
Revises: 0012
Create Date: 2026-11-17 12:00:00
"""
from alembic import op
import sqlalchemy as sa

revision = '0013'
down_revision = '0012'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'hub_games',
        sa.Column('id', sa.String(length=36), primary_key=True),
        sa.Column('application_id', sa.String(length=36), sa.ForeignKey('applications.id', ondelete='CASCADE'), nullable=False, unique=True),
        sa.Column('app_key', sa.String(length=64), nullable=False, unique=True),
        sa.Column('title', sa.String(length=120), nullable=False),
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('version', sa.String(length=64), nullable=False),
        sa.Column('entry', sa.String(length=200), nullable=False),
        sa.Column('port', sa.Integer(), nullable=False),
        sa.Column('orientation', sa.String(length=12), nullable=False),
        sa.Column('color', sa.String(length=9), nullable=False),
        sa.Column('package_key', sa.String(length=80), nullable=False),
        sa.Column('package_sha256', sa.String(length=64), nullable=False),
        sa.Column('package_bytes', sa.Integer(), nullable=False),
        sa.Column('icon_key', sa.String(length=80), nullable=True),
        sa.Column('published', sa.Boolean(), nullable=False),
        sa.Column('published_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('published_by', sa.String(length=254), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("orientation in ('portrait','landscape','any')", name='ck_hub_game_orientation'),
    )


def downgrade() -> None:
    op.drop_table('hub_games')
