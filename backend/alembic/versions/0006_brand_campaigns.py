"""brand campaigns across games: slot labels, game themes, brands with kits, industry fits

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-13 12:00:00
"""
import json

from alembic import op
import sqlalchemy as sa
import app.db
from sqlalchemy.dialects import postgresql

revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None

J = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql')

# Starting fit table (editable in the dashboard): industry -> slot kinds it suits, game themes it suits best.
FITS = {
    "beverage": (["drink", "product", "banner", "poster"], ["cafe", "party", "food", "sports", "summer"]),
    "fast_food": (["food", "snack", "drink", "banner", "poster"], ["food", "cafe", "party"]),
    "snacks": (["snack", "food", "product", "banner", "poster"], ["party", "food", "arcade"]),
    "sportswear": (["sports_gear", "product", "banner", "poster"], ["sports", "street", "fitness"]),
    "telecom": (["device", "banner", "poster"], ["tech", "city", "arcade"]),
    "electronics": (["device", "product", "banner", "poster"], ["tech", "space", "arcade"]),
    "finance": (["banner", "poster"], []),
    "other": (["banner", "poster"], []),
}


def upgrade() -> None:
    op.create_table('brands',
                    sa.Column('id', sa.String(length=36), nullable=False),
                    sa.Column('name', sa.String(length=120), nullable=False),
                    sa.Column('industry', sa.String(length=40), nullable=False),
                    sa.Column('excluded_app_ids', J, server_default='[]', nullable=False),
                    sa.Column('excluded_labels', J, server_default='[]', nullable=False),
                    sa.Column('notes', sa.Text(), nullable=True),
                    sa.Column('created_at', app.db.UTCDateTime(timezone=True), nullable=False),
                    sa.Column('updated_at', app.db.UTCDateTime(timezone=True), nullable=False),
                    sa.PrimaryKeyConstraint('id'),
                    sa.UniqueConstraint('name'))
    op.create_table('industry_fits',
                           sa.Column('industry', sa.String(length=40), nullable=False),
                           sa.Column('labels', J, server_default='[]', nullable=False),
                           sa.Column('themes', J, server_default='[]', nullable=False),
                           sa.Column('created_at', app.db.UTCDateTime(timezone=True), nullable=False),
                           sa.Column('updated_at', app.db.UTCDateTime(timezone=True), nullable=False),
                           sa.PrimaryKeyConstraint('industry'))
    op.create_table('brand_campaigns',
                    sa.Column('id', sa.String(length=36), nullable=False),
                    sa.Column('brand_id', sa.String(length=36), nullable=False),
                    sa.Column('name', sa.String(length=160), nullable=False),
                    sa.Column('labels', J, nullable=False),
                    sa.Column('app_ids', J, nullable=True),
                    sa.Column('start_time', app.db.UTCDateTime(timezone=True), nullable=True),
                    sa.Column('end_time', app.db.UTCDateTime(timezone=True), nullable=True),
                    sa.Column('priority', sa.Integer(), nullable=False),
                    sa.Column('status', sa.String(length=12), nullable=False),
                    sa.Column('results', J, nullable=False),
                    sa.Column('created_by', sa.String(length=254), nullable=False),
                    sa.Column('created_at', app.db.UTCDateTime(timezone=True), nullable=False),
                    sa.Column('undone_at', app.db.UTCDateTime(timezone=True), nullable=True),
                    sa.Column('undone_by', sa.String(length=254), nullable=True),
                    sa.CheckConstraint("status in ('active','undone')", name='ck_brand_campaign_status'),
                    sa.CheckConstraint('priority between 1 and 100', name='ck_brand_campaign_priority'),
                    sa.ForeignKeyConstraint(['brand_id'], ['brands.id'], ondelete='CASCADE'),
                    sa.PrimaryKeyConstraint('id'))
    op.create_index(op.f('ix_brand_campaigns_brand_id'), 'brand_campaigns', ['brand_id'], unique=False)
    op.add_column('applications', sa.Column('themes', J, server_default='[]', nullable=False))
    op.add_column('placements', sa.Column('labels', J, server_default='[]', nullable=False))
    op.add_column('creatives', sa.Column('brand_id', sa.String(length=36), nullable=True))
    op.add_column('creatives', sa.Column('labels', J, server_default='[]', nullable=False))
    op.create_index(op.f('ix_creatives_brand_id'), 'creatives', ['brand_id'], unique=False)
    op.create_foreign_key('creatives_brand_id_fkey', 'creatives', 'brands', ['brand_id'], ['id'], ondelete='SET NULL')
    op.add_column('campaigns', sa.Column('brand_campaign_id', sa.String(length=36), nullable=True))
    op.create_index(op.f('ix_campaigns_brand_campaign_id'), 'campaigns', ['brand_campaign_id'], unique=False)
    for k, (labels, themes) in FITS.items():
        op.execute(sa.text("INSERT INTO industry_fits (industry, labels, themes, created_at, updated_at) "
                           "VALUES (:i, CAST(:l AS jsonb), CAST(:t AS jsonb), now(), now())")
                   .bindparams(i=k, l=json.dumps(labels), t=json.dumps(themes)))


def downgrade() -> None:
    op.drop_index(op.f('ix_campaigns_brand_campaign_id'), table_name='campaigns')
    op.drop_column('campaigns', 'brand_campaign_id')
    op.drop_constraint('creatives_brand_id_fkey', 'creatives', type_='foreignkey')
    op.drop_index(op.f('ix_creatives_brand_id'), table_name='creatives')
    op.drop_column('creatives', 'labels')
    op.drop_column('creatives', 'brand_id')
    op.drop_column('placements', 'labels')
    op.drop_column('applications', 'themes')
    op.drop_index(op.f('ix_brand_campaigns_brand_id'), table_name='brand_campaigns')
    op.drop_table('brand_campaigns')
    op.drop_table('industry_fits')
    op.drop_table('brands')
