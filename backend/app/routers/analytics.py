"""Analytics for the dashboard (docs/analytics-spec.md §3, §5): picture tests, brand-lift polls, a brand campaign's
measurement settings, and the reports. Reading needs the viewer role; changing anything needs an editor."""
from datetime import date, timedelta
from types import SimpleNamespace

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import clock
from ..config import get_settings
from ..db import get_db
from ..errors import ApiError, conflict, not_found
from ..models import Application, Assignment, BrandCampaign, Creative, CreativeTest, LiftAnswer, LiftPoll, Placement, User
from ..schemas import BrandCampaignMeasureIn, BrandCampaignOut, PollIn
from ..security import require
from ..services import audit, creatives as creative_svc, kinds as kinds_svc, reports, stores
from ..services.analytics import HUB
from .brands import _brand, _read
from .deps import base_url, get_app, touch

router = APIRouter(prefix="/api/v1/admin", tags=["analytics"])


def _range(frm: date | None, to: date | None) -> tuple[date, date]:
    to = to or clock.now().date()
    frm = frm or to - timedelta(days=29)
    if frm > to:
        raise ApiError(422, "bad_range", "from must be on or before to")
    if (to - frm).days > 400:
        raise ApiError(422, "bad_range", "At most 400 days at a time")
    return frm, to


def _bc(db: Session, ref: str) -> BrandCampaign:
    bc = db.get(BrandCampaign, ref)
    if bc is None:
        raise not_found("brand campaign")
    return bc


def _apps_showing(db: Session, creative_id: str) -> set[str]:
    return set(db.scalars(select(Assignment.application_id).where(Assignment.creative_id == creative_id, Assignment.status == "active")))


# ---------- picture tests ----------
def _test_out(db: Session, t: CreativeTest, base: str) -> dict:
    a, b = db.get(Creative, t.creative_a), db.get(Creative, t.creative_b)
    return {"id": t.id, "test_id": t.id, "brand_id": t.brand_id, "asset_kind": t.asset_kind, "variant": t.variant, "split": t.split,
            "status": t.status, "creative_a": t.creative_a, "creative_b": t.creative_b,
            "a_url": kinds_svc.media_url(base, a.storage_key if a else None), "b_url": kinds_svc.media_url(base, b.storage_key if b else None),
            "created_by": t.created_by, "created_at": t.created_at, "stopped_at": t.stopped_at}


@router.post("/brands/{brand_id}/tests", status_code=201)
async def start_test(brand_id: str, request: Request, kind: str = Form(...), variant: str | None = Form(None), file: UploadFile = File(...),
                     user: User = Depends(require("editor")), db: Session = Depends(get_db)):
    """Upload picture B for one checklist box (same checks as the checklist) and test it against the box's current
    picture A: from the next config fetch, every slot showing A tells the SDK to show B to half the players. B never
    becomes the box picture by itself; upload it to the checklist to keep it."""
    b = _brand(db, brand_id)
    k = kinds_svc.kinds(db).get(kind)
    if k is None:
        raise not_found("asset type")
    variant = (variant or "").strip().lower() or None
    if variant == kinds_svc.MAIN:
        variant = None
    a = next((c for c in kinds_svc.kit_pictures(db, b, approved_only=True) if c.asset_kind == kind and (c.variant or None) == variant), None)
    if a is None:
        raise ApiError(422, "no_picture_a", "Upload the box's picture to the checklist first; the test compares a second picture with it")
    if db.scalar(select(CreativeTest.id).where(CreativeTest.brand_id == b.id, CreativeTest.creative_a == a.id, CreativeTest.status == "running")):
        raise conflict("test_running", "A test is already running for this picture; stop it first")
    data = await _read(file)
    example = db.scalar(select(Placement).where(Placement.asset_kind == kind, Placement.is_active.is_(True), Placement.part.is_(None),
                                                (Placement.variant == variant) if variant else Placement.variant.is_(None)).limit(1)) or \
        db.scalar(select(Placement).where(Placement.asset_kind == kind, Placement.is_active.is_(True), Placement.part.is_(None)).limit(1))
    errors, warnings = kinds_svc.check_picture(db, k, data, example)
    if errors:
        raise ApiError(422, "picture_does_not_fit", errors[0], [{"errors": errors, "warnings": warnings}])
    label = k.name + (f" ({variant})" if variant else "")
    c = creative_svc.upload(db, user.email, data, {
        "name": f"{b.name} {label} (test picture B)", "description": f"Picture B of a test against {a.name}", "advertiser": b.name,
        "product_name": a.product_name, "asset_type": a.asset_type, "destination_url": a.destination_url})
    c.brand_id = b.id  # no asset_kind: it stays out of the checklist and of new campaigns
    creative_svc.decide(db, user.email, c, "approved", "Checked against the asset type on upload (picture test)")
    t = CreativeTest(brand_id=b.id, asset_kind=kind, variant=variant, creative_a=a.id, creative_b=c.id, split=0.5, created_by=user.email)
    db.add(t)
    db.flush()
    audit.record(db, user.email, "creative_test.start", "creative_test", t.id, detail={"brand": b.name, "asset_kind": kind, "variant": variant,
                                                                                     "a": a.id, "b": c.id})
    touch(db, *_apps_showing(db, a.id))
    db.commit()
    return {**_test_out(db, t, base_url(request)), "warnings": warnings}


