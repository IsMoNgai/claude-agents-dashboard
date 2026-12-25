# Krilltown

A pixel art ocean that shows what a person's Claude agents are doing. Other people use this public project, so keep it simple to set up and free of anyone's private details.

## Files

The project was called Claude agents dashboard until 0.8.0. Keep these inner names, so that nobody has to set it up again: the server `agent-monitor`, `dashboard-choices.json`, `dashboard-projects.json`, and the names of the files.

- `index.html`: the whole dashboard in one file, with its styles, sprites and script. It runs as a Claude artifact and has five pages: `#dashboard`, `#office`, `#doctor`, `#characters`, `#help`.
- `agent_monitor.py`: reads Claude Code's records in `~/.claude/projects`. It serves them to the dashboard as a local MCP server (`--mcp`), connects itself to the Claude desktop app (`--setup`), or, with no option, serves `index.html` itself and refreshes it every second.
- `stop_hook.py`: run by Claude Code before each tool call, only if the owner allowed it. It stops work that was fired.
- `start.bat`: opens the live page on Windows. `setup.bat` calls it with `--setup`.
- `CHANGELOG.md`: what each version brought. The version is also in `README.md`, and `VERSION` in `agent_monitor.py` and `index.html`, where `NEWS` holds up to three lines about it; `tests/test_version.py` fails if they differ. A pushed tag such as `v0.4.0` makes a GitHub release.
- `tests/`: `sample.py` holds made-up records. Never use real ones in tests, screenshots or examples.

## Checks

Run all of these after a change:

```
python -m unittest discover tests
python tests/preview.py
python tests/check_private.py
```

`preview.py` needs Playwright (`pip install playwright`; an installed Chrome will do as its browser) and saves pictures to `.preview/`. Look at them after any visual change. Add `--readme` to refresh `screenshot.png`, `office.png` and `town.png`. It takes one to two minutes and opens several browsers, so run it by itself: next to other heavy work a browser can crash.

GitHub runs them on every push: `Checks` on Windows and Linux, and on a Mac for `main` only, and `Page` in a browser.

## How to work here

- **One job, one conversation:** when a job is finished, say so, and suggest `/clear` before unrelated work or `/compact` before more of the same.
- **Errors or the last lines only:** the checks print only what is wrong. Cut other long output, such as `git log -5 --oneline` or `| tail -5`, and open only the pictures of what changed.
- **Find the cause before running it again:** read the error and change something first. Then run only the part that failed, such as `python -m unittest tests.test_rules.Rules.test_pixel_art_only`, and everything once at the end.

## Where things are

Lines in `index.html` are very long. Search by name and cut the result, such as `grep -n "function drawRanking" index.html | cut -c1-300`. Its script runs in this order:

- Drawing: `pets`, `chain`, `past`, `T()`, `EN`, `props`, `DOCTORS`, `pet()`, `scene()`.
- Who and what: `cast`, `ROLES`, `roleOf()`, `S` (all data that was read), `taskState()`, `fired`.
- Dashboard: `drawTasks()`, `drawFired()`, `drawActivity()`, `drawOverview()`, `drawRanking()`, `drawNeeds()`, `alertNew()`, `drawCode()`, `card()`.
- Doctor: `RX`, `GIST`, `ideas()`, `choose()`, `start()`, `patient()`, `drawDoctor()`.
- Sync and example: `share()`, `TIDY`, `jot()`, `merge()`, `drawPhone()`, `example()`, `drawTry()`.
- Office: `block()`, `house()`, `buildRoom()`, `stackUp()`, `stairs()`, `settle()`, `people()`, `stand()`, `drawOffice()`, `drawCard()`, `asks()`, `track()`, `reply()`, `drawDid()`, `asked()`, `drawThaw()`, `liven()`, `tick()`, `children()`, `rounds()`, `moved()`, `placeCard()`, `away()`, `trip()`, `hit()`, `letGo()`, `drawBite()`.
- The rest: `hero()`, the help page (`VERSION`, `NEWS`), `drawChats()`, the connectors.

