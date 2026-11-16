"""The run button's background job: `claude -p "/game-ideas run=<id> <focus>"` in the studio folder, its stream-json
output in the run folder (claude.log), and the readable feed made from it. One child process per run; Windows starts it
in its own process group and stops it with `taskkill /T /F` (the whole tree: agents, shells)."""
import glob
import json
import os
import re
import shutil
import subprocess
import threading
from pathlib import Path

from ...config import ROOT, get_settings, studio_env, venv_python

_procs: dict[int, subprocess.Popen] = {}  # pid -> process started by this server (polled, so it is reaped)
_lock = threading.Lock()
LOG_NAME = "claude.log"
LEAD = "research lead"
_FOCUS_OK = re.compile(r"[^\w\s,.'/+-]", re.UNICODE)


class JobError(RuntimeError):
    pass


def clean_focus(text: str | None) -> str:
    """Focus words go into a command line: letters, digits, spaces and plain punctuation only, at most 200 characters."""
    return " ".join(_FOCUS_OK.sub(" ", text or "").split())[:200]


def find_claude() -> str | None:
    """The Claude Code executable: CLAUDE_BIN if it is a file, else on PATH. npm's claude.cmd is resolved to the
    claude.exe it wraps (a .cmd would pass the prompt through cmd.exe), else the copy the Claude desktop app keeps."""
    cfg = get_settings().claude_bin
    if Path(cfg).is_file() and not cfg.lower().endswith((".cmd", ".bat")):
        return cfg
    for name in ([cfg + ".exe", cfg + ".cmd", cfg] if os.name == "nt" else [cfg]):
        found = shutil.which(name)
        if not found:
            continue
        if found.lower().endswith((".cmd", ".bat")):
            exe = Path(found).parent / "node_modules" / "@anthropic-ai" / "claude-code" / "bin" / "claude.exe"
            if exe.is_file():
                return str(exe)
            continue
        if os.name == "nt" and not found.lower().endswith(".exe"):
            continue  # a shell script shim; Windows cannot start it directly
        return found
    base = os.getenv("LOCALAPPDATA", "")
    cands = glob.glob(os.path.join(base, "Claude-Data", "*", "claude-code", "*", "*", "claude.exe")) if base else []
    cands.sort(key=os.path.getmtime)
    return cands[-1] if cands else None


def command(claude: str, run_id: str, focus: str) -> list[str]:
    s = get_settings()
    py = str(venv_python()).replace("\\", "/")
    script = str(ROOT / "backend" / "scripts" / "research.py").replace("\\", "/")
    # py= and r=: the exact commands allowed below, so the skill runs them as written on any computer
    prompt = f"/game-ideas run={run_id} py={py} r={script} {focus}".strip()
    # headless: the skill's own steps (the research script, ls) are allowed up front, or the run would stop at a prompt
    return [claude, "-p", prompt, "--output-format", "stream-json", "--verbose", "--model", s.research_model,
            "--permission-mode", "acceptEdits",
            "--allowedTools", f"Bash({py} {script} *)", "Bash(ls *)", "Read", "Write", "Agent",
            "--add-dir", str(ROOT).replace("\\", "/")]


def launch(run_id: str, focus: str, log: Path) -> int:
    claude = find_claude()
    if not claude:
        raise JobError("The Claude Code command line was not found (set CLAUDE_BIN)")
    cwd = Path(get_settings().studio_path)
    if not cwd.is_dir():
        raise JobError(f"The studio folder {cwd} does not exist")
    cmd = command(claude, run_id, focus)
    log.parent.mkdir(parents=True, exist_ok=True)
    flags = (subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW) if os.name == "nt" else 0
    with open(log, "wb") as out:
        out.write(f"$ claude -p \"{cmd[2]}\" (in {cwd})\n\n".encode())
        out.flush()
        proc = subprocess.Popen(cmd, cwd=cwd, env={**os.environ, **studio_env(), "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1",
                                                     "CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS": "0"}, stdout=out,
                                stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, creationflags=flags,
                                start_new_session=os.name != "nt")
    with _lock:
        _procs[proc.pid] = proc
    return proc.pid


def alive(pid: int | None) -> bool:
    if not pid:
        return False
    proc = _procs.get(pid)
    if proc is not None:
        return proc.poll() is None
    if os.name == "nt":
        import ctypes
        k32 = ctypes.windll.kernel32
        h = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        try:
            code = ctypes.c_ulong()
            return bool(k32.GetExitCodeProcess(h, ctypes.byref(code))) and code.value == 259  # STILL_ACTIVE
        finally:
            k32.CloseHandle(h)
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def exit_code(pid: int | None) -> int | None:
    proc = _procs.get(pid or 0)
    return proc.poll() if proc is not None else None


def stop(pid: int | None) -> None:
    if not pid or not alive(pid):
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
    else:
        import signal
        try:
            os.killpg(pid, signal.SIGKILL)
        except OSError:
            pass
    proc = _procs.get(pid)
    if proc is not None:
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()


