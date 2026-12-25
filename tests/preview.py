"""Open the dashboard with sample data, check every page, and save pictures to .preview/.

Needs Playwright once:  pip install playwright && playwright install chromium
Run:                    python tests/preview.py            (add --readme to refresh screenshot.png and office.png)
"""
import json
import re
import sys
import tempfile
import threading
import time
import traceback
from datetime import datetime, timedelta
from http.server import ThreadingHTTPServer
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from playwright.sync_api import Error, sync_playwright

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import agent_monitor  # noqa: E402
import sample  # noqa: E402

agent_monitor.stop_allowed = lambda: False      # whatever the owner of this computer chose

FAKE = """window.claude={use:async name=>name==="db"?{doc:()=>({onSnapshot(next){setTimeout(()=>next({exists:false,metadata:{fromCache:false},data:()=>undefined}),30)},set:async()=>{},delete:async()=>{}}),collection:()=>({onSnapshot(next){setTimeout(()=>next(
  {metadata:{fromCache:false},docs:%s.map(d=>({id:d.id,data:()=>d}))}),30)}})}:{watchTool(server,tool,input,handler){
  if(tool==="get_agents")window.feed=payload=>handler({type:"data",result:{payload}});
  setTimeout(()=>handler(tool==="list_triggers"?{type:"data",result:{payload:%s}}:%s),30);return()=>{}}}}"""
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


def check_local(browser, out):
    """The page agent_monitor.py serves must follow a change within a couple of seconds."""
    problems = []
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp) / "projects"
        root.mkdir()
        server = ThreadingHTTPServer(("127.0.0.1", 0), None)
        port = server.server_address[1]
        server.RequestHandlerClass = agent_monitor.make_handler(agent_monitor.Monitor(root), port)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        page = browser.new_page(viewport={"width": 1100, "height": 1000}, locale="en-US")
        page.on("pageerror", lambda error: problems.append(f"local: {error}"))
        page.goto(f"http://127.0.0.1:{port}/")
        cards = page.locator("#c-list article")
        page.locator("[data-try='1']").click()              # nothing here yet, so the example is offered
        if cards.count() != 3 or page.locator("#d-list article").count() != 3:
            problems.append("local: the example should show 3 projects")
        page.screenshot(path=str(out / "example.png"), full_page=True)
        if page.locator("#did-list article").count() != 1 or page.locator("#did-list .marks svg").count() != 7:
            problems.append("local: the example should ask about one task, and show its last answers")
        page.locator("#did-list [data-did=yes]").click()
        cards.locator("[data-fire]:visible").first.click()
        page.locator("[data-try='']").click()
        if cards.count() or page.evaluate("/example/.test(localStorage.getItem('book'))"):
            problems.append("local: the example left something behind")
        sample.write(root)
        page.wait_for_timeout(2500)
        if page.locator("#try").is_visible():
            problems.append("local: the example is offered although there is real work")
        before = cards.count()
        sample.write_other(root)
        page.wait_for_timeout(2500)
        if not 0 < before < page.locator("#c-list article").count():
            problems.append("local: new sessions did not appear by themselves")
        page.locator("#c-list summary").first.click()
        if "claude --resume" not in page.locator("#c-list").inner_text():
            problems.append("local: the line that reopens a conversation is missing")
        if page.locator("#sched").is_visible():
            problems.append("local: scheduled tasks cannot be read here, so their section should be hidden")
        if page.locator("#chats").is_visible():
            problems.append("local: chats cannot be read here, so their section should be hidden")
        page.screenshot(path=str(out / "local.png"), full_page=True)
        sample.write_resting(root)
        page.goto(f"http://127.0.0.1:{port}/#office")
        page.reload()
        home, desk = page.locator("#homes [data-who='project:sample-album']"), page.locator("#office [data-who='project:sample-album']")
        home.wait_for(state="attached")
        with (root / "sample-album" / "album.jsonl").open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(sample.user(1, "Now the holiday photos", "sample-album")) + "\n")
        try:  # they take the stairs
            page.locator("#office [data-who='project:sample-album']:not(.step)").wait_for(state="attached", timeout=20000)
        except Error:
            pass
        if home.count() or not desk.count():
            problems.append("local: whoever gets a new message should leave home and be at a desk")
        page.goto(f"http://127.0.0.1:{port}/#doctor")
        page.locator("[data-pick=yes]:visible").first.click()
        link = page.locator("#d-list a.go:visible").first.get_attribute("href") or ""
        page.evaluate("document.addEventListener('click',e=>e.preventDefault())")       # no test may open the real app
        page.evaluate("location.hash='#dashboard'")
        wake = page.locator("#t-list article[data-id='project:sample-camp'] a[data-nap=wake]:visible")
        start = wake.get_attribute("href")
        wake.click()
        page.locator("#t-list [data-nap=undo]").wait_for()
        if not start.startswith("claude://code/new?q=I%20want") or "summer%20camp" not in start or not start.endswith("&folder=%2Fprojects%2Fsample-camp"):
            problems.append(f"local: Wake up should open a new conversation in the project's folder, not {start[:80]}")
        if not link.startswith("claude://code/new?q=") or "&folder=%2Fprojects%2F" not in link:
            problems.append(f"local: Start should open Claude Code in the project's folder, not {link[:80]}")
        page.screenshot(path=str(out / "local-doctor.png"), full_page=True)
        page.close()
        server.shutdown()
        server.server_close()
    return problems


# The Claude app and a phone: both reach the artifact's database, only the app reaches the computer.
APP = """{const poll=(ask,next,ms)=>{let old;const go=async()=>{const v=await ask(),t=JSON.stringify(v);if(t!==old){old=t;next(v)}};go();const i=setInterval(go,ms);return()=>clearInterval(i)};
window.claude={use:async name=>name==="db"?{doc:path=>({onSnapshot(next){return poll(()=>dbGet(path),v=>next({exists:!!v,metadata:{fromCache:false},data:()=>v||undefined}),200)},set:v=>dbSet(path,v),delete:()=>dbSet(path,null)}),
  collection:()=>({onSnapshot(next){next({metadata:{fromCache:false},docs:[]})}})}:{callTool:(server,tool,input)=>saveToFile(input.choices),watchTool(server,tool,input,handler){
  if(tool==="list_triggers")return poll(tasks,payload=>handler({type:"data",result:{payload}}),300);
  if(%s){setTimeout(()=>handler({type:"error",error:{code:"server_not_connected"}}));return()=>{}}
  return poll(()=>agents(input.hours),payload=>handler({type:"data",result:{payload}}),300)}}}}"""


