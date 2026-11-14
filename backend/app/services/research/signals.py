"""Turning fetched items into signals (docs/ideas-spec.md §2-3): one signal per app and store for the charts (its best
rank, countries and charts), derived chart signals against the previous run's ranks (per store), the cleaning rules
(no gambling games anywhere; news and Reddit only when recent and about a game or a mechanic) and a size cap so
signals.json stays focused (about 1,500 signals at most).

"Rising" means released in the last 12 months, or new in a chart / climbing since the previous run. Older chart
games are labelled `established`: they show what is big, not what is rising."""
import hashlib
from collections import Counter
from datetime import date, datetime

from . import vocab
from .collectors import GENRE_NAMES, STORE_NAMES
from .text import clean, letters, name_key, words

YOUNG_DAYS = 90
RECENT_DAYS = 365
CLIMB = 10
NEWS_DAYS = 30
MAX_SIGNALS = 1500
MAX_CHART_SIGNALS = 900
MAX_NEW = 150
MAX_YOUTUBE = 150
SOURCE_ORDER = ("chart_young", "chart_new", "chart_climber", "apple_chart", "play_chart")
CASUAL_GENRES = ("7003", "7012", "7019", "casual", "puzzle", "word")
STORE_CHART = {"apple": "apple_chart", "play": "play_chart"}
STORE_REVIEWS = {"apple": "apple_reviews", "play": "play_reviews"}
CHART_SOURCES = ("chart_young", "chart_new", "chart_climber", "apple_chart", "play_chart", "apple_new", "play_new")
REVIEW_SOURCES = ("apple_reviews", "play_reviews")
WEB_SOURCES = ("web_gamedistribution", "web_itch")
YT_BASE_TERMS = ("new mobile game", "mobile game gameplay", "new puzzle game mobile", "new casual mobile game",
                 "satisfying mobile game", "hyper casual mobile game")
YT_ACTION_TERMS = {"sort": "sort puzzle", "merge": "merge game", "jam": "traffic jam puzzle", "arrow": "arrow puzzle",
                   "pour": "sand pour puzzle", "shoot": "bubble shooter", "word": "word puzzle", "stack": "stack tower game",
                   "run": "runner game", "idle": "idle game", "match": "match 3 game", "slice": "slice game", "draw": "draw line puzzle",
                   "pop": "pop game", "jump": "jump game", "screw": "screw puzzle", "hole": "hole game", "untangle": "untangle rope puzzle",
                   "drive": "car driving game", "serve": "cooking game", "breaker": "brick breaker game"}
YT_TERMS = 20


def sid(*parts: object) -> str:
    return "s" + hashlib.sha1("|".join(str(p) for p in parts).encode()).hexdigest()[:9]


def app_sid(store: str, app_id: str) -> str:
    """App Store ids keep their old form (signal ids stay stable across runs); Google Play apps get their own."""
    return sid("app", app_id) if store == "apple" else sid("play", app_id)


def stage(release: date | None, today: date) -> str:
    if release is None:
        return "unknown"
    days = (today - release).days
    return "young" if 0 <= days < YOUNG_DAYS else "recent" if 0 <= days < RECENT_DAYS else "established"


def classify(a: dict, today: date) -> dict:
    """young / recent / established from the release date; rising = released in the last 12 months, new or climbing."""
    a["stage"] = stage(a.get("release"), today)
    a["young"] = a["stage"] == "young"
    a["rising"] = a["stage"] in ("young", "recent") or a["new"] or a["climber"]
    a["source"] = ("chart_young" if a["young"] else "chart_new" if a["new"] else "chart_climber" if a["climber"]
                   else STORE_CHART.get(a["store"], "apple_chart"))
    return a