In `agent_monitor.py`: `Transcript` reads one record, `checkup()` is the doctor, `Monitor.snapshot()` is what the page gets, `make_handler()` serves the local page and `serve_mcp()` the Claude app.

Pictures are `.preview/<look>-<page>.png`. The looks are `wide-zh-night`, `phone-zh-day`, `medium-en-night` (not connected) and `small-en-day`.

Results on GitHub can be read without signing in, 60 times an hour: `https://api.github.com/repos/OWNER/REPO/commits/SHA/check-runs`. A Mac job that is cancelled after 15 minutes without a failed step never got a computer. Run it again; there is no bug to look for.

## Rules

`tests/test_rules.py` and `preview.py` check these, and say what to do: both languages on every label, `esc()` on all data, readable writing on a sign, no gradients or smooth movement, the phone layout, what an artifact may load or call, `localStorage` in `try`, standard library only, records never changed, and names that must match between files, also those in this file. When you add a rule that a machine can check, add a test there and not a line here. The rest needs judgement:

- **Privacy:** run `check_private.py` before every commit. The dashboard reads data live, so nothing personal belongs in these files.
- **Every system:** `agent_monitor.py` must work on Windows, Mac and Linux.
- **Text:** in script use `T("中文", "English")`; in HTML copy the `<span class="t">` pattern. Write Cantonese as spoken in Hong Kong.
- **Pictures first:** show it as a picture before using words: hearts for health, a bar for conversation length, a grid for working hours. A card adds a title, a state and one short line. Everything else goes behind Details.
- **Signs:** near-black writing on a pale sign (`--panel`).
- **Phone:** put rules for screens up to 600px in the block after `#bed`. The pages become tabs along the bottom, `--bar` high.
- **Pixel art only:** use sprite grids, flat colours and dithering.
- **Original characters only:** do not draw existing mascots, logos or characters.

## How the characters work

- `chain` is the current food chain, `past` holds earlier sea life, and `pets` holds other animals. `EN` has the English names. No drawing is ever deleted.
- `#picker`, where people chose other animals, is put away until it comes back as an extra. `marks()` shows it only to those who chose some before. To bring it back, remove that line and the `hidden`, but leave out `krillstraight`, `krillfront`, `krillswim`, `copepodold` and Other animals, as the owner asked. `preview.py` still saves a picture of everyone in `.preview/<look>-animals.png`: open that when asked for the earlier animals.
- In a sprite, `|` separates rows. A row of half width is mirrored; `f:1` means full-width rows. `w` is the grid size (20 if missing).
- Letters: `k` outline, `b` body, `d` dark, `l` belly, `w` white, `e` eye, `h` eye glint, `y` beak or feet, `p` cheek.
- `s` and `e` are the first row of the suit and the row after its last. `x` is the middle column.
- `ROLES` gives every agent a real job, one of six, and an animal to match. `roleOf()` picks it from the agent's type, then its task, then the tools it used. Never show a vague label such as "other".
- Bosses wear a suit, except at home and under the ice (`offDuty()`); agents do not. Krill are the default bosses: pink for Claude Code, blue for scheduled tasks, green for Claude chats.
- States: `run` working, `rest` asleep, `warn` no update for 10 minutes, `sad` fired: heavy eyelids, a tear, and `PACK` going into `BOX`. `leave()` plays it in `#leave`, outside the lists, because those are redrawn every second. `props` holds what a working character carries.

## How the office works

