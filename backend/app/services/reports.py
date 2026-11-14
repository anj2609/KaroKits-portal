"""The analytics reports (docs/analytics-spec.md §5): brand campaigns and brands, games, the hub audience.

Numbers come from the rollups written at ingest. Raw events (kept 90 days) are read only for what the rollups can't
answer: hour of day, country and device, load-time and frame-rate percentiles, top errors, level funnels, screens, and
the per-flush samples the picture-test t-test needs. Invalid traffic is never counted (it shows in "quality"), and
held-out players (brand lift) saw the game's own picture, so they are left out of every exposure number.

Privacy: a breakdown row about fewer unique installs than ANALYTICS_MIN_GROUP is replaced by {"hidden": true}. Rows
about players (a country, a device, a lift group) become exactly that; rows naming something of ours (a game, a weekly
cohort) keep their name beside it.

A rate whose denominator is zero is null: "no data", which is different from 0%.
"""
import math
from collections import defaultdict
from datetime import date, timedelta

from sqlalchemy import Date, DateTime, cast, distinct, func, literal_column, select, true
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import (AnalyticsAdHourly, AnalyticsAdReach, AnalyticsEvent, AnalyticsGameHourly, AnalyticsPlayer, AnalyticsPlayerDay,
                      Application, Brand, BrandCampaign, Campaign, Creative, CreativeTest, LiftAnswer, LiftPoll, Placement)
from . import kinds as kinds_svc
from .analytics import HUB, day_bounds

E, P, PD, R, H, G = AnalyticsEvent, AnalyticsPlayer, AnalyticsPlayerDay, AnalyticsAdReach, AnalyticsAdHourly, AnalyticsGameHourly
HIDDEN = {"hidden": True}
MIN_ARM_VIEWABLE = 100  # a picture test needs this many viewable impressions per picture before it can name a winner
MIN_LIFT_ANSWERS = 30  # ...and a lift poll this many answers in each group

BENCHMARKS = [
    {"metric": "viewable_rate", "value": 0.989, "source": "Moat (Oracle), mobile intrinsic in-game viewability, as cited by Anzu",
     "url": "https://anzu.io"},
    {"metric": "avg_inview_s", "value": 3.1, "source": "Lumen Research and Anzu, mean time viewed of intrinsic in-game ads",
     "url": "https://www.lumen-research.com"},
    {"metric": "brand_lift_awareness", "value": 0.13, "source": "Anzu brand-lift studies, average awareness lift", "url": "https://anzu.io"},
    {"metric": "brand_lift_recall", "value": 0.14, "source": "Anzu brand-lift studies, average recall lift", "url": "https://anzu.io"},
    {"metric": "invalid_rate", "value": 0.0016, "source": "HUMAN, mobile in-game invalid traffic, as cited by Anzu",
     "url": "https://www.humansecurity.com"},
    {"metric": "viewability_definition", "value": "50% of the object in view, covering at least 1.5% of the screen, for 1 second",
     "source": "IAB / MRC Intrinsic In-Game Measurement Guidelines 2.0", "url": "https://iabtechlab.com/standards/"},
]
METHOD = [
    {"metric": "impressions", "how": "An ad object going from not rendered to rendered with visible pixels while the game is visible "
                                     "and not paused (IAB/MRC IIG 2.0). Each appearance of a pooled piece counts once. A "
                                     "part of a piece (a sliced lantern's halves) adds time, not appearances."},
    {"metric": "viewable", "how": "An impression with at least 50% of the object on the canvas, covering at least 1.5% of it, for "
                                  "5 consecutive 200 ms polls (1 second). At most one per impression."},
    {"metric": "viewable_rate", "how": "Viewable impressions / measured impressions."},
    {"metric": "measured_rate", "how": "Impressions the SDK could measure / impressions."},
    {"metric": "avg_inview_s", "how": "In-view time / impressions. In-view time counts every poll where the object is at least 50% "
                                      "in view and the player is active (not paused, page visible, touched within 30 s)."},
    {"metric": "exposure_hours", "how": "Total in-view time, in hours."},
    {"metric": "avg_screen_share", "how": "Visible object area / canvas area, averaged over in-view time."},
    {"metric": "reach", "how": "Unique hub installs that had at least one impression. Child-directed games send no install ID and "
                                "are not part of reach."},
    {"metric": "frequency", "how": "Impressions from installs in reach / reach."},
    {"metric": "interaction_rate", "how": "Player interactions with branded pieces (popped, sliced, collected...) / impressions: how often an appearance of the brand was played with. (Not / viewable impressions: a piece the player hits within its first second never becomes viewable, which would push the rate above 100%.)"},
    {"metric": "invalid_rate", "how": "Invalid impressions / all impressions. Invalid: automation, outside the hub, emulators, "
                                      "impossible times or rates, floods, bad screens. Invalid traffic is excluded everywhere else."},
    {"metric": "picture_test", "how": "Two-proportion z-test on interaction rate and Welch's t-test on in-view seconds per "
                                      "impression (per flush). A winner needs p < 0.05 and at least 100 viewable impressions per picture."},
    {"metric": "brand_lift", "how": "Share of poll answers naming the brand, players who saw it vs held-out players who saw the "
                                    "game's own picture; two-proportion z-test, at least 30 answers per group."},
    {"metric": "suppression", "how": "Rows about fewer unique players than the privacy threshold are hidden."},
]


