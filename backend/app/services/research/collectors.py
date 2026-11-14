"""The sources (docs/ideas-spec.md §2). Each collector returns (status, items): status is
{"key", "ok", "items", "error"} (plus "skipped": true for a source that is not configured); a source whose every
request failed is ok=false with the error, never filled in. Our games are played on phones, so the market read is
MOBILE: the App Store and Google Play casual, puzzle and word charts, and YouTube's new mobile game videos; the HTML5
web portals are a minor signal. Only titles, summaries and short review texts are kept: no reviewer or poster names."""
import json
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta
from email.utils import parsedate_to_datetime
from html.entities import name2codepoint
from urllib.parse import quote

from ...config import ROOT, get_settings
from .fetch import FetchError, Fetcher
from .text import clean

COUNTRIES = ("us", "gb", "in", "br", "de", "jp")
GENRES = {"7003": "Casual", "7012": "Puzzle", "7019": "Word"}  # the kinds of game we make ("All Games" is mostly shooters, RPGs)
PLAY_CATEGORIES = {"GAME_CASUAL": "casual", "GAME_PUZZLE": "puzzle", "GAME_WORD": "word"}  # Play category -> stored genre code
PLAY_COLLECTIONS = {"free": "TOP_FREE", "grossing": "GROSSING"}
PLAY_LANG = {"us": "en", "gb": "en", "in": "en", "br": "pt", "de": "de", "jp": "ja"}
GENRE_NAMES = {**GENRES, "6014": "Games", "casual": "Casual", "puzzle": "Puzzle", "word": "Word"}
STORE_NAMES = {"apple": "App Store", "play": "Google Play"}
GPLAY_DIR = ROOT / "backend" / "tools" / "gplay"
YT_SEARCH = "https://www.googleapis.com/youtube/v3/search"
YT_VIDEOS = "https://www.googleapis.com/youtube/v3/videos"
YT_DAYS = 14
YT_PER_SEARCH = 10
CHARTS = {"free": "topfreeapplications", "grossing": "topgrossingapplications"}
NEW_COUNTRIES = ("us", "gb")
NEWS_FEEDS = ("https://www.gamerefinery.com/feed/", "https://mobilegamer.biz/feed/", "https://www.pocketgamer.biz/rss/",
              "https://naavik.co/feed", "https://www.deconstructoroffun.com/blog?format=rss")
SUBREDDITS = ("AndroidGaming", "iosgaming", "MobileGaming", "incremental_games")
GD_URL = ("https://catalog.api.gamedistribution.com/api/v2.0/rss/All/?collection=all&categories=All&type=all&amount=100&page=1"
          "&format=json")
ITCH_URL = "https://itch.io/games/html5/new-and-popular.xml"
REDDIT_HOST = "www.reddit.com"
TEXT_MAX = 400
NEWS_PER_FEED = 20


def status(key: str, ok_n: int, fail: list[str], items: int) -> dict:
    """ok when at least one request worked; the failures are named in error either way."""
    err = None
    if fail:
        err = (f"{len(fail)} of {ok_n + len(fail)} requests failed: " if ok_n else "") + "; ".join(dict.fromkeys(fail))[:500]
    return {"key": key, "ok": ok_n > 0, "items": items, "error": err}


def _label(d: dict, *path):
    for p in path:
        if not isinstance(d, dict):
            return None
        d = d.get(p)
    return d


def _release(s: str | None) -> date | None:
    if not s:
        return None
    try:
        return date.fromisoformat(s[:10])
    except ValueError:
        return None


def parse_apple_feed(data: dict, country: str, chart: str, genre: str) -> list[dict]:
    entries = _label(data, "feed", "entry") or []
    if isinstance(entries, dict):
        entries = [entries]
    out = []
    for i, e in enumerate(entries, 1):
        app_id = _label(e, "id", "attributes", "im:id")
        name = _label(e, "im:name", "label")
        if not app_id or not name:
            continue
        links = e.get("link") if isinstance(e.get("link"), list) else [e.get("link") or {}]
        url = next((_label(lk, "attributes", "href") for lk in links if _label(lk, "attributes", "rel") == "alternate"), None)
        out.append({"store": "apple", "country": country, "chart": chart, "genre": genre, "rank": i, "app_id": str(app_id), "name": clean(name, 300),
                    "release": _release(_label(e, "im:releaseDate", "label")), "summary": clean(_label(e, "summary", "label"), TEXT_MAX),
                    "category": _label(e, "category", "attributes", "label") or "Games",
                    "url": (url or f"https://apps.apple.com/{country}/app/id{app_id}").split("?")[0]})
    return out


