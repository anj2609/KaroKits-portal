"""A research run end to end (docs/ideas-spec.md §1): start (collect, write signals.json, context.json and brief.md),
status (the skill's progress), pairs (the pairwise comparisons the agent judges), finish (check and score ideas.json,
store the ideas, write result.json), and the cards the API shows. The Claude steps in between are the studio's
/game-ideas skill."""
import json
import secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path

from sqlalchemy import delete, exists, select
from sqlalchemy.orm import Session

from ... import clock
from ...config import get_settings
from ...models import GameIdea, ResearchChartRank, ResearchRun
from .. import kinds as kinds_svc
from . import brief as brief_svc, checks as chk, cited_reviews, collectors, context as ctx_svc, jobs, mechanics as mech_svc, pairwise, \
    improve, scoring, signals as sig, similar

ACTIVE = ("queued", "collecting", "mechanics", "ideas", "scoring", "improving")
STEPS = ("collecting", "mechanics", "ideas", "scoring", "improving", "done", "failed")
STALE = timedelta(hours=3)  # a run started from a terminal (no process of ours) with no progress for this long is over
CHART_KINDS = ("free", "grossing")
PAIR_EXEMPT = ("distinct", "family_cap")  # decided from the scores, so not known when the pairs are made


class RunError(Exception):
    pass


def new_id() -> str:
    return clock.now().strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(2)


def folder_for(run_id: str) -> Path:
    return Path(get_settings().research_path) / run_id


def create(db: Session, *, focus: str | None, started_by: str, status: str = "queued") -> ResearchRun:
    rid = new_id()
    run = ResearchRun(id=rid, status=status, step=status, focus=(focus or "").strip() or None, started_by=started_by,
                      folder=str(folder_for(rid)).replace("\\", "/"), sources=[], counts={})
    db.add(run)
    db.flush()
    return run


def get(db: Session, run_id: str) -> ResearchRun:
    run = db.get(ResearchRun, run_id)
    if run is None:
        raise RunError(f"run {run_id} not found")
    return run


def set_status(db: Session, run: ResearchRun, step: str, error: str | None = None) -> ResearchRun:
    if step not in STEPS:
        raise RunError(f"step must be one of {', '.join(STEPS)}")
    run.status = run.step = step
    if error is not None or step == "failed":
        run.error = (error or run.error or "failed")[:2000]
    if step in ("done", "failed"):
        run.finished_at = clock.now()
    run.updated_at = clock.now()
    db.flush()
    return run


# ---------- start: collect ----------
def previous_run(db: Session, run: ResearchRun) -> ResearchRun | None:
    """The latest earlier run whose store charts were collected (its chart ranks are stored)."""
    has = exists().where(ResearchChartRank.run_id == ResearchRun.id, ResearchChartRank.chart.in_(CHART_KINDS))
    return db.scalar(select(ResearchRun).where(ResearchRun.id != run.id, ResearchRun.started_at <= run.started_at, has)
                     .order_by(ResearchRun.started_at.desc()).limit(1))


def _failed(key: str, e: Exception) -> dict:
    return {"key": key, "ok": False, "items": 0, "error": f"{type(e).__name__}: {str(e)[:200]}"}