# ---------- small helpers ----------
def _min() -> int:
    return max(1, get_settings().analytics_min_group)


def _div(a, b, nd: int = 4):
    return round(a / b, nd) if b else None


def _days(frm: date, to: date) -> list[date]:
    return [frm + timedelta(days=i) for i in range((to - frm).days + 1)]


def _measured_days(db: Session, apps: list[str] | None, frm: date, to: date) -> int:
    """Days in the range since measurement began for these apps: averages per day never count days before the
    first event (a game launched today has one day, not thirty)."""
    first = db.scalar(select(func.min(P.first_day)).where(_af(P.app, apps))) if apps else db.scalar(select(func.min(P.first_day)))
    start = max(frm, first) if first else to
    return max(1, (to - start).days + 1)


def _af(col, apps):
    return col.in_(apps) if apps is not None else true()


def _utc(col):
    return func.timezone(literal_column("'UTC'"), col)  # a literal: GROUP BY must see the same expression


def _p(key: str):
    return E.props[key].as_string()


def _pint(key: str):
    return func.coalesce(E.props[key].as_integer(), 0)


# ---------- statistics (no scipy: math only) ----------
def two_prop_p(x1: float, n1: float, x2: float, n2: float) -> float | None:
    """Two-sided p of a two-proportion z-test (pooled)."""
    if not n1 or not n2:
        return None
    x1, x2 = min(x1, n1), min(x2, n2)
    p = (x1 + x2) / (n1 + n2)
    se = math.sqrt(p * (1 - p) * (1 / n1 + 1 / n2))
    if se == 0:
        return 1.0
    return math.erfc(abs(x1 / n1 - x2 / n2) / se / math.sqrt(2))


def _betacf(a: float, b: float, x: float) -> float:
    tiny, qab, qap, qam = 1e-300, a + b, a + 1, a - 1
    c, d = 1.0, 1 - qab * x / qap
    d = 1 / (d if abs(d) > tiny else tiny)
    h = d
    for m in range(1, 300):
        m2 = 2 * m
        for aa in (m * (b - m) * x / ((qam + m2) * (a + m2)), -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))):
            d = 1 + aa * d
            d = 1 / (d if abs(d) > tiny else tiny)
            c = 1 + aa / c
            c = c if abs(c) > tiny else tiny
            h *= d * c
        if abs(d * c - 1) < 3e-14:
            break
    return h


def betainc(a: float, b: float, x: float) -> float:
    """Regularized incomplete beta I_x(a, b) (Numerical Recipes' continued fraction)."""
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    bt = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1 - x))
    return bt * _betacf(a, b, x) / a if x < (a + 1) / (a + b + 2) else 1 - bt * _betacf(b, a, 1 - x) / b


def welch_p(xs: list[float], ys: list[float]) -> float | None:
    """Two-sided p of Welch's t-test (Student t distribution with Welch-Satterthwaite degrees of freedom)."""
    n1, n2 = len(xs), len(ys)
    if n1 < 2 or n2 < 2:
        return None
    m1, m2 = sum(xs) / n1, sum(ys) / n2
    v1, v2 = sum((x - m1) ** 2 for x in xs) / (n1 - 1), sum((y - m2) ** 2 for y in ys) / (n2 - 1)
    se2 = v1 / n1 + v2 / n2
    if se2 == 0:
        return 1.0 if m1 == m2 else 0.0
    t2 = (m1 - m2) ** 2 / se2
    df = se2 ** 2 / ((v1 / n1) ** 2 / (n1 - 1) + (v2 / n2) ** 2 / (n2 - 1)) if v1 or v2 else n1 + n2 - 2
    return betainc(df / 2, 0.5, df / (df + t2))


def test_verdict(a: dict, b: dict, a_samples: list[float], b_samples: list[float]) -> dict:
    """The picture-test winner rule: interaction rate first (z-test), then in-view seconds (Welch); p < 0.05 and at
    least 100 viewable impressions per picture, otherwise no winner yet."""
    p_int = two_prop_p(a["interactions"], a["impressions"], b["interactions"], b["impressions"])
    p_view = welch_p(a_samples, b_samples)
    out = {"winner": None, "p_interaction": None if p_int is None else round(p_int, 4),
           "p_inview": None if p_view is None else round(p_view, 4)}
    if min(a["viewable"], b["viewable"]) < MIN_ARM_VIEWABLE:
        return {**out, "verdict": f"Not enough data yet: each picture needs {MIN_ARM_VIEWABLE} viewable impressions"}
    ra, rb = _div(a["interactions"], a["impressions"]) or 0, _div(b["interactions"], b["impressions"]) or 0
    if p_int is not None and p_int < 0.05 and ra != rb:
        w = "a" if ra > rb else "b"
        return {**out, "winner": w, "verdict": f"Picture {w.upper()} gets more interactions ({max(ra, rb):.1%} vs {min(ra, rb):.1%})"}
    if p_view is not None and p_view < 0.05 and a_samples and b_samples:
        ma, mb = sum(a_samples) / len(a_samples), sum(b_samples) / len(b_samples)
        if ma != mb:
            w = "a" if ma > mb else "b"
            return {**out, "winner": w, "verdict": f"Picture {w.upper()} is looked at longer ({max(ma, mb):.1f} s vs {min(ma, mb):.1f} s)"}
    return {**out, "verdict": "Not enough data yet: no significant difference"}


