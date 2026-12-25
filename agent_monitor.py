#!/usr/bin/env python3
"""Krilltown: the monitor that reads Claude Code's records.

Run:   python3 agent_monitor.py
Opens: http://127.0.0.1:8787

Feed the dashboard in the Claude app too (Claude desktop app):
       python3 agent_monitor.py --setup     then restart the Claude app

Reads (never writes) the transcripts Claude Code keeps in ~/.claude/projects.
Standard library only. Serves to this computer only.
"""
import argparse
import contextlib
import json
import os
import re
import shutil
import sys
import threading
import time
import urllib.request
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

try:
    import fcntl
    msvcrt = None
except ImportError:         # Windows
    import msvcrt

try:
    import stop_hook
except ImportError:         # someone copied only this file: everything works except really stopping work
    stop_hook = None

STALE_AFTER = 600    # unfinished but silent this many seconds: "quiet"
SETTLE_AFTER = 30    # last entry is plain text and silent this long: "done"

# The doctor shrimp's rules of thumb. Token counts are exact; these limits are judgement calls.
LONG_CONTEXT = 200_000   # tokens in a conversation from which shortening it can pay off
SHORTENED = 70_000       # about what is left of it afterwards, instructions and tools included
SUMMARY = 5_000          # about what Claude writes to shorten it
LOST = 20_000            # fewer new tokens than this are a trifle
WORTH = 5                # percent of the usage; whatever would save less is not worth a mention
BIG_RESULT = 40_000      # characters from one tool call, roughly 10,000 tokens
CHARS_PER_TOKEN = 4      # rough, only used to estimate savings
SERVER_NAME = "agent-monitor"
VERSION = "0.14.0"
LIMIT_WINDOW = 5         # hours; Claude's shorter usage limit runs over five
ASKING = {"AskUserQuestion", "ExitPlanMode"}                    # these wait for a person
QUICK = {"Read", "Edit", "Write", "NotebookEdit", "Glob", "Grep"}   # done in seconds once allowed
WAITED = 45              # a quick tool silent this long is probably waiting for permission
READ_FOR = 2             # seconds spent on old records in one go, so a long history cannot block the page
# Dollars for a million tokens of input, and the share of it for reading them back from the cache, from
# https://platform.claude.com/docs/en/about-claude/pricing on 2026-12-25. They only weigh one kind of
# token against another, since a long conversation re-reads far more than it adds. Nobody sees a price.
PRICES = [(re.compile(name), price, reread) for name, price, reread in (
    ("haiku-5", .1, .1), ("haiku", 1, .1), ("sonnet-5-[5-9]", 2, .05), ("sonnet-5", 2, .1), ("sonnet", 3, .1),
    ("opus-5-[5-9]", 4, .05), ("opus", 5, .1), ("(fable|mythos)-5-[2-9]", 8, .025),
    ("(fable|mythos)-5-1", 10, .025), ("fable|mythos", 10, .1))]
NEW_MODEL = (4, .05)     # for a model that is not in the list
OUTPUT, KEPT, KEPT_LONG = 5, 1.25, 2    # writing, and saving to the cache for 5 minutes or an hour, against input
MAX_CHOICES = 800    # who was fired, stars and so on, kept in one small file
MAX_ANSWERS = 300    # what came of single runs, counted apart so that they never push out a choice
MAX_SESSIONS = 60    # newest sessions sent to the dashboard
REST_AFTER = 24      # hours without news before a boss leaves the office and goes home
MAX_RESTING = 200    # projects at home or under the ice sent to the dashboard, newest first
MAX_PROJECTS = 500   # projects remembered after Claude Code has deleted their conversations

# Which breed of doctor shrimp a project gets, judged from the files and tools it uses.
KINDS = {
    "web": "html css scss less jsx tsx vue svelte astro",
    "code": "py js mjs ts java c cc cpp h hpp cs go rs rb php swift kt sh bat ps1 sql sv v ino toml lock",
    "data": "csv tsv xls xlsx parquet ipynb feather sav",
    "writing": "md txt doc docx pdf ppt pptx tex rtf",
}
KIND_OF = {ending: kind for kind, endings in KINDS.items() for ending in endings.split()}
WEIGHT = {"code": 2, "web": 2, "data": 2, "writing": 1, "research": 1}   # most projects hold some notes
MAX_REPORTS = 100
MAX_REPORT_SIZE = 100_000

ACTIONS = {
    "Read": ("讀緊", "file_path"), "Edit": ("改緊", "file_path"),
    "Write": ("寫緊", "file_path"), "NotebookEdit": ("改緊", "notebook_path"),
    "Bash": ("行緊指令", "command"), "PowerShell": ("行緊指令", "command"),
    "Grep": ("搜尋緊", "pattern"), "Glob": ("搵緊檔案", "pattern"),
    "WebFetch": ("睇緊網頁", "url"), "WebSearch": ("上網搵緊", "query"),
    "Agent": ("開緊新 agent", "description"), "Task": ("開緊新 agent", "description"),
    "Skill": ("用緊 skill", "skill"),
}


# Notes the app puts before what a person, or another session, wrote.
NOTES = re.compile(r"\A(?:\s*<system-reminder>.*?</system-reminder>\s*)+", re.S)
LEAD = re.compile(r"\A(?:Spoken on a voice call[^:\n]*:\s*|Background \(from the session.*?\n\nTask:\s*)", re.S)
MAX_TASKS = 12       # newest pieces of work listed in a boss's report


def gist(text, limit=140):
    """The first sentence of an answer that says something: no markdown, headings or greetings."""
    short = ""
    for line in str(text or "").splitlines():
        if line.lstrip().startswith("#"):
            continue
        line = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", line)
        line = re.sub(r"^[\s>*\-|]+|^\d+\.\s|[*`]+", "", line).strip()
        for part in re.split(r"(?<=[。！？])|(?<=[.!?])\s", line):
            if len(part) >= 8 and not part.endswith((":", "：")):
                return clip(part, limit)
            short = short or part
    return clip(short, limit)


