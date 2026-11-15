"""The studio (docs/studio-spec.md): "Build this" on an idea starts a game build in the background; the factory floor
reads each build's rooms. Starting and stopping need an admin; the viewer role may watch."""
import threading
from pathlib import Path

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import clock
from ..db import get_db
from ..errors import ApiError, bad_request, conflict, not_found
from ..models import GameIdea, StudioBuild, User
from ..security import require
from ..services import audit
from ..services.research import jobs
from ..services.studio import builds

router = APIRouter(prefix="/api/v1/admin/studio", tags=["studio"])
_start_lock = threading.Lock()


class BuildIn(BaseModel):
    idea_id: str = Field(..., max_length=36)


def _build(db: Session, build_id: str) -> StudioBuild:
    b = db.get(StudioBuild, build_id)
    if b is None:
        raise not_found("studio build")
    return b


@router.get("/builds")
def list_builds(limit: int = Query(30, ge=1, le=200), _: User = Depends(require("viewer")), db: Session = Depends(get_db)):
    rows = db.scalars(select(StudioBuild).order_by(StudioBuild.started_at.desc()).limit(limit))
    return [builds.out(b, builds.refresh(db, b), with_floor=False) for b in rows]


@router.get("/builds/{build_id}")
def get_build(build_id: str, _: User = Depends(require("viewer")), db: Session = Depends(get_db)):
    b = _build(db, build_id)
    return builds.out(b, builds.refresh(db, b))


@router.post("/builds", status_code=201)
def start_build(body: BuildIn, user: User = Depends(require("admin")), db: Session = Depends(get_db)):
    """Build an idea's game: write the studio request, add the idea's new objects to the catalogue (and the kit's copy),
    start `/make-game` in the background. One build at a time."""
    idea = db.get(GameIdea, body.idea_id)
    if idea is None:
        raise not_found("idea")
    if not idea.passed and idea.status != "own":
        raise bad_request("idea_not_passed", "Only an idea that passed every check can be built")
    with _start_lock:
        for b in db.scalars(select(StudioBuild).where(StudioBuild.status.in_(builds.ACTIVE))):
            if builds.refresh(db, b):
                raise conflict("build_in_progress", f"{b.title} is still being built; stop it or wait for it to finish", {"build_id": b.id})
        try:
            req, added = builds.prepare(db, idea, user.email)
        except builds.BuildError as e:
            db.rollback()
            raise conflict("cannot_build", str(e)) from None
        b = StudioBuild(game_id=req["id"], title=req["title"], idea_id=idea.id, status="queued", started_by=user.email, request=req)
        db.add(b)
        db.flush()
        log = builds.log_path(b.game_id, b.id)
        b.log_path = str(log).replace("\\", "/")
        builds.write_kit_kinds(db)
        builds.write_request(req)
        if idea.status in ("candidate", "top"):
            idea.status = "picked"
            idea.decided_by, idea.decided_at = user.email, clock.now()
        db.commit()
        try:
            b.pid = builds.launch(b.game_id, log)
            b.status = "building"
        except (builds.BuildError, OSError) as e:
            builds.set_status(b, "failed", str(e))
            db.commit()
            raise ApiError(503, "cannot_start", str(e), {"build_id": b.id}) from None
        audit.record(db, user.email, "studio.build", "studio_build", b.id, detail={"game_id": b.game_id, "idea_id": idea.id,
                                                                                    "new_asset_types": added})
        db.commit()
    return builds.out(b, True)


@router.post("/builds/{build_id}/resume")
def resume_build(build_id: str, user: User = Depends(require("admin")), db: Session = Depends(get_db)):
    """Carry on a failed or stopped build from where it stopped: the same build and log, a new Claude run told to skip
    the finished steps. One build at a time."""
    b = _build(db, build_id)
    if b.status not in ("failed", "stopped"):
        raise conflict("not_stopped", f"{b.title} is {b.status}: only a failed or stopped build can be resumed")
    if not builds.game_dir(b.game_id).is_dir():
        raise conflict("no_game_folder", f"{builds.game_dir(b.game_id)} is gone: nothing to resume")
    with _start_lock:
        for other in db.scalars(select(StudioBuild).where(StudioBuild.status.in_(builds.ACTIVE))):
            if builds.refresh(db, other):
                raise conflict("build_in_progress", f"{other.title} is still being built", {"build_id": other.id})
        step = builds.resume_step(b)
        try:
            b.pid = builds.launch(b.game_id, Path(b.log_path), resume_from=step)
        except (builds.BuildError, OSError) as e:
            raise ApiError(503, "cannot_start", str(e), {"build_id": b.id}) from None
        b.status, b.error, b.finished_at = "building", None, None
        audit.record(db, user.email, "studio.resume", "studio_build", b.id, detail={"from": step})
        db.commit()
    return builds.out(b, True)


@router.post("/builds/{build_id}/stop")
def stop_build(build_id: str, user: User = Depends(require("admin")), db: Session = Depends(get_db)):
    b = _build(db, build_id)
    if b.status not in builds.ACTIVE:
        raise conflict("not_running", f"{b.title} is not being built ({b.status})")
    jobs.stop(b.pid)
    builds.set_status(b, "stopped", f"Stopped by {user.email}")
    audit.record(db, user.email, "studio.stop", "studio_build", b.id)
    db.commit()
    return builds.out(b, False)