# ---------- ad exposure ----------
def _blank() -> dict:
    return {"impressions": 0, "measured": 0, "viewable": 0, "inview_ms": 0, "share_ms": 0.0, "interactions": 0, "invalid": 0,
            "kinds": defaultdict(int)}


def _sum(rows) -> dict:
    s = _blank()
    for r in rows:
        s["impressions"] += r.impressions
        s["measured"] += r.measured
        s["viewable"] += r.viewable
        s["inview_ms"] += r.inview_ms
        s["share_ms"] += r.share_ms
        s["invalid"] += r.invalid_impressions
        for k, n in (r.interactions or {}).items():
            s["kinds"][k] += int(n)
            s["interactions"] += int(n)
    return s


def _metrics(s: dict) -> dict:
    return {"impressions": s["impressions"], "viewable": s["viewable"], "viewable_rate": _div(s["viewable"], s["measured"]),
            "avg_inview_s": _div(s["inview_ms"] / 1000, s["impressions"], 2), "avg_screen_share": _div(s["share_ms"], s["inview_ms"]),
            "interactions": s["interactions"], "interaction_rate": _div(s["interactions"], s["impressions"])}


def _group(rows, key) -> dict:
    out = defaultdict(list)
    for r in rows:
        out[key(r)].append(r)
    return out


def _ad_filter(camp_ids, start, end, valid: bool = True):
    q = [E.event == "ad", E.at >= start, E.at < end, _p("cp").in_(camp_ids)]
    if valid:
        q += [E.invalid.is_(None), func.coalesce(_p("arm"), "") != "holdout"]
    return q


def _reach_q(bc_ids, start, end):
    return [R.brand_campaign_id.in_(bc_ids), func.coalesce(R.arm, "") != "holdout", R.last_at >= start, R.first_at < end]


