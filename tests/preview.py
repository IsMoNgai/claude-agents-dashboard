"""Open the dashboard with sample data, check every page, and save pictures to .preview/.

Needs Playwright once:  pip install playwright && playwright install chromium
Run:                    python tests/preview.py            (add --readme to refresh screenshot.png)
"""
import json
import re
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import agent_monitor  # noqa: E402
import sample  # noqa: E402

FAKE = """window.claude={use:async()=>({watchTool(server,tool,input,handler){setTimeout(()=>handler(
  tool==="list_triggers"?{type:"data",result:{payload:%s}}:%s),30)}})}"""
OFFLINE = '{type:"error",error:{code:"server_not_connected"}}'
# name, width, language, theme, is the computer connected
LOOKS = [("wide-zh-night", 1100, "zh-HK", "dark", True), ("phone-zh-day", 390, "zh-HK", "light", True),
         ("medium-en-night", 720, "en-US", "dark", False), ("small-en-day", 360, "en-US", "light", True)]
SPRITE = re.compile(r'^(\w+):\{n:"[^"]+"(.*?)r:"([^"]+)"', re.M)


def check_sprites():
    """Every drawing must fit its square grid."""
    problems = []
    sprites = SPRITE.findall((ROOT / "index.html").read_text(encoding="utf-8"))
    for name, options, rows in sprites:
        size = int((re.search(r"\bw:(\d+)", options) or [0, 20])[1])
        rows = rows.split("|")
        full = "f:1" in options
        if len(rows) > size or any(len(r) > size or (not full and len(r) not in (size, size // 2)) for r in rows):
            problems.append(f"{name}: rows do not fit a {size} by {size} grid")
    return problems, len(sprites)


def main():
    out = ROOT / ".preview"
    out.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp) / "projects"
        sample.write(root)
        agents = json.dumps(agent_monitor.Monitor(root).snapshot(24))
    online = '{type:"data",result:{payload:%s}}' % agents
    problems, drawn = check_sprites()
    with sync_playwright() as play:
        browser = play.chromium.launch()
        for name, width, language, theme, connected in LOOKS:
            page = browser.new_page(viewport={"width": width, "height": 1000}, locale=language, color_scheme=theme)
            page.on("pageerror", lambda error, name=name: problems.append(f"{name}: {error}"))
            page.add_init_script(FAKE % (json.dumps(sample.tasks()), online if connected else OFFLINE))
            for view in ("dashboard", "doctor", "characters", "help"):
                page.goto((ROOT / "index.html").as_uri() + "#" + view)
                page.wait_for_timeout(900)
                if page.evaluate("document.documentElement.scrollWidth>innerWidth"):
                    problems.append(f"{name}/{view}: wider than the screen")
                if page.locator("[data-view]:visible").count() != 1:
                    problems.append(f"{name}/{view}: wrong number of pages showing")
                page.screenshot(path=str(out / f"{name}-{view}.png"), full_page=True)
                if "--readme" in sys.argv and (name, view) == ("wide-zh-night", "dashboard"):
                    page.locator("#say-en").click()
                    page.screenshot(path=str(ROOT / "screenshot.png"))
                    page.locator("#say-zh").click()
            names = page.locator("#pets figcaption [lang=en]").all_text_contents()
            if len(names) != drawn or "undefined" in names:
                problems.append(f"{name}: {drawn} drawings but {len(names)} named characters")
            page.close()
        browser.close()
    print("\n".join(problems) or f"All pages are fine. Pictures are in {out}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