def check_sync(browser):
    """A choice made on the local page, in the Claude app or on a phone must reach the other two."""
    problems, db, jobs = [], {}, {"data": sample.tasks()["data"][:1], "has_more": False}
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp) / "projects"
        sample.write(root)
        sample.write_other(root)
        sample.write_resting(root)
        server = ThreadingHTTPServer(("127.0.0.1", 0), None)
        port, monitor = server.server_address[1], agent_monitor.Monitor(root)
        server.RequestHandlerClass = agent_monitor.make_handler(agent_monitor.Monitor(root), port)
        threading.Thread(target=server.serve_forever, daemon=True).start()

        def device(name, phone=None):
            page = browser.new_context(locale="en-US").new_page()
            page.set_default_timeout(8000)
            page.on("pageerror", lambda error: problems.append(f"sync, {name}: {error}"))
            if phone is None:
                page.goto(f"http://127.0.0.1:{port}/")
                return page
            page.expose_function("dbGet", db.get)
            page.expose_function("dbSet", lambda path, value: db.update({path: value}))
            page.expose_function("agents", monitor.snapshot)
            page.expose_function("tasks", lambda: jobs)
            page.expose_function("saveToFile", monitor.choose)
            page.add_init_script(APP % json.dumps(phone))
            page.goto((ROOT / "index.html").as_uri())
            return page
        app, local = device("app", False), device("local")
        local.locator("#c-list article").first.wait_for()
        app.locator("[data-phone=on]").click()
        phone = device("phone", True)
        phone.locator("#c-list article").first.wait_for()
        pages = {"local": local, "app": app, "phone": phone}

        def everywhere(what, test, value):
            for name, page in pages.items():
                try:
                    page.wait_for_function(test, arg=value, timeout=8000)
                except Error:
                    problems.append(f"sync: {what} did not reach {name}")
        phone.evaluate("location.hash='#office'")
        for place in ("#homes [data-who='project:sample-album']", "#cave [data-who='project:sample-camp']"):
            phone.locator(place).wait_for(state="attached")
        phone.evaluate("location.hash='#dashboard'")
        gone = "id=>document.querySelector(`#fired [data-hire='${id}']`)"
        for name, page in pages.items():
            button = page.locator("#c-list article>div>.row>[data-fire]").first
            who = button.get_attribute("data-fire")
            button.click()
            everywhere(f"firing on {name}", gone, who)
            page.locator(f"#fired [data-hire='{who}']").evaluate("b=>b.click()")
            everywhere(f"hiring back on {name}", f"id=>!({gone})(id)", who)
        camp = "#t-list article[data-id='project:sample-camp'] "
        phone.locator(camp + "[data-nap=wake]").click()
        everywhere("waking someone", "at=>document.querySelector(at+'p a.go')||/Awake/.test(document.querySelector(at).innerText)", camp)
        if "Back at your computer" not in phone.locator(camp).inner_text():
            problems.append("sync: a phone cannot open the project, and should say so")
        phone.locator(camp + "[data-nap=undo]").click()
        everywhere("taking that back", "at=>document.querySelector(at+'[data-nap=sleep]')", camp)
        app.locator("[data-nudge=off]:visible").click()
        everywhere("turning off the weekly question", "()=>document.getElementById('thaw').hidden", None)
        app.evaluate("location.hash='#office'")
        app.locator("#floors [data-floor=ice]").click()
        app.locator("#o-ice [data-nudge=on]").click()
        everywhere("turning it on again", "()=>!document.getElementById('thaw').hidden", None)
        app.locator("#cave .who").first.click()
        app.locator("#o-card [data-k=pace] summary").click()
        app.locator("#o-card [data-pace=free]").click()
        everywhere("another pace", "()=>document.getElementById('thaw').hidden", None)
        app.evaluate("location.hash='#dashboard'")
        did = """now=>JSON.stringify(Object.entries(JSON.parse(localStorage.getItem("book"))).filter(([k])=>k.startsWith("d:task-one|")).map(([k,x])=>x[1]))===now"""
        phone.locator("#did-list [data-did=yes]").click()
        everywhere("an answer about a run", did, '["yes"]')
        app.locator("#did").wait_for(state="hidden")
        phone.locator("#did-list [data-did=undo]").click()
        everywhere("taking an answer back", did, "[null]")
        app.locator("#did-list [data-did=no]").click()
        everywhere("another answer", did, '["no"]')
        phone.locator("#sky-night").evaluate("b=>b.click()")
        local.locator("#boss-lobster").evaluate("b=>b.click()")         # at the same time, on another device
        everywhere("night", "()=>document.documentElement.style.colorScheme==='dark'", None)
        everywhere("a character", "()=>document.querySelector('#boss-lobster').getAttribute('aria-pressed')==='true'", None)
        app.locator("#crew-mantis").evaluate("b=>b.click()")
        everywhere("a character for the agents", "()=>document.querySelector('#crew-mantis').getAttribute('aria-pressed')==='true'", None)
        local.locator("#boss-lobster").evaluate("b=>b.click()")         # back to the usual boss, agents unchanged
        everywhere("the usual boss", "()=>document.querySelector('#boss-lobster').getAttribute('aria-pressed')==='false'", None)
        everywhere("the agents' character", "()=>document.querySelector('#crew-mantis').getAttribute('aria-pressed')==='true'", None)
        saved = json.dumps(db, ensure_ascii=False)
        if "/projects/" in saved or "claude --resume" in saved:
            problems.append("sync: folders must stay on the computer")
        local.reload()
        if local.evaluate("document.documentElement.style.colorScheme") != "dark":
            problems.append("sync: choices should be there at once after a reload")
        for page in pages.values():
            page.context.close()
        server.shutdown()
        server.server_close()
    return problems