def ad_report(db: Session, bcs: list[BrandCampaign], frm: date, to: date, base: str, header: dict) -> dict:
    start, end = day_bounds(frm, to)
    ids = [b.id for b in bcs] or ["-"]
    camp_ids = list(db.scalars(select(Campaign.id).where(Campaign.brand_campaign_id.in_(ids)))) or ["-"]
    rows = db.scalars(select(H).where(H.brand_campaign_id.in_(ids), H.hour >= start, H.hour < end)).all()
    exp = [r for r in rows if r.arm != "holdout"]
    tot, everything = _sum(exp), _sum(rows)
    reach_n, reach_imp = db.execute(select(func.count(distinct(R.install)), func.coalesce(func.sum(R.impressions), 0))
                                    .where(*_reach_q(ids, start, end))).one()
    m, low = _metrics(tot), _min()
    summary = {**{k: m[k] for k in ("impressions", "viewable", "viewable_rate")}, "measured_rate": _div(tot["measured"], tot["impressions"]),
               "avg_inview_s": m["avg_inview_s"], "exposure_hours": round(tot["inview_ms"] / 3.6e6, 2),
               "avg_screen_share": m["avg_screen_share"], "reach": reach_n, "frequency": _div(reach_imp, reach_n, 2),
               "interactions": tot["interactions"], "interaction_rate": m["interaction_rate"],
               "invalid_rate": _div(everything["invalid"], everything["impressions"] + everything["invalid"])}

    # over time
    day_reach = dict(db.execute(select(func.date(_utc(E.at)), func.count(distinct(E.install)))
                                .where(*_ad_filter(camp_ids, start, end)).group_by(func.date(_utc(E.at)))).all())
    by_day = _group(exp, lambda r: r.hour.date())
    daily = []
    for d in _days(frm, to):
        s = _sum(by_day.get(d, []))
        daily.append({"day": d.isoformat(), "impressions": s["impressions"], "viewable": s["viewable"], "interactions": s["interactions"],
                      "reach": day_reach.get(d, 0)})
    hod = {int(h): (i, v) for h, i, v in db.execute(
        select(func.extract("hour", _utc(E.at)), func.sum(_pint("imp")), func.sum(_pint("vimp")))
        .where(*_ad_filter(camp_ids, start, end)).group_by(func.extract("hour", _utc(E.at)))).all()}
    by_hour = [{"hour": h, "impressions": int(hod.get(h, (0, 0))[0] or 0), "viewable": int(hod.get(h, (0, 0))[1] or 0)} for h in range(24)]

    # by game, object, picture, slot
    apps = {a.app_key: a for a in db.scalars(select(Application))}
    game_reach = dict(db.execute(select(Application.app_key, func.count(distinct(R.install))).join(Campaign, Campaign.id == R.campaign_id)
                                 .join(Application, Application.id == Campaign.application_id).where(*_reach_q(ids, start, end))
                                 .group_by(Application.app_key)).all())
    by_game = []
    for key, rs in sorted(_group(exp, lambda r: r.app).items()):
        name = apps[key].name if key in apps else key
        if 0 < game_reach.get(key, 0) < low:
            by_game.append({"app_key": key, "name": name, **HIDDEN})
            continue
        gm = _metrics(_sum(rs))
        by_game.append({"app_key": key, "name": name, **{k: gm[k] for k in ("impressions", "viewable", "viewable_rate", "avg_inview_s",
                                                                             "interactions", "interaction_rate")},
                        "reach": game_reach.get(key, 0)})
    slots = {(k, p.placement_key): p for p, k in db.execute(select(Placement, Application.app_key)
                                                            .join(Application, Application.id == Placement.application_id)
                                                            .where(Application.app_key.in_({r.app for r in exp} or {"-"}))).all()}
    cat = kinds_svc.kinds(db, active_only=False)
    tests = list(db.scalars(select(CreativeTest).where(CreativeTest.brand_id.in_({b.brand_id for b in bcs} or {"-"}))
                            .order_by(CreativeTest.created_at)))
    b_of = {t.creative_b: t for t in tests}
    kind_of = lambda r: getattr(slots.get((r.app, r.placement_key)), "asset_kind", None)  # noqa: E731
    by_object = []
    for k, rs in sorted(_group(exp, kind_of).items(), key=lambda kv: kv[0] or "~"):
        om = _metrics(_sum(rs))
        by_object.append({"asset_kind": k, "kind_name": cat[k].name if k in cat else (k or "Other"),
                          **{x: om[x] for x in ("impressions", "viewable", "avg_inview_s", "avg_screen_share", "interactions", "interaction_rate")}})
    pics = {c.id: c for c in db.scalars(select(Creative).where(Creative.id.in_({r.creative_id for r in exp} or {"-"})))}
    by_picture = []
    for cid, rs in _group(exp, lambda r: r.creative_id).items():
        c, t, pm = pics.get(cid), b_of.get(cid), _metrics(_sum(rs))
        by_picture.append({"creative_id": cid or None, "name": c.name if c else None,
                           "asset_kind": (c.asset_kind if c else None) or (t.asset_kind if t else None),
                           "variant": (c.variant if c else None) or (t.variant if t else None),
                           "url": kinds_svc.media_url(base, c.storage_key) if c else None,
                           **{x: pm[x] for x in ("impressions", "viewable", "avg_inview_s", "interactions", "interaction_rate")}})
    by_picture.sort(key=lambda x: -x["impressions"])
    by_slot = []
    for (app_key, pkey), rs in sorted(_group(exp, lambda r: (r.app, r.placement_key)).items()):
        p, sm = slots.get((app_key, pkey)), _metrics(_sum(rs))
        by_slot.append({"app_key": app_key, "placement_key": pkey, "name": p.name if p else pkey, "asset_kind": p.asset_kind if p else None,
                        **{x: sm[x] for x in ("impressions", "viewable", "avg_inview_s", "interactions")}})
    kinds = [{"kind": k, "n": n} for k, n in sorted(tot["kinds"].items(), key=lambda kv: -kv[1])]

    # who: country and device (raw events)
    def _who(*cols):
        out = []
        for row in db.execute(select(*cols, func.count(distinct(E.install)), func.sum(_pint("imp")), func.sum(_pint("vimp")))
                              .where(*_ad_filter(camp_ids, start, end)).group_by(*cols).order_by(func.sum(_pint("imp")).desc())).all():
            *labels, reach, imp, vimp = row
            out.append(HIDDEN if reach < low else {**dict(zip([c.key for c in cols], labels)), "reach": reach,
                                                   "impressions": int(imp or 0), "viewable": int(vimp or 0)})
        return out
    by_country = [x if x.get("hidden") else {"country": x["country"], "approx": x["country_approx"], "reach": x["reach"],
                                             "impressions": x["impressions"], "viewable": x["viewable"]}
                  for x in _who(E.country, E.country_approx)]
    by_device = _who(E.device_class, E.os)

    reasons = db.execute(select(E.invalid, func.sum(_pint("imp"))).where(*_ad_filter(camp_ids, start, end, valid=False), E.invalid.is_not(None))
                         .group_by(E.invalid).order_by(func.sum(_pint("imp")).desc())).all()
    quality = {"invalid_impressions": everything["invalid"], "invalid_rate": summary["invalid_rate"],
               "by_reason": [{"reason": r, "n": int(n or 0)} for r, n in reasons]}

    return {"campaign": header, "summary": summary, "daily": daily, "by_hour_of_day": by_hour, "by_game": by_game, "by_object": by_object,
            "by_picture": by_picture, "by_slot": by_slot, "interactions_by_kind": kinds, "by_country": by_country, "by_device": by_device,
            "quality": quality, "economics": _economics(bcs, exp), "tests": _tests(db, tests, rows, camp_ids, start, end, base, pics),
            "lift": _lift(db, bcs, start, end), "benchmarks": BENCHMARKS, "method": METHOD}


