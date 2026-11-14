"""studio builds: the factory floor's builds, started from an idea

Revision ID: 0011
Revises: 0010
Create Date: 2026-11-14 23:45:00
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0011'
down_revision = '0010'
branch_labels = None
depends_on = None

_json = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    op.create_table(
        'studio_builds',
        sa.Column('id', sa.String(length=36), primary_key=True),
        sa.Column('game_id', sa.String(length=40), nullable=False),
        sa.Column('title', sa.String(length=200), nullable=False),
        sa.Column('idea_id', sa.String(length=36), sa.ForeignKey('game_ideas.id', ondelete='SET NULL'), nullable=True),
        sa.Column('status', sa.String(length=12), nullable=False),
        sa.Column('started_by', sa.String(length=254), nullable=False),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('error', sa.Text(), nullable=True),
        sa.Column('request', _json, nullable=False),
        sa.Column('log_path', sa.String(length=1024), nullable=True),
        sa.Column('pid', sa.Integer(), nullable=True),
        sa.CheckConstraint("status in ('queued','building','done','failed','stopped')", name='ck_studio_build_status'),
    )
    op.create_index('ix_studio_builds_game_id', 'studio_builds', ['game_id'])
    op.create_index('ix_studio_builds_idea_id', 'studio_builds', ['idea_id'])
    op.create_index('ix_studio_builds_started', 'studio_builds', ['started_at'])


def downgrade() -> None:
    op.drop_table('studio_builds')
