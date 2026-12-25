"""The rules in CLAUDE.md that a machine can check. What needs a browser is in preview.py."""
import ast
import hashlib
import re
import sys
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import agent_monitor  # noqa: E402
import sample  # noqa: E402

PAGE = (ROOT / "index.html").read_text(encoding="utf-8")
MONITOR = (ROOT / "agent_monitor.py").read_text(encoding="utf-8")
HAN = re.compile(r"[\u3400-\u9fff]")
# Words that are the same in both languages, or that name a language.
SAME = {"Claude", "Claude Code", "GitHub", "Python", "中文", "English", "Project"}


class Parts(HTMLParser):
    """Splits the page into its styles, its scripts, and the labels written straight into the HTML."""
    EMPTY = {"meta", "link", "br", "img", "input", "hr", "path", "source"}

    def __init__(self):
        super().__init__()
        self.open, self.styles, self.scripts, self.labels, self.loose, self.tags = [], "", "", [], [], []
        self.feed(PAGE)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.tags.append((tag, attrs, self.getpos()[0]))
        if tag not in self.EMPTY:
            self.open.append((tag, attrs))
        if tag == "span" and "t" in (attrs.get("class") or "").split():
            self.labels.append({"line": self.getpos()[0]})

    def handle_endtag(self, tag):
        if tag in ("style", "script"):
            setattr(self, tag + "s", getattr(self, tag + "s") + "\n")
        while self.open and self.open.pop()[0] != tag:
            pass

    def handle_data(self, text):
        inside = self.open[-1][0] if self.open else ""
        if inside in ("style", "script"):
            setattr(self, inside + "s", getattr(self, inside + "s") + text)
        elif text.strip() and inside != "title":
            language = next((a["lang"] for _, a in reversed(self.open[1:]) if a.get("lang")), "")
            if language and self.labels:
                self.labels[-1][language] = self.labels[-1].get(language, "") + text.strip()
            elif re.search(r"[^\W\d_]", text) and text.strip(" :") not in SAME:
                self.loose.append((self.getpos()[0], text.strip()))


PARTS = Parts()
CSS = re.sub(r"/\*.*?\*/", "", PARTS.styles, flags=re.S)
JS = PARTS.scripts


def arguments(code, start):
    """The arguments of a call whose bracket opens at start, as written."""
    found, begin, depth, at = [], start + 1, 0, start
    while at < len(code):
        c = code[at]
        if c in "\"'":
            at = string_end(code, at)
        elif c == "`":
            at = template_end(code, at)
        elif c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
            if not depth:
                return [*found, code[begin:at].strip()]
        elif c == "," and depth == 1:
            found.append(code[begin:at].strip())
            begin = at + 1
        at += 1
    raise ValueError(f"no end to the call at {code[start - 20:start + 40]}")


def string_end(code, at):
    quote, at = code[at], at + 1
    while code[at] != quote:
        at += 2 if code[at] == "\\" else 1
    return at


def template_end(code, at):
    at += 1
    while code[at] != "`":
        if code[at] == "\\":
            at += 1
        elif code.startswith("${", at):
            at, depth = at + 2, 1
            while depth:
                c = code[at]
                if c in "\"'":
                    at = string_end(code, at)
                elif c == "`":
                    at = template_end(code, at)
                depth += (c == "{") - (c == "}")
                at += 1
            continue
        at += 1
    return at


def block(name):
    """The object or function that follows `name` in the script, with its brackets."""
    start = JS.index("{", JS.index(name))
    depth = 0
    for at in range(start, len(JS)):
        depth += (JS[at] == "{") - (JS[at] == "}")
        if not depth:
            return JS[start:at + 1]


def keys(name):
    """The names in the object that follows `name`, without those of objects inside it."""
    entries = arguments(JS, JS.index("{", JS.index(name)))
    return {entry.split(":")[0].strip() for entry in entries if entry}


def rules(css):
    """Every selector with its declarations, also those inside @media."""
    return re.findall(r"([^{}]+)\{([^{}]*)\}", css)