def clip(value, limit=220):
    text = " ".join(str(value or "").split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def main_folder(folder):
    """The project's own folder, with forward slashes. A worktree counts as its main project."""
    return str(folder or "").replace("\\", "/").split("/.claude/worktrees/")[0].rstrip("/")


def project_name(folder):
    return main_folder(folder).split("/")[-1] or "?"


def is_scratch(folder):
    """A throwaway folder the desktop app made, whose name says nothing about the work."""
    return "/scratch-workspaces/" in str(folder or "").replace("\\", "/")


def folder_key(folder):
    """One spelling per project folder, so a doctor's report finds its project."""
    return main_folder(folder).lower()


def labels(folders):
    """A name for each folder: the last part of its path, and as much before it as tells two of them apart."""
    parts = {folder_key(f): main_folder(f).split("/") for f in folders}
    names, size = {key: path[-1] or "?" for key, path in parts.items()}, 1
    while size < 9 and len(set(names.values())) < len(names):
        size, seen = size + 1, list(names.values())
        names = {key: "/".join(filter(None, parts[key][-size:])) if seen.count(name) > 1 else name
                 for key, name in names.items()}
    return names


def endings(text):
    return {KIND_OF[e] for e in re.findall(r"\.([a-z0-9]{1,7})\b", str(text or "").lower()) if e in KIND_OF}


def breed(marks):
    scores = {kind: marks.get(kind, 0) * weight for kind, weight in WEIGHT.items()}
    best = max(scores, key=scores.get)
    return best if scores[best] else "general"


def both(value, limit=300):
    """Text in both languages. Plain text stands for both."""
    value = value if isinstance(value, dict) else {"zh": value, "en": value}
    zh, en = (value.get(k) if isinstance(value.get(k), str) else "" for k in ("zh", "en"))
    return {"zh": clip(zh or en, limit), "en": clip(en or zh, limit)}


def clean_report(data):
    """Keep only the expected parts of a project doctor's report. None if it is not one."""
    if not isinstance(data, dict) or not isinstance(data.get("folder"), str) or not data["folder"]:
        return None
    tips = []
    for tip in data.get("tips") if isinstance(data.get("tips"), list) else []:
        if not isinstance(tip, dict):
            continue
        links = tip.get("sources") if isinstance(tip.get("sources"), list) else []
        tips.append({
            **{key: both(tip.get(key)) for key in ("title", "why", "do", "gain")},
            "proof": tip.get("proof") if tip.get("proof") in ("measured", "cited", "guess") else "guess",
            "done": tip.get("done") is True,
            "sources": [{"title": clip(x.get("title") or x["url"], 140), "url": x["url"][:500],
                         "date": clip(x.get("date"), 20)}
                        for x in links if isinstance(x, dict) and str(x.get("url")).startswith("https://")][:4]})
    return {"folder": data["folder"], "project": clip(data.get("project") or project_name(data["folder"]), 80),
            "kind": data.get("kind") if data.get("kind") in WEIGHT else None,
            "updated": parse_time(data.get("updated")), "headline": both(data.get("headline"), 160),
            "next": both(data.get("next"), 160), "tips": tips[:5]}


def price(model):
    return next(((cost, reread) for name, cost, reread in PRICES if name.search(model)), NEW_MODEL)


def parse_time(value):
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
    except (AttributeError, ValueError):
        return None


def describe(name, tool_input):
    tool_input = tool_input if isinstance(tool_input, dict) else {}
    verb, key = ACTIONS.get(name, ("用緊 " + str(name), None))
    detail = tool_input.get(key) if key else tool_input.get("description")
    if key in ("file_path", "notebook_path") and detail:
        detail = "/".join(str(detail).replace("\\", "/").split("/")[-2:])
    return {"verb": verb, "detail": clip(detail, 160)}


def clean_choices(table):
    """Choices as {key: [when in ms, value]}. Pages send these, so keep only what has the right shape."""
    latest, kept = (time.time() + 86400) * 1000, {}
    for key, entry in table.items() if isinstance(table, dict) else ():
        if not re.fullmatch(r"(?s)[fprlntd]:.{1,300}", key) or not isinstance(entry, list) or len(entry) != 2:
            continue
        at, value = entry
        if type(at) not in (int, float) or not 0 < at < latest or at % 1 or not isinstance(value, (dict, str, type(None))):
            continue
        try:
            if len(json.dumps([key, value], ensure_ascii=False).encode()) <= 6000:
                kept[key] = [int(at), value]
        except (ValueError, RecursionError):    # half a character, or nested without end
            continue
    newest = sorted(kept.items(), key=lambda item: (-item[1][0], item[0]))
    runs = [item for item in newest if re.match(r"(?s)d:.*\|", item[0])]
    return dict([item for item in newest if item not in runs][:MAX_CHOICES] + runs[:MAX_ANSWERS])


class Transcript:
    """Follows one .jsonl file, parsing only what was added since last time."""

    def __init__(self, path):
        self.path = path
        self.reset()

    def reset(self):
        self.offset = 0
        self.started = self.last = None
        self.prompt = self.cwd = self.model = self.text = self.title = ""
        self.marks = {}      # kind of work -> how often it was seen
        self.hours = {}      # hour since 1970 -> steps taken in it
        self.spent = {}      # hour since 1970 -> new tokens used in it
        self.load = {}       # hour since 1970 -> all tokens used in it, weighed by price
        self.did = {}        # hour since 1970 -> tools used in it
        self.edits = {}      # tool call -> the file it is changing
        self.changed = {}    # file -> the last hour it was changed in
        self.jobs = []       # one entry for each request: what was asked, what came of it, what it took
        self.limits = []     # (when, which limit, when it resets) for each time a limit was hit
        self.waits = {}      # unfinished tool call id -> tool name
        self.pending = {}
        self.recent = []
        self.tools = 0
        self.usage = {}      # message id -> token counts; one message can fill several lines
        self.context = self.peak = 0
        self.cost = NEW_MODEL[0]
        self.steps = []      # for each message: (size of the conversation, was it just shortened, price, re-read share)
        self.packed = False  # shortened since the last message
        self.spoke = None    # when the last message came
        self.lost = []       # (tokens saved to the cache again, what of that could be avoided, weighed)
        self.calls = {}      # tool call id -> (tool, detail, part of a file that is read, command)
        self.reads = {}      # file -> {part: what it said} since it last changed
        self.repeats = {}    # file -> times read again although it said the same
        self.commands = {}   # command -> times it failed
        self.wasted = 0      # characters returned by repeated reads
        self.big = []        # (characters, tool, detail)
        self.failed = 0
        self.end = None      # "done", "stopped", "text" or None

    def update(self):
        size = self.path.stat().st_size
        if size < self.offset:
            self.reset()
        if size == self.offset:
            return
        with self.path.open("rb") as handle:
            handle.seek(self.offset)
            data = handle.read()
        cut = data.rfind(b"\n") + 1      # leave a half-written line for later
        self.offset += cut
        for line in data[:cut].splitlines():
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if isinstance(entry, dict):
                self.feed(entry)

    def feed(self, entry):
        stamp = parse_time(entry.get("timestamp"))
        if stamp:
            self.started = self.started or stamp
            self.last = stamp
        if entry.get("cwd") and (not self.cwd or is_scratch(self.cwd)):
            self.cwd = entry["cwd"]     # a session can move from a throwaway folder to a real one
        title = entry.get("customTitle") or entry.get("aiTitle")
        if isinstance(title, str) and title.strip():
            self.title = clip(title, 120)
        if entry.get("subtype") == "compact_boundary":
            self.packed = True
            self.reads.clear()          # Claude no longer knows what they said
        kind = entry.get("type")
        message = entry.get("message")
        if kind not in ("user", "assistant") or not isinstance(message, dict):
            return
        content = message.get("content")
        blocks = [{"type": "text", "text": content}] if isinstance(content, str) else content
        blocks = [b for b in blocks or [] if isinstance(b, dict)]
        if kind == "user":
            self.end = None
            for block in blocks:
                if block.get("type") == "tool_result":
                    self.pending.pop(block.get("tool_use_id"), None)
                    self.waits.pop(block.get("tool_use_id"), None)
                    self.result(block)
                elif block.get("type") == "text":
                    text = NOTES.sub("", block.get("text") or "")
                    if text.startswith("[Request interrupted"):
                        self.pending.clear()
                        self.waits.clear()
                        self.end = "stopped"
                    elif text.strip() and not text.startswith(("<", "[SYSTEM")) and not (
                            entry.get("isMeta") or entry.get("isCompactSummary")):
                        text = LEAD.sub("", text)
                        self.prompt = self.prompt or clip(text, 600)
                        self.jobs.append({"at": stamp or self.last or 0, "ask": clip(text, 120), "result": "",
                                          "tokens": 0, "actions": 0, "files": set()})
            return
        if stamp:
            self.hours[int(stamp // 3600)] = self.hours.get(int(stamp // 3600), 0) + 1
        if message.get("model") != "<synthetic>":
            self.model = message.get("model") or self.model
            self.count(message, int((stamp or 0) // 3600), stamp)
        for block in blocks:
            if block.get("type") == "tool_use":
                action = describe(block.get("name"), block.get("input"))
                self.call(block, action["detail"])
                self.pending[block.get("id")] = action
                self.waits[block.get("id")] = block.get("name")
                self.recent = (self.recent + [action])[-6:]
                self.tools += 1
                hour = int((stamp or 0) // 3600)
                self.did[hour] = self.did.get(hour, 0) + 1
                if self.jobs:
                    self.jobs[-1]["actions"] += 1
                self.end = None
            elif block.get("type") == "text" and block.get("text", "").strip():
                self.text = clip(block["text"], 400)
                if self.jobs:
                    self.jobs[-1]["result"] = gist(block["text"])
                self.end = "text"
        if message.get("stop_reason") == "end_turn":
            self.end = "done"
        if entry.get("error") == "rate_limit" and stamp:
            quota = entry.get("quotaLimits") if isinstance(entry.get("quotaLimits"), dict) else {}
            resets = quota.get("resetsAt")
            self.limits.append((stamp, str(quota.get("rateLimitType") or ""),
                                resets if isinstance(resets, (int, float)) else None))
            self.end = "stopped"

    def count(self, message, hour, stamp):
        usage = message.get("usage")
        if not isinstance(usage, dict):
            return
        number = lambda key: usage[key] if isinstance(usage.get(key), int) else 0
        new, written, reused = (number(k) for k in (
            "input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
        key, size = message.get("id") or len(self.usage), new + written + reused
        fresh, old = new + written + number("output_tokens"), self.usage.get(key)
        fresh -= old[0] + old[1] + old[3] if old else 0
        self.spent[hour] = self.spent.get(hour, 0) + fresh
        if self.jobs:
            self.jobs[-1]["tokens"] += fresh
        self.cost, reread = price(str(message.get("model") or ""))
        if usage.get("speed") == "fast":
            self.cost *= 2
        kept = usage.get("cache_creation")
        longer = kept.get("ephemeral_1h_input_tokens") if isinstance(kept, dict) else 0
        longer = min(longer, written) if isinstance(longer, int) else 0
        saving = KEPT * (written - longer) + KEPT_LONG * longer
        load = self.cost * (new + saving + reread * reused + OUTPUT * number("output_tokens"))
        self.load[hour] = self.load.get(hour, 0) + load - (old[4] if old else 0)
        self.usage[key] = (new, written, reused, number("output_tokens"), load)
        if old:
            self.steps[-1] = (size, *self.steps[-1][1:])
        else:
            again = min(written, self.context - reused)
            if self.steps and not self.packed and size >= self.context * .9 and again > LOST:
                # After a break, a new conversation would have had to save its own start as well.
                pause = (stamp or 0) - (self.spoke or 0) > 300
                needless = max(0, again - self.steps[0][0]) if pause else again
                self.lost.append((again, self.cost * needless * saving / written))
            self.steps.append((size, self.packed, self.cost, reread))
            self.packed = False
        self.spoke = stamp or self.spoke
        self.context = size
        self.peak = max(self.peak, size)

    def call(self, block, detail):
        name, given = block.get("name"), block.get("input")
        given = given if isinstance(given, dict) else {}
        path, part, command = str(given.get("file_path") or ""), None, ""
        if name in ("Edit", "Write", "NotebookEdit"):
            self.edits[block.get("id")] = folder_key(path or given.get("notebook_path"))
        kinds = endings(path or given.get("command") or given.get("notebook_path"))
        if name in ("WebSearch", "WebFetch") or re.match(r"mcp__.*(chrome|browser)", str(name), re.I):
            kinds = {"research"}
        for kind in kinds:
            self.marks[kind] = self.marks.get(kind, 0) + (3 if name in ("Edit", "Write") else 1)
        if name == "Read" and path:
            part = (path, given.get("offset"), given.get("limit"))
        elif name in ("Edit", "Write") and path:
            self.reads.pop(path, None)
        elif name in ("Bash", "PowerShell") and given.get("command"):
            command = str(given["command"])
        self.calls[block.get("id")] = (name, detail, part, command)

    def result(self, block):
        name, detail, part, command = self.calls.pop(block.get("tool_use_id"), ("", "", None, ""))
        path = self.edits.pop(block.get("tool_use_id"), "")
        if path and not block.get("is_error"):
            self.changed[path] = int((self.last or 0) // 3600)
            if self.jobs:
                self.jobs[-1]["files"].add(path)
        content = block.get("content")
        parts = content if isinstance(content, list) else [{"text": content}]
        texts = [p["text"] for p in parts if isinstance(p, dict) and isinstance(p.get("text"), str)]
        size, again = sum(map(len, texts)), False
        if part and size > 500:         # not a picture, nor the short note that nothing changed
            seen, said = self.reads.setdefault(part[0], {}), hash("".join(texts))
            again, seen[part[1:]] = seen.get(part[1:]) == said, said
        if again:
            self.repeats[part[0]] = self.repeats.get(part[0], 0) + 1
            self.wasted += size
        elif size > BIG_RESULT:
            self.big = sorted(self.big + [(size, name, detail)], key=lambda x: -x[0])[:20]
        if block.get("is_error"):
            self.failed += 1
            if command:
                self.commands[command] = self.commands.get(command, 0) + 1

    def tokens(self):
        new, written, reused, output = (sum(u[i] for u in self.usage.values()) for i in range(4))
        return {"fresh": new + written + output, "reused": reused, "output": output,
                "turns": len(self.usage), "context": self.context, "peak": self.peak,
                "load": round(sum(u[4] for u in self.usage.values()))}

    def needs(self, now):
        """What a person has to do before this can go on, or None."""
        idle = now - (self.last or 0)
        if idle > 12 * 3600 or self.end == "done":
            return None
        if self.limits and self.limits[-1][0] == self.last:
            return "limit" if (self.limits[-1][2] or 0) > now else None
        names = set(self.waits.values())
        if names & ASKING:
            return "answer"
        return "allow" if names & QUICK and idle > WAITED else None

    def status(self, now):
        idle = now - (self.last or self.path.stat().st_mtime)
        if self.end in ("done", "stopped"):
            return self.end
        if self.end == "text" and not self.pending and idle > SETTLE_AFTER:
            return "done"
        return "quiet" if idle > STALE_AFTER else "running"


def too_long(steps):
    """What shortening a conversation at LONG_CONTEXT would have saved, weighed by price.

    Shortening has a price of its own, so a conversation is only too long if this comes out above it.
    """
    size = before = saved = 0
    work = KEPT_LONG * SHORTENED + OUTPUT * SUMMARY
    for now, packed, cost, reread in steps:
        if packed:
            saved += cost * work        # it was shortened here, later than it could have been
        else:
            size += now - before
        before = now
        if size > LONG_CONTEXT:
            size = SHORTENED
            saved -= cost * work
        saved += cost * reread * (now - size)
    return max(0, saved)


def checkup(patients):
    """Look for avoidable token use. patients: [(who, agent type or None, Transcript)].

    Returns totals, a verdict, and findings that the dashboard puts into words.
    """
    found, total, waste = [], {"fresh": 0, "reused": 0, "output": 0, "turns": 0, "load": 0}, 0

    def add(weight, code, who, **facts):
        found.append({"weight": weight, "code": code, "who": who, **facts})

    def measured(amount, code, who, **facts):
        """Something that can be weighed against all that was used. Trifles are left out."""
        nonlocal waste
        percent = 100 * amount / (total["load"] or 1)
        if percent >= WORTH and amount >= LOST * NEW_MODEL[0]:
            waste += amount
            add(min(5, int(percent // 5)), code, who, percent=round(percent), **facts)

    for _, _, item in patients:
        own = item.tokens()
        for key in total:
            total[key] += own[key]
    for who, kind, item in patients:
        own, stored = item.tokens(), item.cost * KEPT_LONG / CHARS_PER_TOKEN
        if own["peak"] > LONG_CONTEXT:
            measured(too_long(item.steps), "context", who, tokens=own["peak"])
        measured(sum(x[1] for x in item.lost), "cache", who, times=len(item.lost), tokens=sum(x[0] for x in item.lost))
        if item.repeats:
            path, _ = max(item.repeats.items(), key=lambda x: x[1])
            measured(item.wasted * stored, "reread", who, times=sum(item.repeats.values()),
                     tokens=item.wasted // CHARS_PER_TOKEN, detail="/".join(path.replace("\\", "/").split("/")[-2:]))
        if item.big and not kind:       # an agent that reads something long spares its boss from it
            size, name, detail = item.big[0]
            measured(sum(b[0] - BIG_RESULT for b in item.big) * stored, "output", who, times=len(item.big),
                     tokens=size // CHARS_PER_TOKEN, detail=clip(f"{name}: {detail}", 120))
        if item.commands:
            command, times = max(item.commands.items(), key=lambda x: x[1])
            if times >= 3:
                add(1, "command", who, times=times, detail=clip(command, 120))
        if item.failed >= 5 and item.failed * 5 >= item.tools:
            add(2, "failed", who, times=item.failed, of=item.tools)
        if kind and own["fresh"] > 20_000 and item.tools <= 2 and item.end == "done":
            add(1, "small", who, tokens=own["fresh"], times=item.tools)
        if kind == "Explore" and own["fresh"] > 50_000 and any(
                m in item.model for m in ("opus", "fable", "mythos")):
            add(1, "model", who, tokens=own["fresh"], detail=item.model)
    found.sort(key=lambda f: -f["weight"])
    score = sum(f["weight"] for f in found)
    verdict = "none" if not total["turns"] else "fine" if not score else "watch" if score < 5 else "heavy"
    return {**total, "verdict": verdict, "waste": round(waste), "findings": found[:8], "more": max(0, len(found) - 8)}


class Monitor:
    def __init__(self, *roots):
        self.roots = [Path(root) for root in roots]
        self.files = {}
        self.totals = {}     # hours -> (when it was worked out, overview)
        self.rest = None     # (when it was worked out, resting)
        self.lock = threading.Lock()
        self.notes = (self.roots[0].parent if self.roots else Path()) / "dashboard-choices.json"
        self.register = self.notes.with_name("dashboard-projects.json")
        self.names = {}      # project folder -> its name on the page

    def choices(self):
        """The owner's choices, shared by the local page and the Claude app on this computer."""
        for _ in range(5):
            try:
                return clean_choices(json.loads(self.notes.read_text(encoding="utf-8")))
            except PermissionError:     # Windows, while the other copy of this program replaces it
                time.sleep(0.02)
            except (OSError, ValueError, RecursionError):
                break
        return {}

    @contextlib.contextmanager
    def alone(self):
        """One writer at a time: the local page and the Claude app each run their own copy of this program."""
        # The system lets go of the lock by itself if a copy is closed halfway. The empty file stays.
        self.notes.parent.mkdir(parents=True, exist_ok=True)
        with open(self.notes.with_name(self.notes.name + ".lock"), "a+b") as lock:
            until = time.monotonic() + 10
            while True:
                try:
                    lock.seek(0)
                    if msvcrt:
                        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                    else:
                        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except OSError:         # someone else is writing
                    if time.monotonic() > until:
                        raise
                    time.sleep(0.01)
            try:
                yield
            finally:
                if msvcrt:
                    lock.seek(0)
                    msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)

    def choose(self, table):
        """Add newer choices to the file. Each one stands alone, so two pages cannot undo each other."""
        table = clean_choices(table)
        if not table:
            return 0
        with self.alone():
            old = self.choices()
            new = {k: v for k, v in table.items() if k not in old or v[0] >= old[k][0]}
            both = clean_choices({**old, **new})
            if both != old:
                self.save(self.notes, json.dumps(both, ensure_ascii=False))
            return len(new)

    @staticmethod
    def save(path, text):
        """Replace a small file at once, so that nobody ever reads half of it. Call it inside alone()."""
        draft = path.with_name(f"{path.name}.{os.getpid()}")
        draft.write_text(text, encoding="utf-8")
        for attempt in range(50):
            try:
                os.replace(draft, path)
                break
            except PermissionError:
                if attempt == 49:
                    draft.unlink()
                    raise
                time.sleep(0.02)

    def remembered(self):
        """Every project ever seen, as {folder: [path, name, when it was last used]}."""
        try:
            table = json.loads(self.register.read_text(encoding="utf-8"))
        except (OSError, ValueError, RecursionError):
            return {}
        return {key: row for key, row in (table.items() if isinstance(table, dict) else ())
                if isinstance(row, list) and len(row) == 3 and isinstance(row[0], str) and isinstance(row[1], str)
                and type(row[2]) in (int, float) and row[2] > 0}

    def remember(self, seen):
        """Claude Code deletes conversations after 30 days, so the names of projects are kept apart from them.
        Only the folder, the name and the time: nothing of what was said."""
        old = self.remembered()
        news = {key: row for key, row in seen.items()
                if key not in old or row[2] > old[key][2] + 3600 or row[2] >= old[key][2] and row[:2] != old[key][:2]}
        if not news:
            return old
        try:
            with self.alone():
                both = {**self.remembered(), **news}
                both = dict(sorted(both.items(), key=lambda item: -item[1][2])[:MAX_PROJECTS])
                self.save(self.register, json.dumps(both))
                return both
        except OSError:                 # a folder that cannot be written to: the page still works
            return {**old, **news}

    def follow(self, path):
        item = self.files.setdefault(path, Transcript(path))
        item.update()
        return item

    def agent(self, path, now):
        item = self.follow(path)
        meta = {}
        try:
            meta = json.loads(path.with_suffix(".meta.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
        if not isinstance(meta, dict):
            meta = {}
        status = item.status(now)
        current = list(item.pending.values())[-1] if item.pending else None
        return {
            "id": path.stem.replace("agent-", "", 1),
            "type": meta.get("agentType") or "agent",
            "task": clip(meta.get("description") or item.prompt or "未有描述 No description", 160),
            "prompt": item.prompt, "status": status, "current": current,
            "text": item.text, "recent": item.recent[::-1], "tools": item.tools,
            "model": item.model, "started": item.started, "last": item.last,
            "tokens": item.tokens(), "work": breed(item.marks),
        }

    def reports(self):
        """What /project-doctor wrote, by project folder."""
        found = {}
        for root in self.roots:
            for path in sorted((root.parent / "doctor").glob("*.json"))[:MAX_REPORTS]:
                try:
                    if path.stat().st_size > MAX_REPORT_SIZE:
                        continue
                    report = clean_report(json.loads(path.read_text(encoding="utf-8-sig")))
                except (OSError, ValueError):
                    continue
                if report:
                    found[folder_key(report["folder"])] = report
        return found

    def projects(self, sessions):
        """One entry per project, each with its own breed of doctor and its latest report."""
        reports, groups = self.reports(), {}
        for session in sessions:
            marks = session.pop("marks")
            group = groups.setdefault(session["project"], {
                "name": session["project"], "marks": {}, "sessions": [], "report": None})
            group["sessions"].append(session["id"])
            for kind, times in marks.items():
                group["marks"][kind] = group["marks"].get(kind, 0) + times
            group["report"] = reports.pop(folder_key(session["cwd"]), None) or group["report"]
        for report in reports.values():     # checked before, but not used lately
            groups.setdefault(report["project"], {
                "name": report["project"], "marks": {}, "sessions": [], "report": report})
        for group in groups.values():
            guess = breed(group.pop("marks"))
            group["kind"] = (group["report"] or {}).get("kind") or guess
        return list(groups.values())

    def snapshot(self, hours):
        now = time.time()
        found, sessions = [], []
        with self.lock:
            for main in [m for root in self.roots for m in root.glob("*/*.jsonl")]:
                try:
                    folder = main.with_suffix("") / "subagents"
                    paths = list(folder.rglob("agent-*.jsonl")) if folder.is_dir() else []
                    newest = max(p.stat().st_mtime for p in [main, *paths])
                except OSError:
                    continue            # file removed while we were looking
                found.append((newest, main, paths))
            found.sort(key=lambda x: -x[0])
            waiting = [x for x in found if now - x[0] <= hours * 3600]
            while waiting and len(sessions) < MAX_SESSIONS:
                newest, main, paths = waiting.pop(0)
                try:
                    session = self.session(main, paths, newest, now, hours)
                except OSError:
                    continue
                if session and now - session["last"] <= hours * 3600:
                    sessions.append(session)
            resting = self.resting(found, now)
        for session in sessions:
            session["project"] = self.label(session)
        sessions.sort(key=lambda s: (
            not any(a["status"] == "running" for a in s["agents"]), -s["last"]))
        return {"now": now, "found": any(root.is_dir() for root in self.roots),
                "root": ", ".join(map(str, self.roots)), "projects": self.projects(sessions),
                "sessions": sessions, "more": len(waiting), "canStop": stop_allowed(), "resting": resting,
                "choices": self.choices(),
                "overview": self.overview(hours, now)}

    def resting(self, found, now):
        """Every project without news for a day, whatever period is chosen: at home, or asleep for the winter.
        Each has its newest conversation, and how many there are: none if Claude Code has deleted them all."""
        old = self.rest
        if old and now - old[0] < (3 if old[1]["partial"] else 20):
            return old[1]
        until, new, partial, groups = time.monotonic() + READ_FOR / 2, 0, False, {}
        for newest, main, paths in found:
            if main not in self.files:
                if new and time.monotonic() >= until:
                    partial = True              # the next call carries on from here
                    break
                new += 1
            try:
                info = self.follow(main)
            except OSError:
                continue
            if info.prompt or info.hours or paths:
                last = min(info.last or newest, newest)
                groups.setdefault(folder_key(info.cwd), []).append({"id": main.stem, **self.name(info), "last": last})
        away, seen = [], {}
        for key, group in groups.items():
            group.sort(key=lambda s: -s["last"])
            away.append({**group[0], "count": len(group)})
            if key:
                seen[key] = [main_folder(group[0]["cwd"]), group[0]["project"], round(group[0]["last"])]
        known = self.remember(seen)
        if not partial:                         # until then, a conversation may only be unread
            away += [{"id": "", "title": name, "cwd": path, "project": name, "last": last, "count": 0}
                     for key, (path, name, last) in known.items() if key not in groups]
        self.names = labels([path for path, *_ in known.values() if not is_scratch(path)])
        away = [{**s, "project": self.label(s)} for s in away if now - s["last"] > REST_AFTER * 3600]
        away.sort(key=lambda s: -s["last"])
        result = {"list": away[:MAX_RESTING], "more": len(away[MAX_RESTING:]), "partial": partial}
        self.rest = (now, result)
        return result

    def label(self, session):
        """The project's name, longer if another project's folder has the same one."""
        return self.names.get(folder_key(session["cwd"])) or session["project"]

    def name(self, info):
        title = info.title or clip(info.prompt or "未命名 Untitled session", 120)
        return {"title": title, "cwd": info.cwd,
                "project": clip(title, 60) if is_scratch(info.cwd) else project_name(info.cwd)}

    def overview(self, hours, now):
        """Totals for this period and the one before it, and how full the usage limit may be."""
        old = self.totals.get(hours)
        if old and now - old[0] < (3 if old[1]["partial"] else 20):
            return old[1]
        this, since = int(now // 3600), max(2 * hours, 14 * 24)
        found, files, new, partial = [], [], 0, False
        for path in [p for root in self.roots for p in root.glob("*/**/*.jsonl")]:
            try:
                found.append((path.stat().st_mtime, path))
            except OSError:
                continue
        with self.lock:
            until = time.monotonic() + READ_FOR
            for changed, path in sorted(found, reverse=True):       # newest first
                if now - changed > since * 3600:
                    break
                if path not in self.files:
                    if new and time.monotonic() >= until:
                        partial = True      # the next call carries on from here
                        break
                    new += 1
                try:
                    files.append((self.follow(path), "subagents" in path.parts))
                except OSError:
                    continue

        def total(first, last):
            inside = lambda table: {h: n for h, n in table.items() if first < h <= last}
            seen = [(agent, inside(item.hours), inside(item.spent)) for item, agent in files]
            return {"sessions": sum(1 for agent, steps, _ in seen if steps and not agent),
                    "agents": sum(1 for agent, steps, _ in seen if steps and agent),
                    "hours": len({h for _, steps, _ in seen for h in steps}),
                    "tokens": sum(sum(spent.values()) for _, _, spent in seen)}

        spent = {}
        for item, _ in files:
            for hour, load in item.load.items():
                spent[hour] = spent.get(hour, 0) + load
        window = lambda end, first=0: sum(
            spent.get(h, 0) for h in range(max(first, end - LIMIT_WINDOW + 1), end + 1))
        hits = sorted(hit for item, _ in files for hit in item.limits)
        known = window(int(hits[-1][0] // 3600)) if hits and hits[-1][1] == "five_hour" else 0
        most = max([window(h) for h in spent if h < this - LIMIT_WINDOW], default=0)
        resets = hits[-1][2] or 0 if hits else 0
        current = window(this, int(resets // 3600) if resets <= now else 0)     # a reset starts afresh
        if most > known * 1.05 or (resets <= now and current > known * 1.05):
            known = 0                   # more was used since without a stop, so that was not the limit
        usage = {"now": round(current), "hit": hits[-1][0] if hits else None,
                 "resets": hits[-1][2] if hits else None,
                 # The size of the limit is not in the records. The best guide is what was used
                 # when it was last hit, or failing that, the busiest five hours so far.
                 # All three are weighed by price, so they only mean something next to each other.
                 "limit": round(known), "most": round(most)}
        result = {"hours": hours, "now": total(this - hours, this),
                  "before": total(this - 2 * hours, this - hours), "usage": usage, "partial": partial}
        self.totals[hours] = (now, result)
        return result

    def stop(self, target):
        """Ask Claude Code to stop a session, or one agent of it given as session/agent.

        This only leaves a request for stop_hook.py, which acts at the next tool call. Work that
        is not running is refused, so a request cannot surprise a conversation later on.
        """
        name, _, agent = str(target).partition("/")
        session = next((s for s in self.snapshot(24)["sessions"] if s["id"] == name), None)
        if not session or not stop_allowed():
            return []
        running = [a["id"] for a in session["agents"] if a["status"] == "running"]
        if agent:
            running = [a for a in running if a == agent]
        elif session["status"] == "running":
            running.append(name)
        stop_hook.STOPS.mkdir(parents=True, exist_ok=True)
        for key in running:
            (stop_hook.STOPS / key).write_text("", encoding="utf-8")
        return running

    def jobs(self, info, paths, since):
        """What a boss was asked to do and what it took, newest first. Agents count with the request
        during which they started. Questions that needed no tools are left out if there was real work."""
        jobs = [{**job, "files": set(job["files"]), "agents": 0} for job in info.jobs]
        for path in paths:
            member = self.files[path]
            job = next((j for j in reversed(jobs) if j["at"] <= (member.started or 0)), None)
            if job:
                job["agents"] += 1
                job["tokens"] += member.tokens()["fresh"]
                job["actions"] += member.tools
                job["files"] |= set(member.changed)
        jobs = [j for j in jobs if j["at"] >= since and (j["tokens"] or j["actions"])]
        jobs = [j for j in jobs if j["actions"]] or jobs
        return [{**j, "id": str(int(j["at"] * 1000)), "files": len(j["files"])} for j in jobs[:-MAX_TASKS - 1:-1]]

    def session(self, main, paths, newest, now, hours=720):
        info = self.follow(main)
        if not info.prompt and not info.hours and not paths:
            return None                 # opened but never used
        agents = [self.agent(p, now) for p in paths]
        health = checkup([(None, None, info)] + [
            (a["task"], a["type"], self.files[p]) for a, p in zip(agents, paths)])
        order = {"running": 0, "quiet": 1, "stopped": 2, "done": 2}
        agents.sort(key=lambda a: (order[a["status"]], -(a["started"] or 0)))
        # A file can be newer than what is in it: an update of the app may touch every record.
        said = [item.last for item in (info, *(self.files[p] for p in paths)) if item.last]
        last = min(max(said), newest) if said else newest
        marks, steps, first = dict(info.marks), {}, now // 3600 - hours
        members = [info, *(self.files[path] for path in paths)]
        for item in members:
            for hour, times in item.hours.items():
                if hour >= first:
                    steps[hour] = steps.get(hour, 0) + times
        # What the boss and its agents used and did in the chosen period, for the ranking.
        inside = lambda table: sum(n for hour, n in table.items() if hour > first)
        team = {"tokens": sum(inside(m.spent) for m in members),
                "load": round(sum(inside(m.load) for m in members)), "actions": sum(inside(m.did) for m in members),
                "files": len({p for m in members for p, hour in m.changed.items() if hour > first}),
                "agents": sum(1 for m in members[1:] if inside(m.hours))}
        for path in paths:
            for kind, times in self.files[path].marks.items():
                marks[kind] = marks.get(kind, 0) + times
        return {"id": main.stem, **self.name(info), "prompt": info.prompt, "marks": marks,
                "last": last, "agents": agents, "hours": steps, "team": team,
                "jobs": self.jobs(info, paths, now - hours * 3600),
                "health": health, "tokens": info.tokens(), "status": info.status(now),
                "text": info.text, "started": info.started,
                "needs": next(filter(None, (self.files[p].needs(now) for p in [main, *paths])), None),
                "current": list(info.pending.values())[-1] if info.pending else None}


# The dashboard page is written for claude.ai. This stands in for claude.ai on the local copy,
# and asks this program for news every second.
LIVE = """<script>
window.LIVE = true;
window.stopWork = async target => {
  const reply = await fetch("/api/stop", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({target})});
  return reply.ok && (await reply.json()).stopped.length > 0;
};
window.claude = {use: async name => name !== "mcp" ? null : {async callTool(server, tool, input) {
  const reply = await fetch("/api/choices", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(input)});
  if (!reply.ok) throw new Error("not saved");
}, watchTool(server, tool, input, handler) {
  let on = true;
  if (server !== "host:agent-monitor") { setTimeout(() => handler({type: "error", error: {code: "local"}})); return () => {}; }
  (async () => { while (on) {
    try {
      const reply = await fetch("/api/state?hours=" + input.hours);
      if (!reply.ok) throw 0;
      const payload = await reply.json();
      if (on) handler({type: "data", result: {payload}});
    } catch { if (on) handler({type: "error", error: {code: "stopped"}}); }
    await new Promise(done => setTimeout(done, 1000));
  } })();
  return () => { on = false; };
}}};
</script>"""


def local_page():
    page = Path(__file__).resolve().parent / "index.html"
    if not page.is_file():
        return ("<!doctype html><meta charset=utf-8><title>Agent monitor</title><p>請將 index.html 放喺 "
                "agent_monitor.py 隔籬，再重新載入。</p><p>Put index.html next to agent_monitor.py, "
                "then reload.</p>")
    return page.read_text(encoding="utf-8").replace("<script>", LIVE + "<script>", 1)


def user_settings():
    return stop_hook.STOPS.parent / "settings.json"


def is_stop_hook(group):
    return isinstance(group, dict) and "stop_hook.py" in json.dumps(group.get("hooks"))


def stop_allowed():
    """Has the owner let the dashboard stop work? See allow_stop()."""
    if not stop_hook:
        return False
    try:
        groups = json.loads(user_settings().read_text(encoding="utf-8-sig"))["hooks"]["PreToolUse"]
        return any(map(is_stop_hook, groups))
    except (OSError, ValueError, KeyError, TypeError):
        return False


def allow_stop(on):
    """Add stop_hook.py to the owner's Claude Code settings, or take it out, keeping the rest."""
    if not stop_hook:
        sys.exit("stop_hook.py is missing. Put it next to agent_monitor.py, then try again.")
    path = user_settings()
    try:
        config = json.loads(path.read_text(encoding="utf-8-sig") or "{}") if path.exists() else {}
        groups = config.setdefault("hooks", {}).setdefault("PreToolUse", [])
        groups[:] = [group for group in groups if not is_stop_hook(group)]
    except (ValueError, AttributeError, TypeError):
        sys.exit(f"{path} has an unexpected layout, so nothing was changed.")
    if on:
        script = Path(__file__).resolve().parent / "stop_hook.py"
        groups.append({"matcher": "*", "hooks": [{
            "type": "command", "command": sys.executable, "args": ["-I", "-S", str(script)], "timeout": 10}]})
    if not groups:
        del config["hooks"]["PreToolUse"]
    if not config["hooks"]:
        del config["hooks"]
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        shutil.copy2(path, path.with_name("settings.json.backup"))
    path.write_text(json.dumps(config, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("Fire can now really stop work on the local page." if on else "Fire only hides again.")


class Server(ThreadingHTTPServer):
    allow_reuse_address = os.name != "nt"   # on Windows this would let two copies share one port


def already_running(url):
    try:
        with urllib.request.urlopen(url, timeout=2) as reply:
            return b"window.LIVE" in reply.read()
    except OSError:
        return False


def make_handler(monitor, port):
    allowed = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            # Refuse other host names so outside websites cannot read transcripts.
            if self.headers.get("Host") not in allowed:
                return self.reply(403, "text/plain", b"Forbidden")
            path, _, query = self.path.partition("?")
            if path == "/":
                return self.reply(200, "text/html; charset=utf-8", local_page().encode())
            if path == "/api/state":
                hours = query.replace("hours=", "")
                hours = min(max(int(hours), 1), 720) if hours.isdigit() else 24
                body = json.dumps(monitor.snapshot(hours), ensure_ascii=False).encode()
                return self.reply(200, "application/json; charset=utf-8", body)
            self.reply(404, "text/plain", b"Not found")

        def do_POST(self):
            # Only this page may ask for a stop or save a choice. A browser always names the page that is asking.
            host = self.headers.get("Host")
            if (host not in allowed or self.headers.get("Origin") != f"http://{host}"
                    or self.headers.get("Content-Type") != "application/json"):
                return self.reply(403, "text/plain", b"Forbidden")
            size = self.headers.get("Content-Length", "")
            most = {"/api/stop": 1000, "/api/choices": 5_000_000}.get(self.path, -1)
            if not size.isdigit() or int(size) > most:
                return self.reply(404, "text/plain", b"Not found")
            try:
                if self.path == "/api/choices":
                    saved = monitor.choose(json.loads(self.rfile.read(int(size)))["choices"])
                    return self.reply(200, "application/json", json.dumps({"saved": saved}).encode())
                stopped = monitor.stop(json.loads(self.rfile.read(int(size)))["target"])
            except (ValueError, KeyError, TypeError, RecursionError):
                return self.reply(400, "text/plain", b"Bad request")
            except OSError:
                return self.reply(500, "text/plain", b"Could not save")
            self.reply(200, "application/json", json.dumps({"stopped": stopped}).encode())

        def reply(self, code, kind, body):
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            try:
                self.wfile.write(body)
            except ConnectionError:      # the browser went away
                pass

        def log_message(self, *args):
            pass

    return Handler


TOOL = {
    "name": "get_agents",
    "description": "List recent Claude Code sessions on this computer, the agents each one "
                   "spawned, and what every agent is doing now.",
    "inputSchema": {"type": "object", "properties": {
        "hours": {"type": "integer", "minimum": 1, "maximum": 720}}},
    "annotations": {"title": "Get Claude Code agents", "readOnlyHint": True,
                    "openWorldHint": False},
}

SAVE = {
    "name": "save_choices",
    "description": "Used by the dashboard page to keep its owner's choices (who is hidden, stars, "
                   "suggestions, characters) the same on every page. It cannot stop any work. "
                   "Do not call it from a conversation.",
    "inputSchema": {"type": "object", "required": ["choices"], "properties": {
        "choices": {"type": "object", "description": "key -> [when in ms, value]"}}},
    "annotations": {"title": "Save dashboard choices", "readOnlyHint": False, "destructiveHint": False,
                    "idempotentHint": True, "openWorldHint": False},
}


def serve_mcp(monitor):
    """Answer MCP requests on stdin/stdout, one JSON message per line."""
    def send(message):
        sys.stdout.buffer.write(json.dumps(message, ensure_ascii=False).encode() + b"\n")
        sys.stdout.buffer.flush()

    for line in sys.stdin.buffer:
        try:
            request = json.loads(line)
        except ValueError:
            continue
        if not isinstance(request, dict) or "id" not in request or "method" not in request:
            continue                    # notifications need no answer
        method, params = request["method"], request.get("params") or {}
        reply = {"jsonrpc": "2.0", "id": request["id"]}
        if method == "initialize":
            reply["result"] = {
                "protocolVersion": params.get("protocolVersion", "2025-06-18"),
                "capabilities": {"tools": {}},
                "serverInfo": {"name": SERVER_NAME, "version": VERSION}}
        elif method == "ping":
            reply["result"] = {}
        elif method == "tools/list":
            reply["result"] = {"tools": [TOOL, SAVE]}
        elif method == "tools/call" and params.get("name") == TOOL["name"]:
            hours = (params.get("arguments") or {}).get("hours")
            hours = min(max(hours, 1), 720) if isinstance(hours, int) else 24
            try:
                text, failed = json.dumps(monitor.snapshot(hours), ensure_ascii=False), False
            except Exception as error:      # report it, keep the server alive
                text, failed = f"Could not read transcripts: {error}", True
            reply["result"] = {"content": [{"type": "text", "text": text}], "isError": failed}
        elif method == "tools/call" and params.get("name") == SAVE["name"]:
            try:
                saved = monitor.choose((params.get("arguments") or {}).get("choices"))
                text, failed = json.dumps({"saved": saved}), False
            except Exception as error:
                text, failed = f"Could not save the choices: {error}", True
            reply["result"] = {"content": [{"type": "text", "text": text}], "isError": failed}
        else:
            reply["error"] = {"code": -32601, "message": f"Unknown method or tool: {method}"}
        send(reply)


def desktop_configs():
    """Every place the installed Claude desktop app may read its settings from."""
    name = Path("Claude") / "claude_desktop_config.json"
    if sys.platform == "darwin":
        return [Path.home() / "Library/Application Support" / name]
    if os.name == "nt":
        local = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local")
        # Newer apps keep one folder for each account, and read their settings only from there.
        found = list((local / "Claude-Data").glob(f"claude_*/{name.name}"))
        if found:
            return found
        found = [Path(os.environ.get("APPDATA") or Path.home() / "AppData/Roaming") / name]
        # The packaged Windows app keeps a private copy of its Roaming folder.
        found += [p / "LocalCache/Roaming" / name for p in (local / "Packages").glob("Claude_*")]
        return found
    return [Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / name]


def setup(paths, roots):
    """Add this script to the Claude desktop app's local servers, keeping the rest."""
    loaded = []
    for path in paths:                  # check them all before changing any
        config = {}
        if path.exists():
            try:
                config = json.loads(path.read_text(encoding="utf-8-sig") or "{}")
            except ValueError:
                sys.exit(f"{path} is not valid JSON, so nothing was changed.")
            if not isinstance(config, dict) or not isinstance(config.get("mcpServers", {}), dict):
                sys.exit(f"{path} has an unexpected layout, so nothing was changed.")
        loaded.append((path, config))
    entry = {"command": sys.executable,
             "args": [str(Path(__file__).resolve()), "--mcp",
                      *(part for root in roots for part in ("--root", str(root)))]}
    for path, config in loaded:
        if path.exists():
            shutil.copy2(path, path.with_name(path.name + ".backup"))
        config.setdefault("mcpServers", {})[SERVER_NAME] = entry
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(config, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"Added {SERVER_NAME} to {path}")
    for root in roots:
        if root.is_dir():
            print(f"Found Claude Code records in {root}")
        else:
            print(f"WARNING: no Claude Code records in {root}\n"
                  "If you use Claude Code inside WSL, run setup again with --root and that folder.")
    print("Keep this script where it is, then quit and reopen the Claude desktop app.")


def install_skill(folder):
    """Make /project-doctor available in every project."""
    source = Path(__file__).resolve().parent / ".claude/skills/project-doctor/SKILL.md"
    target = folder / "project-doctor" / "SKILL.md"
    if not source.is_file():
        return print("The /project-doctor skill was not found next to this script, so it was not added.")
    text = source.read_bytes()
    if target.exists() and target.read_bytes() != text:
        shutil.copy2(target, target.with_name("SKILL.md.backup"))
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(text)
    print(f"Added /project-doctor to {target.parent}")


def main():
    config = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    parser = argparse.ArgumentParser(description="Live view of Claude Code agents")
    parser.add_argument("--port", type=int, default=8787)
    parser.add_argument("--root", type=Path, action="append",
                        help="folder of records; repeat it to watch several places")
    parser.add_argument("--no-open", action="store_true", help="do not open the browser")
    parser.add_argument("--setup", action="store_true",
                        help="connect this script to the Claude desktop app")
    parser.add_argument("--allow-stop", choices=["on", "off"],
                        help="let Fire on the local page really stop work, or not")
    parser.add_argument("--mcp", action="store_true", help="used by the Claude desktop app")
    args = parser.parse_args()
    roots = args.root or [config / "projects"]
    if args.allow_stop:
        return allow_stop(args.allow_stop == "on")
    if args.setup:
        setup(desktop_configs(), roots)
        return install_skill(config / "skills")
    if args.mcp:
        return serve_mcp(Monitor(*roots))
    url = f"http://127.0.0.1:{args.port}"
    try:
        server = Server(("127.0.0.1", args.port), make_handler(Monitor(*roots), args.port))
    except OSError:
        if not already_running(url):
            sys.exit(f"Port {args.port} is in use by another program. Try --port {args.port + 1}")
        print(f"Already running: {url}")
        return None if args.no_open else webbrowser.open(url)
    print(f"Agent monitor: {url}\nReading: {', '.join(map(str, roots))}\nPress Ctrl+C to stop.")
    if not args.no_open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