def collect(focus: str | None, prev_rows: list[dict] | None, prev_ratings: dict, today, fetcher=None, play_runner=None,
            now=None) -> dict:
    """Fetch every source. Independent hosts run side by side; each keeps its own polite pace (Google Play's script
    waits >= 1 s between its calls)."""
    f = fetcher or collectors.fetcher()
    run_play = play_runner or collectors.NodeRunner()

    def safe(skey, fn, *args, empty=list):
        try:
            return fn(*args)
        except Exception as e:  # noqa: BLE001  (an unexpected answer from a source fails that source, not the run)
            return _failed(skey, e), empty()

    def play_part():
        st, rows = safe("play_chart", collectors.play_charts, run_play)
        play_apps = sig.derive(rows, prev_rows, today)
        det_st, det = safe("play_details", collectors.play_details, run_play, sig.play_detail_ids(play_apps), empty=dict)
        return st, rows, det_st, det

    with ThreadPoolExecutor(max_workers=4) as ex:
        web = ex.submit(lambda: (safe("web_gamedistribution", collectors.gamedistribution, f), safe("web_itch", collectors.itch, f),
                                 safe("news", collectors.news, f)))
        red = ex.submit(safe, "reddit", collectors.reddit, f)
        play = ex.submit(play_part)
        charts_st, entries = safe("apple_chart", collectors.apple_charts, f)
        new_st, new_entries = safe("apple_new", collectors.apple_new, f)
        play_st, play_rows, det_st, details = play.result()
        apps = sig.derive(entries + play_rows, prev_rows, today)
        sig.apply_play_details(apps, details, today)
        apps, n_gambling = sig.without_gambling(apps)
        play_rev = ex.submit(safe, "play_reviews", collectors.play_reviews, run_play, sig.review_targets(apps, prev_rows is None, store="play"))
        look_st, ratings = safe("apple_lookup", collectors.apple_lookup, f, sig.lookup_ids(apps, new_entries), empty=dict)
        rev_st, reviews = safe("apple_reviews", collectors.apple_reviews, f, sig.review_targets(apps, prev_rows is None))
        (gd_st, gd), (itch_st, itch), (news_st, news) = web.result()
        red_st, posts = red.result()
        prev_st, play_reviews = play_rev.result()
    stats: dict = {"dropped_gambling": n_gambling}
    signals = sig.build(today=today, apps=apps, new_entries=new_entries, ratings=ratings, prev_ratings=prev_ratings,
                        reviews=reviews + play_reviews, gd=gd, itch=itch, news=news, reddit=posts, focus=focus, stats=stats)
    for e in play_rows:  # the release dates the details gave, so they are stored with the ranks
        a = apps.get(f"play:{e['app_id']}")
        if a and a.get("release"):
            e["release"] = a["release"]
    play_ratings = {a["app_id"]: a["ratings"] for a in apps.values() if a["store"] == "play" and isinstance(a.get("ratings"), int)}
    return {"sources": [charts_st, new_st, look_st, rev_st, play_st, det_st, prev_st, gd_st, itch_st, news_st, red_st],
            "signals": signals, "entries": entries + play_rows, "new_entries": new_entries, "ratings": {**ratings, **play_ratings},
            "apps": apps, "stats": stats}


def _write(path: Path, data) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    tmp.replace(path)


def start(db: Session, *, run_id: str | None = None, focus: str | None = None, started_by: str = "terminal", fetcher=None,
          play_runner=None) -> dict:
    if run_id:
        run = get(db, run_id)
        if focus and not run.focus:
            run.focus = focus.strip()
    else:
        run = create(db, focus=focus, started_by=started_by, status="collecting")
    folder = Path(run.folder)
    folder.mkdir(parents=True, exist_ok=True)
    set_status(db, run, "collecting")
    run.error = None
    db.commit()
    try:
        return _collect_into(db, run, folder, fetcher, play_runner)
    except Exception as e:
        db.rollback()
        set_status(db, run, "failed", f"start: {type(e).__name__}: {str(e)[:300]}")
        db.commit()
        raise


def _collect_into(db: Session, run: ResearchRun, folder: Path, fetcher, play_runner) -> dict:
    prev = previous_run(db, run)
    prev_rows, prev_ratings = None, {}
    if prev is not None:
        prev_rows = [{"store": r.store or "apple", "country": r.country, "chart": r.chart, "genre": r.genre, "app_id": r.app_id, "rank": r.rank}
                     for r in db.scalars(select(ResearchChartRank).where(ResearchChartRank.run_id == prev.id,
                                                                          ResearchChartRank.chart.in_(CHART_KINDS)))]
        prev_ratings = dict(db.execute(select(ResearchChartRank.app_id, ResearchChartRank.rating_count)
                                       .where(ResearchChartRank.run_id == prev.id, ResearchChartRank.rating_count.is_not(None))).all())
    now = clock.now()
    got = collect(run.focus, prev_rows, prev_ratings, now.date(), fetcher, play_runner, now)

    db.execute(delete(ResearchChartRank).where(ResearchChartRank.run_id == run.id))
    ratings = got["ratings"]
    for e in got["entries"] + got["new_entries"]:
        db.add(ResearchChartRank(run_id=run.id, store=e.get("store") or "apple", country=e["country"], chart=e["chart"], genre=e["genre"],
                                 app_id=e["app_id"][:160], name=e["name"][:300], rank=e["rank"], release_date=e.get("release"),
                                 rating_count=ratings.get(e["app_id"])))

    signals = got["signals"]
    by_source: dict[str, int] = {}
    for s in signals:
        by_source[s["source"]] = by_source.get(s["source"], 0) + 1
    first = prev is None
    _write(folder / "signals.json", {"run_id": run.id, "fetched_at": now.isoformat(), "focus": run.focus or "",
                                     "previous_run": prev.id if prev else None, "first_run": first,
                                     "sources": got["sources"], "cleaning": got["stats"], "signals": signals})
    _write(folder / "context.json", ctx_svc.build(db))
    # the compact view the agent reads (signals.json stays the source of truth for the checks)
    (folder / "brief.md").write_text(brief_svc.build(run.id, run.focus, first, got["sources"], signals), encoding="utf-8")
    run.sources = got["sources"]
    rising = sum(1 for s in signals if (s.get("meta") or {}).get("rising"))
    run.counts = {"signals": len(signals), **{f"signals_{k}": v for k, v in sorted(by_source.items())}, "rising_games": rising,
                  "chart_apps": len(got["apps"]), "first_run": int(first), **{k: v for k, v in got["stats"].items() if v}}
    ok = [s for s in got["sources"] if s["ok"]]
    if not signals:
        set_status(db, run, "failed", "No source returned anything: " + "; ".join(f"{s['key']}: {s['error']}" for s in got["sources"]))
    else:
        run.updated_at = clock.now()
    db.commit()
    return {"run": run, "first_run": first, "previous_run": prev.id if prev else None, "sources": got["sources"], "by_source": by_source,
            "signals": len(signals), "ok_sources": len(ok), "cleaning": got["stats"]}


