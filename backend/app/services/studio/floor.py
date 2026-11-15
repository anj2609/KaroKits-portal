"""The factory floor (docs/studio-spec.md §3): one room per studio agent, read from a build's stream-json log.

Each room is waiting, working, done or failed, with one short line: what the agent is doing right now (its latest
progress note) or, when it is done, what it made. Nothing is guessed: a room only moves when the log says so.

The lead starts agents with the Agent tool (in the background: `task_started` / `task_progress` /
`task_notification` events carry the agent's tool_use id); an agent's own tool calls carry that id as
`parent_tool_use_id`, which is how its written files are counted. The Ship room is the lead's own ship script.
"""
import json
import re
from pathlib import Path

# (key, name on the floor, studio agent). Order = the build's order.
ROOMS = [
    ("scout", "Scout", "style-scout"),
    ("designer", "Designer", "game-designer"),
    ("gameplay", "Gameplay", "gameplay-programmer"),
    ("artist", "Artist", "technical-artist"),
    ("ui", "UI", "ui-programmer"),
    ("qa", "QA", "qa-tester"),
    ("ship", "Ship", None),
]
_BY_AGENT = {a: k for k, _, a in ROOMS if a}
_FAILED = ("failed", "killed", "stopped", "error")
_SHIP = re.compile(r"ship-hub-game\.mjs")
_CHECK = re.compile(r"npm run check")
_STEP = re.compile(r"studio-status\.mjs\s+\S+\s+(\w+)(?:.*?--step\s+\"([^\"]*)\")?")
LINE_MAX = 44


def _short(s: str, n: int = LINE_MAX) -> str:
    s = " ".join(str(s or "").replace("\\", "/").split())
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


