"""game idea research: research runs, their chart ranks, and game ideas (docs/ideas-spec.md §9)

Revision ID: 0009
Revises: 0008
Create Date: 2026-11-14 20:00:00
"""
from alembic import op
import sqlalchemy as sa
import app.db
from sqlalchemy.dialects import postgresql

revision = '0009'
down_revision = '0008'
branch_labels = None
depends_on = None

J = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql')
BIG = sa.BigInteger().with_variant(sa.Integer(), 'sqlite')
T = app.db.UTCDateTime(timezone=True)


def upgrade() -> None:
    op.create_table('research_runs',
                    sa.Column('id', sa.String(length=36), nullable=False),
                    sa.Column('status', sa.String(length=12), nullable=False),
                    sa.Column('focus', sa.Text(), nullable=True),
                    sa.Column('started_by', sa.String(length=254), nullable=False),
                    sa.Column('started_at', T, nullable=False),
                    sa.Column('finished_at', T, nullable=True),
                    sa.Column('updated_at', T, nullable=False),
                    sa.Column('step', sa.String(length=20), nullable=True),
                    sa.Column('error', sa.Text(), nullable=True),
                    sa.Column('folder', sa.String(length=1024), nullable=False),
                    sa.Column('sources', J, nullable=False),
                    sa.Column('counts', J, nullable=False),
                    sa.Column('log_path', sa.String(length=1024), nullable=True),
                    sa.Column('pid', sa.Integer(), nullable=True),
                    sa.CheckConstraint("status in ('queued','collecting','mechanics','ideas','scoring','done','failed')",
                                       name='ck_research_run_status'),
                    sa.PrimaryKeyConstraint('id'))
    op.create_index('ix_research_runs_started', 'research_runs', ['started_at'], unique=False)
    op.create_table('research_chart_ranks',
                    sa.Column('id', BIG, autoincrement=True, nullable=False),
                    sa.Column('run_id', sa.String(length=36), nullable=False),
                    sa.Column('country', sa.String(length=2), nullable=False),
                    sa.Column('chart', sa.String(length=12), nullable=False),
                    sa.Column('genre', sa.String(length=8), nullable=False),
                    sa.Column('app_id', sa.String(length=32), nullable=False),
                    sa.Column('name', sa.String(length=300), nullable=False),
                    sa.Column('rank', sa.Integer(), nullable=False),
                    sa.Column('release_date', sa.Date(), nullable=True),
                    sa.Column('rating_count', sa.Integer(), nullable=True),
                    sa.ForeignKeyConstraint(['run_id'], ['research_runs.id'], ondelete='CASCADE'),
                    sa.PrimaryKeyConstraint('id'))
    op.create_index(op.f('ix_research_chart_ranks_run_id'), 'research_chart_ranks', ['run_id'], unique=False)
    op.create_index(op.f('ix_research_chart_ranks_app_id'), 'research_chart_ranks', ['app_id'], unique=False)
    op.create_table('game_ideas',
                    sa.Column('id', sa.String(length=36), nullable=False),
                    sa.Column('run_id', sa.String(length=36), nullable=True),
                    sa.Column('rank', sa.Integer(), nullable=True),
                    sa.Column('status', sa.String(length=12), nullable=False),
                    sa.Column('title', sa.String(length=200), nullable=False),
                    sa.Column('data', J, nullable=False),
                    sa.Column('evidence', J, nullable=False),
                    sa.Column('checks', J, nullable=False),
                    sa.Column('passed', sa.Boolean(), nullable=False),
                    sa.Column('score', sa.Float(), nullable=False),
                    sa.Column('breakdown', J, nullable=False),
                    sa.Column('created_at', T, nullable=False),
                    sa.Column('decided_by', sa.String(length=254), nullable=True),
                    sa.Column('decided_at', T, nullable=True),
                    sa.Column('note', sa.Text(), nullable=True),
                    sa.CheckConstraint("status in ('candidate','top','picked','rejected','own')", name='ck_game_idea_status'),
                    sa.CheckConstraint('rank is null or rank between 1 and 5', name='ck_game_idea_rank'),
                    sa.ForeignKeyConstraint(['run_id'], ['research_runs.id'], ondelete='CASCADE'),
                    sa.PrimaryKeyConstraint('id'))
    op.create_index(op.f('ix_game_ideas_run_id'), 'game_ideas', ['run_id'], unique=False)
    op.create_index('ix_game_ideas_status', 'game_ideas', ['status'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_game_ideas_status', table_name='game_ideas')
    op.drop_index(op.f('ix_game_ideas_run_id'), table_name='game_ideas')
    op.drop_table('game_ideas')
    op.drop_index(op.f('ix_research_chart_ranks_app_id'), table_name='research_chart_ranks')
    op.drop_index(op.f('ix_research_chart_ranks_run_id'), table_name='research_chart_ranks')
    op.drop_table('research_chart_ranks')
    op.drop_index('ix_research_runs_started', table_name='research_runs')
    op.drop_table('research_runs')
