"""Brands, their checklists and kits, the asset type catalogue, industries, slot asset types, and brand campaigns
across every game."""
from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..errors import ApiError, conflict, not_found
from ..models import SLOT_LABELS, Application, AssetKind, Assignment, Brand, BrandCampaign, Creative, IndustryFit, Placement, User
from ..schemas import (AssetKindIn, BrandCampaignIn, BrandCampaignOut, BrandIn, BrandOut, BrandUpdate, IndustryFitIn, IndustryIn,
                       KitItemIn, LabelsIn, SlotKindIn, ThemesIn)
from ..security import require
from ..services import audit, brands as svc, creatives as creative_svc, kinds as kinds_svc
from .deps import base_url, creative_out, get_app, get_creative, get_placement, touch

router = APIRouter(prefix="/api/v1/admin", tags=["brands & brand campaigns"])


def _brand(db: Session, ref: str) -> Brand:
    b = db.get(Brand, ref) or db.scalar(select(Brand).where(func.lower(Brand.name) == ref.lower()))
    if b is None:
        raise not_found("brand")
    return b


def _brand_out(db: Session, b: Brand, request: Request | None = None) -> BrandOut:
    out = BrandOut.model_validate(b)
    out.kit_count = db.scalar(select(func.count()).select_from(Creative).where(Creative.brand_id == b.id, Creative.is_active.is_(True))) or 0
    out.industry_name = kinds_svc.industry(db, b.industry).name
    logo = db.get(Creative, b.logo_creative_id) if b.logo_creative_id else None
    if logo is not None and request is not None:
        out.logo_url = f"{base_url(request)}/media/{logo.storage_key}"
    return out


def _clean_kinds(db: Session, keys: list[str]) -> list[str]:
    return [kinds_svc.clean_kind(db, k) for k in dict.fromkeys(keys)]


async def _read(file: UploadFile) -> bytes:
    data = await file.read(get_settings().max_upload_bytes + 1)
    if len(data) > get_settings().max_upload_bytes:
        raise ApiError(413, "too_large", f"The picture is bigger than {get_settings().max_upload_bytes // (1024 * 1024)} MB")
    return data


# ---------- the asset type catalogue ----------
@router.get("/asset-kinds")
def list_kinds(_: User = Depends(require("viewer")), db: Session = Depends(get_db)):
    """Every asset type, with how many active game slots are that type."""
    used = dict(db.execute(select(Placement.asset_kind, func.count()).where(Placement.is_active.is_(True), Placement.asset_kind.is_not(None))
                           .group_by(Placement.asset_kind)).all())
    return [{**kinds_svc.kind_out(k), "slots": used.get(k.key, 0)} for k in kinds_svc.kinds(db, active_only=False).values()]


@router.put("/asset-kinds/{key}")
def put_kind(key: str, body: AssetKindIn, user: User = Depends(require("admin")), db: Session = Depends(get_db)):
    """Add an asset type to the catalogue, or change one. It appears at once in every suitable brand's checklist."""
    if body.key != key:
        raise ApiError(422, "key_mismatch", "The key in the address and the body differ")
    k = db.get(AssetKind, key) or AssetKind(key=key)
    for f, v in body.model_dump().items():
        setattr(k, f, v)
    db.add(k)
    audit.record(db, user.email, "asset_kind.set", "asset_kind", key, detail=body.model_dump())
    db.commit()
    return kinds_svc.kind_out(k)


@router.get("/industries")
def list_industries(_: User = Depends(require("viewer")), db: Session = Depends(get_db)):
    return [kinds_svc.industry_out(i) for i in kinds_svc.industries(db)]


