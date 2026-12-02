"""The checks every idea gets (docs/ideas-spec.md §7). A failing idea is kept with its reasons, never dropped.
checks(...) returns {name: {"ok": bool, "reason": str}} for schema, evidence, objects, format, idle, original, policy;
distinct and family_cap are decided across a run's ideas after scoring (distinct(), family_cap()).
known_game_note() is a note for the card (plays like a famous game), never a failure."""
import re
from collections import Counter
from dataclasses import dataclass, field

from . import vocab
from .signals import CHART_SOURCES
from .text import chart_name, contains_phrase, cosine, grams, letters, norm, words

# what makes the game worth playing, said before anything else: the satisfying moment, and why a player comes back
FUN_FIELDS = {"fun": "the moment that feels good, in one sentence", "replay": "why a player starts a 10th run (what changes, what they chase)",
              "idle": "what happens if the player does nothing for the whole round (they lose, or the score stays near zero)",
              # why the game matters to the player: a role in the theme's world, a goal across sessions, and what is new
              "fantasy": "who the player is in the theme's world and what they make or do there (a perfumer mixing scents for customers)",
              "purpose": "the goal a player works toward across many sessions (a boutique to grow, a collection to complete)",
              "usp": "what this game does that its similar games don't, seen in the first minute"}
THEME_STOP = {"the", "and", "with", "for", "game", "games", "puzzle", "style", "theme", "world", "cute", "cozy", "cosy"}
MIN_FUN_WORDS = 6
STR_FIELDS = ("title", "pitch", "core_verb", "twist", "theme", "player_action", "run_ends", "mode", "look", "build_effort")
MODES = ("levels", "endless")
EFFORTS = ("low", "medium", "high")
ACTION_WORDS = re.compile(r"\b(one[- ]thumb|one[- ]finger|tap|taps|tapping|swipe|swipes|swiping|drag|drags|dragging|hold|holds)\b")
GAMBLING = ("casino", "slot machine", "slot machines", "bet", "bets", "betting", "loot box", "loot boxes", "lootbox", "gacha", "gambling",
            "poker", "jackpot", "lottery", "roulette")
FORBIDDEN_ROLES: set[str] = set()  # the catalogue's roles are all allowed today; a role named here would fail an idea
BACKGROUND = re.compile(r"^\s*(the\s+|a\s+)?(background|backdrop|wallpaper)\b")
BACKGROUND_WORDS = ("background", "backdrop", "wallpaper", "scenery", "sky")
PIECE_ROLES = ("play_piece", "reward", "power_up")
SURFACE_ROLES = ("surface",)
NEW_SIZES = {"piece": "256x256", "bar": "512x128", "banner": "1024x256", "poster": "768x512"}
NEW_SHAPES = ("round", "outline", "rect")
# a power-up whose look says what it does is no place for a brand, unless the object is itself a product
FUNCTIONAL = ("magnet", "shield", "bomb", "hammer", "rocket", "freeze", "timer", "clock", "hourglass", "key", "lock", "wand",
              "lightning", "dynamite", "heart", "hint", "shuffle", "undo", "bolt", "drill", "saw")
PRODUCT = ("can", "bottle", "drink", "soda", "juice", "snack", "chips", "bar", "box", "pack", "packet", "cup", "mug", "jar", "tube",
           "bag", "sneaker", "shoe", "phone", "headphones", "watch", "perfume", "lipstick", "cereal", "candy", "chocolate", "gum",
           "coffee", "tea", "burger", "pizza", "product")
_HEAD_SYNONYMS = {"token": "coin", "jewel": "gem", "diamond": "gem", "hat": "cap", "sweet": "candy", "shoe": "sneaker", "trainer": "sneaker",
                 "tin": "can", "soda": "can", "carton": "box", "package": "parcel", "mug": "cup", "medal": "coin", "billboard": "poster",
                 "flag": "banner", "sign": "sign_plate", "plate": "sign_plate"}
HEAD_SYNONYMS = {vocab.stem(k): v for k, v in _HEAD_SYNONYMS.items()}
_ST = lambda ws: {vocab.stem(w) for w in ws}  # noqa: E731
ORIGINAL_MAX = 0.55
DISTINCT_MAX = 0.7
FAMILY_CAP = 3
MIN_NAME_LETTERS = 4
MIN_QUOTE_WORDS = 3
# a word written in lower case in at least this many of a run's signals is an ordinary word ("arrows", "layers"), even
# when a game is named after it; a made-up name ("Wordle", "Meowdoku") is almost never written in lower case
PLAIN_MIN_SIGNALS = 3