def _economics(bcs: list[BrandCampaign], exp) -> dict | None:
    """Cost is impressions × CPM, never more than the budget. Campaigns in different currencies aren't added up."""
    priced = [b for b in bcs if b.price_cpm is not None]
    if not priced or len({b.currency for b in priced}) > 1:
        return None
    by_bc = _group(exp, lambda r: r.brand_campaign_id)
    cost = imps = vimp = inter = 0.0
    for b in priced:
        s = _sum(by_bc.get(b.id, []))
        c = s["impressions"] / 1000 * float(b.price_cpm)
        cost += min(c, float(b.budget)) if b.budget is not None else c
        imps, vimp, inter = imps + s["impressions"], vimp + s["viewable"], inter + s["interactions"]
    budget = sum(float(b.budget) for b in priced) if all(b.budget is not None for b in priced) else None
    return {"price_cpm": float(priced[0].price_cpm) if len(priced) == 1 else _div(cost * 1000, imps, 4), "currency": priced[0].currency,
            "cost": round(cost, 2), "budget": budget, "cost_per_1000_viewable": _div(cost * 1000, vimp, 4),
            "cost_per_engagement": _div(cost, inter, 4)}


def _tests(db: Session, tests: list[CreativeTest], rows, camp_ids, start, end, base: str, pics: dict) -> list[dict]:
    out = []
    pics = {**pics, **{c.id: c for c in db.scalars(select(Creative).where(
        Creative.id.in_({x for t in tests for x in (t.creative_a, t.creative_b)} or {"-"})))}}
    for t in tests:
        mine = [r for r in rows if r.arm in ("a", "b") and r.creative_id in (t.creative_a, t.creative_b)]
        if not mine and t.status != "running":
            continue
        arms = {arm: _sum([r for r in mine if r.arm == arm]) for arm in ("a", "b")}
        samples = {"a": [], "b": []}
        for arm, imp, ms in db.execute(select(_p("arm"), _pint("imp"), _pint("ms")).where(
                *_ad_filter(camp_ids, start, end), _p("c").in_([t.creative_a, t.creative_b]), _p("arm").in_(["a", "b"]))).all():
            if imp:
                samples[arm].append(ms / imp / 1000)

        def arm_out(arm: str, cid: str) -> dict:
            c, am = pics.get(cid), _metrics(arms[arm])
            return {"creative_id": cid, "url": kinds_svc.media_url(base, c.storage_key) if c else None,
                    **{x: am[x] for x in ("impressions", "viewable", "viewable_rate", "avg_inview_s", "interactions", "interaction_rate")}}
        out.append({"test_id": t.id, "asset_kind": t.asset_kind, "variant": t.variant, "status": t.status, "split": t.split,
                    "a": arm_out("a", t.creative_a), "b": arm_out("b", t.creative_b),
                    **test_verdict(arms["a"], arms["b"], samples["a"], samples["b"])})
    return out


def lift_numbers(exposed: tuple[int, int], held: tuple[int, int], holdout_pct: int) -> dict:
    """(answers, brand answers) per group -> the lift block."""
    (ne, be), (nh, bh), low = exposed, held, _min()
    se, sh = _div(be, ne), _div(bh, nh)
    group = lambda n, s: HIDDEN if 0 < n < low else {"answers": n, "brand_share": s}  # noqa: E731
    shown = ne >= low and nh >= low
    lift = round((se - sh) * 100, 1) if shown and se is not None and sh is not None else None
    p = two_prop_p(be, ne, bh, nh) if shown else None
    if lift is None or min(ne, nh) < MIN_LIFT_ANSWERS:
        verdict = f"Not enough data yet: each group needs {MIN_LIFT_ANSWERS} answers"
    elif p is not None and p < 0.05:
        verdict = f"Brand {'lift' if lift > 0 else 'drop'} of {abs(lift):.1f} points among players who saw it"
    else:
        verdict = "No significant difference yet"
    return {"holdout_pct": holdout_pct, "exposed": group(ne, se), "holdout": group(nh, sh), "lift_pts": lift,
            "p": None if p is None else round(p, 4), "verdict": verdict}


def _lift(db: Session, bcs: list[BrandCampaign], start, end) -> dict | None:
    ids = [b.id for b in bcs] or ["-"]
    holdout_pct = max((b.holdout_pct or 0 for b in bcs), default=0)
    polls = list(db.scalars(select(LiftPoll.id).where(LiftPoll.brand_campaign_id.in_(ids))))
    if not polls and holdout_pct == 0:
        return None
    n = {True: [0, 0], False: [0, 0]}
    for arm, answer, brand_option in db.execute(select(LiftAnswer.arm, LiftAnswer.answer, LiftPoll.brand_option)
                                                .join(LiftPoll, LiftPoll.id == LiftAnswer.poll_id)
                                                .where(LiftAnswer.poll_id.in_(polls or ["-"]), LiftAnswer.answer.is_not(None),
                                                       LiftAnswer.at >= start, LiftAnswer.at < end)).all():
        g = n[arm == "holdout"]
        g[0] += 1
        g[1] += int(answer == brand_option)
    return {**lift_numbers(tuple(n[False]), tuple(n[True]), holdout_pct), "polls": len(polls)}


