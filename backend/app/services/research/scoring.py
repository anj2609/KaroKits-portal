"""The score (docs/ideas-spec.md §8): 100 points, with a breakdown the dashboard shows as it is.
breakdown = {part: {points, max, label, note}}.

- rising (25): the mechanic's young, new, climbing and under-a-year-old games on BOTH stores, how widely they chart
  (charts x countries); established games add little; a mechanic seen only in web games is capped low.
- hook (15), feel (10), session_depth (15, with 4.5 for the mode/session fit): from the agent's pairwise judgements
  (pairwise.py), relative to the run's best idea on each criterion (it gets full marks); without judgements.json,
  from its self-scores, and the note says so.
- brands (15): how many ad objects, how many of them you play with, how many any brand can supply. Valid new objects
  count like catalogue ones. Nothing about which brands we have: ideas come from the market.
- buildable (10): build effort.
- fresh (10): how crowded the idea's mechanic family is with established games in the current charts (few = room;
  many = crowded; no chart game at all = unproven); rising games are not crowding, rising rewards them. Minus a
  little when it plays like a famous game with only a new theme."""
import math
from dataclasses import dataclass, field

from . import checks as chk
from . import mechanics as mech
from .signals import CHART_SOURCES, WEB_SOURCES
from .text import name_key

EFFORT_POINTS = {"low": 10, "medium": 6, "high": 2}
RISING_GAME = {"young": 3.0, "new": 3.0, "climber": 3.0, "recent": 2.0}
ESTABLISHED_GAME = 0.5
WEB_GAME = 0.5
TEXT_SIGNAL = 0.25  # news, Reddit, reviews in seen_in
WEB_ONLY_CAP = 5.0
FEW_GAMES = 3  # up to this many chart games in a family is room, however small the run
FRESH_SHARE = ((0.02, 10.0, "room in the charts"), (0.04, 8.0, "a few chart games"), (0.07, 6.0, "a busy family"),
               (0.12, 4.0, "crowded"), (1.01, 2.0, "very crowded"))  # share of all the run's distinct chart games
KNOWN_THEME_ONLY = 3.0


@dataclass
class Judged:
    """Pairwise results: {criterion: {idea index: {strength, wins, games}}}; note says where they came from."""
    by: dict[str, dict[int, dict]] = field(default_factory=dict)
    note: str = ""
    used: bool = False


@dataclass
class ScoreContext:
    mechanics: dict[str, dict]
    signals: dict[str, dict]
    kinds: dict[str, dict]
    judged: Judged = field(default_factory=Judged)
    _families: dict[str, int] = field(default_factory=dict)

    def chart_games(self) -> int:
        if "*" not in self._families:
            self._families["*"] = len({name_key(s.get("title", "")) for s in self.signals.values() if s.get("source") in CHART_SOURCES} - {""})
        return self._families["*"]

    def family_size(self, fam: str) -> int:
        if fam not in self._families:
            self._families[fam] = len(mech.family_games(fam, self.mechanics, self.signals))
        return self._families[fam]

    def family_established(self, fam: str) -> int:
        """How many of the family's chart games are established (no young, new, climbing or recent signal): only
        these make a family crowded. Rising games are the opportunity, and the rising part already rewards them."""
        key = "est:" + fam
        if key not in self._families:
            games = mech.family_signals(fam, self.mechanics, self.signals)
            self._families[key] = sum(all(_kind(s) == "established" for s in sigs) for sigs in games.values())
        return self._families[key]


def _part(points: float, mx: float, label: str, note: str) -> dict:
    return {"points": round(max(0.0, min(mx, points)), 1), "max": mx, "label": label, "note": note}


def _num(v, default: float = 0.0) -> float:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else default


def _kind(s: dict) -> str:
    """young / new / climber / recent / established for a store game signal."""
    m = s.get("meta") or {}
    src = s.get("source")
    if src == "chart_young" or m.get("stage") == "young":
        return "young"
    if src == "chart_new" or m.get("new"):
        return "new"
    if src == "chart_climber" or m.get("climber"):
        return "climber"
    if m.get("rising") or src in ("apple_new", "play_new"):
        return "recent"
    return "established"


