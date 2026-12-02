"""The improvement round (docs/ideas-spec.md §6c): after the first `finish`, the top ideas that score under GOAL are
revised by the agent to win back the points they lost, then judged and scored with everything else, the same way.

`brief` writes improve.md: for each idea to improve, every part of its score that lost points with the score's own
note and what would honestly earn them back, plus the run's rising mechanics that still have room in the charts.
`add` puts the agent's revisions.json into ideas.json BESIDE the originals (each marked `revised_from`), so the pairs,
the judging, the checks and the score treat them like any idea; the `distinct` check then keeps whichever of an idea
and its revision scores higher (never removing an original whose revision fails another check). A later revision of
the same idea (the one fix pass) replaces the earlier one. Nothing is scored by hand and a revision that is not
better simply loses."""
import json
from pathlib import Path

from . import mechanics as mech
from . import scoring

GOAL = 90.0
MAX_IDEAS = 5
ROOM_FRESH = 8.0  # a mechanic family is "with room" when it would score at least this for freshness

LEVERS = {
    "rising": "build it on a mechanic with more young, new or climbing store games (see the list below), keeping the fun",
    "hook": "make the first 3 seconds obvious and wanted: one clear goal on screen, one tap to act, an instant result",
    "feel": "make the moment-to-moment action more satisfying: what pours, pops, snaps or chains, and how it grows with combos",
    "session_depth": "a stronger reason for a 10th run (new elements level by level, a chase), and a run of 45-90 s "
                     "(levels) or 30-90 s (endless)",
    "brands": "at least 5 ad objects from the catalogue, most of them pieces the player plays with (pop, stack, sort, "
              "collect, serve), most of them kinds any brand can supply; no surfaces-only list",
    "buildable": "a scope the studio builds in one pass (build_effort low): one board or scene, at most two new systems, "
                 "simple 2D tweens instead of physics; keep the depth in levels and elements, not in engine work",
    "fresh": "a twist that takes the core action into a family with room in the charts (see the list below), or a mechanic "
             "from that list; a new theme alone does not change the family",
}


def _rows(db, run_id: str) -> list:
    from ...models import GameIdea  # here, so the module imports without the database
    return db.query(GameIdea).filter(GameIdea.run_id == run_id, GameIdea.rank.isnot(None)).order_by(GameIdea.rank).all()


def room(mechanics: dict[str, dict], sc: scoring.ScoreContext) -> list[dict]:
    """The run's mechanics whose family still has room, best rising proof first."""
    out = []
    for mid, m in mechanics.items():
        probe = {"mechanic_id": mid, "core_verb": m.get("verb") or ""}
        f = scoring.fresh(probe, sc)
        if f["points"] < ROOM_FRESH:
            continue
        r = scoring.rising(probe, sc)
        out.append({"mechanic_id": mid, "verb": m.get("verb"), "family": mech.family_key(m), "rising": r["points"],
                    "fresh": f["points"], "note": f["note"]})
    return sorted(out, key=lambda x: -x["rising"])[:8]


def brief(db, run_id: str, folder: Path, ideas: list, mechanics: dict[str, dict], signals: list[dict], kinds: dict) -> dict:
    """improve.md and the ideas it asks to improve (index into ideas.json, title, score)."""
    titles = [str(i.get("title") or "") if isinstance(i, dict) else "" for i in ideas]
    todo = []
    for g in _rows(db, run_id):
        if not g.passed or g.score >= GOAL or (g.data or {}).get("revised_from"):
            continue
        if g.title not in titles:
            continue
        todo.append({"index": titles.index(g.title), "title": g.title, "score": round(g.score, 1), "breakdown": g.breakdown or {}})
        if len(todo) == MAX_IDEAS:
            break
    sc = scoring.ScoreContext(mechanics=mechanics, signals={s.get("id"): s for s in signals if isinstance(s, dict)}, kinds=kinds)
    rooms = room(mechanics, sc)
    lines = [f"# Improve the top ideas (goal: {GOAL:g}+)", "",
             "Each idea below passed every check but scored under the goal. Write a revised version that wins back the points "
             "it lost, honestly: a better game, not better wording. The revision is judged and scored with every other idea "
             "the same way, and the better of the two versions is kept, so a revision that is not really better just loses.", ""]
    for t in todo:
        lines += [f"## idea {t['index']}: {t['title']} ({t['score']:g})", ""]
        for key, part in t["breakdown"].items():
            if not isinstance(part, dict) or part.get("points", 0) >= part.get("max", 0):
                continue
            lines.append(f"- **{part.get('label', key)}** {part['points']:g}/{part['max']:g}: {part.get('note', '')}. "
                         f"To win it back: {LEVERS.get(key, 'improve this part')}.")
        lines.append("")
    lines += ["## Rising mechanics with room in the charts", ""]
    lines += [f"- {r['mechanic_id']} `{r['verb']}` (family '{r['family']}'): rising {r['rising']:g}/25, fresh {r['fresh']:g}/10"
              for r in rooms] or ["- none: every rising mechanic is crowded in this run; win points elsewhere"]
    (folder / "improve.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"ideas": todo, "room": rooms, "path": folder / "improve.md"}


def add(folder: Path, ideas: list) -> dict:
    """Appends revisions.json's ideas to ideas.json beside their originals; ideas.original.json keeps the first version.
    Each revision: {"from": <index>, "what_changed": "...", "idea": {...a full idea (spec §6) with its own title...}}."""
    path = folder / "revisions.json"
    if not path.is_file():
        return {"added": 0, "skipped": ["no revisions.json"]}
    data = json.loads(path.read_text(encoding="utf-8"))
    revs = data.get("revisions") if isinstance(data, dict) else data
    original = folder / "ideas.original.json"
    if not original.exists():
        original.write_text(json.dumps({"ideas": ideas}, ensure_ascii=False, indent=1), encoding="utf-8")
    added, skipped = 0, []
    for r in revs if isinstance(revs, list) else []:
        src = r.get("from") if isinstance(r, dict) else None
        new = r.get("idea") if isinstance(r, dict) else None
        if not isinstance(src, int) or not 0 <= src < len(ideas) or not isinstance(new, dict) or not new.get("title"):
            skipped.append(f"revision {r!r:.80}: needs from (an idea index) and a full idea with a title")
            continue
        base = str(ideas[src].get("title") or "")
        if ideas[src].get("revised_from"):
            skipped.append(f"{new['title']}: idea {src} is itself a revision; revise the original")
            continue
        # a corrected revision (the fix pass) replaces the earlier revision of the same idea
        ideas[:] = [i for i in ideas if not (isinstance(i, dict) and i.get("revised_from") == base)]
        ideas.append({**new, "revised_from": base, "revision_note": str(r.get("what_changed") or "")[:400]})
        added += 1
    (folder / "ideas.json").write_text(json.dumps({"ideas": ideas}, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"added": added, "skipped": skipped}