def check_crowd(browser, agents, out):
    """The office must grow with the bosses, keep everyone at their place, and stay easy to use."""
    problems, own = [], agents["sessions"]

    def crowd(count):
        return {**agents, "sessions": [{**own[i % len(own)], "id": f"boss-{i}", "project": f"boss-{i}", "status": "running", "last": 9e9 - i} for i in range(count)]}
    for name, width, most in (("computer", 1100, 20), ("phone", 390, 12)):
        page = browser.new_page(viewport={"width": width, "height": 1000}, locale="en-US")
        page.set_default_timeout(8000)
        page.on("pageerror", lambda error, name=name: problems.append(f"crowd, {name}: {error}"))
        page.add_init_script(FAKE % ("[]", "[]", '{type:"data",result:{payload:%s}}' % json.dumps(crowd(5))))
        page.goto((ROOT / "index.html").as_uri() + "#office")
        page.locator("#office .name").nth(4).wait_for(state="attached")
        rooms = """()=>document.getElementById("office").style.getPropertyValue("--w0")"""
        apart = """()=>{const at=id=>{const s=document.querySelector(`#office [data-who='${id}']`).style;return[+s.getPropertyValue("--x"),+s.getPropertyValue("--y")]},a=at("project:boss-0"),b=at("project:boss-4");return[b[0]-a[0],b[1]-a[1]].join()}"""
        small, place = page.evaluate(rooms), page.evaluate(apart)
        for count in (9, 25):
            page.evaluate("crowd=>feed(crowd)", crowd(count))
            seen = page.locator("#office .name").count()
            if seen != min(count, most):
                problems.append(f"crowd, {name}: {count} bosses, but {seen} in the office")
            if page.locator("#o-more").is_visible() != (count > most) or count > most and str(count - most) not in page.locator("#o-more").inner_text():
                problems.append(f"crowd, {name}: those of {count} who do not fit are not counted")
            if count > most:                        # nobody may get lost: whoever has no room is named
                page.evaluate("crowd=>feed(crowd)", {**agents, "sessions": [], "resting": {"more": 0, "list": [
                    {"id": f"old-{i}", "title": "Old work", "project": f"old-{i}", "cwd": "", "last": 9e8 - i, "count": 2} for i in range(count)]}})
                page.locator("#floors [data-floor=ice]").click()
                page.locator("#o-more summary").click()
                if page.locator("#cave .name").count() != most or f"old-{count - 1}" not in page.locator("#o-more").inner_text():
                    problems.append(f"crowd, {name}: projects without room under the ice should be named below it")
                page.locator("#floors [data-floor=office]").click()
                page.evaluate("crowd=>feed(crowd)", crowd(count))
            if page.evaluate(apart) != place:
                problems.append(f"crowd, {name}: people moved when the room grew")
            if width <= 600:
                problems += [f"crowd, {count} on a phone: {wrong}" for wrong in page.evaluate(PHONE)]
            page.screenshot(path=str(out / f"crowd-{name}-{count}.png"))
        for i in range(most):                       # a finger on someone's middle must get that one
            box = page.locator(f"#office [data-who='project:boss-{i}']").bounding_box()
            page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
            if page.locator("#office .who[aria-pressed=true]").get_attribute("data-who") != f"project:boss-{i}":
                problems.append(f"crowd, {name}: picking boss {i} got someone else")
            page.keyboard.press("Escape")
        page.evaluate("crowd=>feed(crowd)", crowd(5))
        page.evaluate("location.hash='dashboard'")
        page.wait_for_timeout(200)
        page.evaluate("location.hash='office'")
        page.wait_for_timeout(200)
        if page.evaluate(rooms) != small:
            problems.append(f"crowd, {name}: the room should be small again when few are left")
        page.close()
    return problems


def browser_in(play):
    try:
        return play.chromium.launch()
    except Error:                       # no downloaded browser: use the installed Chrome
        return play.chromium.launch(channel="chrome")


# What a phone page must keep to. It returns what is wrong, in words.
PHONE = """()=>{const wrong=[],box=e=>e.getBoundingClientRect(),name=e=>e.id||e.className||e.tagName,seen=e=>{const r=box(e);return r.width&&r.height&&getComputedStyle(e).visibility!=="hidden"};
for(const e of document.querySelectorAll("#nav *,[data-view]:not([hidden]) *"))if(!e.closest("svg")&&seen(e)&&(box(e).right>innerWidth+1||box(e).left<-1))wrong.push(name(e)+" sticks out of the screen");
for(const e of document.querySelectorAll("[data-view]:not([hidden]) *"))if(/auto|scroll/.test(getComputedStyle(e).overflowX)&&e.scrollWidth>e.clientWidth+1&&!e.closest("details,pre,code"))wrong.push(name(e)+" has to be scrolled sideways");
const tabs=[...document.querySelectorAll("#nav nav a")].map(box);if(tabs.length!==5||tabs.some(r=>r.bottom>innerHeight+1||r.top!==tabs[0].top||r.height<44))wrong.push("the tabs should be one row along the bottom");
if(scrollY)wrong.push("the page should open at its top");
const signs=[...document.querySelectorAll("[data-view]:not([hidden]) .sign,#say")].filter(seen).map(box);
if(signs.some((a,i)=>signs.some((b,j)=>j>i&&a.left<b.right-1&&b.left<a.right-1&&a.top<b.bottom-1&&b.top<a.bottom-1)))wrong.push("two signs overlap");
return[...new Set(wrong)].slice(0,5)}"""


# Writing must stand on a sign of its own, never straight on the water. It returns what does not.
SIGNS = """()=>{const pen=document.createElement("canvas").getContext("2d",{willReadFrequently:true}),rgb=c=>{pen.clearRect(0,0,1,1);pen.fillStyle=c;pen.fillRect(0,0,1,1);return[...pen.getImageData(0,0,1,1).data]};
const light=c=>{const[r,g,b]=c.map(v=>(v/=255)<=.04045?v/12.92:((v+.055)/1.055)**2.4);return.2126*r+.7152*g+.0722*b},wrong=new Set(),walk=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);
while(walk.nextNode()){const e=walk.currentNode.parentElement,words=walk.currentNode.data.trim();
  if(!words||e.closest("script,style,svg,[aria-hidden=true]")||!e.checkVisibility({visibilityProperty:true}))continue;
  let on=e;while(on!==document.body&&rgb(getComputedStyle(on).backgroundColor)[3]<255)on=on.parentElement;
  if(on===document.body){wrong.add(`"${words.slice(0,30)}" is straight on the water`);continue}
  const[a,b]=[rgb(getComputedStyle(e).color),rgb(getComputedStyle(on).backgroundColor)].map(light),ratio=(Math.max(a,b)+.05)/(Math.min(a,b)+.05);
  if(ratio<4.5)wrong.add(`"${words.slice(0,30)}" is hard to read, ${ratio.toFixed(1)} to 1`)}
return[...wrong].slice(0,5)}"""
# Would become a picture, and run its script, if it were ever taken for markup.
SLIP = """"'><img class="slipped" src="x" onerror="window.slipped=1">"""
# Fields the page compares with fixed words. Without them there would be little to draw.
FIXED = {"id", "status", "needs", "kind", "verdict", "code", "job", "proof", "updated", "started", "fired_at", "finished_at",
         "next_run_at", "cron_expression", "folder"}


def slip(value, keep):
    """The same data with SLIP behind every text, except in the fields to keep."""
    if isinstance(value, dict):
        return {key: item if key in keep else slip(item, keep) for key, item in value.items()}
    if isinstance(value, list):
        return [slip(item, keep) for item in value]
    return value + SLIP if isinstance(value, str) else value


def check_markup(browser, agents):
    """Whatever stands in a record, a check-in or a task must come out as text, never as part of the page."""
    problems = []
    for keep in (FIXED, set()):
        data = [json.dumps(slip(x, keep)) for x in (sample.checkins(), sample.tasks(), agents)]
        page = browser.new_page(viewport={"width": 1100, "height": 1000}, locale="en-US")
        page.set_default_timeout(8000)
        page.on("pageerror", lambda error: problems.append(f"markup: {error}"))
        page.add_init_script(FAKE % (data[0], data[1], '{type:"data",result:{payload:%s}}' % data[2]))
        seen = 0
        for view in ("dashboard", "office", "doctor"):
            page.goto((ROOT / "index.html").as_uri() + "#" + view)
            page.wait_for_timeout(500)
            if view == "office" and page.locator("#office .who").count():
                page.locator("#office .who").first.click()
            page.evaluate("document.querySelectorAll('details').forEach(d=>d.open=true)")
            page.wait_for_timeout(300)
            seen += page.locator("[data-view]:visible").inner_text().count('class="slipped"')
            if page.locator(".slipped").count() or page.evaluate("window.slipped"):
                problems.append(f"markup: something on the {view} page is not passed through esc()")
        if keep and seen < 20:
            problems.append(f"markup: only {seen} marked texts were shown, so this check sees too little")
        page.close()
    return problems