def rising(idea: dict, sc: ScoreContext) -> dict:
    m = sc.mechanics.get(idea.get("mechanic_id") or "")
    ids = [i for i in (m or {}).get("seen_in", []) if isinstance(i, str)]
    basis = "its mechanic's games"
    if not m:  # no mechanic (an own idea, or mechanics.json missing): what the idea itself cites
        ids = [w.get("signal_id") for w in idea.get("why_now") or [] if isinstance(w, dict)]
        basis = "the signals it cites"
    sigs = [sc.signals[i] for i in dict.fromkeys(ids) if i in sc.signals]
    games = [s for s in sigs if s.get("source") in CHART_SOURCES]
    web = [s for s in sigs if s.get("source") in WEB_SOURCES]
    other = [s for s in sigs if s not in games and s not in web]
    kinds = [_kind(s) for s in games]
    rising_games = [s for s, k in zip(games, kinds) if k != "established"]
    pts = sum(RISING_GAME.get(k, ESTABLISHED_GAME) for k in kinds) + WEB_GAME * len(web) + TEXT_SIGNAL * len(other)
    pts = min(15.0, pts)
    spread = sum(int((s.get("meta") or {}).get("spread_total") or (s.get("meta") or {}).get("spread") or 1) for s in rising_games)
    pts += min(10.0, spread / 3)
    stores = sorted({(s.get("meta") or {}).get("store") or "apple" for s in games})
    counts = {k: kinds.count(k) for k in ("young", "new", "climber", "recent", "established")}
    note = (f"{len(rising_games)} rising games in {basis} ({counts['young']} young, {counts['new'] + counts['climber']} new or climbing, "
            f"{counts['recent']} under a year old) on {' and '.join({'apple': 'App Store', 'play': 'Google Play'}.get(x, x) for x in stores) or 'no store'}, "
            f"spread {spread} charts x countries; {counts['established']} established; {len(web)} web games")
    if not games:
        pts = min(pts, WEB_ONLY_CAP)
        note = ("unproven: no App Store or Google Play game behind it (web games are a minor signal); " if web or other
                else "no signals behind it; ") + note
    return _part(pts, 25, "Proof the mechanic is rising", note)


def _judged(sc: ScoreContext, crit: str, index: int | None) -> dict | None:
    if not sc.judged.used or index is None:
        return None
    return sc.judged.by.get(crit, {}).get(index)


def _criterion(idea: dict, sc: ScoreContext, index: int | None, crit: str, mx: float, label: str) -> dict:
    j = _judged(sc, crit, index)
    if j:
        # Relative to the run's best: the comparisons only say which idea is better, so the idea that judges best on
        # this criterion gets full marks and the others their share of its strength (the raw strength of even an
        # unbeaten idea stays near 0.85, which capped every score in the 70s).
        best = max((v["strength"] for v in sc.judged.by.get(crit, {}).values()), default=0.0)
        share = j["strength"] / best if best > 0 else 0.0
        return _part(share * mx, mx, label, f"won {j['wins']} of {j['games']} {crit} comparisons ({share:.0%} of the run's best)")
    v = _num((idea.get("self_scores") or {}).get(crit))
    why = sc.judged.note if not sc.judged.used else "not in the pairwise comparisons (it failed a check when they were made)"
    return _part(v / 5 * mx, mx, label, f"self-score {v:g}/5 ({why})")


def session_depth(idea: dict, sc: ScoreContext, index: int | None) -> dict:
    d = _criterion(idea, sc, index, "depth", 10.5, "Session and depth")
    ss, mode = _num(idea.get("session_seconds")), idea.get("mode")
    fit = 4.5 if (mode == "levels" and 45 <= ss <= 90) or (mode == "endless" and 30 <= ss <= 90) else 2.25 if 30 <= ss <= 120 else 0.0
    return _part(d["points"] + fit, 15, "Session and depth", f"depth: {d['note']}; +{fit:g} for a {mode} run of {ss:g} s")


