"""Brand campaigns: one brand across every game at once.

How a slot gets a brand picture (all must hold):
  - the slot is active and has an asset type (Placement.asset_kind: balloon, lantern, banner...) the campaign targets;
  - the brand can supply that type (universal, or listed by its industry) and hasn't excluded it, nor the game;
  - the brand's kit has an approved picture of that type, made to the type's size and shape (checked on upload), in the
    slot's variant or another of its variants. Without one, the slot keeps what it has and the preview says what's missing;
  - parts of a piece (a lantern's halves) get the whole piece's picture; the SDK cuts it to the part's outline.
Slot labels (Placement.labels) are the older, looser description; matching no longer uses them.
Applying replaces whatever else the slot was showing (those assignments are removed with reason "replaced" and
recorded), so undo restores them. Each game the campaign reaches gets one ordinary Campaign (brand_campaign_id), so
phones, the SDK and runtime config work exactly as before. New games join automatically while an all-games
campaign runs.
"""
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import clock
from ..errors import ApiError, conflict
from ..models import (SLOT_LABELS, Application, Assignment, Brand, BrandCampaign, Campaign, Creative, IndustryFit, Placement)
from . import audit
from . import kinds as kinds_svc
from .assignments import add_assignment, remove_assignment

SHAPE_TOLERANCE = 0.03

# Words in a slot's key or name -> what it shows (whole words only; the long description is not read).
_WORDS = {
    "drink": ["cup", "can", "bottle", "drink", "soda", "juice", "coffee", "tea", "mug", "glass", "cola", "milkshake"],
    "food": ["fruit", "burger", "pizza", "food", "apple", "cake", "bread", "sandwich", "donut", "taco", "noodle", "banana",
             "grape", "grapes", "orange", "cherry", "strawberry", "watermelon", "lemon", "pear", "melon"],
    "snack": ["candy", "sweet", "chocolate", "chips", "cookie", "snack", "gum", "lollipop", "biscuit"],
    "sports_gear": ["ball", "shoe", "shoes", "racket", "bat", "glove", "sneaker", "skateboard"],
    "device": ["phone", "headphone", "headphones", "tablet", "laptop", "controller", "console", "speaker"],
    "banner": ["banner", "sign", "ribbon", "flag", "strip", "plate", "ticker", "scoreboard"],
    "poster": ["poster", "mural", "billboard", "painting"],
}



_COLOUR_FRUITS = {"orange", "lemon", "cherry", "lime", "plum", "peach"}
_OBJECT_NOUNS = {"brick", "block", "tile", "piece", "gem", "lantern", "balloon", "obstacle", "button", "crate", "box", "candy"}


def slot_shape(p: Placement) -> tuple[int, int] | None:
    fb = p.fallback or {}
    if fb.get("width") and fb.get("height"):
        return int(fb["width"]), int(fb["height"])
    return None


def ratio_of(p: Placement) -> float | None:
    s = slot_shape(p)
    return s[0] / s[1] if s else p.aspect_ratio


def same_shape(p: Placement, c: Creative) -> bool:
    r = ratio_of(p)
    return bool(r) and abs(c.width / c.height - r) / r <= SHAPE_TOLERANCE


_SHAPED: dict[str, bool] = {}


def has_shape(p: Placement) -> bool:
    """True when the game's own picture of the slot has a real outline (transparent around it: a balloon, a lantern,
    a candy). The game SDK fills that outline with the ad and cuts the ad to it, so any picture fits without being
    squashed. Same rule as the SDK: at least 4% see-through."""
    key = (p.fallback or {}).get("storage_key")
    if not key or p.integration != "sprite":
        return False
    if key not in _SHAPED:
        try:
            import io

            from PIL import Image

            from .storage import get_storage
            im = Image.open(io.BytesIO(get_storage().read(key)))
            alpha = im.convert("RGBA").getchannel("A").resize((48, 48))
            _SHAPED[key] = sum(1 for v in alpha.getdata() if v < 200) > 48 * 48 * 0.04
        except Exception:  # noqa: BLE001  # unreadable: treat as a rectangle, the strict rule applies
            _SHAPED[key] = False
    return _SHAPED[key]


def fits(p: Placement, c: Creative) -> bool:
    """Shaped slots take any picture (it is cut to their outline); rectangles only a picture of the same proportions."""
    return has_shape(p) or same_shape(p, c)