@router.put("/industries/{key}")
def put_industry(key: str, body: IndustryIn, user: User = Depends(require("admin")), db: Session = Depends(get_db)):
    """Add an industry or change which product asset types it supplies (universal types come for everyone)."""
    key = key.strip().lower()[:40]
    f = db.get(IndustryFit, key) or IndustryFit(industry=key, labels=[])
    f.name, f.asset_kinds, f.sensitive = body.name.strip(), _clean_kinds(db, body.asset_kinds), body.sensitive
    f.themes = [t.strip().lower()[:30] for t in body.themes if t.strip()]
    db.add(f)
    audit.record(db, user.email, "industry.set", "industry_fit", key, detail=body.model_dump())
    db.commit()
    return kinds_svc.industry_out(f)


# ---------- the asset type of every slot ----------
@router.get("/asset-review")
def asset_review(request: Request, _: User = Depends(require("viewer")), db: Session = Depends(get_db)):
    """Every game and its slots: asset type, variant, part, a suggestion, and whether the slot's own picture needs a
    redraw to its type's proportions."""
    cat, base, out = kinds_svc.kinds(db), base_url(request), []
    for app in db.scalars(select(Application).order_by(Application.name)):
        rows = []
        for p in db.scalars(select(Placement).where(Placement.application_id == app.id).order_by(Placement.placement_key)):
            size = svc.slot_shape(p)
            k = cat.get(p.asset_kind) if p.asset_kind else None
            rows.append({"placement_id": p.id, "placement_key": p.placement_key, "name": p.name, "is_active": p.is_active,
                         "size": f"{size[0]}x{size[1]}" if size else None, "asset_kind": p.asset_kind, "variant": p.variant,
                         "part": p.part, "suggested": kinds_svc.suggest(p, cat), "background": svc.is_background(p),
                         "redraw": bool(k and kinds_svc.ratio_off(p, k)),
                         "url": kinds_svc.media_url(base, (p.fallback or {}).get("storage_key"))})
        if rows:
            out.append({"application_id": app.id, "app_key": app.app_key, "name": app.name, "themes": app.themes or [], "slots": rows})
    return {"kinds": [kinds_svc.kind_out(k) for k in cat.values()], "games": out}


@router.put("/placements/{placement_id}/asset-kind")
def set_slot_kind(placement_id: str, body: SlotKindIn, user: User = Depends(require("editor")), db: Session = Depends(get_db)):
    p = get_placement(db, placement_id)
    p.asset_kind, p.variant, p.part = kinds_svc.clean_kind(db, body.asset_kind), body.variant, body.part
    audit.record(db, user.email, "placement.asset_kind", "placement", p.id, application_id=p.application_id, placement_id=p.id,
                 detail={"placement_key": p.placement_key, **body.model_dump()})
    touch(db, p.application_id)
    db.commit()
    return {"placement_id": p.id, "asset_kind": p.asset_kind, "variant": p.variant, "part": p.part}


@router.post("/asset-kinds/accept-suggestions")
def accept_kind_suggestions(user: User = Depends(require("editor")), db: Session = Depends(get_db)):
    """Give every active slot without an asset type its suggested one (a starting point to review)."""
    cat, changed = kinds_svc.kinds(db), 0
    for p in db.scalars(select(Placement).where(Placement.is_active.is_(True), Placement.asset_kind.is_(None))):
        g = kinds_svc.suggest(p, cat)
        if g["asset_kind"]:
            p.asset_kind, p.variant, p.part = g["asset_kind"], g["variant"], g["part"]
            changed += 1
    audit.record(db, user.email, "asset_kinds.accept_suggestions", "placement", None, detail={"changed": changed})
    db.commit()
    return {"changed": changed}


# ---------- labels and themes ----------
@router.get("/labels")
def labels(_: User = Depends(require("viewer")), db: Session = Depends(get_db)):
    """The slot kinds, and which kinds and game themes suit each industry."""
    rows = {f.industry: f for f in db.scalars(select(IndustryFit))}
    names = sorted(set(svc.DEFAULT_FITS) | set(rows))
    fits = [rows.get(n) or svc.fit_for(db, n) for n in names]
    return {"labels": list(SLOT_LABELS), "fits": [{"industry": f.industry, "labels": f.labels, "themes": f.themes} for f in fits]}