def derive(current: list[dict], previous: list[dict] | None, today: date) -> dict[str, dict]:
    """Per app and store in the current charts: its best position, every chart it is in, and the flags
    new (in a chart now that it was not in last run), climber (up >= 10 places in a chart) and young (released < 90 days).
    previous: last run's chart rows ({store, country, chart, genre, app_id, rank}), or None on a first run (no
    new/climber then). A chart that last run did not fetch (a store or country added since) makes nobody "new" in it.
    Keys are "store:app_id"."""
    prev_rank, prev_charts = {}, set()
    for r in previous or []:
        k = (r.get("store") or "apple", r["country"], r["chart"], r["genre"])
        prev_charts.add(k)
        prev_rank[(*k, r["app_id"])] = r["rank"]
    apps: dict[str, dict] = {}
    for e in current:
        store = e.get("store") or "apple"
        k = (store, e["country"], e["chart"], e["genre"])
        before = prev_rank.get((*k, e["app_id"]))
        new = previous is not None and k in prev_charts and before is None
        climb = (before - e["rank"]) if before is not None else 0
        a = apps.setdefault(f"{store}:{e['app_id']}", {
            "store": store, "app_id": e["app_id"], "name": e["name"], "url": e.get("url"), "summary": e.get("summary", ""),
            "category": e.get("category") or "Games", "release": e.get("release"), "entries": [], "new": False, "climber": False,
            "young": False, "climb": 0, "countries": set()})
        a["entries"].append({"country": e["country"], "chart": e["chart"], "genre": e["genre"], "rank": e["rank"], "prev_rank": before,
                             "new": new, "climb": climb})
        a["countries"].add(e["country"])
        a["new"] |= new
        if climb >= CLIMB:
            a["climber"] = True
        a["climb"] = max(a["climb"], climb)
        if not a["summary"] and e.get("summary"):
            a["summary"] = e["summary"]
    for a in apps.values():
        a["best"] = min(a["entries"], key=lambda x: (x["rank"], x["country"] != "us", x["chart"] != "free"))
        a["countries"] = sorted(a["countries"])
        classify(a, today)
    return apps


def apply_play_details(apps: dict[str, dict], details: dict[str, dict], today: date) -> None:
    """Google Play's chart lists carry no release date: the details calls give it (plus installs and ratings)."""
    for a in apps.values():
        d = details.get(a["app_id"]) if a["store"] == "play" else None
        if not d:
            continue
        a["release"] = d.get("release") or a.get("release")
        a["installs"], a["ratings"] = d.get("installs"), d.get("ratings")
        if d.get("genre") == "GAME_CASINO":
            a["category"] = "Casino"
        if not a["summary"] and d.get("summary"):
            a["summary"] = d["summary"]
        classify(a, today)


def without_gambling(apps: dict[str, dict]) -> tuple[dict[str, dict], int]:
    keep = {k: a for k, a in apps.items() if not vocab.is_gambling(a["name"], a.get("summary", ""), a.get("category", ""))}
    return keep, len(apps) - len(keep)


def spread(a: dict) -> int:
    """charts x countries the app is in (one entry per chart, genre and country)."""
    return len(a["entries"])


def _highlight(a: dict) -> dict:
    """The entry the text leads with: the best-ranked one that shows why the app is a signal."""
    pick = {"chart_new": lambda x: x["new"], "chart_climber": lambda x: x["climb"] >= CLIMB}.get(a["source"])
    cands = [x for x in a["entries"] if pick(x)] if pick else []
    return min(cands, key=lambda x: x["rank"]) if cands else a["best"]


def _stage_text(a: dict) -> str:
    rel = a.get("release")
    st = a.get("stage") or "unknown"
    if st == "young":
        return f"young, released {rel.isoformat()}"
    if st == "recent":
        return f"released {rel.isoformat()} (under a year ago)"
    if st == "established":
        return f"established, released {rel.isoformat()}"
    return "release date not known"