# ---------- the run's files ----------
def _read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8")), None
    except FileNotFoundError:
        return None, f"{path.name} is missing"
    except (OSError, ValueError) as e:
        return None, f"{path.name} is not valid JSON: {str(e)[:200]}"


def catalogue(db: Session) -> dict[str, dict]:
    return {k.key: {"key": k.key, "name": k.name, "role": k.role, "universal": bool(k.universal)} for k in kinds_svc.kinds(db).values()}


def _load(folder: Path, fail) -> tuple[dict, list[dict], list, dict[str, dict], dict, str | None]:
    """signals.json, ideas.json and mechanics.json (checked: evidence must match, one game backs one mechanic)."""
    sdata, err = _read_json(folder / "signals.json")
    if err:
        fail(f"{err} (run start first)")
    signals = sdata.get("signals") if isinstance(sdata, dict) else None
    if not isinstance(signals, list):
        fail("signals.json has no signals list")
    idata, err = _read_json(folder / "ideas.json")
    if err:
        fail(err)
    ideas = idata.get("ideas") if isinstance(idata, dict) else idata if isinstance(idata, list) else None
    if not isinstance(ideas, list) or not ideas:
        fail("ideas.json must be {\"ideas\": [...]} with at least one idea")
    mdata, merr = _read_json(folder / "mechanics.json")
    mlist = mdata.get("mechanics") if isinstance(mdata, dict) else None
    raw = {m["id"]: m for m in mlist or [] if isinstance(m, dict) and isinstance(m.get("id"), str)}
    mechanics, report = mech_svc.check(raw, {s.get("id"): s for s in signals if isinstance(s, dict)})
    return sdata, signals, ideas, mechanics, report, merr


# ---------- improve: a second, honest round for the top ideas under the goal (improve.py) ----------
def improve_brief(db: Session, run_id: str) -> dict:
    run = get(db, run_id)
    folder = Path(run.folder)

    def fail(msg: str):
        raise RunError(f"improve: {msg}")
    _, signals, ideas, mechanics, _, _ = _load(folder, fail)
    return {"run": run, **improve.brief(db, run.id, folder, ideas, mechanics, signals, catalogue(db))}


def revise(db: Session, run_id: str) -> dict:
    run = get(db, run_id)
    folder = Path(run.folder)

    def fail(msg: str):
        raise RunError(f"revise: {msg}")
    _, _, ideas, _, _, _ = _load(folder, fail)
    return {"run": run, **improve.add(folder, ideas)}


