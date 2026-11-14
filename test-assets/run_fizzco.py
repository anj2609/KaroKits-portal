"""Runs FizzCo (test) across every game and checks, slot by slot from each game's runtime config, that every slot
shows FizzCo's picture of its own asset type."""
import sys
sys.argv = ["x"]
src = open("load_fizzco.py", encoding="utf-8").read().replace("\nmain()\n", "\n")
g = {"__file__": "load_fizzco.py"}; exec(compile(src, "load_fizzco.py", "exec"), g); call = g["call"]
t = call("POST", "/api/v1/auth/login", body={"email": "test", "password": "test123"})[1]["access_token"]
b = next(x for x in call("GET", "/api/v1/admin/brands", t)[1] if x["name"] == "FizzCo (test)")
if not any(r["status"] == "active" for r in call("GET", f"/api/v1/admin/brand-campaigns?brand_id={b['id']}", t)[1]):
    st, p = call("POST", f"/api/v1/admin/brands/{b['id']}/campaigns/preview", t, body={})
    print("preview", st, p["summary"])
    st, bc = call("POST", f"/api/v1/admin/brands/{b['id']}/campaigns", t, body={"name": "FizzCo full kit test"})
    print("apply", st, len(bc["results"]), "slots")
kit = {c["id"]: c for c in call("GET", f"/api/v1/admin/brands/{b['id']}/kit", t)[1]["items"]}
apps = call("GET", "/api/v1/admin/applications?page_size=100", t)[1]
apps = apps["items"] if isinstance(apps, dict) else apps
bad = 0
for a in apps:
    st, cfg = call("GET", f"/api/v1/runtime/{a['app_key']}/config")
    if st != 200:
        print(a["app_key"], "runtime", st); continue
    for pl in cfg["placements"]:
        c = pl["creative"]; k = pl.get("asset_kind")
        got = kit.get(c["creative_id"]) if c else None
        ok = got is not None and got["asset_kind"] == k
        bad += not ok
        shown = f'{got["asset_kind"]}/{got["variant"] or "main"}' if got else ("OTHER AD" if c else "game's own")
        print(("   " if ok else "!! ") + f'{a["app_key"]:14} {pl["asset_path"] or "":30} {k or "-":12} {pl.get("part") or "":10} -> {shown}'
              + ("  exact" if c and c.get("exact") else ""))
print("slots not showing a FizzCo picture of their type:", bad)