@router.get("/brands/{brand_id}/tests")
def list_tests(brand_id: str, request: Request, _: User = Depends(require("viewer")), db: Session = Depends(get_db)):
    b = _brand(db, brand_id)
    return [_test_out(db, t, base_url(request)) for t in db.scalars(select(CreativeTest).where(CreativeTest.brand_id == b.id)
                                                                   .order_by(CreativeTest.created_at.desc()))]


@router.post("/creative-tests/{test_id}/stop")
def stop_test(test_id: str, request: Request, user: User = Depends(require("editor")), db: Session = Depends(get_db)):
    t = db.get(CreativeTest, test_id)
    if t is None:
        raise not_found("creative test")
    if t.status == "stopped":
        raise conflict("already_stopped", "This test was already stopped")
    t.status, t.stopped_at = "stopped", clock.now()
    audit.record(db, user.email, "creative_test.stop", "creative_test", t.id, detail={"a": t.creative_a, "b": t.creative_b})
    db.flush()
    touch(db, *_apps_showing(db, t.creative_a))
    db.commit()
    return _test_out(db, t, base_url(request))


# ---------- a brand campaign's measurement ----------
@router.patch("/brand-campaigns/{campaign_id}", response_model=BrandCampaignOut)
def set_measurement(campaign_id: str, body: BrandCampaignMeasureIn, user: User = Depends(require("editor")), db: Session = Depends(get_db)):
    """Change holdout_pct, price_cpm, currency or budget while the campaign runs (only the fields sent)."""
    bc = _bc(db, campaign_id)
    data = body.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(bc, k, v)
    audit.record(db, user.email, "brand_campaign.measurement", "brand_campaign", bc.id, detail=data)
    db.flush()
    if "holdout_pct" in data:
        touch(db, *{r["application_id"] for r in bc.results})
    db.commit()
    return bc


def _poll_out(db: Session, p: LiftPoll) -> dict:
    counts = dict(db.execute(select(LiftAnswer.answer, func.count()).where(LiftAnswer.poll_id == p.id).group_by(LiftAnswer.answer)).all())
    return {"id": p.id, "poll": p.id, "brand_campaign_id": p.brand_campaign_id, "question": p.question, "options": p.options,
            "brand_option": p.brand_option, "status": p.status, "created_at": p.created_at,
            "answers": sum(n for a, n in counts.items() if a is not None), "skipped": counts.get(None, 0)}


@router.post("/brand-campaigns/{campaign_id}/polls", status_code=201)
def create_poll(campaign_id: str, body: PollIn, user: User = Depends(require("editor")), db: Session = Depends(get_db)):
    """A brand-lift question the hub asks players who saw this campaign, and players held out from it."""
    bc = _bc(db, campaign_id)
    if body.brand_option >= len(body.options):
        raise ApiError(422, "bad_brand_option", "brand_option must be the index of one of the options")
    p = LiftPoll(brand_campaign_id=bc.id, question=body.question.strip(), options=[o.strip() for o in body.options],
                 brand_option=body.brand_option)
    db.add(p)
    db.flush()
    audit.record(db, user.email, "lift_poll.create", "lift_poll", p.id, detail={"brand_campaign": bc.id, "question": p.question})
    db.commit()
    return _poll_out(db, p)


