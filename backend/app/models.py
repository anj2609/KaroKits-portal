import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (JSON, BigInteger, Boolean, CheckConstraint, Date, Float, ForeignKey, Index, Integer, Numeric, String, Text,
                        UniqueConstraint)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from . import clock
from .db import Base, UTCDateTime

Json = JSON().with_variant(JSONB(), "postgresql")
ASSET_TYPES = ("product_image", "illustration", "texture", "sprite", "background", "banner", "promotional_card", "sticker", "theme_artwork")
FORMATS = ("png", "jpeg", "webp")
ROLES = ("viewer", "editor", "admin")
# What an ad slot shows, for brand campaigns across games. Backgrounds are never ad slots.
SLOT_LABELS = ("drink", "food", "snack", "sports_gear", "device", "product", "banner", "poster")


def _id() -> str:
    return str(uuid.uuid4())


def _now() -> datetime:
    return clock.now()


class Stamped:
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now, onupdate=_now)


class User(Base, Stamped):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    role: Mapped[str] = mapped_column(String(16), default="viewer")
    password_hash: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    __table_args__ = (CheckConstraint("role in ('viewer','editor','admin')", name="ck_user_role"),)


class Application(Base, Stamped):
    __tablename__ = "applications"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    app_key: Mapped[str] = mapped_column(String(64), unique=True, index=True)  # the public "application ID" the app uses
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    category: Mapped[str | None] = mapped_column(String(60), nullable=True)  # optional label, never used for logic
    platform: Mapped[str] = mapped_column(String(40), default="flutter")
    integration_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    runtime_key_hash: Mapped[str] = mapped_column(String(64))
    runtime_key_prefix: Mapped[str] = mapped_column(String(12))
    config_version: Mapped[int] = mapped_column(Integer, default=1)
    config_snapshot_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    last_seen_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    themes: Mapped[list] = mapped_column(Json, default=list, server_default="[]")  # what the game is about: cafe, party, sports...

    placements: Mapped[list["Placement"]] = relationship(back_populates="application", cascade="all, delete-orphan")


class Placement(Base, Stamped):
    __tablename__ = "placements"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), index=True)
    placement_key: Mapped[str] = mapped_column(String(120))
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    supported_asset_types: Mapped[list] = mapped_column(Json, default=list)
    supported_formats: Mapped[list] = mapped_column(Json, default=lambda: list(FORMATS))
    aspect_ratio: Mapped[float | None] = mapped_column(Float, nullable=True)
    aspect_tolerance: Mapped[float] = mapped_column(Float, default=0.05)
    min_width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    min_height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_file_size_bytes: Mapped[int] = mapped_column(Integer, default=2 * 1024 * 1024)
    requires_transparency: Mapped[bool] = mapped_column(Boolean, default=False)
    render: Mapped[dict] = mapped_column(Json, default=dict)
    fallback: Mapped[dict] = mapped_column(Json, default=dict)  # {kind, ref, storage_key?}: the app's own default asset
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # How the app draws it. "widget": an AdForgeImage the developer placed there. "asset": one of the app's own bundled
    # pictures, "remote": a picture the app loads from a web address; both found by scanning the app's project zip and
    # swapped by AdForge wherever the app loads asset_path (the bundled path, or the web address). "sprite": a named sprite
    # in a game (asset_path is its key, e.g. "brick0"), listed in the game's adforge-game.json; the ad replaces it.
    integration: Mapped[str] = mapped_column(String(12), default="widget", server_default="widget")
    asset_path: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    variants: Mapped[list] = mapped_column(Json, default=list, server_default="[]")  # [{scale, width, height}] as shipped in the app
    labels: Mapped[list] = mapped_column(Json, default=list, server_default="[]")  # what it shows (SLOT_LABELS), for brand campaigns
    # The asset type it is (AssetKind.key: balloon, lantern, banner...): a brand's picture of that type goes into it exactly.
    asset_kind: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    variant: Mapped[str | None] = mapped_column(String(40), nullable=True)  # which one of a set: "red" lantern, "1" brick
    part: Mapped[str | None] = mapped_column(String(20), nullable=True)  # a part of the whole (left half, cracked): same picture, cut

    application: Mapped[Application] = relationship(back_populates="placements")
    __table_args__ = (
        UniqueConstraint("application_id", "placement_key", name="uq_placement_app_key"),
        CheckConstraint("integration in ('widget','asset','remote','sprite')", name="ck_placement_integration"),
        Index("uq_placement_asset_path", "application_id", "asset_path", unique=True, postgresql_where="asset_path is not null",
              sqlite_where="asset_path is not null"),
    )