# Nobody gets up by themselves while the pages are checked one by one. check_life() looks at that.
CALM = """{const every=setInterval;window.setInterval=(run,...rest)=>["liven","rounds"].includes(run.name)?0:every(run,...rest)}"""


def check_floors(page, name, out):
    """The floors never move. Picking one makes those above it nearly invisible."""
    problems = []
    tops = lambda: page.locator(".floor").evaluate_all("l=>l.map(e=>e.style.top).join()")
    faint = """([k,most])=>[...document.querySelectorAll(".floor.up .iso>.set:not(.stairs)")].every(e=>getComputedStyle(e).opacity<=most)
        &&[...document.querySelectorAll(".floor")].findIndex(e=>e.dataset.floor===k)===document.querySelectorAll(".floor.up").length"""
    stay = tops()
    on = lambda: page.locator(".floor.on").evaluate_all("l=>l.map(e=>e.dataset.floor).join()")
    if on() != "office":
        problems.append(f"{name}: the office should be the chosen floor at first")
    for box, who in (("#homes", "project:sample-album"), ("#cave", "project:sample-camp")):
        if page.locator(f"{box} [data-who='{who}'] svg.rest").count() != 1 or page.locator(f"#office [data-who='{who}']").count():
            problems.append(f"{name}: {who} should be asleep in {box} and nowhere else")
    lives = page.evaluate("""()=>Object.fromEntries([...document.querySelectorAll(".iso .who[data-who^=task],.iso .who[data-who='project:sample-notes']")].map(e=>[e.dataset.who,e.parentNode.id]))""")
    if lives != {"project:sample-notes": "office", "task-one": "office", "task-three": "homes", "task-two": "cave"}:
        problems.append(f"{name}: one boss for each project, and each scheduled task on its own floor, not {lives}")
    beats = page.evaluate("""["0 7 * * *","CRON_TZ=Europe/London 0 7 * * 1-5","5 8 * * 1,3,5","0 9 1 * *","0 9 1 1 *","0 */2 * * *","soon",null].map(c=>Math.round(beat({cron_expression:c})*10)/10).join()""")
    if beats != "1,1.4,2.3,30,360,1,7,7":
        problems.append(f"{name}: the days between two runs of a scheduled task are {beats}")
    for floor, who in (("ward", "doc:sample-game"), ("home", "project:sample-album"), ("ice", "project:sample-camp")):
        page.keyboard.press("Escape")               # an open box may cover the buttons
        level = page.locator(f".floor[data-floor={floor}] .level")
        level.click() if floor == "home" else page.locator(f"#floors [data-floor={floor}]").click()
        page.wait_for_timeout(800)
        if on() != floor or level.is_visible() or page.locator(".floor .level:visible").count() != 3:
            problems.append(f"{name}: {floor} should be in view when it is picked, with signs to the other floors")
        if tops() != stay or not page.evaluate(faint, [floor, .1]):
            problems.append(f"{name}: with {floor} chosen, the floors above it should turn nearly invisible and none should move")
        page.screenshot(path=str(out / f"{name}-{floor}.png"), full_page=True)
        page.locator(f".floor.on [data-who='{who}']").click()
        page.wait_for_timeout(400)
        if not page.evaluate("""()=>{const c=document.getElementById("o-card").getBoundingClientRect(),b=document.querySelector(".floor.on .talk");
                return c.height&&c.top>=0&&c.left>=0&&c.right<=innerWidth&&b&&c.bottom<=b.getBoundingClientRect().bottom&&!b.querySelector(".rest")}"""):
            problems.append(f"{name}: {who} should wake up and talk in a box on the screen")
        problems += [f"{name}/{floor}: {wrong}" for wrong in page.evaluate(SIGNS)]
        page.screenshot(path=str(out / f"{name}-{floor}-card.png"))
        more = page.locator("#o-card summary").first
        if more.count():                            # the box grows upwards, and must not leave the page
            more.click()
            page.wait_for_timeout(200)
            if page.evaluate("document.getElementById('o-card').getBoundingClientRect().top+scrollY") < 0:
                problems.append(f"{name}: the open box of {who} runs off the top of the page")
            more.evaluate("s=>{s.click();document.querySelector('#o-card [data-more=\"\"]').click()}")   # at once, as on a slow computer
    if name.startswith("wide"):                     # the submarine takes a while, and every look has it at a desk
        page.locator("#cave [data-who='project:sample-camp']").click()
        page.locator("#o-card [data-fire]").click()
        page.locator("#waiting [data-hire='project:sample-camp']").wait_for(state="attached", timeout=15000)
        if page.locator("#cave [data-who='project:sample-camp']").count():
            problems.append(f"{name}: someone fired should leave the ice")
        page.locator("#waiting [data-hire='project:sample-camp']").evaluate("b=>b.click()")
        if not page.locator("#cave [data-who='project:sample-camp']").count():
            problems.append(f"{name}: someone hired back should be under the ice again")
    page.evaluate("location.hash='#dashboard'")
    page.wait_for_timeout(200)
    page.evaluate("location.hash='#office'")
    page.wait_for_timeout(600)
    if on() != "office":
        problems.append(f"{name}: the office should be the chosen floor again after leaving the page")
    page.evaluate("scrollTo(0,0)")
    return problems


