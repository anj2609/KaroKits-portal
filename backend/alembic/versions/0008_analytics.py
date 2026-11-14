"""analytics: raw events (90 days), players and player days, hourly ad and game rollups, ad reach, picture tests,
brand-lift polls and answers; brand campaigns get a holdout share, a price and a budget

Revision ID: 0008
Revises: 0007
Create Date: 2026-11-14 18:00:00
"""
from alembic import op
import sqlalchemy as sa
import app.db
from sqlalchemy.dialects import postgresql

revision = '0008'
down_revision = '0007'
branch_labels = None
depends_on = None

J = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql')
BIG = sa.BigInteger().with_variant(sa.Integer(), 'sqlite')
T = app.db.UTCDateTime(timezone=True)


def upgrade() -> None:
    op.add_column('brand_campaigns', sa.Column('holdout_pct', sa.Integer(), server_default='0', nullable=False))
    op.add_column('brand_campaigns', sa.Column('price_cpm', sa.Numeric(precision=12, scale=4), nullable=True))
    op.add_column('brand_campaigns', sa.Column('currency', sa.String(length=3), nullable=True))
    op.add_column('brand_campaigns', sa.Column('budget', sa.Numeric(precision=14, scale=2), nullable=True))
    op.create_check_constraint('ck_brand_campaign_holdout', 'brand_campaigns', 'holdout_pct between 0 and 50')

    op.create_table('analytics_events',
                    sa.Column('id', BIG, autoincrement=True, nullable=False),
                    sa.Column('at', T, nullable=False),
                    sa.Column('received_at', T, nullable=False),
                    sa.Column('app', sa.String(length=64), nullable=False),
                    sa.Column('install', sa.String(length=64), nullable=True),
                    sa.Column('session', sa.String(length=64), nullable=True),
                    sa.Column('event', sa.String(length=24), nullable=False),
                    sa.Column('country', sa.String(length=2), nullable=True),
                    sa.Column('country_approx', sa.Boolean(), nullable=False),
                    sa.Column('os', sa.String(length=20), nullable=True),
                    sa.Column('device_class', sa.String(length=12), nullable=True),
                    sa.Column('game_version', sa.String(length=40), nullable=True),
                    sa.Column('props', J, nullable=False),
                    sa.Column('invalid', sa.String(length=16), nullable=True),
                    sa.PrimaryKeyConstraint('id'))
    op.create_index('ix_analytics_events_app_at', 'analytics_events', ['app', 'at'], unique=False)
    op.create_index('ix_analytics_events_event_at', 'analytics_events', ['event', 'at'], unique=False)
    op.create_index('ix_analytics_events_install_received', 'analytics_events', ['install', 'received_at'], unique=False)
    op.create_index('ix_analytics_events_session', 'analytics_events', ['session'], unique=False)

    op.create_table('analytics_players',
                    sa.Column('app', sa.String(length=64), nullable=False),
                    sa.Column('install', sa.String(length=64), nullable=False),
                    sa.Column('first_day', sa.Date(), nullable=False),
                    sa.Column('last_day', sa.Date(), nullable=False),
                    sa.Column('active_days', sa.Integer(), nullable=False),
                    sa.Column('country', sa.String(length=2), nullable=True),
                    sa.Column('device_class', sa.String(length=12), nullable=True),
                    sa.Column('os', sa.String(length=20), nullable=True),
                    sa.PrimaryKeyConstraint('app', 'install'))
    op.create_table('analytics_player_days',
                    sa.Column('app', sa.String(length=64), nullable=False),
                    sa.Column('day', sa.Date(), nullable=False),
                    sa.Column('install', sa.String(length=64), nullable=False),
                    sa.Column('sessions', sa.Integer(), nullable=False),
                    sa.Column('active_ms', BIG, nullable=False),
                    sa.PrimaryKeyConstraint('app', 'day', 'install'))
    op.create_table('analytics_ad_hourly',
                    sa.Column('hour', T, nullable=False),
                    sa.Column('app', sa.String(length=64), nullable=False),
                    sa.Column('placement_key', sa.String(length=120), nullable=False),
                    sa.Column('creative_id', sa.String(length=36), nullable=False),
                    sa.Column('campaign_id', sa.String(length=36), nullable=False),
                    sa.Column('arm', sa.String(length=8), nullable=False),
                    sa.Column('brand_campaign_id', sa.String(length=36), nullable=True),
                    sa.Column('impressions', sa.Integer(), nullable=False),
                    sa.Column('measured', sa.Integer(), nullable=False),
                    sa.Column('viewable', sa.Integer(), nullable=False),
                    sa.Column('inview_ms', BIG, nullable=False),
                    sa.Column('share_ms', sa.Float(), nullable=False),
                    sa.Column('interactions', J, nullable=False),
                    sa.Column('invalid_impressions', sa.Integer(), nullable=False),
                    sa.PrimaryKeyConstraint('hour', 'app', 'placement_key', 'creative_id', 'campaign_id', 'arm'))
    op.create_index(op.f('ix_analytics_ad_hourly_brand_campaign_id'), 'analytics_ad_hourly', ['brand_campaign_id'], unique=False)
    op.create_table('analytics_ad_reach',
                    sa.Column('campaign_id', sa.String(length=36), nullable=False),
                    sa.Column('install', sa.String(length=64), nullable=False),
                    sa.Column('brand_campaign_id', sa.String(length=36), nullable=True),
                    sa.Column('first_at', T, nullable=False),
                    sa.Column('last_at', T, nullable=False),
                    sa.Column('impressions', sa.Integer(), nullable=False),
                    sa.Column('viewable', sa.Integer(), nullable=False),
                    sa.Column('interactions', sa.Integer(), nullable=False),
                    sa.Column('arm', sa.String(length=8), nullable=True),
                    sa.PrimaryKeyConstraint('campaign_id', 'install'))
    op.create_index(op.f('ix_analytics_ad_reach_brand_campaign_id'), 'analytics_ad_reach', ['brand_campaign_id'], unique=False)
    op.create_table('analytics_game_hourly',
                    sa.Column('hour', T, nullable=False),
                    sa.Column('app', sa.String(length=64), nullable=False),
                    *[sa.Column(c, sa.Integer(), nullable=False) for c in ('sessions',)],
                    sa.Column('session_ms', BIG, nullable=False),
                    sa.Column('active_ms', BIG, nullable=False),
                    *[sa.Column(c, sa.Integer(), nullable=False) for c in ('levels_started', 'levels_won', 'levels_lost', 'levels_quit',
                                                                           'runs', 'errors')],
                    sa.Column('load_ms_sum', BIG, nullable=False),
                    sa.Column('load_n', sa.Integer(), nullable=False),
                    sa.Column('fps_sum', sa.Float(), nullable=False),
                    sa.Column('fps_n', sa.Integer(), nullable=False),
                    sa.Column('invalid_events', sa.Integer(), nullable=False),
                    sa.PrimaryKeyConstraint('hour', 'app'))

    op.create_table('creative_tests',
                    sa.Column('id', sa.String(length=36), nullable=False),
                    sa.Column('brand_id', sa.String(length=36), nullable=False),
                    sa.Column('asset_kind', sa.String(length=40), nullable=False),
                    sa.Column('variant', sa.String(length=40), nullable=True),
                    sa.Column('creative_a', sa.String(length=36), nullable=False),
                    sa.Column('creative_b', sa.String(length=36), nullable=False),
                    sa.Column('split', sa.Float(), nullable=False),
                    sa.Column('status', sa.String(length=12), nullable=False),
                    sa.Column('created_by', sa.String(length=254), nullable=False),
                    sa.Column('created_at', T, nullable=False),
                    sa.Column('stopped_at', T, nullable=True),
                    sa.CheckConstraint("status in ('running','stopped')", name='ck_creative_test_status'),
                    sa.ForeignKeyConstraint(['brand_id'], ['brands.id'], ondelete='CASCADE'),
                    sa.ForeignKeyConstraint(['creative_a'], ['creatives.id']),
                    sa.ForeignKeyConstraint(['creative_b'], ['creatives.id']),
                    sa.PrimaryKeyConstraint('id'))
    op.create_index(op.f('ix_creative_tests_brand_id'), 'creative_tests', ['brand_id'], unique=False)
    op.create_table('lift_polls',
                    sa.Column('id', sa.String(length=36), nullable=False),
                    sa.Column('brand_campaign_id', sa.String(length=36), nullable=False),
                    sa.Column('question', sa.String(length=200), nullable=False),
                    sa.Column('options', J, nullable=False),
                    sa.Column('brand_option', sa.Integer(), nullable=False),
                    sa.Column('status', sa.String(length=12), nullable=False),
                    sa.Column('created_at', T, nullable=False),
                    sa.CheckConstraint("status in ('open','closed')", name='ck_lift_poll_status'),
                    sa.ForeignKeyConstraint(['brand_campaign_id'], ['brand_campaigns.id'], ondelete='CASCADE'),
                    sa.PrimaryKeyConstraint('id'))
    op.create_index(op.f('ix_lift_polls_brand_campaign_id'), 'lift_polls', ['brand_campaign_id'], unique=False)
    op.create_table('lift_answers',
                    sa.Column('poll_id', sa.String(length=36), nullable=False),
                    sa.Column('install', sa.String(length=64), nullable=False),
                    sa.Column('arm', sa.String(length=8), nullable=True),
                    sa.Column('answer', sa.Integer(), nullable=True),
                    sa.Column('at', T, nullable=False),
                    sa.ForeignKeyConstraint(['poll_id'], ['lift_polls.id'], ondelete='CASCADE'),
                    sa.PrimaryKeyConstraint('poll_id', 'install'))