class Creative(Base, Stamped):
    __tablename__ = "creatives"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    family_id: Mapped[str] = mapped_column(String(36), index=True, default=_id)  # all versions of one creative share this
    version: Mapped[int] = mapped_column(Integer, default=1)
    name: Mapped[str] = mapped_column(String(160))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    advertiser: Mapped[str] = mapped_column(String(120), index=True)
    product_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    asset_type: Mapped[str] = mapped_column(String(32))
    storage_key: Mapped[str] = mapped_column(String(200))
    thumbnail_key: Mapped[str] = mapped_column(String(200))
    file_format: Mapped[str] = mapped_column(String(8))
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    file_size: Mapped[int] = mapped_column(Integer)
    has_transparency: Mapped[bool] = mapped_column(Boolean, default=False)
    sha256: Mapped[str] = mapped_column(String(64))
    approval_status: Mapped[str] = mapped_column(String(16), default="pending")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    destination_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    uploaded_by: Mapped[str | None] = mapped_column(String(254), nullable=True)
    brand_id: Mapped[str | None] = mapped_column(ForeignKey("brands.id", ondelete="SET NULL"), nullable=True, index=True)
    labels: Mapped[list] = mapped_column(Json, default=list, server_default="[]")  # the slot kinds this brand picture can fill
    asset_kind: Mapped[str | None] = mapped_column(String(40), nullable=True)  # a brand-kit picture of this asset type...
    variant: Mapped[str | None] = mapped_column(String(40), nullable=True)  # ...and this variant of it ("red"), or the only one
    __table_args__ = (
        UniqueConstraint("family_id", "version", name="uq_creative_family_version"),
        CheckConstraint("approval_status in ('pending','approved','rejected')", name="ck_creative_approval"),
        Index("ix_creatives_filter", "approval_status", "asset_type"),
    )


CAMPAIGN_STORED = ("draft", "pending_approval", "approved", "paused", "rejected", "expired")


class Campaign(Base, Stamped):
    __tablename__ = "campaigns"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(160))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    advertiser: Mapped[str] = mapped_column(String(120))
    start_time: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    end_time: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    timezone: Mapped[str] = mapped_column(String(64), default="UTC")  # how people read the times; stored as UTC
    status: Mapped[str] = mapped_column(String(20), default="draft")
    priority: Mapped[int] = mapped_column(Integer, default=5)
    is_direct: Mapped[bool] = mapped_column(Boolean, default=False)  # created by a one-click assignment
    last_effective_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    created_by: Mapped[str | None] = mapped_column(String(254), nullable=True)
    brand_campaign_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)  # its game's share of a brand campaign

    assignments: Mapped[list["Assignment"]] = relationship(back_populates="campaign")
    __table_args__ = (
        CheckConstraint("end_time is null or start_time is null or end_time > start_time", name="ck_campaign_window"),
        CheckConstraint("priority between 1 and 100", name="ck_campaign_priority"),
        CheckConstraint("status in ('draft','pending_approval','approved','paused','rejected','expired')", name="ck_campaign_status"),
        Index("ix_campaigns_app_status", "application_id", "status"),
    )


