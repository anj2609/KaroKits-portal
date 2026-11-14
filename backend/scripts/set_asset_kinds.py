"""Gives every existing game slot its asset type, variant and part (the table below, agreed per game), then lists
slots whose own picture is not their type's proportions (for a redraw by the studio). Slots not in the table get
AdForge's suggestion. New games bring these in their adforge-game.json instead.

    python scripts/set_asset_kinds.py [--dry-run]
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

from app.db import SessionLocal  # noqa: E402
from app.models import Application, Placement  # noqa: E402
from app.routers.deps import touch  # noqa: E402
from app.services import audit, kinds  # noqa: E402

LANTERNS = {f"lantern_{c}{p}": ("lantern", c, part) for c in ("gold", "red", "teal", "violet")
            for p, part in (("", None), ("_left", "left_half"), ("_right", "right_half"))}
BRICKS = {f"brick{i}": ("brick", c, None) for i, c in enumerate(["blue", "green", "purple", "red", "orange", "sky"])}
BRICKS |= {f"brickcracked{i}": ("brick", c, "cracked") for i, c in enumerate(["blue", "green", "purple", "red", "orange", "sky"])}
BRICKS |= {"brickbonus": ("brick", "bonus", None), "brickstone": ("brick", "stone", None)}
FRUIT = {}
for fruit, files in {"apple": ("apple.png", "verticalstripapple.png", "applewrap.png"),
                     "banana": ("banana.webp", "verticalstripbananna.png", "wrappedd_banana.png"),
                     "grape": ("grape.png", "verticalstripgrapes.png", "wrapedgrape.png"),
                     "orange": ("orange.png", "verticalstriporange.png", "wrapedorange.png")}.items():
    for f, part in zip(files, (None, "striped", "wrapped")):
        FRUIT[f] = ("fruit", fruit, part)

TABLE = {
    "pop-rush": {"balloon": ("balloon", None, None), "top_banner": ("banner", None, None)},
    "pipe-pour": {"cup": ("cup", None, None), "poster": ("poster", None, None), "win_banner": ("banner", None, None)},
    "bounce-court": {"ball": ("ball", None, None), "court_logo": ("floor_logo", None, None), "hoop_sign": ("sign_plate", None, None),
                     "mural_wall": ("poster", None, None)},
    "slice": {**LANTERNS, "bonus_koi": ("mascot", None, None), "best_banner": ("banner", None, None)},
    "stack-tower": {"block_a": ("block", "coral", None), "block_b": ("block", "teal", None), "block_c": ("block", "yellow", None),
                    "billboard": ("poster", None, None), "best_banner": ("banner", None, None)},
    "alley-parkour": {"icon_energy": ("drink_bottle", None, None), "ui_banner_level": ("banner", None, None),
                      "ui_banner_sponsor": ("banner", None, None)},
    "brick-breaker": {**BRICKS, "paddle": ("paddle", "standard", None), "padcannon": ("paddle", "cannon", None),
                      "padsticky": ("paddle", "sticky", None), "padwide": ("paddle", "wide", None), "padwood": ("paddle", "wood", None),
                      "ball": ("ball", None, None), "rdcoin": ("coin", None, None), "rdstar": ("star", None, None),
                      "rdcrown": ("crown", None, None)},
    "fruit-match": {**FRUIT, "colorbomb.png": ("candy", None, None)},
    "sipstreak": {"ad_slots/water_bottle": ("drink_bottle", None, None), "ad_slots/summary_banner": ("banner", None, None)},
    "focusflow": {"images/coffee_cup": ("cup", None, None), "images/completion_illustration": ("poster", None, None),
                  "images/promo_banner": ("banner", None, None)},
}


def _find(table: dict, p: Placement):
    key = (p.asset_path or "").lower()
    pk = p.placement_key.split(".", 1)[1] if "." in p.placement_key else p.placement_key
    for k, v in table.items():
        if key == k or pk == k or pk.replace(".", "/") == k or key.rsplit(".", 1)[0].endswith(k):
            return v
    return None


def main(argv: list[str]) -> int:
    dry = "--dry-run" in argv
    with SessionLocal() as db:
        cat = kinds.kinds(db)
        redraw, touched = [], set()
        for app in db.scalars(select(Application).order_by(Application.name)):
            table = TABLE.get(app.app_key, {})
            for p in db.scalars(select(Placement).where(Placement.application_id == app.id, Placement.is_active.is_(True))
                                .order_by(Placement.placement_key)):
                v = _find(table, p)
                how = "table"
                if v is None:
                    g = kinds.suggest(p, cat)
                    v, how = (g["asset_kind"], g["variant"], g["part"]), "suggested"
                kind, variant, part = v
                print(f"{app.app_key:14} {p.placement_key:42} -> {kind or '-':13} {variant or '':8} {part or '':10} ({how})")
                if (p.asset_kind, p.variant, p.part) != (kind, variant, part):
                    p.asset_kind, p.variant, p.part = kind, variant, part
                    touched.add(app.id)
                    audit.record(db, "script:set_asset_kinds", "placement.asset_kind", "placement", p.id, application_id=app.id,
                                 placement_id=p.id, detail={"asset_kind": kind, "variant": variant, "part": part})
                if kind and kinds.ratio_off(p, cat[kind]):
                    fb = p.fallback or {}
                    redraw.append(f"{app.app_key}:{p.placement_key} is {fb.get('width')}x{fb.get('height')}, "
                                  f"{cat[kind].name} is {cat[kind].width}x{cat[kind].height}")
        print("\nNeeds a redraw to its type's proportions (until then the brand's picture is fitted inside):")
        print("\n".join("  " + r for r in redraw) or "  none")
        if dry:
            db.rollback()
            print("\n(dry run: nothing saved)")
        else:
            touch(db, *touched)
            db.commit()
            print(f"\nSaved; {len(touched)} apps fetch their new config.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
