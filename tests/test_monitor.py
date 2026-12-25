"""Tests for agent_monitor.py. Standard library only: python -m unittest discover tests"""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "agent_monitor.py"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
import agent_monitor  # noqa: E402
import sample  # noqa: E402


class MonitorTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "projects"
        self.agents = sample.write(self.root)

    def tearDown(self):
        self.temp.cleanup()

    def states(self, monitor):
        session = monitor.snapshot(24)["sessions"][0]
        return {agent["id"]: agent["status"] for agent in session["agents"]}

    def test_status_of_each_agent(self):
        agents = agent_monitor.Monitor(self.root).snapshot(24)["sessions"][0]["agents"]
        self.assertEqual({a["id"]: a["work"] for a in agents}["silent"], "research")
        self.assertEqual(self.states(agent_monitor.Monitor(self.root)), {
            "reading": "running", "command": "running", "plan": "done",
            "silent": "quiet", "interrupted": "stopped"})

    def test_working_hours(self):
        session = agent_monitor.Monitor(self.root).snapshot(24)["sessions"][0]
        self.assertGreater(sum(session["hours"].values()), 10)
        old = self.follow([sample.assistant(50 * 3600, sample.text("a")), sample.assistant(5, sample.text("b"))])
        self.assertEqual(len(old.hours), 2)

    def test_half_written_line_waits_for_the_rest(self):
        monitor = agent_monitor.Monitor(self.root)
        self.assertEqual(self.states(monitor)["reading"], "running")
        line = json.dumps(sample.assistant(0, sample.text("Found 12"), "end_turn"))
        path = self.agents / "agent-reading.jsonl"
        with path.open("a", encoding="utf-8") as handle:
            handle.write(line[:40])
        self.assertEqual(self.states(monitor)["reading"], "running")
        with path.open("a", encoding="utf-8") as handle:
            handle.write(line[40:] + "\n")
        self.assertEqual(self.states(monitor)["reading"], "done")

    def test_every_project_in_every_place(self):
        other = Path(self.temp.name) / "elsewhere"
        sample.write_other(other)
        sessions = agent_monitor.Monitor(self.root, other).snapshot(24)["sessions"]
        self.assertEqual({(s["project"], len(s["agents"])) for s in sessions},
                         {("sample-app", 5), ("sample-game", 0), ("sample-notes", 1)})

    def test_long_range_keeps_the_newest(self):
        sample.write_other(self.root)
        old = next(self.root.glob("*/*.jsonl"))
        for path in [old, *old.with_suffix("").rglob("agent-*.jsonl")]:
            os.utime(path, (time.time() - 5 * 86400,) * 2)
        monitor = agent_monitor.Monitor(self.root)
        self.assertEqual(len(monitor.snapshot(24)["sessions"]), 2)
        self.assertEqual(len(monitor.snapshot(168)["sessions"]), 3)
        before, agent_monitor.MAX_SESSIONS = agent_monitor.MAX_SESSIONS, 2
        try:
            data = monitor.snapshot(168)
        finally:
            agent_monitor.MAX_SESSIONS = before
        self.assertEqual((len(data["sessions"]), data["more"]), (2, 1))
        self.assertNotIn(old.stem, [s["id"] for s in data["sessions"]])

    def test_local_page_is_the_full_dashboard(self):
        page = agent_monitor.local_page()
        self.assertIn('data-view="doctor"', page)
        self.assertLess(page.index("window.LIVE"), page.index("(async()=>{"))

    def test_project_names(self):
        for folder, name in (("/work/app", "app"), ("C:\\work\\my app\\", "my app"),
                             ("/work/app/.claude/worktrees/fix-1", "app"), ("", "?")):
            self.assertEqual(agent_monitor.project_name(folder), name)

    def follow(self, rows):
        path = self.agents / "agent-extra.jsonl"
        path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
        item = agent_monitor.Transcript(path)
        item.update()
        return item

    def codes(self, item, kind=None):
        return {f["code"] for f in agent_monitor.checkup([("x", kind, item)])["findings"]}

    def test_tokens_of_one_message_are_counted_once(self):
        lines = [sample.assistant(5, sample.text("a"), usage=(10, 20, 30, 1), key="same"),
                 sample.assistant(4, sample.text("b"), usage=(10, 20, 30, 40), key="same"),
                 sample.assistant(3, sample.text("c"), usage=(1, 2, 60, 4), key="next")]
        tokens = self.follow(lines).tokens()
        self.assertEqual((tokens["fresh"], tokens["reused"], tokens["turns"]), (77, 90, 2))
        self.assertEqual((tokens["context"], tokens["peak"]), (63, 63))

    def test_doctor_finds_waste(self):
        health = agent_monitor.Monitor(self.root).snapshot(24)["sessions"][0]["health"]
        found = {f["code"]: f for f in health["findings"]}
        self.assertEqual(set(found), {"context", "reread", "output"})
        self.assertEqual(found["reread"]["times"], 5)
        self.assertEqual(found["reread"]["tokens"], 10000)
        self.assertEqual(health["saved"], 10000 + 12500)
        self.assertEqual(health["verdict"], "heavy")

    def test_doctor_leaves_good_work_alone(self):
        read = lambda key: {**sample.tool("Read", file_path="/a.py"), "id": key}
        edit = lambda key: {**sample.tool("Edit", file_path="/a.py"), "id": key}
        rows = [sample.assistant(9, (read if n % 2 else edit)(str(n))) for n in range(12)]
        item = self.follow(rows)
        self.assertEqual(item.repeats, {})
        self.assertEqual(agent_monitor.checkup([("x", None, item)])["verdict"], "fine")
        self.assertEqual(agent_monitor.checkup([("x", None, self.follow([sample.user(1, "hi")]))])["verdict"], "none")

    def test_doctor_other_findings(self):
        fails = [row for n in range(6) for row in (
            sample.assistant(9, {**sample.tool("Bash", command="make"), "id": str(n)}),
            sample.result(8, str(n), "no", True))]
        self.assertEqual(self.codes(self.follow(fails)), {"failed", "command"})
        cold = [sample.assistant(9, sample.text("a"), usage=(0, 30000, 5000, 10)) for _ in range(12)]
        self.assertEqual(self.codes(self.follow(cold)), {"cache"})
        costly = [sample.assistant(9, sample.text("a"), "end_turn", (0, 60000, 0, 9), model="claude-opus-5-6")]
        self.assertEqual(self.codes(self.follow(costly), "Explore"), {"small", "model"})

    def projects(self):
        return {p["name"]: p for p in agent_monitor.Monitor(self.root).snapshot(24)["projects"]}

    def test_each_project_gets_its_own_doctor(self):
        sample.write_other(self.root)
        sample.write_report(self.root, sample.report())
        sample.write_report(self.root, {**sample.report("/projects/quiet"), "project": "quiet"}, "quiet")
        found = self.projects()
        self.assertEqual(set(found), {"sample-app", "sample-game", "sample-notes", "quiet"})
        self.assertEqual(found["sample-app"]["kind"], "code")
        self.assertEqual(found["sample-notes"]["kind"], "general")
        self.assertIsNone(found["sample-game"]["report"])
        self.assertEqual(found["quiet"]["sessions"], [])

    def test_breed_follows_the_work(self):
        breed = agent_monitor.breed
        self.assertEqual(breed({}), "general")
        self.assertEqual(breed({"code": 5, "writing": 8}), "code")
        self.assertEqual(breed({"code": 1, "research": 30}), "research")
        for name, given, kind in (("Edit", {"file_path": "/a/page.TSX"}, "web"), ("WebSearch", {"query": "x.py"}, "research"),
                                  ("Bash", {"command": "python clean.py sales.csv"}, "data"),
                                  ("mcp__claude-in-chrome__computer", {}, "research")):
            item = self.follow([sample.assistant(1, {**sample.tool(name), "input": given})])
            self.assertIn(kind, item.marks, name)

    def test_reports_are_checked_before_use(self):
        report = agent_monitor.clean_report(sample.report())
        first, second = report["tips"]
        self.assertEqual([s["url"] for s in first["sources"]], ["https://example.com/guide"])
        self.assertEqual((first["proof"], second["proof"], second["done"]), ("measured", "guess", True))
        for bad in (None, [], {}, {"folder": 3}):
            self.assertIsNone(agent_monitor.clean_report(bad))
        odd = agent_monitor.clean_report({"folder": "/x", "tips": [1, {"title": 5, "sources": [2, {"url": None}]}], "updated": 7})
        self.assertEqual((len(odd["tips"]), odd["tips"][0]["sources"], odd["updated"]), (1, [], None))
        sample.write_report(self.root, [], "broken")
        (self.root.parent / "doctor" / "worse.json").write_text("{bad", encoding="utf-8")
        self.assertIsNone(self.projects()["sample-app"]["report"])

    def test_short_titles_and_throwaway_folders(self):
        scratch = "C:\\Data\\scratch-workspaces\\a\\scratch-1"
        first = {**sample.user(9, "A very long request"), "cwd": scratch}
        title = {"type": "custom-title", "customTitle": "Short title"}
        path = self.root / "scratch" / "s.jsonl"
        path.parent.mkdir()
        write = lambda rows: path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
        write([first, title])
        self.assertIn("Short title", self.projects())
        write([first, title, sample.user(5, "Move", "real-app")])
        self.assertIn("real-app", self.projects())

    def test_skill_is_installed_and_kept_safe(self):
        skills, null = Path(self.temp.name) / "skills", open(os.devnull, "w", encoding="utf-8")
        before, sys.stdout = sys.stdout, null
        try:
            agent_monitor.install_skill(skills)
            file = skills / "project-doctor" / "SKILL.md"
            file.write_text("mine", encoding="utf-8")
            agent_monitor.install_skill(skills)
        finally:
            sys.stdout = before
            null.close()
        self.assertIn("name: project-doctor", file.read_text(encoding="utf-8"))
        self.assertEqual(file.with_name("SKILL.md.backup").read_text(encoding="utf-8"), "mine")

    def test_local_page_refuses_other_host_names(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), None)
        port = server.server_address[1]
        server.RequestHandlerClass = agent_monitor.make_handler(
            agent_monitor.Monitor(self.root), port)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            url = f"http://127.0.0.1:{port}/api/state"
            with urllib.request.urlopen(url) as reply:
                self.assertEqual(reply.status, 200)
            with self.assertRaises(urllib.error.HTTPError) as caught:
                urllib.request.urlopen(urllib.request.Request(url, headers={"Host": "evil.example"}))
            self.assertEqual(caught.exception.code, 403)
            caught.exception.close()
        finally:
            server.shutdown()
            server.server_close()

    def test_mcp_conversation(self):
        messages = [
            {"id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
            {"method": "notifications/initialized"},
            {"id": 2, "method": "tools/list"},
            {"id": 3, "method": "tools/call", "params": {"name": "get_agents", "arguments": {}}},
            {"id": 4, "method": "unknown"}]
        text = "".join(json.dumps({"jsonrpc": "2.0", **m}) + "\n" for m in messages)
        done = subprocess.run([sys.executable, str(SCRIPT), "--mcp", "--root", str(self.root)],
                              input=text.encode(), capture_output=True, timeout=30)
        replies = [json.loads(line) for line in done.stdout.splitlines()]
        self.assertEqual([r["id"] for r in replies], [1, 2, 3, 4])
        self.assertTrue(replies[1]["result"]["tools"][0]["annotations"]["readOnlyHint"])
        data = json.loads(replies[2]["result"]["content"][0]["text"])
        self.assertEqual(len(data["sessions"][0]["agents"]), 5)
        self.assertIn("error", replies[3])

    def test_setup_keeps_other_settings(self):
        path = Path(self.temp.name) / "Claude" / "claude_desktop_config.json"
        path.parent.mkdir()
        path.write_text('{"theme": "x", "mcpServers": {"other": {"command": "y"}}}', encoding="utf-8")
        self.quiet_setup(path)
        config = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(config["theme"], "x")
        self.assertEqual(set(config["mcpServers"]), {"other", "agent-monitor"})
        self.assertEqual(config["mcpServers"]["agent-monitor"]["args"][-4:],
                         ["--root", str(self.root), "--root", str(self.root / "second")])
        self.assertTrue(path.with_name(path.name + ".backup").exists())

    def test_setup_leaves_a_broken_file_alone(self):
        path = Path(self.temp.name) / "claude_desktop_config.json"
        path.write_text("{bad", encoding="utf-8")
        with self.assertRaises(SystemExit):
            self.quiet_setup(path)
        self.assertEqual(path.read_text(encoding="utf-8"), "{bad")

    def quiet_setup(self, path):
        with open(os.devnull, "w", encoding="utf-8") as null:
            before, sys.stdout = sys.stdout, null
            try:
                agent_monitor.setup([path], [self.root, self.root / "second"])
            finally:
                sys.stdout = before


if __name__ == "__main__":
    unittest.main()