class Assignment(Base, Stamped):
    __tablename__ = "assignments"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), index=True)
    campaign_id: Mapped[str] = mapped_column(ForeignKey("campaigns.id", ondelete="CASCADE"))
    placement_id: Mapped[str] = mapped_column(ForeignKey("placements.id", ondelete="CASCADE"))
    creative_id: Mapped[str] = mapped_column(ForeignKey("creatives.id"))
    status: Mapped[str] = mapped_column(String(12), default="active")  # active | removed
    removed_reason: Mapped[str | None] = mapped_column(String(20), nullable=True)  # removed | replaced | rolled_back
    previous_creative_id: Mapped[str | None] = mapped_column(ForeignKey("creatives.id"), nullable=True)
    replaced_assignment_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    bulk_operation_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    created_by: Mapped[str | None] = mapped_column(String(254), nullable=True)
    removed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    removed_by: Mapped[str | None] = mapped_column(String(254), nullable=True)

    campaign: Mapped[Campaign] = relationship(back_populates="assignments")
    placement: Mapped[Placement] = relationship()
    creative: Mapped[Creative] = relationship(foreign_keys=[creative_id])
    __table_args__ = (
        # one live row per campaign and placement; removed rows stay as history
        Index("uq_assignment_live", "campaign_id", "placement_id", unique=True,
              postgresql_where="status = 'active'", sqlite_where="status = 'active'"),
        Index("ix_assignments_placement", "placement_id", "status"),
        CheckConstraint("status in ('active','removed')", name="ck_assignment_status"),
    )


class ApprovalRecord(Base):
    __tablename__ = "approval_records"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    subject_type: Mapped[str] = mapped_column(String(16))  # creative | campaign
    subject_id: Mapped[str] = mapped_column(String(36), index=True)
    decision: Mapped[str] = mapped_column(String(16))  # submitted | approved | rejected
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_by: Mapped[str] = mapped_column(String(254))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)


class BulkOperation(Base):
    __tablename__ = "bulk_operations"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), index=True)
    operation_type: Mapped[str] = mapped_column(String(24), default="assign")
    creative_id: Mapped[str | None] = mapped_column(ForeignKey("creatives.id"), nullable=True)
    campaign_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    mode: Mapped[str] = mapped_column(String(20), default="all_or_nothing")
    status: Mapped[str] = mapped_column(String(16), default="applied")  # applied | partial | failed | rolled_back
    results: Mapped[list] = mapped_column(Json, default=list)
    created_by: Mapped[str] = mapped_column(String(254))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)
    rolled_back_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    rolled_back_by: Mapped[str | None] = mapped_column(String(254), nullable=True)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True, autoincrement=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now, index=True)
    actor_email: Mapped[str] = mapped_column(String(254))
    action: Mapped[str] = mapped_column(String(48), index=True)
    resource_type: Mapped[str] = mapped_column(String(24))
    resource_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    application_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    placement_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    campaign_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    bulk_operation_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    outcome: Mapped[str] = mapped_column(String(10), default="success")
    detail: Mapped[dict | None] = mapped_column(Json, nullable=True)


class AssetScan(Base):
    """What was found in an uploaded project zip. The zip itself is never stored; only previews and findings are kept."""
    __tablename__ = "asset_scans"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), index=True)
    file_name: Mapped[str] = mapped_column(String(255))
    project_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    summary: Mapped[dict] = mapped_column(Json, default=dict)
    assets: Mapped[list] = mapped_column(Json, default=list)
    warnings: Mapped[list] = mapped_column(Json, default=list)
    created_by: Mapped[str] = mapped_column(String(254))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)


