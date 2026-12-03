"""Publishing games to the Game Hub without a store release: AdForge keeps each published game's zip and icon, and the
hub reads the list at /api/v1/runtime/game-hub/games, shows new games and downloads a zip the first time it is played.

The package is the one the studio's ship step already made for the hub (`dart tool/sync_games.dart`): the hub folder's
assets/games/<id>.zip, its icon and its entry in assets/games/catalog.json. The hub folder is the one next to
GAMES_JSON_PATH, on the computer AdForge runs on."""
import hashlib
import json
import re
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import clock
from ..config import get_settings
from ..errors import bad_request, conflict, not_found
from ..models import Application, HubGame
from .storage import get_storage

_COLOR = re.compile(r"^#[0-9A-Fa-f]{6}$")
_ORIENTATIONS = {"portrait", "landscape", "any"}


def hub_root() -> Path:
    return Path(get_settings().games_json_path).parent


def packaged(app_key: str) -> dict | None:
    """The hub folder's package of this game (its catalog entry), or None when it has none."""
    try:
        catalog = json.loads((hub_root() / "assets" / "games" / "catalog.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return next((g for g in catalog.get("games", []) if g.get("id") == app_key), None)


def _file(rel: str | None) -> Path | None:
    """A catalog path (assets/games/...) as a file inside the hub folder, never outside it."""
    if not rel:
        return None
    root = hub_root().resolve()
    path = (root / rel).resolve()
    return path if root in path.parents and path.is_file() else None


def publish(db: Session, app: Application, by: str) -> HubGame:
    """Publish (or update) a game: store the hub folder's zip and icon and list it for the hub. Not committed."""
    entry = packaged(app.app_key)
    if entry is None:
        raise bad_request("not_packaged", f"The Game Hub has no package of {app.name} yet; the studio's ship step makes it "
                                          f"(dart tool/sync_games.dart {app.app_key} in the hub folder)")
    zip_path = _file(entry.get("archive"))
    if zip_path is None:
        raise bad_request("not_packaged", f"{app.name}'s package {entry.get('archive')} is missing from the hub folder")
    port, orientation, color = entry.get("port"), entry.get("orientation") or "portrait", entry.get("color") or "#7C4DFF"
    if isinstance(color, str) and re.fullmatch(r"[0-9A-Fa-f]{6}", color.strip()):
        color = "#" + color.strip()  # a colour written without its "#"
    if not isinstance(port, int) or not 1024 <= port <= 65535:
        raise bad_request("bad_package", f"{app.name}'s hub entry has a bad port ({port!r}); it needs a number from 1024 to 65535")
    if orientation not in _ORIENTATIONS:
        raise bad_request("bad_package", f"{app.name}'s hub entry has a bad orientation ({orientation!r}); "
                                         f"it needs portrait, landscape or any")
    if not isinstance(color, str) or not _COLOR.match(color):
        raise bad_request("bad_package", f"{app.name}'s hub entry has a bad colour ({color!r}); it needs a #RRGGBB colour")
    taken = db.scalar(select(HubGame).where(HubGame.port == port, HubGame.app_key != app.app_key))
    if taken is not None:
        raise conflict("port_taken", f"Port {port} is already {taken.title}'s in the hub; give {app.name} its own in games.json")

    data = zip_path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    storage = get_storage()
    package_key = f"hub/{digest}.zip"
    storage.save(package_key, data)
    icon_key = None
    icon_path = _file(entry.get("icon"))
    if icon_path is not None:
        icon = icon_path.read_bytes()
        icon_key = f"hub/{hashlib.sha256(icon).hexdigest()}.png"
        storage.save(icon_key, icon)

    game = db.scalar(select(HubGame).where(HubGame.app_key == app.app_key))
    if game is None:
        game = HubGame(application_id=app.id, app_key=app.app_key)
        db.add(game)
    game.title = (entry.get("title") or app.name)[:120]
    game.description = entry.get("description") or ""
    game.version = str(entry.get("version") or digest[:16])[:64]
    game.entry = entry.get("entry") or "index.html"
    game.port, game.orientation, game.color = port, orientation, color
    game.package_key, game.package_sha256, game.package_bytes = package_key, digest, len(data)
    game.icon_key = icon_key
    game.published, game.published_at, game.published_by = True, clock.now(), by
    return game


def unpublish(db: Session, app: Application) -> HubGame:
    game = db.scalar(select(HubGame).where(HubGame.app_key == app.app_key))
    if game is None or not game.published:
        raise not_found("published game")
    game.published = False
    return game


def status(db: Session, app: Application) -> dict:
    """For the app's page: what the hub folder has packaged, what is published, and whether publishing would update it."""
    entry = packaged(app.app_key)
    game = db.scalar(select(HubGame).where(HubGame.app_key == app.app_key))
    pub = admin_out(game) if game is not None and game.published else None
    return {"packaged": {"version": entry.get("version"), "title": entry.get("title")} if entry else None,
            "published": pub, "update_ready": bool(entry and (pub is None or pub["version"] != entry.get("version")))}


def admin_out(g: HubGame) -> dict:
    return {"app_key": g.app_key, "title": g.title, "version": g.version, "published": g.published, "package_bytes": g.package_bytes,
            "published_at": g.published_at, "published_by": g.published_by}


def runtime_list(db: Session, base: str) -> dict:
    """What the hub downloads: every published game, with absolute addresses for its zip and icon."""
    games = db.scalars(select(HubGame).where(HubGame.published).order_by(HubGame.published_at))
    return {"games": [{"id": g.app_key, "title": g.title, "description": g.description, "version": g.version, "entry": g.entry,
                       "port": g.port, "orientation": g.orientation, "color": g.color,
                       "archive_url": f"{base}/media/{g.package_key}", "sha256": g.package_sha256, "bytes": g.package_bytes,
                       "icon_url": f"{base}/media/{g.icon_key}" if g.icon_key else None} for g in games]}


def application(db: Session, app_id: str) -> Application:
    app = db.get(Application, app_id)
    if app is None:
        raise not_found("application")
    return app

