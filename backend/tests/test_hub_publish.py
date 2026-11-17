"""Publishing a game to the Game Hub from AdForge: the hub folder's package goes into storage and the hub's game list,
so players get it with no store release (services/hub.py)."""
import hashlib
import io
import json
import zipfile

import pytest

from app.services import hub

from conftest import png


def _zip() -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("index.html", "<html>sand</html>")
    return out.getvalue()


@pytest.fixture
def hub_folder(tmp_path, monkeypatch):
    """A hub folder holding the studio's package of one game, as tool/sync_games.dart leaves it."""
    games = tmp_path / "assets" / "games"
    (games / "icons").mkdir(parents=True)
    (games / "sand-art.zip").write_bytes(_zip())
    (games / "icons" / "sand-art.png").write_bytes(png(64, 64))
    entry = {"id": "sand-art", "title": "Sand Art", "description": "Pour sand.", "version": "abc123", "archive": "assets/games/sand-art.zip",
             "entry": "index.html", "icon": "assets/games/icons/sand-art.png", "port": 47811, "orientation": "portrait", "color": "#1F5FA8"}
    (games / "catalog.json").write_text(json.dumps({"games": [entry]}))
    monkeypatch.setattr(hub, "hub_root", lambda: tmp_path)
    return games


def _app(client, admin, key="sand-art", name="Sand Art"):
    r = client.post("/api/v1/admin/applications", headers=admin, json={"app_key": key, "name": name})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_publish_lists_the_game_for_the_hub_and_serves_its_package(client, admin, hub_folder):
    app_id = _app(client, admin)
    assert client.get("/api/v1/runtime/game-hub/games").json() == {"games": []}
    before = client.get(f"/api/v1/admin/applications/{app_id}/hub", headers=admin).json()
    assert before["published"] is None and before["update_ready"] is True and before["packaged"]["version"] == "abc123"

    r = client.post(f"/api/v1/admin/applications/{app_id}/hub/publish", headers=admin)
    assert r.status_code == 200, r.text
    assert r.json()["published"]["version"] == "abc123" and r.json()["update_ready"] is False

    [game] = client.get("/api/v1/runtime/game-hub/games").json()["games"]
    assert {k: game[k] for k in ("id", "title", "version", "port", "orientation", "color")} == {
        "id": "sand-art", "title": "Sand Art", "version": "abc123", "port": 47811, "orientation": "portrait", "color": "#1F5FA8"}
    package = client.get(game["archive_url"].split("testserver", 1)[-1])
    assert package.status_code == 200 and package.headers["content-type"] == "application/zip"
    assert hashlib.sha256(package.content).hexdigest() == game["sha256"] and package.content == _zip()
    assert client.get(game["icon_url"].split("testserver", 1)[-1]).headers["content-type"] == "image/png"


def test_a_new_build_shows_as_an_update_and_unpublish_takes_it_out(client, admin, hub_folder):
    app_id = _app(client, admin)
    client.post(f"/api/v1/admin/applications/{app_id}/hub/publish", headers=admin)
    catalog = json.loads((hub_folder / "catalog.json").read_text())
    catalog["games"][0]["version"] = "def456"
    (hub_folder / "catalog.json").write_text(json.dumps(catalog))
    assert client.get(f"/api/v1/admin/applications/{app_id}/hub", headers=admin).json()["update_ready"] is True
    client.post(f"/api/v1/admin/applications/{app_id}/hub/publish", headers=admin)
    assert [g["version"] for g in client.get("/api/v1/runtime/game-hub/games").json()["games"]] == ["def456"]

    assert client.post(f"/api/v1/admin/applications/{app_id}/hub/unpublish", headers=admin).json()["published"] is None
    assert client.get("/api/v1/runtime/game-hub/games").json() == {"games": []}


def test_publishing_needs_an_admin_and_a_package(client, admin, editor, hub_folder):
    app_id = _app(client, admin)
    assert client.post(f"/api/v1/admin/applications/{app_id}/hub/publish", headers=editor).status_code == 403
    other = _app(client, admin, key="no-package", name="No Package")
    r = client.post(f"/api/v1/admin/applications/{other}/hub/publish", headers=admin)
    assert r.status_code == 400 and r.json()["error"]["code"] == "not_packaged"


def test_two_games_cannot_share_a_hub_port(client, admin, hub_folder):
    catalog = json.loads((hub_folder / "catalog.json").read_text())
    twin = dict(catalog["games"][0], id="sand-twin", title="Sand Twin")
    catalog["games"].append(twin)
    (hub_folder / "catalog.json").write_text(json.dumps(catalog))
    client.post(f"/api/v1/admin/applications/{_app(client, admin)}/hub/publish", headers=admin)
    r = client.post(f"/api/v1/admin/applications/{_app(client, admin, 'sand-twin', 'Sand Twin')}/hub/publish", headers=admin)
    assert r.status_code == 409 and r.json()["error"]["code"] == "port_taken"