# ---------- headers ----------
def campaign_header(db: Session, bc: BrandCampaign, brand: Brand) -> dict:
    apps = {a.id: a for a in db.scalars(select(Application).where(Application.id.in_({r["application_id"] for r in bc.results} or {"-"})))}
    return {"id": bc.id, "name": bc.name, "brand": brand.name, "brand_id": brand.id, "status": bc.status, "created_at": bc.created_at,
            "start_time": bc.start_time, "end_time": bc.end_time, "games": len(apps), "slots": len(bc.results),
            "game_list": [{"app_key": a.app_key, "name": a.name} for a in apps.values()], "holdout_pct": bc.holdout_pct,
            "price_cpm": float(bc.price_cpm) if bc.price_cpm is not None else None, "currency": bc.currency,
            "budget": float(bc.budget) if bc.budget is not None else None}


def brand_header(db: Session, brand: Brand, bcs: list[BrandCampaign]) -> dict:
    results = [r for b in bcs for r in b.results]
    apps = {a.id: a for a in db.scalars(select(Application).where(Application.id.in_({r["application_id"] for r in results} or {"-"})))}
    priced = {(float(b.price_cpm), b.currency) for b in bcs if b.price_cpm is not None}
    return {"id": brand.id, "name": brand.name, "brand": brand.name, "brand_id": brand.id,
            "status": "active" if any(b.status == "active" for b in bcs) else ("undone" if bcs else "none"),
            "created_at": min((b.created_at for b in bcs), default=brand.created_at),
            "start_time": None if any(b.start_time is None for b in bcs) else min((b.start_time for b in bcs), default=None),
            "end_time": None if any(b.end_time is None for b in bcs) else max((b.end_time for b in bcs), default=None),
            "games": len(apps), "slots": len({r["placement_id"] for r in results}),
            "game_list": [{"app_key": a.app_key, "name": a.name} for a in apps.values()],
            "holdout_pct": max((b.holdout_pct for b in bcs), default=0),
            "price_cpm": next(iter(priced))[0] if len(priced) == 1 else None, "currency": next(iter(priced))[1] if len(priced) == 1 else None,
            "budget": sum(float(b.budget) for b in bcs if b.budget is not None) if any(b.budget is not None for b in bcs) else None,
            "campaigns": [{"id": b.id, "name": b.name, "status": b.status} for b in bcs]}


# ---------- players ----------
def dau(db: Session, apps, frm: date, to: date) -> list[dict]:
    rows = dict(db.execute(select(PD.day, func.count(distinct(PD.install))).where(_af(PD.app, apps), PD.day.between(frm, to))
                           .group_by(PD.day)).all())
    return [{"day": d.isoformat(), "n": rows.get(d, 0)} for d in _days(frm, to)]


def mau(db: Session, apps, to: date) -> int:
    return db.scalar(select(func.count(distinct(PD.install))).where(_af(PD.app, apps), PD.day.between(to - timedelta(days=29), to))) or 0


def _first_days(apps):
    return select(P.install, func.min(P.first_day).label("d0")).where(_af(P.app, apps)).group_by(P.install).subquery()


def new_players(db: Session, apps, frm: date, to: date) -> list[dict]:
    f = _first_days(apps)
    rows = dict(db.execute(select(f.c.d0, func.count()).where(f.c.d0.between(frm, to)).group_by(f.c.d0)).all())
    return [{"day": d.isoformat(), "n": rows.get(d, 0)} for d in _days(frm, to)]


def _came_back(f, apps, n: int):
    return select(PD.install).where(_af(PD.app, apps), PD.install == f.c.install, PD.day == f.c.d0 + n).exists()


def retention(db: Session, apps, frm: date, to: date, n: int) -> float | None:
    """Day-n retention: of the players first seen n days before a day in the range, the share who played on day n."""
    f = _first_days(apps)
    total, back = db.execute(select(func.count(), func.count().filter(_came_back(f, apps, n)))
                             .where(f.c.d0.between(frm - timedelta(days=n), to - timedelta(days=n)))).one()
    return _div(back, total)


def cohorts(db: Session, apps, frm: date, to: date) -> list[dict]:
    """Weekly cohorts (by first day, weeks start on Monday): players, and day-1/7/14/30 retention among those whose day n
    has come (null before)."""
    f, ns, low = _first_days(apps), (1, 7, 14, 30), _min()
    week = cast(func.date_trunc(literal_column("'week'"), cast(f.c.d0, DateTime)), Date)
    cols = [func.count()] + [func.count().filter(_came_back(f, apps, n)) for n in ns] + [func.count().filter(f.c.d0 + n <= to) for n in ns]
    out = []
    for w, total, *rest in db.execute(select(week, *cols).where(f.c.d0.between(frm, to)).group_by(week).order_by(week)).all():
        label = w.isoformat()
        if 0 < total < low:
            out.append({"week": label, **HIDDEN})
            continue
        back, ready = rest[:4], rest[4:]
        out.append({"week": label, "players": total, **{f"d{n}": _div(b, r) for n, b, r in zip(ns, back, ready)}})
    return out


