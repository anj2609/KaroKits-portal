"""First-party measurement: events from games (AdForge game SDK) and the Game Hub app, docs/analytics-spec.md.

At ingest every event is stored raw (90 days) with the reason it is invalid, if it is, and the valid ones are added
to the rollups in the same request (INSERT ... ON CONFLICT DO UPDATE), so reports never need a batch job:
players and player days (DAU, MAU, retention), ad exposure per hour and slot, campaign reach per install, and game
health per hour. Invalid events only move the "invalid" counters, so they are excluded from every report but still
show in its quality section. No IP address, advertising ID or device model is ever stored.
"""
import math
import re
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import case, delete, func, literal_column, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from ..models import (AnalyticsAdHourly, AnalyticsAdReach, AnalyticsEvent, AnalyticsGameHourly, AnalyticsPlayer, AnalyticsPlayerDay,
                      Application, Campaign, LiftAnswer, LiftPoll, Placement)

HUB = "game-hub"  # the hub app's own key; it has no Application row
HUB_EVENTS = {"hub_open", "hub_close", "game_open", "game_close", "poll_answer"}
GAME_EVENTS = {"session_start", "session_end", "screen", "pause", "resume", "error", "perf", "ad", "ad_int", "level_start",
               "level_end", "run_end"}
MAX_BYTES = 512 * 1024
MAX_EVENTS = 500
FLOOD_PER_HOUR = 3000
RAW_DAYS, PLAYER_DAY_DAYS = 90, 400
EMULATOR = re.compile(r"sdk_gphone|emulator|generic|android sdk built for", re.I)
ARMS = ("a", "b", "holdout")
_INT_PROPS = {"imp", "vimp", "meas", "ms", "n", "load_ms", "dur_ms", "active_ms", "score", "moves", "answer"}


# ---------- cleaning ----------
def _s(v, n: int) -> str | None:
    return v.strip()[:n] or None if isinstance(v, str) else (str(v)[:n] if isinstance(v, int) and not isinstance(v, bool) else None)


def _num(v) -> float | None:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None


def _props(ev: dict) -> dict:
    """Scalars only, strings cut to 120 characters, counters made whole non-negative numbers (reports cast them)."""
    out = {}
    for k, v in list(ev.items())[:40]:
        if k in ("e", "t") or not isinstance(k, str):
            continue
        k = k[:40]
        if k in _INT_PROPS:
            n = _num(v)
            out[k] = None if n is None else int(min(max(n, 0 if k != "answer" else -1), 2_000_000_000))  # fits the reports' integer casts
        elif isinstance(v, str):
            out[k] = v[:120]
        elif v is None or isinstance(v, bool):
            out[k] = v
        elif _num(v) is not None:
            out[k] = v
    if ev.get("e") == "ad":
        out["sms"] = max(_num(ev.get("sms")) or 0.0, 0.0)
    return out


def country_of(headers, device: dict) -> tuple[str | None, bool]:
    """(country, approximate). The edge's country header is exact; otherwise the region of the device language."""
    for h in ("cf-ipcountry", "x-country"):
        v = (headers.get(h) or "").strip().upper()
        if re.fullmatch(r"[A-Z]{2}", v) and v not in ("XX", "T1"):
            return v, False
    m = re.match(r"^[A-Za-z]{2,3}[-_]([A-Za-z]{2})(?:$|[-_])", str(device.get("lang") or ""))
    return (m.group(1).upper(), True) if m else (None, True)


def _screen_ok(v) -> bool:
    m = re.fullmatch(r"\s*(\d{1,5})\s*[xX×]\s*(\d{1,5})\s*", str(v or ""))
    return bool(m) and min(int(m.group(1)), int(m.group(2))) >= 100


def _hour(at: datetime) -> datetime:
    return at.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)


def _arm(v) -> str:
    return v if v in ARMS else ""


