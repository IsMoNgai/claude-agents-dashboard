# Krilltown

A pixel art ocean that shows what a person's Claude agents are doing. Other people use this public project, so keep it simple to set up and free of anyone's private details.

## Files

The project was called Claude agents dashboard until 0.8.0. Keep these inner names, so that nobody has to set it up again: the server `agent-monitor`, `dashboard-choices.json`, and the names of the files.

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

`preview.py` needs Playwright and saves pictures to `.preview/`. Look at them after any visual change. Add `--readme` to refresh `screenshot.png` and `office.png`.

## Rules

- **Privacy:** run `check_private.py` before every commit. The dashboard reads data live, so nothing personal belongs in these files.
- **Read only:** `agent_monitor.py` never changes Claude Code's records. It uses the Python standard library only, and must work on Windows, Mac and Linux.
- **Text:** every label needs Cantonese and English. In script use `T("中文", "English")`; in HTML copy the `<span class="t">` pattern. Write Cantonese as spoken in Hong Kong.
- **Pictures first:** show it as a picture before using words: hearts for health, a bar for conversation length, a grid for working hours. A card adds a title, a state and one short line. Everything else goes behind Details.
- **Data is not markup:** pass anything from connectors or records through `esc()` before it goes into HTML.
- **Readable text:** near-black writing on a pale sign (`--panel`), never straight on the water. Check both day and night.
- **Phone:** all rules for screens up to 600px are in one block after `#bed`, near the end of the styles. The pages become tabs along the bottom, `--bar` high; anything fixed to the bottom must add `--bar`. Nothing may stick out of the screen: `PHONE` in `tests/preview.py` checks it at 390 and 320px.
- **Pixel art only:** use sprite grids, flat colours and dithering. No smooth gradients. Movement goes in steps.
- **Original characters only:** do not draw existing mascots, logos or characters.
- **Artifact limits:** the page can load libraries and fonts from cdnjs or jsDelivr only, and has no `alert`, downloads or outside requests. Put `localStorage` in `try`/`catch`.

## How the characters work

- `chain` is the current food chain, `past` holds earlier sea life, and `pets` holds other animals. `EN` has the English names.
- In a sprite, `|` separates rows. A row of half width is mirrored; `f:1` means full-width rows. `w` is the grid size (20 if missing).
- Letters: `k` outline, `b` body, `d` dark, `l` belly, `w` white, `e` eye, `h` eye glint, `y` beak or feet, `p` cheek.
- `s` and `e` are the first row of the suit and the row after its last. `x` is the middle column.
- `ROLES` gives every agent a real job, one of six, and an animal to match. `roleOf()` picks it from the agent's type, then its task, then the tools it used. Never show a vague label such as "other".
- Bosses wear a suit; agents do not. Krill are the default bosses: pink for Claude Code, blue for scheduled tasks, green for Claude chats.
- States: `run` working, `rest` asleep, `warn` no update for 10 minutes, `sad` fired: heavy eyelids, a tear, and `PACK` going into `BOX`. `leave()` plays it in `#leave`, outside the lists, because those are redrawn every second. `props` holds what a working character carries.

## How the office works

- `#office` shows the same data as a room seen from a corner. `block()` and `panel()` draw every wall and piece of furniture from pixel boxes; `iso()` turns a place `(i, j, z)` into the screen. Keep lengths even, so edges stay clean.
- `drawOffice()` runs on every refresh but touches only what changed, so nobody's animation restarts. `room.seats` keeps each boss at the same desk. There are at least six small offices, empty or not, with up to four agents each; the rest are counted. `ROOMS` lists the sizes the room can grow to, and `SPOTS` the order in which offices are added, so nobody moves when it grows. It shrinks only once the page has been left. `PLANS` holds two plans, `wide` and a smaller one for `phone` with two agents each; `most` is how many `ROOMS` it may use. `hit()` picks whoever is nearest to the finger, because people overlap in a full room. `fitRoom()` always fits the room to the width, so it never scrolls sideways.
- `stir()` keeps whoever was picked, picked up or hired back awake for ten minutes. It is a pose only, so never give them a tool.
- Picking someone wakes them and opens `#o-card`, a speech box over their head. `placeCard()` puts it outside `#office`, whose own layers would otherwise cover it. `SAYS` holds what a boss says when it needs the owner.
- `#waiting` is the walk outside. It holds those who were exiled, never those the shark ate.
- Dragging someone (`drag`, `letGo()`) to `#shark` stops the work, and to `#sub` hides it. `crumbs()` leaves the remains of a meal: keep them cartoon scraps, never gore. The submarine opens its door as soon as someone is held next to it. `trip()` plays the rest; `aboard` keeps its passengers out of `#waiting` until they land, and the hiding itself is immediate. The shark must ask (`drawBite()`) before stopping work that is not finished, since a slip of the hand cannot be undone. Finished work is only marked `eaten`. Both stay in the fired list on the dashboard. Every drag also has a button in the speech box.

