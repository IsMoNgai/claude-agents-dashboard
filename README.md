# Claude agents dashboard

A live dashboard of Claude agents, drawn as a pixel art food chain in a pixel art ocean. Krill in suits are the bosses. The plankton below them, such as diatoms, copepods and water fleas, are the agents they spawn.

![The dashboard with sample data](screenshot.png)

*The picture shows sample data. A switch at the top changes the dashboard between Cantonese and English.*

## Try it in a minute

You need [Python 3](https://www.python.org/downloads/). On this page choose **Code**, then **Download ZIP**, and unzip it.

- **Windows:** double-click `start.bat`.
- **Mac or Linux:** open a terminal in the folder and run `python3 agent_monitor.py`.

Your browser opens a live page with the Claude Code work on this computer. There is nothing to install and nothing leaves your computer. If you have not used Claude Code yet, choose **Show an example**.

To see it in the Claude app, on your phone, or with your scheduled tasks and chats, continue with [Set up](#set-up).

## Pages

- **Dashboard:** what your agents are doing right now, and your scheduled tasks.
- **Office:** the same work as a cartoon. Bosses sit at their desks with their team around them, and those who were exiled walk outside. Pick anyone and they wake up and tell you what they are doing. Drag them to the shark to [stop their work](#really-stop-work), or to the submarine, which puts them out on the seabed, to hide them.
- **Doctor:** every project has its own doctor shrimp, and its breed follows the work: coding, web pages, data, writing, research or general. Hearts show the project's health, a bar shows how long the conversation is, and one line gives a suggestion. Accept it to copy it for Claude Code, or skip it to see the next. Details holds the token counts, the evidence and the sources.
- **Characters:** pick who plays the bosses and the agents, and whether the sea is in day or night.
- **Help:** how to connect everything, what the characters mean, and fixes for common problems.

## What it shows

- **Scheduled tasks** in your Claude account: when each runs, how the last run went, and its instructions.
- **Claude Code sessions** on your computer, in every project: every agent each session spawned, and what it is doing now.
- **Claude chats** that check in: chats on claude.ai cannot be listed, so each one has to report for itself. See [Let chats check in](#3-let-chats-check-in).

**Needs you** comes first: work waiting for your answer or, probably, your permission, work that has gone quiet, and usage limits.

**Summary** counts sessions, agents, hours with work and new tokens for the last 24 hours, 7 days or 30 days, next to the period before. A bar compares the last five hours with the point where you last hit a five-hour limit, or with your own highest if that is not known. Claude Code does not record the real size of the limit, so treat the bar as a guide. A grid shows when each project was worked on. Work that ended over an hour ago is folded away. **Details** on a session holds the line that reopens it in a terminal.

**Boss ranking** puts the bosses side by side: your stars, how many times each team used a tool, and the new tokens it took. Open a boss's **report** to see each thing you asked for, what came of it in one line, and what it took, agents included. More actions do not mean better work, so your rating comes first: rate the jobs one by one, or the boss as a whole. Give 1 to 5 stars, and for 3 or fewer say what went wrong. A project averaging under 2.5 stars gets three doctors and a daily reminder for a check-up, under 4 gets two and a weekly one. It only reminds you: a check-up uses tokens, so you start it.

On the live page, **Start** opens a new conversation in the Claude desktop app, in the right folder and with an accepted suggestion or a check-up already typed in. You confirm the folder and press send. Elsewhere, copy the text instead.

| | Claude app or claude.ai | Local page |
| --- | --- | --- |
| Claude Code sessions | every 30 seconds, desktop app only | every second |
| Claude chats | as soon as a chat checks in | not shown |
| Scheduled tasks | every 30 seconds | not shown |

Every agent has a job, judged from its type, task and tools: checker, planner, researcher, data analyst, writer or builder. The characters show what each agent is doing. A sleeping one with ZZZ has finished or is waiting for its next run. A working one blinks and holds a matching item: a report for reading, a pencil for editing, a laptop for commands, a magnifying glass for searching, or a globe for web pages. A red exclamation mark means no update for a while. You can pick from 29 characters: one for the bosses and as many as you like for the agents. The sea has a day and a night look, chosen on the Characters page. If your system asks for reduced motion, the characters stay still.

**Fire** hides a boss or an agent from the screen. It paces along the seabed at the foot of the page, outside the office, with its box until you press **Hire back**. It does not stop the work unless you [allow that](#really-stop-work).

## Files

| File | What it does |
| --- | --- |
| `index.html` | The dashboard page, published as a private Claude artifact |
| `agent_monitor.py` | Reads Claude Code's records on this computer and passes them to the dashboard. Standard library only, and it never changes the records |
| `.claude/skills/project-doctor/` | The `/project-doctor` check-up. Setup copies it to `~/.claude/skills` so it works in every project |
| `start.bat` | Windows: double-click to open the live page |
| `setup.bat` | Windows: double-click to connect `agent_monitor.py` to the Claude desktop app |
| `stop_hook.py` | Stops work you fired, only if you [allow it](#really-stop-work) |

## Set up

You need a Claude account that can make artifacts, the Claude desktop app, and Python 3.

### 1. Make your own copy of the dashboard

Attach `index.html` to a chat with Claude and send this:

> Publish this page as a private artifact without changing it. Declare the `mcp` capability with the server `Claude Code Remote` and the tool `list_triggers`, and the server `host:agent-monitor` and the tool `get_agents`. Also declare the `db` capability with one rule: path `""`, read `owner`, write `owner`.

Open the artifact and allow it to read your scheduled tasks when it asks.

### 2. Connect Claude Code on your computer

1. Clone or download this repository into a folder that will not move.
2. **Windows:** double-click `setup.bat`. **Mac or Linux:** run `python3 agent_monitor.py --setup`.
3. Quit and reopen the Claude desktop app, then open the dashboard there.

Setup adds an `agent-monitor` entry to the desktop app's settings. It keeps your other settings and saves a backup first. To undo it, remove that entry and restart the app.

If Claude Code runs inside WSL, point setup at its records:

```
python agent_monitor.py --setup --root "\\wsl.localhost\Ubuntu\home\YOU\.claude\projects"
```

### 3. Let chats check in

Ask Claude in any chat that can use your artifacts:

> Check in to my Claude agents dashboard while you work: ARTIFACT LINK. In its database, keep one document in `checkins` for this chat, with `name`, `project`, `status` (running, done or stopped), `job` (read, write, run, find, web or spawn), `doing`, `result`, `started`, `updated` and `agents` (a list with `type`, `task`, `status`, `job`, `doing` and `result`). Times are ISO 8601. Update it when a step starts or ends, and set it to done when you finish. Leave out anything private.

A chat that says nothing for 30 minutes shows as quiet.

### See it on your phone

A phone cannot reach your computer. In the Claude app on your computer, open the dashboard and turn on **Phone sync** at the bottom of the first page. The same dashboard on your phone then shows the same characters, charts and suggestions. Firing someone or deciding on a suggestion on one device shows on the other. It updates while the dashboard is open on the computer.

It saves the titles of projects, conversations and agents, their states, health, the doctor's report and your choices in your artifact's database. Requests, replies, folders and commands are left out, but a conversation without a title shows the start of its first message. Turning it off deletes everything it saved.

### Really stop work

Fire normally only hides someone. To let it stop work too, run this once, then open the local page:

```
python agent_monitor.py --allow-stop on
```

This adds `stop_hook.py` to your Claude Code settings, and Claude Code runs it before every tool call. When you fire someone who is working, the page asks whether to stop the work or only hide it. The work stops at its next tool call, and changes already made stay. Use `--allow-stop off` to take it out. It works on the local page, not in the artifact or on a phone.

### Ask a doctor for a full check-up

In Claude Code, open a project and type `/project-doctor`. It measures the project, reads recent papers and expert advice, and gives up to three tips with sources. Each gain is marked as measured, taken from a source, or an estimate. It writes a report and does not change the project. Run it again later to see which tips are done.

It uses tokens, so it never starts by itself. If you did not use `--setup`, copy `.claude/skills/project-doctor` to `~/.claude/skills` first.

### Live, without the Claude app

Double-click `start.bat` on Windows, or run `python3 agent_monitor.py`. The same dashboard opens at http://127.0.0.1:8787 and refreshes every second. Turn on **Computer alerts** there to get a pop-up when work finishes, needs you or hits a limit. Alerts need that page open, and do not reach a phone.

## Privacy

- This repository holds code only. Your data is read live and is never saved into these files.
- Check-ins, and phone sync if you turn it on, are saved in your own artifact's database. The rule above lets only you read them.
- Check-up reports stay in `~/.claude/doctor` on your computer. The check-up searches the web, and is told never to put names, private code or file contents in a search.
- `agent_monitor.py` only reads Claude Code's records. The local page answers this computer only.
- The dashboard shows prompts, folder names and commands, which can be private. Check your screen before sharing it or posting a screenshot.
- When connected to the Claude app, the records shown pass through that app to your dashboard.

## Work on it with Claude Code

Open this folder in Claude Code. `CLAUDE.md` gives it the project's rules, and two skills cover the common jobs: `/add-character` and `/release`. Before sending a change, run:

```
python -m unittest discover tests
python tests/preview.py
python tests/check_private.py
```

The preview needs Playwright: `pip install playwright`, then `playwright install chromium`. Without that browser it uses an installed Chrome. GitHub runs all three checks on every push and keeps the pictures.

## Credits

The text uses [Fusion Pixel](https://github.com/TakWolf/fusion-pixel-font) by TakWolf, under the SIL Open Font License 1.1. The page loads it from the jsDelivr CDN and falls back to a system font if it cannot.

## Limits

- The token counts are the ones Claude Code records. The doctor's verdicts follow fixed rules of thumb and its savings are rough estimates. It cannot see tokens used by scheduled tasks or claude.ai chats.
- The dashboard cannot find chats that have not checked in, or the agents spawned inside a scheduled task.
- Agent status is inferred. An agent with no new record for 10 minutes shows as quiet, even if it is running a long command.

## Licence

[MIT](LICENSE). You may use, change and share it, also commercially, as long as you keep the copyright and licence notice.
