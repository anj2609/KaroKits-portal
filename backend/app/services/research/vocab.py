"""The small vocabularies the research code judges meaning with (docs/ideas-spec.md §2, §5, §7): mechanic actions and
their synonyms (so "organize" backs a sort mechanic and "parking" a jam one), genres, gambling words, child-targeting
and violent themes, and famous casual games described by how they play. Pure Python; a crude stemmer is enough here
because every match is between short store texts and the agent's own words."""
import re

from .text import cosine, grams, norm, words

# canonical action -> words a store text uses for it. "tap" is deliberately in no group: almost every casual game
# says "tap to ...", so it would make every mechanic match every game.
ACTIONS: dict[str, tuple[str, ...]] = {
    "sort": ("sort", "organize", "organise", "arrange", "tidy", "declutter", "categorize"),
    "merge": ("merge", "combine", "fuse", "2048"),
    "jam": ("jam", "traffic", "parking", "park", "bus", "car", "vehicle", "unblock", "unjam"),
    "arrow": ("arrow", "slide out", "tap away"),
    "pour": ("pour", "sand", "fill", "liquid", "water"),
    "shoot": ("shoot", "shooter", "aim", "bubble", "blast", "blaster", "cannon", "archery"),
    "word": ("word", "letter", "spell", "crossword", "anagram", "vocabulary"),
    "stack": ("stack", "balance", "fit", "tower", "pile"),
    "run": ("run", "runner", "dodge", "dash"),
    "idle": ("idle", "upgrade", "clicker", "tycoon", "incremental"),
    "match": ("match", "swap", "match 3", "match-3", "crush", "triple", "tile", "mahjong"),
    "slice": ("slice", "cut", "chop", "slash"),
    "draw": ("draw", "line", "connect", "link", "path", "trace"),
    "pop": ("pop", "burst"),
    "jump": ("jump", "hop", "bounce", "leap"),
    "screw": ("screw", "unscrew", "bolt", "nut", "pin"),
    "hole": ("hole", "swallow", "absorb"),
    "untangle": ("untangle", "tangle", "knot", "rope", "yarn", "wool"),
    "drive": ("drive", "race", "drift"),
    "serve": ("serve", "cook", "chef", "restaurant", "order"),
    "breaker": ("brick", "breaker", "breakout", "paddle"),
}
GENRES = ("puzzle", "casual", "hypercasual", "hyper casual", "hybridcasual", "hybrid casual", "arcade", "match-3", "mobile game",
          "mobile games", "word game", "brain game", "logic", "solitaire", "sudoku")


def stem(w: str) -> str:
    """sorting/sorted/sorts -> sort, popping -> pop, berries -> berry, organize/organized -> organiz. Crude on purpose:
    both sides of every comparison go through it, so only consistency matters."""
    w = w.lower().strip("'")
    if w.endswith("'s"):
        w = w[:-2]
    for suf in ("ing", "ed"):
        if w.endswith(suf) and len(w) - len(suf) >= 3:
            w = w[: -len(suf)]
            if len(w) > 3 and w[-1] == w[-2] and w[-1] not in "lsz":
                w = w[:-1]  # popp -> pop, stopp -> stop
            return w
    if w.endswith("ies") and len(w) > 4:
        return w[:-3] + "y"
    if w.endswith(("ses", "xes", "zes", "ches", "shes")) and len(w) > 4:
        w = w[:-2]
    elif w.endswith("s") and not w.endswith("ss") and len(w) > 3:
        w = w[:-1]
    if w.endswith("e") and len(w) >= 4:
        w = w[:-1]  # organize -> organiz (= organized), slice -> slic (= sliced)
    return w


def stems(s: object) -> set[str]:
    return {stem(w) for w in words(s)}


_SINGLE: dict[str, str] = {}
_PHRASES: list[tuple[str, str]] = []
for _g, _ws in ACTIONS.items():
    for _w in _ws:
        if " " in _w or "-" in _w:
            _PHRASES.append((" " + " ".join(re.findall(r"[a-z0-9]+", _w)) + " ", _g))
        else:
            _SINGLE.setdefault(stem(_w), _g)


