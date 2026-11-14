"""Text helpers for the checks and the score: normalising, and cosine similarity of word 1-2-gram counts after
stop-words (docs/ideas-spec.md §7). Pure Python."""
import html
import math
import re
from collections import Counter

STOP = set("""a an and are as at be been being but by can do does for from game games get got has have he her his how i if in
into is it its just me more most my no not of on one or our out over play player players plays so some such than that the
their them then there these they this those to too up us very was we were what when where which while who will with you
your yours all any each every also only own new now get""".split())
_WORD = re.compile(r"[a-z0-9]+(?:'[a-z]+)?")
_TAG = re.compile(r"<[^>]+>")


def clean(s: object, limit: int | None = None) -> str:
    """Plain text: tags removed, entities decoded, whitespace collapsed, cut to limit characters."""
    s = html.unescape(_TAG.sub(" ", str(s or "")))
    s = " ".join(s.split())
    if limit and len(s) > limit:
        s = s[: limit - 1].rstrip() + "…"
    return s


def norm(s: object) -> str:
    """For quote matching: lower case, curly quotes made straight, spaces collapsed."""
    s = str(s or "").lower().replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    s = s.replace("—", "-").replace("–", "-").replace("…", "...")
    s = s.replace("|", "/")  # brief.md shows "|" as "/" (it separates columns there)
    return " ".join(s.split())


def words(s: object) -> list[str]:
    return [w for w in _WORD.findall(norm(s)) if w not in STOP and len(w) > 1]


def grams(s: object) -> Counter:
    ws = words(s)
    c = Counter(ws)
    c.update(f"{a} {b}" for a, b in zip(ws, ws[1:]))
    return c


def cosine(a: Counter | str, b: Counter | str) -> float:
    a = a if isinstance(a, Counter) else grams(a)
    b = b if isinstance(b, Counter) else grams(b)
    if not a or not b:
        return 0.0
    if len(a) > len(b):
        a, b = b, a
    dot = sum(v * b.get(k, 0) for k, v in a.items())
    if not dot:
        return 0.0
    return dot / (math.sqrt(sum(v * v for v in a.values())) * math.sqrt(sum(v * v for v in b.values())))


def letters(s: str) -> int:
    return sum(ch.isalpha() for ch in s)


def contains_phrase(haystack: str, phrase: str) -> bool:
    """Whole-word containment, both sides normalised and reduced to words."""
    h = " " + " ".join(_WORD.findall(norm(haystack))) + " "
    p = " ".join(_WORD.findall(norm(phrase)))
    return bool(p) and f" {p} " in h


def chart_name(title: str) -> str:
    """A store title's name part: "Magic Sort! - Water Puzzle" -> "Magic Sort"."""
    n = re.split(r"\s[-–—:|]\s|[:|(\[]|\s[-–—]\s?", title or "", maxsplit=1)[0]
    return re.sub(r"[^\w\s']", " ", n).strip()


def name_key(title: str) -> str:
    """One game's key across stores and countries: its name part, lower case, words only."""
    return " ".join(re.findall(r"\w+", chart_name(title).lower()))