def _players_in(db: Session, apps, frm: date, to: date) -> int:
    return db.scalar(select(func.count(distinct(PD.install))).where(_af(PD.app, apps), PD.day.between(frm, to))) or 0


def _player_days(db: Session, apps, frm: date, to: date) -> tuple[int, int, int]:
    """(player days, sessions, active ms)."""
    n, s, ms = db.execute(select(func.count(), func.coalesce(func.sum(PD.sessions), 0), func.coalesce(func.sum(PD.active_ms), 0))
                          .where(_af(PD.app, apps), PD.day.between(frm, to))).one()
    return n, int(s), int(ms)


def _hourly(db: Session, app: str, frm: date, to: date) -> dict:
    start, end = day_bounds(frm, to)
    cols = ["sessions", "session_ms", "active_ms", "levels_started", "levels_won", "levels_lost", "levels_quit", "runs", "errors",
            "load_ms_sum", "load_n", "fps_sum", "fps_n", "invalid_events"]
    row = db.execute(select(*[func.coalesce(func.sum(getattr(G, c)), 0) for c in cols]).where(G.app == app, G.hour >= start, G.hour < end)).one()
    return dict(zip(cols, row))


def _breakdown(db: Session, apps, frm: date, to: date, *cols) -> list[dict]:
    low, out = _min(), []
    q = (select(*cols, func.count(distinct(P.install))).where(_af(P.app, apps), P.last_day >= frm, P.first_day <= to)
         .group_by(*cols).order_by(func.count(distinct(P.install)).desc()))
    for *labels, n in db.execute(q).all():
        out.append(HIDDEN if n < low else {**dict(zip([c.key for c in cols], labels)), "players": n})
    return out


def _valid(app: str, start, end):
    return [E.app == app, E.invalid.is_(None), E.at >= start, E.at < end]


# ---------- games ----------
def _game_row(db: Session, a: Application, frm: date, to: date) -> dict:
    h, players = _hourly(db, a.app_key, frm, to), _players_in(db, [a.app_key], frm, to)
    if 0 < players < _min():
        return {"app_key": a.app_key, "name": a.name, **HIDDEN}
    pdays, _s, _ms = _player_days(db, [a.app_key], frm, to)
    ended = h["levels_won"] + h["levels_lost"] + h["levels_quit"]
    return {"app_key": a.app_key, "name": a.name, "dau_avg": round(pdays / _measured_days(db, [a.app_key], frm, to), 2), "players": players,
            "sessions": int(h["sessions"]), "avg_session_s": _div(h["session_ms"] / 1000, h["sessions"], 1),
            "d1": retention(db, [a.app_key], frm, to, 1), "d7": retention(db, [a.app_key], frm, to, 7),
            "levels_won_rate": _div(h["levels_won"], ended), "errors_per_session": _div(h["errors"], h["sessions"]),
            "fps": _div(h["fps_sum"], h["fps_n"], 1)}


def games_report(db: Session, frm: date, to: date) -> dict:
    start, end = day_bounds(frm, to)
    apps = list(db.scalars(select(Application).order_by(Application.name)))
    names = {a.app_key: a.name for a in apps}
    hub = [HUB]
    pdays, _sessions, active = _player_days(db, hub, frm, to)
    game = _p("game")
    closes = dict(db.execute(select(game, func.avg(_pint("dur_ms"))).where(*_valid(HUB, start, end), E.event == "game_close")
                             .group_by(game)).all())
    opens, low = [], _min()
    for key, n, players in db.execute(select(game, func.count(), func.count(distinct(E.install))).where(*_valid(HUB, start, end), E.event == "game_open")
                                      .group_by(game).order_by(func.count().desc())).all():
        opens.append({"app_key": key, "name": names.get(key, key), **HIDDEN} if 0 < players < low else
                     {"app_key": key, "name": names.get(key, key), "opens": n, "players": players,
                      "avg_minutes": _div(float(closes[key]) / 60000, 1, 2) if closes.get(key) is not None else None})
    return {"hub": {"dau": dau(db, hub, frm, to), "mau": mau(db, hub, to), "new_players": new_players(db, hub, frm, to),
                    "sessions": int(_hourly(db, HUB, frm, to)["sessions"]), "minutes_per_player_day": _div(active / 60000, pdays, 2),
                    "retention": {f"d{n}": retention(db, hub, frm, to, n) for n in (1, 7, 30)}, "game_opens": opens},
            "games": [_game_row(db, a, frm, to) for a in apps]}


def _natural(v: str | None):
    return (0, int(v), "") if v and v.isdigit() else (1, 0, v or "")