def _flat(s: object) -> str:
    return " " + " ".join(re.findall(r"[a-z0-9]+", norm(s))) + " "


def actions_in(s: object) -> set[str]:
    """The canonical actions a text mentions."""
    found = {_SINGLE[st] for st in stems(s) if st in _SINGLE}
    flat = _flat(s)
    found.update(g for p, g in _PHRASES if p in flat)
    return found


def mentions_genre(s: object) -> bool:
    flat = _flat(s)
    return any(f" {' '.join(re.findall(r'[a-z0-9]+', g))} " in flat for g in GENRES)


def mechanic_terms(m: dict) -> tuple[set[str], set[str]]:
    """(actions, raw verb words) a signal must mention one of to back this mechanic. The verb's actions with their
    synonyms ("clear-jam" -> jam: traffic, parking, bus...); only when the verb names no known action, its own words
    and the summary's actions (a summary also says "matching", "clear"... about anything, so it is the fallback)."""
    verb = str(m.get("verb") or "").replace("-", " ").replace("_", " ")
    acts = actions_in(verb)
    if acts:
        return acts, set()
    return actions_in(m.get("summary") or ""), stems(verb)


def matches_mechanic(m: dict, text: str) -> bool:
    acts, raw = mechanic_terms(m)
    return bool((acts & actions_in(text)) or (raw & stems(text)))


def fit(m: dict, text: str) -> float:
    """How well a signal fits a mechanic: shared verb actions count most, then summary actions, then word overlap."""
    verb = str(m.get("verb") or "").replace("-", " ").replace("_", " ")
    t_acts = actions_in(text)
    return (2 * len(actions_in(verb) & t_acts) + len(actions_in(m.get("summary") or "") & t_acts) + len(stems(verb) & stems(text))
            + cosine(grams(f"{verb} {m.get('summary') or ''}"), grams(text)))


def meaning(s: object) -> set[str]:
    """A text's meaningful words for "do these two texts talk about the same thing": stems plus canonical actions."""
    return stems(s) | {f"@{a}" for a in actions_in(s)}


# ---------- gambling (signals are dropped; ideas fail policy) ----------
_GAMBLING_STRONG = re.compile(r"\b(casino|casinos|poker|bingo|teen ?patti|rummy|pachinko|jackpots?|vegas|betting|lottery|lotto|"
                              r"slot machines?|real money)\b|パチ|スマスロ|スロット|スロ(?![ーウ])|\b777", re.I)
_SLOTS = re.compile(r"\bslots?\b", re.I)
_SLOT_GAME = re.compile(r"\b(free slots|slots? games?|slots? casino|spin (the )?slots?|slots? spins?|slots? jackpot)\b", re.I)
GAMBLING_CATEGORIES = ("casino", "game_casino")


def is_gambling(title: str, text: str = "", category: str = "") -> bool:
    """A casino-style game: a gambling word in its title, a gambling category, or gambling context in its text.
    "Slot" alone is not enough ("Sort Slot", "Slot Jam" are puzzles): it needs a gambling word or "slots game" context."""
    if str(category or "").strip().lower() in GAMBLING_CATEGORIES:
        return True
    t = f"{title or ''}"
    if _GAMBLING_STRONG.search(t) or _SLOT_GAME.search(t):
        return True
    body = f"{title or ''} {text or ''}"
    strong = {m.group(0).lower() for m in _GAMBLING_STRONG.finditer(body)}
    if _SLOT_GAME.search(body):
        return True
    if _SLOTS.search(t) and strong:
        return True
    return len(strong) >= 2 or bool(strong & {"casino", "casinos", "slot machine", "slot machines", "real money", "pachinko"})


