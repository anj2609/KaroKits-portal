"""brief.md: the compact view of a run's signals that the market-researcher agent reads (docs/ideas-spec.md §1).

signals.json can hold ~1,500 signals (over 1 MB, ~300k tokens): too much for the agent to read cheaply. The brief keeps
one short line per useful signal, grouped by what it proves, about a tenth of the size. signals.json stays the source
of truth: the checks verify every quote against it. Lines are "id | title | text": text is a PREFIX of the signal's
text, so any quote copied from a brief line is still found word for word in the full signal.

Chart games are grouped rising first (young, new in a chart, climbing, released in the last 12 months), then the
established ones (big, but older than a year: they show what is crowded, not what is rising). Within a group the
games in the most charts x countries (both stores together) come first, then by rank. Each line names its store.
"""
import re

from .signals import STORE_CHART, WEB_SOURCES


def _src(*keys):
    return lambda s: s.get("source") in keys


def _recent(s):
    m = s.get("meta") or {}
    return s.get("source") in STORE_CHART.values() and m.get("rising") is True


def _established(s):
    m = s.get("meta") or {}
    return s.get("source") in STORE_CHART.values() and not m.get("rising")


# (heading, which signals, max signals, max text chars, chart order). Rising signals in full, the rest trimmed.
_SECTIONS = [
    ("Young games in a top 100 (released in the last 90 days, App Store and Google Play): the strongest rising signal",
     _src("chart_young"), 140, 240, True),
    ("New in a chart since the previous run", _src("chart_new"), 80, 200, True),
    ("Climbers (up 10+ places since the previous run)", _src("chart_climber"), 80, 200, True),
    ("Released in the last 12 months and in a top 100", _recent, 100, 200, True),
    ("Newest free games on the App Store (released in the last 12 months)", _src("apple_new"), 60, 150, False),
    ("Established chart games (released over a year ago, or release date not known): big, but NOT rising evidence; "
     "use them to see what is crowded", _established, 120, 110, True),
    ("Player reviews on the App Store (stars in the title)", _src("apple_reviews"), 60, 240, False),
    ("Player reviews on Google Play (stars in the title)", _src("play_reviews"), 60, 240, False),
    ("YouTube: most viewed mobile game videos of the last 14 days", _src("youtube"), 80, 180, False),
    ("HTML5 web games (GameDistribution, itch.io): a minor signal, never enough alone to show a mechanic is rising",
     _src(*WEB_SOURCES), 50, 110, False),
    ("Games-industry news (last 30 days, about a game or mechanic)", _src("news"), 60, 160, False),
    ("Players on Reddit (last 30 days, about a game or mechanic)", _src("reddit"), 60, 140, False),
]


def _clean(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "")).replace("|", "/").strip()


def _prefix(text: str, n: int) -> str:
    text = _clean(text)
    if len(text) <= n:
        return text
    cut = text[:n]
    return cut[: cut.rfind(" ")] if " " in cut[n // 2:] else cut  # end on a whole word


def _rank(s: dict) -> int:
    r = (s.get("meta") or {}).get("rank")
    return r if isinstance(r, int) else 999


def _spread(s: dict) -> int:
    m = s.get("meta") or {}
    v = m.get("spread_total") or m.get("spread") or m.get("charts") or 0
    return v if isinstance(v, int) else 0


def chart_order(rows: list[dict]) -> list[dict]:
    """Most charts x countries (both stores) first, then the best rank."""
    return sorted(rows, key=lambda s: (-_spread(s), _rank(s)))


def build(run_id: str, focus: str | None, first_run: bool, sources: list[dict], signals: list[dict]) -> str:
    out = [f"# Signals brief, run {run_id}",
           "Our games are casual portrait one-thumb games played on PHONES: read the mobile market (App Store, Google Play, YouTube).",
           "Every line: `id | title | text`. Quote ONLY words that appear in a line (copy them exactly); cite its id.",
           "The full signals (with URLs) are in signals.json; the checks verify your quotes against them."]
    if focus:
        out.append(f"Focus: {focus}")
    if first_run:
        out.append("First run: no previous run to compare, so there are no 'new in chart' or 'climber' signals yet; "
                   "rising = released in the last 12 months.")
    failed = [f"{s['key']} ({s.get('error')})" for s in sources if not s.get("ok") and not s.get("skipped")]
    skipped = [f"{s['key']} ({s.get('error')})" for s in sources if s.get("skipped")]
    if failed:
        out.append("Sources that failed: " + "; ".join(failed))
    if skipped:
        out.append("Sources skipped: " + "; ".join(skipped))
    used: set[str] = set()
    for heading, pick, cap, width, charts in _SECTIONS:
        rows = [s for s in signals if s.get("id") not in used and pick(s)]
        if not rows:
            continue
        if charts:
            rows = chart_order(rows)
        shown = rows[:cap]
        used.update(s["id"] for s in rows)
        out.append(f"\n## {heading} ({len(shown)} of {len(rows)})")
        out += [f"{s['id']} | {_clean(s.get('title'))[:90]} | {_prefix(s.get('text', ''), width)}" for s in shown]
    return "\n".join(out) + "\n"
