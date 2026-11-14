"""context.json (docs/ideas-spec.md §4): what the agent needs from AdForge, and nothing that would steer the ideas
towards what we already have. The asset type catalogue (what an ad object can be), the studio's rules, and our games'
titles and descriptions (only so an idea is not a copy of one of them). No analytics, no brand demand: ideas come
from the market, never from our own numbers."""
import json
from pathlib import Path

from sqlalchemy.orm import Session

from ...config import get_settings
from .. import kinds as kinds_svc

RULES = ["casual, portrait, one thumb, played on phones (HTML5 inside our Android-first hub app)",
         "runs or levels of 30 s to 2 min", "at least 4 ad objects, at least one of them the piece you play with; never the background",
         "2D Phaser, buildable by the studio in one pass", "no gambling, not aimed at children, no graphic violence",
         "original: mechanics may be reused, never another game's art, characters, names, UI or level design",
         "at most 3 ideas per mechanic family"]


def our_games_list() -> list[dict]:
    """The hub's games (games.json): id, title, description. A missing or unreadable file is an empty list."""
    try:
        data = json.loads(Path(get_settings().games_json_path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [{"id": g["id"], "title": g.get("title") or g["id"], "description": g.get("description") or ""}
            for g in data.get("games", []) if isinstance(g, dict) and g.get("id")]


def asset_kinds(db: Session) -> list[dict]:
    return [{"key": k.key, "name": k.name, "role": k.role, "universal": bool(k.universal), "size": f"{k.width}x{k.height}", "shape": k.shape}
            for k in kinds_svc.kinds(db).values()]


def build(db: Session) -> dict:
    return {"asset_kinds": asset_kinds(db), "our_games": our_games_list(), "rules": RULES,
            "new_object_sizes": {"piece": "256x256", "bar": "512x128", "banner": "1024x256", "poster": "768x512"}}