def apple_charts(f: Fetcher) -> tuple[dict, list[dict]]:
    out, ok, fail = [], 0, []
    for cc in COUNTRIES:
        for chart, path in CHARTS.items():
            for g in GENRES:
                url = f"https://itunes.apple.com/{cc}/rss/{path}/limit=100/genre={g}/json"
                try:
                    rows = parse_apple_feed(f.json(url, retries=1), cc, chart, g)
                    ok += 1
                    out += rows
                except FetchError as e:
                    fail.append(f"{cc}/{chart}/{g}: {e}")
    return status("apple_chart", ok, fail, len(out)), out


def apple_new(f: Fetcher) -> tuple[dict, list[dict]]:
    out, ok, fail = [], 0, []
    for cc in NEW_COUNTRIES:
        try:
            out += parse_apple_feed(f.json(f"https://itunes.apple.com/{cc}/rss/newfreeapplications/limit=100/genre=6014/json", retries=1),
                                    cc, "new", "6014")
            ok += 1
        except FetchError as e:
            fail.append(f"{cc}: {e}")
    return status("apple_new", ok, fail, len(out)), out


def apple_lookup(f: Fetcher, ids: list[str]) -> tuple[dict, dict[str, int]]:
    counts, ok, fail = {}, 0, []
    for i in range(0, len(ids), 100):
        chunk = ids[i:i + 100]
        try:
            data = f.json(f"https://itunes.apple.com/lookup?id={','.join(chunk)}&country=us", retries=1)
            ok += 1
            for r in data.get("results") or []:
                if r.get("trackId") and isinstance(r.get("userRatingCount"), int):
                    counts[str(r["trackId"])] = r["userRatingCount"]
        except FetchError as e:
            fail.append(str(e))
    if not ids:
        return {"key": "apple_lookup", "ok": True, "items": 0, "error": None}, counts
    return status("apple_lookup", ok, fail, len(counts)), counts


def apple_reviews(f: Fetcher, apps: list[dict], low_max: int = 8, high_max: int = 4) -> tuple[dict, list[dict]]:
    """apps: [{app_id, name, country}]. Keeps 1-3 star reviews (complaints) and 4-5 star ones (what players love);
    the reviewer's name is never read."""
    out, ok, fail = [], 0, []
    for a in apps:
        url = f"https://itunes.apple.com/{a['country']}/rss/customerreviews/page=1/id={a['app_id']}/sortBy=mostRecent/json"
        try:
            data = f.json(url, retries=1)
            ok += 1
        except FetchError as e:
            fail.append(f"{a['app_id']}: {e}")
            continue
        entries = _label(data, "feed", "entry") or []
        if isinstance(entries, dict):
            entries = [entries]
        low = high = 0
        for e in entries:
            try:
                stars = int(_label(e, "im:rating", "label") or 0)
            except ValueError:
                continue
            text = clean(_label(e, "content", "label"), TEXT_MAX)
            if not stars or not text:
                continue
            if stars <= 3 and low < low_max:
                low += 1
            elif stars >= 4 and high < high_max:
                high += 1
            else:
                continue
            out.append({"store": "apple", "review_id": str(_label(e, "id", "label") or ""), "app_id": a["app_id"], "app_name": a["name"], "country": a["country"],
                        "stars": stars, "title": clean(_label(e, "title", "label"), 120), "text": text,
                        "url": f"https://apps.apple.com/{a['country']}/app/id{a['app_id']}?see-all=reviews"})
    if not apps:
        return {"key": "apple_reviews", "ok": True, "items": 0, "error": None}, out
    return status("apple_reviews", ok, fail, len(out)), out


