#!/usr/bin/env python3
"""Claude Code agent monitor.

Run:   python3 agent_monitor.py
Opens: http://127.0.0.1:8787

Feed the claude.ai dashboard too (Claude desktop app):
       python3 agent_monitor.py --setup     then restart the Claude app

Reads (never writes) the transcripts Claude Code keeps in ~/.claude/projects.
Standard library only. Serves to this computer only.
"""
import argparse
import json
import os
import shutil
import sys
import threading
import time
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

STALE_AFTER = 600    # unfinished but silent this many seconds: "quiet"
SETTLE_AFTER = 30    # last entry is plain text and silent this long: "done"

# The doctor shrimp's rules of thumb. Token counts are exact; these limits are judgement calls.
LONG_CONTEXT = 150_000   # tokens re-read on every step of a long conversation
BIG_RESULT = 40_000      # characters from one tool call, roughly 10,000 tokens
CHARS_PER_TOKEN = 4      # rough, only used to estimate savings
SERVER_NAME = "agent-monitor"
MAIN_ACTIVE = 600    # show sessions without agents if active this recently

ACTIONS = {
    "Read": ("讀緊", "file_path"), "Edit": ("改緊", "file_path"),
    "Write": ("寫緊", "file_path"), "NotebookEdit": ("改緊", "notebook_path"),
    "Bash": ("行緊指令", "command"), "PowerShell": ("行緊指令", "command"),
    "Grep": ("搜尋緊", "pattern"), "Glob": ("搵緊檔案", "pattern"),
    "WebFetch": ("睇緊網頁", "url"), "WebSearch": ("上網搵緊", "query"),
    "Agent": ("開緊新 agent", "description"), "Task": ("開緊新 agent", "description"),
    "Skill": ("用緊 skill", "skill"),
}