- `#office` shows the same data as a room seen from a corner. `block()` and `panel()` draw every wall and piece of furniture from pixel boxes; `iso()` turns a place `(i, j, z)` into the screen. Keep lengths even, so edges stay clean.
- `drawOffice()` runs on every refresh but touches only what changed, so nobody's animation restarts. `seats` in `floors` keeps each boss at the same desk. There are at least six small offices, empty or not, with up to four agents each; the rest are counted. `ROOMS` lists the sizes the room can grow to, and `SPOTS` the order in which offices are added, so nobody moves when it grows. It shrinks only once the page has been left. `PLANS` holds two plans, `wide` and a smaller one for `phone` with two agents each; `most` is how many `ROOMS` it may use. `hit()` picks whoever is nearest to the finger, because people overlap in a full room. `stackUp()` always fits every floor to the width, so nothing scrolls sideways.
- `stir()` keeps whoever was picked, picked up or hired back awake for ten minutes. It is a pose only, so never give them a tool.
- Picking someone wakes them and opens `#o-card`, a speech box over their head. `placeCard()` puts it outside `#office`, whose own layers would otherwise cover it. `SAYS` holds what a boss says when it needs the owner.
- There are four floors, `ward` (the hospital), `office`, `home` and `ice`, drawn by the same code: `settle()` gives everyone a place and `people()` draws them. `stackUp()` keeps each at its own height. `room.floor` is the chosen one, set by `ride()`: those above it get `up` and are nearly invisible, those below get `down` and are dark. Both are `inert` and without movement, because a moving picture under a filter is redrawn all the time. The page always opens at the office.
- `stairs()` hangs the stairs on the front edge of a floor, on the side with more room, and leaves their points in `way`. `moved()` keeps in `localStorage` who was on which floor, and `climb()` sends whoever has moved since up or down the stairs, also after the page was closed.
- `liven()` lets someone who is free get up, and `tick()` moves everyone who is out by two steps, ten times a second. What they do is a list in `v.todo`: `go()` along a path, or `be()` in one spot for a while with a bubble from `SIGNAL`. `placeOf()` and `route()` find the way along free lanes. `rest()` puts someone back at once. Only those who have finished may get up: the owner must always find work, and those who need an answer, at the desk. Under the ice nobody moves.
- `rounds()` sends one doctor at a time to a boss of its own project, the worst health first. The little ones at home (`children()`, `baby()`) are only for fun: never count them, and say so where they are explained.
- The town has one boss for each project, never one for each conversation: `bosses()` joins them by `bossOf()`, and `lead` is the conversation that speaks. A chat without a project has its own. The dashboard page still shows every conversation. Agents keep their real id in `key`, because that is what gets stopped. `halt()` stops every conversation of a project that is at work, and the shark says how many first.
- `shifts()` gives each scheduled task a boss, except one for a single time that is done. The local page cannot read them. The page cannot pause a task, so the shark refuses and says where to do it.
- `floorOf()` says where everyone is. A project is in the office for a day after its last message (`atDesk()`), then in `#homes`, and in `#cave` once it has rested longer than `mayRest()` allows: two weeks, or what the owner chose in `PACE`. A task that is on stays at home between two runs, however rare they are. A paused one goes under the ice after two missed runs (`beat()`) and at least a week.
- After a run of a scheduled task `drawDid()` asks whether the owner did their part, because nothing else can tell. `asks()` decides: a task that is on, whose last run went well, for three days or until the next run. Those that were answered before come first, three at most. A task that is asked about stays at its desk.
- `dids` holds the answers, `task|second` as `yes` or `no`, and a task alone as `off`. Only the last run can be answered, since the connector gives no others. Count answers only: a run without one is unknown, never a miss. A miss gets the next time and no blame (`reply()`), and there are no streaks to lose: this is no habit app.
- Once a week `drawThaw()` asks who should wake up. `asked()` picks at most three, counting those already answered that week, and only those who lay under the ice on Monday, so that nothing new comes up in between. Keep it that quiet: a page that nags gets closed.
- `naps` holds the answers. `wake` lets someone wait at home for a week, `sleep` leaves them, and `done` puts them on no floor, only in the list in `#o-ice`. News after an answer always wins over it (`nap()`), so a project that is worked on again comes back by itself. The entry of whoever was woken stays, which shows later whether waking helped.
- `hello()` is the first message for a project that is picked up again. It asks where the work stopped and for one small step, and must keep telling Claude to change nothing yet.
- `Monitor.resting()` sends one line for each project that rests, whatever period is chosen, by the time of the last message and never by the date of the file, which an app update can change. It holds titles only, so it may be synced.
- No project may get lost: that is what the town is for. Claude Code deletes conversations after 30 days, so `Monitor.remember()` keeps the folder, name and last use of each project in `dashboard-projects.json`. Never add what was said. `labels()` makes a name longer when two folders share it. Whoever does not fit on a floor is listed in `#o-more`.
- `#waiting` is the walk outside. It holds those who were exiled, never those the shark ate.
- Dragging someone (`drag`, `letGo()`) to `#shark` stops the work, and to `#sub` hides it. `crumbs()` leaves the remains of a meal: keep them cartoon scraps, never gore. The submarine opens its door as soon as someone is held next to it. `trip()` plays the rest; `aboard` keeps its passengers out of `#waiting` until they land, and the hiding itself is immediate. The shark must ask (`drawBite()`) before stopping work that is not finished, since a slip of the hand cannot be undone. Finished work is only marked `eaten`. Both stay in the fired list on the dashboard. Every drag also has a button in the speech box.