def _plural(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"


class _Task:
    __slots__ = ("room", "state", "last", "files", "tools", "job")

    def __init__(self, room: str, job: str = ""):
        self.room, self.state, self.last, self.files, self.tools, self.job = room, "working", "", set(), 0, job


_NAMED = {"game-brief.md": "the brief", "kit.md": "the kit guide", "hub-rules.md": "the hub rules", "index.md": "the index",
          "check.log": "the check log", "sheet.png": "the screenshots"}


def _thing(path: str) -> str:
    p = str(path or "").replace("\\", "/")
    base = p.rsplit("/", 1)[-1]
    low = base.lower()
    if "/styles/" in p.lower() and low.endswith(".md") and low != "index.md":
        return "the style card"
    if low in _NAMED:
        return _NAMED[low]
    if low.endswith((".png", ".jpg", ".webp")):
        return "a picture"
    return base or "a file"


def friendly(name: str, inp: dict) -> str:
    """What one tool call means, in a few plain words for the floor ("reading the brief", "running the checks")."""
    if name == "Read":
        return f"reading {_thing(inp.get('file_path', ''))}"
    if name in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
        return f"writing {_thing(inp.get('file_path', ''))}"
    if name in ("Glob", "Grep"):
        return "looking through the code"
    if name in ("WebSearch", "WebFetch"):
        return "looking at references"
    if name == "SendMessage":
        return "messaging an agent"
    if name in ("Agent", "Task"):
        return "starting an agent"
    if name in ("Bash", "PowerShell"):
        cmd = str(inp.get("command", "")).lower()
        for needle, words in (("npm run check", "running the checks"), ("npm run shots", "taking screenshots"),
                              ("ship-hub-game", "shipping the game"), ("new-hub-game", "setting up the game folder"),
                              ("studio-status", "reporting progress"), ("npm ci", "installing packages"),
                              ("npm install", "installing packages"), ("tsc", "type-checking"), ("playwright", "running the tests"),
                              ("vitest", "running the tests"), ("npm test", "running the tests")):
            if needle in cmd:
                return words
        d = " ".join(str(inp.get("description") or "").split())
        return _short(d[:1].lower() + d[1:], 36) if d else "running a command"
    return "working"


def _job(desc: str) -> str:
    """An agent's job title without the game's name ("Rules job for Pop Rush" -> "rules job")."""
    d = re.sub(r"\s+for\s+.+$", "", " ".join(str(desc or "").split()))
    return _short(d[:1].lower() + d[1:], 36) if d else ""


def read(log: Path | str | None) -> dict:
    """Everything the floor needs from one log: per-room tasks, the ship and check results, the lead's step."""
    tasks: dict[str, _Task] = {}
    out = {"tasks": tasks, "ship": None, "check": None, "step": None, "results": 0, "error": False, "cost_usd": None,
           "minutes": None, "result": "", "lead_last": ""}
    if not log:
        return out
    try:
        raw_lines = Path(log).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return out
    lead_bash: dict[str, str] = {}  # tool_use id -> "ship" | "check"
    for raw in raw_lines:
        if not raw.startswith("{"):
            continue
        try:
            ev = json.loads(raw)
        except ValueError:
            continue
        typ, sub = ev.get("type"), ev.get("subtype")
        parent = ev.get("parent_tool_use_id")
        content = ev["message"].get("content") if isinstance(ev.get("message"), dict) else None
        content = content if isinstance(content, list) else []
        if typ == "assistant":
            for c in content:
                if c.get("type") != "tool_use":
                    continue
                name, inp, tid = c.get("name", ""), c.get("input") or {}, c.get("id", "")
                if parent:
                    t = tasks.get(parent)
                    if t is not None:
                        t.tools += 1
                        t.last = friendly(name, inp)
                        if name in ("Write", "Edit", "MultiEdit", "NotebookEdit") and inp.get("file_path"):
                            t.files.add(str(inp["file_path"]).replace("\\", "/").lower())
                    continue
                out["lead_last"] = friendly(name, inp)
                if name in ("Agent", "Task") and inp.get("subagent_type") in _BY_AGENT:
                    tasks.setdefault(tid, _Task(_BY_AGENT[inp["subagent_type"]], _job(inp.get("description", ""))))
                elif name in ("Bash", "PowerShell"):
                    cmd = str(inp.get("command", ""))
                    if _SHIP.search(cmd):
                        lead_bash[tid] = "ship"
                        out["ship"] = "working"
                    elif _CHECK.search(cmd):
                        lead_bash[tid] = "check"
                    for m in _STEP.finditer(cmd):
                        out["step"] = m.group(2) if m.group(2) else out["step"]
        elif typ == "user" and not parent:
            for c in content:
                if c.get("type") != "tool_result":
                    continue
                tid = c.get("tool_use_id", "")
                body = c.get("content")
                body = body if isinstance(body, str) else json.dumps(body)
                if tid in lead_bash:
                    ok = not c.get("is_error")
                    if lead_bash[tid] == "ship":
                        out["ship"] = "done" if ok else "failed"
                    else:
                        out["check"] = "passed" if ok else "failed"
                elif tid in tasks and "launched" not in body.lower()[:200]:
                    tasks[tid].state = "failed" if c.get("is_error") else "done"  # a foreground agent's report
        elif typ == "system" and sub == "task_started" and ev.get("subagent_type") in _BY_AGENT:
            t = tasks.setdefault(ev.get("tool_use_id", ""), _Task(_BY_AGENT[ev["subagent_type"]], _job(ev.get("description", ""))))
            t.state = "working"  # started, or sent back by the lead (SendMessage): a restart is its own task_started
        elif typ == "system" and sub == "task_progress" and ev.get("tool_use_id") in tasks:
            t = tasks[ev["tool_use_id"]]
            t.tools = max(t.tools, int((ev.get("usage") or {}).get("tool_uses") or 0))
        elif typ == "system" and sub == "task_notification" and ev.get("tool_use_id") in tasks:
            st = str(ev.get("status") or "")
            tasks[ev["tool_use_id"]].state = "done" if st == "completed" else "failed" if st in _FAILED else tasks[ev["tool_use_id"]].state
        elif typ == "result":
            out["results"] += 1
            out["error"] = bool(ev.get("is_error")) or sub not in (None, "success")
            out["result"] = _short(ev.get("result", ""), 600)
            if isinstance(ev.get("total_cost_usd"), (int, float)):
                out["cost_usd"] = round(float(ev["total_cost_usd"]), 2)  # a running total for the whole session
            if isinstance(ev.get("duration_ms"), (int, float)):
                out["minutes"] = round((out["minutes"] or 0) + ev["duration_ms"] / 60000, 1)
    return out


def _done_line(key: str, files: set[str], facts: dict) -> str:
    if key == "scout":
        return "style card written" if any("/styles/" in f for f in files) else "look picked"
    if key == "designer":
        return "game brief written" if any(f.endswith("game-brief.md") for f in files) else "game plan written"
    if key == "artist" and facts.get("pictures"):
        return f"{_plural(facts['pictures'], 'picture')} drawn"
    if key == "qa" and facts.get("check"):
        return "checks passed" if facts["check"] == "passed" else "checks failed"
    if key == "ship":
        return "in the hub"
    return f"{_plural(len(files), 'file')} written" if files else "done"


def rooms(parsed: dict, *, running: bool, build_status: str, facts: dict | None = None) -> list[dict]:
    """The seven rooms, in order: {key, name, step, agent, state, line, runs}. facts may carry `pictures` (sprites
    in the game folder). When the build is no longer running, a room still marked working is closed: done if the
    build finished, else stopped."""
    facts = {**(facts or {}), "check": parsed.get("check")}
    by_room: dict[str, list[_Task]] = {}
    for t in parsed["tasks"].values():
        by_room.setdefault(t.room, []).append(t)
    out = []
    for i, (key, name, agent) in enumerate(ROOMS, 1):
        if key == "ship":
            st = parsed.get("ship") or "waiting"
            line = {"waiting": "waiting", "working": "packing the game", "done": "in the hub", "failed": "ship failed"}[st]
            if st == "working" and not running:
                st, line = ("done", "in the hub") if build_status == "done" else ("failed", "stopped")
            out.append({"key": key, "name": name, "step": i, "agent": None, "state": st, "line": line, "runs": 1 if st != "waiting" else 0})
            continue
        ts = by_room.get(key, [])
        files = set().union(*(t.files for t in ts)) if ts else set()
        if not ts:
            st, line = "waiting", "waiting"
        elif any(t.state == "working" for t in ts):
            cur = [t for t in ts if t.state == "working"][-1]
            st, line = "working", cur.last or cur.job or "starting"
            if not running:
                st, line = ("done", _done_line(key, files, facts)) if build_status == "done" else ("failed", "stopped")
        elif ts[-1].state == "failed":
            st, line = "failed", "stopped with an error"
        else:
            st, line = "done", _done_line(key, files, facts)
        out.append({"key": key, "name": name, "step": i, "agent": agent, "state": st, "line": line, "runs": len(ts)})
    return out


def lead(parsed: dict, rooms_: list[dict], *, running: bool, build_status: str) -> dict:
    """The lead's room in the middle of the floor: {state, line, step, talking}. talking = the rooms working now."""
    working = [r["name"] for r in rooms_ if r["state"] == "working"]
    if running:
        state = "working"
        line = (f"{len(working)} rooms working at once" if len(working) > 1 else
                f"waiting on {working[0]}" if working else parsed.get("lead_last") or "starting")
    else:
        state = {"done": "done", "failed": "failed", "stopped": "failed"}.get(build_status, "waiting")
        line = {"done": "game shipped", "failed": "build stopped", "waiting": "waiting"}[state]
    return {"state": state, "line": _short(line), "step": parsed.get("step") or "", "talking": working}