def clip(value, limit=220):
    text = " ".join(str(value or "").split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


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


class Transcript:
    """Follows one .jsonl file, parsing only what was added since last time."""

    def __init__(self, path):
        self.path = path
        self.reset()

    def reset(self):
        self.offset = 0
        self.started = self.last = None
        self.prompt = self.cwd = self.model = self.text = ""
        self.pending = {}
        self.recent = []
        self.tools = 0
        self.usage = {}      # message id -> token counts; one message can fill several lines
        self.context = self.peak = 0
        self.calls = {}      # tool call id -> (tool, detail, is a repeated read)
        self.reads = {}      # file -> parts read since it last changed
        self.repeats = {}    # file -> times read again without a change
        self.commands = {}   # command -> times run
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
        self.cwd = self.cwd or entry.get("cwd") or ""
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
                    self.result(block)
                elif block.get("type") == "text":
                    text = block.get("text") or ""
                    if text.startswith("[Request interrupted"):
                        self.pending.clear()
                        self.end = "stopped"
                    elif not self.prompt and not entry.get("isMeta") and not text.startswith("<"):
                        self.prompt = clip(text, 600)
            return
        if message.get("model") != "<synthetic>":
            self.model = message.get("model") or self.model
            self.count(message)
        for block in blocks:
            if block.get("type") == "tool_use":
                action = describe(block.get("name"), block.get("input"))
                self.call(block, action["detail"])
                self.pending[block.get("id")] = action
                self.recent = (self.recent + [action])[-6:]
                self.tools += 1
                self.end = None
            elif block.get("type") == "text" and block.get("text", "").strip():
                self.text = clip(block["text"], 400)
                self.end = "text"
        if message.get("stop_reason") == "end_turn":
            self.end = "done"

    def count(self, message):
        usage = message.get("usage")
        if not isinstance(usage, dict):
            return
        number = lambda key: usage[key] if isinstance(usage.get(key), int) else 0
        new, written, reused = (number(k) for k in (
            "input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
        key = message.get("id") or len(self.usage)
        self.usage[key] = (new, written, reused, number("output_tokens"))
        self.context = new + written + reused
        self.peak = max(self.peak, self.context)

    def call(self, block, detail):
        name, given = block.get("name"), block.get("input")
        given = given if isinstance(given, dict) else {}
        path, again = str(given.get("file_path") or ""), False
        if name == "Read" and path:
            part = (given.get("offset"), given.get("limit"))
            seen = self.reads.setdefault(path, set())
            again = part in seen
            seen.add(part)
            if again:
                self.repeats[path] = self.repeats.get(path, 0) + 1
        elif name in ("Edit", "Write") and path:
            self.reads.pop(path, None)
        elif name in ("Bash", "PowerShell") and given.get("command"):
            command = clip(given["command"], 120)
            self.commands[command] = self.commands.get(command, 0) + 1
        self.calls[block.get("id")] = (name, detail, again)

    def result(self, block):
        name, detail, again = self.calls.pop(block.get("tool_use_id"), ("", "", False))
        content = block.get("content")
        parts = content if isinstance(content, list) else [{"text": content}]
        size = sum(len(p["text"]) for p in parts if isinstance(p, dict) and isinstance(p.get("text"), str))
        if again:
            self.wasted += size
        elif size > BIG_RESULT:
            self.big = sorted(self.big + [(size, name, detail)], key=lambda x: -x[0])[:20]
        if block.get("is_error"):
            self.failed += 1

    def tokens(self):
        new, written, reused, output = (sum(u[i] for u in self.usage.values()) for i in range(4))
        return {"fresh": new + written + output, "reused": reused, "output": output,
                "turns": len(self.usage), "context": self.context, "peak": self.peak}

    def status(self, now):
        idle = now - (self.last or self.path.stat().st_mtime)
        if self.end in ("done", "stopped"):
            return self.end
        if self.end == "text" and not self.pending and idle > SETTLE_AFTER:
            return "done"
        return "quiet" if idle > STALE_AFTER else "running"


def checkup(patients):
    """Look for avoidable token use. patients: [(who, agent type or None, Transcript)].

    Returns totals, a verdict, and findings that the dashboard puts into words.
    """
    found, total, saved = [], {"fresh": 0, "reused": 0, "output": 0, "turns": 0}, 0

    def add(weight, code, who, **facts):
        found.append({"weight": weight, "code": code, "who": who, **facts})

    for who, kind, item in patients:
        own = item.tokens()
        for key in total:
            total[key] += own[key]
        if own["peak"] > LONG_CONTEXT:
            add(3, "context", who, tokens=own["peak"])
        repeats = sum(item.repeats.values())
        if repeats >= 3:
            path, times = max(item.repeats.items(), key=lambda x: x[1])
            waste = item.wasted // CHARS_PER_TOKEN
            saved += waste
            add(2, "reread", who, times=repeats, tokens=waste,
                detail="/".join(path.replace("\\", "/").split("/")[-2:]))
        if item.big:
            size, name, detail = item.big[0]
            waste = sum(b[0] - BIG_RESULT for b in item.big) // CHARS_PER_TOKEN
            saved += waste
            add(2, "output", who, times=len(item.big), tokens=size // CHARS_PER_TOKEN,
                detail=clip(f"{name}: {detail}", 120))
        if item.commands:
            command, times = max(item.commands.items(), key=lambda x: x[1])
            if times >= 5:
                add(1, "command", who, times=times, detail=command)
        if item.failed >= 5 and item.failed * 5 >= item.tools:
            add(2, "failed", who, times=item.failed, of=item.tools)
        everything = own["fresh"] + own["reused"]
        if own["turns"] >= 10 and own["fresh"] > 100_000 and own["reused"] * 2 < everything:
            add(2, "cache", who, percent=round(100 * own["reused"] / everything))
        if kind and own["fresh"] > 20_000 and item.tools <= 2 and item.end == "done":
            add(1, "small", who, tokens=own["fresh"], times=item.tools)
        if kind == "Explore" and own["fresh"] > 50_000 and any(
                m in item.model for m in ("opus", "fable", "mythos")):
            add(1, "model", who, tokens=own["fresh"], detail=item.model)
    found.sort(key=lambda f: -f["weight"])
    score = sum(f["weight"] for f in found)
    verdict = "none" if not total["turns"] else "fine" if not score else "watch" if score < 5 else "heavy"
    return {**total, "verdict": verdict, "saved": saved, "findings": found[:8], "more": max(0, len(found) - 8)}


class Monitor:
    def __init__(self, root):
        self.root = root
        self.files = {}
        self.lock = threading.Lock()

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
            "tokens": item.tokens(),
        }

    def snapshot(self, hours):
        now = time.time()
        sessions = []
        with self.lock:
            for main in self.root.glob("*/*.jsonl"):
                try:
                    folder = main.with_suffix("") / "subagents"
                    paths = list(folder.rglob("agent-*.jsonl")) if folder.is_dir() else []
                    newest = max(p.stat().st_mtime for p in [main, *paths])
                    if now - newest > hours * 3600 or (not paths and now - newest > MAIN_ACTIVE):
                        continue
                    info = self.follow(main)
                    agents = [self.agent(p, now) for p in paths]
                except OSError:
                    continue        # file removed while we were looking
                health = checkup([(None, None, info)] + [
                    (a["task"], a["type"], self.files[p]) for a, p in zip(agents, paths)])
                order = {"running": 0, "quiet": 1, "stopped": 2, "done": 2}
                agents.sort(key=lambda a: (order[a["status"]], -(a["started"] or 0)))
                sessions.append({
                    "id": main.stem, "title": clip(info.prompt or "未命名 Untitled session", 120),
                    "cwd": info.cwd, "last": newest, "agents": agents,
                    "health": health, "tokens": info.tokens(),
                    "status": info.status(now), "text": info.text, "started": info.started,
                    "current": list(info.pending.values())[-1] if info.pending else None,
                })
        sessions.sort(key=lambda s: (
            not any(a["status"] == "running" for a in s["agents"]), -s["last"]))
        return {"now": now, "found": self.root.is_dir(), "root": str(self.root),
                "sessions": sessions}


PAGE = r"""<!doctype html>
<html lang="zh-HK"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Agent Monitor</title>
<style>
:root{--bg:#f3f5f4;--panel:#fff;--ink:#17201d;--dim:#5d6a65;--line:#d9dfdc;--live:#08734f;--livebg:#e1f3eb;--warn:#8a5700}
@media(prefers-color-scheme:dark){:root{--bg:#101513;--panel:#18201d;--ink:#e8eeeb;--dim:#9aa8a2;--line:#2c3733;--live:#5fd3a5;--livebg:#153328;--warn:#e5b15c}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 system-ui,-apple-system,"PingFang HK","Microsoft JhengHei",sans-serif}
main{max-width:1000px;margin:auto;padding:32px 16px 64px}
header{display:flex;flex-wrap:wrap;gap:16px 40px;align-items:flex-end;margin-bottom:32px}
.big{font-size:88px;line-height:.9;font-weight:700;font-variant-numeric:tabular-nums;letter-spacing:-.04em}
.big.on{color:var(--live)}
h1{font-size:18px;margin:8px 0 0}
.totals{color:var(--dim);margin:0;flex:1;min-width:180px}
select{font:inherit;color:inherit;background:var(--panel);border:1px solid var(--line);border-radius:6px;padding:8px}
section{margin-top:32px}
h2{font-size:17px;margin:0;overflow-wrap:anywhere}
.path{color:var(--dim);font-size:14px;margin:2px 0 12px;overflow-wrap:anywhere}
.list{background:var(--panel);border:1px solid var(--line);border-radius:8px}
details+details{border-top:1px solid var(--line)}
summary{display:grid;grid-template-columns:92px 1fr auto;gap:4px 16px;padding:14px 16px;cursor:pointer;list-style:none}
summary::-webkit-details-marker{display:none}
summary:focus-visible,select:focus-visible{outline:2px solid var(--live);outline-offset:-2px}
.tag{font-size:14px;color:var(--dim)}
.running .tag{color:var(--live);font-weight:600}.quiet .tag{color:var(--warn)}
.running summary{background:var(--livebg)}
.task{font-weight:600;overflow-wrap:anywhere}
.done .task,.stopped .task{font-weight:400}
.doing{color:var(--dim);font-size:15px;overflow-wrap:anywhere}
.running .doing{color:var(--ink)}
.meta{color:var(--dim);font-size:14px;text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.more{padding:4px 16px 16px 124px;font-size:15px;overflow-wrap:anywhere}
.more h3{font-size:14px;color:var(--dim);margin:12px 0 2px;font-weight:600}
.more p,.more ul{margin:0}.more ul{padding-left:18px}
.empty{padding:16px;color:var(--dim)}
#error{color:var(--warn);margin:0 0 16px}
@media(max-width:600px){summary{grid-template-columns:1fr auto}.body{grid-column:1/-1;grid-row:2}.more{padding-left:16px}.big{font-size:72px}}
</style></head><body><main>
<header><div><div class="big" id="count">0</div><h1>個 agents 做緊嘢</h1></div>
<p class="totals" id="totals" aria-live="polite"></p>
<label>顯示 <select id="hours"><option value="1">最近 1 個鐘</option><option value="24" selected>最近 24 個鐘</option><option value="168">最近 7 日</option></select></label></header>
<p id="error" role="alert" hidden>連唔到監察程式。睇下 terminal 入面 agent_monitor.py 仲有冇行緊。</p>
<div id="sessions"></div></main>
<script>
const $=id=>document.getElementById(id),open=new Set();
const label={running:"做緊",quiet:"冇動靜",done:"完成",stopped:"已停止"};
function el(tag,cls,text){const n=document.createElement(tag);if(cls)n.className=cls;if(text!=null)n.textContent=text;return n}
function span(s){s=Math.max(0,Math.round(s));return s<60?s+" 秒":s<3600?Math.floor(s/60)+" 分 "+s%60+" 秒":Math.floor(s/3600)+" 個鐘 "+Math.floor(s%3600/60)+" 分"}
const act=a=>a.verb+(a.detail?"："+a.detail:"");
function doing(a,now){
  if(a.status==="running")return a.current?act(a.current):"諗緊下一步";
  if(a.status==="quiet")return "已經 "+span(now-a.last)+" 冇更新"+(a.current?"，最後係"+act(a.current):"");
  return a.text||""}
function row(a,now){
  const d=el("details",a.status);d.open=open.has(a.id);
  d.addEventListener("toggle",()=>d.open?open.add(a.id):open.delete(a.id));
  const s=el("summary"),b=el("div","body");
  b.append(el("div","task",a.task),el("div","doing",doing(a,now)));
  const end=a.status==="running"?now:a.last,m=el("div","meta");
  m.append(el("div","",a.started?span(end-a.started):""),el("div","",a.tools+" 次工具"));
  s.append(el("div","tag",label[a.status]),b,m);d.append(s);
  const x=el("div","more");
  const add=(t,v)=>{if(v)x.append(el("h3","",t),el("p","",v))};
  add("類型",a.type+(a.model?"，"+a.model:""));add("收到嘅指示",a.prompt);
  if(a.recent.length){x.append(el("h3","","最近做過"));const u=el("ul");a.recent.forEach(r=>u.append(el("li","",act(r))));x.append(u)}
  add("最近講過",a.text);d.append(x);return d}
let previous="";
function draw(data){
  const all=data.sessions.flatMap(s=>s.agents),n=k=>all.filter(a=>a.status===k).length;
  $("count").textContent=n("running");$("count").className="big"+(n("running")?" on":"");
  $("totals").textContent=`總共 spawn 咗 ${all.length} 個，完成 ${n("done")} 個`+(n("quiet")?`，冇動靜 ${n("quiet")} 個`:"")+(n("stopped")?`，已停止 ${n("stopped")} 個`:"");
  document.title=`(${n("running")}) Agent Monitor`;
  const box=el("div");
  if(!data.sessions.length)box.append(el("p","empty",data.found?"呢段時間未有 agents。喺 Claude Code 開工，呢度會自動更新。":"搵唔到 "+data.root+"。確認呢部機用過 Claude Code。"));
  data.sessions.forEach(s=>{const c=el("section"),l=el("div","list");
    c.append(el("h2","",s.title),el("p","path",s.cwd));
    if(s.agents.length)s.agents.forEach(a=>l.append(row(a,data.now)));else l.append(el("p","empty","呢個 session 未 spawn 過 agent。"));
    c.append(l);box.append(c)});
  // Keep keyboard focus in place across refreshes.
  const before=[...document.querySelectorAll("summary")].indexOf(document.activeElement);
  $("sessions").replaceChildren(...box.childNodes);
  if(before>=0)document.querySelectorAll("summary")[before]?.focus({preventScroll:true})}
async function tick(){
  try{const r=await fetch("/api/state?hours="+$("hours").value);if(!r.ok)throw 0;
    const data=await r.json(),live=data.sessions.some(s=>s.agents.some(a=>a.status==="running"||a.status==="quiet"));
    const key=JSON.stringify(data.sessions);
    if((live||key!==previous||!previous)&&!String(getSelection()))draw(data);
    previous=key;$("error").hidden=true}
  catch(e){$("error").hidden=false}}
$("hours").addEventListener("change",tick);
(async function loop(){await tick();setTimeout(loop,1000)})();
</script></body></html>"""


def make_handler(monitor, port):
    allowed = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            # Refuse other host names so outside websites cannot read transcripts.
            if self.headers.get("Host") not in allowed:
                return self.reply(403, "text/plain", b"Forbidden")
            path, _, query = self.path.partition("?")
            if path == "/":
                return self.reply(200, "text/html; charset=utf-8", PAGE.encode())
            if path == "/api/state":
                hours = query.replace("hours=", "")
                hours = min(int(hours), 720) if hours.isdigit() else 24
                body = json.dumps(monitor.snapshot(hours), ensure_ascii=False).encode()
                return self.reply(200, "application/json; charset=utf-8", body)
            self.reply(404, "text/plain", b"Not found")

        def reply(self, code, kind, body):
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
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
                "serverInfo": {"name": SERVER_NAME, "version": "1.0.0"}}
        elif method == "ping":
            reply["result"] = {}
        elif method == "tools/list":
            reply["result"] = {"tools": [TOOL]}
        elif method == "tools/call" and params.get("name") == TOOL["name"]:
            hours = (params.get("arguments") or {}).get("hours")
            hours = min(max(hours, 1), 720) if isinstance(hours, int) else 24
            try:
                text, failed = json.dumps(monitor.snapshot(hours), ensure_ascii=False), False
            except Exception as error:      # report it, keep the server alive
                text, failed = f"Could not read transcripts: {error}", True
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
        found = [Path(os.environ.get("APPDATA") or Path.home() / "AppData/Roaming") / name]
        local = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local")
        # The packaged Windows app keeps a private copy of its Roaming folder.
        found += [p / "LocalCache/Roaming" / name for p in (local / "Packages").glob("Claude_*")]
        return found
    return [Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / name]


def setup(paths, root):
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
             "args": [str(Path(__file__).resolve()), "--mcp", "--root", str(root)]}
    for path, config in loaded:
        if path.exists():
            shutil.copy2(path, path.with_name(path.name + ".backup"))
        config.setdefault("mcpServers", {})[SERVER_NAME] = entry
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(config, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"Added {SERVER_NAME} to {path}")
    if root.is_dir():
        print(f"Found Claude Code records in {root}")
    else:
        print(f"WARNING: no Claude Code records in {root}\n"
              "If you use Claude Code inside WSL, run setup again with --root and that folder.")
    print("Keep this script where it is, then quit and reopen the Claude desktop app.")


def main():
    config = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    parser = argparse.ArgumentParser(description="Live view of Claude Code agents")
    parser.add_argument("--port", type=int, default=8787)
    parser.add_argument("--root", type=Path, default=config / "projects")
    parser.add_argument("--no-open", action="store_true", help="do not open the browser")
    parser.add_argument("--setup", action="store_true",
                        help="connect this script to the Claude desktop app")
    parser.add_argument("--mcp", action="store_true", help="used by the Claude desktop app")
    args = parser.parse_args()
    if args.setup:
        return setup(desktop_configs(), args.root)
    if args.mcp:
        return serve_mcp(Monitor(args.root))
    server = ThreadingHTTPServer(
        ("127.0.0.1", args.port), make_handler(Monitor(args.root), args.port))
    url = f"http://127.0.0.1:{args.port}"
    print(f"Agent monitor: {url}\nReading: {args.root}\nPress Ctrl+C to stop.")
    if not args.no_open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