## How the doctor works

- `checkup()` in `agent_monitor.py` finds wasteful habits and returns codes and numbers, never sentences. `RX` in `index.html` turns each code into a problem and a remedy in both languages. Add a new check in both places, with a test.
- Count tokens once per message id: Claude Code writes one message over several lines and repeats its usage on each.
- Keep facts and judgement apart. Token counts are what the messages say, which leaves out Claude Code's background work; the limits at the top of `agent_monitor.py` are rules of thumb, and savings are estimates marked with `~`.
- `load` weighs tokens by `PRICES`, because re-reading is often most of the usage while new tokens hardly show it. Show it only as a share, never as money. Check `PRICES` against the official page when a model comes out. Claude Code notes its own cost in `cost-state` lines, now and then: compare with those.
- `measured()` leaves out whatever would save less than `WORTH` percent. `too_long()` replays a conversation as if it had been shortened at `LONG_CONTEXT`, with the price of shortening, so it can find that nothing would have been saved.
- Suggest only what the records show. Good work must come out as `fine`.
- The doctor shrimp (`doctor` in `chain`) always wears its white coat, so it has no suit version.
- Each project has one doctor. `breed()` in `agent_monitor.py` picks its kind from the files and tools used; `DOCTORS` in `index.html` holds that kind's name, colours and prop. Add a kind in both.
- `/project-doctor` writes `~/.claude/doctor/<folder>.json`. `clean_report()` treats it as untrusted and keeps only known fields and `https` links. If the format changes, change the skill, `clean_report()`, `advice()` and `tests/sample.py` together.

## Needs you, summary and alerts

- `Transcript.needs()` returns `answer`, `allow`, `limit` or nothing. `NEED` in `index.html` words them. `allow` is a guess from a quick tool that stays silent, so keep "probably" in the text.
- `Monitor.overview()` adds up the chosen period and the one before it, and is kept for 20 seconds. The size of a usage limit is not in the records: `limit` is what was used when it was last hit, dropped once more has been used without a stop. Never show it as the real limit.
- `overview()` spends at most `READ_FOR` seconds on records it has not read, says `partial`, and carries on at the next call.
- `example()` holds made-up work for newcomers. While `S.demo` is on, nothing may be saved, synced or redrawn from live data. If a field is added to a session, add it there too.
- `alertNew()` sends pop-ups on the local page only, and only for changes seen while the page is open.

## Ranking, ratings and Start