# ---------- ingest ----------
def ingest(db: Session, app_key: str, application: Application | None, body: dict, headers, now: datetime) -> dict:
    device = body.get("device") if isinstance(body.get("device"), dict) else {}
    flags = body.get("flags") if isinstance(body.get("flags"), dict) else {}
    install, session = _s(body.get("install"), 64), _s(body.get("session"), 64)
    # Location is not recorded (product decision, 2026-11-14): no country from headers or the phone's language.
    # country_of() stays for if it is ever wanted again.
    country, approx = None, False
    base = {"app": app_key, "install": install, "session": session, "country": country, "country_approx": approx,
            "os": _s(device.get("os"), 20), "device_class": _s(device.get("class"), 12),
            "game_version": _s(body.get("game_version") or body.get("hub_version"), 40), "received_at": now}
    batch_reason = ("automation" if flags.get("webdriver") is True else "outside_hub" if flags.get("in_hub") is False
                    else "emulator" if EMULATOR.search(str(device.get("model") or "")) else
                    None if _screen_ok(device.get("screen")) else "bad_screen")

    raw = body.get("events") if isinstance(body.get("events"), list) else []
    dropped = max(0, len(raw) - MAX_EVENTS)
    allowed = HUB_EVENTS if app_key == HUB else GAME_EVENTS
    rows = []
    for ev in raw[:MAX_EVENTS]:
        if not isinstance(ev, dict) or ev.get("e") not in allowed:
            dropped += 1
            continue
        reason, at, t = batch_reason, now, ev.get("t")
        if t is not None:
            try:
                at = datetime.fromtimestamp(_num(t) / 1000, tz=timezone.utc)
            except (TypeError, OverflowError, OSError, ValueError):
                at = None
            if at is None or at > now + timedelta(hours=24) or at < now - timedelta(days=7):
                reason, at = reason or "bad_time", now  # kept at the receive time, so pruning and indexes stay sane
        rows.append({**base, "event": ev["e"], "at": at, "props": _props(ev), "invalid": reason})

    if rows:
        _check_rates(db, app_key, install, session, rows, now)
        _fold_parts(db, application, rows)
        db.execute(insert(AnalyticsEvent), rows)
        _rollup(db, app_key, application, install, base, rows)
    valid = sum(1 for r in rows if r["invalid"] is None)
    return {"accepted": valid, "invalid": len(rows) - valid, "dropped": dropped}


def _fold_parts(db: Session, application: Application | None, rows: list[dict]) -> None:
    """A part of a piece (a sliced lantern's halves) is the same branded object after the cut: its time on screen counts,
    but it is not a new appearance. So its impressions, measured and viewable counts become 0 (kept as `part_*` for audit)
    before anything is stored or added up; in-view time and screen share stay."""
    if application is None or not any(r["event"] == "ad" for r in rows):
        return
    parts = set(db.scalars(select(Placement.asset_path).where(Placement.application_id == application.id,
                                                             Placement.part.is_not(None), Placement.asset_path.is_not(None))))
    for r in rows:
        p = r["props"]
        if r["event"] == "ad" and p.get("k") in parts:
            for f in ("imp", "meas", "vimp"):
                if p.get(f):
                    p["part_" + f], p[f] = p[f], 0


def _check_rates(db: Session, app_key: str, install: str | None, session: str | None, rows: list[dict], now: datetime) -> None:
    """impossible: more in-view time than wall time since the session's previous flush (+20 s), or more than 30
    interactions a second. Pooled pieces (many balloons with one key) are in view at once, so the in-view allowance is
    multiplied by the most objects with that key in view at once (`mx`). flood: over 3,000 events from one install in an hour."""
    prev = db.scalar(select(func.max(AnalyticsEvent.at)).where(AnalyticsEvent.app == app_key, AnalyticsEvent.session == session)) \
        if session else None
    start = prev or min(r["at"] for r in rows)
    for r in rows:
        if r["invalid"] or r["event"] not in ("ad", "ad_int"):
            continue
        window_ms = max(0.0, (r["at"] - start).total_seconds() * 1000)
        p = r["props"]
        # `mx`: the most objects with this key in view at once (pooled balloons, three lanterns). A piece that stays on
        # screen across flushes has imp 0 in the later flush, so imp alone would flag honest in-view time.
        at_once = max(1, _num(p.get("mx")) or 0, _num(p.get("imp")) or 0)
        if r["event"] == "ad" and (p.get("ms") or 0) > (window_ms + 20_000) * at_once:
            r["invalid"] = "impossible"
        if r["event"] == "ad_int" and (p.get("n") or 0) > 30 * max(1.0, window_ms / 1000):
            r["invalid"] = "impossible"
    if install:
        seen = db.scalar(select(func.count()).select_from(AnalyticsEvent)
                         .where(AnalyticsEvent.install == install, AnalyticsEvent.received_at > now - timedelta(hours=1))) or 0
        for r in rows:
            seen += 1
            if seen > FLOOD_PER_HOUR and not r["invalid"]:
                r["invalid"] = "flood"