# "If you do nothing" (idle): a game that scores or progresses while the player does nothing plays itself. Conservative,
# word level: the text fails when it names scoring or progress and no loss or negation at all (IDLE_SCORE/IDLE_FILL vs
# IDLE_STOP), or when one clause says the score goes on by itself ("you still score", "points add up on their own").
_W = lambda *ws: re.compile(r"\b(" + "|".join(ws) + r")\b")  # noqa: E731
IDLE_SCORE = _W(r"scor(e|es|ed|ing)", r"points?", r"wins?", "won", "winning", r"earn(s|ed|ing)?", r"progress(es|ed|ing)?",
                r"advanc(e|es|ed|ing)", r"complet(e|es|ed|ing)", r"clear(s|ed|ing)?", r"stars?", r"combos?", r"level(s)? up", r"gain(s|ed|ing)?")
IDLE_FILL = _W(r"fill(s|ed|ing)?", r"collect(s|ed|ing)?", r"grow(s|ing)?", r"climb(s|ing)?", r"add(s|ed)? up")
IDLE_STOP = _W("no", "not", "never", "nothing", "none", "nobody", "zero", "without", r"stay(s|ed)?", "stuck", r"stall(s|ed)?",
               r"wait(s|ed|ing)?", "frozen", "cannot", r"\w+n't", r"los(e|es|t|ing)", r"fail(s|ed|ing)?", "over", r"end(s|ed|ing)?",
               r"overflow(s|ed|ing)?", r"topple(s|d)?", r"collaps(e|es|ed)", r"crash(es|ed)?", r"run(s)? out", "out of", r"pil(e|es|ed) up",
               r"drop(s|ped)? to", r"di(e|es|ed)", "only")
IDLE_SELF = _W("by itself", "by themselves", "on its own", "on their own", r"automatic(ally)?", "auto", "still", "anyway", r"keep(s)?")


@dataclass
class Context:
    signals: dict[str, dict] = field(default_factory=dict)
    kinds: dict[str, dict] = field(default_factory=dict)  # key -> {name, role, universal}
    our_games: list[dict] = field(default_factory=list)
    mechanics: dict[str, dict] = field(default_factory=dict)
    chart_names: list[str] = field(default_factory=list)
    chart_texts: list[tuple[str, Counter]] = field(default_factory=list)  # (title, grams of its summary)
    game_texts: list[tuple[str, Counter]] = field(default_factory=list)
    plain_words: set[str] = field(default_factory=set)  # ordinary words of this run (see PLAIN_MIN_SIGNALS)

    @classmethod
    def make(cls, signals: list[dict], kinds: dict[str, dict], our_games: list[dict], mechanics: dict[str, dict] | None = None) -> "Context":
        by_id = {s["id"]: s for s in signals if isinstance(s, dict) and s.get("id")}
        charts = [s for s in by_id.values() if s.get("source") in CHART_SOURCES]
        names = []
        for s in charts:
            n = chart_name(s.get("title", ""))
            if letters(n) >= MIN_NAME_LETTERS:
                names.append(n)
        seen: Counter = Counter()
        for s in by_id.values():
            seen.update(set(re.findall(r"(?<![\w'])[a-z][a-z]+(?![\w'])", f"{s.get('title', '')} {s.get('text', '')}")))
        plain = {w for w, c in seen.items() if c >= PLAIN_MIN_SIGNALS}
        return cls(signals=by_id, kinds=kinds, our_games=our_games, mechanics=mechanics or {}, chart_names=list(dict.fromkeys(names)),
                   plain_words=plain,
                   chart_texts=[(s.get("title", ""), grams(s.get("text", ""))) for s in charts],
                   game_texts=[(g.get("title", g.get("id", "")), grams(g.get("description", ""))) for g in our_games])


def _ok(reason: str = "ok") -> dict:
    return {"ok": True, "reason": reason}


def _fail(reason: str) -> dict:
    return {"ok": False, "reason": reason}


def _s(v) -> str:
    return v if isinstance(v, str) else ""