class Brand(Base, Stamped):
    """A company that advertises. Its kit is its creatives (Creative.brand_id), each labelled with the slot kinds it fills."""
    __tablename__ = "brands"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    industry: Mapped[str] = mapped_column(String(40))
    excluded_app_ids: Mapped[list] = mapped_column(Json, default=list, server_default="[]")  # brand safety: never in these games
    excluded_labels: Mapped[list] = mapped_column(Json, default=list, server_default="[]")  # ...or in these slot kinds
    excluded_kinds: Mapped[list] = mapped_column(Json, default=list, server_default="[]")  # ...or in these asset types
    also_covers: Mapped[list] = mapped_column(Json, default=list, server_default="[]")  # asset types outside its industry it also supplies
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    colours: Mapped[list] = mapped_column(Json, default=list, server_default="[]")  # brand colours (#rrggbb), a reference for makers
    logo_creative_id: Mapped[str | None] = mapped_column(String(36), nullable=True)  # the brand's logo, a reference only


class IndustryFit(Base, Stamped):
    """Which slot kinds suit an industry, and which game themes suit it best. Editable; new industries are new rows."""
    __tablename__ = "industry_fits"
    industry: Mapped[str] = mapped_column(String(40), primary_key=True)
    labels: Mapped[list] = mapped_column(Json, default=list, server_default="[]")
    themes: Mapped[list] = mapped_column(Json, default=list, server_default="[]")
    name: Mapped[str | None] = mapped_column(String(80), nullable=True)
    asset_kinds: Mapped[list] = mapped_column(Json, default=list, server_default="[]")  # the product types it can supply
    sensitive: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")  # placed nowhere until edited


class AssetKind(Base, Stamped):
    """One kind of picture a game slot can need (app/catalogue.py explains the fields). The rows of every brand's checklist."""
    __tablename__ = "asset_kinds"
    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    shape: Mapped[str] = mapped_column(String(12))
    role: Mapped[str] = mapped_column(String(16))
    universal: Mapped[bool] = mapped_column(Boolean, default=False)
    category: Mapped[str | None] = mapped_column(String(255), nullable=True)
    max_variants: Mapped[int] = mapped_column(Integer, default=1)
    hint: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    __table_args__ = (
        CheckConstraint("shape in ('round','outline','rect')", name="ck_asset_kind_shape"),
        CheckConstraint("role in ('play_piece','reward','power_up','equipment','prop','surface')", name="ck_asset_kind_role"),
    )


class BrandCampaign(Base):
    """One brand across many games at once. It owns one ordinary campaign per game it reached (Campaign.brand_campaign_id);
    results record, per slot, the assignment it made and the ones it replaced, so undo puts everything back."""
    __tablename__ = "brand_campaigns"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    brand_id: Mapped[str] = mapped_column(ForeignKey("brands.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(160))
    labels: Mapped[list] = mapped_column(Json, default=list)
    asset_kinds: Mapped[list | None] = mapped_column(Json, nullable=True)  # None = every asset type the brand has pictures of
    app_ids: Mapped[list | None] = mapped_column(Json, nullable=True)  # None = every game, and new games join automatically
    start_time: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    end_time: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    priority: Mapped[int] = mapped_column(Integer, default=50)
    status: Mapped[str] = mapped_column(String(12), default="active")
    results: Mapped[list] = mapped_column(Json, default=list)
    created_by: Mapped[str] = mapped_column(String(254))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)
    undone_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    undone_by: Mapped[str | None] = mapped_column(String(254), nullable=True)
    # brand lift: this share of players (0-50%) keeps the game's own picture, so exposed and unexposed can be compared
    holdout_pct: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    price_cpm: Mapped[Decimal | None] = mapped_column(Numeric(12, 4), nullable=True)  # per 1,000 impressions, for the economics
    currency: Mapped[str | None] = mapped_column(String(3), nullable=True)
    budget: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    __table_args__ = (
        CheckConstraint("status in ('active','undone')", name="ck_brand_campaign_status"),
        CheckConstraint("holdout_pct between 0 and 50", name="ck_brand_campaign_holdout"),
        CheckConstraint("priority between 1 and 100", name="ck_brand_campaign_priority"),
    )


# ---------- analytics (docs/analytics-spec.md) ----------
_Big = BigInteger().with_variant(Integer, "sqlite")


class AnalyticsEvent(Base):
    """Every event as it arrived (kept 90 days), for the breakdowns the rollups can't answer. Never an IP address.
    invalid holds the reason an event is not counted (automation, emulator...), or null."""
    __tablename__ = "analytics_events"
    id: Mapped[int] = mapped_column(_Big, primary_key=True, autoincrement=True)
    at: Mapped[datetime] = mapped_column(UTCDateTime)
    received_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)
    app: Mapped[str] = mapped_column(String(64))  # an application's app_key, or "game-hub"
    install: Mapped[str | None] = mapped_column(String(64), nullable=True)
    session: Mapped[str | None] = mapped_column(String(64), nullable=True)
    event: Mapped[str] = mapped_column(String(24))
    country: Mapped[str | None] = mapped_column(String(2), nullable=True)
    country_approx: Mapped[bool] = mapped_column(Boolean, default=False)
    os: Mapped[str | None] = mapped_column(String(20), nullable=True)
    device_class: Mapped[str | None] = mapped_column(String(12), nullable=True)
    game_version: Mapped[str | None] = mapped_column(String(40), nullable=True)
    props: Mapped[dict] = mapped_column(Json, default=dict)
    invalid: Mapped[str | None] = mapped_column(String(16), nullable=True)
    __table_args__ = (
        Index("ix_analytics_events_app_at", "app", "at"),
        Index("ix_analytics_events_event_at", "event", "at"),
        Index("ix_analytics_events_install_received", "install", "received_at"),  # the flood check
        Index("ix_analytics_events_session", "session"),  # a session's previous flush (the impossible in-view check)
    )


