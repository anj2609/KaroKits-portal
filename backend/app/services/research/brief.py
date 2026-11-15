"""brief.md: the compact view of a run's signals that the market-researcher agent reads (docs/ideas-spec.md §1).

signals.json can hold ~1,500 signals (over 1 MB, ~300k tokens): too much for the agent to read cheaply. The brief keeps
one short line per useful signal, grouped by what it proves, about a tenth of the size. signals.json stays the source
of truth: the checks verify every quote against it. Lines are "id | title | text": text is a PREFIX of the signal's
text, so any quote copied from a brief line is still found word for word in the full signal.

Chart games are grouped rising first (young, new in a chart, climbing, released in the last 12 months), then the
established ones (big, but older than a year: they show what is crowded, not what is rising). Within a group the
games in the most charts x countries (both stores together) come first, then by rank. Each line names its store.

The agent must read it in one Read (refused over 25,000 tokens), so the brief is held under BUDGET characters: the
rising sections are shown whole, the others are capped, and if it is still too long the least useful sections lose
lines first (established games, then web games, news and Reddit, ...), the rising sections last.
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


# The agent reads the brief in ONE Read, which is refused over 25,000 tokens (the run of 2026-11-15: 145,009 characters =
# 26,567 tokens, ~5.5 characters a token). BUDGET keeps it comfortably under (~18k tokens); build() enforces it.
BUDGET = 100_000

# (heading, which signals, max signals, max text chars, chart order, keep). Rising signals in full, the rest trimmed.
# keep: when the brief is still over BUDGET, the lowest-keep sections lose their last lines first (rising sections last).
_SECTIONS = [
    ("Young games in a top 100 (released in the last 90 days, App Store and Google Play): the strongest rising signal",
     _src("chart_young"), 140, 240, True, 9),
    ("New in a chart since the previous run", _src("chart_new"), 80, 200, True, 8),
    ("Climbers (up 10+ places since the previous run)", _src("chart_climber"), 80, 200, True, 8),
    ("Released in the last 12 months and in a top 100", _recent, 100, 200, True, 7),
    ("Newest free games on the App Store (released in the last 12 months)", _src("apple_new"), 20, 100, False, 4),
    ("Established chart games (released over a year ago, or release date not known): big, but NOT rising evidence; "
     "use them to see what is crowded", _established, 50, 40, True, 1),
    ("Player reviews on the App Store (stars in the title)", _src("apple_reviews"), 15, 150, False, 5),
    ("Player reviews on Google Play (stars in the title)", _src("play_reviews"), 15, 150, False, 5),
    ("HTML5 web games (GameDistribution, itch.io): a minor signal, never enough alone to show a mechanic is rising",
     _src(*WEB_SOURCES), 10, 70, False, 2),
    ("Games-industry news (last 30 days, about a game or mechanic)", _src("news"), 12, 110, False, 3),
    ("Players on Reddit (last 30 days, about a game or mechanic)", _src("reddit"), 12, 100, False, 3),
]
TITLE_WIDTH = 90
ESTABLISHED_TITLE_WIDTH = 40  # established games only show what is crowded: a short name is enough
MIN_LINES = 8  # over BUDGET, every section first keeps at least this many lines before any section is dropped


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


def build(run_id: str, focus: str | None, first_run: bool, sources: list[dict], signals: list[dict], budget: int = BUDGET) -> str:
    out = [f"# Signals brief, run {run_id}",
           "Our games are casual portrait one-thumb games played on PHONES: read the mobile market (App Store and Google Play).",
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
    sections = []  # [heading, total, keep, lines]
    for heading, pick, cap, width, charts, keep in _SECTIONS:
        rows = [s for s in signals if s.get("id") not in used and pick(s)]
        if not rows:
            continue
        if charts:
            rows = chart_order(rows)
        used.update(s["id"] for s in rows)
        tw = ESTABLISHED_TITLE_WIDTH if pick is _established else TITLE_WIDTH
        lines = [f"{s['id']} | {_clean(s.get('title'))[:tw]} | {_prefix(s.get('text', ''), width)}" for s in rows[:cap]]
        sections.append([heading, len(rows), keep, lines])
    _fit(out, sections, budget)
    for heading, total, _, lines in sections:
        if lines:
            out.append(f"\n## {heading} ({len(lines)} of {total})")
            out += lines
    return "\n".join(out) + "\n"


def _fit(head: list[str], sections: list[list], budget: int) -> None:
    """Drop the last lines of the lowest-keep sections (in place) until the brief fits the budget in characters."""
    size = sum(len(x) + 1 for x in head) + 1
    size += sum(len(f"\n## {h} ({len(ls)} of {t})") + 1 + sum(len(x) + 1 for x in ls) for h, t, _, ls in sections)
    for floor in (MIN_LINES, 0):  # first every section down to a few lines (lowest keep first), then whole sections
        while size > budget:
            live = [sec for sec in sections if len(sec[3]) > floor]
            if not live:
                break
            sec = min(live, key=lambda sec: (sec[2], -len(sec[3])))
            size -= len(sec[3].pop()) + 1
            if not sec[3]:
                size -= len(f"\n## {sec[0]} (1 of {sec[1]})") + 1
