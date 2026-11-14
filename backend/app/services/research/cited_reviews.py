"""Reviews for the games the ideas actually cite (docs/ideas-spec.md §7), fetched in `finish`, after the ideas exist.

`start` only reviews a handful of rising games per store picked in advance, so an idea's "similar games" often had no
reviews and the card said "no complaint reviews in this run". Here, every App Store or Google Play game an idea cites
(why_now or similar_games) that has no reviews yet gets its recent reviews fetched (up to MAX_APPS games). Then each
similar game is given its real complaints: its 1-3 star reviews, quoted. Web games have no reviews, so they say so.
"""
from . import collectors
from .signals import CHART_SOURCES, REVIEW_SOURCES, STORE_REVIEWS, WEB_SOURCES, app_sid, sid

MAX_APPS = 30
MAX_COMPLAINTS = 2
APP_SOURCES = CHART_SOURCES
NO_REVIEWS_WEB = "web game: no reviews available"
NO_COMPLAINTS = "no complaints in its recent store reviews"


def _cited_ids(ideas: list) -> list[str]:
    ids = []
    for idea in ideas:
        if not isinstance(idea, dict):
            continue
        for key in ("why_now", "similar_games"):
            for w in idea.get(key) or []:
                if isinstance(w, dict) and isinstance(w.get("signal_id"), str):
                    ids.append(w["signal_id"])
    return list(dict.fromkeys(ids))


def _review_signal(r: dict) -> dict:
    store = r.get("store") or "apple"
    return {"id": sid("review", r["app_id"], r["review_id"] or r["text"][:60]), "source": STORE_REVIEWS.get(store, "apple_reviews"),
            "url": r["url"], "title": f"Review of {r['app_name']} ({r['stars']}★)",
            "text": collectors.clean(f"{r['title']}: {r['text']}" if r["title"] else r["text"], 400),
            "meta": {"store": store, "stars": r["stars"], "app_id": r["app_id"], "country": r["country"],
                     "app_signal_id": app_sid(store, r["app_id"]), "fetched_for": "cited"}}


def fetch(signals: list[dict], ideas: list, fetcher=None, play_runner=None) -> tuple[list[dict], dict]:
    """New review signals for cited store games that have none yet, and a source line for the run."""
    by_id = {s.get("id"): s for s in signals if isinstance(s, dict)}
    reviewed = {(s.get("meta") or {}).get("app_id") for s in signals if s.get("source") in REVIEW_SOURCES}
    apps: dict[str, list[dict]] = {"apple": [], "play": []}
    seen = set()
    for i in _cited_ids(ideas):
        s = by_id.get(i)
        if not s or s.get("source") not in APP_SOURCES:
            continue
        meta = s.get("meta") or {}
        app_id = meta.get("app_id")
        if not app_id or app_id in reviewed or app_id in seen:
            continue
        seen.add(app_id)
        countries = meta.get("countries") or ([meta["country"]] if meta.get("country") else ["us"])
        apps.setdefault(meta.get("store") or "apple", []).append({"app_id": app_id, "name": s.get("title", ""), "country": countries[0]})
        if len(seen) >= MAX_APPS:
            break
    if not seen:
        return [], {"key": "cited_reviews", "ok": True, "items": 0, "error": None}
    rows, ok, errs = [], False, []
    if apps.get("apple"):
        st, got = collectors.apple_reviews(fetcher or collectors.fetcher(), apps["apple"])
        rows += got
        ok |= st["ok"]
        errs += [f"App Store: {st['error']}"] if st.get("error") else []
    if apps.get("play"):
        try:
            st, got = collectors.play_reviews(play_runner or collectors.NodeRunner(timeout=600), apps["play"])
        except collectors.FetchError as e:
            st, got = {"ok": False, "error": str(e)}, []
        rows += got
        ok |= st["ok"]
        errs += [f"Google Play: {st['error']}"] if st.get("error") else []
    have = set(by_id)
    new = [s for s in (_review_signal(r) for r in rows) if s["id"] not in have]
    new = list({s["id"]: s for s in new}.values())
    return new, {"key": "cited_reviews", "ok": ok, "items": len(new), "error": "; ".join(errs)[:500] or None}


def fill_complaints(ideas: list, signals: list[dict]) -> None:
    """Give each similar game its real complaints (1-3 star review quotes) where the agent had none; say plainly when a
    game is a web game (no reviews exist) or its recent reviews hold no complaints. Changes the ideas in place."""
    by_id = {s.get("id"): s for s in signals if isinstance(s, dict)}
    low: dict[str, list[str]] = {}
    for s in signals:
        meta = s.get("meta") or {}
        if s.get("source") in REVIEW_SOURCES and meta.get("app_id") and (meta.get("stars") or 5) <= 3:
            low.setdefault(meta["app_id"], []).append(s["id"])
    for idea in ideas:
        if not isinstance(idea, dict):
            continue
        for g in idea.get("similar_games") or []:
            if not isinstance(g, dict):
                continue
            s = by_id.get(g.get("signal_id"))
            if s is None:
                continue
            if s.get("source") in WEB_SOURCES:
                g["complaint_signal_ids"], g["what_players_complain_about"] = [], NO_REVIEWS_WEB
                continue
            ids = [i for i in g.get("complaint_signal_ids") or [] if i in by_id]
            if not ids:
                ids = low.get((s.get("meta") or {}).get("app_id"), [])[:MAX_COMPLAINTS]
                g["complaint_signal_ids"] = ids
                if ids:
                    g["what_players_complain_about"] = "from its recent 1-3 star reviews"
                elif s.get("source") in APP_SOURCES:
                    g["what_players_complain_about"] = NO_COMPLAINTS