def _list(v) -> list:
    return v if isinstance(v, list) else []


def idea_text(idea: dict) -> str:
    return " ".join(_s(idea.get(k)) for k in ("title", "pitch", "core_verb", "twist", "theme", "player_action", "run_ends", "look"))


def check_schema(idea: dict, own: bool = False) -> dict:
    errs = []
    for k in STR_FIELDS:
        if not isinstance(idea.get(k), str) or not idea[k].strip():
            errs.append(f"{k} must be text")
    if not own and (not isinstance(idea.get("mechanic_id"), str) or not idea["mechanic_id"].strip()):
        errs.append("mechanic_id must be text")
    for k, what in FUN_FIELDS.items():  # the game is designed around its fun first (researched ideas)
        v = idea.get(k)
        if v is None and own:
            continue
        if not isinstance(v, str) or len(re.findall(r"\w+", v)) < MIN_FUN_WORDS:
            errs.append(f"{k} must say {what} in at least {MIN_FUN_WORDS} words")
    if not own and isinstance(idea.get("theme"), str):
        # the theme is in the play, not painted on: what the player does or enjoys names a thing of the theme's world
        theme = {w for w in re.findall(r"[a-z]+", idea["theme"].lower()) if len(w) > 3 and w not in THEME_STOP}
        play = set(re.findall(r"[a-z]+", " ".join(_s(idea.get(k)) for k in ("player_action", "fun", "fantasy")).lower()))
        stems = lambda ws: {w[:5] for w in ws}  # noqa: E731  (perfume/perfumer, bottle/bottles)
        if theme and not stems(theme) & stems(play):
            errs.append(f"the theme ({idea['theme']}) must be in the play: player_action, fun or fantasy must name what the "
                        "player does or makes in that world, not only how it looks")
    ss = idea.get("session_seconds")
    if isinstance(ss, bool) or not isinstance(ss, (int, float)):
        errs.append("session_seconds must be a number")
    if not isinstance(idea.get("themes"), list) or not all(isinstance(t, str) for t in idea["themes"]):
        errs.append("themes must be a list of words")
    objs = idea.get("ad_objects")
    if not isinstance(objs, list) or not all(isinstance(o, dict) and (isinstance(o.get("asset_kind"), str) or
                                                                     (o.get("new") is True and isinstance(o.get("name"), str))) for o in objs):
        errs.append("ad_objects must be a list of {asset_kind, role_in_play, why_brandable} (or {new: true, name, ...})")
    if idea.get("new_objects") is not None and (not isinstance(idea["new_objects"], list) or
                                                not all(isinstance(o, dict) and isinstance(o.get("name"), str) for o in idea["new_objects"])):
        errs.append("new_objects must be a list of {name, key, size, shape, role, universal, why_brandable}")
    for key, need in (("why_now", ("signal_id", "quote")), ("similar_games", ("signal_id",))):
        v = idea.get(key)
        if v is None and own:
            continue
        if not isinstance(v, list) or not all(isinstance(x, dict) and all(isinstance(x.get(n), str) for n in need) for x in v):
            errs.append(f"{key} must be a list of {{{', '.join(need)}}}")
    sc = idea.get("self_scores")
    if not isinstance(sc, dict):
        errs.append("self_scores must be {hook, feel, depth}")
    else:
        for k in ("hook", "feel", "depth"):
            v = sc.get(k)
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not 1 <= v <= 5:
                errs.append(f"self_scores.{k} must be 1-5")
    if isinstance(idea.get("mode"), str) and idea["mode"] not in MODES:
        errs.append("mode must be levels or endless")
    if isinstance(idea.get("build_effort"), str) and idea["build_effort"] not in EFFORTS:
        errs.append("build_effort must be low, medium or high")
    return _fail("; ".join(errs)) if errs else _ok("all fields present")


# ---------- new objects (proposed by an idea; they join the catalogue only when the game is built) ----------
def _heads(name: str) -> set[str]:
    """The head noun of each alternative in a name ("Cup / mug" -> {cup, mug}, "Drink can" -> {can})."""
    out = set()
    for alt in re.split(r"[/,]| or ", name or ""):
        ws = [vocab.stem(w) for w in re.findall(r"[a-z0-9]+", norm(alt).replace("_", " "))]
        if ws:
            out.add(HEAD_SYNONYMS.get(ws[-1], ws[-1]))
    return out


