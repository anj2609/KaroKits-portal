"""asset type catalogue: asset_kinds table, an asset type (and variant, part) on slots and brand pictures, industries
that list the asset types they supply, brand colours and logo, brand campaigns by asset type

Revision ID: 0007
Revises: 0006
Create Date: 2026-11-14 10:00:00
"""
import json

from alembic import op
import sqlalchemy as sa
import app.db
from sqlalchemy.dialects import postgresql

from app.catalogue import INDUSTRIES, KINDS

revision = '0007'
down_revision = '0006'
branch_labels = None
depends_on = None

J = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql')


def upgrade() -> None:
    op.create_table('asset_kinds',
                    sa.Column('key', sa.String(length=40), nullable=False),
                    sa.Column('name', sa.String(length=80), nullable=False),
                    sa.Column('width', sa.Integer(), nullable=False),
                    sa.Column('height', sa.Integer(), nullable=False),
                    sa.Column('shape', sa.String(length=12), nullable=False),
                    sa.Column('role', sa.String(length=16), nullable=False),
                    sa.Column('universal', sa.Boolean(), nullable=False),
                    sa.Column('category', sa.String(length=255), nullable=True),
                    sa.Column('max_variants', sa.Integer(), nullable=False),
                    sa.Column('hint', sa.Text(), nullable=True),
                    sa.Column('is_active', sa.Boolean(), nullable=False),
                    sa.Column('created_at', app.db.UTCDateTime(timezone=True), nullable=False),
                    sa.Column('updated_at', app.db.UTCDateTime(timezone=True), nullable=False),
                    sa.CheckConstraint("shape in ('round','outline','rect')", name='ck_asset_kind_shape'),
                    sa.CheckConstraint("role in ('play_piece','reward','power_up','equipment','prop','surface')", name='ck_asset_kind_role'),
                    sa.PrimaryKeyConstraint('key'))
    op.add_column('placements', sa.Column('asset_kind', sa.String(length=40), nullable=True))
    op.add_column('placements', sa.Column('variant', sa.String(length=40), nullable=True))
    op.add_column('placements', sa.Column('part', sa.String(length=20), nullable=True))
    op.create_index(op.f('ix_placements_asset_kind'), 'placements', ['asset_kind'], unique=False)
    op.add_column('creatives', sa.Column('asset_kind', sa.String(length=40), nullable=True))
    op.add_column('creatives', sa.Column('variant', sa.String(length=40), nullable=True))
    op.add_column('brands', sa.Column('excluded_kinds', J, server_default='[]', nullable=False))
    op.add_column('brands', sa.Column('colours', J, server_default='[]', nullable=False))
    op.add_column('brands', sa.Column('logo_creative_id', sa.String(length=36), nullable=True))
    op.add_column('industry_fits', sa.Column('name', sa.String(length=80), nullable=True))
    op.add_column('industry_fits', sa.Column('asset_kinds', J, server_default='[]', nullable=False))
    op.add_column('industry_fits', sa.Column('sensitive', sa.Boolean(), server_default='false', nullable=False))
    op.add_column('brand_campaigns', sa.Column('asset_kinds', J, nullable=True))

    for k in KINDS:
        op.execute(sa.text("INSERT INTO asset_kinds (key, name, width, height, shape, role, universal, category, max_variants, hint, "
                           "is_active, created_at, updated_at) VALUES (:key, :name, :width, :height, :shape, :role, :universal, "
                           ":category, :max_variants, :hint, true, now(), now())").bindparams(**k))
    for i in INDUSTRIES:
        op.execute(sa.text("INSERT INTO industry_fits (industry, name, labels, themes, asset_kinds, sensitive, created_at, updated_at) "
                           "VALUES (:k, :n, '[]'::jsonb, CAST(:t AS jsonb), CAST(:a AS jsonb), :s, now(), now()) "
                           "ON CONFLICT (industry) DO UPDATE SET name = EXCLUDED.name, asset_kinds = EXCLUDED.asset_kinds, "
                           "sensitive = EXCLUDED.sensitive")
                   .bindparams(k=i["key"], n=i["name"], t=json.dumps(i["themes"]), a=json.dumps(i["asset_kinds"]), s=i["sensitive"]))
    # the old starting industries, kept for brands that use them, mapped onto the asset types they supply
    old = {"beverage": ["drink_can", "drink_bottle", "cup", "juice_box"], "fast_food": ["burger", "pizza", "fries", "cup", "drink_can"],
           "snacks": ["candy", "chocolate_bar", "snack_bag", "cookie"], "electronics": ["phone", "headphones", "laptop", "game_controller"],
           "finance": ["payment_card", "coin"]}
    names = {"beverage": "Beverages", "fast_food": "Fast food", "snacks": "Snacks", "electronics": "Electronics", "finance": "Finance"}
    for k, kinds in old.items():
        op.execute(sa.text("UPDATE industry_fits SET asset_kinds = CAST(:a AS jsonb), name = COALESCE(name, :n) WHERE industry = :k")
                   .bindparams(k=k, a=json.dumps(kinds), n=names[k]))


def downgrade() -> None:
    op.drop_column('brand_campaigns', 'asset_kinds')
    op.drop_column('industry_fits', 'sensitive')
    op.drop_column('industry_fits', 'asset_kinds')
    op.drop_column('industry_fits', 'name')
    op.drop_column('brands', 'logo_creative_id')
    op.drop_column('brands', 'colours')
    op.drop_column('brands', 'excluded_kinds')
    op.drop_column('creatives', 'variant')
    op.drop_column('creatives', 'asset_kind')
    op.drop_index(op.f('ix_placements_asset_kind'), table_name='placements')
    op.drop_column('placements', 'part')
    op.drop_column('placements', 'variant')
    op.drop_column('placements', 'asset_kind')
    op.drop_table('asset_kinds')
