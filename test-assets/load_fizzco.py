"""Loads the cut FizzCo test pictures into FizzCo (test)'s checklist through AdForge's API (the same upload the
checklist screen uses, so every picture gets the same checks). First undoes FizzCo's older campaign and removes its
older pictures. Prints each upload's result and warnings, then the checklist's progress.

    python load_fizzco.py [--base http://localhost:8000]
"""
import json
import sys
import urllib.request
import uuid
from pathlib import Path

BASE = sys.argv[sys.argv.index("--base") + 1] if "--base" in sys.argv else "http://localhost:8000"
DIR = Path(__file__).with_name("fizzco")
BOXES = {"balloon": ("balloon", None), "coin": ("coin", None), "star": ("star", None), "crown": ("crown", None),
         "mascot": ("mascot", None), "drink_bottle": ("drink_bottle", None), "cup": ("cup", None),
         "banner": ("banner", None), "sign_plate": ("sign_plate", None), "floor_logo": ("floor_logo", None), "poster": ("poster", None)}
for f in DIR.glob("*-*.png"):
    kind, variant = f.stem.split("-", 1)
    if kind in ("lantern", "brick", "block", "paddle"):
        BOXES[f.stem] = (kind, variant)


def call(method, path, token=None, body=None, files=None):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    data = None
    if files:
        b = uuid.uuid4().hex
        parts = []
        for k, v in (body or {}).items():
            parts.append(f"--{b}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode())
        for k, (name, raw) in files.items():
            parts.append(f"--{b}\r\nContent-Disposition: form-data; name=\"{k}\"; filename=\"{name}\"\r\nContent-Type: image/png\r\n\r\n".encode() + raw + b"\r\n")
        data = b"".join(parts) + f"--{b}--\r\n".encode()
        headers["Content-Type"] = f"multipart/form-data; boundary={b}"
    elif body is not None:
        data, headers["Content-Type"] = json.dumps(body).encode(), "application/json"
    req = urllib.request.Request(BASE + path, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"null")


def main():
    _, auth = call("POST", "/api/v1/auth/login", body={"email": "test", "password": "test123"})
    t = auth["access_token"]
    _, brands = call("GET", "/api/v1/admin/brands", t)
    b = next(x for x in brands if x["name"] == "FizzCo (test)")
    _, runs = call("GET", f"/api/v1/admin/brand-campaigns?brand_id={b['id']}", t)
    for r in runs:
        if r["status"] == "active":
            print("undo", r["name"], call("POST", f"/api/v1/admin/brand-campaigns/{r['id']}/undo", t)[0])
    _, kit = call("GET", f"/api/v1/admin/brands/{b['id']}/kit", t)
    for c in kit["items"]:
        if not c.get("asset_kind"):
            print("remove older picture", c["width"], "x", c["height"], call("DELETE", f"/api/v1/admin/brands/{b['id']}/kit/{c['id']}", t)[0])
    for stem, (kind, variant) in sorted(BOXES.items()):
        st, r = call("POST", f"/api/v1/admin/brands/{b['id']}/checklist/{kind}", t, body={"variant": variant} if variant else {},
                     files={"file": (f"{stem}.png", (DIR / f"{stem}.png").read_bytes())})
        msg = "ok" if st == 200 else f"REFUSED {r['error']['message']}"
        warn = "; ".join(r.get("warnings", [])) if st == 200 else ""
        print(f"{stem:18} {kind:13} {variant or '':9} {msg}{'  warn: ' + warn if warn else ''}")
    _, cl = call("GET", f"/api/v1/admin/brands/{b['id']}/checklist", t)
    print("checklist:", cl["progress"])
    for row in cl["rows"]:
        missing = [v["variant"] for v in row["variants"] if v["status"] != "approved"]
        if missing:
            print("  still missing:", row["kind"]["name"], missing)


main()
