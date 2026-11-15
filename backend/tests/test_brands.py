"""Brands by asset type: a brand's checklist lists exactly the pictures the games need (each object, its size and
shape, its versions), uploads are checked against the type, and a brand campaign puts each picture into the slots of
its type across every game at once, replacing other ads, undone in one go, with new games joining while it runs."""
from conftest import png
from test_game_sprites import game_zip

PARTY = {"name": "Party Game", "engine": "phaser", "themes": ["party"], "sprites": [
    {"key": "balloon", "label": "Balloon", "file": "s/balloon.png", "asset_type": "balloon"},
    {"key": "top_banner", "label": "Party banner", "file": "s/banner.png", "asset_type": "banner"},
    {"key": "cup", "label": "Cup", "file": "s/cup.png", "asset_type": "cup"},
    {"key": "party_bg", "label": "Backdrop", "file": "s/bg.png"},                       # a background: never a type
]}
PARTY_FILES = {"s/balloon.png": png(256, 256, alpha=True), "s/banner.png": png(1024, 256), "s/cup.png": png(256, 256, alpha=True),
               "s/bg.png": png(1080, 1920)}
SLICE = {"name": "Slice Game", "engine": "phaser", "themes": ["festival"], "sprites": [
    {"key": f"lantern_{c}{p}", "label": f"{c} lantern{p}", "file": f"s/l_{c}{p}.png", "asset_type": "lantern", "variant": c,
     **({"part": part} if part else {})}
    for c in ("red", "teal") for p, part in (("", None), ("_left", "left_half"), ("_right", "right_half"))]}
SLICE_FILES = {f"s/l_{c}{p}.png": png(256, 256, alpha=True) for c in ("red", "teal") for p in ("", "_left", "_right")}


def register(client, api, admin, key, manifest, files):
    app = api.app(key, manifest["name"], placements=[])
    scan = client.post(f"/api/v1/admin/applications/{app['id']}/scans", headers=admin,
                       files={"file": ("g.zip", game_zip(manifest, files, top=f"{key}/"), "application/zip")}).json()
    r = client.post(f"/api/v1/admin/scans/{scan['id']}/slots", headers=admin, json={"paths": [s["key"] for s in manifest["sprites"]]})
    assert r.status_code == 200, r.text
    return app


def brand(client, admin, name="FizzCo", industry="soft_drinks"):
    r = client.post("/api/v1/admin/brands", headers=admin, json={"name": name, "industry": industry, "colours": ["#e11d48"]})
    assert r.status_code == 201, r.text
    return r.json()


def upload(client, admin, b, kind, data, variant=None):
    return client.post(f"/api/v1/admin/brands/{b['id']}/checklist/{kind}", headers=admin,
                       files={"file": (f"{kind}.png", data, "image/png")}, data={"variant": variant} if variant else {})


def runtime_creatives(api, app):
    return {p["asset_path"]: (p["creative"] or {}).get("creative_id") for p in api.runtime(app).json()["placements"]}


