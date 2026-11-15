"""The studio's builds and factory floor (docs/studio-spec.md)."""
import json

import pytest

from app.config import get_settings
from app.db import SessionLocal
from app.models import AssetKind, GameIdea, StudioBuild
from app.services.studio import builds, floor
from tests.test_research import idea


def ev(**kw) -> str:
    return json.dumps(kw)


def agent_call(tid, kind, desc="job"):
    return ev(type="assistant", message={"content": [{"type": "tool_use", "id": tid, "name": "Agent",
                                                      "input": {"subagent_type": kind, "description": desc, "prompt": "p"}}]})


def lead_bash(tid, cmd):
    return ev(type="assistant", message={"content": [{"type": "tool_use", "id": tid, "name": "Bash", "input": {"command": cmd}}]})


def lead_result(tid, error=False, body="ok"):
    return ev(type="user", message={"content": [{"type": "tool_result", "tool_use_id": tid, "content": body, "is_error": error}]})


def write_by(parent, path):
    return ev(type="assistant", parent_tool_use_id=parent,
              message={"content": [{"type": "tool_use", "id": "w" + path, "name": "Write", "input": {"file_path": path}}]})


def progress(tid, kind, desc):
    return ev(type="system", subtype="task_progress", tool_use_id=tid, subagent_type=kind, description=desc, usage={"tool_uses": 3})


def note(tid, status="completed"):
    return ev(type="system", subtype="task_notification", tool_use_id=tid, status=status)


LOG = [
    "$ claude -p \"/make-game requests/fizz-party.json\"",
    lead_bash("b1", 'node .claude/scripts/studio-status.mjs fizz-party building --step "Style and brief"'),
    agent_call("a1", "style-scout"), agent_call("a2", "game-designer"),
    write_by("a1", "D:/AdForge/studio/styles/fizz-party.md"), progress("a1", "style-scout", "Searching for party palettes"),
    write_by("a2", "D:/games/games/fizz-party/design/game-brief.md"), note("a1"), note("a2"),
    agent_call("a3", "gameplay-programmer"), agent_call("a4", "technical-artist"),
    write_by("a3", "D:/games/games/fizz-party/src/game/rules.ts"), write_by("a3", "D:/games/games/fizz-party/src/game/rules.ts"),
    write_by("a3", "D:/games/games/fizz-party/tests/unit/rules.test.ts"),
    progress("a4", "technical-artist", "Drawing the balloon sprite at 256x256 with a soft rim and a highlight"),
    note("a3"),
]


@pytest.fixture
def studio(tmp_path, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "studio_path", str(tmp_path / "studio"))
    monkeypatch.setattr(s, "games_root", str(tmp_path / "games" / "games"))
    (tmp_path / "studio" / "kits" / "base" / "tools").mkdir(parents=True)
    (tmp_path / "studio" / "kits" / "base" / "tools" / "asset-types.json").write_text('{"_about": "kit copy", "kinds": []}')
    return tmp_path


def _log(tmp_path, lines):
    p = tmp_path / "claude.log"
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return p


def test_floor_reads_rooms_from_the_log_while_building(tmp_path):
    rooms = {r["key"]: r for r in floor.rooms(floor.read(_log(tmp_path, LOG)), running=True, build_status="building")}
    assert [r["step"] for r in rooms.values()] == [1, 2, 3, 4, 5, 6, 7]
    assert rooms["scout"]["state"] == "done" and rooms["scout"]["line"] == "style card written"
    assert rooms["designer"]["line"] == "game brief written"
    assert rooms["gameplay"]["state"] == "done" and rooms["gameplay"]["line"] == "2 files written"  # the same file twice counts once
    assert rooms["artist"]["state"] == "working" and rooms["artist"]["line"] == "job"  # no tool used yet: its job title
    assert rooms["ui"]["state"] == rooms["qa"]["state"] == rooms["ship"]["state"] == "waiting"


def test_floor_finishes_with_checks_ship_and_pictures(tmp_path):
    lines = LOG + [note("a4"), agent_call("a5", "ui-programmer"), note("a5", "failed"), agent_call("a6", "ui-programmer"),
                   write_by("a6", "D:/g/src/game/title.ts"), note("a6"), agent_call("a7", "qa-tester"), note("a7"),
                   lead_bash("c1", "cd D:/games/games/fizz-party && npm run check"), lead_result("c1"),
                   lead_bash("s1", "node .claude/scripts/ship-hub-game.mjs D:/games/games/fizz-party \"x\""), lead_result("s1"),
                   ev(type="result", subtype="success", result="Shipped.", total_cost_usd=12.5, duration_ms=1_800_000)]
    p = floor.read(_log(tmp_path, lines))
    rooms = {r["key"]: r for r in floor.rooms(p, running=False, build_status="done", facts={"pictures": 9})}
    assert rooms["artist"]["line"] == "9 pictures drawn"
    assert rooms["ui"]["state"] == "done" and rooms["ui"]["runs"] == 2 and rooms["ui"]["line"] == "1 file written"
    assert rooms["qa"]["line"] == "checks passed"
    assert rooms["ship"]["state"] == "done" and rooms["ship"]["line"] == "in the hub"
    assert (p["cost_usd"], p["minutes"], p["step"]) == (12.5, 30.0, "Style and brief")


