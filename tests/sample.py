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


def user(age, content, project="sample-app"):
    return {"type": "user", "timestamp": stamp(age), "cwd": f"/projects/{project}",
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
        rows += [assistant(290 - turn, call, usage=(300, 6000, 270000, 500)), result(289 - turn, f"read-{turn}", "x" * 30000)]
    for turn in range(30):      # a long conversation, so every small step re-reads a lot
        rows.append(assistant(280 - turn, text("Looking further."), usage=(300, 1000, 290000, 200)))
    log = {**tool("Bash", command="cat build.log"), "id": "log"}
    return rows + [assistant(200, log, usage=(300, 9000, 300000, 300)), result(199, "log", "y" * 200000),
                   assistant(2, text("Now writing the tests."), usage=(300, 26000, 305000, 900))]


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


def report(folder="/projects/sample-app"):
    """What /project-doctor would have written about a project."""
    both = lambda zh, en: {"zh": zh, "en": en}
    return {"folder": folder, "project": "sample-app", "kind": "code", "updated": stamp(86400),
            "headline": both("測試要行 40 秒，拖慢每一步。", "Tests take 40 seconds and slow every step."),
            "next": both("將測試分開同時行。", "Run the tests in parallel."),
            "tips": [{"title": both("同時行測試", "Run tests in parallel"),
                      "why": both("每次改完都要等。", "Every change waits for them."),
                      "do": both("加 -n auto。", "Add -n auto."), "gain": both("40 秒變 9 秒。", "40 seconds became 9."),
                      "proof": "measured", "done": False,
                      "sources": [{"title": "Made-up guide", "url": "https://example.com/guide", "date": "2026-01"},
                                  {"title": "Bad link", "url": "javascript:alert(1)"}]},
                     {"title": both("加 lint <b>規則</b>", "Add a lint <b>rule</b>"), "proof": "sure", "done": True}]}


def write_report(root, data, name="sample-app"):
    folder = Path(root).parent / "doctor"
    folder.mkdir(exist_ok=True)
    (folder / f"{name}.json").write_text(json.dumps(data), encoding="utf-8")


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


def write_other(root):
    """Two more projects: one session working alone, and one that finished with an agent."""
    dump = lambda path, rows: path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    game, notes = Path(root) / "sample-game", Path(root) / "sample-notes" / "two" / "subagents"
    game.mkdir(parents=True)
    notes.mkdir(parents=True)
    dump(game / "one.jsonl", [user(90, "Add a high score table", "sample-game"),
                              assistant(4, tool("Edit", file_path="/projects/sample-game/score.py"))])
    dump(notes.parent.parent / "two.jsonl", [user(9000, "Sort my notes by topic", "sample-notes"),
                                             assistant(8000, text("All sorted."), "end_turn")])
    dump(notes / "agent-sort.jsonl", [user(8900, "Read the notes", "sample-notes"),
                                      assistant(8100, text("Six topics found."), "end_turn")])


def write_resting(root):
    """One boss who stopped three days ago and one who stopped two months ago. Their files are new, as after an update."""
    for name, task, days in (("album", "Sort the photo album", 3), ("camp", "Apply for summer camp", 60)):
        folder = Path(root) / f"sample-{name}"
        folder.mkdir(parents=True)
        rows = [user(days * 86400 + 60, task, f"sample-{name}"), assistant(days * 86400, text("Done."), "end_turn")]
        (folder / f"{name}.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


def tasks():
    """What the scheduled task connector would answer."""
    run = {"status": "ROUTINE_RUN_STATUS_SUCCEEDED", "fired_at": stamp(3600), "finished_at": stamp(3549)}
    base = {"derived_state": {"prompt": "Write a short summary of the open issues."}, "last_run": run}
    past = lambda days: {**run, "fired_at": stamp(days * 86400), "finished_at": stamp(days * 86400 - 51)}
    return {"has_more": False, "data": [
        {**base, "id": "task-one", "name": "Daily summary", "enabled": True, "next_run_at": stamp(-80000),
         "cron_expression": "CRON_TZ=Europe/London 0 7 * * 1-5"},
        {**base, "id": "task-two", "name": "Weekly tidy up", "enabled": False, "last_run": past(20),
         "cron_expression": "CRON_TZ=Europe/London 30 18 * * 2,4"},
        {**base, "id": "task-three", "name": "Monthly backup", "enabled": True, "last_run": past(12),
         "next_run_at": stamp(-18 * 86400), "cron_expression": "0 9 1 * *"},
        {**base, "id": "task-four", "name": "Remind me once", "enabled": False, "last_run": past(2),
         "run_once_at": stamp(2 * 86400), "ended_reason": "run_once_fired"}]}


def checkins():
    """What claude.ai chats would have written into the artifact's database."""
    return [
        {"id": "website", "name": "Design the club website", "project": "claude.ai", "status": "running",
         "started": stamp(1500), "updated": stamp(20), "job": "write", "doing": "Writing the sign-up page",
         "agents": [{"type": "Explore", "task": "Compare three calendar layouts", "status": "running",
                     "job": "web", "doing": "Reading a layout guide"},
                    {"type": "claude", "task": "Check the colours for contrast", "status": "done",
                     "result": "All text passes."}]},
        {"id": "silent", "name": "Plan the picnic", "project": "claude.ai", "status": "running",
         "started": stamp(90000), "updated": stamp(80000), "agents": [
             {"type": "claude", "task": "List rainy day ideas", "status": "running"}]},
        {"id": "broken", "name": "<b>Odd</b> data", "status": "done", "updated": stamp(200000),
         "result": "Finished.", "agents": "none"},
        {"id": "old", "name": "Older than a week", "status": "done", "updated": stamp(900000), "agents": []}]


def write_needs(root, resets=1800):
    """One session waiting for an answer, and one that hit the usage limit an hour ago."""
    ask = [user(400, "Choose a layout", "sample-notes"),
           assistant(120, tool("AskUserQuestion", questions=[]), usage=(300, 9000, 40000, 700))]
    hit = {**assistant(3700, text("You've hit your limit"), usage=(0, 0, 0, 0), model="<synthetic>"),
           "error": "rate_limit", "isApiErrorMessage": True,
           "quotaLimits": {"rateLimitType": "five_hour", "resetsAt": time.time() + resets}}
    full = [user(9000, "Tidy the old notes", "sample-notes"),
            assistant(7200, text("Working through them."), usage=(5000, 90000, 60000, 25000)), hit]
    folder = Path(root) / "sample-notes"
    folder.mkdir(parents=True, exist_ok=True)
    for name, rows in (("asking", ask), ("limited", full)):
        (folder / f"{name}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