def gamedistribution(f: Fetcher) -> tuple[dict, list[dict]]:
    try:
        data = f.json(GD_URL, retries=3)
    except FetchError as e:
        return status("web_gamedistribution", 0, [str(e)], 0), []
    out = []
    for g in data if isinstance(data, list) else []:
        title, url = clean(g.get("Title"), 200), g.get("Url")
        if not title or not url:
            continue
        cats = ", ".join(clean(c) for c in (g.get("Category") or [])[:3])
        tags = ", ".join(clean(t) for t in (g.get("Tag") or [])[:6])
        text = clean(" · ".join(x for x in (cats, clean(g.get("Description")), clean(g.get("Instructions")), tags and f"tags: {tags}") if x),
                     TEXT_MAX)
        out.append({"title": title, "url": url, "text": text, "mobile": str(g.get("Mobile")).lower() == "true"})
    return status("web_gamedistribution", 1, [], len(out)), out


# ---------- RSS / Atom ----------
ATOM = "{http://www.w3.org/2005/Atom}"


def _date(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        return parsedate_to_datetime(s)
    except (TypeError, ValueError):
        pass
    try:
        return datetime.fromisoformat(s.strip().replace("Z", "+00:00"))
    except ValueError:
        return None


_REDDIT_NOISE = re.compile(r"submitted by\s+/?u/\S+|/?u/[A-Za-z0-9_-]+|\[link\]|\[comments\]", re.I)


_ENTITY = re.compile(rb"&([A-Za-z][A-Za-z0-9]*);")
_XML_ENTITIES = {b"amp", b"lt", b"gt", b"quot", b"apos"}


def _xml_entities(body: bytes) -> bytes:
    """Feeds that use HTML entities (&nbsp;, &rsquo;) are not valid XML: make them numeric references."""
    def fix(m):
        name = m.group(1)
        if name in _XML_ENTITIES:
            return m.group(0)
        cp = name2codepoint.get(name.decode())
        return f"&#{cp};".encode() if cp else b" "
    return _ENTITY.sub(fix, body)


def parse_feed(body: bytes) -> list[dict]:
    """RSS 2.0 items or Atom entries: [{title, url, text, date}] (authors are never read)."""
    try:
        root = ET.fromstring(body)
    except ET.ParseError:
        root = ET.fromstring(_xml_entities(body))
    out = []
    for it in root.iter("item"):
        out.append({"title": clean(it.findtext("plainTitle") or it.findtext("title"), 200), "url": (it.findtext("link") or "").strip(),
                    "text": clean(it.findtext("description"), 2000), "date": _date(it.findtext("pubDate"))})
    for it in root.iter(f"{ATOM}entry"):
        link = next((lk.get("href") for lk in it.findall(f"{ATOM}link") if lk.get("rel", "alternate") == "alternate"), None)
        body_txt = it.findtext(f"{ATOM}content") or it.findtext(f"{ATOM}summary")
        out.append({"title": clean(it.findtext(f"{ATOM}title"), 200), "url": (link or "").strip(), "text": clean(body_txt, 2000),
                    "date": _date(it.findtext(f"{ATOM}updated") or it.findtext(f"{ATOM}published"))})
    return [x for x in out if x["title"] and x["url"]]


def itch(f: Fetcher) -> tuple[dict, list[dict]]:
    try:
        items = parse_feed(f.get(ITCH_URL, retries=1))
    except (FetchError, ET.ParseError) as e:
        return status("web_itch", 0, [str(e)[:200]], 0), []
    for x in items:
        x["text"] = clean(x["text"], TEXT_MAX)
    return status("web_itch", 1, [], len(items)), items


def news(f: Fetcher, per_feed: int = NEWS_PER_FEED) -> tuple[dict, list[dict]]:
    out, ok, fail = [], 0, []
    for url in NEWS_FEEDS:
        try:
            items = parse_feed(f.get(url, retries=1))
            ok += 1
        except (FetchError, ET.ParseError) as e:
            fail.append(f"{url.split('/')[2]}: {str(e)[:100]}")
            continue
        items.sort(key=lambda x: x["date"].timestamp() if x["date"] else 0, reverse=True)
        for x in items[:per_feed]:
            x["text"], x["site"] = clean(x["text"], TEXT_MAX), url.split("/")[2]
            out.append(x)
    return status("news", ok, fail, len(out)), out


def reddit(f: Fetcher) -> tuple[dict, list[dict]]:
    out, ok, fail = [], 0, []
    for sub in SUBREDDITS:
        try:
            items = parse_feed(f.get(f"https://{REDDIT_HOST}/r/{sub}/top/.rss?t=week", retries=1, retry_on=(429,), backoff=30))
            ok += 1
        except (FetchError, ET.ParseError) as e:
            fail.append(f"r/{sub}: {str(e)[:100]}")
            continue
        for x in items:
            x["text"] = clean(_REDDIT_NOISE.sub(" ", x["text"]), TEXT_MAX)
            x["sub"] = sub
            out.append(x)
    return status("reddit", ok, fail, len(out)), out


# ---------- Google Play (through backend/tools/gplay, a Node script around the google-play-scraper library) ----------
class NodeRunner:
    """Runs gplay.mjs with one job (JSON on stdin) and returns its JSON answer. A missing Node or library, a crash or a
    timeout is a FetchError: the source fails, nothing is filled in. The script itself waits >= 1 s between calls."""

    def __init__(self, timeout: float = 1800):
        self.timeout = timeout

    def __call__(self, job: dict) -> dict:
        node = shutil.which(get_settings().node_bin)
        if not node:
            raise FetchError("Node.js was not found (set NODE_BIN)")
        if not (GPLAY_DIR / "node_modules" / "google-play-scraper").is_dir():
            raise FetchError("google-play-scraper is not installed: run npm install in backend/tools/gplay")
        try:
            p = subprocess.run([node, str(GPLAY_DIR / "gplay.mjs")], input=json.dumps(job).encode(), capture_output=True,
                               timeout=self.timeout, cwd=GPLAY_DIR, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except subprocess.TimeoutExpired:
            raise FetchError(f"Google Play {job.get('cmd')} took over {self.timeout:.0f} s") from None
        try:
            out = json.loads(p.stdout.decode("utf-8", errors="replace") or "null")
        except ValueError:
            out = None
        if not isinstance(out, dict):
            tail = p.stderr.decode("utf-8", errors="replace").strip().splitlines()[-1:] or [f"exit code {p.returncode}"]
            raise FetchError(f"Google Play script failed: {tail[0][:200]}")
        return out


def play_charts(run) -> tuple[dict, list[dict]]:
    """Top free and top grossing, casual/puzzle/word, in our six countries. English listings everywhere, so the
    mechanic words in their summaries compare across countries. Google Play has no "new games" list any more (the
    library offers TOP_FREE, TOP_PAID and GROSSING only): young games are found from release dates instead."""
    out = run({"cmd": "charts", "categories": list(PLAY_CATEGORIES), "collections": list(PLAY_COLLECTIONS.values()),
               "countries": list(COUNTRIES), "num": 100, "lang": "en"})
    calls = len(COUNTRIES) * len(PLAY_CATEGORIES) * len(PLAY_COLLECTIONS)
    chart_of = {v: k for k, v in PLAY_COLLECTIONS.items()}
    rows = []
    for r in out.get("results") or []:
        if not isinstance(r, dict) or not r.get("app_id") or not r.get("name") or r.get("genre") not in PLAY_CATEGORIES:
            continue
        rows.append({"store": "play", "country": str(r.get("country") or ""), "chart": chart_of.get(r.get("chart"), str(r.get("chart") or "").lower()),
                     "genre": PLAY_CATEGORIES[r["genre"]], "rank": int(r.get("rank") or 0), "app_id": str(r["app_id"]),
                     "name": clean(r["name"], 300), "release": None, "summary": clean(r.get("summary"), TEXT_MAX),
                     "category": PLAY_CATEGORIES[r["genre"]].title(),
                     "url": r.get("url") or f"https://play.google.com/store/apps/details?id={r['app_id']}"})
    errs = [str(e) for e in out.get("errors") or []]
    return status("play_chart", max(0, calls - len(errs)), errs, len(rows)), rows


def play_details(run, ids: list[str]) -> tuple[dict, dict[str, dict]]:
    """Release date, installs bucket and rating count of the chart apps we look at closely (one call per app)."""
    if not ids:
        return {"key": "play_details", "ok": True, "items": 0, "error": None}, {}
    out = run({"cmd": "details", "apps": [{"appId": i, "country": "us", "lang": "en"} for i in ids]})
    got = {}
    for d in out.get("results") or []:
        if isinstance(d, dict) and d.get("app_id"):
            got[str(d["app_id"])] = {"release": _release(d.get("released") if isinstance(d.get("released"), str) else None),
                                     "installs": d.get("installs") if isinstance(d.get("installs"), str) else None,
                                     "ratings": d.get("ratings") if isinstance(d.get("ratings"), int) else None,
                                     "genre": str(d.get("genre_id") or ""), "summary": clean(d.get("summary"), TEXT_MAX)}
    errs = [str(e) for e in out.get("errors") or []]
    return status("play_details", max(0, len(ids) - len(errs)), errs, len(got)), got


def play_reviews(run, apps: list[dict], low_max: int = 8, high_max: int = 4) -> tuple[dict, list[dict]]:
    """apps: [{app_id, name, country}]. The App Store's rule: 1-3 star reviews (complaints) and 4-5 star ones (what
    players love), newest first, in the country's language. The script never outputs reviewer names."""
    if not apps:
        return {"key": "play_reviews", "ok": True, "items": 0, "error": None}, []
    names = {a["app_id"]: a["name"] for a in apps}
    out = run({"cmd": "reviews", "num": 100, "low_max": low_max, "high_max": high_max,
               "apps": [{"appId": a["app_id"], "country": a["country"], "lang": PLAY_LANG.get(a["country"], "en")} for a in apps]})
    rows = []
    for r in out.get("results") or []:
        if not isinstance(r, dict) or r.get("app_id") not in names or not r.get("text"):
            continue
        try:
            stars = int(r.get("stars") or 0)
        except (TypeError, ValueError):
            continue
        if not 1 <= stars <= 5:
            continue
        rows.append({"store": "play", "review_id": str(r.get("review_id") or ""), "app_id": r["app_id"], "app_name": names[r["app_id"]],
                     "country": r.get("country") or "us", "stars": stars, "title": clean(r.get("title"), 120),
                     "text": clean(r["text"], TEXT_MAX),
                     "url": f"https://play.google.com/store/apps/details?id={r['app_id']}&showAllReviews=true"})
    errs = [str(e) for e in out.get("errors") or []]
    return status("play_reviews", max(0, len(apps) - len(errs)), errs, len(rows)), rows


# ---------- YouTube (Data API v3, a free key) ----------
def youtube_skipped() -> dict:
    return {"key": "youtube", "ok": False, "skipped": True, "items": 0, "error": "skipped: no YOUTUBE_API_KEY"}


def youtube(f: Fetcher, key: str, terms: list[str], now: datetime) -> tuple[dict, list[dict]]:
    """The most viewed videos of the last 14 days for each search term, then their view counts. The key goes only to
    Google's API: it is never stored or printed (a failed request is named by its HTTP status alone)."""
    if not key:
        return youtube_skipped(), []
    after = (now - timedelta(days=YT_DAYS)).strftime("%Y-%m-%dT%H:%M:%SZ")
    vids: dict[str, dict] = {}
    ok, fail = 0, []
    for term in terms:
        url = (f"{YT_SEARCH}?part=snippet&type=video&order=viewCount&maxResults={YT_PER_SEARCH}&publishedAfter={after}"
               f"&q={quote(term)}&key={quote(key)}")
        try:
            data = f.json(url, retries=1)
            ok += 1
        except FetchError as e:
            fail.append(f"search {term!r}: {e}")
            continue
        for it in data.get("items") or []:
            vid = _label(it, "id", "videoId")
            sn = it.get("snippet") or {}
            if vid and vid not in vids:
                vids[vid] = {"video_id": vid, "title": clean(sn.get("title"), 200), "channel": clean(sn.get("channelTitle"), 80),
                             "description": clean(sn.get("description"), 300), "published": str(sn.get("publishedAt") or "")[:10],
                             "term": term, "views": None}
    ids = list(vids)
    for i in range(0, len(ids), 50):
        try:
            data = f.json(f"{YT_VIDEOS}?part=statistics&id={','.join(ids[i:i + 50])}&key={quote(key)}", retries=1)
            ok += 1
        except FetchError as e:
            fail.append(f"videos: {e}")
            continue
        for it in data.get("items") or []:
            try:
                vids[it["id"]]["views"] = int((it.get("statistics") or {}).get("viewCount"))
            except (KeyError, TypeError, ValueError):
                pass
    items = [v for v in vids.values() if v["title"]]
    return status("youtube", ok, fail, len(items)), items


def fetcher() -> Fetcher:
    return Fetcher(min_gap=0.5, gaps={REDDIT_HOST: 10.0})