def _words(p: Placement) -> list[str]:
    text = " ".join(filter(None, [p.asset_path or p.placement_key, p.name])).lower()
    return re.findall(r"[a-z]+", re.sub(r"\.(png|jpe?g|webp)", " ", text.replace("sprite.", " ")))


def is_background(p: Placement) -> bool:
    """A full-screen portrait picture, or a sprite whose key says it is one (bg, background, backdrop). Only the key
    counts, not the display name: "Sky blue brick" is a brick."""
    s = slot_shape(p)
    if s and s[1] >= 1700 and 0.45 <= s[0] / s[1] <= 0.65:  # a full-screen portrait picture (9:16 to 9:20)
        return True
    key = (p.asset_path or p.placement_key or "").lower().replace("sprite.", "")
    tokens = re.split(r"[^a-z]+", re.sub(r"\.(png|jpe?g|webp)$", "", key))
    return any(t in ("bg", "background", "backgroundd", "backdrop") for t in tokens)


def suggest_labels(p: Placement) -> list[str]:
    """A best guess from the slot's name and shape; a person confirms it in the Labels screen."""
    if is_background(p):
        return []
    words = _words(p)
    if set(words) & _OBJECT_NOUNS:  # "Orange brick": the colour, not the fruit
        words = [w for w in words if w not in _COLOUR_FRUITS]
    found = [label for label, keys in _WORDS.items() if any(w in keys or w.rstrip("s") in keys for w in words)]
    r = ratio_of(p)
    if not found:  # nothing in the name: go by shape; any other object is a product a brand can become
        found.append("banner" if r and r >= 3.6 else "poster" if r and 1.3 <= r < 2.2 else "product")
    return [l for l in SLOT_LABELS if l in found]


def clean_labels(labels: list[str]) -> list[str]:
    bad = [l for l in labels if l not in SLOT_LABELS]
    if bad:
        raise ApiError(422, "bad_label", f"Unknown slot label(s): {', '.join(bad)}. Use: {', '.join(SLOT_LABELS)}")
    return [l for l in SLOT_LABELS if l in labels]


# The starting fit table (also written by migration 0006); a row in industry_fits overrides it.
DEFAULT_FITS = {
    "beverage": (["drink", "product", "banner", "poster"], ["cafe", "party", "food", "sports", "summer"]),
    "fast_food": (["food", "snack", "drink", "banner", "poster"], ["food", "cafe", "party"]),
    "snacks": (["snack", "food", "product", "banner", "poster"], ["party", "food", "arcade"]),
    "sportswear": (["sports_gear", "product", "banner", "poster"], ["sports", "street", "fitness"]),
    "telecom": (["device", "banner", "poster"], ["tech", "city", "arcade"]),
    "electronics": (["device", "product", "banner", "poster"], ["tech", "space", "arcade"]),
    "finance": (["banner", "poster"], []),
    "other": (["banner", "poster"], []),
}


def fit_for(db: Session, industry: str) -> IndustryFit:
    row = db.get(IndustryFit, industry)
    if row is not None:
        return row
    labels, themes = DEFAULT_FITS.get(industry, DEFAULT_FITS["other"])
    return IndustryFit(industry=industry, labels=labels, themes=themes)


# ---------- matching (by asset type) ----------
def _kit(db: Session, brand: Brand) -> list[Creative]:
    return kinds_svc.kit_pictures(db, brand, approved_only=True)


def _pick(p: Placement, pics: list[Creative], order: list[str]) -> Creative | None:
    """The brand's picture for a slot: its type in the slot's variant, else the variants in turn (brick 5 of 8 gets the
    brand's 2nd picture when it uploaded 3), else its only picture. Parts take the whole piece's picture."""
    mine = [c for c in pics if c.asset_kind == p.asset_kind]
    if not mine:
        return None
    want = p.variant or kinds_svc.MAIN
    exact = next((c for c in mine if (c.variant or kinds_svc.MAIN) == want), None)
    if exact:
        return exact
    distinct = list({(c.variant or kinds_svc.MAIN): c for c in sorted(mine, key=lambda c: c.variant or "")}.values())
    i = order.index(want) if want in order else 0
    return distinct[i % len(distinct)]


def _current(db: Session, p: Placement) -> list[tuple[Assignment, Campaign, Creative]]:
    return list(db.execute(select(Assignment, Campaign, Creative).join(Campaign, Campaign.id == Assignment.campaign_id)
                           .join(Creative, Creative.id == Assignment.creative_id)
                           .where(Assignment.placement_id == p.id, Assignment.status == "active")).all())