# ---------- pairs: what the agent compares ----------
def pairs(db: Session, run_id: str) -> dict:
    """pairs.json: pairs among the ideas that pass every check (those decided from the scores aside), each in about 6
    pairs, seeded by the run id. An older judgements.json is set aside (its pairs no longer exist)."""
    run = get(db, run_id)
    folder = Path(run.folder)

    def fail(msg: str):
        raise RunError(f"pairs: {msg}")

    _, signals, ideas, mechanics, _, _ = _load(folder, fail)
    ctx = chk.Context.make(signals, catalogue(db), ctx_svc.our_games_list(), mechanics)
    passing, failing = [], {}
    for i, idea in enumerate(ideas):
        c = chk.checks(idea, ctx)
        bad = {k: v["reason"] for k, v in c.items() if not v["ok"] and k not in PAIR_EXEMPT}
        if bad:
            failing[i] = bad
        else:
            passing.append(i)
    prs = pairwise.make_pairs(passing, run.id)
    title = lambda i: str(ideas[i].get("title") or "")  # noqa: E731
    data = {"run_id": run.id, "made_at": clock.now().isoformat(), "ideas": len(ideas), "passing": passing,
            "criteria": {"hook": "which one a player gets and wants within 3 seconds: a clear role and goal (its fantasy) and something they have not seen before (its usp)",
                         "feel": "which one feels more satisfying moment to moment (pops, snaps, combos)",
                         "depth": "which one stays fresh longer over a week of short runs and gives a reason to come back (its purpose: a place to grow, a collection to finish); an idea whose 'if you do nothing' (idle) "
                                  "lets it score or progress by itself loses (a game that simply waits, like a word puzzle, is fine)"},
            "pairs": [{"id": f"p{n}", "a": a, "b": b, "a_title": title(a), "b_title": title(b)} for n, (a, b) in enumerate(prs, 1)]}
    _write(folder / "pairs.json", data)
    old = folder / "judgements.json"
    moved = False
    if old.exists():
        old.replace(folder / "judgements.previous.json")
        moved = True
    run.updated_at = clock.now()
    db.commit()
    return {"run": run, "pairs": len(prs), "passing": len(passing), "ideas": len(ideas), "failing": failing, "old_judgements": moved,
            "path": folder / "pairs.json"}


def load_judged(folder: Path, ideas: list) -> scoring.Judged:
    """The pairwise judgements, if they belong to these ideas; otherwise the self-scores are used and the notes say why."""
    pdata, perr = _read_json(folder / "pairs.json")
    jdata, jerr = _read_json(folder / "judgements.json")
    if perr or jerr:
        return scoring.Judged(note=f"self-score used: {perr or jerr}")
    prs = pdata.get("pairs") if isinstance(pdata, dict) else None
    if not isinstance(prs, list):
        return scoring.Judged(note="self-score used: pairs.json has no pairs")
    for p in prs:
        ok = isinstance(p, dict) and all(isinstance(p.get(k), int) and 0 <= p[k] < len(ideas) for k in ("a", "b"))
        if not ok or any(str((ideas[p[k]] or {}).get("title") if isinstance(ideas[p[k]], dict) else "") != str(p.get(f"{k}_title") or "")
                         for k in ("a", "b")):
            return scoring.Judged(note="self-score used: pairs.json was made for another ideas.json (run research.py pairs again)")
    js = jdata.get("judgements") if isinstance(jdata, dict) else jdata
    by, bad = pairwise.judge(prs, js if isinstance(js, list) else [])
    games = sum(len(v) for v in by.values())
    if not games:
        return scoring.Judged(note="self-score used: judgements.json has no usable judgements")
    judged = len(js) - bad if isinstance(js, list) else 0
    return scoring.Judged(by=by, used=True, note=f"{judged} of {len(prs)} pairs judged" + (f", {bad} entries unusable" if bad else ""))


# ---------- finish: check, score, store ----------
def resolve(idea: dict, signals: dict[str, dict]) -> dict:
    """why_now and similar_games with the signals' pages, titles and texts (kept with the idea)."""
    why = []
    for w in idea.get("why_now") or []:
        if not isinstance(w, dict):
            continue
        s = signals.get(w.get("signal_id") or "") or {}
        why.append({"signal_id": w.get("signal_id"), "url": s.get("url"), "title": s.get("title"), "quote": w.get("quote"),
                    "source": s.get("source"), "store": (s.get("meta") or {}).get("store"), "stage": (s.get("meta") or {}).get("stage")})
    similar = []
    for g in idea.get("similar_games") or []:
        if not isinstance(g, dict):
            continue
        s = signals.get(g.get("signal_id") or "") or {}
        complaints = []
        for cid in g.get("complaint_signal_ids") or []:
            c = signals.get(cid) if isinstance(cid, str) else None
            if c:
                complaints.append({"signal_id": cid, "quote": c.get("text"), "url": c.get("url"), "title": c.get("title"),
                                   "stars": (c.get("meta") or {}).get("stars")})
        similar.append({"signal_id": g.get("signal_id"), "url": s.get("url"), "name": s.get("title"), "source": s.get("source"),
                        "store": (s.get("meta") or {}).get("store"), "why_similar": g.get("why_similar"),
                        "what_players_complain_about": g.get("what_players_complain_about"), "complaints": complaints})
    return {"why_now": why, "similar_games": similar}