def check_life(browser, agents, out):
    """Those who are free walk, play and take the stairs. Those at work, or asleep under the ice, stay where they are."""
    problems, online = [], '{type:"data",result:{payload:%s}}' % json.dumps(agents)
    where = """()=>Object.fromEntries([...document.querySelectorAll(".iso .who,.iso .kid")].map((e,n)=>[e.dataset.who||"kid"+n,[e.parentNode.id,e.style.getPropertyValue("--x"),e.style.getPropertyValue("--y")].join()]))"""

    def visit(name, width, still="no-preference"):
        page = browser.new_context(viewport={"width": width, "height": 1000}, locale="en-US", reduced_motion=still).new_page()
        page.set_default_timeout(30000)
        page.on("pageerror", lambda error: problems.append(f"life, {name}: {error}"))
        page.add_init_script(FAKE % ("[]", "[]", online))
        page.add_init_script("Math.random=()=>0")  # they choose by chance: always the first, after the shortest rest
        page.add_init_script("""if(!localStorage.getItem("where"))localStorage.setItem("where",'{"project:sample-album":["office",5]}')""")
        page.goto((ROOT / "index.html").as_uri() + "#office")
        return page

    def wait(page, what, test):
        try:
            page.wait_for_function(test)
        except Error:
            problems.append(f"life: {what}")
    pages = {name: visit(name, width) for name, width in (("computer", 1100), ("phone", 390))}
    for name, page in pages.items():
        page.locator("#office [data-who='project:sample-album']").wait_for()
        page.wait_for_timeout(2500)
        page.locator("#town").screenshot(path=str(out / f"life-{name}-stairs.png"))
    page = pages["computer"]
    busy = page.locator("#office .who:has(svg.run,svg.warn)").evaluate_all("l=>l.map(e=>e.dataset.who)")
    before = page.evaluate(where)
    wait(page, "a doctor should come down to the office", """()=>document.querySelector("#office [data-who^='doc:']")""")
    wait(page, "a doctor should talk with its team", """()=>document.querySelector("#office [data-who^='doc:'] .mood")""")
    page.locator("#town").screenshot(path=str(out / "life-computer-visit.png"))
    page.locator("#office [data-who^='doc:']").first.click()
    if "Details" not in page.locator("#o-card").inner_text():
        problems.append("life: a doctor on a visit should talk when it is picked")
    page.keyboard.press("Escape")
    wait(page, "whoever stopped long ago should walk home", """()=>document.querySelector("#homes [data-who='project:sample-album']:not(.step) svg.rest")""")
    after = page.evaluate(where)
    if not busy or any(before[who] != after[who] for who in busy):
        problems.append("life: those at work, or waiting for the owner, should stay at their desks")
    for page in pages.values():
        page.locator("#floors [data-floor=home]").click()
    for name, page in pages.items():
        wait(page, f"someone at home should get up on the {name}", """()=>document.querySelector("#homes .who.step")""")
        wait(page, f"the little ones should play on the {name}", """()=>document.querySelector("#homes .kid.step")""")
        page.locator("#town").screenshot(path=str(out / f"life-{name}-home.png"))
        page.locator("#floors [data-floor=ice]").click()
        before = page.evaluate(where)
        page.wait_for_timeout(2000)
        if any(before[who] != at for who, at in page.evaluate(where).items() if at.startswith("cave")):
            problems.append(f"life, {name}: everyone under the ice should stay asleep")
        if name == "phone":
            problems += [f"life, {name}: {wrong}" for wrong in page.evaluate(PHONE)]
        page.context.close()
    page = visit("still", 1100, "reduce")
    page.locator("#homes [data-who='project:sample-album'] svg.rest").wait_for(state="attached")
    before = page.evaluate(where)
    page.wait_for_timeout(6000)
    if before != page.evaluate(where):
        problems.append("life: nobody should move for those who asked for less movement")
    page.context.close()
    return problems


def check_thaw(browser, agents, out):
    """Once a week the page asks about at most three who lie under the ice, and does what the owner answers."""
    problems, day, camp = [], 86400, "project:sample-camp"
    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    monday = (today + timedelta(days=7 - today.weekday())).timestamp()          # the next one, so that every sample is older

    def visit(now, book=None, data=agents, width=1100, view="office"):
        page = browser.new_context(viewport={"width": width, "height": 1000}, locale="en-US").new_page()
        page.set_default_timeout(8000)
        page.on("pageerror", lambda error: problems.append(f"ice: {error}"))
        page.clock.set_fixed_time(datetime.fromtimestamp(now))
        page.add_init_script(CALM)
        page.add_init_script(FAKE % ("[]", json.dumps(sample.tasks()), '{type:"data",result:{payload:%s}}' % json.dumps(data)))
        page.add_init_script("if(!localStorage.getItem('book'))localStorage.setItem('book',%s)" % json.dumps(json.dumps(book or {})))
        page.goto((ROOT / "index.html").as_uri() + "#" + view)
        page.wait_for_timeout(500)
        return page
    asked = lambda page: page.locator("#t-list article:has([data-nap=sleep])").evaluate_all("l=>l.map(e=>e.dataset.id).sort().join()")
    lives = lambda page, who=camp: page.evaluate("who=>document.querySelector(`.iso [data-who='${who}']`)?.parentNode.id||''", who)
    said = lambda v, at: {"n:" + camp: [1, {"v": v, "at": round(at)}]}
    both, other = camp + ",task-two", "task-two"
    quiet = {**agents, "sessions": [], "resting": {**agents["resting"], "list": [s for s in agents["resting"]["list"] if s["project"] == "sample-camp"]}}
    resting = lambda *days: {**agents, "sessions": [], "resting": {"more": 0, "partial": False, "list": [
        {"id": f"old-{i}", "title": "Old work", "project": f"old-{i}", "cwd": "", "last": monday - n * day, "count": 2} for i, n in enumerate(days)]}}
    for what, now, book, data, who, floor in (
            ("nobody was answered", 0, {}, quiet, both, "cave"),
            ("the answer came on Thursday", 0, said("sleep", monday - 3.5 * day), quiet, both, "cave"),
            ("the answer came on Saturday", 0, said("sleep", monday - 1.5 * day), quiet, other, "cave"),
            ("the answer came this week", 2, said("sleep", monday + 3600), quiet, other, "cave"),
            ("the next week begins", 7, said("sleep", monday + 3600), quiet, both, "cave"),
            ("it was woken this week", 2, said("wake", monday + 3600), quiet, other, "homes"),
            ("it was woken and nothing came of it", 14, said("wake", monday + 3600), quiet, both, "cave"),
            ("it is done", 30, said("done", monday), quiet, other, ""),
            ("it had news after it was done", 0, said("done", monday - 100 * day), quiet, both, "cave"),
            ("the question is off", 0, {"l:ice": [1, "off"]}, quiet, "", "cave"),
            ("its pace is once a month", 0, {"t:" + camp: [1, "month"]}, quiet, both, "cave"),
            ("its pace is once a year", 0, {"t:" + camp: [1, "year"]}, quiet, other, "homes"),
            ("someone lay down on Tuesday", 3, {}, resting(13), other, ""),
            ("the Monday after that", 7, {}, resting(13), "project:old-0," + other, "")):
        page = visit(monday + now * day + 8 * 3600, book, data)
        if (asked(page), lives(page)) != (who, floor):
            problems.append(f"ice: when {what}, the page asks about {asked(page) or 'nobody'} and {camp} is in {lives(page) or 'no room'}")
        page.context.close()

    page = visit(monday + 9 * 3600, data=resting(20, 30, 40, 50, 60), view="dashboard")
    if asked(page).count(",") != 2:
        problems.append(f"ice: at most three should be asked about, not {asked(page)}")
    page.locator("#t-list [data-nap=sleep]").first.click()
    page.reload()
    page.locator("#t-list article").first.wait_for()
    if asked(page).count(",") != 1 or page.locator("#t-list article").count() != 2:
        problems.append("ice: an answer should count towards the three of that week")
    page.context.close()

    for name, width in (("computer", 1100), ("phone", 390)):
        page = visit(monday + 9 * 3600, width=width, view="dashboard")
        page.locator("#thaw").screenshot(path=str(out / f"ice-{name}-ask.png"))
        card = page.locator(f"#t-list article[data-id='{camp}']")
        card.locator("[data-nap=wake]").click()
        page.locator("#t-list article[data-id=task-two] [data-nap=done]").click()
        if "/projects/sample-camp" not in card.inner_text() or "won't come up again" not in page.locator("#t-list").inner_text():
            problems.append(f"ice, {name}: an answer should say what happens next")
        problems += [f"ice, {name}: {wrong}" for wrong in page.evaluate(SIGNS) + (page.evaluate(PHONE) if width <= 600 else [])]
        page.locator("#thaw").screenshot(path=str(out / f"ice-{name}-answer.png"))
        page.evaluate("location.hash='#office'")
        page.locator("#floors [data-floor=ice]").click()
        page.wait_for_timeout(600)
        page.locator("#o-ice summary").click()
        if lives(page) != "homes" or lives(page, other) or "Weekly tidy up" not in page.locator("#o-ice").inner_text():
            problems.append(f"ice, {name}: whoever was woken should wait at home, and whoever is done should be listed below the ice")
        page.locator("#o-ice [data-nap=undo]").click()
        if lives(page, other) != "cave" or not page.locator("#floors .hot").count():
            problems.append(f"ice, {name}: whoever is brought back should be under the ice, with a mark on the floor's button")
        page.screenshot(path=str(out / f"ice-{name}-floor.png"), full_page=True)
        page.locator("#floors [data-floor=home]").click()
        page.locator("#homes [data-who='project:sample-album']").click()
        page.locator("#o-card [data-k=pace] summary").click()
        page.locator("#o-card [data-pace=day]").click()             # the box goes along to the other floor
        page.wait_for_timeout(900)
        box = page.locator("#o-card").bounding_box() or {"y": -1, "height": 0}
        if lives(page, "project:sample-album") != "cave" or "Pace: every day" not in page.locator("#o-card").inner_text() or not 0 <= box["y"] <= 1000 - box["height"]:
            problems.append(f"ice, {name}: a quicker pace should send a project under the ice sooner, and keep its box open")
        problems += [f"ice, {name}, pace: {wrong}" for wrong in page.evaluate(SIGNS) + (page.evaluate(PHONE) if width <= 600 else [])]
        page.screenshot(path=str(out / f"ice-{name}-pace.png"))
        page.context.close()
    return problems