@router.put("/industry-fits/{industry}")
def set_fit(industry: str, body: IndustryFitIn, user: User = Depends(require("admin")), db: Session = Depends(get_db)):
    labels = svc.clean_labels(body.labels)
    f = db.get(IndustryFit, industry) or IndustryFit(industry=industry.strip().lower()[:40])
    f.labels, f.themes = labels, [t.strip().lower()[:30] for t in body.themes if t.strip()]
    db.add(f)
    audit.record(db, user.email, "industry_fit.set", "industry_fit", f.industry, detail={"labels": f.labels, "themes": f.themes})
    db.commit()
    return {"industry": f.industry, "labels": f.labels, "themes": f.themes}


@router.get("/label-review")
def label_review(_: User = Depends(require("viewer")), db: Session = Depends(get_db)):
    """Every game and its slots: their labels, a suggestion, and whether the slot is a full background (never an ad slot)."""
    out = []
    for app in db.scalars(select(Application).order_by(Application.name)):
        rows = []
        for p in db.scalars(select(Placement).where(Placement.application_id == app.id).order_by(Placement.placement_key)):
            size = svc.slot_shape(p)
            rows.append({"placement_id": p.id, "placement_key": p.placement_key, "name": p.name, "is_active": p.is_active,
                         "size": f"{size[0]}x{size[1]}" if size else None, "labels": p.labels or [],
                         "suggested": svc.suggest_labels(p), "background": svc.is_background(p)})
        if rows:
            out.append({"application_id": app.id, "app_key": app.app_key, "name": app.name, "themes": app.themes or [], "slots": rows})
    return {"labels": list(SLOT_LABELS), "games": out}


@router.post("/labels/accept-suggestions")
def accept_suggestions(user: User = Depends(require("editor")), db: Session = Depends(get_db)):
    """Give every unlabelled, non-background slot its suggested labels (a starting point to review)."""
    changed = 0
    for p in db.scalars(select(Placement).where(Placement.is_active.is_(True))):
        if not p.labels and not svc.is_background(p):
            s = svc.suggest_labels(p)
            if s:
                p.labels, changed = s, changed + 1
    audit.record(db, user.email, "labels.accept_suggestions", "placement", None, detail={"changed": changed})
    db.commit()
    return {"changed": changed}


@router.put("/placements/{placement_id}/labels")
def set_labels(placement_id: str, body: LabelsIn, user: User = Depends(require("editor")), db: Session = Depends(get_db)):
    p = get_placement(db, placement_id)
    p.labels = svc.clean_labels(body.labels)
    audit.record(db, user.email, "placement.labels", "placement", p.id, application_id=p.application_id, placement_id=p.id,
                 detail={"placement_key": p.placement_key, "labels": p.labels})
    db.commit()
    return {"placement_id": p.id, "labels": p.labels}


@router.put("/applications/{app_id}/themes")
def set_themes(app_id: str, body: ThemesIn, user: User = Depends(require("editor")), db: Session = Depends(get_db)):
    app = get_app(db, app_id)
    app.themes = [t.strip().lower() for t in body.themes if t.strip()][:8]
    audit.record(db, user.email, "application.themes", "application", app.id, application_id=app.id, detail={"themes": app.themes})
    db.commit()
    return {"application_id": app.id, "themes": app.themes}


# ---------- brands and kits ----------
@router.get("/brands", response_model=list[BrandOut])
def list_brands(request: Request, _: User = Depends(require("viewer")), db: Session = Depends(get_db)):
    return [_brand_out(db, b, request) for b in db.scalars(select(Brand).order_by(Brand.name))]