def evaluate(ideas: list, *, signals: list[dict], mechanics: dict[str, dict], kinds: dict[str, dict], our_games: list[dict],
             own: bool = False, others: list[tuple[dict, float]] | None = None, judged: scoring.Judged | None = None) -> list[dict]:
    """Checks and score for each idea; distinct across them (and against others: already stored ideas with their score);
    at most 3 per mechanic family within a run; the known-game note for each card."""
    ctx = chk.Context.make(signals, kinds, our_games, mechanics)
    sc = scoring.ScoreContext(mechanics=mechanics, signals=ctx.signals, kinds=kinds,
                              judged=judged or scoring.Judged(note="self-score used: no pairwise judgements"))
    rows = []
    for i, idea in enumerate(ideas):
        c = chk.checks(idea, ctx, own=own)
        note = chk.known_game_note(idea)
        s, b = scoring.score(idea, sc, i, note)
        rows.append({"idea": idea if isinstance(idea, dict) else {"title": str(idea)[:80]}, "checks": c, "score": s, "breakdown": b,
                     "known_game_note": note})
    pool = [r["idea"] for r in rows] + [o[0] for o in others or []]
    scores = [r["score"] for r in rows] + [o[1] for o in others or []]
    for r, d in zip(rows, chk.distinct(pool, scores)):
        r["checks"]["distinct"] = d
    # an idea and its revision (improve.py) never both stay, however much the revision changed: the lower one fails,
    # unless the higher one fails another check (then it would remove the only version that can be kept)
    by_title = {str(r["idea"].get("title") or ""): r for r in rows}
    ok_else = lambda x: all(v["ok"] for k, v in x["checks"].items() if k not in ("distinct", "family_cap"))  # noqa: E731
    for r in rows:
        base = by_title.get(str(r["idea"].get("revised_from") or ""))
        if base is None or base is r:
            continue
        lower, higher = (r, base) if r["score"] < base["score"] else (base, r)
        if not ok_else(higher) and ok_else(lower):
            lower, higher = higher, lower
        word = "its revision" if higher is r else "the original"
        why = ("is kept: this version fails another check" if lower["score"] > higher["score"]
               else f"scored higher ({higher['score']:.0f} vs {lower['score']:.0f})")
        lower["checks"]["distinct"] = {"ok": False, "reason": f"{word} {str(higher['idea'].get('title'))!r} {why}"}
        d = higher["checks"].get("distinct") or {}
        if not d.get("ok") and str(lower["idea"].get("title") or "") in str(d.get("reason") or ""):
            higher["checks"]["distinct"] = {"ok": True, "reason": f"kept over {str(lower['idea'].get('title'))!r}, its other version"}
    if own:
        for r in rows:
            r["checks"]["family_cap"] = {"ok": True, "reason": "own idea: not limited"}
    else:
        eligible = [all(v["ok"] for k, v in r["checks"].items() if k != "family_cap") for r in rows]
        fams = [scoring.family_of(r["idea"], mechanics) for r in rows]
        for r, d in zip(rows, chk.family_cap(fams, [r["score"] for r in rows], eligible)):
            r["checks"]["family_cap"] = d
    for r in rows:
        r["passed"] = all(v["ok"] for v in r["checks"].values())
        valid_new = chk.new_objects(r["idea"], kinds)[0] if isinstance(r["idea"], dict) else []
        r["evidence"] = {**resolve(r["idea"], ctx.signals), "known_game_note": r["known_game_note"], "new_objects": valid_new}
    return rows


def finish(db: Session, run_id: str, *, fetch_reviews: bool = True, fetcher=None, play_runner=None) -> dict:
    run = get(db, run_id)
    try:
        return _finish(db, run, fetch_reviews=fetch_reviews, fetcher=fetcher, play_runner=play_runner)
    except RunError:
        raise
    except Exception as e:
        db.rollback()
        set_status(db, run, "failed", f"finish: {type(e).__name__}: {str(e)[:300]}")
        db.commit()
        raise RunError(f"finish: {type(e).__name__}: {e}") from e


