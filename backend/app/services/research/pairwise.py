"""Hook, feel and depth by pairwise comparison (docs/ideas-spec.md §8). An agent scoring its own ideas 1-5 gives
almost everything a 4; asked "which of these two hooks a player faster?" it has to choose. `research.py pairs`
writes pairs.json (each passing idea in about 6 pairs, balanced, shuffled with the run id as the seed, so a rerun
gives the same pairs); the agent writes judgements.json; finish turns the wins into a strength per criterion
(Bradley-Terry with one virtual win and one virtual loss against an average idea, so 1 lucky win is not a perfect
score) and scales it to the criterion's points."""
import random

CRITERIA = ("hook", "feel", "depth")
PER_IDEA = 6


def make_pairs(indexes: list[int], seed: str, per_idea: int = PER_IDEA) -> list[tuple[int, int]]:
    """Balanced pairs: shuffle, then pair each idea with the next per_idea/2 ideas around the circle, so every idea
    meets exactly per_idea others (all pairs when there are fewer ideas than that). Sides are shuffled too."""
    rnd = random.Random(seed)
    order = list(indexes)
    rnd.shuffle(order)
    n = len(order)
    if n < 2:
        return []
    out: set[tuple[int, int]] = set()
    if n <= per_idea + 1:
        for i in range(n):
            for j in range(i + 1, n):
                out.add((order[i], order[j]))
    else:
        for i in range(n):
            for k in range(1, per_idea // 2 + 1):
                a, b = order[i], order[(i + k) % n]
                out.add((min(a, b), max(a, b)))
    pairs = sorted(out)
    rnd.shuffle(pairs)
    return [(a, b) if rnd.random() < 0.5 else (b, a) for a, b in pairs]


def strengths(games: list[tuple[int, int]], iters: int = 200) -> dict[int, float]:
    """Bradley-Terry strengths from (winner, loser) games, each idea also given 1 win and 1 loss against a virtual
    average idea (strength 1). Returned as the chance to beat that average idea, 0..1."""
    ids = sorted({i for g in games for i in g})
    p = {i: 1.0 for i in ids}
    wins = {i: 1.0 for i in ids}  # the virtual win
    for w, _ in games:
        wins[w] += 1
    for _ in range(iters):
        new = {}
        for i in ids:
            denom = 2.0 / (p[i] + 1.0)  # the two virtual games
            for w, l in games:
                if i in (w, l):
                    other = l if i == w else w
                    denom += 1.0 / (p[i] + p[other])
            new[i] = wins[i] / denom
        p = new
    return {i: p[i] / (p[i] + 1.0) for i in ids}


def judge(pairs: list[dict], judgements: list) -> tuple[dict[str, dict[int, dict]], int]:
    """{criterion: {idea index: {"strength", "wins", "games"}}} and how many judgement entries were unusable.
    pairs: [{"id", "a", "b"}] (idea indexes); judgements: [{"pair", "hook": "a"|"b", "feel", "depth", "why"}]."""
    by_id = {p["id"]: p for p in pairs if isinstance(p, dict) and "id" in p}
    games: dict[str, list[tuple[int, int]]] = {c: [] for c in CRITERIA}
    bad = 0
    seen = set()
    for j in judgements if isinstance(judgements, list) else []:
        p = by_id.get(j.get("pair")) if isinstance(j, dict) else None
        if p is None or p["id"] in seen:
            bad += 1
            continue
        seen.add(p["id"])
        ok = False
        for c in CRITERIA:
            v = str(j.get(c) or "").strip().lower()
            if v in ("a", "b"):
                w, l = (p["a"], p["b"]) if v == "a" else (p["b"], p["a"])
                games[c].append((w, l))
                ok = True
        bad += not ok
    out: dict[str, dict[int, dict]] = {}
    for c in CRITERIA:
        st = strengths(games[c])
        out[c] = {}
        for i, s in st.items():
            out[c][i] = {"strength": s, "wins": sum(1 for w, _ in games[c] if w == i), "games": sum(1 for g in games[c] if i in g)}
    return out, bad