def test_slots_get_their_asset_type_variant_and_part_from_the_game(client, api, admin):
    register(client, api, admin, "slice-game", SLICE, SLICE_FILES)
    register(client, api, admin, "party-game", PARTY, PARTY_FILES)
    games = {g["app_key"]: {s["placement_key"].split(".", 1)[1]: s for s in g["slots"]}
             for g in client.get("/api/v1/admin/asset-review", headers=admin).json()["games"]}
    assert games["slice-game"]["lantern_red_left"]["asset_kind"] == "lantern"
    assert (games["slice-game"]["lantern_red_left"]["variant"], games["slice-game"]["lantern_red_left"]["part"]) == ("red", "left_half")
    assert games["party-game"]["balloon"]["asset_kind"] == "balloon" and games["party-game"]["party_bg"]["asset_kind"] is None
    pid = games["party-game"]["cup"]["placement_id"]
    r = client.put(f"/api/v1/admin/placements/{pid}/asset-kind", headers=admin, json={"asset_kind": "nonsense"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "bad_asset_kind"


def test_the_checklist_lists_each_object_its_rules_games_and_versions(client, api, admin):
    register(client, api, admin, "party-game", PARTY, PARTY_FILES)
    register(client, api, admin, "slice-game", SLICE, SLICE_FILES)
    b = brand(client, admin)
    cl = client.get(f"/api/v1/admin/brands/{b['id']}/checklist", headers=admin).json()
    rows = {r["kind"]["key"]: r for r in cl["rows"]}
    assert set(rows) == {"balloon", "banner", "cup", "lantern"}           # a drinks brand can be a cup; everyone a balloon
    assert rows["balloon"]["kind"]["size"] == "256x256" and rows["balloon"]["kind"]["shape"] == "round"
    assert [v["variant"] for v in rows["lantern"]["variants"]] == ["red", "teal"]  # halves aren't boxes: cut from the whole
    assert rows["lantern"]["slots"] == 6 and rows["lantern"]["games"][0]["name"] == "Slice Game"
    assert cl["progress"] == {"done": 0, "total": 5}
    tech = brand(client, admin, name="Bank", industry="insurance")
    rows = {r["kind"]["key"] for r in client.get(f"/api/v1/admin/brands/{tech['id']}/checklist", headers=admin).json()["rows"]}
    assert "cup" not in rows and {"balloon", "banner", "lantern"} <= rows


def test_uploads_are_checked_against_the_asset_type(client, api, admin):
    register(client, api, admin, "party-game", PARTY, PARTY_FILES)
    b = brand(client, admin)
    r = upload(client, admin, b, "balloon", png(768, 512, alpha=True))
    assert r.status_code == 422 and r.json()["error"]["code"] == "picture_does_not_fit"         # wrong shape
    r = upload(client, admin, b, "balloon", png(256, 256))
    assert r.status_code == 422 and "transparent" in r.json()["error"]["message"]              # a balloon needs see-through
    r = upload(client, admin, b, "balloon", png(128, 128, alpha=True))
    assert r.status_code == 422 and "Too small" in r.json()["error"]["message"]
    r = upload(client, admin, b, "balloon", png(512, 512, alpha=True))                          # same shape, bigger: fine
    assert r.status_code == 200, r.text
    assert r.json()["picture"]["asset_kind"] == "balloon" and r.json()["picture"]["approval_status"] == "approved"
    assert upload(client, admin, b, "sneaker", png(256, 256, alpha=True)).status_code == 422  # not a drinks brand's object


def test_a_campaign_puts_each_picture_into_its_own_slots_and_undo_restores(client, api, admin):
    party = register(client, api, admin, "party-game", PARTY, PARTY_FILES)
    sl = register(client, api, admin, "slice-game", SLICE, SLICE_FILES)
    other = api.creative("Other banner", w=1024, h=256, advertiser="OtherCo")
    slot = next(s for g in client.get("/api/v1/admin/asset-review", headers=admin).json()["games"] for s in g["slots"]
                if s["placement_key"].endswith("top_banner"))
    assert client.post(f"/api/v1/admin/applications/{party['id']}/assignments/bulk", headers=admin,
                       json={"placement_ids": [slot["placement_id"]], "creative_id": other}).status_code == 201
    b = brand(client, admin)
    balloon = upload(client, admin, b, "balloon", png(256, 256, alpha=True)).json()["picture"]["id"]
    banner = upload(client, admin, b, "banner", png(1024, 256)).json()["picture"]["id"]
    red = upload(client, admin, b, "lantern", png(256, 256, alpha=True), "red").json()["picture"]["id"]

    prev = client.post(f"/api/v1/admin/brands/{b['id']}/campaigns/preview", headers=admin, json={}).json()
    slots = {s["placement_key"].split(".", 1)[1]: s for g in prev["games"] for s in g["slots"]}
    assert slots["balloon"]["creative_id"] == balloon and slots["top_banner"]["status"] == "will_replace"
    assert slots["cup"]["status"] == "no_picture" and slots["cup"]["needs"] == "Cup / mug"
    assert slots["lantern_red_left"]["creative_id"] == red and slots["lantern_teal"]["creative_id"] == red  # teal: the variants in turn

    bc = client.post(f"/api/v1/admin/brands/{b['id']}/campaigns", headers=admin, json={"name": "Summer"}).json()
    now = runtime_creatives(api, party)
    assert now["balloon"] == balloon and now["top_banner"] == banner and now["party_bg"] is None
    cfg = {p["asset_path"]: p for p in api.runtime(sl).json()["placements"]}
    assert cfg["lantern_red_left"]["part"] == "left_half" and cfg["lantern_red_left"]["creative"]["exact"] is True

    assert client.post(f"/api/v1/admin/brand-campaigns/{bc['id']}/undo", headers=admin).json()["status"] == "undone"
    now = runtime_creatives(api, party)
    assert now["top_banner"] == other and now["balloon"] is None


def test_a_new_upload_replaces_the_old_picture_where_it_runs(client, api, admin):
    party = register(client, api, admin, "party-game", PARTY, PARTY_FILES)
    b = brand(client, admin)
    upload(client, admin, b, "balloon", png(256, 256, alpha=True))
    client.post(f"/api/v1/admin/brands/{b['id']}/campaigns", headers=admin, json={})
    r = upload(client, admin, b, "balloon", png(256, 256, color=(10, 200, 30), alpha=True))
    assert r.json()["replaced"] == 1
    assert runtime_creatives(api, party)["balloon"] == r.json()["picture"]["id"]


def test_a_new_game_joins_an_all_games_campaign_while_it_runs(client, api, admin):
    register(client, api, admin, "party-game", PARTY, PARTY_FILES)
    b = brand(client, admin)
    red = upload(client, admin, b, "lantern", png(256, 256, alpha=True), "red").json()["picture"]["id"]
    upload(client, admin, b, "balloon", png(256, 256, alpha=True))
    bc = client.post(f"/api/v1/admin/brands/{b['id']}/campaigns", headers=admin, json={}).json()
    sl = register(client, api, admin, "slice-game", SLICE, SLICE_FILES)  # arrives later
    assert runtime_creatives(api, sl)["lantern_red"] == red
    bc = next(x for x in client.get("/api/v1/admin/brand-campaigns", headers=admin).json() if x["id"] == bc["id"])
    assert any(x["placement_key"].endswith("lantern_red_right") for x in bc["results"])


def test_nothing_to_place_is_refused_and_viewers_cannot_apply(client, api, admin, viewer):
    register(client, api, admin, "party-game", PARTY, PARTY_FILES)
    b = brand(client, admin)
    r = client.post(f"/api/v1/admin/brands/{b['id']}/campaigns", headers=admin, json={})
    assert r.status_code == 422 and r.json()["error"]["code"] == "nothing_to_apply"
    assert client.post(f"/api/v1/admin/brands/{b['id']}/campaigns", headers=viewer, json={}).status_code == 403


def test_sensitive_industries_get_nothing():
    from types import SimpleNamespace
    from app.services import kinds
    assert kinds.industry(SimpleNamespace(get=lambda *_: None), "gambling").sensitive is True


# ---------- also covers: asset types outside the brand's industry ----------
SNACK = {"name": "Snack Game", "engine": "phaser", "themes": ["party"], "sprites": [
    {"key": "popcorn", "label": "Popcorn bucket", "file": "s/popcorn.png", "asset_type": "popcorn"},
    {"key": "balloon", "label": "Balloon", "file": "s/balloon.png", "asset_type": "balloon"},
]}
SNACK_FILES = {"s/popcorn.png": png(256, 256, alpha=True), "s/balloon.png": png(256, 256, alpha=True)}


def test_also_covers_is_validated_returned_and_audited(client, admin):
    b = client.post("/api/v1/admin/brands", headers=admin,
                    json={"name": "FizzCo", "industry": "soft_drinks", "also_covers": ["popcorn", "candy", "popcorn"]})
    assert b.status_code == 201, b.text
    b = b.json()
    assert b["also_covers"] == ["popcorn", "candy"]
    patch = lambda body: client.patch(f"/api/v1/admin/brands/{b['id']}", headers=admin, json=body)  # noqa: E731
    for keys, code in ((["nonsense"], "bad_asset_kind"), (["balloon"], "already_covered"), (["cup"], "already_covered")):
        r = patch({"also_covers": keys})
        assert r.status_code == 422 and r.json()["error"]["code"] == code, r.text
    r = patch({"also_covers": ["popcorn"], "excluded_kinds": ["popcorn"]})
    assert r.status_code == 422 and r.json()["error"]["code"] == "kind_excluded"
    r = patch({"also_covers": ["popcorn", "sneaker"]})
    assert r.status_code == 200 and r.json()["also_covers"] == ["popcorn", "sneaker"]
    assert client.get(f"/api/v1/admin/brands/{b['id']}", headers=admin).json()["also_covers"] == ["popcorn", "sneaker"]
    items = client.get("/api/v1/admin/audit?page_size=100", headers=admin).json()["items"]
    upd = [a for a in items if a["action"] == "brand.update" and (a.get("detail") or {}).get("also_covers")]
    assert upd and upd[0]["detail"]["also_covers"] == {"before": ["popcorn", "candy"], "after": ["popcorn", "sneaker"]}
    # an industry change that makes a type the brand's own drops it from also_covers
    r = patch({"industry": "sportswear"})
    assert r.status_code == 200 and r.json()["also_covers"] == ["popcorn"]
    # a brand of a sensitive industry places nothing, so it cannot cover anything either
    r = client.post("/api/v1/admin/brands", headers=admin, json={"name": "Brewer", "industry": "alcohol", "also_covers": ["popcorn"]})
    assert r.status_code == 422 and r.json()["error"]["code"] == "sensitive_industry"
    r = patch({"industry": "alcohol"})
    assert r.status_code == 200 and r.json()["also_covers"] == []


def test_also_covered_types_join_the_checklist_uploads_and_campaigns(client, api, admin):
    game = register(client, api, admin, "snack-game", SNACK, SNACK_FILES)
    b = brand(client, admin)
    rows = {r["kind"]["key"] for r in client.get(f"/api/v1/admin/brands/{b['id']}/checklist", headers=admin).json()["rows"]}
    assert rows == {"balloon"}  # a drinks brand: no popcorn yet
    assert upload(client, admin, b, "popcorn", png(256, 256, alpha=True)).status_code == 422
    assert client.patch(f"/api/v1/admin/brands/{b['id']}", headers=admin, json={"also_covers": ["popcorn"]}).status_code == 200
    cl = client.get(f"/api/v1/admin/brands/{b['id']}/checklist", headers=admin).json()
    rows = {r["kind"]["key"]: r for r in cl["rows"]}
    assert set(rows) == {"balloon", "popcorn"} and rows["popcorn"]["also_covered"] and not rows["balloon"]["also_covered"]
    assert rows["popcorn"]["kind"]["size"] == "256x256" and rows["popcorn"]["kind"]["shape"] == "outline"
    assert [v["variant"] for v in rows["popcorn"]["variants"]] == ["main"]
    r = upload(client, admin, b, "popcorn", png(256, 256, alpha=True))
    assert r.status_code == 200, r.text
    pic = r.json()["picture"]["id"]
    client.post(f"/api/v1/admin/brands/{b['id']}/campaigns", headers=admin, json={"name": "Movie night"})  # asset_kinds None: all it has
    assert runtime_creatives(api, game)["popcorn"] == pic
    # excluding it again takes it out of the brand's types
    client.patch(f"/api/v1/admin/brands/{b['id']}", headers=admin, json={"excluded_kinds": ["popcorn"]})
    got = client.get(f"/api/v1/admin/brands/{b['id']}", headers=admin).json()
    assert got["also_covers"] == [] and got["excluded_kinds"] == ["popcorn"]


def test_also_covers_cannot_take_a_type_only_sensitive_industries_supply(client, api, admin):
    register(client, api, admin, "snack-game", SNACK, SNACK_FILES)
    b = brand(client, admin)
    assert client.patch(f"/api/v1/admin/brands/{b['id']}", headers=admin, json={"also_covers": ["popcorn"]}).status_code == 200
    # popcorn becomes an alcohol-only type (the industries are edited)
    for key, name, sens in (("snacks_confectionery", "Snacks", False), ("entertainment", "Entertainment", False)):
        assert client.put(f"/api/v1/admin/industries/{key}", headers=admin, json={"name": name, "asset_kinds": [], "sensitive": sens}).status_code == 200
    assert client.put("/api/v1/admin/industries/alcohol", headers=admin,
                      json={"name": "Alcohol", "asset_kinds": ["popcorn"], "sensitive": True}).status_code == 200
    r = client.patch(f"/api/v1/admin/brands/{b['id']}", headers=admin, json={"also_covers": ["popcorn"]})
    assert r.status_code == 422 and r.json()["error"]["code"] == "sensitive_kind"
    # stored before the change: no longer suppliable (checklist, upload)
    rows = {r["kind"]["key"] for r in client.get(f"/api/v1/admin/brands/{b['id']}/checklist", headers=admin).json()["rows"]}
    assert "popcorn" not in rows
    assert upload(client, admin, b, "popcorn", png(256, 256, alpha=True)).status_code == 422
