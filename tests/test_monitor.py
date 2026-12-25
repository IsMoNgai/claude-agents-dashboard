"""Tests for agent_monitor.py. Standard library only: python -m unittest discover tests"""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "agent_monitor.py"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
import agent_monitor  # noqa: E402
import sample  # noqa: E402
import stop_hook  # noqa: E402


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

    def test_who_is_resting(self):
        sample.write_resting(self.root)
        monitor = agent_monitor.Monitor(self.root)
        data = monitor.snapshot(24)
        self.assertEqual([s["id"] for s in data["resting"]["list"]], ["album", "camp"])       # newest first
        self.assertEqual([s["project"] for s in data["sessions"]], ["sample-app"])            # a new file is not news
        self.assertEqual({s["id"] for s in monitor.snapshot(168)["sessions"]}, {"session", "album"})
        self.assertEqual(set(data["resting"]["list"][0]), {"id", "title", "project", "cwd", "last", "count"})
        with (self.root / "sample-camp" / "camp.jsonl").open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(sample.user(1, "One more form", "sample-camp")) + "\n")
        self.assertIn("camp", [s["id"] for s in monitor.snapshot(24)["sessions"]])
        monitor.rest = None                                                                   # the list is kept for a while
        self.assertEqual([s["id"] for s in monitor.snapshot(24)["resting"]["list"]], ["album"])

    def test_resting_is_cut_short_and_carries_on(self):
        sample.write_resting(self.root)
        before = agent_monitor.READ_FOR, agent_monitor.MAX_RESTING
        try:
            agent_monitor.READ_FOR = 0                      # time for one new record at a call
            monitor, calls = agent_monitor.Monitor(self.root), 0
            while calls < 9 and (not calls or monitor.rest[1]["partial"]):
                monitor.rest, calls = None, calls + 1
                monitor.snapshot(1)
            self.assertEqual(len(monitor.rest[1]["list"]), 2)
            agent_monitor.MAX_RESTING, monitor.rest = 1, None
            data = monitor.snapshot(1)["resting"]
            self.assertEqual((len(data["list"]), data["more"]), (1, 1))
        finally:
            agent_monitor.READ_FOR, agent_monitor.MAX_RESTING = before

    def resting(self, monitor=None):
        return (monitor or agent_monitor.Monitor(self.root)).snapshot(24)["resting"]["list"]

    def test_a_project_rests_once_with_all_its_conversations(self):
        sample.write_resting(self.root)
        folder = self.root / "sample-camp"
        old = sample.user(90 * 86400, "Ask about the dates", "sample-camp")
        (folder / "older.jsonl").write_text(json.dumps(old) + "\n", encoding="utf-8")
        camp = [p for p in self.resting() if p["project"] == "sample-camp"]
        self.assertEqual([(p["id"], p["count"]) for p in camp], [("camp", 2)])
        new = sample.user(60, "Pack the bags", "sample-camp")
        (folder / "newer.jsonl").write_text(json.dumps(new) + "\n", encoding="utf-8")
        self.assertEqual([p["project"] for p in self.resting()], ["sample-album"])      # one new message is enough

    def test_a_project_is_remembered_after_its_conversations_are_deleted(self):
        sample.write_resting(self.root)
        before = self.resting()
        shutil.rmtree(self.root / "sample-camp")
        after = self.resting()
        self.assertEqual([p["project"] for p in after], [p["project"] for p in before])
        self.assertEqual((after[1]["count"], after[1]["id"]), (0, ""))
        kept = (self.root.parent / "dashboard-projects.json").read_text(encoding="utf-8")
        self.assertNotIn("Apply for", kept)                                             # nothing of what was said
        for broken in ("[", "[]", '{"a": 1, "b": ["x", "y", "z"], "c": ["/x", "y", -1]}'):
            (self.root.parent / "dashboard-projects.json").write_text(broken, encoding="utf-8")
            self.assertEqual([p["project"] for p in self.resting()], ["sample-album"])

    def test_projects_with_the_same_name_stay_apart(self):
        for owner, days in (("ann", 3), ("bob", 4)):
            folder = self.root / f"{owner}-site"
            folder.mkdir()
            row = {**sample.user(days * 86400, "Build it"), "cwd": f"/work/{owner}/site"}
            (folder / f"{owner}.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")
        self.assertEqual([p["project"] for p in self.resting()], ["ann/site", "bob/site"])
        week = agent_monitor.Monitor(self.root).snapshot(168)
        self.assertEqual({s["project"] for s in week["sessions"]}, {"sample-app", "ann/site", "bob/site"})
        self.assertEqual({p["name"] for p in week["projects"]}, {"sample-app", "ann/site", "bob/site"})
        self.assertEqual(agent_monitor.labels(["/a/x/app", "/b/x/app", "/c", "C:\\c"]),
                         {"/a/x/app": "a/x/app", "/b/x/app": "b/x/app", "/c": "c", "c:/c": "C:/c"})

    def test_local_page_is_the_full_dashboard(self):
        page = agent_monitor.local_page()
        self.assertTrue('data-view="doctor"' in page, "the local page is not index.html")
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
        self.assertEqual(found["reread"]["tokens"], 5 * 30000 // 4)
        self.assertEqual(health["verdict"], "heavy")
        self.assertAlmostEqual(100 * health["waste"] / health["load"], sum(f["percent"] for f in found.values()), delta=2)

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
        once = [row for n in range(6) for row in (
            sample.assistant(9, {**sample.tool("Bash", command="cd /work && " + "x" * 200 + f" && make {n}"), "id": str(n)}),
            sample.result(8, str(n), "no", True))]
        self.assertEqual(self.codes(self.follow(once)), {"failed"})      # they only start alike
        waits = [row for n in range(9) for row in (
            sample.assistant(9, {**sample.tool("Bash", command="sleep 55"), "id": str(n)}), sample.result(8, str(n)))]
        self.assertEqual(self.codes(self.follow(waits)), set())
        costly = [sample.assistant(9, sample.text("a"), "end_turn", (0, 60000, 0, 9), model="claude-opus-5-6")]
        self.assertEqual(self.codes(self.follow(costly), "Explore"), {"small", "model"})

    def test_usage_is_weighed_by_the_official_prices(self):
        usage = {"input_tokens": 1000, "output_tokens": 10000, "cache_read_input_tokens": 1000000,
                 "cache_creation_input_tokens": 100000, "cache_creation": {"ephemeral_1h_input_tokens": 100000}}
        row = sample.assistant(9, sample.text("a"), model="claude-opus-5-6")
        row["message"]["usage"] = usage
        self.assertAlmostEqual(self.follow([row]).tokens()["load"] / 1e6, .004 + .2 + .2 + .8)
        agent = sample.assistant(9, sample.text("a"), usage=(1000, 40000, 500000, 2000), model="claude-haiku-5-5")
        self.assertAlmostEqual(self.follow([agent]).tokens()["load"] / 1e6, .0001 + .005 + .005 + .001)
        self.assertEqual(agent_monitor.price("some-new-model"), agent_monitor.NEW_MODEL)

    def test_doctor_counts_what_a_long_conversation_costs(self):
        step = lambda size, wrote=1000: sample.assistant(9, sample.text("a"), usage=(0, wrote, size - wrote, 100))
        grow = lambda first: [step(n * 5000, 5000) for n in range(first, 32)]
        short = grow(10)                                                # just past where it was called too long before
        self.assertEqual(self.codes(self.follow(short)), set())
        brief = short + [step(210000, 50000)]                           # shortening it now would cost more than it saves
        self.assertEqual(self.codes(self.follow(brief)), set())
        self.assertEqual(self.codes(self.follow(short + [step(300000) for _ in range(60)])), {"context"})
        packed = {"type": "system", "subtype": "compact_boundary"}
        rows = short + [packed] + [step(70000, 50000)] + grow(15) + [packed] + [step(70000, 50000)] + grow(15)
        self.assertEqual(self.codes(self.follow(rows)), set())          # shortened in time, and that is no lost cache

    def test_doctor_notices_a_cache_that_ran_out(self):
        warm = lambda age, size: sample.assistant(age, sample.text("a"), usage=(0, 2000, size - 2000, 100))
        start = sample.assistant(9100, sample.text("a"), usage=(0, 60000, 0, 100))
        steps = [start] + [warm(9000 - n, 60000 + 7000 * n) for n in range(1, 20)]
        back = lambda size: sample.assistant(20, sample.text("a"), usage=(0, size, 0, 100))
        item = self.follow(steps + [back(200000), warm(10, 202000)])
        self.assertEqual(self.codes(item), {"cache"})
        self.assertEqual(item.lost, [(193000, 4 * 1.25 * (193000 - 60000))])        # a new conversation starts at 60000
        self.assertEqual(self.codes(self.follow(steps[:3] + [back(75000)])), set())     # little more than starting afresh

    def test_doctor_leaves_pictures_and_agents_alone(self):
        look = lambda n, said: [sample.assistant(9, {**sample.tool("Read", file_path="/a.png"), "id": str(n)}), sample.result(8, str(n), said)]
        picture = [{"type": "image", "source": {}}]
        self.assertEqual(self.follow([r for n in range(9) for r in look(n, picture)]).repeats, {})
        made = [r for n in range(9) for r in look(n, str(n) * 9000)]                # a command wrote it anew each time
        self.assertEqual(self.follow(made).repeats, {})
        packed = {"type": "system", "subtype": "compact_boundary"}
        self.assertEqual(self.follow(look(1, "a" * 9000) + [packed] + look(2, "a" * 9000)).repeats, {})
        self.assertEqual(self.follow(look(1, "a" * 9000) + look(2, "a" * 9000)).repeats, {"/a.png": 1})
        long = [sample.assistant(9, {**sample.tool("WebFetch", url="https://example.com"), "id": "w"}), sample.result(8, "w", "y" * 300000)]
        self.assertEqual(self.codes(self.follow(long)), {"output"})
        self.assertEqual(self.codes(self.follow(long), "web-fetch"), set())         # reading it for its boss is its job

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

    def test_who_needs_the_owner(self):
        sample.write_needs(self.root)
        needs = {s["id"]: s["needs"] for s in agent_monitor.Monitor(self.root).snapshot(24)["sessions"]}
        self.assertEqual((needs["asking"], needs["limited"], needs["session"]), ("answer", "limit", None))
        edit = [sample.user(100, "x"), sample.assistant(60, sample.tool("Edit", file_path="a.py"))]
        self.assertEqual(self.follow(edit).needs(time.time()), "allow")
        self.assertIsNone(self.follow(edit).needs(time.time() - 40))
        self.assertIsNone(self.follow(edit).needs(time.time() + 50000))
        slow = self.follow([sample.user(100, "x"), sample.assistant(90, sample.tool("Bash", command="make"))])
        self.assertIsNone(slow.needs(time.time()))
        self.assertIsNone(self.follow(edit + [sample.result(50, "Edit")]).needs(time.time()))

    def test_overview_counts_each_period_and_the_limit(self):
        before = agent_monitor.Monitor(self.root).snapshot(24)["overview"]
        self.assertEqual((before["now"]["sessions"], before["now"]["agents"]), (1, 5))
        self.assertEqual((before["usage"]["limit"], before["usage"]["hit"]), (0, None))
        sample.write_needs(self.root)
        monitor = agent_monitor.Monitor(self.root)
        view = monitor.snapshot(24)["overview"]
        self.assertEqual(view["now"]["sessions"], 3)
        self.assertEqual(view["now"]["tokens"], before["now"]["tokens"] + 10000 + 120000)
        self.assertEqual(view["before"]["tokens"], 0)
        self.assertGreaterEqual(view["usage"]["limit"], 120000)
        self.assertIs(monitor.snapshot(24)["overview"], view)
        sample.write_needs(self.root, resets=-60)
        more = Path(self.root) / "sample-notes" / "more.jsonl"
        more.write_text("".join(json.dumps(r) + "\n" for r in [
            sample.user(20, "Go on"), sample.assistant(9, sample.text("a"), usage=(0, 900000, 0, 0))]))
        self.assertEqual(agent_monitor.Monitor(self.root).snapshot(24)["overview"]["usage"]["limit"], 0)

    def test_ranking_counts_the_whole_team_in_the_period(self):
        session = agent_monitor.Monitor(self.root).snapshot(24)["sessions"][0]
        self.assertEqual(session["team"]["agents"], 5)
        self.assertGreater(session["team"]["actions"], 5)
        self.assertEqual(session["team"]["tokens"],
                         agent_monitor.Monitor(self.root).snapshot(24)["overview"]["now"]["tokens"])
        edit = lambda key, path: {"type": "tool_use", "id": key, "name": "Edit", "input": {"file_path": path}}
        result = lambda key, bad: {"type": "tool_result", "tool_use_id": key, "content": "", "is_error": bad}
        item = self.follow([sample.assistant(50 * 3600, edit("a", "/w/old.py")), sample.user(50 * 3600, [result("a", False)]),
                            sample.assistant(9, edit("b", "/w/new.py")), sample.user(8, [result("b", False)]),
                            sample.assistant(7, edit("c", "/w/no.py")), sample.user(6, [result("c", True)])])
        first = item.did[min(item.did)]                 # the last two may fall on either side of a full hour
        self.assertEqual((first, sum(item.did.values()), sorted(item.changed)), (1, 3, ["/w/new.py", "/w/old.py"]))

    def test_report_lists_each_request_and_what_it_took(self):
        note = "<system-reminder>\nx\n</system-reminder>\n"
        rows = [sample.user(900, "Fix the menu"), sample.assistant(890, sample.tool("Bash", command="ls"), usage=(0, 100, 0, 0)),
                sample.assistant(880, sample.text("## Done\n\n**Fixed** the [menu](x.py). Two more notes."), usage=(0, 50, 0, 0)),
                {**sample.user(870, "Skill text"), "isMeta": True}, {**sample.user(860, "Summary"), "isCompactSummary": True},
                sample.user(850, "Thanks"), sample.assistant(840, sample.text("Welcome"), usage=(0, 7, 0, 0)),
                sample.user(800, note + "Spoken on a voice call, by a caller: Add a cart"),
                sample.assistant(790, sample.tool("Read", file_path="/a"), usage=(0, 200, 0, 0))]
        folder = self.root / "sample-notes"
        (folder / "boss" / "subagents").mkdir(parents=True)
        (folder / "boss.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
        (folder / "boss" / "subagents" / "agent-a.jsonl").write_text("".join(json.dumps(r) + "\n" for r in [
            sample.user(885, "Look"), sample.assistant(884, sample.text("Seen"), usage=(0, 1000, 0, 0))]), encoding="utf-8")
        session = next(s for s in agent_monitor.Monitor(self.root).snapshot(24)["sessions"] if s["id"] == "boss")
        self.assertEqual([(j["ask"], j["result"], j["tokens"], j["agents"]) for j in session["jobs"]],
                         [("Add a cart", "", 200, 0), ("Fix the menu", "Fixed the menu.", 1150, 1)])

    def test_work_started_by_another_session_is_listed(self):
        note = "<system-reminder>\nLinked sessions now\n</system-reminder>\n\n"
        for name, first in (("noted", note + "Count to ten"), ("command", "<command-name>/doctor</command-name>")):
            (self.root / "sample-notes").mkdir(exist_ok=True)
            (self.root / "sample-notes" / f"{name}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in [
                sample.user(9, first), sample.assistant(5, sample.text("One"))]), encoding="utf-8")
        found = {s["id"]: s["prompt"] for s in agent_monitor.Monitor(self.root).snapshot(24)["sessions"]}
        self.assertEqual((found["noted"], found["command"]), ("Count to ten", ""))

    def test_a_long_history_is_read_in_parts(self):
        monitor = agent_monitor.Monitor(self.root)
        with mock.patch.object(agent_monitor, "READ_FOR", 0):
            seen = [monitor.overview(24, time.time() + 4 * turn) for turn in range(8)]
        self.assertTrue(seen[0]["partial"])
        self.assertFalse(seen[-1]["partial"])
        self.assertEqual((seen[-1]["now"]["sessions"], seen[-1]["now"]["agents"]), (1, 5))

    def test_works_without_the_stop_hook_file(self):
        with mock.patch.object(agent_monitor, "stop_hook", None):
            self.assertFalse(agent_monitor.Monitor(self.root).snapshot(24)["canStop"])
            self.assertEqual(agent_monitor.Monitor(self.root).stop("session"), [])
            with self.assertRaises(SystemExit):
                agent_monitor.allow_stop(True)

    def test_a_second_copy_does_not_take_the_port(self):
        first = agent_monitor.Server(("127.0.0.1", 0), agent_monitor.BaseHTTPRequestHandler)
        port = first.server_address[1]
        first.RequestHandlerClass = agent_monitor.make_handler(agent_monitor.Monitor(self.root), port)
        threading.Thread(target=first.serve_forever, daemon=True).start()
        self.addCleanup(first.server_close)
        self.addCleanup(first.shutdown)
        with self.assertRaises(OSError):
            agent_monitor.Server(("127.0.0.1", port), agent_monitor.BaseHTTPRequestHandler)
        self.assertTrue(agent_monitor.already_running(f"http://127.0.0.1:{port}"))

    def test_one_message_on_many_lines_is_spent_once(self):
        item = self.follow([sample.assistant(9, sample.text("a"), key="m"), sample.assistant(8, sample.text("b"), key="m")])
        self.assertEqual(sum(item.spent.values()), 3600)

    def test_newer_windows_app_settings_are_found(self):
        home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, home)
        env = {"LOCALAPPDATA": str(home), "APPDATA": str(home / "Roaming")}
        with mock.patch.dict(os.environ, env), mock.patch.object(agent_monitor.sys, "platform", "win32"):
            if os.name != "nt":
                self.skipTest("Windows paths")
            old = agent_monitor.desktop_configs()
            self.assertEqual(old, [home / "Roaming/Claude/claude_desktop_config.json"])
            new = home / "Claude-Data/claude_abc/claude_desktop_config.json"
            new.parent.mkdir(parents=True)
            new.write_text("{}")
            self.assertEqual(agent_monitor.desktop_configs(), [new])

    def allow(self):
        """Point the stop requests and settings at a throwaway folder."""
        home = Path(tempfile.mkdtemp())
        old = stop_hook.STOPS
        stop_hook.STOPS = home / "dashboard-stops"
        self.addCleanup(lambda: (setattr(stop_hook, "STOPS", old), shutil.rmtree(home)))
        return home

    def test_stop_hook_stops_one_thing_once(self):
        folder = self.allow() / "dashboard-stops"
        folder.mkdir()
        agent = {"session_id": "boss", "agent_id": "a1"}
        self.assertIsNone(stop_hook.answer(agent, folder))
        (folder / "a1").write_text("")
        self.assertIsNone(stop_hook.answer({"session_id": "boss"}, folder))
        self.assertIsNone(stop_hook.answer({"session_id": "boss", "agent_id": "a2"}, folder))
        self.assertIs(stop_hook.answer(agent, folder)["continue"], False)
        self.assertIsNone(stop_hook.answer(agent, folder))
        (folder / "boss").write_text("")
        self.assertIsNone(stop_hook.answer({"session_id": "boss"}, folder, time.time() + 700))
        for bad in ({}, {"session_id": "../boss"}, {"session_id": 5}):
            self.assertIsNone(stop_hook.answer(bad, folder))

    def test_stop_is_asked_for_only_when_allowed_and_running(self):
        home = self.allow()
        (home / "settings.json").write_text('{"theme": "dark"}')
        monitor = agent_monitor.Monitor(self.root)
        session = monitor.snapshot(24)["sessions"][0]
        busy = [a["id"] for a in session["agents"] if a["status"] == "running"]
        idle = [a["id"] for a in session["agents"] if a["status"] != "running"]
        self.assertEqual(monitor.stop(f"{session['id']}/{busy[0]}"), [])
        with contextlib.redirect_stdout(io.StringIO()):
            agent_monitor.allow_stop(True)
            agent_monitor.allow_stop(True)
        self.assertEqual(len(json.loads((home / "settings.json").read_text())["hooks"]["PreToolUse"]), 1)
        self.assertEqual(monitor.stop(f"{session['id']}/{busy[0]}"), [busy[0]])
        self.assertEqual([p.name for p in stop_hook.STOPS.iterdir()], [busy[0]])
        self.assertEqual(monitor.stop(f"{session['id']}/{idle[0]}"), [])
        self.assertEqual(monitor.stop("../../etc"), [])
        self.assertLessEqual(set(busy), set(monitor.stop(session["id"])))
        with contextlib.redirect_stdout(io.StringIO()):
            agent_monitor.allow_stop(False)
        self.assertEqual(json.loads((home / "settings.json").read_text()), {"theme": "dark"})

    def test_only_the_local_page_may_stop_work(self):
        self.allow()
        server = ThreadingHTTPServer(("127.0.0.1", 0), None)
        port = server.server_address[1]
        server.RequestHandlerClass = agent_monitor.make_handler(agent_monitor.Monitor(self.root), port)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        own = {"Origin": f"http://127.0.0.1:{port}", "Content-Type": "application/json"}

        def post(headers, body=b'{"target": "x"}', path="stop"):
            try:
                return urllib.request.urlopen(urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/{path}", body, headers)).status
            except urllib.error.HTTPError as error:
                error.close()
                return error.code
        self.assertEqual(post(own), 200)
        self.assertEqual(post({**own, "Origin": "https://example.com"}), 403)
        self.assertEqual(post({"Content-Type": "application/json"}), 403)
        self.assertEqual(post({**own, "Content-Type": "text/plain"}), 403)
        self.assertEqual(post(own, b"[]"), 400)
        choice = b'{"choices": {"f:a": [9, null]}}'
        self.assertEqual(post({**own, "Origin": "https://example.com"}, choice, "choices"), 403)
        self.assertEqual(post(own, b"[]", "choices"), 400)
        self.assertEqual(agent_monitor.Monitor(self.root).choices(), {})
        self.assertEqual(post(own, choice, "choices"), 200)
        self.assertEqual(agent_monitor.Monitor(self.root).choices(), {"f:a": [9, None]})

    def test_choices_from_two_pages_are_kept_together(self):
        one, two = agent_monitor.Monitor(self.root), agent_monitor.Monitor(self.root)
        one.choose({"f:a": [100, {"name": "A"}], "r:a": [100, {"n": 2, "why": []}]})
        two.choose({"r:a": [200, {"n": 5, "why": []}], "l:sky": [150, "dark"], "n:project:a": [160, {"v": "sleep", "at": 1}], "t:project:a": [170, "month"], "d:task|9": [180, "no"]})
        one.choose({"r:a": [120, {"n": 1, "why": []}], "f:a": [300, None]})     # an older mark, and hired back
        self.assertEqual(two.snapshot(24)["choices"], {
            "f:a": [300, None], "r:a": [200, {"n": 5, "why": []}], "l:sky": [150, "dark"],
            "n:project:a": [160, {"v": "sleep", "at": 1}], "t:project:a": [170, "month"], "d:task|9": [180, "no"]})
        self.assertEqual(sorted(p.name for p in self.root.parent.glob("dashboard-choices*")),
                         ["dashboard-choices.json", "dashboard-choices.json.lock"])

    def test_choices_written_at_the_same_moment_are_all_kept(self):
        write = lambda who: [agent_monitor.Monitor(self.root).choose({f"f:{who}-{n}": [n + 1, "a"]}) for n in range(15)]
        with ThreadPoolExecutor(4) as pool:
            list(pool.map(write, range(4)))
        self.assertEqual(len(agent_monitor.Monitor(self.root).choices()), 60)

    def test_choices_are_checked_before_use(self):
        monitor, far = agent_monitor.Monitor(self.root), int((time.time() + 1e6) * 1000)
        for bad in (None, [], {"x:a": [1, "a"]}, {"f:a": "a"}, {"f:a": [True, "a"]}, {"f:a": [0, "a"]}, {"f:a": [far, "a"]},
                    {"f:a": [1, 5]}, {"f:a": [1, "a" * 7000]}, {"f:a": [1, "\ud83d"]}, {"f:" + "a" * 400: [1, "a"]}):
            self.assertEqual(monitor.choose(bad), 0, bad)
        self.assertFalse(monitor.notes.exists())
        monitor.choose({f"f:{n}": [n + 1, "a"] for n in range(1000)})
        self.assertEqual(len(monitor.choices()), agent_monitor.MAX_CHOICES)
        self.assertIn("f:999", monitor.choices())
        monitor.choose({**{f"d:task|{n}": [n + 5000, "yes"] for n in range(1000)}, "d:task": [2000, "off"]})
        kept = monitor.choices()                    # answers about runs are many, and must not push out a choice
        self.assertEqual(sum("|" in key for key in kept), agent_monitor.MAX_ANSWERS)
        self.assertTrue({"f:999", "d:task", "d:task|999"} <= set(kept))
        self.assertEqual(len(kept), agent_monitor.MAX_CHOICES + agent_monitor.MAX_ANSWERS)
        monitor.notes.write_text("{broken", encoding="utf-8")
        self.assertEqual(monitor.snapshot(24)["choices"], {})

    def test_mcp_conversation(self):
        messages = [
            {"id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
            {"method": "notifications/initialized"},
            {"id": 2, "method": "tools/list"},
            {"id": 3, "method": "tools/call", "params": {"name": "get_agents", "arguments": {}}},
            {"id": 4, "method": "unknown"},
            {"id": 5, "method": "tools/call", "params": {"name": "save_choices", "arguments": {"choices": {"f:a": [9, None]}}}},
            {"id": 6, "method": "tools/call", "params": {"name": "get_agents", "arguments": {}}}]
        text = "".join(json.dumps({"jsonrpc": "2.0", **m}) + "\n" for m in messages)
        done = subprocess.run([sys.executable, str(SCRIPT), "--mcp", "--root", str(self.root)],
                              input=text.encode(), capture_output=True, timeout=30)
        replies = [json.loads(line) for line in done.stdout.splitlines()]
        self.assertEqual([r["id"] for r in replies], [1, 2, 3, 4, 5, 6])
        self.assertTrue(replies[1]["result"]["tools"][0]["annotations"]["readOnlyHint"])
        data = json.loads(replies[2]["result"]["content"][0]["text"])
        self.assertEqual(len(data["sessions"][0]["agents"]), 5)
        self.assertIn("error", replies[3])
        self.assertFalse(replies[1]["result"]["tools"][1]["annotations"]["readOnlyHint"])
        self.assertEqual(json.loads(replies[5]["result"]["content"][0]["text"])["choices"], {"f:a": [9, None]})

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
