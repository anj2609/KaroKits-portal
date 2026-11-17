"""Publishing a game to the Game Hub from its app page (services/hub.py): players get it the next time they open the
hub, with no store release. Publishing needs an admin; anyone signed in may see the state."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import User
from ..security import require
from ..services import audit, hub

router = APIRouter(prefix="/api/v1/admin/applications", tags=["game hub"])


@router.get("/{app_id}/hub")
def hub_status(app_id: str, _: User = Depends(require("viewer")), db: Session = Depends(get_db)):
    return hub.status(db, hub.application(db, app_id))


@router.post("/{app_id}/hub/publish")
def publish(app_id: str, user: User = Depends(require("admin")), db: Session = Depends(get_db)):
    """Publish the hub folder's package of this game (or its newer build) to every hub."""
    app = hub.application(db, app_id)
    game = hub.publish(db, app, user.email)
    audit.record(db, user.email, "hub.publish", "hub_game", game.app_key, application_id=app.id, detail={"version": game.version})
    db.commit()
    return hub.status(db, app)


@router.post("/{app_id}/hub/unpublish")
def unpublish(app_id: str, user: User = Depends(require("admin")), db: Session = Depends(get_db)):
    """Take the game out of the hub's list. Hubs that already downloaded it keep what they have until they next check."""
    app = hub.application(db, app_id)
    game = hub.unpublish(db, app)
    audit.record(db, user.email, "hub.unpublish", "hub_game", game.app_key, application_id=app.id)
    db.commit()
    return hub.status(db, app)
