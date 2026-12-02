"""Similar games on an idea card (docs/ideas-spec.md §6): store games that play like the idea, taken from its own
mechanic. The agent's picks were often loosely related (a game that only shares a theme or an object), so in `finish`
code keeps a cited game only when it is one of the idea's mechanic's games, or a chart game of the same family whose
text says the family's action, and tops the list up from the mechanic's own games: rising ones first, then the ones
in the most charts x countries. Runs before the cited reviews are fetched, so the games it adds get their complaints."""
from . import mechanics as mech
from .scoring import _kind
from .signals import CHART_SOURCES
from .text import name_key

MAX = 3
ORDER = {"young": 0, "new": 0, "climber": 1, "recent": 2, "established": 3}


def _spread(s: dict) -> int:
    meta = s.get("meta") or {}
    return int(meta.get("spread_total") or meta.get("spread") or 1)


def pick(ideas: list, mechanics: dict[str, dict], signals: list[dict]) -> None:
    """Rewrites each idea's similar_games in place (at most MAX, one per game). An idea with no mechanic and no family
    games keeps what the agent cited."""
    by_id = {s.get("id"): s for s in signals if isinstance(s, dict)}
    for idea in ideas:
        if not isinstance(idea, dict):
            continue
        m = mechanics.get(idea.get("mechanic_id") or "")
        fam = mech.family_key(m, idea.get("core_verb") or "")
        own = [sid for sid in dict.fromkeys((m or {}).get("seen_in") or [])
               if isinstance(sid, str) and (by_id.get(sid) or {}).get("source") in CHART_SOURCES]
        family = {s["id"] for sigs in mech.family_signals(fam, mechanics, by_id).values() for s in sigs} if fam else set()
        allowed = set(own) | family
        if not allowed:
            continue
        verb = (m or {}).get("verb") or idea.get("core_verb") or fam
        out, names = [], set()

        def add(g: dict, sid: str, why: str):
            name = name_key((by_id.get(sid) or {}).get("title", ""))
            if len(out) < MAX and name and name not in names:
                names.add(name)
                out.append({**g, "signal_id": sid, "why_similar": why})
        for g in idea.get("similar_games") or []:
            if isinstance(g, dict) and g.get("signal_id") in allowed:
                add(g, g["signal_id"], f"same mechanic: {verb}" if g["signal_id"] in own else f"same kind of game: {fam}")
        for sid in sorted(own, key=lambda i: (ORDER.get(_kind(by_id[i]), 3), -_spread(by_id[i]))):
            add({"what_players_complain_about": "", "complaint_signal_ids": []}, sid, f"same mechanic: {verb}")
        idea["similar_games"] = out
