# Claude agents dashboard

A pixel art ocean that shows what a person's Claude agents are doing. Other people use this public project, so keep it simple to set up and free of anyone's private details.

## Files

- `index.html`: the whole dashboard in one file, with its styles, sprites and script. It runs as a Claude artifact and has four pages: `#dashboard`, `#doctor`, `#characters`, `#help`.
- `agent_monitor.py`: reads Claude Code's records in `~/.claude/projects`. It serves them to the dashboard as a local MCP server (`--mcp`), connects itself to the Claude desktop app (`--setup`), or, with no option, serves `index.html` itself and refreshes it every second.
- `setup.bat`: runs `--setup` on Windows.
- `tests/`: `sample.py` holds made-up records. Never use real ones in tests, screenshots or examples.

## Checks

Run all of these after a change:

```
python -m unittest discover tests
python tests/preview.py
python tests/check_private.py
```

`preview.py` needs Playwright and saves pictures to `.preview/`. Look at them after any visual change. Add `--readme` to refresh `screenshot.png`.

## Rules

- **Privacy:** run `check_private.py` before every commit. The dashboard reads data live, so nothing personal belongs in these files.
- **Read only:** `agent_monitor.py` never changes Claude Code's records. It uses the Python standard library only, and must work on Windows, Mac and Linux.
- **Text:** every label needs Cantonese and English. In script use `T("中文", "English")`; in HTML copy the `<span class="t">` pattern. Write Cantonese as spoken in Hong Kong.
- **Data is not markup:** pass anything from connectors or records through `esc()` before it goes into HTML.
- **Readable text:** near-black writing on a pale sign (`--panel`), never straight on the water. Check both day and night.
- **Pixel art only:** use sprite grids, flat colours and dithering. No smooth gradients. Movement goes in steps.
- **Original characters only:** do not draw existing mascots, logos or characters.
- **Artifact limits:** the page can load libraries and fonts from cdnjs or jsDelivr only, and has no `alert`, downloads or outside requests. Put `localStorage` in `try`/`catch`.

## How the characters work

- `chain` is the current food chain, `past` holds earlier sea life, and `pets` holds other animals. `EN` has the English names.
- In a sprite, `|` separates rows. A row of half width is mirrored; `f:1` means full-width rows. `w` is the grid size (20 if missing).
- Letters: `k` outline, `b` body, `d` dark, `l` belly, `w` white, `e` eye, `h` eye glint, `y` beak or feet, `p` cheek.
- `s` and `e` are the first row of the suit and the row after its last. `x` is the middle column.
- Bosses wear a suit; agents do not. Krill are the default bosses: pink for Claude Code, blue for scheduled tasks, green for Claude chats.
- States: `run` working, `rest` asleep, `warn` no update for 10 minutes. `props` holds what a working character carries.

## How the doctor works

- `checkup()` in `agent_monitor.py` finds wasteful habits and returns codes and numbers, never sentences. `RX` in `index.html` turns each code into a problem and a remedy in both languages. Add a new check in both places, with a test.
- Count tokens once per message id: Claude Code writes one message over several lines and repeats its usage on each.
- Keep facts and judgement apart. Token counts are exact; the limits at the top of `agent_monitor.py` are rules of thumb, and savings are estimates marked with `~`.
- Suggest only what the records show. Good work must come out as `fine`.
- The doctor shrimp (`doctor` in `chain`) always wears its white coat, so it has no suit version.

## Connectors

The artifact must declare `Claude Code Remote` with `list_triggers`, and `host:agent-monitor` with `get_agents`, plus `db` with the rule path `""`, read and write `owner`. If you rename a tool, change `index.html`, `agent_monitor.py`, `README.md` and this file together.

## Check-ins

Chats on claude.ai cannot be listed, so each writes one document in the artifact's `checkins` collection. `drawChats()` in `index.html` reads them live; README.md has the fields. Nothing checks what a chat writes, so treat every field as untrusted. A running chat with no update for 30 minutes shows as quiet.

`LIVE` in `agent_monitor.py` stands in for `window.claude` on the local page. It has no `db` and no scheduled tasks, so those parts must cope without them.

## Not done yet

- The doctor has only been tried on made-up records. Compare it with `/usage` or `/context` in a real session.
- `setup.bat` and the live connection have not been tried on a real Windows computer.
- There is no licence, so others may not have the right to reuse the code. The owner decides.
- The dashboard cannot see chats that have not checked in, or agents inside a scheduled task.