class AnalyticsPlayer(Base):
    __tablename__ = "analytics_players"
    app: Mapped[str] = mapped_column(String(64), primary_key=True)
    install: Mapped[str] = mapped_column(String(64), primary_key=True)
    first_day: Mapped[date] = mapped_column(Date)
    last_day: Mapped[date] = mapped_column(Date)
    active_days: Mapped[int] = mapped_column(Integer, default=0)
    country: Mapped[str | None] = mapped_column(String(2), nullable=True)
    device_class: Mapped[str | None] = mapped_column(String(12), nullable=True)
    os: Mapped[str | None] = mapped_column(String(20), nullable=True)


class AnalyticsPlayerDay(Base):
    """One row per player per day they played (kept 400 days): DAU, MAU, retention."""
    __tablename__ = "analytics_player_days"
    app: Mapped[str] = mapped_column(String(64), primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    install: Mapped[str] = mapped_column(String(64), primary_key=True)
    sessions: Mapped[int] = mapped_column(Integer, default=0)
    active_ms: Mapped[int] = mapped_column(_Big, default=0)


class AnalyticsAdHourly(Base):
    """Ad exposure per hour and slot. Key columns are never null: "" stands for none (no arm, no campaign)."""
    __tablename__ = "analytics_ad_hourly"
    hour: Mapped[datetime] = mapped_column(UTCDateTime, primary_key=True)
    app: Mapped[str] = mapped_column(String(64), primary_key=True)
    placement_key: Mapped[str] = mapped_column(String(120), primary_key=True)
    creative_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    campaign_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    arm: Mapped[str] = mapped_column(String(8), primary_key=True)
    brand_campaign_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    impressions: Mapped[int] = mapped_column(Integer, default=0)
    measured: Mapped[int] = mapped_column(Integer, default=0)
    viewable: Mapped[int] = mapped_column(Integer, default=0)
    inview_ms: Mapped[int] = mapped_column(_Big, default=0)
    share_ms: Mapped[float] = mapped_column(Float, default=0)
    interactions: Mapped[dict] = mapped_column(Json, default=dict)
    invalid_impressions: Mapped[int] = mapped_column(Integer, default=0)


class AnalyticsAdReach(Base):
    """Who saw a campaign (per install): reach, frequency, and whom a brand-lift poll may ask."""
    __tablename__ = "analytics_ad_reach"
    campaign_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    install: Mapped[str] = mapped_column(String(64), primary_key=True)
    brand_campaign_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    first_at: Mapped[datetime] = mapped_column(UTCDateTime)
    last_at: Mapped[datetime] = mapped_column(UTCDateTime)
    impressions: Mapped[int] = mapped_column(Integer, default=0)
    viewable: Mapped[int] = mapped_column(Integer, default=0)
    interactions: Mapped[int] = mapped_column(Integer, default=0)
    arm: Mapped[str | None] = mapped_column(String(8), nullable=True)


class AnalyticsGameHourly(Base):
    __tablename__ = "analytics_game_hourly"
    hour: Mapped[datetime] = mapped_column(UTCDateTime, primary_key=True)
    app: Mapped[str] = mapped_column(String(64), primary_key=True)
    sessions: Mapped[int] = mapped_column(Integer, default=0)
    session_ms: Mapped[int] = mapped_column(_Big, default=0)
    active_ms: Mapped[int] = mapped_column(_Big, default=0)
    levels_started: Mapped[int] = mapped_column(Integer, default=0)
    levels_won: Mapped[int] = mapped_column(Integer, default=0)
    levels_lost: Mapped[int] = mapped_column(Integer, default=0)
    levels_quit: Mapped[int] = mapped_column(Integer, default=0)
    runs: Mapped[int] = mapped_column(Integer, default=0)
    errors: Mapped[int] = mapped_column(Integer, default=0)
    load_ms_sum: Mapped[int] = mapped_column(_Big, default=0)
    load_n: Mapped[int] = mapped_column(Integer, default=0)
    fps_sum: Mapped[float] = mapped_column(Float, default=0)
    fps_n: Mapped[int] = mapped_column(Integer, default=0)
    invalid_events: Mapped[int] = mapped_column(Integer, default=0)


class CreativeTest(Base):
    """A picture test: picture B against the brand's current picture A for one checklist box, split between players."""
    __tablename__ = "creative_tests"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    brand_id: Mapped[str] = mapped_column(ForeignKey("brands.id", ondelete="CASCADE"), index=True)
    asset_kind: Mapped[str] = mapped_column(String(40))
    variant: Mapped[str | None] = mapped_column(String(40), nullable=True)
    creative_a: Mapped[str] = mapped_column(ForeignKey("creatives.id"))
    creative_b: Mapped[str] = mapped_column(ForeignKey("creatives.id"))
    split: Mapped[float] = mapped_column(Float, default=0.5)
    status: Mapped[str] = mapped_column(String(12), default="running")
    created_by: Mapped[str] = mapped_column(String(254))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)
    stopped_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    __table_args__ = (CheckConstraint("status in ('running','stopped')", name="ck_creative_test_status"),)