def _upsert(db: Session, model, values: list[dict], keys: list[str], sums: list[str], extra: dict | None = None, returning=None):
    if not values:
        return None
    stmt = insert(model).values(values)
    ex = stmt.excluded
    set_ = {c: getattr(model, c) + getattr(ex, c) for c in sums}
    set_.update({k: v(model, ex) for k, v in (extra or {}).items()})
    stmt = stmt.on_conflict_do_update(index_elements=keys, set_=set_)
    return db.execute(stmt.returning(*returning)) if returning is not None else db.execute(stmt)


_MERGE_COUNTS = literal_column(
    "(SELECT coalesce(jsonb_object_agg(k, s), '{}'::jsonb) FROM (SELECT key AS k, sum(value::numeric)::bigint AS s FROM "
    "(SELECT * FROM jsonb_each_text(analytics_ad_hourly.interactions) UNION ALL SELECT * FROM jsonb_each_text(excluded.interactions)) u "
    "GROUP BY key) g)")
_GAME_SUMS = ["sessions", "session_ms", "active_ms", "levels_started", "levels_won", "levels_lost", "levels_quit", "runs", "errors",
              "load_ms_sum", "load_n", "fps_sum", "fps_n", "invalid_events"]
_AD_SUMS = ["impressions", "measured", "viewable", "inview_ms", "share_ms", "invalid_impressions"]