def chart_signal(a: dict, ratings: dict | None = None, prev_ratings: dict | None = None, spread_total: int | None = None) -> dict:
    h = _highlight(a)
    store = a.get("store") or "apple"
    tag = "new" if h["new"] else f"up {h['climb']}" if h["climb"] >= CLIMB else h["chart"]
    parts = [STORE_NAMES.get(store, store), a["category"], _stage_text(a)]
    if a.get("stage") in ("established", "unknown") and (a["new"] or a["climber"]):
        parts[-1] += " but climbing"
    parts.append(f"#{h['rank']} {GENRE_NAMES.get(h['genre'], h['genre'])} {h['country'].upper()} ({tag}{'' if tag == h['chart'] else ', ' + h['chart']})")
    parts.append(f"in {spread(a)} charts across {', '.join(c.upper() for c in a['countries'])}")
    other = (spread_total or 0) - spread(a)
    if other > 0:
        parts.append(f"also in {other} charts on {STORE_NAMES['play' if store == 'apple' else 'apple']}")
    rc = (ratings or {}).get(a["app_id"]) if store == "apple" else a.get("ratings")
    growth = None
    if a.get("installs"):
        parts.append(f"{a['installs']} installs")
    if rc is not None:
        before = (prev_ratings or {}).get(a["app_id"])
        growth = rc - before if before is not None else None
        parts.append(f"{rc:,} ratings" + (f" (+{growth:,} since last run)" if growth and growth > 0 else ""))
    if a.get("new_list"):
        parts.append(f"#{a['new_list']} newest free")
    parts.append(a["summary"] or "")
    rising = bool(a.get("rising"))
    return {"id": app_sid(store, a["app_id"]), "source": a["source"], "url": a["url"], "title": a["name"],
            "text": clean(" · ".join(p for p in parts if p), 700),
            "meta": {"store": store, "country": h["country"], "genre": h["genre"], "chart": h["chart"], "rank": h["rank"],
                     "prev_rank": h["prev_rank"], "release": a["release"].isoformat() if a.get("release") else None, "app_id": a["app_id"],
                     "countries": a["countries"], "charts": spread(a), "spread": spread(a), "spread_total": spread_total or spread(a),
                     "best_rank": a["best"]["rank"], "young": a["young"], "new": a["new"], "climber": a["climber"], "climb": a["climb"],
                     "stage": a.get("stage"), "rising": rising, "installs": a.get("installs"), "rating_count": rc, "rating_growth": growth}}


def _focus_hit(focus_words: set[str], *texts: str) -> int:
    return len(focus_words & set(words(" ".join(texts)))) if focus_words else 0


def _dt(d) -> date | None:
    if isinstance(d, datetime):
        return d.date()
    return d if isinstance(d, date) else None


def recent(d, today: date, days: int = NEWS_DAYS) -> bool:
    """Dated in the last `days` days; an item without a date cannot show that, so it is not kept."""
    d = _dt(d)
    return d is not None and -1 <= (today - d).days <= days


def about_games(title: str, text: str, names: set[str]) -> bool:
    """A news or Reddit item worth reading: it names a game from this run's charts or a mechanic or genre word."""
    body = f"{title} {text}"
    if vocab.actions_in(body) or vocab.mentions_genre(body):
        return True
    flat = " " + " ".join(words(body)) + " "
    return any(f" {n} " in flat for n in names)


def _chart_names(apps: dict[str, dict]) -> set[str]:
    """Multi-word chart game names (a one-word name like "Coffee" is an ordinary word in a news text)."""
    out = set()
    for a in apps.values():
        n = " ".join(words(name_key(a["name"])))
        if len(n.split()) >= 2 and letters(n) >= 6:
            out.add(n)
    return out


def youtube_terms(apps: dict[str, dict], n: int = YT_TERMS) -> list[str]:
    """The base searches plus the mechanics the casual charts show most (rising games counted double)."""
    c: Counter = Counter()
    for a in apps.values():
        for act in vocab.actions_in(f"{a['name']} {a.get('summary', '')}"):
            c[act] += 2 if a.get("rising") else 1
    terms = list(YT_BASE_TERMS)
    for act, _ in c.most_common():
        if len(terms) >= n:
            break
        if act in YT_ACTION_TERMS:
            terms.append(f"{YT_ACTION_TERMS[act]} mobile")
    return terms[:n]