def game_report(db: Session, a: Application, frm: date, to: date) -> dict:
    start, end = day_bounds(frm, to)
    k, apps = a.app_key, [a.app_key]
    h, players = _hourly(db, k, frm, to), _players_in(db, apps, frm, to)
    pdays, _s, active = _player_days(db, apps, frm, to)
    v = _valid(k, start, end)
    screen = _p("name")
    screens = [{"name": n, "views": c} for n, c in db.execute(select(screen, func.count()).where(*v, E.event == "screen")
                                                             .group_by(screen).order_by(func.count().desc()).limit(30)).all()]
    level, result = _p("level"), _p("result")
    lv = defaultdict(lambda: {"started": 0, "won": 0, "lost": 0, "quit": 0, "dur": 0.0, "ended": 0})
    for lvl, ev, res, n, dur in db.execute(select(level, E.event, result, func.count(), func.avg(_pint("dur_ms")))
                                           .where(*v, E.event.in_(["level_start", "level_end"])).group_by(level, E.event, result)).all():
        x = lv[lvl]
        if ev == "level_start":
            x["started"] += n
        else:
            if res in ("win", "lose", "quit"):
                x[{"win": "won", "lose": "lost", "quit": "quit"}[res]] += n
            x["dur"] += float(dur or 0) * n
            x["ended"] += n
    levels = [{"level": lvl, "started": x["started"], "won": x["won"], "lost": x["lost"], "quit": x["quit"],
               "win_rate": _div(x["won"], x["won"] + x["lost"] + x["quit"]), "avg_s": _div(x["dur"] / 1000, x["ended"], 1)}
              for lvl, x in sorted(lv.items(), key=lambda kv: _natural(kv[0]))][:200]
    runs, avg_score, best, avg_run = db.execute(select(func.count(), func.avg(_pint("score")), func.max(_pint("score")),
                                                       func.avg(_pint("dur_ms"))).where(*v, E.event == "run_end")).one()
    load = E.props["load_ms"].as_float()
    fps = E.props["fps"].as_float()
    p50, p90 = db.execute(select(func.percentile_cont(0.5).within_group(load), func.percentile_cont(0.9).within_group(load))
                          .where(*v, E.event == "session_start", load.is_not(None))).one()
    p10 = db.scalar(select(func.percentile_cont(0.1).within_group(fps)).where(*v, E.event == "perf", fps.is_not(None)))
    msg = _p("msg")
    errors = [{"msg": m, "n": n} for m, n in db.execute(select(msg, func.count()).where(*v, E.event == "error").group_by(msg)
                                                       .order_by(func.count().desc()).limit(10)).all()]
    return {"app_key": k, "name": a.name,
            "audience": {"dau": dau(db, apps, frm, to), "mau": mau(db, apps, to), "new_players": new_players(db, apps, frm, to),
                         "countries": _breakdown(db, apps, frm, to, P.country), "devices": _breakdown(db, apps, frm, to, P.device_class, P.os)},
            "engagement": {"sessions": int(h["sessions"]), "sessions_per_player": _div(_s, players, 2),
                           "avg_session_s": _div(h["session_ms"] / 1000, h["sessions"], 1),
                           "minutes_per_player_day": _div(active / 60000, pdays, 2), "screens": screens},
            "retention": {**{f"d{n}": retention(db, apps, frm, to, n) for n in (1, 7, 30)}, "cohorts": cohorts(db, apps, frm, to)},
            "progress": {"levels": levels, "runs": runs, "avg_score": _div(float(avg_score or 0), 1, 1) if runs else None,
                         "best_score": int(best) if runs else None, "avg_run_s": _div(float(avg_run or 0) / 1000, 1, 1) if runs else None},
            "health": {"load_ms_p50": None if p50 is None else round(p50), "load_ms_p90": None if p90 is None else round(p90),
                       "fps_avg": _div(h["fps_sum"], h["fps_n"], 1), "fps_p10": None if p10 is None else round(p10, 1),
                       "errors_per_session": _div(h["errors"], h["sessions"]), "top_errors": errors}}


def audience_report(db: Session, frm: date, to: date) -> dict:
    """The hub's audience across every game, for pitching. A player is one install, however many games they play."""
    apps = list(db.scalars(select(Application).where(Application.integration_enabled.is_(True)).order_by(Application.name)))
    pairs = db.scalar(select(func.count()).select_from(select(PD.day, PD.install).where(PD.day.between(frm, to)).distinct().subquery())) or 0
    games_only = [a.app_key for a in apps] or ["-"]
    _n, sessions, active = _player_days(db, games_only, frm, to)
    if not active:  # no game reports active time: the hub's foreground time
        active = _player_days(db, [HUB], frm, to)[2]
    since = db.scalar(select(func.min(P.first_day)))
    return {"players_30d": _players_in(db, None, frm, to), "dau_avg": round(pairs / _measured_days(db, None, frm, to), 2), "mau": mau(db, None, to),
            "minutes_per_player_day": _div(active / 60000, pairs, 2), "sessions_per_player_day": _div(sessions, pairs, 2),
            "retention": {f"d{n}": retention(db, None, frm, to, n) for n in (1, 7, 30)},
            # games are the apps with game sprites (FocusFlow-style apps with pictures aren't hub games)
            "games": db.scalar(select(func.count(distinct(Placement.application_id))).where(
                Placement.integration == "sprite", Placement.application_id.in_([a.id for a in apps]))) or 0,
            "game_themes": sorted({t for a in apps for t in (a.themes or [])}),
            "countries": _breakdown(db, None, frm, to, P.country), "devices": _breakdown(db, None, frm, to, P.device_class, P.os),
            "since": since.isoformat() if since else None}
