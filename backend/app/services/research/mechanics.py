"""mechanics.json checked in code before anything is scored (docs/ideas-spec.md §5): the agent groups games into
mechanics, code makes sure the grouping holds.

- Evidence must match: every game signal in a mechanic's `seen_in` must mention the mechanic's action (its verb, or
  a synonym from vocab.ACTIONS: "organize" backs sort, "parking" backs a jam). Games that don't are dropped from it.
- One game backs one mechanic: a signal in several mechanics' `seen_in` stays only in the one it fits best.
- A mechanic backed only by web-portal games (no App Store or Google Play game) is "unproven".
Everything moved or dropped is reported (result.json and the finish summary), never silent."""
import copy

from . import vocab
from .signals import CHART_SOURCES, WEB_SOURCES
from .text import name_key, words

GAME_SOURCES = CHART_SOURCES + WEB_SOURCES


def _text(s: dict) -> str:
    return vocab.game_words(s)


def family_key(m: dict | None, fallback: str = "") -> str:
    """The mechanic's family (mechanics.json `family`, e.g. "tap pieces out in order" covers arrows, cars and buses),
    normalised; else the fallback (an idea's core verb)."""
    fam = (m or {}).get("family") if isinstance((m or {}).get("family"), str) else ""
    key = " ".join(words(fam)) or fam.strip().lower()
    if key:
        return key
    return " ".join(words(fallback)) or str(fallback or "").strip().lower()


def check(mechanics: dict[str, dict], signals: dict[str, dict]) -> tuple[dict[str, dict], dict]:
    """(checked mechanics, report). Checked mechanics keep only matching signals in seen_in and carry
    `evidence`: {store_games, web_games, other, unproven}."""
    out = {mid: copy.deepcopy(m) for mid, m in mechanics.items()}
    report = {"mismatched": [], "moved": [], "missing": []}
    for mid, m in out.items():
        keep = []
        for sid in dict.fromkeys(i for i in m.get("seen_in") or [] if isinstance(i, str)):
            s = signals.get(sid)
            if s is None:
                report["missing"].append({"mechanic": mid, "signal_id": sid})
                continue
            if s.get("source") in GAME_SOURCES and not vocab.matches_mechanic(m, _text(s)):
                report["mismatched"].append({"mechanic": mid, "signal_id": sid, "title": s.get("title", "")})
                continue
            keep.append(sid)
        m["seen_in"] = keep
    owners: dict[str, list[str]] = {}
    for mid, m in out.items():
        for sid in m["seen_in"]:
            owners.setdefault(sid, []).append(mid)
    for sid, mids in owners.items():
        if len(mids) < 2:
            continue
        text = _text(signals[sid])
        best = max(mids, key=lambda mid: (vocab.fit(out[mid], text), -mids.index(mid)))
        for mid in mids:
            if mid != best:
                out[mid]["seen_in"] = [i for i in out[mid]["seen_in"] if i != sid]
        report["moved"].append({"signal_id": sid, "title": signals[sid].get("title", ""), "kept_in": best,
                                "removed_from": [mid for mid in mids if mid != best]})
    for m in out.values():
        srcs = [signals[i].get("source") for i in m["seen_in"]]
        store = sum(1 for s in srcs if s in CHART_SOURCES)
        web = sum(1 for s in srcs if s in WEB_SOURCES)
        m["evidence"] = {"store_games": store, "web_games": web, "other": len(srcs) - store - web, "unproven": store == 0}
    return out, report


def summary(report: dict) -> str:
    parts = []
    if report.get("mismatched"):
        parts.append(f"{len(report['mismatched'])} game signals dropped from a mechanic they don't mention")
    if report.get("moved"):
        parts.append(f"{len(report['moved'])} games backed several mechanics and now back only the best fit")
    if report.get("missing"):
        parts.append(f"{len(report['missing'])} seen_in ids are not in this run")
    return "; ".join(parts)


def family_games(fam: str, mechanics: dict[str, dict], signals: dict[str, dict]) -> set[str]:
    """The distinct chart games (by name, across stores) that play like this family: the family's own seen_in games
    and every chart game in the run whose text mentions one of the family's mechanic actions."""
    ms = [m for m in mechanics.values() if family_key(m) == fam] or [{"verb": fam}]  # no mechanic: the family words as the verb
    names = set()
    for m in ms:
        for sid in m.get("seen_in") or []:
            s = signals.get(sid)
            if s and s.get("source") in CHART_SOURCES:
                names.add(name_key(s.get("title", "")))
    for s in signals.values():
        if s.get("source") in CHART_SOURCES and any(vocab.matches_mechanic(m, _text(s)) for m in ms):
            names.add(name_key(s.get("title", "")))
    names.discard("")
    return names


def youtube_buzz(m: dict | None, signals: dict[str, dict]) -> tuple[int, int]:
    """(videos, total views) of this run's YouTube signals that mention the mechanic's action."""
    if not m:
        return 0, 0
    n = views = 0
    for s in signals.values():
        if s.get("source") == "youtube" and vocab.matches_mechanic(m, _text(s)):
            n += 1
            v = (s.get("meta") or {}).get("views")
            views += v if isinstance(v, int) else 0
    return n, views