def _rollup(db: Session, app_key: str, application: Application | None, install: str | None, base: dict, rows: list[dict]) -> None:
    sprites, brand_of = {}, {}
    if application is not None:
        sprites = dict(db.execute(select(Placement.asset_path, Placement.placement_key).where(
            Placement.application_id == application.id, Placement.integration == "sprite", Placement.asset_path.is_not(None))).all())
        cps = {r["props"].get("cp") for r in rows if r["event"] in ("ad", "ad_int") and isinstance(r["props"].get("cp"), str)}
        if cps:
            brand_of = dict(db.execute(select(Campaign.id, Campaign.brand_campaign_id).where(
                Campaign.id.in_(cps), Campaign.application_id == application.id)).all())

    game = defaultdict(lambda: dict.fromkeys(_GAME_SUMS, 0))
    ads: dict[tuple, dict] = {}
    days = defaultdict(lambda: {"sessions": 0, "active_ms": 0})
    reach: dict[str, dict] = {}
    answers = []
    for r in rows:
        e, p, at, h = r["event"], r["props"], r["at"], _hour(r["at"])
        g = game[h]
        if e in ("ad", "ad_int"):
            k = _s(p.get("k"), 120) or ""
            cp = _s(p.get("cp"), 36) or ""
            key = (h, app_key, sprites.get(k, k)[:120], _s(p.get("c"), 36) or "", cp, _arm(p.get("arm")))
            a = ads.setdefault(key, {**dict.fromkeys(_AD_SUMS, 0), "interactions": {}, "brand_campaign_id": brand_of.get(cp)})
        if r["invalid"]:
            g["invalid_events"] += 1
            if e == "ad":
                a["invalid_impressions"] += p.get("imp") or 0
            continue
        days[at.date()]  # any valid event marks the player active that day
        if e == "ad":
            a["impressions"] += p.get("imp") or 0
            a["measured"] += p.get("meas") or 0
            a["viewable"] += p.get("vimp") or 0
            a["inview_ms"] += p.get("ms") or 0
            a["share_ms"] += p.get("sms") or 0.0
        elif e == "ad_int":
            kind = (_s(p.get("kind"), 20) or "other").lower()
            a["interactions"][kind] = a["interactions"].get(kind, 0) + (p.get("n") or 0)
        elif e in ("session_start", "hub_open"):
            g["sessions"] += 1
            days[at.date()]["sessions"] += 1
            if e == "session_start" and p.get("load_ms") is not None:
                g["load_ms_sum"] += p["load_ms"]
                g["load_n"] += 1
        elif e in ("session_end", "hub_close"):
            active = p.get("active_ms") if e == "session_end" else p.get("dur_ms")
            g["session_ms"] += p.get("dur_ms") or 0
            g["active_ms"] += active or 0
            days[at.date()]["active_ms"] += active or 0
        elif e == "level_start":
            g["levels_started"] += 1
        elif e == "level_end":
            res = {"win": "levels_won", "lose": "levels_lost", "quit": "levels_quit"}.get(p.get("result"))
            if res:
                g[res] += 1
        elif e == "run_end":
            g["runs"] += 1
        elif e == "error":
            g["errors"] += 1
        elif e == "perf" and _num(p.get("fps")) is not None:
            g["fps_sum"] += max(0.0, min(_num(p["fps"]), 1000.0))
            g["fps_n"] += 1
        elif e == "poll_answer":
            answers.append(r)
        if e in ("ad", "ad_int") and install and key[4]:
            x = reach.setdefault(key[4], {"first_at": at, "last_at": at, "impressions": 0, "viewable": 0, "interactions": 0,
                                          "arm": key[5] or None, "brand_campaign_id": brand_of.get(key[4])})
            x["first_at"], x["last_at"] = min(x["first_at"], at), max(x["last_at"], at)
            if e == "ad":
                x["impressions"] += p.get("imp") or 0
                x["viewable"] += p.get("vimp") or 0
            else:
                x["interactions"] += p.get("n") or 0
            if x["arm"] == "holdout" or x["arm"] is None:
                x["arm"] = key[5] or x["arm"]

    _upsert(db, AnalyticsGameHourly, [{"hour": h, "app": app_key, **v} for h, v in game.items()], ["hour", "app"], _GAME_SUMS)
    _upsert(db, AnalyticsAdHourly, [{"hour": k[0], "app": k[1], "placement_key": k[2], "creative_id": k[3], "campaign_id": k[4],
                                     "arm": k[5], **v} for k, v in ads.items()],
            ["hour", "app", "placement_key", "creative_id", "campaign_id", "arm"], _AD_SUMS,
            {"interactions": lambda m, ex: _MERGE_COUNTS,
             "brand_campaign_id": lambda m, ex: func.coalesce(ex.brand_campaign_id, m.brand_campaign_id)})
    if not install:
        return  # a child-directed game: counted, never followed
    _upsert(db, AnalyticsAdReach, [{"campaign_id": cp, "install": install, **v} for cp, v in reach.items()], ["campaign_id", "install"],
            ["impressions", "viewable", "interactions"], {
                "first_at": lambda m, ex: func.least(m.first_at, ex.first_at), "last_at": lambda m, ex: func.greatest(m.last_at, ex.last_at),
                "brand_campaign_id": lambda m, ex: func.coalesce(ex.brand_campaign_id, m.brand_campaign_id),
                # exposed wins over held out (an install is held out per brand campaign, so this only settles a/b vs none)
                "arm": lambda m, ex: case((m.arm.is_(None), ex.arm), (m.arm == "holdout", func.coalesce(ex.arm, m.arm)), else_=m.arm)})
    if days:
        res = _upsert(db, AnalyticsPlayerDay, [{"app": app_key, "day": d, "install": install, **v} for d, v in days.items()],
                      ["app", "day", "install"], ["sessions", "active_ms"], returning=[literal_column("(xmax = 0)").label("new")])
        new_days = sum(1 for row in res if row.new)
        _upsert(db, AnalyticsPlayer, [{"app": app_key, "install": install, "first_day": min(days), "last_day": max(days), "active_days": new_days,
                                       "country": base["country"], "device_class": base["device_class"], "os": base["os"]}],
                ["app", "install"], ["active_days"], {
                    "first_day": lambda m, ex: func.least(m.first_day, ex.first_day), "last_day": lambda m, ex: func.greatest(m.last_day, ex.last_day),
                    "country": lambda m, ex: func.coalesce(ex.country, m.country),
                    "device_class": lambda m, ex: func.coalesce(ex.device_class, m.device_class), "os": lambda m, ex: func.coalesce(ex.os, m.os)})
    for r in answers:
        _record_answer(db, install, r["props"], r["at"])


