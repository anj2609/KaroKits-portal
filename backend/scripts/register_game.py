"""Registers a game with AdForge: creates its application (if new), uploads its adforge-game.json with the sprite
pictures, and turns every listed sprite into an ad slot. Running it again for a new build updates the slots.

    python scripts/register_game.py --app-key brick-breaker --name "Brick Breaker" --dir D:/brick-breaker/adforge \
        --password '<ADMIN_PASSWORD>'

--dir is the folder holding adforge-game.json (sprite files are relative to it)."""
import argparse
import io
import sys
import zipfile
from pathlib import Path

import httpx


def folder_zip(folder: Path) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(folder.rglob("*")):
            if f.is_file():
                z.write(f, f"{folder.name}/{f.relative_to(folder).as_posix()}")
    return buf.getvalue()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--api", default="http://localhost:8000")
    ap.add_argument("--email", default="admin@adforge.local")
    ap.add_argument("--password", required=True)
    ap.add_argument("--app-key", required=True, help="The game's AdForge app ID (the hub uses the game's id)")
    ap.add_argument("--name", required=True)
    ap.add_argument("--dir", required=True, type=Path)
    a = ap.parse_args()
    if not (a.dir / "adforge-game.json").is_file():
        print(f"no adforge-game.json in {a.dir}", file=sys.stderr)
        return 2

    c = httpx.Client(base_url=a.api.rstrip("/"), timeout=120)
    r = c.post("/api/v1/auth/login", json={"email": a.email, "password": a.password})
    r.raise_for_status()
    c.headers["Authorization"] = f"Bearer {r.json()['access_token']}"

    r = c.get(f"/api/v1/admin/applications/{a.app_key}")
    if r.status_code == 200:
        app = r.json()
        print(f"Using application {a.app_key}")
    elif r.status_code == 404:
        r = c.post("/api/v1/admin/applications", json={"app_key": a.app_key, "name": a.name, "platform": "html5",
                                                       "category": "game", "description": "A game in the game hub. Its ad slots are game sprites."})
        r.raise_for_status()
        app = r.json()
        print(f"Registered application {a.app_key}")
    else:
        r.raise_for_status()

    r = c.post(f"/api/v1/admin/applications/{app['id']}/scans", files={"file": (f"{a.app_key}.zip", folder_zip(a.dir), "application/zip")})
    if r.status_code >= 400:
        print(r.text, file=sys.stderr)
        return 1
    scan = r.json()
    for w in scan.get("warnings", []):
        print("warning:", w)
    paths = [x["path"] for x in scan["assets"] if x.get("sprite") and x.get("replaceable")]
    r = c.post(f"/api/v1/admin/scans/{scan['id']}/slots", json={"paths": paths})
    r.raise_for_status()
    body = r.json()
    results = body.get("results", body) if isinstance(body, dict) else body
    counts: dict[str, int] = {}
    for x in results:
        counts[x["status"]] = counts.get(x["status"], 0) + 1
    print(f"{len(scan['assets'])} sprites listed: " + ", ".join(f"{n} {s}" for s, n in sorted(counts.items())))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