class Rules(unittest.TestCase):
    def test_every_label_has_both_languages(self):
        for label in PARTS.labels:
            self.assertTrue(label.get("zh-HK") and label.get("en"), f"index.html:{label['line']}: a label lacks a language")
        self.assertEqual(PARTS.loose, [], "put this text in <span class=\"t\"> with both languages")
        for tag, attrs, line in PARTS.tags:
            for name in ("aria-label", "title", "placeholder", "alt"):
                words = attrs.get(name)
                if words and words not in SAME:
                    self.assertTrue(HAN.search(words) and re.search("[A-Za-z]{2}", words), f"index.html:{line}: {name}=\"{words}\" needs both languages")

    def test_every_label_in_script_has_both_languages(self):
        calls = [m.end() - 1 for m in re.finditer(r"(?<![\w$.])T\(", JS)]
        self.assertGreater(len(calls), 200, "the search for T() no longer works")
        for at in calls:
            given = arguments(JS, at)
            if given[0].startswith("..."):
                continue
            wrote = "T(" + ",".join(given)[:80]
            self.assertGreaterEqual(len(given), 2, f"{wrote}: English is missing")
            zh, en = given[:2]
            if en[0] in "\"'" and en[-1] == en[0]:
                self.assertFalse(HAN.search(en), f"{wrote}: the second text should be English")
                self.assertTrue(len(en) > 2 or len(zh) <= 2, f"{wrote}: English is empty")
            if zh[0] in "\"'" and zh[-1] == zh[0]:
                self.assertTrue(len(zh) > 2 or len(en) <= 2, f"{wrote}: Cantonese is empty")

    def test_pixel_art_only(self):
        for smooth in (r"(linear|radial|conic)-gradient", r"\bblur\(", r"<(linear|radial)Gradient"):
            self.assertNotRegex(CSS + JS, smooth, "use flat colours and dithering")
        for selector, body in rules(CSS):
            for moves in re.findall(r"(?:^|;)\s*(?:animation|transition)\s*:\s*([^;]+)", body):
                for one in re.split(r",(?![^(]*\))", moves):
                    self.assertRegex(one, r"step|none", f"{selector.strip()}: movement goes in steps, not {one}")

    def test_artifact_limits(self):
        for url in re.findall(r"url\(\s*[\"']?(https?://[^)\"']+)", CSS + JS) + [
                a.get("src") or a.get("href") for t, a, _ in PARTS.tags if t in ("script", "link", "img", "iframe") and (a.get("src") or a.get("href"))]:
            self.assertRegex(url, r"^https://(cdnjs\.cloudflare\.com|cdn\.jsdelivr\.net)/", "an artifact loads from cdnjs or jsDelivr only")
        for call in (r"(?<![\w$.])(alert|confirm|prompt)\(", r"(?<![\w$.])(fetch|importScripts|import)\(",
                     r"new (XMLHttpRequest|WebSocket|EventSource|Worker)\b", r"\.sendBeacon\(", r"\.download\s*=|\sdownload[=>]"):
            self.assertNotRegex(JS, call, "an artifact has no pop-up boxes, downloads or outside requests")

    def test_storage_may_be_missing(self):
        for use in re.finditer(r"\blocalStorage\b", JS):
            start, depth = JS.rfind("try{", 0, use.start()), 0
            self.assertGreater(start, -1)
            for c in JS[start + 3:use.start()]:
                depth += (c == "{") - (c == "}")
                self.assertGreater(depth, 0, "put localStorage in try/catch: " + JS[use.start() - 60:use.end() + 40])

    def test_phone_rules_stay_together(self):
        self.assertEqual(len(re.findall(r"@media\s*\(max-width:\s*600px\)", CSS)), 1, "keep all phone rules in one block")
        self.assertGreater(CSS.index("@media(max-width:600px)"), CSS.rindex("#bed{"), "phone rules come after #bed, so that they win")
        for selector, body in rules(CSS):
            if "position:fixed" in body and re.search(r"(?<![-\w])bottom:(?!auto)", body) and selector.strip() != ".bub":   # bubbles may rise behind the tabs
                self.assertIn("var(--bar)", body, f"{selector.strip()}: leave room for the tabs with --bar")

    @unittest.skipUnless(hasattr(sys, "stdlib_module_names"), "needs Python 3.10")
    def test_standard_library_only(self):
        for name in ("agent_monitor.py", "stop_hook.py"):
            for node in ast.walk(ast.parse((ROOT / name).read_text(encoding="utf-8"))):
                used = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module] if isinstance(node, ast.ImportFrom) else []
                for module in used:
                    self.assertIn(module.split(".")[0], {*sys.stdlib_module_names, "stop_hook"}, f"{name} may only use the standard library")

    def test_records_are_only_read(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "projects"
            sample.write(root)
            sample.write_other(root)
            sample.write_needs(root)
            look = lambda: {p.relative_to(root): (p.stat().st_mtime_ns, hashlib.sha256(p.read_bytes()).digest()) if p.is_file() else None
                            for p in root.rglob("*")}
            before, monitor = look(), agent_monitor.Monitor(root)
            for hours in (24, 720):
                self.assertTrue(monitor.snapshot(hours)["sessions"])
            monitor.choose({"f:session": [1, {"name": "x", "role": ""}]})
            monitor.stop("session")
            self.assertEqual(look(), before, "agent_monitor.py must never change Claude Code's records")

    def test_page_and_monitor_use_the_same_words(self):
        codes = set(re.findall(r'\badd\(\d, "(\w+)"', MONITOR))
        self.assertTrue(codes)
        self.assertEqual(codes, keys("const RX="), "checkup() and RX must have the same checks")
        self.assertEqual(codes, keys("const GIST="), "checkup() and GIST must have the same checks")
        self.assertEqual({*agent_monitor.WEIGHT, "general"}, keys("const DOCTORS="), "WEIGHT and DOCTORS must have the same kinds")
        needs = re.search(r"def needs\(.*?(?=\n    def )", MONITOR, re.S)[0]
        self.assertEqual(set(re.findall(r'(?:return|else) "(\w+)"', needs)), keys("const NEED="), "needs() and NEED must have the same reasons")
        kinds = re.search(r"\[(\w+)\]:", agent_monitor.clean_choices.__doc__ + MONITOR[MONITOR.index("def clean_choices"):])[1]
        self.assertEqual(set(kinds), keys("const TIDY="), "clean_choices() and TIDY must know the same choices")

    def test_names_that_people_have_set_up(self):
        self.assertEqual(agent_monitor.SERVER_NAME, "agent-monitor")
        self.assertEqual(agent_monitor.Monitor(ROOT).notes.name, "dashboard-choices.json")
        for name in ("index.html", "agent_monitor.py", "README.md", "CLAUDE.md"):
            for word in ("agent-monitor", "get_agents", "save_choices"):
                self.assertIn(word, (ROOT / name).read_text(encoding="utf-8"), f"{name} should name {word}")

    def test_every_push_runs_every_check(self):
        flows = [f.read_text(encoding="utf-8") for f in (ROOT / ".github/workflows").glob("*.yml")]
        for check in ("python -m unittest discover tests", "python tests/check_private.py", "python tests/preview.py"):
            self.assertTrue(any(re.search(r"^on: \[push\b", flow, re.M) and f"run: {check}\n" in flow for flow in flows),
                            f"GitHub should run `{check}` on every push")

    def test_five_pages(self):
        pages = [a["data-view"] for _, a, _ in PARTS.tags if "data-view" in a]
        self.assertEqual(set(pages), {"dashboard", "office", "doctor", "characters", "help"})

    def test_every_character_has_two_names(self):
        ids = {k for name in ("const pets=", "const chain=", "const past=") for k in re.findall(r"^(\w+):\{n:", block(name), re.M)}
        self.assertGreater(len(ids), 20)
        self.assertEqual(ids, set(re.findall(r"(\w+):\"", block("const EN="))), "EN needs one name for each character")

    def test_the_example_has_every_field(self):
        with tempfile.TemporaryDirectory() as temp:
            sample.write(Path(temp) / "projects")
            session = agent_monitor.Monitor(Path(temp) / "projects").snapshot(24)["sessions"][0]
        example = block("function example()")
        for field in session:
            self.assertRegex(example, rf"\b{field}\b", f"example() lacks the session's field {field}")


if __name__ == "__main__":
    unittest.main()