@router.get("/brand-campaigns/{campaign_id}/polls")
def list_polls(campaign_id: str, _: User = Depends(require("viewer")), db: Session = Depends(get_db)):
    bc = _bc(db, campaign_id)
    return [_poll_out(db, p) for p in db.scalars(select(LiftPoll).where(LiftPoll.brand_campaign_id == bc.id).order_by(LiftPoll.created_at))]


@router.post("/lift-polls/{poll_id}/close")
def close_poll(poll_id: str, user: User = Depends(require("editor")), db: Session = Depends(get_db)):
    p = db.get(LiftPoll, poll_id)
    if p is None:
        raise not_found("poll")
    p.status = "closed"
    audit.record(db, user.email, "lift_poll.close", "lift_poll", p.id)
    db.commit()
    return _poll_out(db, p)


# ---------- reports ----------
Frm = Query(None, alias="from", description="First day (ISO date); default 29 days before to")
To = Query(None, description="Last day (ISO date, included); default today (UTC)")


def _mg(report: dict) -> dict:
    """Every report says its privacy threshold, so screens can say "fewer than N players" for hidden rows."""
    return {**report, "min_group": max(1, get_settings().analytics_min_group)}


@router.get("/analytics/brand-campaigns/{campaign_id}/report")
def brand_campaign_report(campaign_id: str, request: Request, frm: date | None = Frm, to: date | None = To,
                          _: User = Depends(require("viewer")), db: Session = Depends(get_db)):
    bc = _bc(db, campaign_id)
    frm, to = _range(frm, to)
    brand = _brand(db, bc.brand_id)
    return _mg(reports.ad_report(db, [bc], frm, to, base_url(request), reports.campaign_header(db, bc, brand)))


@router.get("/analytics/brands/{brand_id}/report")
def brand_report(brand_id: str, request: Request, frm: date | None = Frm, to: date | None = To,
                 _: User = Depends(require("viewer")), db: Session = Depends(get_db)):
    brand = _brand(db, brand_id)
    frm, to = _range(frm, to)
    bcs = list(db.scalars(select(BrandCampaign).where(BrandCampaign.brand_id == brand.id).order_by(BrandCampaign.created_at)))
    return _mg(reports.ad_report(db, bcs, frm, to, base_url(request), reports.brand_header(db, brand, bcs)))


@router.get("/analytics/games")
def games(frm: date | None = Frm, to: date | None = To, _: User = Depends(require("viewer")), db: Session = Depends(get_db)):
    return _mg(reports.games_report(db, *_range(frm, to)))


@router.get("/analytics/games/{app_key}")
def game(app_key: str, frm: date | None = Frm, to: date | None = To, _: User = Depends(require("viewer")), db: Session = Depends(get_db)):
    """One game's report; `game-hub` gives the hub app's own."""
    app = SimpleNamespace(app_key=HUB, name="Game Hub") if app_key == HUB else         db.scalar(select(Application).where(Application.app_key == app_key)) or get_app(db, app_key)
    return _mg(reports.game_report(db, app, *_range(frm, to)))


@router.get("/analytics/audience")
def audience(frm: date | None = Frm, to: date | None = To, _: User = Depends(require("viewer")), db: Session = Depends(get_db)):
    return _mg(reports.audience_report(db, *_range(frm, to)))


# ---------- store downloads (services/stores.py) ----------
@router.get("/analytics/stores")
def store_downloads(frm: date | None = Frm, to: date | None = To, _: User = Depends(require("viewer")), db: Session = Depends(get_db)):
    """The Game Hub's official downloads from Google Play and the App Store, and each store's last import."""
    return stores.report(db, *_range(frm, to))


@router.post("/analytics/stores/import")
def import_store_downloads(_: User = Depends(require("editor")), db: Session = Depends(get_db)):
    """Import both stores now (also runs by itself every few hours). Says what each store answered."""
    return [{"store": r.store, "ok": r.ok, "message": r.message} for r in stores.import_all(db, clock.now(), only_configured=False)]