def test_floor_closes_working_rooms_when_the_build_died(tmp_path):
    rooms = {r["key"]: r for r in floor.rooms(floor.read(_log(tmp_path, LOG)), running=False, build_status="failed")}
    assert rooms["artist"]["state"] == "failed" and rooms["artist"]["line"] == "stopped"
    assert rooms["scout"]["state"] == "done"


def _idea(db, **kw):
    g = GameIdea(title=kw.get("title", "Fizz Party"), data=idea(**kw), passed=True, status="top", score=80)
    db.add(g)
    db.commit()
    return g


def test_build_this_writes_the_request_adds_new_objects_and_starts(client, admin, viewer, studio, monkeypatch):
    started = {}

    def fake_launch(gid, log):
        started["gid"] = gid
        return 4242

    monkeypatch.setattr(builds, "launch", fake_launch)
    monkeypatch.setattr(builds.jobs, "alive", lambda pid: pid == 4242)
    new = {"name": "Party popper", "key": "party_popper", "size": "piece", "shape": "outline", "role": "play_piece", "universal": False,
           "role_in_play": "pops confetti when a shelf is full", "why_brandable": "a popper with a logo", "new": True}
    with SessionLocal() as db:
        g = _idea(db, ad_objects=idea()["ad_objects"] + [{**new, "asset_kind": "party_popper"}])
    assert client.post("/api/v1/admin/studio/builds", headers=viewer, json={"idea_id": g.id}).status_code == 403
    r = client.post("/api/v1/admin/studio/builds", headers=admin, json={"idea_id": g.id})
    assert r.status_code == 201, r.text
    b = r.json()
    assert started["gid"] == "fizz-party" and b["status"] == "building" and b["running"] and len(b["rooms"]) == 7
    req = json.loads((studio / "studio" / "requests" / "fizz-party.json").read_text())
    assert req["title"] == "Fizz Party" and req["mode"] == "levels" and req["from"]["idea_id"] == g.id
    assert {s["key"]: s["suggested_size"] for s in req["ad_slots"]}["party_popper"] == "256x256"
    assert {s["key"] for s in req["ad_slots"]} >= {"balloon", "coin", "drink_can", "banner"}
    kit = json.loads((studio / "studio" / "kits" / "base" / "tools" / "asset-types.json").read_text())
    assert kit["_about"] == "kit copy" and "party_popper" in {k["key"] for k in kit["kinds"]}
    with SessionLocal() as db:
        assert db.get(AssetKind, "party_popper").width == 256
        assert db.get(GameIdea, g.id).status == "picked"
    with SessionLocal() as db:  # one build at a time
        g2 = _idea(db, title="Stack Fizz")
    r2 = client.post("/api/v1/admin/studio/builds", headers=admin, json={"idea_id": g2.id})
    assert r2.status_code == 409 and r2.json()["error"]["code"] == "build_in_progress"
    assert client.get("/api/v1/admin/studio/builds", headers=viewer).json()[0]["game_id"] == "fizz-party"
    assert client.post(f"/api/v1/admin/studio/builds/{b['id']}/stop", headers=admin).json()["status"] == "stopped"


def test_a_build_that_ended_reads_the_studio_result(client, viewer, studio, monkeypatch):
    monkeypatch.setattr(builds.jobs, "alive", lambda pid: False)
    req_dir = studio / "studio" / "requests"
    req_dir.mkdir(parents=True)
    with SessionLocal() as db:
        done = StudioBuild(game_id="pop-rush", title="Pop Rush", status="building", pid=1, request={})
        dead = StudioBuild(game_id="tap-it", title="Tap It", status="building", pid=2, request={})
        db.add_all([done, dead])
        db.commit()
        ids = done.id, dead.id
    (req_dir / "pop-rush.result.json").write_text('{"state": "done"}')
    (req_dir / "tap-it.result.json").write_text('{"state": "building"}')
    assert client.get(f"/api/v1/admin/studio/builds/{ids[0]}", headers=viewer).json()["status"] == "done"
    b = client.get(f"/api/v1/admin/studio/builds/{ids[1]}", headers=viewer).json()
    assert b["status"] == "failed" and "ended before the game shipped" in b["error"]


def test_build_refuses_a_game_that_exists_or_an_idea_that_failed(client, admin, studio, monkeypatch):
    monkeypatch.setattr(builds, "launch", lambda gid, log: 1)
    with SessionLocal() as db:
        g = _idea(db)
        bad = GameIdea(title="Bad", data=idea(title="Bad"), passed=False, status="candidate")
        db.add(bad)
        db.commit()
        bad_id = bad.id
    (studio / "games" / "games" / "fizz-party").mkdir(parents=True)
    r = client.post("/api/v1/admin/studio/builds", headers=admin, json={"idea_id": g.id})
    assert r.status_code == 409 and "already exists" in r.json()["error"]["message"]
    assert client.post("/api/v1/admin/studio/builds", headers=admin, json={"idea_id": bad_id}).status_code == 400


