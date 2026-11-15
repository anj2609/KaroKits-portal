"""The asset type catalogue at work: which types a brand can supply, what a game slot is, the brand's checklist of
pictures to make, and the checks every uploaded picture gets.

A brand's checklist has one row per asset type that (a) the brand can supply (a universal type, one its industry
lists or one it also covers, not excluded) and (b) some active slot of the chosen games is. Each row has one upload box per variant the
games use (4 lantern colours), the exact size, shape and background, the games and slots that use it, and the
game's own picture of it as the example. Parts (lantern halves, cracked bricks) are not rows: they reuse the whole
piece's picture, cut by the game SDK to the part's outline.
"""
import io
import re
from types import SimpleNamespace

from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..catalogue import INDUSTRIES, KINDS
from ..errors import ApiError
from ..models import Application, AssetKind, Brand, BrandCampaign, Creative, IndustryFit, Placement

SHAPE_TOLERANCE = 0.03
MAIN = "main"  # the variant name of a type with one picture (stored as None)


# ---------- the catalogue ----------
def kinds(db: Session, *, active_only: bool = True) -> dict[str, AssetKind]:
    rows = list(db.scalars(select(AssetKind).order_by(AssetKind.key)))
    if not rows:  # an empty table (a fresh test database): the starting catalogue
        rows = [SimpleNamespace(**k, is_active=True) for k in KINDS]
    return {k.key: k for k in rows if k.is_active or not active_only}


def kind_out(k) -> dict:
    return {"key": k.key, "name": k.name, "width": k.width, "height": k.height, "size": f"{k.width}x{k.height}", "shape": k.shape,
            "transparent": k.shape != "rect", "role": k.role, "universal": k.universal, "category": k.category,
            "max_variants": k.max_variants, "hint": k.hint, "is_active": getattr(k, "is_active", True)}


def clean_kind(db: Session, key: str | None) -> str | None:
    if key in (None, ""):
        return None
    if key not in kinds(db):
        raise ApiError(422, "bad_asset_kind", f"Unknown asset type: {key}. See the catalogue.")
    return key


def industry(db: Session, key: str):
    row = db.get(IndustryFit, key)
    if row is not None and (row.name or row.asset_kinds):
        return row
    d = next((i for i in INDUSTRIES if i["key"] == key), None) or next(i for i in INDUSTRIES if i["key"] == "other")
    return SimpleNamespace(industry=key, name=(row.name if row else None) or d["name"], asset_kinds=d["asset_kinds"],
                           themes=(row.themes if row and row.themes else d["themes"]), sensitive=d["sensitive"], labels=[])


def industries(db: Session) -> list:
    keys = list(dict.fromkeys([i["key"] for i in INDUSTRIES] + list(db.scalars(select(IndustryFit.industry)))))
    return [industry(db, k) for k in keys]


def industry_out(i) -> dict:
    return {"industry": i.industry, "name": i.name or i.industry.replace("_", " ").capitalize(), "asset_kinds": list(i.asset_kinds or []),
            "themes": list(i.themes or []), "sensitive": bool(i.sensitive)}


def sensitive_only_kinds(db: Session) -> set[str]:
    """Product asset types that only sensitive industries (alcohol, gambling) list: no other brand may take them on."""
    inds = industries(db)
    safe = {k for i in inds if not i.sensitive for k in (i.asset_kinds or [])}
    return {k for i in inds if i.sensitive for k in (i.asset_kinds or [])} - safe


def brand_kinds(db: Session, brand: Brand) -> set[str]:
    """Every asset type this brand can supply: universal ones, its industry's and the ones it also covers, minus what it
    excludes. A brand of a sensitive industry supplies nothing, whatever it also covers."""
    ind = industry(db, brand.industry)
    if ind.sensitive:
        return set()
    cat = kinds(db)
    allowed = {k for k, v in cat.items() if v.universal} | {k for k in (ind.asset_kinds or []) if k in cat}
    also = {k for k in (getattr(brand, "also_covers", None) or []) if k in cat}
    if also:
        also -= sensitive_only_kinds(db)
    return (allowed | also) - set(brand.excluded_kinds or [])


