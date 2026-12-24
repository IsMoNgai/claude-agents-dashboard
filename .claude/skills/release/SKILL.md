---
name: release
description: Check, commit and push the dashboard, then update the live artifact. Use when asked to publish, release, upload or push this project.
---

1. Run the three checks in CLAUDE.md. Stop and explain if one fails.
2. If the look changed, run `python tests/preview.py --readme`, then open `screenshot.png` and confirm it shows sample data only.
3. Update `README.md`, and the help page in `index.html`, if setup or features changed.
4. Show the person a short summary of the changes. Commit and push only if they asked for that.
5. The owner's artifact link is in `CLAUDE.local.md`, which git ignores. If you have a tool that updates artifacts, publish `index.html` to that same artifact and keep its declared connectors. If not, say so, and tell them to ask Claude in a chat to update it from the repository.
6. Never write the artifact link into a file that git tracks.