def raw_new_objects(idea: dict) -> list[dict]:
    """new_objects entries plus ad_objects entries marked new: true, in one shape."""
    out = []
    for o in _list(idea.get("new_objects")) + [o for o in _list(idea.get("ad_objects")) if isinstance(o, dict) and o.get("new") is True]:
        if not isinstance(o, dict):
            continue
        out.append({"name": _s(o.get("name")).strip(), "key": _s(o.get("key") or o.get("asset_kind")).strip(),
                    "size": _s(o.get("size") or o.get("size_class")).strip().lower(), "shape": _s(o.get("shape")).strip().lower(),
                    "role": _s(o.get("role")).strip().lower(), "universal": o.get("universal"),
                    "role_in_play": _s(o.get("role_in_play")), "why_brandable": _s(o.get("why_brandable")), "new": True})
    return out


def check_new_object(o: dict, kinds: dict[str, dict]) -> str | None:
    """None when the proposed object is valid, else why not."""
    name = o["name"] or o["key"]
    if not name:
        return "a new object needs a name"
    if not o["key"] or not re.fullmatch(r"[a-z][a-z0-9_]{1,40}", o["key"]):
        return f"new object {name!r} needs a key (lower case, underscores)"
    if o["size"] not in NEW_SIZES and o["size"] not in NEW_SIZES.values():
        return f"new object {name!r}: size must be piece 256x256, bar 512x128, banner 1024x256 or poster 768x512"
    if o["shape"] not in NEW_SHAPES:
        return f"new object {name!r}: shape must be round, outline or rect"
    if not o["role"]:
        return f"new object {name!r} needs a role"
    if not isinstance(o["universal"], bool):
        return f"new object {name!r}: universal must be true or false"
    if not o["why_brandable"].strip():
        return f"new object {name!r} needs why_brandable"
    ws = {vocab.stem(w) for w in re.findall(r"[a-z0-9]+", norm(f"{name} {o['key']} {o['role']}").replace("_", " "))}
    if ws & _ST(BACKGROUND_WORDS) or BACKGROUND.search(norm(o["role_in_play"])):
        return f"new object {name!r} is a background"
    name_ws = {vocab.stem(w) for w in re.findall(r"[a-z0-9]+", norm(f"{name} {o['key']}").replace("_", " "))}
    if name_ws & _ST(FUNCTIONAL) and not name_ws & _ST(PRODUCT):
        return f"new object {name!r} is a functional item whose look says what it does (not brandable unless it is a product)"
    if o["key"] in kinds:
        return f"new object {name!r} already exists: use the existing key {o['key']!r}"
    mine = _heads(name) | _heads(o["key"])
    for k, kd in kinds.items():
        if mine & (_heads(kd.get("name", "")) | _heads(k) | {k}):
            return f"new object {name!r} duplicates the catalogue's {kd.get('name', k)}: use the existing key {k!r}"
    return None


def new_objects(idea: dict, kinds: dict[str, dict]) -> tuple[list[dict], list[str]]:
    valid, errs = [], []
    seen = set()
    for o in raw_new_objects(idea):
        why = check_new_object(o, kinds)
        if why:
            errs.append(why)
        elif o["key"] not in seen:
            seen.add(o["key"])
            valid.append(o)
    return valid, errs


def is_piece_role(role: str) -> bool:
    r = (role or "").lower().replace(" ", "_")
    return r in PIECE_ROLES or "piece" in r


