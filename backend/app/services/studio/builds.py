"""Studio builds (docs/studio-spec.md): "Build this" on an idea writes the studio's game request, adds the idea's new
objects to the catalogue, and starts `claude -p "/make-game requests/<game_id>.json"` in the studio folder in the
background. The floor is read from its stream-json log; the end state from the studio's own result file."""
import json
import os
import re
import subprocess
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ... import clock
from ...config import ROOT, get_settings, studio_env
from ...models import AssetKind, GameIdea, StudioBuild
from .. import kinds as kinds_svc
from ..research import jobs
from ..research.checks import NEW_SIZES, new_objects
from . import floor

ACTIVE = ("queued", "building")
LOG_NAME = "claude.log"
_floor_cache: dict[str, tuple[tuple, dict]] = {}


class BuildError(RuntimeError):
    pass


def studio_dir() -> Path:
    return Path(get_settings().studio_path)


def game_dir(game_id: str) -> Path:
    return Path(get_settings().games_root) / game_id


def game_id(title: str) -> str:
    """Kebab-case id from the title: the game folder, hub id and AdForge app id."""
    gid = re.sub(r"[^a-z0-9]+", "-", (title or "").lower()).strip("-")[:40].strip("-")
    if not gid or not gid[0].isalpha():
        gid = f"game-{gid}".strip("-")[:40]
    return gid


# ---------- the request ----------
def _kinds(db: Session) -> dict[str, AssetKind]:
    return kinds_svc.kinds(db)


def _kind_dicts(kinds: dict[str, AssetKind]) -> dict[str, dict]:
    return {k: {"name": v.name, "role": v.role, "universal": v.universal} for k, v in kinds.items()}


def request_from_idea(idea: GameIdea, kinds: dict[str, AssetKind], new: list[dict], started_by: str) -> dict:
    """The studio's game request (the shape /make-game reads, as App Factory wrote it) from an idea card."""
    d = idea.data or {}
    sizes = {k: f"{v.width}x{v.height}" for k, v in kinds.items()}
    sizes.update({o["key"]: NEW_SIZES.get(o["size"], o["size"]) for o in new})
    slots = []
    for o in d.get("ad_objects") or []:
        if not isinstance(o, dict):
            continue
        key = o.get("asset_kind") or o.get("key")
        if key in sizes:
            slots.append({"key": key, "kind": "object", "asset_type": key, "suggested_size": sizes[key], "what": o.get("role_in_play", "")})
    for o in new:
        if o["key"] not in {s["key"] for s in slots}:
            slots.append({"key": o["key"], "kind": "object", "asset_type": o["key"], "suggested_size": sizes[o["key"]], "what": o["role_in_play"]})
    title = (d.get("title") or idea.title or "").strip()
    return {
        "schema": 1, "id": game_id(title), "title": title, "pitch": d.get("pitch", ""),
        "genre": d.get("core_verb", ""), "core_action": d.get("player_action", ""), "win_lose": d.get("run_ends", ""),
        "mode": d.get("mode", ""), "session_seconds": d.get("session_seconds"), "look": d.get("look", ""),
        "theme": d.get("theme", ""), "twist": d.get("twist", ""), "themes": d.get("themes") or [],
        # the game the idea designed, word for word: the designer builds it, not a new game from the pitch
        "fun": d.get("fun", ""), "replay": d.get("replay", ""), "idle": d.get("idle", ""),
        "fantasy": d.get("fantasy", ""), "purpose": d.get("purpose", ""), "usp": d.get("usp", ""),
        "ad_slots": slots, "competitors": [],
        "from": {"idea_id": idea.id, "run_id": idea.run_id, "approved_by": started_by, "approved_at": clock.now().isoformat()},
    }