def brands(idea: dict, kinds: dict[str, dict]) -> dict:
    keys = list(dict.fromkeys(o["asset_kind"] for o in idea.get("ad_objects") or []
                              if isinstance(o, dict) and o.get("new") is not True and o.get("asset_kind") in kinds))
    new, _ = chk.new_objects(idea, kinds)
    n = len(keys) + len(new)
    if not n:
        return _part(0, 15, "Brand objects", "no valid ad objects")
    pieces = sum(kinds[k].get("role") in chk.PIECE_ROLES for k in keys) + sum(chk.is_piece_role(o["role"]) for o in new)
    uni = sum(bool(kinds[k].get("universal")) for k in keys) + sum(bool(o["universal"]) for o in new)
    pts = min(6.0, 1.5 * n) + 4.5 * min(1.0, 2 * pieces / n) + 4.5 * uni / n
    note = f"{n} objects ({len(new)} new), {pieces} you play with, {uni / n:.0%} any brand can supply"
    return _part(pts, 15, "Brand objects", note)


def fresh(idea: dict, sc: ScoreContext, known_note: str | None = None) -> dict:
    m = sc.mechanics.get(idea.get("mechanic_id") or "")
    fam = mech.family_key(m, idea.get("core_verb") or "")
    n = sc.family_size(fam) if fam else 0
    est = sc.family_established(fam) if fam else 0
    total = sc.chart_games()
    if n == 0:
        pts, why = 3.0, "unproven: no chart game plays like this"
    elif est <= FEW_GAMES:
        pts, why = 10.0, "room in the charts"
    else:
        pts, why = next((p, w) for top, p, w in FRESH_SHARE if est / max(1, total) < top)
    note = (f"{why}: {est} established of the family's {n} chart games ({total} distinct in the run), family {fam!r}"
            if fam else why)
    if known_note and chk.theme_only_twist(idea):
        pts -= KNOWN_THEME_ONLY
        note += f"; {known_note.split(';')[0].lower()} with only a new theme (-{KNOWN_THEME_ONLY:g})"
    return _part(pts, 10, "Familiar but fresh", note)


def score(idea: dict, sc: ScoreContext, index: int | None = None, known_note: str | None = None) -> tuple[float, dict]:
    if not isinstance(idea, dict):
        return 0.0, {}
    effort = idea.get("build_effort")
    b = {"rising": rising(idea, sc),
         "hook": _criterion(idea, sc, index, "hook", 15, "3-second hook"),
         "feel": _criterion(idea, sc, index, "feel", 10, "Satisfying feel"),
         "session_depth": session_depth(idea, sc, index),
         "brands": brands(idea, sc.kinds),
         "buildable": _part(EFFORT_POINTS.get(effort, 0), 10, "Buildable by the studio", f"build effort {effort or 'not given'}"),
         "fresh": fresh(idea, sc, known_note)}
    return round(sum(p["points"] for p in b.values()), 1), b


def family_of(idea: dict, mechanics: dict[str, dict] | None = None) -> str:
    """The idea's mechanic family, so two skins of one puzzle never both reach the top 5. Falls back to the core verb."""
    m = (mechanics or {}).get(idea.get("mechanic_id") or "") if isinstance(idea, dict) else None
    return mech.family_key(m, (idea.get("core_verb") or "") if isinstance(idea, dict) else "")


def top5(ideas: list[dict], scores: list[float], passed: list[bool], n: int = 5, mechanics: dict[str, dict] | None = None) -> list[int]:
    """Indexes of the best-scored passing ideas, one per mechanic family, best first."""
    order = sorted((i for i in range(len(ideas)) if passed[i]), key=lambda i: -scores[i])
    out, seen = [], set()
    for i in order:
        f = family_of(ideas[i], mechanics)
        if f in seen:
            continue
        seen.add(f)
        out.append(i)
        if len(out) == n:
            break
    return out