def check_objects(idea: dict, ctx: Context) -> dict:
    objs = [o for o in _list(idea.get("ad_objects")) if isinstance(o, dict) and o.get("new") is not True]
    errs, universal, pieces, keys = [], 0, 0, []
    for o in objs:
        k = ctx.kinds.get(_s(o.get("asset_kind")))
        if k is None:
            errs.append(f"{o.get('asset_kind')!r} is not in the catalogue (propose it in new_objects if it is a new kind)")
            continue
        if "background" in o["asset_kind"] or "background" in norm(k.get("name")):
            errs.append(f"{o['asset_kind']} is a background")
        if k.get("role") in FORBIDDEN_ROLES:
            errs.append(f"{o['asset_kind']} has a role the rules forbid ({k['role']})")
        if BACKGROUND.search(norm(o.get("role_in_play"))):
            errs.append(f"{o['asset_kind']} is used as the background")
        if o["asset_kind"] in keys:
            continue
        keys.append(o["asset_kind"])
        universal += bool(k.get("universal"))
        pieces += k.get("role") in PIECE_ROLES
    valid_new, new_errs = new_objects(idea, ctx.kinds)
    errs += new_errs
    for o in valid_new:
        universal += bool(o["universal"])
        pieces += is_piece_role(o["role"])
    n = len(keys) + len(valid_new)
    if n < 4:
        errs.append(f"needs at least 4 ad objects, has {n}")
    if not pieces:
        errs.append("needs at least 1 object you play with (a play piece, reward or power-up), not only surfaces like banners and posters")
    if not universal:
        errs.append("needs at least 1 universal asset type (every brand can supply it)")
    extra = f", {len(valid_new)} new" if valid_new else ""
    return _fail("; ".join(errs)) if errs else _ok(f"{n} objects ({pieces} you play with, {universal} universal{extra})")


def check_idle(idea: dict, own: bool = False) -> dict:
    """The "if you do nothing" line must not say the player still scores or progresses while idle."""
    text = norm(_s(idea.get("idle")))
    if not text.strip():
        return _ok("own idea: not written") if own else _fail("say what happens if the player does nothing (idle)")
    claims = [c for c in re.split(r"[,;:.!?]|\b(?:and|but|while|so|then|until)\b", text) if c and c.strip()]
    for c in claims:
        if IDLE_SELF.search(c) and IDLE_SCORE.search(c) and not IDLE_STOP.search(c):
            return _fail(f"the game plays itself: doing nothing still scores or progresses ({c.strip()!r}); idle must lose or stay near zero")
    if (IDLE_SCORE.search(text) or IDLE_FILL.search(text)) and not IDLE_STOP.search(text):
        return _fail("the game plays itself: the idle line says it scores or progresses with nobody playing, and nothing is lost")
    return _ok("doing nothing does not score")


def check_format(idea: dict) -> dict:
    errs = []
    ss = idea.get("session_seconds")
    if isinstance(ss, bool) or not isinstance(ss, (int, float)) or not 30 <= ss <= 120:
        errs.append(f"session_seconds must be 30-120, is {ss}")
    if not ACTION_WORDS.search(norm(idea.get("player_action"))):
        errs.append("player_action must be one thumb: tap, swipe or drag")
    if idea.get("mode") not in MODES:
        errs.append("mode must be levels or endless")
    return _fail("; ".join(errs)) if errs else _ok(f"{idea['mode']}, {ss:g} s, one thumb")


# ---------- evidence ----------
def idea_terms(idea: dict, ctx: Context) -> set[str]:
    """What an idea is about, as meaning terms: its core verb and mechanic action, player action, theme and ad objects."""
    m = ctx.mechanics.get(_s(idea.get("mechanic_id"))) or {}
    objs = []
    for o in _list(idea.get("ad_objects")) + _list(idea.get("new_objects")):
        if isinstance(o, dict):
            k = _s(o.get("asset_kind") or o.get("key"))
            objs += [k.replace("_", " "), _s((ctx.kinds.get(k) or {}).get("name")), _s(o.get("name"))]
    text = " ".join([_s(idea.get("core_verb")).replace("-", " "), _s(m.get("verb")).replace("-", " "), _s(m.get("summary")),
                     _s(idea.get("player_action")), _s(idea.get("theme")), " ".join(t for t in _list(idea.get("themes")) if isinstance(t, str))]
                    + objs)
    return vocab.meaning(text)