def _finish(db: Session, run: ResearchRun, *, fetch_reviews: bool = True, fetcher=None, play_runner=None) -> dict:
    folder = Path(run.folder)

    def fail(msg: str):
        set_status(db, run, "failed", f"finish: {msg}")
        db.commit()
        raise RunError(f"finish: {msg}")

    sdata, signals, ideas, mechanics, mreport, merr = _load(folder, fail)
    set_status(db, run, "scoring")
    db.commit()
    similar.pick(ideas, mechanics, signals)  # similar games from the idea's own mechanic, before their reviews are fetched

    # reviews for the store games the ideas actually cite, then their real complaints on the cards
    if fetch_reviews:
        try:
            new, src = cited_reviews.fetch(signals, ideas, fetcher, play_runner)
        except Exception as e:  # noqa: BLE001  # reviews are a bonus: never fail the run for them
            new, src = [], _failed("cited_reviews", e)
        if new:
            signals = signals + new
            _write(folder / "signals.json", {**sdata, "signals": signals})
        run.sources = [x for x in (run.sources or []) if x.get("key") != "cited_reviews"] + [src]
    cited_reviews.fill_complaints(ideas, signals)

    kinds = catalogue(db)
    judged = load_judged(folder, ideas)
    rows = evaluate(ideas, signals=signals, mechanics=mechanics, kinds=kinds, our_games=ctx_svc.our_games_list(), judged=judged)
    top = scoring.top5([r["idea"] for r in rows], [r["score"] for r in rows], [r["passed"] for r in rows], mechanics=mechanics)
    rank_of = {i: n + 1 for n, i in enumerate(top)}

    db.execute(delete(GameIdea).where(GameIdea.run_id == run.id, GameIdea.status.in_(("candidate", "top"))))
    stored = []
    for i, r in enumerate(rows):
        g = GameIdea(run_id=run.id, rank=rank_of.get(i), status="top" if i in rank_of else "candidate",
                     title=str(r["idea"].get("title") or "(untitled)")[:200], data=r["idea"], evidence=r["evidence"], checks=r["checks"],
                     passed=r["passed"], score=r["score"], breakdown=r["breakdown"])
        db.add(g)
        stored.append(g)
    db.flush()

    failed_by: dict[str, int] = {}
    for r in rows:
        for name, v in r["checks"].items():
            if not v["ok"]:
                failed_by[name] = failed_by.get(name, 0) + 1
    passed = sum(r["passed"] for r in rows)
    unproven = sorted(mid for mid, m in mechanics.items() if (m.get("evidence") or {}).get("unproven"))
    run.counts = {**{k: v for k, v in (run.counts or {}).items() if not k.startswith(("ideas", "failed_", "mechanics", "top", "pairs"))},
                  "mechanics": len(mechanics), "mechanics_unproven": len(unproven), "ideas": len(rows), "ideas_passed": passed,
                  "top": len(top), "pairs_judged": int(judged.used), **{f"failed_{k}": v for k, v in sorted(failed_by.items())}}
    result = {"run_id": run.id, "finished_at": clock.now().isoformat(),
              "top": [card(stored[i], kinds) for i in top],
              "rest": [{"id": stored[i].id, "title": stored[i].title, "score": r["score"], "passed": r["passed"],
                        "reasons": {k: v["reason"] for k, v in r["checks"].items() if not v["ok"]}}
                       for i, r in sorted(enumerate(rows), key=lambda x: -x[1]["score"]) if i not in rank_of],
              "counts": run.counts, "mechanics_warning": merr, "mechanics_report": {**mreport, "unproven": unproven},
              "pairwise": judged.note}
    _write(folder / "result.json", result)
    set_status(db, run, "done")
    run.error = None
    db.commit()
    return {"run": run, "rows": rows, "top": [rows[i] | {"id": stored[i].id} for i in top], "failed_by": failed_by, "passed": passed,
            "mechanics_warning": merr, "mechanics_report": {**mreport, "unproven": unproven}, "pairwise": judged.note}