def check_did(browser, out):
    """After a run of a scheduled task the page asks whether the owner did their part, and keeps the answers."""
    problems, now, hour, day = [], int(time.time()), 3600, 86400

    def task(name="practice", ran=hour, status="ROUTINE_RUN_STATUS_SUCCEEDED", **more):
        run = {"status": status, "fired_at": sample.stamp(ran), "finished_at": sample.stamp(ran - 60)}
        return {"id": name, "name": "Practice " + name, "enabled": True, "cron_expression": "0 18 * * *", "last_run": run, "next_run_at": sample.stamp(hour - day), **more}
    said = lambda word, ran=hour, name="practice": {f"d:{name}|{now - ran}": [(now - ran) * 1000, word]}

    def visit(tasks, book, width=1100, view="office"):
        page = browser.new_context(viewport={"width": width, "height": 1000}, locale="en-US").new_page()
        page.set_default_timeout(8000)
        page.on("pageerror", lambda error: problems.append(f"did: {error}"))
        page.add_init_script(CALM)
        page.add_init_script(FAKE % ("[]", json.dumps({"data": tasks, "has_more": False}), OFFLINE))
        page.add_init_script("if(!localStorage.getItem('book'))localStorage.setItem('book',%s)" % json.dumps(json.dumps(book)))
        page.goto((ROOT / "index.html").as_uri() + "#" + view)
        page.wait_for_timeout(400)
        return page
    asked = lambda page: page.locator("#did-list article:has([data-did=yes])").evaluate_all("l=>l.map(e=>e.dataset.id).sort().join()")
    lives = lambda page: page.evaluate("()=>document.querySelector(`.iso [data-who='practice']`)?.parentNode.id||''")
    for what, job, book, asks, floor in (
            ("it ran an hour ago", task(), {}, True, "office"),
            ("it ran two days ago", task(ran=2 * day), {}, True, "office"),
            ("it ran four days ago", task(ran=4 * day), {}, False, "homes"),
            ("the owner answered", task(), said("no"), False, "office"),
            ("the owner answered on a device that noted another second", task(), said("yes", hour + 2), False, "office"),
            ("the owner answered about the run before", task(), said("yes", hour + day), True, "office"),
            ("the owner wants no question", task(), {"d:practice": [1, "off"]}, False, "office"),
            ("it was paused", task(enabled=False), {}, False, "office"),
            ("its run failed", task(status="ROUTINE_RUN_STATUS_FAILED"), {}, False, "office"),
            ("its run was cancelled", task(status="ROUTINE_RUN_STATUS_CANCELLED"), {}, False, "office"),
            ("it is still at work", task(last_run={"status": "ROUTINE_RUN_STATUS_RUNNING", "fired_at": sample.stamp(60)}), {}, False, "office"),
            ("only the time of its run is known", task(last_run=None, last_fired_at=sample.stamp(hour)), {}, True, "office"),
            ("it was for a single time", task(enabled=False, ended_reason="run_once_fired"), {}, False, ""),
            ("it never ran", task(last_run=None), {}, False, "homes")):
        page = visit([job], book)
        if (bool(asked(page)), lives(page)) != (asks, floor):
            problems.append(f"did: when {what}, the page {'asks' if asked(page) else 'does not ask'} and the task is in {lives(page) or 'no room'}")
        page.context.close()

    page = visit([task(n, ran=hour * (i + 1)) for i, n in enumerate("abcde")], {**said("yes", 3 * day, "e"), **said("no", 3 * day, "d")}, view="dashboard")
    if asked(page) != "a,d,e":
        problems.append(f"did: at most three should be asked about, those with answers first, not {asked(page)}")
    page.locator("#did-list [data-did=yes]").first.click()
    if asked(page).count(",") != 1 or page.locator("#did-list article").count() != 3:
        problems.append("did: whoever was answered should stay for an undo, without a new question in between")
    page.context.close()

    page = visit([task()], {"l:sky": [5, "dark"], **{f"d:other|{n}": [now * 1000 - n, "yes"] for n in range(1, 500)}}, view="dashboard")
    page.locator("#did-list [data-did=yes]").click()
    book = json.loads(page.evaluate("localStorage.getItem('book')"))
    if len(book) != 301 or "l:sky" not in book or not any(key.startswith("d:practice|") for key in book):
        problems.append("did: many answers must not push out a choice")
    page.context.close()

    past = {key: x for n, word in enumerate(("no", "yes", "yes", "yes", "no", "yes", "yes", "yes", "yes")) for key, x in said(word, hour + (n + 1) * day).items()}
    for name, width in (("computer", 1100), ("phone", 390)):
        page = visit([task()], past, width, "dashboard")
        tiles, text = page.locator("#did-list .marks svg"), lambda where="#did-list": page.locator(where).inner_text()
        if tiles.count() != 9 or "Last 8 answers: 6 done" not in text():
            problems.append(f"did, {name}: the last eight answers and the open one should be shown")
        page.locator("#did").screenshot(path=str(out / f"did-{name}-ask.png"))
        page.locator("#did-list [data-did=yes]").click()
        if tiles.count() != 8 or "You're back" not in text():
            problems.append(f"did, {name}: coming back after a miss deserves a word")
        page.locator("#did").screenshot(path=str(out / f"did-{name}-answer.png"))
        page.locator("#did-list [data-did=undo]").click()
        page.locator("#did-list [data-did=no]").click()
        if "Next time" not in text():
            problems.append(f"did, {name}: a miss should name the next time")
        page.locator("#did-list [data-did=undo]").click()
        problems += [f"did, {name}: {wrong}" for wrong in page.evaluate(SIGNS) + (page.evaluate(PHONE) if width <= 600 else [])]
        page.evaluate("location.hash='#office'")
        page.locator("#office [data-who=practice]").click()
        page.wait_for_timeout(600)
        page.screenshot(path=str(out / f"did-{name}-box.png"))
        problems += [f"did, {name}, office: {wrong}" for wrong in page.evaluate(SIGNS) + (page.evaluate(PHONE) if width <= 600 else [])]
        page.locator("#o-card [data-did=yes]").click()
        if "Well done" not in text("#o-card") or not page.locator("#o-card [data-did=undo]").count():
            problems.append(f"did, {name}: the speech box should take the answer too")
        page.locator("#o-card [data-did=undo]").click()
        page.locator("#o-card [data-did=off]").click()
        page.evaluate("location.hash='#dashboard'")
        page.locator("#s-list summary").click()
        page.locator("#s-list [data-did=on]").click()
        if asked(page) != "practice":
            problems.append(f"did, {name}: the question should come back once it is wanted again")
        page.context.close()
    return problems