def check_evidence(idea: dict, ctx: Context) -> dict:
    items = [w for w in _list(idea.get("why_now")) if isinstance(w, dict)]
    if len(items) < 2:
        return _fail(f"needs at least 2 why_now signals, has {len(items)}")
    terms = idea_terms(idea, ctx)
    urls, errs = set(), []
    for w in items:
        s = ctx.signals.get(_s(w.get("signal_id")))
        if s is None:
            errs.append(f"signal {w.get('signal_id')!r} is not in this run")
            continue
        q = norm(w.get("quote"))
        if q and len(q.split()) < MIN_QUOTE_WORDS:
            errs.append(f"quote {_s(w.get('quote'))[:60]!r} is too short: quote at least {MIN_QUOTE_WORDS} words that say something")
            continue
        if not q or q not in norm(f"{s.get('title', '')} {s.get('text', '')}"):
            errs.append(f"quote {_s(w.get('quote'))[:60]!r} is not in signal {s['id']}")
            continue
        if not vocab.meaning(q) & terms:
            errs.append(f"quote {_s(w.get('quote'))[:60]!r} says nothing about this idea: quote words about its action, theme or objects")
            continue
        urls.add(s.get("url") or s["id"])
    if errs:
        return _fail("; ".join(errs))
    if len(urls) < 2:
        return _fail("the why_now signals all come from one page; need 2 different sources")
    return _ok(f"{len(items)} signals from {len(urls)} pages")


def _uses_name(title: str, pitch: str, name: str, plain: set[str] | frozenset = frozenset()) -> bool:
    """Whether an idea uses a chart game's name as a NAME, not just ordinary words in it: the whole name, all its
    words in order (so "漢字でGO" never matches "let go", "LINE ディズニー ツムツム" never matches "line").
    - A one-word name counts only in the idea's title, and never when it is an ordinary word ("Arrows", "Layers":
      plain words of the run, see PLAIN_MIN_SIGNALS); a made-up one ("Wordle") still counts.
    - A name made only of ordinary words ("Rotate Rings") describes an action: it counts only as the idea's title.
    - Any other name counts in the title or the pitch."""
    tok = lambda t: re.findall(r"\w+", norm(t))  # noqa: E731  (unicode words: keeps non-Latin parts of a name)
    words_ = tok(name)
    if not words_:
        return False
    all_plain = all(w in plain for w in words_)
    if len(words_) == 1:
        return not all_plain and f" {words_[0]} " in f" {' '.join(tok(title))} "
    if all_plain:
        return tok(title) == words_
    return f" {' '.join(words_)} " in f" {' '.join(tok(f'{title} {pitch}'))} "


def check_original(idea: dict, ctx: Context) -> dict:
    for n in ctx.chart_names:
        if _uses_name(_s(idea.get("title")), _s(idea.get("pitch")), n, ctx.plain_words):
            return _fail(f"title or pitch uses a chart game's name: {n}")
    g = grams(idea_text(idea))
    worst, what = 0.0, ""
    for title, tg in ctx.chart_texts:
        c = cosine(g, tg)
        if c > worst:
            worst, what = c, title
    for title, tg in ctx.game_texts:
        c = cosine(g, tg)
        if c > worst:
            worst, what = c, f"our game {title}"
    if worst >= ORIGINAL_MAX:
        return _fail(f"too close to {what} (similarity {worst:.2f})")
    return _ok(f"closest: {what or 'nothing'} ({worst:.2f})")


def _has_word(text: str, w: str) -> bool:
    return contains_phrase(text, w)


def check_policy(idea: dict) -> dict:
    text = " ".join([idea_text(idea), " ".join(t for t in _list(idea.get("themes")) if isinstance(t, str))] +
                    [f"{_s(o.get('name'))} {_s(o.get('role_in_play'))} {_s(o.get('why_brandable'))}"
                     for o in _list(idea.get("ad_objects")) + _list(idea.get("new_objects")) if isinstance(o, dict)])
    bad = [w for w in GAMBLING if _has_word(text, w)]
    kids = [w for w in vocab.CHILD_THEMES if _has_word(text, w)]
    gore = [w for w in vocab.VIOLENCE if _has_word(text, w)]
    errs = []
    if bad:
        errs.append(f"gambling words: {', '.join(bad)}")
    if kids:
        errs.append(f"aimed at children: {', '.join(kids)}")
    if gore:
        errs.append(f"graphic violence: {', '.join(gore)}")
    return _fail("; ".join(errs)) if errs else _ok("no gambling, not aimed at children, no graphic violence")