# ---------- the readable feed ----------
def _short(s, n: int = 160) -> str:
    s = " ".join(str(s).split())
    return s if len(s) <= n else s[: n - 1] + "…"


def _name(path: str) -> str:
    parts = str(path).replace("\\", "/").rstrip("/").split("/")
    return "/".join(parts[-2:])


def _tool(name: str, inp: dict) -> str:
    if name == "Write":
        return f"wrote {_name(inp.get('file_path', ''))}"
    if name in ("Edit", "MultiEdit"):
        return f"edited {_name(inp.get('file_path', ''))}"
    if name == "Read":
        return f"read {_name(inp.get('file_path', ''))}"
    if name in ("Glob", "Grep"):
        return f"looked for {_short(inp.get('pattern', ''), 60)}"
    if name in ("Bash", "PowerShell"):
        cmd = inp.get("command", "")
        m = re.search(r"research\.py\s+(\w+)(?:\s+(\S+))?(?:\s+(\w+))?", cmd)
        if m:
            return f"research.py {m.group(1)}" + (f" {m.group(3)}" if m.group(1) == "status" and m.group(3) else "")
        return f"ran {_short(inp.get('description') or cmd, 120)}"
    if name == "Skill":
        return f"used the skill {inp.get('skill', '')}"
    return f"used {name}"


def read_feed(log: Path | str | None, limit: int = 60) -> dict:
    """{"lines": [readable strings], "finished": bool, "result": str, "cost_usd", "minutes", "error": bool}."""
    out = {"lines": [], "finished": False, "result": "", "cost_usd": None, "minutes": None, "error": False}
    if not log:
        return out
    try:
        raw_lines = Path(log).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return out
    agent_of: dict[str, str] = {}
    tool_of: dict[str, tuple[str, str]] = {}
    lines: list[str] = []
    for raw in raw_lines:
        raw = raw.strip()
        if not raw.startswith("{"):
            if raw and not raw.startswith("$") and len(lines) < 10_000:
                lines.append(f"output: {_short(raw, 200)}")  # an error printed before the JSON stream started
            continue
        try:
            ev = json.loads(raw)
        except ValueError:
            continue
        typ = ev.get("type")
        who = agent_of.get(ev.get("parent_tool_use_id") or "", LEAD)
        msg = ev.get("message") if isinstance(ev.get("message"), dict) else {}
        content = msg.get("content") if isinstance(msg.get("content"), list) else []
        if typ == "system" and ev.get("subtype") == "init":
            lines.append(f"{LEAD}: started ({ev.get('model', 'claude')})")
        elif typ == "assistant":
            for c in content:
                if c.get("type") == "text" and c.get("text", "").strip():
                    lines.append(f"{who}: {_short(c['text'], 220)}")
                elif c.get("type") == "tool_use":
                    name, inp = c.get("name", ""), c.get("input") or {}
                    tool_of[c.get("id", "")] = (who, name)
                    if name in ("Agent", "Task"):
                        label = inp.get("subagent_type") or inp.get("description") or "agent"
                        agent_of[c.get("id", "")] = label
                        lines.append(f"{label}: started: {_short(inp.get('description') or inp.get('prompt', ''), 140)}")
                    else:
                        lines.append(f"{who}: {_tool(name, inp)}")
        elif typ == "user":
            for c in content:
                if c.get("type") != "tool_result":
                    continue
                tid = c.get("tool_use_id", "")
                body = c.get("content")
                body = body if isinstance(body, str) else json.dumps(body)
                if tid in agent_of:
                    if "agent launched" in body.lower():
                        continue
                    lines.append(f"{agent_of[tid]}: " + ("stopped with an error" if c.get("is_error") else "finished"))
                elif c.get("is_error"):
                    w, name = tool_of.get(tid, (who, "a tool"))
                    lines.append(f"{w}: error: {name} did not work: {_short(body, 140)}")
        elif typ == "system" and ev.get("subtype") == "task_notification" and ev.get("tool_use_id") in agent_of:
            label = agent_of[ev["tool_use_id"]]
            lines.append(f"{label}: " + ("finished" if ev.get("status") == "completed" else f"ended: {ev.get('status', 'stopped')}"))
        elif typ == "result":
            out["finished"] = True
            out["error"] = bool(ev.get("is_error")) or ev.get("subtype") not in (None, "success")
            out["result"] = _short(ev.get("result", ""), 600)
            if isinstance(ev.get("total_cost_usd"), (int, float)):
                out["cost_usd"] = float(ev["total_cost_usd"])
            if isinstance(ev.get("duration_ms"), (int, float)):
                out["minutes"] = round(ev["duration_ms"] / 60000, 1)
            lines.append(f"{LEAD}: " + ("ended with an error" if out["error"] else "finished") +
                         (f" ({out['minutes']} min)" if out["minutes"] is not None else ""))
    out["lines"] = lines[-limit:]
    return out