def downgrade() -> None:
    op.drop_table('lift_answers')
    op.drop_index(op.f('ix_lift_polls_brand_campaign_id'), table_name='lift_polls')
    op.drop_table('lift_polls')
    op.drop_index(op.f('ix_creative_tests_brand_id'), table_name='creative_tests')
    op.drop_table('creative_tests')
    op.drop_table('analytics_game_hourly')
    op.drop_index(op.f('ix_analytics_ad_reach_brand_campaign_id'), table_name='analytics_ad_reach')
    op.drop_table('analytics_ad_reach')
    op.drop_index(op.f('ix_analytics_ad_hourly_brand_campaign_id'), table_name='analytics_ad_hourly')
    op.drop_table('analytics_ad_hourly')
    op.drop_table('analytics_player_days')
    op.drop_table('analytics_players')
    for ix in ('ix_analytics_events_session', 'ix_analytics_events_install_received', 'ix_analytics_events_event_at', 'ix_analytics_events_app_at'):
        op.drop_index(ix, table_name='analytics_events')
    op.drop_table('analytics_events')
    op.drop_constraint('ck_brand_campaign_holdout', 'brand_campaigns', type_='check')
    for c in ('budget', 'currency', 'price_cpm', 'holdout_pct'):
        op.drop_column('brand_campaigns', c)