def clean_also_covers(db: Session, keys: list[str], industry_key: str, excluded: list[str]) -> list[str]:
    """Validate a brand's also_covers: known active asset types, not already universal or its industry's, not excluded,
    not a type only sensitive industries supply, and never for a brand of a sensitive industry."""
    keys = [k.strip() for k in dict.fromkeys(keys or []) if k and k.strip()]
    if not keys:
        return []
    ind = industry(db, industry_key)
    if ind.sensitive:
        raise ApiError(422, "sensitive_industry", f"A {ind.name} brand is placed nowhere until its industry is edited, so it can't "
                                                  "cover other asset types")
    cat, risky = kinds(db), sensitive_only_kinds(db)
    for k in keys:
        if k not in cat:
            raise ApiError(422, "bad_asset_kind", f"Unknown asset type: {k}. See the catalogue.")
        name = cat[k].name
        if cat[k].universal:
            raise ApiError(422, "already_covered", f"{name} is universal: every brand supplies it already")
        if k in (ind.asset_kinds or []):
            raise ApiError(422, "already_covered", f"{name} is already one of the {ind.name} industry's asset types")
        if k in (excluded or []):
            raise ApiError(422, "kind_excluded", f"{name} is excluded for this brand: remove it from the exclusions first")
        if k in risky:
            raise ApiError(422, "sensitive_kind", f"{name} is only supplied by sensitive industries, so no other brand can cover it")
    return keys


def prune_also_covers(db: Session, keys: list[str], industry_key: str, excluded: list[str]) -> list[str]:
    """After an industry or exclusion change: drop the also_covers entries that are now the industry's own or excluded
    (or every one, for a sensitive industry)."""
    ind = industry(db, industry_key)
    if ind.sensitive:
        return []
    cat = kinds(db)
    return [k for k in keys or [] if k not in (ind.asset_kinds or []) and k not in (excluded or []) and not (k in cat and cat[k].universal)]


# ---------- what a slot is ----------
_KIND_WORDS = {
    "balloon": ["balloon"], "lantern": ["lantern"], "block": ["block", "crate"], "brick": ["brick"],
    "paddle": ["paddle", "pad", "platform"], "coin": ["coin", "token"], "star": ["star"], "gem": ["gem", "jewel", "diamond"],
    "crown": ["crown", "trophy"], "mascot": ["koi", "fish", "mascot", "character"], "ball": ["ball"],
    "cup": ["cup", "mug", "coffee"], "drink_can": ["can", "soda", "cola"], "drink_bottle": ["bottle", "energy", "water"],
    "fruit": ["fruit", "apple", "banana", "bananna", "grape", "grapes", "orange", "cherry", "strawberry", "watermelon", "lemon", "pear"],
    "candy": ["candy", "sweet", "colorbomb", "bomb", "lollipop"], "sneaker": ["shoe", "sneaker"], "phone": ["phone"],
    "headphones": ["headphone", "headphones"], "car": ["car"], "handbag": ["bag", "handbag"],
    "floor_logo": ["logo"], "sign_plate": ["plate", "sign"], "banner": ["banner", "ribbon", "strip", "flag", "ticker"],
    "poster": ["poster", "mural", "billboard", "painting", "illustration"],
}
_COLOURS = ["red", "teal", "gold", "golden", "violet", "purple", "blue", "green", "orange", "yellow", "coral", "pink", "sky", "white",
            "black", "silver", "stone", "bonus", "wood"]
_PARTS = {"left": "left_half", "right": "right_half", "cracked": "cracked", "striped": "striped", "verticalstrip": "striped",
          "wrapped": "wrapped", "wrap": "wrapped", "wraped": "wrapped", "wrappedd": "wrapped"}


def _words(p: Placement) -> list[str]:
    text = " ".join(filter(None, [(p.asset_path or p.placement_key or "").replace("sprite.", " "), p.name])).lower()
    return re.findall(r"[a-z]+", re.sub(r"\.(png|jpe?g|webp)", " ", text))


def suggest(p: Placement, cat: dict | None = None) -> dict:
    """A best guess at the slot's asset type, variant and part from its key, name and shape. Backgrounds get nothing."""
    from .brands import is_background, ratio_of
    if is_background(p):
        return {"asset_kind": None, "variant": None, "part": None}
    words = _words(p)
    kind = next((k for k, ws in _KIND_WORDS.items() if any(w in ws for w in words)), None)
    if kind is None:  # joined words ("wrapedgrape", "verticalstripbananna")
        kind = next((k for k, ws in _KIND_WORDS.items() if any(len(x) >= 4 and x in w for w in words for x in ws)), None)
    if kind in ("drink_bottle",) and "power" in words and "energy" not in words:
        kind = None
    if kind is None:
        r = ratio_of(p)
        kind = "banner" if r and r >= 3.6 else "poster" if r and 1.3 <= r < 2.2 else None
    part = next((v for w in words for k, v in _PARTS.items() if w == k or (len(k) >= 4 and w.startswith(k) and w != k + "s")), None)
    variant = next((("gold" if w == "golden" else w) for w in words if w in _COLOURS and not (kind == "fruit" and w == "orange")), None)
    if variant is None and kind == "fruit":
        variant = next((x for w in words for x in ("apple", "banana", "bananna", "grape", "orange", "cherry", "lemon", "pear", "strawberry",
                                                   "watermelon") if x in w), None)
        variant = {"bananna": "banana"}.get(variant, variant)
    if variant is None:
        m = re.search(r"(\d+)$", re.sub(r"\.(png|jpe?g|webp)$", "", (p.asset_path or "")))
        variant = m.group(1) if m and kind in ("brick", "block", "lantern", "balloon", "gem") else None
    if cat is not None and kind not in cat:
        kind = None
    return {"asset_kind": kind, "variant": variant, "part": part}