@router.post("/brands", response_model=BrandOut, status_code=201)
def create_brand(body: BrandIn, request: Request, user: User = Depends(require("editor")), db: Session = Depends(get_db)):
    if db.scalar(select(Brand.id).where(func.lower(Brand.name) == body.name.strip().lower())):
        raise conflict("brand_exists", f"There is already a brand called {body.name.strip()}")
    excluded = _clean_kinds(db, body.excluded_kinds)
    b = Brand(name=body.name.strip(), industry=body.industry, excluded_app_ids=body.excluded_app_ids,
              excluded_labels=svc.clean_labels(body.excluded_labels), excluded_kinds=excluded,
              also_covers=kinds_svc.clean_also_covers(db, body.also_covers, body.industry, excluded),
              colours=[c.lower() for c in body.colours], notes=body.notes)
    db.add(b)
    db.flush()
    audit.record(db, user.email, "brand.create", "brand", b.id, detail={"name": b.name, "industry": b.industry, "also_covers": b.also_covers})
    db.commit()
    return _brand_out(db, b, request)


@router.get("/brands/{brand_id}", response_model=BrandOut)
def get_brand(brand_id: str, request: Request, _: User = Depends(require("viewer")), db: Session = Depends(get_db)):
    return _brand_out(db, _brand(db, brand_id), request)


@router.patch("/brands/{brand_id}", response_model=BrandOut)
def update_brand(brand_id: str, body: BrandUpdate, request: Request, user: User = Depends(require("editor")), db: Session = Depends(get_db)):
    b = _brand(db, brand_id)
    data = body.model_dump(exclude_unset=True)
    if "excluded_labels" in data:
        data["excluded_labels"] = svc.clean_labels(data["excluded_labels"])
    if "excluded_kinds" in data:
        data["excluded_kinds"] = _clean_kinds(db, data["excluded_kinds"])
    if "colours" in data:
        data["colours"] = [c.lower() for c in data["colours"]]
    before = list(b.also_covers or [])
    ind_key = data.get("industry") or b.industry
    excl = data["excluded_kinds"] if data.get("excluded_kinds") is not None else list(b.excluded_kinds or [])
    if data.get("also_covers") is not None:
        data["also_covers"] = kinds_svc.clean_also_covers(db, data["also_covers"], ind_key, excl)
    else:
        data.pop("also_covers", None)
        if "industry" in data or "excluded_kinds" in data:  # what is now the industry's own or excluded is no longer "also"
            pruned = kinds_svc.prune_also_covers(db, before, ind_key, excl)
            if pruned != before:
                data["also_covers"] = pruned
    for k, v in data.items():
        setattr(b, k, v.strip() if isinstance(v, str) and k == "name" else v)
    detail = {"changed": sorted(data)}
    if "also_covers" in data:
        detail["also_covers"] = {"before": before, "after": list(b.also_covers or [])}
    audit.record(db, user.email, "brand.update", "brand", b.id, detail=detail)
    db.commit()
    return _brand_out(db, b, request)


@router.post("/brands/{brand_id}/logo", response_model=BrandOut)
async def upload_logo(brand_id: str, request: Request, file: UploadFile = File(...), user: User = Depends(require("editor")),
                      db: Session = Depends(get_db)):
    """The brand's logo, shown as a reference while its pictures are made. It is never placed in a game by itself."""
    b = _brand(db, brand_id)
    c = creative_svc.upload(db, user.email, await _read(file), {
        "name": f"{b.name} logo (reference)", "description": "Brand logo, a reference for making its pictures", "advertiser": b.name,
        "product_name": None, "asset_type": "sticker", "destination_url": None})
    b.logo_creative_id = c.id
    db.commit()
    return _brand_out(db, b, request)


# ---------- the checklist: exactly which pictures the brand needs ----------
@router.get("/brands/{brand_id}/checklist")
def get_checklist(brand_id: str, request: Request, app_ids: str | None = None, _: User = Depends(require("viewer")),
                  db: Session = Depends(get_db)):
    """One row per asset type the brand can supply that the chosen games use (app_ids: comma separated; none = every
    game): size, shape, background, the games and slots, the game's own picture as the example, and an upload box per
    variant with its status."""
    ids = [x for x in (app_ids or "").split(",") if x] or None
    return kinds_svc.checklist(db, _brand(db, brand_id), base_url(request), ids)