# ---------- policy ----------
CHILD_THEMES = ("baby", "babies", "nursery", "toddler", "toddlers", "kids", "kid", "preschool", "preschooler", "preschoolers",
                "school kids", "schoolkids", "kindergarten", "children", "child")
VIOLENCE = ("kill", "kills", "killing", "blood", "bloody", "gore", "gory", "smash a village", "smash the village", "war crime",
            "war crimes", "murder", "massacre", "behead", "torture", "slaughter", "dismember")


# ---------- famous casual games, described by how they play (a note on the card, never a failure) ----------
KNOWN_GAMES: list[dict] = [
    {"name": "Suika (Watermelon Game)", "plays": "drop fruits into a jar; two of the same fruit touch and merge into a bigger fruit; "
                                                "the run ends when the jar overflows", "keys": ("drop", "fruit", "merge", "jar")},
    {"name": "2048", "plays": "swipe to slide numbered tiles on a grid; equal tiles merge and double", "keys": ("swipe", "slide", "tile", "merge", "number")},
    {"name": "Flappy Bird", "plays": "tap to flap and keep a bird in the air through gaps between pipes", "keys": ("flap", "bird", "pipe", "gap")},
    {"name": "Tetris", "plays": "falling blocks of four squares; rotate and place them to complete and clear full lines",
     "keys": ("falling", "block", "rotate", "line", "clear")},
    {"name": "Candy Crush", "plays": "swap neighbouring candies to match three or more of a colour and clear them",
     "keys": ("swap", "match", "candy", "three")},
    {"name": "Fruit Ninja", "plays": "swipe to slice fruit thrown into the air and avoid the bombs", "keys": ("swipe", "slice", "fruit", "bomb")},
    {"name": "Subway Surfers", "plays": "endless runner: swipe to switch lanes, jump and roll to dodge trains and obstacles",
     "keys": ("runner", "lane", "dodge", "jump", "swipe")},
    {"name": "Angry Birds", "plays": "pull back a slingshot and launch birds to knock down towers", "keys": ("slingshot", "launch", "tower", "knock")},
    {"name": "Helix Jump", "plays": "a ball bounces down a spiral tower; rotate the tower so it falls through the gaps",
     "keys": ("ball", "bounce", "tower", "rotate", "gap", "spiral")},
    {"name": "Stack", "plays": "tap to drop a sliding block onto the tower; the overhang is cut off and the tower narrows",
     "keys": ("stack", "block", "tower", "drop", "slide")},
    {"name": "Wordle", "plays": "guess a five letter word in six tries; letters turn green or yellow", "keys": ("guess", "word", "letter", "five")},
    {"name": "Threes", "plays": "swipe numbered cards on a small grid so ones and twos add to three and threes double",
     "keys": ("swipe", "number", "card", "three", "add")},
    {"name": "Bubble Shooter", "plays": "aim and shoot coloured bubbles at a cluster; three of a colour pop", "keys": ("aim", "shoot", "bubble", "pop")},
    {"name": "Zuma", "plays": "shoot coloured balls into a rolling chain to match three before it reaches the end",
     "keys": ("shoot", "ball", "chain", "match", "roll")},
]
KNOWN_MIN_COSINE = 0.25
KNOWN_MIN_KEYS = 3


_META_PART = re.compile(r"^(App Store|Google Play|Games|Spiele|Jogos|ゲーム|Casual|Puzzle|Word|Casino|young, released|released |"
                        r"established, released|release date not known|#\d+ |in \d+ charts|also in \d+ charts|[\d,]+\+? installs|[\d,]+ ratings|"
                        r"by |[\d,]+ views|published )", re.I)


def game_words(s: dict) -> str:
    """A signal's title and its own description, without the facts code put in front of it ("released 2026-...",
    "#3 Puzzle US", "in 4 charts"): those say nothing about how the game plays and would match "release" or "chart"."""
    parts = [p for p in str(s.get("text") or "").split(" · ") if not _META_PART.match(p.strip())]
    return f"{s.get('title', '')} {' · '.join(parts)}"