class LiftPoll(Base):
    __tablename__ = "lift_polls"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    brand_campaign_id: Mapped[str] = mapped_column(ForeignKey("brand_campaigns.id", ondelete="CASCADE"), index=True)
    question: Mapped[str] = mapped_column(String(200))
    options: Mapped[list] = mapped_column(Json, default=list)
    brand_option: Mapped[int] = mapped_column(Integer)  # the index of the option that names the brand
    status: Mapped[str] = mapped_column(String(12), default="open")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)
    __table_args__ = (CheckConstraint("status in ('open','closed')", name="ck_lift_poll_status"),)


class LiftAnswer(Base):
    """One answer per install and poll. answer is null when the player skipped it (they are not asked again)."""
    __tablename__ = "lift_answers"
    poll_id: Mapped[str] = mapped_column(ForeignKey("lift_polls.id", ondelete="CASCADE"), primary_key=True)
    install: Mapped[str] = mapped_column(String(64), primary_key=True)
    arm: Mapped[str | None] = mapped_column(String(8), nullable=True)
    answer: Mapped[int | None] = mapped_column(Integer, nullable=True)
    at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)


# ---------- game idea research (docs/ideas-spec.md §9) ----------
RESEARCH_STATUSES = ("queued", "collecting", "mechanics", "ideas", "scoring", "done", "failed")
IDEA_STATUSES = ("candidate", "top", "picked", "rejected", "own")