def add_new_kinds(db: Session, new: list[dict]) -> list[str]:
    """An idea's new objects join the catalogue when its game is built (docs/ideas-spec.md). Returns the added keys."""
    added = []
    for o in new:
        if db.get(AssetKind, o["key"]) is not None:
            continue
        w, h = (int(x) for x in NEW_SIZES.get(o["size"], o["size"]).split("x"))
        db.add(AssetKind(key=o["key"], name=o["name"] or o["key"].replace("_", " ").capitalize(), width=w, height=h,
                         shape=o["shape"], role=o["role"].replace(" ", "_")[:16], universal=bool(o["universal"]),
                         max_variants=1, hint=o["why_brandable"][:500] or None, is_active=True))
        added.append(o["key"])
    db.flush()
    return added


def write_kit_kinds(db: Session) -> Path:
    """The studio kit's copy of the catalogue (tools/asset-types.json, which the AdForge check reads), from the database,
    so a new object is a known asset type in the game the build makes."""
    path = studio_dir() / "kits" / "base" / "tools" / "asset-types.json"
    about = "AdForge's asset type catalogue (written by AdForge when a build starts). Every ad sprite is one of these, drawn at exactly its size and shape."
    try:
        about = json.loads(path.read_text(encoding="utf-8")).get("_about", about)
    except (OSError, ValueError):
        pass
    kinds = sorted(_kinds(db).values(), key=lambda k: k.key)
    body = {"_about": about, "kinds": [{"key": k.key, "name": k.name, "width": k.width, "height": k.height, "shape": k.shape,
                                       "role": k.role, "universal": k.universal, "category": k.category,
                                       "max_variants": k.max_variants, "hint": k.hint} for k in kinds]}
    path.write_text(json.dumps(body, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def write_request(req: dict) -> Path:
    d = studio_dir() / "requests"
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"{req['id']}.json"
    path.write_text(json.dumps(req, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (d / f"{req['id']}.result.json").write_text(json.dumps({"id": req["id"], "state": "queued", "at": clock.now().isoformat()},
                                                           indent=2) + "\n", encoding="utf-8")
    return path


def prepare(db: Session, idea: GameIdea, started_by: str) -> tuple[dict, list[str]]:
    """The request for an idea, after checking the game id is free. Adds the new objects (not committed)."""
    kinds = _kinds(db)
    new, errs = new_objects(idea.data or {}, _kind_dicts(kinds))
    if errs:
        raise BuildError("The idea's new objects are not valid: " + "; ".join(errs))
    req = request_from_idea(idea, kinds, new, started_by)
    if not req["title"]:
        raise BuildError("The idea has no title")
    if game_dir(req["id"]).exists():
        raise BuildError(f"A game folder {game_dir(req['id'])} already exists; rename the idea or remove that game first")
    if not req["ad_slots"]:
        raise BuildError("The idea has no ad objects from the catalogue")
    return req, add_new_kinds(db, new)


# ---------- the Claude run ----------
def command(claude: str, gid: str, resume_from: str | None = None) -> list[str]:
    s = get_settings()
    root = Path(s.games_root).parent  # the games and the hub (D:/games on the studio PC)
    prompt = f"/make-game requests/{gid}.json" + (f' resume from "{resume_from}"' if resume_from else "")
    return [claude, "-p", prompt, "--permission-mode", "auto",
            "--output-format", "stream-json", "--verbose", "--model", s.studio_model,
            "--add-dir", str(root).replace("\\", "/"), "--add-dir", str(ROOT).replace("\\", "/")]


def env() -> dict:
    s = get_settings()
    # CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS=0: wait for background agents however long they take (headless runs
    # otherwise stop an agent that is still working 10 minutes after the lead's last message)
    return {**os.environ, **studio_env(), "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1", "CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS": "0",
            "ADFORGE_EMAIL": s.admin_email, "ADFORGE_PASSWORD": s.admin_password, "ADFORGE_API": s.studio_api_url}


def launch(gid: str, log: Path, resume_from: str | None = None) -> int:
    """Start /make-game in the background. A resumed build appends to the same log, so the floor keeps the rooms
    already done."""
    claude = jobs.find_claude()
    if not claude:
        raise BuildError("The Claude Code command line was not found (set CLAUDE_BIN)")
    cwd = studio_dir()
    if not cwd.is_dir():
        raise BuildError(f"The studio folder {cwd} does not exist")
    cmd = command(claude, gid, resume_from)
    log.parent.mkdir(parents=True, exist_ok=True)
    flags = (subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW) if os.name == "nt" else 0
    with open(log, "ab" if resume_from else "wb") as out:
        out.write(f"\n$ claude -p \"{cmd[2]}\" (in {cwd})\n\n".encode())
        out.flush()
        proc = subprocess.Popen(cmd, cwd=cwd, env=env(), stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                creationflags=flags, start_new_session=os.name != "nt")
    with jobs._lock:
        jobs._procs[proc.pid] = proc
    return proc.pid


RESUME_STEPS = {"scout": "Style and brief", "designer": "Style and brief", "gameplay": "Foundation", "artist": "Foundation",
                "ui": "Foundation", "qa": "Checks", "ship": "Ship"}


def resume_step(b: StudioBuild) -> str:
    """Where a stopped build picks up: the step the lead last reported, else the first room not done."""
    parsed = parsed_log(b.log_path)
    if parsed.get("step"):
        return parsed["step"]
    for r in floor.rooms(parsed, running=False, build_status="failed"):
        if r["state"] != "done":
            return RESUME_STEPS.get(r["key"], "Checks")
    return "Ship"


def log_path(gid: str, build_id: str) -> Path:
    return studio_dir() / "process" / f"{gid}-{build_id[:8]}.{LOG_NAME}"


# ---------- state ----------
def studio_result(gid: str) -> dict:
    try:
        return json.loads((studio_dir() / "requests" / f"{gid}.result.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def set_status(b: StudioBuild, status: str, error: str | None = None) -> None:
    b.status = status
    b.error = error
    if status not in ACTIVE:
        b.finished_at = b.finished_at or clock.now()


def refresh(db: Session, b: StudioBuild) -> bool:
    """Is the build still going? When its Claude process has ended, the studio's result file says done or failed."""
    if b.status not in ACTIVE:
        return False
    if b.pid and jobs.alive(b.pid):
        if b.status != "building":
            b.status = "building"
            db.commit()
        return True
    res = studio_result(b.game_id)
    if res.get("state") == "done":
        set_status(b, "done")
    else:
        parsed = parsed_log(b.log_path)
        code = jobs.exit_code(b.pid)
        why = res.get("error") or parsed["result"] or "the studio did not report done"
        set_status(b, "failed", ("The build ended before the game shipped" + (f" (exit code {code})" if code is not None else "") +
                                 f": {why}")[:2000])
    db.commit()
    return False


def parsed_log(path: str | None) -> dict:
    """floor.read with a cache keyed on the log's size and time, so polling a long build stays cheap."""
    if not path:
        return floor.read(None)
    try:
        st = os.stat(path)
        key = (st.st_size, st.st_mtime_ns)
    except OSError:
        return floor.read(None)
    hit = _floor_cache.get(path)
    if hit and hit[0] == key:
        return hit[1]
    parsed = floor.read(path)
    _floor_cache[path] = (key, parsed)
    return parsed


def pictures(gid: str) -> int:
    d = game_dir(gid) / "assets" / "sprites"
    try:
        return sum(1 for p in d.iterdir() if p.suffix.lower() in (".png", ".webp"))
    except OSError:
        return 0


def out(b: StudioBuild, running: bool, with_floor: bool = True) -> dict:
    o = {"id": b.id, "game_id": b.game_id, "title": b.title, "idea_id": b.idea_id, "status": b.status, "running": running,
         "started_by": b.started_by, "started_at": b.started_at, "finished_at": b.finished_at, "error": b.error}
    if with_floor:
        parsed = parsed_log(b.log_path)
        o["rooms"] = floor.rooms(parsed, running=running, build_status=b.status, facts={"pictures": pictures(b.game_id)})
        o["claude"] = {"minutes": parsed["minutes"], "cost_usd": parsed["cost_usd"], "step": parsed["step"]}
        end = b.finished_at if not running and b.finished_at else clock.now()
        o["lead"] = {**floor.lead(parsed, o["rooms"], running=running, build_status=b.status),
                     "minutes": max(0, int((end - b.started_at).total_seconds() // 60)) if b.started_at else None}
    return o