## How the doctor works

- `checkup()` in `agent_monitor.py` finds wasteful habits and returns codes and numbers, never sentences. `RX` in `index.html` turns each code into a problem and a remedy in both languages. Add a new check in both places, with a test.
- Count tokens once per message id: Claude Code writes one message over several lines and repeats its usage on each.
- Keep facts and judgement apart. Token counts are exact; the limits at the top of `agent_monitor.py` are rules of thumb, and savings are estimates marked with `~`.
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

- `team` in a session is what the boss and its agents did in the chosen period: `tokens`, `actions`, `files`, `agents`. It holds counts only, so it may be synced.
- `jobs` is the boss's report: one entry per request with its first line, `gist()` of the last answer, tokens, actions, files and agents. It comes from the records, so it costs no tokens. It holds requests and replies, so it must never be synced. Marks for a job are kept as `session|job` and average into the boss.
- `rates` holds the owner's stars and `WHY` codes by session, saved and synced in the `book`. `care()` turns a project's average into the number of doctors and how often a check-up is due. The page only reminds: it never starts a check-up.
- `start()` makes `claude://code/new?q=…&folder=…` links, on the local page only. They fill in a new conversation in the desktop app and never send it. Keep it that way.
- `drawWaiting()` shows those who are hidden, not those told to stop, in `#waiting`. It redraws only on a change, so that nobody jumps back.
- `NOTES` drops the app's own notes in front of a first message. Without it, sessions started by another session were taken for unused.

## Connectors

The artifact must declare `Claude Code Remote` with `list_triggers`, and `host:agent-monitor` with `get_agents` and `save_choices`, plus `db` with the rule path `""`, read and write `owner`. If you rename a tool, change `index.html`, `agent_monitor.py`, `README.md` and this file together.

## Check-ins

Chats on claude.ai cannot be listed, so each writes one document in the artifact's `checkins` collection. `drawChats()` in `index.html` reads them live; README.md has the fields. Nothing checks what a chat writes, so treat every field as untrusted. A running chat with no update for 30 minutes shows as quiet.

`LIVE` in `agent_monitor.py` stands in for `window.claude` on the local page. It has no `db` and no scheduled tasks, so those parts must cope without them.

## Phone sync and firing

- `share()` in `index.html` writes `phone/summary` in the artifact's database while the page is open on the computer. `drawPhone()` fills `S.code` and `S.projects` from it where the computer cannot be reached (`S.remote`), so every device draws the same page. It stays off until the owner turns it on. The `slim…()` functions run on the way out and on the way in: never add prompts, replies, paths or commands.
- `book` in `index.html` holds every choice (`fired`, `picks`, `rates`, `cast`, `sky`) as `key -> [when, value]`, with `null` for one taken back. `saveChoices()` calls `jot()`, which finds what changed. For each key the newest wins, so never save a whole list at once. A new kind of choice needs an entry in `TIDY`, `jot()`, `unpack()` and `clean_choices()`.
- The book lives in `localStorage`, in `phone/choices`, and in `~/.claude/dashboard-choices.json`. `Monitor.choose()` writes that file for the local page (`/api/choices`) and the Claude app (`save_choices`), one writer at a time. The page in the Claude app passes changes between the file and the database.
- A synced `stopped` or `eaten` is only a mark. It must never stop work.
- Suggestions are the owner's choice: `picks` holds `yes` or `no`, and `ideas()` lists what is open. Accepting only builds text to paste into Claude Code. A skipped one is hidden, does not change the hearts, and can be taken back.
- Fire hides: `staff()` applies `fired`. It stops work only on the local page, after `--allow-stop on` and a second click. `Monitor.stop()` leaves a request that `stop_hook.py` answers at the next tool call, once, within 10 minutes. The hook must stay small and must never fail in a way that blocks normal work. Say that work was told to stop, not that it has stopped.

## Not done yet

- Stopping work was tried once on a real session on Windows, and it stopped before its next command. Stopping a single agent has not been tried.
- The doctor has only been tried on made-up records. Compare it with `/usage` or `/context` in a real session.
- `setup.bat` and the live connection have not been tried on a real Windows computer.
- The dashboard cannot see chats that have not checked in, or agents inside a scheduled task.
