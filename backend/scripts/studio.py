"""Studio builds from the command line (docs/studio-spec.md).

  python scripts/studio.py import <game_id> <stream-json log> [--title "Pop Rush"]
      Shows a build made before AdForge ran the studio (e.g. by App Factory) on the factory floor: the log is copied
      into the studio's process folder and recorded as a finished build (done if the studio's result file says so).
"""
import argparse
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db import SessionLocal  # noqa: E402
from app.models import StudioBuild  # noqa: E402
from app.services.studio import builds  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    imp = sub.add_parser("import")
    imp.add_argument("game_id")
    imp.add_argument("log")
    imp.add_argument("--title")
    a = ap.parse_args()
    src = Path(a.log)
    if not src.is_file():
        sys.exit(f"no log at {src}")
    with SessionLocal() as db:
        b = StudioBuild(game_id=a.game_id, title=a.title or a.game_id.replace("-", " ").title(), status="done", started_by="import",
                        request={})
        db.add(b)
        db.flush()
        dst = builds.log_path(a.game_id, b.id)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        b.log_path = str(dst).replace("\\", "/")
        res = builds.studio_result(a.game_id)
        if res.get("state") != "done":
            builds.set_status(b, "failed", res.get("error") or "the studio did not report done")
        else:
            builds.set_status(b, "done")
        db.commit()
        print(b.id, b.status, b.log_path)


if __name__ == "__main__":
    main()
