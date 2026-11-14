"""Game idea research (docs/ideas-spec.md §10): runs (the run button starts the studio's /game-ideas in the background),
and the idea cards. Starting, stopping, adding and deciding need an admin; the viewer role may read."""
import threading
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Body, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import clock
from ..db import get_db
from ..errors import ApiError, conflict, not_found
from ..models import GameIdea, ResearchRun, User
from ..security import require
from ..services import audit
from ..services.research import jobs, runs

router = APIRouter(prefix="/api/v1/admin", tags=["research"])
_start_lock = threading.Lock()


class RunIn(BaseModel):
    focus: str | None = Field(None, max_length=200)


class IdeaPatch(BaseModel):
    status: Literal["picked", "rejected", "candidate"]
    note: str | None = Field(None, max_length=2000)


def _run(db: Session, run_id: str) -> ResearchRun:
    run = db.get(ResearchRun, run_id)
    if run is None:
        raise not_found("research run")
    return run


def _cards(db: Session, ideas: list[GameIdea]) -> list[dict]:
    kinds = runs.catalogue(db)
    return [runs.card(g, kinds) for g in ideas]


def _detail(db: Session, run: ResearchRun) -> dict:
    running = runs.refresh(db, run)
    feed = jobs.read_feed(run.log_path, limit=60)
    ideas = runs.ordered(list(db.scalars(select(GameIdea).where(GameIdea.run_id == run.id))))
    return {**runs.run_out(run, running), "feed": feed["lines"], "claude": {k: feed[k] for k in ("finished", "result", "cost_usd", "minutes", "error")},
            "ideas": _cards(db, ideas)}


@router.post("/research/runs", status_code=201)
def start_run(body: RunIn | None = Body(None), user: User = Depends(require("admin")), db: Session = Depends(get_db)):
    """Start a research run: `claude -p "/game-ideas run=<id> <focus>"` in the studio folder, in the background, with its
    stream-json log in the run folder. One run at a time."""
    focus = jobs.clean_focus(body.focus if body else None)
    with _start_lock:
        for r in db.scalars(select(ResearchRun).where(ResearchRun.status.in_(runs.ACTIVE))):
            if runs.refresh(db, r):
                raise conflict("run_in_progress", f"Run {r.id} is still going ({r.status}); stop it or wait for it to finish",
                               {"run_id": r.id})
        run = runs.create(db, focus=focus, started_by=user.email, status="queued")
        log = Path(run.folder) / jobs.LOG_NAME
        run.log_path = str(log).replace("\\", "/")
        db.commit()
        try:
            run.pid = jobs.launch(run.id, focus, log)
        except (jobs.JobError, OSError) as e:
            runs.set_status(db, run, "failed", str(e))
            db.commit()
            raise ApiError(503, "cannot_start", str(e), {"run_id": run.id}) from None
        audit.record(db, user.email, "research.start", "research_run", run.id, detail={"focus": focus or None})
        db.commit()
    return _detail(db, run)


@router.post("/research/runs/{run_id}/stop")
def stop_run(run_id: str, user: User = Depends(require("admin")), db: Session = Depends(get_db)):
    run = _run(db, run_id)
    if run.status not in runs.ACTIVE:
        raise conflict("not_running", f"Run {run.id} is not running ({run.status})")
    jobs.stop(run.pid)
    runs.set_status(db, run, "failed", f"Stopped by {user.email}")
    audit.record(db, user.email, "research.stop", "research_run", run.id)
    db.commit()
    return _detail(db, run)


@router.get("/research/runs")
def list_runs(limit: int = Query(50, ge=1, le=200), _: User = Depends(require("viewer")), db: Session = Depends(get_db)):
    out = []
    for run in db.scalars(select(ResearchRun).order_by(ResearchRun.started_at.desc()).limit(limit)):
        out.append(runs.run_out(run, runs.refresh(db, run)))
    return out


@router.get("/research/runs/{run_id}")
def get_run(run_id: str, _: User = Depends(require("viewer")), db: Session = Depends(get_db)):
    return _detail(db, _run(db, run_id))


# ---------- ideas ----------
@router.get("/ideas")
def list_ideas(status: str | None = Query(None, description="candidate, top, picked, rejected or own; comma-separated for several"),
               run_id: str | None = None, _: User = Depends(require("viewer")), db: Session = Depends(get_db)):
    stmt = select(GameIdea)
    if status:
        stmt = stmt.where(GameIdea.status.in_([s.strip() for s in status.split(",") if s.strip()]))
    if run_id:
        stmt = stmt.where(GameIdea.run_id == run_id)
    ideas = list(db.scalars(stmt.order_by(GameIdea.created_at.desc()).limit(500)))
    ideas.sort(key=lambda g: (g.rank is None, g.rank or 0, not g.passed, -g.score))
    return _cards(db, ideas)


@router.post("/ideas", status_code=201)
def create_idea(idea: dict = Body(...), user: User = Depends(require("admin")), db: Session = Depends(get_db)):
    """Your own idea: the same fields as an agent's (ideas.json); why_now is optional. Every check runs except evidence,
    and it is scored like the others. A failing idea is stored with its reasons."""
    if not isinstance(idea.get("title"), str) or not idea["title"].strip():
        raise ApiError(422, "title_required", "An idea needs a title")
    g = runs.own_idea(db, idea, user.email)
    audit.record(db, user.email, "idea.create", "game_idea", g.id, detail={"title": g.title, "passed": g.passed})
    db.commit()
    return _cards(db, [g])[0]


@router.patch("/ideas/{idea_id}")
def decide_idea(idea_id: str, body: IdeaPatch, user: User = Depends(require("admin")), db: Session = Depends(get_db)):
    g = db.get(GameIdea, idea_id)
    if g is None:
        raise not_found("idea")
    # "candidate" undoes a decision: a top-5 idea goes back to the top, one of our own back to own
    g.status = body.status if body.status != "candidate" else "top" if g.rank else "own" if g.run_id is None else "candidate"
    if body.note is not None:
        g.note = body.note.strip() or None
    g.decided_by, g.decided_at = user.email, clock.now()
    audit.record(db, user.email, f"idea.{body.status}", "game_idea", g.id, detail={"title": g.title, "note": g.note})
    db.commit()
    return _cards(db, [g])[0]