def ratio_off(p: Placement, k) -> bool:
    """True when the slot's own picture isn't the asset type's proportions: listed for a redraw by the studio; until then
    the brand's picture is fitted inside it, keeping its proportions."""
    from .brands import ratio_of
    r = ratio_of(p)
    want = k.width / k.height
    return bool(r) and abs(r - want) / want > SHAPE_TOLERANCE


def media_url(base: str, key: str | None) -> str | None:
    return f"{base}/media/{key}" if key else None


# ---------- the brand's checklist ----------
def kit_pictures(db: Session, brand: Brand, *, approved_only: bool = False) -> list[Creative]:
    stmt = select(Creative).where(Creative.brand_id == brand.id, Creative.asset_kind.is_not(None), Creative.is_active.is_(True))
    if approved_only:
        stmt = stmt.where(Creative.approval_status == "approved")
    return list(db.scalars(stmt.order_by(Creative.created_at.desc())))


def slot_variants(slots: list[Placement], k) -> list[str]:
    """The variants a set of slots of one type uses, in order (a type with one picture: ["main"])."""
    names = list(dict.fromkeys(s.variant for s in sorted(slots, key=lambda s: s.placement_key) if s.variant))
    return (names or [MAIN])[: max(1, k.max_variants)]


def checklist(db: Session, brand: Brand, base: str, app_ids: list[str] | None = None) -> dict:
    cat = kinds(db)
    allowed = brand_kinds(db, brand)
    also = set(brand.also_covers or []) - set((industry(db, brand.industry).asset_kinds or []))
    apps = {a.id: a for a in db.scalars(select(Application).where(Application.integration_enabled.is_(True)).order_by(Application.name))
            if (app_ids is None or a.id in app_ids or a.app_key in app_ids) and a.id not in (brand.excluded_app_ids or [])}
    slots = [p for p in db.scalars(select(Placement).where(Placement.is_active.is_(True), Placement.asset_kind.is_not(None))
                                   .order_by(Placement.placement_key)) if p.application_id in apps]
    last_run = db.scalar(select(BrandCampaign.created_at).where(BrandCampaign.brand_id == brand.id, BrandCampaign.status == "active")
                         .order_by(BrandCampaign.created_at.desc()).limit(1))
    pictures = kit_pictures(db, brand)
    by_kind: dict[str, list[Placement]] = {}
    for p in slots:
        by_kind.setdefault(p.asset_kind, []).append(p)
    rows, unusable = [], []
    for key, ps in sorted(by_kind.items(), key=lambda kv: (cat[kv[0]].role != "play_piece" if kv[0] in cat else True, kv[0])):
        k = cat.get(key)
        if k is None:
            continue
        if key not in allowed:
            unusable.append({"kind": kind_out(k), "slots": len(ps)})
            continue
        variants = slot_variants(ps, k)
        games = {}
        for p in ps:
            g = games.setdefault(p.application_id, {"app_key": apps[p.application_id].app_key, "name": apps[p.application_id].name,
                                                     "slots": 0, "new": False, "examples": []})
            g["slots"] += 1
            if last_run and p.created_at and p.created_at > last_run:
                g["new"] = True
            if not p.part and (p.variant or MAIN) not in {e["variant"] for e in g["examples"]}:
                g["examples"].append({"placement_id": p.id, "placement_key": p.placement_key, "name": p.name,
                                      "variant": p.variant or MAIN, "url": media_url(base, (p.fallback or {}).get("storage_key")),
                                      "size": "x".join(map(str, (p.fallback or {}).get("width") and [p.fallback["width"], p.fallback["height"]] or [])) or None,
                                      "redraw": ratio_off(p, k)})
        boxes = []
        for v in variants:
            pic = next((c for c in pictures if c.asset_kind == key and (c.variant or MAIN) == v), None)
            example = next((e for g in games.values() for e in g["examples"] if e["variant"] == v), None) or \
                next((e for g in games.values() for e in g["examples"]), None)
            status = "missing" if pic is None else "problem" if pic.approval_status == "rejected" else \
                "approved" if pic.approval_status == "approved" else "uploaded"
            boxes.append({"variant": v, "label": "The picture" if v == MAIN else v.replace("_", " ").capitalize(), "status": status,
                          "example": example, "picture": None if pic is None else {
                              "creative_id": pic.id, "url": media_url(base, pic.storage_key), "width": pic.width, "height": pic.height,
                              "approval_status": pic.approval_status}})
        done = sum(1 for b in boxes if b["status"] == "approved")
        rows.append({"kind": kind_out(k), "games": list(games.values()), "slots": len(ps), "variants": boxes, "done": done,
                     "also_covered": key in also,
                     "status": "done" if done == len(boxes) else "problem" if any(b["status"] == "problem" for b in boxes)
                     else "partial" if done else "missing",
                     "new_for": [g["name"] for g in games.values() if g["new"] and done < len(boxes)],
                     "redraw": sorted({f"{g['name']}: {e['name']}" for g in games.values() for e in g["examples"] if e["redraw"]})})
    total = sum(len(r["variants"]) for r in rows)
    done = sum(r["done"] for r in rows)
    ind = industry(db, brand.industry)
    return {"brand": {"id": brand.id, "name": brand.name, "industry": brand.industry, "colours": brand.colours or [],
                      "also_covers": list(brand.also_covers or [])},
            "industry": industry_out(ind), "progress": {"done": done, "total": total},
            "games": [{"application_id": a.id, "app_key": a.app_key, "name": a.name} for a in apps.values()],
            "rows": rows, "not_for_this_brand": unusable}