def check_look(look, online, drawn, out):
    name, width, language, theme, connected = look
    problems = []
    with sync_playwright() as play:
        browser = browser_in(play)
        page = browser.new_page(viewport={"width": width, "height": 1000}, locale=language, color_scheme=theme)
        page.set_default_timeout(8000)
        page.on("pageerror", lambda error, name=name: problems.append(f"{name}: {error}"))
        page.add_init_script(CALM)
        chats = json.dumps(sample.checkins())
        if "--readme" in sys.argv:                  # a neater name in the pictures than the odd one
            chats = chats.replace("<b>Odd</b> data", "Name the kittens")
        page.add_init_script(FAKE % (chats, json.dumps(sample.tasks()), online if connected else OFFLINE))
        for view in ("dashboard", "office", "doctor", "characters", "help"):
            page.goto((ROOT / "index.html").as_uri() + "#" + view)
            page.wait_for_timeout(900)
            if page.evaluate("document.documentElement.scrollWidth>innerWidth"):
                problems.append(f"{name}/{view}: wider than the screen")
            problems += [f"{name}/{view}: {wrong}" for wrong in page.evaluate(SIGNS)]
            if width <= 600:
                for size in (320, width):
                    page.set_viewport_size({"width": size, "height": 1000})
                    page.wait_for_timeout(200)
                    problems += [f"{name}/{view} at {size}: {wrong}" for wrong in page.evaluate(PHONE)]
            if page.locator("[data-view]:visible").count() != 1:
                problems.append(f"{name}/{view}: wrong number of pages showing")
            page.screenshot(path=str(out / f"{name}-{view}.png"), full_page=True)
            if "--readme" in sys.argv and (name, view) == ("wide-zh-night", "dashboard"):
                page.locator("#say-en").click()
                page.screenshot(path=str(ROOT / "screenshot.png"))
                page.locator("#say-zh").click()
            if "--readme" in sys.argv and (name, view) == ("wide-zh-night", "office"):
                page.locator("#say-en").click()
                page.locator("#office [data-who='project:sample-app']").click()
                page.wait_for_timeout(500)
                page.locator(".room").screenshot(path=str(ROOT / "office.png"))
                page.keyboard.press("Escape")
                page.locator("#floors [data-floor=home]").click()
                page.wait_for_timeout(600)
                page.locator("#town").screenshot(path=str(ROOT / "town.png"))
                page.locator("#floors [data-floor=office]").click()
                page.wait_for_timeout(600)
                page.locator("#say-zh").click()
            if view == "office" and page.locator("#homes .set, #cave .set").count() < 30:
                problems.append(f"{name}: there should always be houses and dens, empty or not")
            if view == "office" and connected:
                problems += check_floors(page, name, out)
                people = page.locator("#office .who")
                if people.count() < 3 or not page.locator("#office .name").count():
                    problems.append(f"{name}: the office is missing its people")
                who = people.last.get_attribute("data-who")
                seat = page.locator(f"#office [data-who='{who}']")
                seat.click()
                page.wait_for_timeout(500)
                if not page.evaluate("""()=>{const c=document.getElementById("o-card"),r=c.getBoundingClientRect();
                        const seat=document.querySelector("#office .talk").getBoundingClientRect();
                        return r.top>=0&&r.left>=0&&r.right<=innerWidth&&r.bottom<=seat.top+8&&!document.querySelector("#office .talk .rest")
                          &&[.1,.5,.9].every(x=>[.1,.5,.9].every(y=>c.contains(document.elementFromPoint(r.left+r.width*x,r.top+r.height*y))))}"""):
                    problems.append(f"{name}: whoever is picked should wake up and talk in a box that nothing covers")
                page.screenshot(path=str(out / f"{name}-office-card.png"))
                page.keyboard.press("Escape")
                sleeper = page.locator("#office .who:has(svg.rest)").first.get_attribute("data-who")
                sleeper = page.locator(f"#office [data-who='{sleeper}']")
                sleeper.click()
                page.locator("#o-card [data-more='']").click()
                if sleeper.locator("svg.rest").count():
                    problems.append(f"{name}: someone who was picked should stay awake for a while")
                page.evaluate("{const now=Date.now;Date.now=()=>now()+601e3;setTimeout(()=>Date.now=now,10500)}")
                sleeper.locator("svg.rest").wait_for(timeout=12000)
                seat.click()
                page.locator("#o-card [data-fire]").click()
                page.wait_for_timeout(300)
                if page.locator("#waiting figure").count():
                    problems.append(f"{name}: nobody should walk outside before the submarine puts them down")
                page.locator("#waiting figure").wait_for(timeout=15000)
                if seat.count() or page.locator("#waiting figure:visible").count() != 1:
                    problems.append(f"{name}: someone fired should leave the office and walk outside")
                page.locator("#waiting [data-hire]").evaluate("b=>b.click()")
                if not seat.count():
                    problems.append(f"{name}: someone hired back should return to their desk")
            if view == "office" and connected:
                def carry(status, place):
                    pose = {"running": ".run", "done": ".rest,svg.idle"}[status]
                    who = page.locator(f"#office [data-who*='/']:not([data-who^=chat]):has(svg{pose})").first.get_attribute("data-who")
                    seat = page.locator(f"#office [data-who='{who}']")
                    seat.scroll_into_view_if_needed()
                    box = seat.bounding_box()
                    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
                    page.mouse.down()
                    page.mouse.move(box["x"] + 50, box["y"] + 50, steps=3)
                    end = page.locator(place).bounding_box()
                    page.mouse.move(end["x"] + end["width"] / 2, end["y"] + 25, steps=3)
                    page.screenshot(path=str(out / f"{name}-office-carry.png"))
                    page.mouse.up()
                    return who, seat
                page.evaluate("window.stopWork=async id=>{window.stopped=id;return true}")
                who, seat = carry("running", "#shark")
                if page.evaluate("window.stopped") or not seat.count() or not page.locator("#bite").is_visible():
                    problems.append(f"{name}: the shark must ask before it stops work that is going on")
                page.locator("[data-bite=eat]").click()
                page.wait_for_timeout(100)
                if page.evaluate("window.stopped") != who or seat.count() or page.locator("#waiting figure").count():
                    problems.append(f"{name}: the shark should stop the work and leave nobody behind")
                page.evaluate("window.stopped=''")
                who, seat = carry("done", "#shark")
                if seat.count() or page.evaluate("window.stopped") or page.locator("#waiting figure").count():
                    problems.append(f"{name}: finished work should be eaten without a stop")
                who, seat = carry("done", "#sub")
                page.locator("#waiting figure").wait_for(timeout=15000)
                if seat.count() or page.locator("#waiting figure").count() != 1:
                    problems.append(f"{name}: someone exiled should walk outside")
                page.evaluate("localStorage.removeItem('book')")
                page.reload()
            if view == "doctor" and connected and page.locator("#d-list article").count() != 3:
                problems.append(f"{name}: every project should have its own doctor")
            if view == "dashboard" and connected:
                if page.locator("#n-list article").count() < 2:
                    problems.append(f"{name}: work that waits for the owner is missing")
                if page.locator("#overview .tiles>div").count() != 4 or not page.locator(".cells i.a,.cells i.b,.cells i.c").count():
                    problems.append(f"{name}: the summary or the working hours are missing")
                names = page.locator("#ranking li h3").all_text_contents()
                page.locator("[data-race=tokens]").click()
                if len(names) < 3 or page.locator("#ranking ol>li").count() != len(names):
                    problems.append(f"{name}: the boss ranking is missing someone")
                page.locator("[data-race=stars]").click()
                last = page.locator("#ranking>ol>li").last
                rated = last.locator("h3").text_content()
                last.locator("[data-rate='5']").first.click()
                if page.locator("#ranking li h3").first.text_content() != rated:
                    problems.append(f"{name}: five stars should lead the ranking")
                page.locator("#ranking li").first.locator("[data-rate='1']").first.click()
                page.locator("#ranking li").first.locator("[data-why=slow]").first.click()
                if page.locator("#d-list .extra svg").count() < 2 or "1/5" not in (
                        page.locator("#d-list [data-en*='rated low']").first.get_attribute("data-en") or ""):
                    problems.append(f"{name}: low marks should bring more doctors")
                details = page.locator("#ranking details[data-k^=rep]").first
                details.locator("summary").click()
                if not re.search(r"前|ago", details.locator("p.dim").first.inner_text()):
                    problems.append(f"{name}: the report does not say when the work was done")
                details.locator("[data-rate='4']").first.click()
                if not page.locator("#ranking li>div>.stars span.star").count():
                    problems.append(f"{name}: marks for jobs should add up to the boss's stars")
                page.locator("#ranking").screenshot(path=str(out / f"{name}-ranking.png"))
                page.locator("[data-see]").first.click()
                if not page.locator("#c-list details[open]").count():
                    problems.append(f"{name}: Show did not open the work that needs the owner")
                for fold in page.locator("#c-list .old>summary").all():
                    fold.click()
                before = page.locator("#c-list article").count()
                page.locator("#c-list article>div>.row>[data-fire]").last.click()
                if page.locator("#c-list article").count() != before - 1 or page.locator("#leave figure").count() != 1:
                    problems.append(f"{name}: firing someone did not work")
                if page.locator("#waiting figure:visible").count() != 1:
                    problems.append(f"{name}: someone who is only hidden should wait with their box")
                page.wait_for_timeout(600)
                page.screenshot(path=str(out / f"{name}-waiting.png"))
                page.locator("#fired summary").click()
                page.locator("[data-hire]").first.click()
                if page.locator("#c-list article").count() != before:
                    problems.append(f"{name}: hiring someone back did not work")
                if page.locator("#waiting figure").count():
                    problems.append(f"{name}: someone hired back is still waiting")
            if view == "dashboard" and page.locator("#k-list article").count() != 3:
                problems.append(f"{name}: a week should show 3 chats")
            if view == "characters":
                if page.locator("#picker").is_visible():
                    problems.append(f"{name}: picking characters is put away, unless some were chosen before")
                page.evaluate("document.getElementById('picker').hidden=false")
                page.locator("#picker").screenshot(path=str(out / f"{name}-animals.png"))
        names = page.locator("#pets figcaption [lang=en]").all_text_contents()
        if len(names) != drawn or "undefined" in names:
            problems.append(f"{name}: {drawn} drawings but {len(names)} named characters")
        page.close()
        browser.close()
    return problems


