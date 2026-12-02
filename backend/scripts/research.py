"""Game idea research, the code steps (docs/ideas-spec.md §1). Run by the studio's /game-ideas skill or by hand:

    research.py start [--run ID] [--focus "words"]   create the run (or use ID), fetch every source, write
                                                      signals.json and context.json in D:/AdForge/studio/research/<run_id>/
    research.py status RUN STEP [--error "why"]       report progress: collecting, mechanics, ideas, scoring, done, failed
    research.py pairs RUN                             after ideas.json: check the ideas and write pairs.json, the pairs of
                                                      passing ideas the agent judges for hook, feel and depth (judgements.json)
    research.py finish RUN                            check and score ideas.json (with judgements.json), store the ideas,
                                                      write result.json

Exit code 0 on success, 1 on failure (the reason is printed). Reads and writes AdForge's database directly."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import app  # noqa: E402,F401  (the Windows database-driver workaround runs first)
from app.db import SessionLocal  # noqa: E402
from app.services.research import improve, mechanics as mech, runs, shots  # noqa: E402


def _out():
    if hasattr(sys.stdout, "reconfigure"):  # Windows consoles: store names in any script print
        sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)


def cmd_start(a) -> int:
    with SessionLocal() as db:
        try:
            r = runs.start(db, run_id=a.run, focus=a.focus)
        except runs.RunError as e:
            print(f"error: {e}")
            return 1
        run = r["run"]
        print(f"run {run.id}")
        print(f"folder {run.folder}")
        for s in r["sources"]:
            state = "skipped" if s.get("skipped") else "ok     " if s["ok"] else "FAILED "
            print(f"  {s['key']:<22} {state} {s['items']:>5} items" + (f"  ({s['error']})" if s["error"] else ""))
        print(f"signals {r['signals']}: " + ", ".join(f"{k} {v}" for k, v in sorted(r["by_source"].items())))
        dropped = {k: v for k, v in (r.get("cleaning") or {}).items() if v}
        if dropped:
            print("cleaning: " + ", ".join(f"{k.replace('dropped_', '')} {v}" for k, v in sorted(dropped.items())) + " dropped")
        if r["first_run"]:
            print("first run: no earlier chart ranks, so rising = released in the last 12 months (no chart_new or chart_climber yet)")
        else:
            print(f"compared with run {r['previous_run']}")
        if run.status == "failed":
            print(f"error: {run.error}")
            return 1
        return 0


def cmd_status(a) -> int:
    with SessionLocal() as db:
        try:
            run = runs.set_status(db, runs.get(db, a.run), a.step, a.error)
            db.commit()
        except runs.RunError as e:
            print(f"error: {e}")
            return 1
        print(f"run {run.id}: {run.status}" + (f" ({run.error})" if run.status == "failed" and run.error else ""))
        return 0


def cmd_pairs(a) -> int:
    with SessionLocal() as db:
        try:
            r = runs.pairs(db, a.run)
        except runs.RunError as e:
            print(f"error: {e}")
            return 1
        print(f"run {r['run'].id}: {r['passing']} of {r['ideas']} ideas pass the checks so far; {r['pairs']} pairs to judge")
        for i, bad in r["failing"].items():  # all of them: the improve fix pass needs every failing revision
            print(f"  - idea {i}: " + "; ".join(f"{k}: {v}" for k, v in bad.items())[:300])
        if r["old_judgements"]:
            print("an older judgements.json was moved to judgements.previous.json (its pairs are gone)")
        if r["passing"] < 2:
            print("note: fewer than 2 passing ideas, nothing to compare; finish will use the self-scores")
        print(f"pairs {r['path']}")
        return 0


def cmd_shots(a) -> int:
    folder = runs.folder_for(a.run)
    if not (folder / "mechanics.json").is_file():
        print(f"error: no mechanics.json in {folder}: write the mechanics first")
        return 1
    r = shots.take(folder)
    print(f"run {a.run}: {r['shots']} screenshots of {r['games']} games for {r['mechanics']} mechanics")
    for e in r["errors"]:
        print(f"  - {e}")
    print(f"index {r['index']}")
    return 0


def cmd_finish(a) -> int:
    with SessionLocal() as db:
        try:
            r = runs.finish(db, a.run)
        except runs.RunError as e:
            print(f"error: {e}")
            print(f"run {a.run} marked failed")
            return 1
        rows = r["rows"]
        print(f"run {r['run'].id}: {len(rows)} ideas, {r['passed']} passed every check, top {len(r['top'])}")
        for n, t in enumerate(r["top"], 1):
            print(f"  {n}. {t['idea'].get('title')} ({t['score']:.0f}, {t['idea'].get('core_verb')}): {t['idea'].get('pitch', '')}")
        if r["failed_by"]:
            print("failed checks: " + ", ".join(f"{k} {v}" for k, v in sorted(r["failed_by"].items(), key=lambda x: -x[1])))
            seen = 0
            for row in sorted(rows, key=lambda x: -x["score"]):
                if row["passed"] or seen >= 5:
                    continue
                seen += 1
                bad = "; ".join(f"{k}: {v['reason']}" for k, v in row["checks"].items() if not v["ok"])
                print(f"  - {row['idea'].get('title')}: {bad[:300]}")
        rep = r.get("mechanics_report") or {}
        if mech.summary(rep):
            print(f"mechanics: {mech.summary(rep)}")
            for mv in rep.get("moved", [])[:5]:
                print(f"  - {mv['title'][:60]} kept in {mv['kept_in']}, removed from {', '.join(mv['removed_from'])}")
        if rep.get("unproven"):
            print(f"unproven mechanics (web games only): {', '.join(rep['unproven'])}")
        print(f"hook/feel/depth: {r['pairwise']}")
        if r["mechanics_warning"]:
            print(f"note: {r['mechanics_warning']} (rising proof used the ideas' own why_now)")
        print(f"result {Path(r['run'].folder) / 'result.json'}")
        return 0


def cmd_improve(a) -> int:
    with SessionLocal() as db:
        try:
            r = runs.improve_brief(db, a.run)
        except runs.RunError as e:
            print(f"error: {e}")
            return 1
        if not r["ideas"]:
            print(f"run {a.run}: nothing to improve (every top idea that passed scores {improve.GOAL:g} or more, or none passed)")
            return 0
        print(f"run {a.run}: {len(r['ideas'])} top ideas under {improve.GOAL:g} to improve; {len(r['room'])} rising mechanics with room")
        for t in r["ideas"]:
            print(f"  - idea {t['index']}: {t['title']} ({t['score']:g})")
        print(f"brief {r['path']}")
        return 0


def cmd_revise(a) -> int:
    with SessionLocal() as db:
        try:
            r = runs.revise(db, a.run)
        except runs.RunError as e:
            print(f"error: {e}")
            return 1
        print(f"run {a.run}: {r['added']} revised ideas added beside their originals")
        for s in r["skipped"][:5]:
            print(f"  - skipped: {s}")
        return 0


def main(argv=None) -> int:
    _out()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("start")
    s.add_argument("--run")
    s.add_argument("--focus")
    s.set_defaults(fn=cmd_start)
    s = sub.add_parser("status")
    s.add_argument("run")
    s.add_argument("step", choices=runs.STEPS)
    s.add_argument("--error")
    s.set_defaults(fn=cmd_status)
    s = sub.add_parser("pairs")
    s.add_argument("run")
    s.set_defaults(fn=cmd_pairs)
    s = sub.add_parser("shots")
    s.add_argument("run")
    s.set_defaults(fn=cmd_shots)
    s = sub.add_parser("improve")
    s.add_argument("run")
    s.set_defaults(fn=cmd_improve)
    s = sub.add_parser("revise")
    s.add_argument("run")
    s.set_defaults(fn=cmd_revise)
    s = sub.add_parser("finish")
    s.add_argument("run")
    s.set_defaults(fn=cmd_finish)
    a = ap.parse_args(argv)
    try:
        return a.fn(a)
    except Exception as e:  # noqa: BLE001  (say what broke; the skill reports it)
        print(f"error: {type(e).__name__}: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