# ---------- own ideas ----------
def latest_signals(db: Session) -> list[dict]:
    """The newest run's signals (for an own idea's originality check and any why_now it cites)."""
    for run in db.scalars(select(ResearchRun).order_by(ResearchRun.started_at.desc()).limit(5)):
        data, err = _read_json(Path(run.folder) / "signals.json")
        if not err and isinstance(data, dict) and isinstance(data.get("signals"), list):
            return data["signals"]
    return []


def own_idea(db: Session, idea: dict, by: str) -> GameIdea:
    kinds = catalogue(db)
    others = [(g.data, g.score) for g in db.scalars(select(GameIdea).where(GameIdea.run_id.is_(None)))]
    r = evaluate([idea], signals=latest_signals(db), mechanics={}, kinds=kinds, our_games=ctx_svc.our_games_list(), own=True, others=others)[0]
    g = GameIdea(run_id=None, rank=None, status="own", title=str(idea.get("title") or "(untitled)")[:200], data=r["idea"],
                 evidence=r["evidence"], checks=r["checks"], passed=r["passed"], score=r["score"], breakdown=r["breakdown"],
                 decided_by=by, decided_at=clock.now())
    db.add(g)
    db.flush()
    return g


# ---------- output ----------
IDEA_FIELDS = ("title", "pitch", "mechanic_id", "core_verb", "twist", "theme", "player_action", "run_ends", "mode", "session_seconds",
               "look", "themes", "build_effort", "self_scores")


def card(g: GameIdea, kinds: dict[str, dict]) -> dict:
    d = g.data or {}
    ev = g.evidence or {}
    objs = []
    for o in d.get("ad_objects") or []:
        if not isinstance(o, dict) or o.get("new") is True:
            continue
        k = o.get("asset_kind")
        objs.append({"asset_kind": k, "name": (kinds.get(k) or {}).get("name", k), "role_in_play": o.get("role_in_play"),
                     "why_brandable": o.get("why_brandable"), "universal": (kinds.get(k) or {}).get("universal", False),
                     "role": (kinds.get(k) or {}).get("role")})
    new = [{"key": o.get("key"), "name": o.get("name"), "size": o.get("size"), "shape": o.get("shape"), "role": o.get("role"),
            "universal": o.get("universal"), "role_in_play": o.get("role_in_play"), "why_brandable": o.get("why_brandable")}
           for o in ev.get("new_objects") or [] if isinstance(o, dict)]
    return {**{f: d.get(f) for f in IDEA_FIELDS}, "title": g.title, "id": g.id, "run_id": g.run_id, "rank": g.rank, "status": g.status,
            "passed": g.passed, "score": g.score, "breakdown": g.breakdown, "checks": g.checks,
            "why_now": ev.get("why_now", []), "similar_games": ev.get("similar_games", []), "ad_objects": objs, "new_objects": new,
            "known_game_note": ev.get("known_game_note"),
            "created_at": g.created_at, "decided_by": g.decided_by, "decided_at": g.decided_at, "note": g.note}


def ordered(ideas: list[GameIdea]) -> list[GameIdea]:
    """Top first (by rank), then passing ideas by score, then failing ones by score."""
    return sorted(ideas, key=lambda g: (g.rank is None, g.rank or 0, not g.passed, -g.score))


def refresh(db: Session, run: ResearchRun) -> bool:
    """Is the run still going? A run whose Claude process ended without finishing, or a terminal run silent for 3 hours,
    is marked failed. Returns True while it runs."""
    if run.status not in ACTIVE:
        return False
    if run.pid:
        if jobs.alive(run.pid):
            return True
        feed = jobs.read_feed(run.log_path, limit=5)
        code = jobs.exit_code(run.pid)
        why = feed["result"] or (feed["lines"][-1] if feed["lines"] else "")
        set_status(db, run, "failed", "The Claude run ended before the research finished" + (f" (exit code {code})" if code is not None else "") +
                   (f": {why}" if why else ""))
        db.commit()
        return False
    if clock.now() - (run.updated_at or run.started_at) > STALE:
        set_status(db, run, "failed", "No progress for 3 hours; the run was given up")
        db.commit()
        return False
    return True


def run_out(run: ResearchRun, running: bool) -> dict:
    return {"id": run.id, "status": run.status, "step": run.step, "focus": run.focus, "started_by": run.started_by or "",
            "started_at": run.started_at, "finished_at": run.finished_at, "updated_at": run.updated_at, "error": run.error,
            "folder": run.folder, "sources": run.sources or [], "counts": run.counts or {}, "log_path": run.log_path, "pid": run.pid,
            "running": running}