@router.post("/brands/{brand_id}/checklist/{kind}")
async def upload_to_checklist(brand_id: str, kind: str, request: Request, file: UploadFile = File(...), variant: str | None = Form(None),
                              user: User = Depends(require("editor")), db: Session = Depends(get_db)):
    """Upload the brand's picture for one checklist box. It is checked against the asset type (size or proportions,
    transparency, shape); a picture that fails is refused with what is needed. A passing picture is approved (it was
    uploaded by AdForge staff) and replaces the brand's earlier picture for that box, also where it is already running."""
    b = _brand(db, brand_id)
    cat = kinds_svc.kinds(db)
    k = cat.get(kind)
    if k is None:
        raise not_found("asset type")
    if kind not in kinds_svc.brand_kinds(db, b):
        raise ApiError(422, "kind_not_for_brand", f"{k.name} isn't something a {kinds_svc.industry(db, b.industry).name} brand supplies")
    variant = (variant or "").strip().lower() or None
    if variant == kinds_svc.MAIN:
        variant = None
    data = await _read(file)
    example = db.scalar(select(Placement).where(Placement.asset_kind == kind, Placement.is_active.is_(True), Placement.part.is_(None),
                                                (Placement.variant == variant) if variant else Placement.variant.is_(None)).limit(1)) or \
        db.scalar(select(Placement).where(Placement.asset_kind == kind, Placement.is_active.is_(True), Placement.part.is_(None)).limit(1))
    errors, warnings = kinds_svc.check_picture(db, k, data, example)
    if errors:
        raise ApiError(422, "picture_does_not_fit", errors[0], [{"errors": errors, "warnings": warnings}])
    label = k.name + (f" ({variant})" if variant else "")
    c = creative_svc.upload(db, user.email, data, {
        "name": f"{b.name} {label}", "description": f"{b.name}'s {label.lower()} for game slots of this type", "advertiser": b.name,
        "product_name": None, "asset_type": "banner" if k.shape == "rect" else "sprite", "destination_url": None})
    c.brand_id, c.asset_kind, c.variant = b.id, kind, variant
    creative_svc.decide(db, user.email, c, "approved", "Checked against the asset type on upload")
    olds = [o for o in db.scalars(select(Creative).where(Creative.brand_id == b.id, Creative.asset_kind == kind, Creative.id != c.id,
                                                         Creative.is_active.is_(True)))
            if (o.variant or None) == variant]
    apps = set()
    for o in olds:  # the new picture takes the old one's place wherever it runs
        for a in db.scalars(select(Assignment).where(Assignment.creative_id == o.id, Assignment.status == "active")):
            a.previous_creative_id, a.creative_id = o.id, c.id
            apps.add(a.application_id)
        for bc in db.scalars(select(BrandCampaign).where(BrandCampaign.brand_id == b.id)):
            if any(r.get("creative_id") == o.id for r in bc.results):
                bc.results = [{**r, "creative_id": c.id} if r.get("creative_id") == o.id else r for r in bc.results]
        o.is_active = False
    audit.record(db, user.email, "brand.checklist_upload", "creative", c.id,
                 detail={"brand": b.name, "asset_kind": kind, "variant": variant, "size": f"{c.width}x{c.height}", "replaced": [o.id for o in olds]})
    touch(db, *apps)
    db.commit()
    return {"picture": creative_out(c, request), "warnings": warnings, "replaced": len(olds)}


@router.get("/brands/{brand_id}/kit")
def get_kit(brand_id: str, request: Request, _: User = Depends(require("viewer")), db: Session = Depends(get_db)):
    b = _brand(db, brand_id)
    items = db.scalars(select(Creative).where(Creative.brand_id == b.id).order_by(Creative.created_at.desc())).all()
    sizes = sorted({f"{c.width}x{c.height}" for c in items if c.approval_status == "approved" and c.is_active})
    return {"items": [creative_out(c, request) for c in items], "sizes": sizes}


