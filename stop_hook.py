"""Stops a Claude Code session or agent that its owner fired on the dashboard.

Claude Code runs this before every tool call. It does nothing unless the dashboard has left a
stop request for that exact session or agent. A request works once and expires after 10 minutes.
"""
import json
import os
import re
import sys
import time
from pathlib import Path

STOPS = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "dashboard-stops"
EXPIRES = 600
WHY = "The owner stopped this work from the Claude agents dashboard."


def answer(call, folder=STOPS, now=None):
    """What to tell Claude Code about one tool call, or None to let it go ahead."""
    key = call.get("agent_id") or call.get("session_id")
    if not isinstance(key, str) or not re.fullmatch(r"[\w-]{1,80}", key):
        return None
    request = folder / key
    try:
        age = (now or time.time()) - request.stat().st_mtime
        request.unlink()                # one request stops one thing once
    except OSError:
        return None
    if age > EXPIRES:
        return None
    return {"continue": False, "stopReason": WHY, "hookSpecificOutput": {
        "hookEventName": "PreToolUse", "permissionDecision": "deny",
        "permissionDecisionReason": WHY}}


if __name__ == "__main__":
    try:
        reply = answer(json.loads(sys.stdin.buffer.read()))
    except Exception:                   # never get in the way of normal work
        reply = None
    if reply:
        print(json.dumps(reply))
