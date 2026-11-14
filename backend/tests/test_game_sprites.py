"""Games (Phaser, Flame, ...) list their ad-able sprites in adforge-game.json. A scan of the game's zip finds them, each
becomes a 'sprite' slot, and the runtime tells the game which sprite key to replace with which ad, at what size."""
import io
import json
import zipfile

from conftest import png


def game_zip(manifest: dict | bytes, files: dict[str, bytes] | None = None, top: str = "brick-breaker/") -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(top + "adforge-game.json", manifest if isinstance(manifest, bytes) else json.dumps(manifest))
        for name, data in (files or {}).items():
            z.writestr(top + name, data)
    return buf.getvalue()


MANIFEST = {"name": "Brick Breaker", "engine": "phaser", "sprites": [
    {"key": "paddle", "label": "Paddle", "group": "Player", "file": "adforge/paddle.png"},
    {"key": "brick0", "label": "Red brick", "group": "Bricks", "file": "adforge/brick0.png"},
    {"key": "pu0", "label": "Power-up", "file": "adforge/missing.png"},
    {"key": "bad key!", "file": "adforge/paddle.png"},
    {"key": "paddle", "file": "adforge/paddle.png"},
]}
FILES = {"adforge/paddle.png": png(240, 40, alpha=True), "adforge/brick0.png": png(96, 48)}


def scan(client, admin, app, data):
    return client.post(f"/api/v1/admin/applications/{app['id']}/scans", headers=admin,
                       files={"file": ("game.zip", data, "application/zip")})


def test_a_game_zip_lists_its_sprites(client, api, admin):
    app = api.app("brick-breaker", "Brick Breaker", placements=[])
    r = scan(client, admin, app, game_zip(MANIFEST, FILES))
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["project_name"] == "Brick Breaker" and body["summary"]["engine"] == "phaser"
    found = {a["path"]: a for a in body["assets"]}
    assert set(found) == {"paddle", "brick0", "pu0"}  # the invalid and the repeated key are dropped with a warning
    assert found["paddle"]["sprite"] and found["paddle"]["replaceable"] and (found["paddle"]["width"], found["paddle"]["height"]) == (240, 40)
    assert found["paddle"]["name"] == "Paddle" and found["paddle"]["group"] == "Player"
    assert not found["pu0"]["replaceable"]  # its picture isn't in the zip
    assert len(body["warnings"]) == 2


def test_bad_manifests_are_refused(client, api, admin):
    app = api.app("brick-breaker", "Brick Breaker", placements=[])
    assert scan(client, admin, app, game_zip(b"{not json")).json()["error"]["code"] == "bad_manifest"
    assert scan(client, admin, app, game_zip({"name": "x", "sprites": []})).json()["error"]["code"] == "bad_manifest"


def test_sprite_slots_get_an_ad_that_replaces_them_and_stop(client, api, admin):
    app = api.app("brick-breaker", "Brick Breaker", placements=[])
    scan_id = scan(client, admin, app, game_zip(MANIFEST, FILES)).json()["id"]
    r = client.post(f"/api/v1/admin/scans/{scan_id}/slots", headers=admin, json={"paths": ["paddle", "brick0", "pu0"]})
    statuses = {x["path"]: x["status"] for x in r.json()["results"]} if "results" in r.json() else {x["path"]: x["status"] for x in r.json()}
    assert statuses == {"paddle": "created", "brick0": "created", "pu0": "not_replaceable"}

    slot = api.slot(app, "sprite.paddle")
    assert slot["integration"] == "sprite" and slot["asset_path"] == "paddle" and slot["sprite_size"] == [240, 40]
    assert slot["render"]["ad_position"] == "replace" and slot["creative"] is None

    pid = next(p["id"] for p in client.get(f"/api/v1/admin/applications/{app['id']}/placements", headers=admin).json() if p["placement_key"] == "sprite.paddle")
    bottle = api.creative("Cola bottle", 120, 300)  # any shape: the game fits it inside the paddle's size
    assert api.assign(pid, bottle).status_code == 201
    assert api.slot(app, "sprite.paddle")["creative"]["creative_id"] == bottle

    assert client.put(f"/api/v1/admin/applications/{app['id']}/integration", headers=admin, json={"enabled": False}).status_code == 200
    stopped = api.runtime(app).json()
    assert stopped["ads_enabled"] is False and all(p["creative"] is None for p in stopped["placements"])

    # a rescan of a newer build updates the slot, never duplicates it
    again = scan(client, admin, app, game_zip(MANIFEST, {**FILES, "adforge/paddle.png": png(300, 50, alpha=True)})).json()["id"]
    r2 = client.post(f"/api/v1/admin/scans/{again}/slots", headers=admin, json={"paths": ["paddle"]}).json()
    assert (r2.get("results") or r2)[0]["status"] == "updated"
    assert api.slot(app, "sprite.paddle")["sprite_size"] == [300, 50]


def test_sprite_slots_send_their_own_picture_so_ads_take_its_shape(client, api, admin):
    app = api.app("brick-breaker", "Brick Breaker", placements=[])
    scan_id = scan(client, admin, app, game_zip(MANIFEST, FILES)).json()["id"]
    client.post(f"/api/v1/admin/scans/{scan_id}/slots", headers=admin, json={"paths": ["paddle"]})
    p = next(x for x in api.runtime(app).json()["placements"] if x["asset_path"] == "paddle")
    assert p["shape_url"].startswith("http") and "/media/" in p["shape_url"]
    assert client.get(p["shape_url"].split("testserver", 1)[-1]).status_code == 200  # the game's own picture, served openly