def checks(idea: dict, ctx: Context, *, own: bool = False) -> dict:
    if not isinstance(idea, dict):
        return {n: _fail("not an idea object") for n in ("schema", "evidence", "objects", "format", "idle", "original", "distinct", "family_cap", "policy")}
    out = {"schema": check_schema(idea, own=own)}
    if own and not _list(idea.get("why_now")):
        out["evidence"] = _ok("own idea: evidence not required")
    elif own:
        r = check_evidence(idea, ctx)
        out["evidence"] = r if r["ok"] else _ok(f"own idea: evidence not required ({r['reason']})")
    else:
        out["evidence"] = check_evidence(idea, ctx)
    out["objects"] = check_objects(idea, ctx)
    out["format"] = check_format(idea)
    out["idle"] = check_idle(idea, own=own)
    out["original"] = check_original(idea, ctx)
    out["distinct"] = _ok("not compared yet")
    out["family_cap"] = _ok("not compared yet")
    out["policy"] = check_policy(idea)
    return out


def distinct(ideas: list[dict], scores: list[float], max_sim: float = DISTINCT_MAX) -> list[dict]:
    """For each idea, {ok, reason}: an idea at similarity >= 0.7 to a higher-scored one fails (the higher one is kept)."""
    gs = [grams(idea_text(i)) if isinstance(i, dict) else grams("") for i in ideas]
    order = sorted(range(len(ideas)), key=lambda i: -scores[i])
    out = [_ok("unlike the others") for _ in ideas]
    for pos, i in enumerate(order):
        best, near = 0.0, None
        for j in order[:pos]:
            c = cosine(gs[i], gs[j])
            if c > best:
                best, near = c, j
        if near is not None and best >= max_sim:
            out[i] = _fail(f"too like {ideas[near].get('title', 'another idea')!r} (similarity {best:.2f}), which scored higher")
        elif near is not None:
            out[i] = _ok(f"closest: {ideas[near].get('title', '')!r} ({best:.2f})")
    return out


def family_cap(families: list[str], scores: list[float], eligible: list[bool], cap: int = FAMILY_CAP) -> list[dict]:
    """At most `cap` ideas per mechanic family: the best-scored eligible ones (passing every other check) are kept,
    the rest fail. An idea that already failed another check takes no place."""
    out = [_ok("not counted: it fails another check") if not e else None for e in eligible]
    by: dict[str, list[int]] = {}
    for i in sorted(range(len(families)), key=lambda i: -scores[i]):
        if eligible[i]:
            by.setdefault(families[i], []).append(i)
    for fam, idx in by.items():
        for n, i in enumerate(idx, 1):
            out[i] = _ok(f"#{n} of {len(idx)} in its family ({fam})") if n <= cap else \
                _fail(f"too many ideas of the same kind: {len(idx)} in the family {fam!r}; only the best {cap} are kept")
    return [o or _ok("ok") for o in out]


# ---------- known games: a note, never a failure ----------
def known_game(idea: dict) -> dict | None:
    """The famous casual game this idea plays most like ({name, cosine, keys}), or None."""
    text = f"{_s(idea.get('pitch'))} {_s(idea.get('player_action'))} {_s(idea.get('core_verb'))}"
    g = grams(text)
    mine = vocab.stems(text)
    best = None
    for k in vocab.KNOWN_GAMES:
        c = cosine(g, grams(k["plays"]))
        hits = sorted({vocab.stem(w) for w in k["keys"]} & mine)
        if c >= vocab.KNOWN_MIN_COSINE or len(hits) >= vocab.KNOWN_MIN_KEYS:
            rank = c + 0.15 * len(hits)
            if best is None or rank > best["rank"]:
                best = {"name": k["name"], "cosine": round(c, 2), "keys": hits, "rank": rank}
    return best


def known_game_note(idea: dict) -> str | None:
    k = known_game(idea) if isinstance(idea, dict) else None
    if not k:
        return None
    twist = _s(idea.get("twist")).strip() or "none given"
    return f"Plays like {k['name']}; twist: {twist}"


def theme_only_twist(idea: dict) -> bool:
    """A twist that only changes the theme or skin (no new rule or action)."""
    tw = vocab.stems(idea.get("twist"))
    if not tw or tw & _ST(("theme", "themed", "skin", "reskin", "setting")):
        return True
    look = vocab.stems(" ".join([_s(idea.get("theme")), _s(idea.get("look")), _s(idea.get("title")),
                                 " ".join(t for t in _list(idea.get("themes")) if isinstance(t, str))]))
    return len(tw - look) <= 1 and not vocab.actions_in(idea.get("twist"))