class ResearchRun(Base):
    """One research run: collection (code), mechanics and ideas (Claude), checks and score (code). Its files live in
    folder; log_path is the Claude run's stream-json log when AdForge started it (pid is that process)."""
    __tablename__ = "research_runs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    status: Mapped[str] = mapped_column(String(12), default="queued")
    focus: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_by: Mapped[str] = mapped_column(String(254), default="")
    started_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now, onupdate=_now)
    step: Mapped[str | None] = mapped_column(String(20), nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    folder: Mapped[str] = mapped_column(String(1024))
    sources: Mapped[list] = mapped_column(Json, default=list)
    counts: Mapped[dict] = mapped_column(Json, default=dict)
    log_path: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    pid: Mapped[int | None] = mapped_column(Integer, nullable=True)
    __table_args__ = (CheckConstraint("status in ('queued','collecting','mechanics','ideas','scoring','done','failed')",
                                      name="ck_research_run_status"),
                      Index("ix_research_runs_started", "started_at"))


class ResearchChartRank(Base):
    """A run's store chart positions, so the next run can tell what is new or climbing (and rating counts, a growth proxy).
    store: apple (App Store) or play (Google Play); a rank is only ever compared with the same store's chart."""
    __tablename__ = "research_chart_ranks"
    id: Mapped[int] = mapped_column(_Big, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("research_runs.id", ondelete="CASCADE"), index=True)
    store: Mapped[str] = mapped_column(String(8), default="apple", server_default="apple")
    country: Mapped[str] = mapped_column(String(2))
    chart: Mapped[str] = mapped_column(String(12))  # free | grossing | new | lookup (rating count only)
    genre: Mapped[str] = mapped_column(String(8))
    app_id: Mapped[str] = mapped_column(String(160), index=True)  # Google Play ids are package names (com.studio.game...)
    name: Mapped[str] = mapped_column(String(300))
    rank: Mapped[int] = mapped_column(Integer)
    release_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    rating_count: Mapped[int | None] = mapped_column(Integer, nullable=True)


class GameIdea(Base):
    """A scored idea from a run (run_id) or one of our own (run_id null). data is the idea as written; evidence holds its
    why_now and similar games resolved against the run's signals when it was checked."""
    __tablename__ = "game_ideas"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    run_id: Mapped[str | None] = mapped_column(ForeignKey("research_runs.id", ondelete="CASCADE"), nullable=True, index=True)
    rank: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(12), default="candidate")
    title: Mapped[str] = mapped_column(String(200))
    data: Mapped[dict] = mapped_column(Json, default=dict)
    evidence: Mapped[dict] = mapped_column(Json, default=dict)
    checks: Mapped[dict] = mapped_column(Json, default=dict)
    passed: Mapped[bool] = mapped_column(Boolean, default=False)
    score: Mapped[float] = mapped_column(Float, default=0)
    breakdown: Mapped[dict] = mapped_column(Json, default=dict)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)
    decided_by: Mapped[str | None] = mapped_column(String(254), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    __table_args__ = (CheckConstraint("status in ('candidate','top','picked','rejected','own')", name="ck_game_idea_status"),
                      CheckConstraint("rank is null or rank between 1 and 5", name="ck_game_idea_rank"),
                      Index("ix_game_ideas_status", "status"))


class StudioBuild(Base):
    """One studio build: `claude -p "/make-game requests/<game_id>.json"` in the studio folder, started from an idea
    (docs/studio-spec.md). log_path is its stream-json log (the factory floor is read from it); pid is that process."""
    __tablename__ = "studio_builds"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    game_id: Mapped[str] = mapped_column(String(40), index=True)
    title: Mapped[str] = mapped_column(String(200))
    idea_id: Mapped[str | None] = mapped_column(ForeignKey("game_ideas.id", ondelete="SET NULL"), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(12), default="queued")
    started_by: Mapped[str] = mapped_column(String(254), default="")
    started_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now, onupdate=_now)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    request: Mapped[dict] = mapped_column(Json, default=dict)
    log_path: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    pid: Mapped[int | None] = mapped_column(Integer, nullable=True)
    __table_args__ = (CheckConstraint("status in ('queued','building','done','failed','stopped')", name="ck_studio_build_status"),
                      Index("ix_studio_builds_started", "started_at"))