- `team` in a session is what the boss and its agents did in the chosen period: `tokens`, `load`, `actions`, `files`, `agents`. It holds counts only, so it may be synced.
- `jobs` is the boss's report: one entry per request with its first line, `gist()` of the last answer, tokens, actions, files and agents. It comes from the records, so it costs no tokens. It holds requests and replies, so it must never be synced. Marks for a job are kept as `session|job` and average into the boss.
- `rates` holds the owner's stars and `WHY` codes by session, saved and synced in the `book`. `care()` turns a project's average into the number of doctors and how often a check-up is due. The page only reminds: it never starts a check-up.
- `opens()` makes `claude://code/new?q=…&folder=…` links, for `start()` and for waking a project, on the local page only. They fill in a new conversation in the desktop app and never send it. Keep it that way.
- `drawWaiting()` shows those who are hidden, not those told to stop, in `#waiting`. It redraws only on a change, so that nobody jumps back.
- `NOTES` drops the app's own notes in front of a first message. Without it, sessions started by another session were taken for unused.

## Connectors

The artifact must declare `Claude Code Remote` with `list_triggers`, and `host:agent-monitor` with `get_agents` and `save_choices`, plus `db` with the rule path `""`, read and write `owner`. If you rename a tool, change `index.html`, `agent_monitor.py`, `README.md` and this file together.

## Check-ins

Chats on claude.ai cannot be listed, so each writes one document in the artifact's `checkins` collection. `drawChats()` in `index.html` reads them live; README.md has the fields. Nothing checks what a chat writes, so treat every field as untrusted. A running chat with no update for 30 minutes shows as quiet.

`LIVE` in `agent_monitor.py` stands in for `window.claude` on the local page. It has no `db` and no scheduled tasks, so those parts must cope without them.

## Phone sync and firing

- `share()` in `index.html` writes `phone/summary` in the artifact's database while the page is open on the computer. `drawPhone()` fills `S.code` and `S.projects` from it where the computer cannot be reached (`S.remote`), so every device draws the same page. It stays off until the owner turns it on. The `slim…()` functions run on the way out and on the way in: never add prompts, replies, paths or commands.
- `book` in `index.html` holds every choice (`fired`, `picks`, `rates`, `naps`, `paces`, `nudge`, `dids`, `cast`, `sky`) as `key -> [when, value]`, with `null` for one taken back. `saveChoices()` calls `jot()`, which finds what changed. For each key the newest wins, so never save a whole list at once. A new kind of choice needs an entry in `TIDY`, `jot()`, `unpack()` and `clean_choices()`. Answers about runs are many, so `trim()` and `clean_choices()` count them apart.
- The book lives in `localStorage`, in `phone/choices`, and in `~/.claude/dashboard-choices.json`. `Monitor.choose()` writes that file for the local page (`/api/choices`) and the Claude app (`save_choices`), one writer at a time. The page in the Claude app passes changes between the file and the database.
- A synced `stopped` or `eaten` is only a mark. It must never stop work.
- Suggestions are the owner's choice: `picks` holds `yes` or `no`, and `ideas()` lists what is open. Accepting only builds text to paste into Claude Code. A skipped one is hidden, does not change the hearts, and can be taken back.
- Fire hides: `staff()` applies `fired`. It stops work only on the local page, after `--allow-stop on` and a second click. `Monitor.stop()` leaves a request that `stop_hook.py` answers at the next tool call, once, within 10 minutes. The hook must stay small and must never fail in a way that blocks normal work. Say that work was told to stop, not that it has stopped.

## Not done yet

- Stopping work was tried once on a real session on Windows, and it stopped before its next command. Stopping a single agent has not been tried.
- The doctor was checked against the real records of one person, mostly with Opus 5.6. Its counts and weights held up. Nobody has yet followed its advice and measured what it saved, and `failed`, `small` and `model` never came up.
- Nobody has yet answered about a real run. The sign that it is easy enough would be seven answers for ten runs within two weeks.
- Nobody has yet woken a real project with Wake up. The first sign that it helps would be one left-behind project worked on again within four weeks.
- `setup.bat` and the live connection have not been tried on a real Windows computer.
- The dashboard cannot see chats that have not checked in, or agents inside a scheduled task.
