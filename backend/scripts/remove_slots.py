"""Removes ad slots from AdForge for good (with any ads booked on them), e.g. game backgrounds, which are never ad slots.
The game keeps drawing its own picture there. Each removal is written to the audit log; games fetch the new config.

    python scripts/remove_slots.py <app_key>:<sprite key or asset path> [...] [--dry-run]
    python scripts/remove_slots.py --backgrounds [--dry-run]      every slot that is a full-screen background
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

from app.db import SessionLocal  # noqa: E402
from app.models import Application, Placement  # noqa: E402
from app.routers.deps import touch  # noqa: E402
from app.services import audit  # noqa: E402
from app.services.brands import is_background  # noqa: E402


def main(argv: list[str]) -> int:
    dry = "--dry-run" in argv
    refs = [a for a in argv if not a.startswith("--")]
    with SessionLocal() as db:
        found: list[tuple[Application, Placement]] = []
        for app in db.scalars(select(Application)):
            for p in db.scalars(select(Placement).where(Placement.application_id == app.id)):
                wanted = f"{app.app_key}:{p.asset_path}" in refs or f"{app.app_key}:{p.placement_key}" in refs
                if wanted or ("--backgrounds" in argv and is_background(p)):
                    found.append((app, p))
        for app, p in found:
            print(f"{'would remove' if dry else 'removing'} {app.app_key}: {p.placement_key} ({p.name})")
            if not dry:
                audit.record(db, "scripts/remove_slots", "placement.delete", "placement", p.id, application_id=app.id,
                             placement_id=p.id, detail={"placement_key": p.placement_key, "reason": "not an ad slot (background)"})
                db.delete(p)
        if not dry and found:
            db.flush()
            touch(db, *{app.id for app, _ in found})
            db.commit()
        missing = [r for r in refs if not any(f"{a.app_key}:{p.asset_path}" == r or f"{a.app_key}:{p.placement_key}" == r for a, p in found)]
        for r in missing:
            print(f"not found: {r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