def build(*, today: date, apps: dict[str, dict], new_entries: list[dict], ratings: dict, prev_ratings: dict, reviews: list[dict],
          gd: list[dict], itch: list[dict], news: list[dict], reddit: list[dict], focus: str | None = None,
          youtube: list[dict] | None = None, stats: dict | None = None) -> list[dict]:
    """Every signal of the run. stats (if given) is filled with what the cleaning rules dropped."""
    st = stats if stats is not None else {}
    for k in ("gambling", "old_new", "news_old", "news_off_topic", "reddit_old", "reddit_off_topic"):
        st.setdefault(f"dropped_{k}", 0)
    fw = set(words(focus or ""))
    apps, n_gamb = without_gambling(apps)
    st["dropped_gambling"] += n_gamb
    by_store_name: dict[tuple[str, str], int] = {}  # the same game on the other store (by name): its widest listing there
    for a in apps.values():
        k = (a["store"], name_key(a["name"]))
        by_store_name[k] = max(by_store_name.get(k, 0), spread(a))

    def total(a: dict) -> int:
        """charts x countries across both stores: its own, plus the same game's on the other store."""
        other = "play" if a["store"] == "apple" else "apple"
        return spread(a) + by_store_name.get((other, name_key(a["name"])), 0)
    # the newest-free list: apps already in a chart get it noted in their chart signal; the rest are apple_new signals
    new_only: dict[str, dict] = {}
    for e in new_entries:
        key = f"{e.get('store') or 'apple'}:{e['app_id']}"
        if key in apps:
            a = apps[key]
            a["new_list"] = min(a.get("new_list") or 999, e["rank"])
        elif e["app_id"] not in new_only or e["rank"] < new_only[e["app_id"]]["rank"]:
            new_only[e["app_id"]] = e
    flagged = sorted((a for a in apps.values() if a.get("rising")),
                     key=lambda a: (SOURCE_ORDER.index(a["source"]) if a["source"] in SOURCE_ORDER else 9, -_focus_hit(fw, a["name"], a["summary"]),
                                    -total(a), a["best"]["rank"]))
    plain = sorted((a for a in apps.values() if not a.get("rising")),
                   key=lambda a: (-_focus_hit(fw, a["name"], a["summary"]), -total(a), a["best"]["rank"]))
    chart_apps = (flagged + plain)[:MAX_CHART_SIGNALS]
    out = [chart_signal(a, ratings, prev_ratings, total(a)) for a in chart_apps]
    kept_new = 0
    for e in sorted(new_only.values(), key=lambda e: e["rank"]):
        if kept_new >= MAX_NEW:
            break
        rel = e.get("release")
        stg = stage(rel, today)
        if stg not in ("young", "recent"):  # the newest-free list also holds old games with a fresh update: not rising
            st["dropped_old_new"] += 1
            continue
        if vocab.is_gambling(e["name"], e.get("summary", ""), e.get("category", "")):
            st["dropped_gambling"] += 1
            continue
        kept_new += 1
        text = " · ".join(p for p in ("App Store", e.get("category") or "Games", stg == "young" and f"young, released {rel.isoformat()}"
                                      or f"released {rel.isoformat()} (under a year ago)", f"#{e['rank']} newest free {e['country'].upper()}",
                                      e.get("summary")) if p)
        rc = ratings.get(e["app_id"])
        out.append({"id": app_sid("apple", e["app_id"]), "source": "apple_new", "url": e["url"], "title": e["name"], "text": clean(text, 700),
                    "meta": {"store": "apple", "country": e["country"], "genre": e["genre"], "rank": e["rank"], "prev_rank": None,
                             "release": rel.isoformat() if rel else None, "app_id": e["app_id"], "rating_count": rc, "stage": stg,
                             "rising": True, "spread": 1, "spread_total": 1, "countries": [e["country"]]}})
    kept = {(a["store"], a["app_id"]) for a in apps.values()} | {("apple", i) for i in new_only}
    for r in reviews:  # reviews only of the (non-gambling) apps we kept
        store = r.get("store") or "apple"
        if (store, r["app_id"]) not in kept:
            continue
        out.append({"id": sid("review", r["app_id"], r["review_id"] or r["text"][:60]), "source": STORE_REVIEWS.get(store, "apple_reviews"),
                    "url": r["url"], "title": f"Review of {r['app_name']} ({r['stars']}★)",
                    "text": clean(f"{r['title']}: {r['text']}" if r["title"] else r["text"], 400),
                    "meta": {"store": store, "stars": r["stars"], "app_id": r["app_id"], "country": r["country"],
                             "app_signal_id": app_sid(store, r["app_id"])}})
    for v in sorted(youtube or [], key=lambda v: -(v.get("views") or 0))[:MAX_YOUTUBE]:
        if vocab.is_gambling(v["title"], v.get("description", "")):
            st["dropped_gambling"] += 1
            continue
        views = v.get("views")
        text = " · ".join(p for p in (v.get("channel") and f"by {v['channel']}", views is not None and f"{views:,} views",
                                      v.get("published") and f"published {v['published']}", v.get("description")) if p)
        out.append({"id": sid("yt", v["video_id"]), "source": "youtube", "url": f"https://www.youtube.com/watch?v={v['video_id']}",
                    "title": v["title"], "text": clean(text, 500),
                    "meta": {"views": views, "published": v.get("published"), "channel": v.get("channel"), "term": v.get("term")}})
    for key, rows, mk in (("web_gamedistribution", gd, lambda g: {"mobile": g.get("mobile")}),
                          ("web_itch", itch, lambda g: {"date": _dt(g.get("date")).isoformat() if _dt(g.get("date")) else None})):
        for g in rows:
            if vocab.is_gambling(g["title"], g.get("text", "")):
                st["dropped_gambling"] += 1
                continue
            out.append({"id": sid("web", g["url"]), "source": key, "url": g["url"], "title": g["title"], "text": g["text"], "meta": mk(g)})
    names = _chart_names(apps)
    for key, rows, extra in (("news", news, lambda n: {"site": n.get("site")}), ("reddit", reddit, lambda p: {"sub": p.get("sub")})):
        for n in rows:
            if not recent(n.get("date"), today):
                st[f"dropped_{key}_old"] += 1
                continue
            if not about_games(n["title"], n.get("text", ""), names):
                st[f"dropped_{key}_off_topic"] += 1
                continue
            if vocab.is_gambling(n["title"], n.get("text", "")):
                st["dropped_gambling"] += 1
                continue
            out.append({"id": sid(key, n["url"]), "source": key, "url": n["url"], "title": n["title"], "text": n["text"],
                        "meta": {**extra(n), "date": _dt(n.get("date")).isoformat()}})
    seen, unique = set(), []
    for s in out:
        if s["id"] not in seen:
            seen.add(s["id"])
            unique.append(s)
    if len(unique) > MAX_SIGNALS:  # trim the plainest (established) chart apps first: they are last among the chart signals
        extra_n = len(unique) - MAX_SIGNALS
        plain_ids = [s["id"] for s in unique if s["source"] in STORE_CHART.values() and not s["meta"].get("rising")][::-1][:extra_n]
        drop = set(plain_ids)
        unique = [s for s in unique if s["id"] not in drop][:MAX_SIGNALS]
    return unique


