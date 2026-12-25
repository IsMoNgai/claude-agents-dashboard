# Krilltown

See what your Claude agents are doing, as a pixel art ocean. Krill in suits are the bosses. The plankton around them, such as diatoms, copepods and water fleas, are the agents they spawn.

![The office, with sample data](office.png)

*The pictures show sample data. The dashboard speaks Cantonese and English. It was called Claude agents dashboard until version 0.8.0.*

**Latest version: 0.14.0.** See [what's new](CHANGELOG.md).

## Try it in a minute

You need [Python 3](https://www.python.org/downloads/). On this page choose **Code**, then **Download ZIP**, and unzip it.

- **Windows:** double-click `start.bat`.
- **Mac or Linux:** open a terminal in the folder and run `python3 agent_monitor.py`.

Your browser opens a live page with the Claude Code work on this computer. There is nothing to install and your records stay on your computer. If you have not used Claude Code yet, choose **Show an example**.

To see it in the Claude app, on your phone, or with your scheduled tasks and chats, continue with [Set up](#set-up).

## What you can do

| Page | What it is for |
| --- | --- |
| **Dashboard** | Who is at work, what needs you, a summary, and a ranking of your bosses |
| **Office** | The same work as a cartoon you can play with |
| **Doctor** | How healthy each project is, and how to use fewer tokens |
| **Characters** | Who is who in the food chain, and day or night |
| **Help** | How to connect, what the characters mean, and fixes |

### Dashboard

![The dashboard, with sample data](screenshot.png)

- **Needs you** comes first: work waiting for your answer or, probably, your permission, work that has gone quiet, and usage limits.
- **Summary** counts sessions, agents, hours and new tokens for 24 hours, 7 days or 30 days, next to the period before. Claude Code does not record the real size of your usage limit, so treat that bar as a guide.
- **Boss ranking** compares what each team did and its share of the usage. Open a boss's **report** to see each job and its result in one line, and give it 1 to 5 stars. Projects with low marks get more doctors and more reminders for a check-up.
- **Start**, on the live page, opens a new conversation in the Claude desktop app with the text already typed in. You press send.

### Office

Each project has one boss here, who speaks for all its conversations, and each scheduled task has a blue one. There are six small offices, and more are added when you have more bosses, up to 20 on a computer and 12 on a phone. Bosses sit with up to four of their agents (two on a phone), and anyone who does not fit is counted.

- **Pick anyone** and they wake up and tell you what they are doing. They stay awake for ten minutes.
- **Drag them to the submarine** to hide them. It puts them out on the seabed, where they walk with their box until you press **Hire back**. Their work goes on and still uses tokens.
- **Drag them to the shark** to stop their work. It asks first if the work is not finished. This needs the live page and [your permission](#really-stop-work).

The **Fire** button on the dashboard does the same as these two.

![The floor with the homes, seen through the office and the hospital, with sample data](town.png)

The office is one of four floors, joined by stairs. Pick a floor, and those above it turn nearly invisible, so that you look down into it.

- **Hospital**, on top: a bed and a screen with the health of each project, and its doctor. Doctors take the stairs to the office to talk with their team. Pick one to read its advice.
- **Office**: today's work. Bosses and agents who have finished walk about and chat. Those at work, or waiting for you, stay at their desks.
- **Homes**: a project without news for a day walks home. A scheduled task waits here between two runs. They sleep, and play with their little ones, who are only there for fun and stand for nothing.
- **Under the ice**: projects without news for two weeks, or for longer than the pace you chose, and scheduled tasks that were paused and have missed two runs, after at least a week.

**Did you do it?** A scheduled task can remind you, but Claude cannot see whether you did your part. So after each run the first page asks, for up to three days and about three tasks at most:

- **I did it** or **Not this time** takes one tap and no typing. The last eight answers show as a row of tiles. A run you did not answer counts as nothing, not as a miss.
- **Don't ask** is for tasks that need nothing from you, such as a news summary. To be asked again, open the task's details under Scheduled tasks.

You can also answer in the task's speech box in the office, where it waits at its desk for you. This works in the Claude app, on claude.ai and on your phone, but not on the local page, which cannot see scheduled tasks. Turn on [phone sync](#see-it-on-your-phone) to keep the answers together.

**Who should wake up?** Once a week the first page asks about those under the ice, at most three of them:

- **Wake up** sends the project home for a week, to wait for you. On the local page this opens a new conversation in its folder with a first message filled in, which asks where you stopped and what one small next step is. Nothing is sent until you press send. Elsewhere you get the message to copy.
- **Sleep on** leaves it where it is, until a later week.
- **Done** takes it out of the town, and it does not come up again. It stays in a list below the ice, and comes back by itself if you work on it again.

You can take an answer back, or turn the question off. Every project also has its own **pace**, in its speech box: every day, week, month or year, or whenever. A quicker pace sends it under the ice sooner, and "whenever" keeps it out. Scheduled tasks follow their own timetable.

Pick someone at home or under the ice to see what they were working on and when. Write in one of the project's conversations, or start a new one, and they walk back to work by themselves.

This goes by the last message in a project, whatever period you chose. Claude Code deletes old conversations that were started in a terminal, after 30 days unless you change its [`cleanupPeriodDays`](https://code.claude.com/docs/en/settings-reference) setting. Krilltown still remembers the project once it has seen it: its name, its folder and when you last used it. To forget them all, delete `~/.claude/dashboard-projects.json`.

### Doctor

Every project has its own doctor shrimp, and its breed follows the work: coding, web pages, data, writing, research or general. Hearts show the project's health, and one line gives a suggestion to accept or skip. **Details** holds the token counts, the evidence and the sources.

### What the characters mean

Every agent has a job, judged from its type, task and tools: checker, planner, researcher, data analyst, writer or builder. Those at work hold a matching item, such as a pencil for editing or a laptop for commands. ZZZ means finished or waiting for the next run. A red exclamation mark means no update for a while. If your system asks for reduced motion, they stay still.

## What it can see

| | Claude app or claude.ai | Local page |
| --- | --- | --- |
| Claude Code sessions, in every project | every 30 seconds, desktop app only | every second |
| Claude chats that [check in](#3-let-chats-check-in) | as soon as a chat checks in | not shown |
| Scheduled tasks | every 30 seconds | not shown |

## Files

| File | What it does |
| --- | --- |
| `index.html` | The dashboard page, published as a private Claude artifact |
| `agent_monitor.py` | Reads Claude Code's records on this computer and passes them to the dashboard. Standard library only, and it never changes the records |
| `CHANGELOG.md` | What each version brought |
| `.claude/skills/project-doctor/` | The `/project-doctor` check-up. Setup copies it to `~/.claude/skills` so it works in every project |
| `start.bat` | Windows: double-click to open the live page |
| `setup.bat` | Windows: double-click to connect `agent_monitor.py` to the Claude desktop app |
| `stop_hook.py` | Stops work you fired, only if you [allow it](#really-stop-work) |

## Set up

You need a Claude account that can make artifacts, the Claude desktop app, and Python 3.

### 1. Make your own copy of the dashboard

Attach `index.html` to a chat with Claude and send this:

> Publish this page as a private artifact without changing it. Declare the `mcp` capability with the server `Claude Code Remote` and the tool `list_triggers`, and the server `host:agent-monitor` and the tools `get_agents` and `save_choices`. Also declare the `db` capability with one rule: path `""`, read `owner`, write `owner`.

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

> Check in to my Krilltown dashboard while you work: ARTIFACT LINK. In its database, keep one document in `checkins` for this chat, with `name`, `project`, `status` (running, done or stopped), `job` (read, write, run, find, web or spawn), `doing`, `result`, `started`, `updated` and `agents` (a list with `type`, `task`, `status`, `job`, `doing` and `result`). Times are ISO 8601. Update it when a step starts or ends, and set it to done when you finish. Leave out anything private.

A chat that says nothing for 30 minutes shows as quiet.

### See it on your phone

A phone cannot reach your computer. In the Claude app on your computer, open the dashboard and turn on **Phone sync** at the bottom of the first page. The same dashboard on your phone then shows the same characters, charts and suggestions. It updates while the dashboard is open on the computer.

Who you fired, your stars, suggestions, characters, who you woke, the pace of each project, your answers about scheduled tasks, and day or night are the same everywhere. The local page and the Claude app share them through a small file on your computer, `~/.claude/dashboard-choices.json`, even without phone sync. The Claude app passes them on to your phone. A change can take about 30 seconds to arrive. The language is chosen on each device.

It saves the titles of projects, conversations and agents, with up to 100 projects that rest at home or under the ice, their states, health, the doctor's report and your choices in your artifact's database. Requests, replies, folders and commands are left out, but a conversation without a title shows the start of its first message. Turning it off deletes everything it saved.

### Really stop work

Fire normally only hides someone. To let it stop work too, run this once, then open the local page:

```
python agent_monitor.py --allow-stop on
```

This adds `stop_hook.py` to your Claude Code settings, and Claude Code runs it before every tool call. When you fire someone who is working, or drag them to the shark, the page asks before it stops the work. The work stops at its next tool call, and changes already made stay. Use `--allow-stop off` to take it out. It works on the local page, not in the artifact or on a phone.

### Ask a doctor for a full check-up

In Claude Code, open a project and type `/project-doctor`. It measures the project, reads recent papers and expert advice, and gives up to three tips with sources. Each gain is marked as measured, taken from a source, or an estimate. It writes a report and does not change the project. Run it again later to see which tips are done.

It uses tokens, so it never starts by itself. If you did not use `--setup`, copy `.claude/skills/project-doctor` to `~/.claude/skills` first.

### Live, without the Claude app

Double-click `start.bat` on Windows, or run `python3 agent_monitor.py`. The same dashboard opens at http://127.0.0.1:8787 and refreshes every second. Turn on **Computer alerts** there to get a pop-up when work finishes, needs you or hits a limit. Alerts need that page open, and do not reach a phone.

## Update to a new version

The Help page shows which version you have. See [what's new](CHANGELOG.md), then:

1. Download the ZIP again and replace the files in the same folder, or run `git pull`.
2. Restart `start.bat` or `agent_monitor.py`. If you connected the Claude desktop app, quit it fully and open it again.
3. If you made your own artifact, attach the new `index.html` to a chat with Claude and ask it to update that same artifact. Coming from 0.4.0 or older, also ask it to add the tool `save_choices` to the server `host:agent-monitor`, and allow it when the page asks. Otherwise keep the connectors as they are.

## Privacy

- This repository holds code only. Your data is read live and is never saved into these files.
- Check-ins, and phone sync if you turn it on, are saved in your own artifact's database. The rule above lets only you read them.
- Your choices, with the titles of the work you fired and the names of projects you answered about, stay in `~/.claude/dashboard-choices.json`. Marking work as stopped there cannot stop anything on another device.
- Your answers about scheduled tasks are kept with them: the task's id, the time of the run, and yes or no. Never its name or what it says.
- The name and folder of each project, and when you last used it, stay in `~/.claude/dashboard-projects.json`, also after its conversations were deleted. A project from a throwaway folder is named after its conversation. Nothing else you said is kept.
- Check-up reports stay in `~/.claude/doctor` on your computer. The check-up searches the web, and is told never to put names, private code or file contents in a search.
- `agent_monitor.py` only reads Claude Code's records, and never changes them. The local page answers this computer only.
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

- The token counts are the ones Claude Code records for each message. Work it does in the background, such as shortening a conversation, is not in them, so the real usage is a little higher. Shares of usage weigh each kind of token by the [official prices](https://platform.claude.com/docs/en/about-claude/pricing); Anthropic does not say exactly how it counts towards a plan's limit. The doctor's verdicts follow fixed rules of thumb and its savings are rough estimates. It cannot see tokens used by scheduled tasks or claude.ai chats.
- The dashboard cannot find chats that have not checked in, or the agents spawned inside a scheduled task.
- The checks run on Windows, Linux and Mac, but `setup.bat` and phone sync have had little use on real computers yet. Please [report a problem](https://github.com/IsMoNgai/krilltown/issues) if you meet one.
- Agent status is inferred. An agent with no new record for 10 minutes shows as quiet, even if it is running a long command.

## Licence

[MIT](LICENSE). You may use, change and share it, also commercially, as long as you keep the copyright and licence notice.

Krilltown is an independent project. It is not made or endorsed by Anthropic.
