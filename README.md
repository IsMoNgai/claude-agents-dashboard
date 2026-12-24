# Claude agents dashboard

A live dashboard of Claude agents, drawn as a pixel art food chain in a pixel art ocean. Krill in suits are the bosses. The plankton below them, such as diatoms, copepods and water fleas, are the agents they spawn.

![The dashboard with sample data](screenshot.png)

*The picture shows sample data. A switch at the top changes the dashboard between Cantonese and English.*

## Pages

- **Dashboard:** what your agents are doing right now, and your scheduled tasks.
- **Doctor:** a cleaner shrimp in a white coat. It counts the tokens each Claude Code session and agent used, says whether that looks reasonable, and suggests ways to do the same work with fewer.
- **Characters:** pick who plays the bosses and the agents, and whether the sea is in day or night.
- **Help:** how to connect everything, what the characters mean, and fixes for common problems.

## What it shows

- **Scheduled tasks** in your Claude account: when each runs, how the last run went, and its instructions.
- **Claude Code sessions** on your computer from the last 24 hours: every agent each session spawned, and what it is doing now.

Both parts refresh every 30 seconds.

The characters show what each agent is doing. A sleeping one with ZZZ has finished or is waiting for its next run. A working one blinks and holds a matching item: a report for reading, a pencil for editing, a laptop for commands, a magnifying glass for searching, or a globe for web pages. A red exclamation mark means no update for a while. You can pick from 29 characters: one for the bosses and as many as you like for the agents. The sea has a day and a night look, chosen on the Characters page. If your system asks for reduced motion, the characters stay still.

## Files

| File | What it does |
| --- | --- |
| `index.html` | The dashboard page, published as a private Claude artifact |
| `agent_monitor.py` | Reads Claude Code's records on this computer and passes them to the dashboard. Standard library only, and it never changes the records |
| `setup.bat` | Windows: double-click to connect `agent_monitor.py` to the Claude desktop app |

## Set up

You need a Claude account that can make artifacts, the Claude desktop app, and Python 3.

### 1. Make your own copy of the dashboard

Attach `index.html` to a chat with Claude and send this:

> Publish this page as a private artifact without changing it. Declare the `mcp` capability with the server `Claude Code Remote` and the tool `list_triggers`, and the server `host:agent-monitor` and the tool `get_agents`.

Open the artifact and allow it to read your scheduled tasks when it asks.

### 2. Connect Claude Code on your computer

1. Clone this repository, or put `agent_monitor.py` and `setup.bat` in a folder that will not move.
2. **Windows:** double-click `setup.bat`. **Mac or Linux:** run `python3 agent_monitor.py --setup`.
3. Quit and reopen the Claude desktop app, then open the dashboard there.

Setup adds an `agent-monitor` entry to the desktop app's settings. It keeps your other settings and saves a backup first. To undo it, remove that entry and restart the app.

If Claude Code runs inside WSL, point setup at its records:

```
python agent_monitor.py --setup --root "\\wsl.localhost\Ubuntu\home\YOU\.claude\projects"
```

### Without the Claude app

Run `python3 agent_monitor.py` for a simpler local page at http://127.0.0.1:8787. It shows Claude Code agents only, in Cantonese.

## Privacy

- This repository holds code only. Your data is read live and is never saved into these files.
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

The preview needs Playwright: `pip install playwright`, then `playwright install chromium`.

## Credits

The text uses [Fusion Pixel](https://github.com/TakWolf/fusion-pixel-font) by TakWolf, under the SIL Open Font License 1.1. The page loads it from the jsDelivr CDN and falls back to a system font if it cannot.

## Limits

- The token counts are the ones Claude Code records. The doctor's verdicts follow fixed rules of thumb and its savings are rough estimates. It cannot see tokens used by scheduled tasks or claude.ai chats.
- The dashboard cannot list every running chat in the account, or the agents spawned inside a scheduled task.
- Agent status is inferred. An agent with no new record for 10 minutes shows as quiet, even if it is running a long command.