# ---------- checks on an uploaded picture ----------
def _alpha(img: Image.Image, side: int = 64) -> list[int]:
    return list(img.convert("RGBA").getchannel("A").resize((side, side)).tobytes())


def check_picture(db: Session, k, data: bytes, example: Placement | None = None) -> tuple[list[str], list[str]]:
    """(problems that refuse the picture, warnings shown beside it)."""
    from .images import inspect_image
    from .storage import get_storage
    errors, warnings = [], []
    try:
        _fmt, w, h, alpha = inspect_image(data)
        img = Image.open(io.BytesIO(data))
    except Exception:  # noqa: BLE001
        return ["This isn't a PNG, JPEG or WebP picture"], []
    want = k.width / k.height
    if abs(w / h - want) / want > SHAPE_TOLERANCE:
        errors.append(f"Wrong shape: {k.name} needs {k.width}×{k.height} (or bigger in the same proportions); this is {w}×{h}")
    elif w < k.width:
        errors.append(f"Too small: {k.name} needs at least {k.width}×{k.height}; this is {w}×{h}")
    if k.shape != "rect" and not alpha:
        errors.append(f"Needs a transparent background: {k.name} is cut to its outline, so everything around the object must be see-through")
    if errors:
        return errors, warnings
    a = _alpha(img)
    solid = sum(1 for v in a if v > 128) / len(a)
    if k.shape == "rect" and alpha and solid < 0.97:
        warnings.append("Has see-through parts; this type is a full rectangle, so the game's background shows through them")
    if k.shape != "rect":
        if solid < 0.08:
            errors.append("Almost empty: the object covers less than 8% of the picture")
        elif solid > 0.97:
            warnings.append("Fills the whole square: the object should have its own outline with see-through around it")
        if k.shape == "round":
            corners = [a[0], a[63], a[64 * 63], a[64 * 64 - 1]]
            if any(v > 128 for v in corners):
                warnings.append("Not round: the corners should be see-through")
    if example is not None and k.shape != "rect" and (example.fallback or {}).get("storage_key"):
        try:
            mine = [v > 128 for v in a]
            theirs = [v > 128 for v in _alpha(Image.open(io.BytesIO(get_storage().read(example.fallback["storage_key"]))))]
            union = sum(1 for x, y in zip(mine, theirs) if x or y) or 1
            iou = sum(1 for x, y in zip(mine, theirs) if x and y) / union
            if iou < 0.5:
                warnings.append(f"Its outline is quite different from the game's own {example.name.lower()}; players tap the game's "
                                "outline, so check the preview looks right")
        except Exception:  # noqa: BLE001  # no example picture: skip the comparison
            pass
    return errors, warnings