# ---------- brand-lift polls ----------
def _exposure(db: Session, brand_campaign_id: str, install: str) -> str | None:
    """'holdout', the exposed arm ('a', 'b', or 'exposed' without a picture test), or None if never reached."""
    arms = list(db.scalars(select(AnalyticsAdReach.arm).where(AnalyticsAdReach.brand_campaign_id == brand_campaign_id,
                                                              AnalyticsAdReach.install == install)))
    if not arms:
        return None
    exposed = [a for a in arms if a != "holdout"]
    return (exposed[0] or "exposed") if exposed else "holdout"


def _record_answer(db: Session, install: str, p: dict, at: datetime) -> None:
    poll = db.get(LiftPoll, p.get("poll")) if isinstance(p.get("poll"), str) else None
    if poll is None:
        return
    ans = p.get("answer")
    ans = ans if isinstance(ans, int) and 0 <= ans < len(poll.options or []) else None  # anything else: skipped
    arm = _exposure(db, poll.brand_campaign_id, install) or ("holdout" if p.get("arm") == "holdout" else "exposed")
    db.execute(insert(LiftAnswer).values(poll_id=poll.id, install=install, arm=arm, answer=ans, at=at)
               .on_conflict_do_nothing(index_elements=["poll_id", "install"]))


def poll_for(db: Session, install: str, now: datetime) -> dict:
    """At most one open poll a day, for a brand campaign this install saw (or was held out from), never one it answered."""
    today = datetime.combine(now.date(), datetime.min.time(), tzinfo=timezone.utc)
    if db.scalar(select(LiftAnswer.poll_id).where(LiftAnswer.install == install, LiftAnswer.at >= today).limit(1)):
        return {"poll": None}
    answered = select(LiftAnswer.poll_id).where(LiftAnswer.install == install)
    reached = select(AnalyticsAdReach.brand_campaign_id).where(AnalyticsAdReach.install == install,
                                                               AnalyticsAdReach.brand_campaign_id.is_not(None))
    poll = db.scalar(select(LiftPoll).where(LiftPoll.status == "open", LiftPoll.brand_campaign_id.in_(reached), LiftPoll.id.not_in(answered))
                     .order_by(LiftPoll.created_at).limit(1))
    return {"poll": poll.id, "question": poll.question, "options": list(poll.options)} if poll else {"poll": None}


# ---------- pruning ----------
def prune(db: Session, now: datetime) -> dict:
    """Raw events are kept 90 days and player days 400; the hourly rollups (no install IDs) stay."""
    ev = db.execute(delete(AnalyticsEvent).where(AnalyticsEvent.at < now - timedelta(days=RAW_DAYS))).rowcount
    pd = db.execute(delete(AnalyticsPlayerDay).where(AnalyticsPlayerDay.day < (now - timedelta(days=PLAYER_DAY_DAYS)).date())).rowcount
    db.commit()
    return {"events": ev, "player_days": pd}


def day_bounds(frm: date, to: date) -> tuple[datetime, datetime]:
    return (datetime.combine(frm, datetime.min.time(), tzinfo=timezone.utc),
            datetime.combine(to + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc))
