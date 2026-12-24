"""Made-up Claude Code records, so tests and previews never touch real ones."""
import json
import time
from itertools import count
from datetime import datetime, timezone
from pathlib import Path


COUNTER = count()


def stamp(age):
    return datetime.fromtimestamp(time.time() - age, timezone.utc).isoformat().replace("+00:00", "Z")


def text(value):
    return {"type": "text", "text": value}


def tool(name, **values):
    return {"type": "tool_use", "id": name, "name": name, "input": values}


def user(age, content):
    return {"type": "user", "timestamp": stamp(age), "cwd": "/projects/sample-app",
            "message": {"role": "user", "content": content}}


def assistant(age, block, stop=None, usage=(200, 3000, 20000, 400), key=None, model="sample-model"):
    """usage: new input, written to cache, reused from cache, output. Lines of one message share a key."""
    names = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")
    return {"type": "assistant", "timestamp": stamp(age), "message": {
        "role": "assistant", "id": key or f"msg-{next(COUNTER)}", "model": model, "content": [block],
        "stop_reason": stop, "usage": dict(zip(names, usage))}}


def result(age, key, value="ok", error=False):
    return user(age, [{"type": "tool_result", "tool_use_id": key, "content": value, "is_error": error}])


def wasteful():
    """A session with habits the doctor should notice."""
    rows = [user(300, "Refactor the auth module and add tests")]
    for turn in range(6):       # the same unchanged file, read six times
        call = {**tool("Read", file_path="/projects/sample-app/src/auth.py"), "id": f"read-{turn}"}
        rows += [assistant(290 - turn, call, usage=(300, 6000, 160000, 500)), result(289 - turn, f"read-{turn}", "x" * 8000)]
    log = {**tool("Bash", command="cat build.log"), "id": "log"}
    return rows + [assistant(200, log, usage=(300, 9000, 170000, 300)), result(199, "log", "y" * 90000),
                   assistant(2, text("Now writing the tests."), usage=(300, 26000, 175000, 900))]


AGENTS = {
    "reading": ("Explore", "Find every login call", [
        user(80, "Find every call"), assistant(3, tool("Read", file_path="/projects/sample-app/src/auth.py"))]),
    "command": ("general-purpose", "Write unit tests", [
        user(60, "Write tests <img src=x onerror=alert(1)>"), assistant(5, tool("Bash", command="pytest -q"))]),
    "plan": ("Plan", "Plan the database move", [
        user(200, "Plan"), assistant(100, text("Plan ready: three steps."), "end_turn")]),
    "silent": ("reviewer", "Read old docs", [
        user(2000, "Docs"), assistant(1500, tool("WebFetch", url="https://example.com"))]),
    "interrupted": ("Explore", "Stopped by hand", [
        user(90, "x"), assistant(80, tool("Bash", command="sleep 9")),
        user(70, [text("[Request interrupted by user]")])]),
}


def write(root):
    """Write one session with five agents under root, and return the agents' folder."""
    folder = Path(root) / "sample-app" / "session" / "subagents"
    folder.mkdir(parents=True)
    lines = lambda rows: "".join(json.dumps(row) + "\n" for row in rows)
    (folder.parent.parent / "session.jsonl").write_text(
        lines(wasteful()), encoding="utf-8")
    for key, (kind, task, rows) in AGENTS.items():
        (folder / f"agent-{key}.jsonl").write_text(lines(rows), encoding="utf-8")
        (folder / f"agent-{key}.meta.json").write_text(
            json.dumps({"agentType": kind, "description": task}), encoding="utf-8")
    return folder


def tasks():
    """What the scheduled task connector would answer."""
    run = {"status": "ROUTINE_RUN_STATUS_SUCCEEDED", "fired_at": stamp(3600), "finished_at": stamp(3549)}
    base = {"derived_state": {"prompt": "Write a short summary of the open issues."}, "last_run": run}
    return {"has_more": False, "data": [
        {**base, "id": "one", "name": "Daily summary", "enabled": True, "next_run_at": stamp(-80000),
         "cron_expression": "CRON_TZ=Europe/London 0 7 * * 1-5"},
        {**base, "id": "two", "name": "Weekly tidy up", "enabled": False,
         "cron_expression": "CRON_TZ=Europe/London 45 16 * * 1,3,5"}]}
