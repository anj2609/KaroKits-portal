"""Store screenshots of each mechanic's best games (docs/ideas-spec.md §5b). Run after the agent writes mechanics.json
and before it writes ideas: for every mechanic, the top GAMES_PER_MECHANIC store games behind it (rising first, then
the most charts x countries, then rank) give up to SHOTS_PER_GAME portrait screenshots each, saved small in
`shots/<mechanic_id>/` with an index (`shots/index.md`). The agent looks at them so its ideas start from how the games
really look and play, not only from their store text. Screenshot links come from the stores themselves (the App Store
lookup, Google Play's details); nothing is invented and a game without screenshots is simply skipped."""
import io
import json
from pathlib import Path

from PIL import Image

from . import collectors
from .fetch import FetchError
from .signals import CHART_SOURCES
from .text import chart_name

GAMES_PER_MECHANIC = 2
SHOTS_PER_GAME = 2
MAX_SIDE = 640  # small enough to be cheap for the agent to look at, big enough to read a game board
SHOTS_DIR = "shots"


def _rank(s: dict) -> tuple:
    m = s.get("meta") or {}
    spread = m.get("spread_total") or m.get("spread") or 0
    rank = m.get("rank") if isinstance(m.get("rank"), int) else 999
    return (0 if m.get("rising") else 1, -(spread if isinstance(spread, int) else 0), rank)


def pick(mechanics: list[dict], signals: dict[str, dict]) -> dict[str, list[dict]]:
    """mechanic id -> its best store games (signals), at most GAMES_PER_MECHANIC, each game used once."""
    used: set[tuple[str, str]] = set()
    used_names: set[str] = set()
    out: dict[str, list[dict]] = {}
    for m in mechanics:
        if not isinstance(m, dict) or not m.get("id"):
            continue
        games = [signals[i] for i in m.get("seen_in") or [] if isinstance(i, str) and i in signals
                 and signals[i].get("source") in CHART_SOURCES and (signals[i].get("meta") or {}).get("app_id")]
        chosen = []
        for s in sorted(games, key=_rank):
            meta = s.get("meta") or {}
            key = (meta.get("store") or "apple", str(meta["app_id"]))
            name = chart_name(s.get("title", "")).lower()  # the same game on both stores counts once
            if key in used or name in used_names:
                continue
            used.add(key)
            used_names.add(name)
            chosen.append(s)
            if len(chosen) == GAMES_PER_MECHANIC:
                break
        out[m["id"]] = chosen
    return out


def apple_links(f, app_ids: list[str]) -> tuple[dict[str, list[str]], list[str]]:
    links, errs = {}, []
    for i in range(0, len(app_ids), 50):
        chunk = app_ids[i:i + 50]
        try:
            data = f.json(f"https://itunes.apple.com/lookup?id={','.join(chunk)}&country=us", retries=1)
        except FetchError as e:
            errs.append(f"App Store lookup: {e}")
            continue
        for r in data.get("results") or []:
            urls = [u for u in r.get("screenshotUrls") or [] if isinstance(u, str)]
            if r.get("trackId") and urls:
                links[str(r["trackId"])] = urls
    return links, errs


def play_links(runner, app_ids: list[str]) -> tuple[dict[str, list[str]], list[str]]:
    if not app_ids:
        return {}, []
    try:
        out = runner({"cmd": "details", "apps": [{"appId": a, "country": "us", "lang": "en"} for a in app_ids]})
    except FetchError as e:
        return {}, [f"Google Play details: {e}"]
    links = {r["app_id"]: [u for u in r.get("screenshots") or [] if isinstance(u, str)]
             for r in out.get("results") or [] if r.get("app_id")}
    return {k: v for k, v in links.items() if v}, [str(e) for e in out.get("errors") or []]


def _save(f, url: str, path: Path) -> bool:
    """Download one screenshot; keep it only if it is portrait (our games are portrait), shrunk to MAX_SIDE."""
    try:
        raw = f.get(url, retries=1)
        img = Image.open(io.BytesIO(raw))
        img.load()
    except (FetchError, OSError, ValueError):
        return False
    if img.height <= img.width:
        return False
    img = img.convert("RGB")
    img.thumbnail((MAX_SIDE, MAX_SIDE))
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, "JPEG", quality=80)
    return True


def take(folder: Path | str, fetcher=None, play_runner=None) -> dict:
    """Save the screenshots for a run folder's mechanics.json. Returns {"mechanics", "games", "shots", "errors", "index"}."""
    folder = Path(folder)
    mechanics = json.loads((folder / "mechanics.json").read_text(encoding="utf-8")).get("mechanics") or []
    signals = {s["id"]: s for s in json.loads((folder / "signals.json").read_text(encoding="utf-8")).get("signals") or []
               if isinstance(s, dict) and s.get("id")}
    chosen = pick(mechanics, signals)
    f = fetcher or collectors.fetcher()
    games = [s for ss in chosen.values() for s in ss]
    apple_ids = [str(s["meta"]["app_id"]) for s in games if (s["meta"].get("store") or "apple") == "apple"]
    play_ids = [str(s["meta"]["app_id"]) for s in games if s["meta"].get("store") == "play"]
    a_links, a_errs = apple_links(f, apple_ids)
    p_links, p_errs = play_links(play_runner or collectors.NodeRunner(timeout=300), play_ids)
    links = {("apple", k): v for k, v in a_links.items()} | {("play", k): v for k, v in p_links.items()}
    lines = ["# Screenshots of each mechanic's best store games",
             "Look at these before writing ideas: what the player sees and does, what makes it satisfying.", ""]
    n_shots = n_games = 0
    by_id = {m["id"]: m for m in mechanics if isinstance(m, dict) and m.get("id")}
    for mid, ss in chosen.items():
        m = by_id.get(mid, {})
        lines.append(f"## {mid}: {m.get('verb', '')} ({m.get('family', '')})")
        got_any = False
        for s in ss:
            meta = s["meta"]
            urls = links.get((meta.get("store") or "apple", str(meta["app_id"])), [])
            saved = []
            for url in urls:
                if len(saved) == SHOTS_PER_GAME:
                    break
                path = folder / SHOTS_DIR / mid / f"{meta.get('store') or 'apple'}-{meta['app_id']}-{len(saved) + 1}.jpg"
                if _save(f, url, path):
                    saved.append(path)
            if saved:
                got_any = True
                n_games += 1
                n_shots += len(saved)
                lines.append(f"- {s.get('title', '')} ({s['id']}): " + ", ".join(str(p).replace("\\", "/") for p in saved))
        if not got_any:
            lines.append("- no portrait screenshots found")
        lines.append("")
    index = folder / SHOTS_DIR / "index.md"
    index.parent.mkdir(parents=True, exist_ok=True)
    index.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"mechanics": len(chosen), "games": n_games, "shots": n_shots, "errors": (a_errs + p_errs)[:10], "index": str(index)}