def plan(db: Session, brand: Brand, asset_kinds: list[str] | None, app_ids: list[str] | None, *, skip_placements: set[str] | None = None,
         exclude_campaign: str | None = None) -> list[dict]:
    """Per game: its theme fit and, per slot of an asset type the brand can supply (and the campaign targets: None = all),
    what happens. Nothing is written."""
    cat = kinds_svc.kinds(db)
    ind = kinds_svc.industry(db, brand.industry)
    allowed = kinds_svc.brand_kinds(db, brand) & (set(asset_kinds) if asset_kinds is not None else set(cat))
    kit = _kit(db, brand)
    apps = db.scalars(select(Application).where(Application.integration_enabled.is_(True)).order_by(Application.name)).all()
    out = []
    for app in apps:
        if app_ids is not None and app.id not in app_ids and app.app_key not in app_ids:
            continue
        excluded = app.id in (brand.excluded_app_ids or [])
        themes = set(app.themes or [])
        theme_fit = sorted(themes & set(ind.themes or []))
        ps = [p for p in db.scalars(select(Placement).where(Placement.application_id == app.id, Placement.is_active.is_(True))
                                    .order_by(Placement.placement_key)) if p.asset_kind in allowed]
        slots = []
        for p in ps:
            if skip_placements and p.id in skip_placements:
                continue
            k = cat[p.asset_kind]
            size = slot_shape(p)
            order = kinds_svc.slot_variants([q for q in ps if q.asset_kind == p.asset_kind], k)
            row = {"placement_id": p.id, "placement_key": p.placement_key, "name": p.name, "asset_kind": p.asset_kind,
                   "kind_name": k.name, "variant": p.variant, "part": p.part, "size": f"{size[0]}x{size[1]}" if size else None,
                   "shape_key": (p.fallback or {}).get("storage_key"),
                   "current": [{"creative": c.name, "advertiser": c.advertiser, "campaign": camp.name}
                               for a, camp, c in _current(db, p) if exclude_campaign is None or camp.brand_campaign_id != exclude_campaign]}
            if excluded:
                row["status"] = "excluded"
            else:
                c = _pick(p, kit, order)
                if c is None:
                    row["status"] = "no_picture"
                    row["needs"] = k.name + (f" ({p.variant})" if p.variant else "")
                else:
                    row["status"] = "will_replace" if row["current"] else "will_fill"
                    row["creative_id"], row["creative"], row["creative_key"] = c.id, c.name, c.storage_key
            slots.append(row)
        if slots:
            out.append({"application_id": app.id, "app_key": app.app_key, "name": app.name, "themes": sorted(themes),
                        "theme_fit": theme_fit, "excluded": excluded, "slots": slots})
    out.sort(key=lambda a: (a["excluded"], -len(a["theme_fit"]), a["name"]))
    return out


def summary(games: list[dict]) -> dict:
    rows = [s for g in games for s in g["slots"]]
    count = lambda st: sum(1 for s in rows if s["status"] == st)  # noqa: E731
    return {"games": len([g for g in games if any(s["status"] in ("will_fill", "will_replace") for s in g["slots"])]),
            "will_fill": count("will_fill"), "will_replace": count("will_replace"), "no_picture": count("no_picture"),
            "excluded": count("excluded"),
            "missing": sorted({s["needs"] for s in rows if s["status"] == "no_picture"})}


# ---------- applying and undoing ----------
def _apply_rows(db: Session, actor: str, bc: BrandCampaign, brand: Brand, games: list[dict]) -> list[dict]:
    results = []
    for g in games:
        todo = [s for s in g["slots"] if s["status"] in ("will_fill", "will_replace")]
        if not todo:
            continue
        camp = db.scalar(select(Campaign).where(Campaign.brand_campaign_id == bc.id, Campaign.application_id == g["application_id"]))
        if camp is None:
            camp = Campaign(application_id=g["application_id"], name=f"{brand.name}: {bc.name}", advertiser=brand.name,
                            description="Part of a brand campaign across games", start_time=bc.start_time, end_time=bc.end_time,
                            status="approved", priority=bc.priority, created_by=actor, brand_campaign_id=bc.id)
            db.add(camp)
            db.flush()
            audit.record(db, actor, "campaign.create", "campaign", camp.id, application_id=camp.application_id, campaign_id=camp.id,
                         detail={"brand_campaign": bc.name, "brand": brand.name})
        for s in todo:
            p = db.get(Placement, s["placement_id"])
            replaced = []
            for a, other, _c in _current(db, p):
                if other.id != camp.id:  # replace every other ad on this slot; undo brings them back
                    remove_assignment(db, actor, a, "replaced")
                    replaced.append(a.id)
            a, _outcome = add_assignment(db, actor, camp, p, db.get(Creative, s["creative_id"]))
            results.append({"application_id": g["application_id"], "placement_id": p.id, "placement_key": p.placement_key,
                            "assignment_id": a.id, "creative_id": s["creative_id"], "replaced_assignment_ids": replaced})
    return results