class StoreDay(Base):
    """One day of the Game Hub's official store numbers (services/stores.py), for one store and one country ('' = the
    whole store). Imports overwrite a day, since the stores revise their recent days. A count the store does not
    report is null (Google Play has no redownloads, the App Store no uninstalls or active devices)."""
    __tablename__ = "store_days"
    store: Mapped[str] = mapped_column(String(16), primary_key=True)  # play | app_store
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    country: Mapped[str] = mapped_column(String(8), primary_key=True, default="")
    downloads: Mapped[int | None] = mapped_column(Integer, nullable=True)
    redownloads: Mapped[int | None] = mapped_column(Integer, nullable=True)
    updates: Mapped[int | None] = mapped_column(Integer, nullable=True)
    uninstalls: Mapped[int | None] = mapped_column(Integer, nullable=True)
    active_devices: Mapped[int | None] = mapped_column(Integer, nullable=True)
    imported_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)
    __table_args__ = (CheckConstraint("store in ('play','app_store')", name="ck_store_day_store"),)


class StoreImport(Base):
    """The last import from each store: when, whether it worked, and what it said."""
    __tablename__ = "store_imports"
    store: Mapped[str] = mapped_column(String(16), primary_key=True)
    at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)
    ok: Mapped[bool] = mapped_column(Boolean, default=False)
    message: Mapped[str] = mapped_column(Text, default="")
    last_ok_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)


class HubGame(Base, Stamped):
    """A game published to the Game Hub from AdForge: the hub lists it and downloads its zip the first time it is
    played, so a new game (or a new build of one) reaches players without a store release. One row per game; publishing
    again replaces the package. The zip and icon are stored like images (storage keys `hub/<sha256>.zip|png`)."""
    __tablename__ = "hub_games"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_id)
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), unique=True)
    app_key: Mapped[str] = mapped_column(String(64), unique=True)  # the hub game id is the AdForge application ID
    title: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text, default="")
    version: Mapped[str] = mapped_column(String(64))  # the packaged build's content hash (tool/sync_games.dart)
    entry: Mapped[str] = mapped_column(String(200), default="index.html")
    port: Mapped[int] = mapped_column(Integer)  # the game's fixed web origin in the hub; never changes once shipped
    orientation: Mapped[str] = mapped_column(String(12), default="portrait")
    color: Mapped[str] = mapped_column(String(9), default="#7C4DFF")
    package_key: Mapped[str] = mapped_column(String(80))
    package_sha256: Mapped[str] = mapped_column(String(64))
    package_bytes: Mapped[int] = mapped_column(Integer)
    icon_key: Mapped[str | None] = mapped_column(String(80), nullable=True)
    published: Mapped[bool] = mapped_column(Boolean, default=True)
    published_at: Mapped[datetime] = mapped_column(UTCDateTime, default=_now)
    published_by: Mapped[str] = mapped_column(String(254), default="")
    __table_args__ = (CheckConstraint("orientation in ('portrait','landscape','any')", name="ck_hub_game_orientation"),)