@router.post("/brands/{brand_id}/kit")
def add_to_kit(brand_id: str, body: KitItemIn, request: Request, user: User = Depends(require("editor")), db: Session = Depends(get_db)):
    """Put an uploaded picture in the brand's kit, labelled with the slot kinds it can fill."""
    b = _brand(db, brand_id)
    c = get_creative(db, body.creative_id)
    labels = svc.clean_labels(body.labels)
    if not labels:
        raise ApiError(422, "no_labels", "Say which kinds of slot this picture can fill")
    c.brand_id, c.labels = b.id, labels
    if not c.advertiser or c.advertiser != b.name:
        c.advertiser = b.name
    audit.record(db, user.email, "brand.kit_add", "creative", c.id, detail={"brand": b.name, "labels": labels, "size": f"{c.width}x{c.height}"})
    db.commit()
    return creative_out(c, request)


@router.delete("/brands/{brand_id}/kit/{creative_id}")
def remove_from_kit(brand_id: str, creative_id: str, user: User = Depends(require("editor")), db: Session = Depends(get_db)):
    b = _brand(db, brand_id)
    c = get_creative(db, creative_id)
    if c.brand_id != b.id:
        raise not_found("picture in this brand's kit")
    c.brand_id, c.labels = None, []
    audit.record(db, user.email, "brand.kit_remove", "creative", c.id, detail={"brand": b.name})
    db.commit()
    return {"removed": c.id}


# ---------- brand campaigns ----------
@router.post("/brands/{brand_id}/campaigns/preview")
def preview(brand_id: str, body: BrandCampaignIn, request: Request, _: User = Depends(require("viewer")), db: Session = Depends(get_db)):
    """What would happen in every game, slot by slot. Nothing changes."""
    b = _brand(db, brand_id)
    games = svc.plan(db, b, body.asset_kinds, body.app_ids)
    base = base_url(request)
    for g in games:
        for row in g["slots"]:
            row["shape_url"] = kinds_svc.media_url(base, row.pop("shape_key", None))
            row["creative_url"] = kinds_svc.media_url(base, row.pop("creative_key", None))
    return {"summary": svc.summary(games), "games": games}


@router.post("/brands/{brand_id}/campaigns", response_model=BrandCampaignOut, status_code=201)
def run_campaign(brand_id: str, body: BrandCampaignIn, user: User = Depends(require("editor")), db: Session = Depends(get_db)):
    b = _brand(db, brand_id)
    bc = svc.apply(db, user.email, b, name=body.name, asset_kinds=body.asset_kinds, app_ids=body.app_ids, start=body.start_time,
                   end=body.end_time, priority=body.priority, holdout_pct=body.holdout_pct, price_cpm=body.price_cpm,
                   currency=body.currency, budget=body.budget)
    touch(db, *{r["application_id"] for r in bc.results})  # the games fetch their new config
    db.commit()
    return bc


@router.get("/brand-campaigns", response_model=list[BrandCampaignOut])
def list_brand_campaigns(brand_id: str | None = None, _: User = Depends(require("viewer")), db: Session = Depends(get_db)):
    stmt = select(BrandCampaign).order_by(BrandCampaign.created_at.desc())
    if brand_id:
        stmt = stmt.where(BrandCampaign.brand_id == _brand(db, brand_id).id)
    return list(db.scalars(stmt))


@router.post("/brand-campaigns/{campaign_id}/undo", response_model=BrandCampaignOut)
def undo_campaign(campaign_id: str, user: User = Depends(require("editor")), db: Session = Depends(get_db)):
    bc = db.get(BrandCampaign, campaign_id)
    if bc is None:
        raise not_found("brand campaign")
    svc.undo(db, user.email, bc)
    touch(db, *{r["application_id"] for r in bc.results})
    db.commit()
    return bc