def test_command_runs_make_game_headless_with_the_adforge_login():
    cmd = builds.command("claude", "fizz-party")
    assert cmd[:4] == ["claude", "-p", "/make-game requests/fizz-party.json", "--permission-mode"] and "stream-json" in cmd
    env = builds.env()
    assert env["ADFORGE_PASSWORD"] == get_settings().admin_password and env["ADFORGE_API"].startswith("http")


def test_resume_carries_on_a_stopped_build_in_the_same_log(client, admin, studio, monkeypatch, tmp_path):
    calls = {}

    def fake_launch(gid, log, resume_from=None):
        calls.update(gid=gid, log=str(log), resume_from=resume_from)
        return 4242

    monkeypatch.setattr(builds, "launch", fake_launch)
    monkeypatch.setattr(builds.jobs, "alive", lambda pid: pid == 4242)
    log = _log(tmp_path, LOG)
    with SessionLocal() as db:
        b = StudioBuild(game_id="fizz-party", title="Fizz Party", status="failed", error="stopped", pid=1, request={}, log_path=str(log))
        db.add(b)
        db.commit()
        bid = b.id
    r = client.post(f"/api/v1/admin/studio/builds/{bid}/resume", headers=admin)
    assert r.status_code == 409 and r.json()["error"]["code"] == "no_game_folder"
    (studio / "games" / "games" / "fizz-party").mkdir(parents=True)
    r = client.post(f"/api/v1/admin/studio/builds/{bid}/resume", headers=admin)
    assert r.status_code == 200, r.text
    assert calls == {"gid": "fizz-party", "log": str(log), "resume_from": "Style and brief"}  # the lead's last reported step
    rooms = {x["key"]: x for x in r.json()["rooms"]}
    assert r.json()["status"] == "building" and rooms["scout"]["state"] == "done"  # finished rooms stay done
    assert client.post(f"/api/v1/admin/studio/builds/{bid}/resume", headers=admin).status_code == 409  # already building


def test_headless_runs_wait_for_slow_background_agents():
    assert builds.env()["CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS"] == "0"
    assert builds.command("claude", "x", "Checks")[2] == '/make-game requests/x.json resume from "Checks"'


def test_floor_shows_an_agent_the_lead_sent_back_as_working(tmp_path):
    restart = ev(type="system", subtype="task_started", tool_use_id="a7", subagent_type="qa-tester", description="QA: Fizz")
    late = write_by("a7", "D:/g/tests/x.spec.ts")  # its last actions can be logged after its "finished" event
    lines = LOG + [note("a4"), agent_call("a7", "qa-tester"), note("a7"), late]
    rooms = {r["key"]: r for r in floor.rooms(floor.read(_log(tmp_path, lines)), running=True, build_status="building")}
    assert rooms["qa"]["state"] == "done"  # stray late actions do not make a finished agent "working"
    lines = lines + [restart]
    rooms = {r["key"]: r for r in floor.rooms(floor.read(_log(tmp_path, lines)), running=True, build_status="building")}
    assert rooms["qa"]["state"] == "working"  # the lead sent it back: a new task_started
    rooms = {r["key"]: r for r in floor.rooms(floor.read(_log(tmp_path, lines + [note("a7")])), running=True, build_status="building")}
    assert rooms["qa"]["state"] == "done"


def test_working_lines_are_plain_words_and_the_lead_counts_the_busy_rooms(tmp_path):
    assert floor.friendly("Read", {"file_path": "D:/games/games/x/design/game-brief.md"}) == "reading the brief"
    assert floor.friendly("Read", {"file_path": "D:/AdForge/studio/styles/glass-jar.md"}) == "reading the style card"
    assert floor.friendly("Bash", {"command": "cd D:/games/games/x && npm run check 2>&1 | tail"}) == "running the checks"
    assert floor.friendly("Bash", {"command": "npm run shots"}) == "taking screenshots"
    assert floor.friendly("Write", {"file_path": "D:/g/src/game/play.ts"}) == "writing play.ts"
    assert floor._job("Rules job for Popcorn Panic") == "rules job"
    lines = LOG + [write_by("a4", "D:/g/assets/sprites/balloon.png"), agent_call("a5", "ui-programmer", "Style job for Fizz")]
    parsed = floor.read(_log(tmp_path, lines))
    rooms = floor.rooms(parsed, running=True, build_status="building")
    by = {r["key"]: r for r in rooms}
    assert by["artist"]["line"] == "writing a picture" and by["ui"]["line"] == "style job"
    lead = floor.lead(parsed, rooms, running=True, build_status="building")
    assert lead["state"] == "working" and lead["line"] == "2 rooms working at once" and lead["talking"] == ["Artist", "UI"]
    assert lead["step"] == "Style and brief"
    assert floor.lead(parsed, rooms, running=False, build_status="done")["line"] == "game shipped"