def review_targets(apps: dict[str, dict], first_run: bool, n: int = 8, store: str = "apple") -> list[dict]:
    """The top 8 climbers of one store (by places gained); on a first run, or with fewer climbers, its best young,
    recent and new apps. Gambling apps are never reviewed."""
    def casual(a):  # apps in the casual, puzzle or word charts first: those are the games we make
        return not any(e["genre"] in CASUAL_GENRES for e in a["entries"])

    pool = [a for a in apps.values() if a["store"] == store and not vocab.is_gambling(a["name"], a.get("summary", ""), a.get("category", ""))]
    climbers = sorted((a for a in pool if a["climber"]), key=lambda a: (casual(a), -a["climb"], a["best"]["rank"]))
    rest = sorted((a for a in pool if not a["climber"] and a.get("rising")), key=lambda a: (casual(a), not a["young"], -spread(a), a["best"]["rank"]))
    pick = (climbers + rest)[:n]
    return [{"app_id": a["app_id"], "name": a["name"], "country": a["best"]["country"]} for a in pick]


def lookup_ids(apps: dict[str, dict], new_entries: list[dict], limit: int = 200) -> list[str]:
    """App Store apps whose rating counts we look up: the flagged ones first, then the newest-free list."""
    flagged = sorted((a for a in apps.values() if a["store"] == "apple" and a["source"] != "apple_chart"), key=lambda a: a["best"]["rank"])
    ids = [a["app_id"] for a in flagged] + [e["app_id"] for e in sorted(new_entries, key=lambda e: e["rank"])]
    return list(dict.fromkeys(ids))[:limit]


def play_detail_ids(apps: dict[str, dict], limit: int = 150) -> list[str]:
    """Google Play apps we fetch details for (one slow call each): the ones in most charts, then the best ranked,
    new and climbing ones first. The rest keep "release date not known" and do not count as rising."""
    pool = [a for a in apps.values() if a["store"] == "play"]
    pool.sort(key=lambda a: (not (a["new"] or a["climber"]), -spread(a), a["best"]["rank"]))
    return [a["app_id"] for a in pool[:limit]]