def check_live(check, *args):
    with sync_playwright() as play:
        browser = browser_in(play)
        problems = check(browser, *args)
        browser.close()
    return problems


def main():
    out = ROOT / ".preview"
    out.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp) / "projects"
        sample.write(root)
        sample.write_other(root)
        sample.write_needs(root)
        sample.write_resting(root)
        sample.write_report(root, sample.report())
        agents = {**agent_monitor.Monitor(root).snapshot(24), "canStop": True}
    online = '{type:"data",result:{payload:%s}}' % json.dumps(agents)
    problems, drawn = check_sprites()
    with ThreadPoolExecutor(3) as pool:         # each look has its own browser, a few at a time
        jobs = {look[0]: pool.submit(check_look, look, online, drawn, out) for look in LOOKS}
        jobs.update(local=pool.submit(check_live, check_local, out), sync=pool.submit(check_live, check_sync),
                    crowd=pool.submit(check_live, check_crowd, agents, out), markup=pool.submit(check_live, check_markup, agents),
                    life=pool.submit(check_live, check_life, agents, out), ice=pool.submit(check_live, check_thaw, agents, out),
                    did=pool.submit(check_live, check_did, out))
        for name, job in jobs.items():
            try:
                problems += job.result()
            except Error as error:              # one line, and the other parts still report
                line = [step.lineno for step in traceback.extract_tb(error.__traceback__) if step.filename == __file__][-1]
                problems.append(f"{name}: stopped at line {line} of preview.py: {str(error).splitlines()[0]}")
    sys.stdout.reconfigure(encoding="utf-8")     # Windows may not know the Cantonese in a problem
    print("\n".join(dict.fromkeys(problems)) or f"All pages are fine. Pictures are in {out}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