def apply(db: Session, actor: str, brand: Brand, *, name: str, asset_kinds: list[str] | None, app_ids: list[str] | None, start, end,
          priority: int, holdout_pct: int = 0, price_cpm=None, currency: str | None = None, budget=None) -> BrandCampaign:
    if asset_kinds is not None:
        for k in asset_kinds:
            kinds_svc.clean_kind(db, k)
        if not asset_kinds:
            raise ApiError(422, "no_asset_kinds", "Choose at least one asset type, or leave it empty for all")
    games = plan(db, brand, asset_kinds, app_ids)
    if not any(s["status"] in ("will_fill", "will_replace") for g in games for s in g["slots"]):
        raise ApiError(422, "nothing_to_apply", "No slot in the chosen games can take this brand's pictures yet",
                       [summary(games)])
    bc = BrandCampaign(brand_id=brand.id, name=name.strip()[:160] or brand.name, labels=[], asset_kinds=asset_kinds, app_ids=app_ids,
                       start_time=start, end_time=end, priority=priority, created_by=actor, holdout_pct=holdout_pct,
                       price_cpm=price_cpm, currency=currency, budget=budget)
    db.add(bc)
    db.flush()
    bc.results = _apply_rows(db, actor, bc, brand, games)
    audit.record(db, actor, "brand_campaign.apply", "brand_campaign", bc.id,
                 detail={"brand": brand.name, "slots": len(bc.results), "games": len({r["application_id"] for r in bc.results})})
    return bc


def undo(db: Session, actor: str, bc: BrandCampaign) -> BrandCampaign:
    if bc.status == "undone":
        raise conflict("already_undone", "This brand campaign was already undone")
    for r in bc.results:
        a = db.get(Assignment, r["assignment_id"])
        if a and a.status == "active":
            remove_assignment(db, actor, a, "rolled_back")
        for rid in r.get("replaced_assignment_ids", []):
            old = db.get(Assignment, rid)
            if old and old.status == "removed" and old.removed_reason == "replaced":
                old.status, old.removed_reason, old.removed_at, old.removed_by = "active", None, None, None
                camp = db.get(Campaign, old.campaign_id)
                if camp and camp.status == "expired" and camp.is_direct:
                    camp.status = "approved"  # a one-click campaign emptied by the replacement comes back with its ad
    for camp in db.scalars(select(Campaign).where(Campaign.brand_campaign_id == bc.id)):
        if camp.status not in ("expired", "rejected"):
            camp.status = "expired"
    bc.status, bc.undone_at, bc.undone_by = "undone", clock.now(), actor
    db.flush()
    audit.record(db, actor, "brand_campaign.undo", "brand_campaign", bc.id, detail={"slots": len(bc.results)})
    return bc


def auto_join(db: Session, actor: str, app: Application) -> int:
    """A game added or updated while all-games brand campaigns run gets them on its matching slots."""
    now = clock.now()
    added = 0
    for bc in db.scalars(select(BrandCampaign).where(BrandCampaign.status == "active")):
        if bc.app_ids is not None or (bc.end_time and bc.end_time <= now):
            continue
        brand = db.get(Brand, bc.brand_id)
        done = {r["placement_id"] for r in bc.results}
        games = plan(db, brand, bc.asset_kinds, [app.id], skip_placements=done, exclude_campaign=bc.id)
        new = _apply_rows(db, actor, bc, brand, games)
        if new:
            bc.results = [*bc.results, *new]
            added += len(new)
            audit.record(db, actor, "brand_campaign.auto_join", "brand_campaign", bc.id, application_id=app.id,
                         detail={"app": app.app_key, "slots": len(new)})
    return added
