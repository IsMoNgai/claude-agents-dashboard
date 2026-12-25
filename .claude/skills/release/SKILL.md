---
name: release
description: Check, commit and push the dashboard, give it a version, then update the live artifact. Use when asked to publish, release, upload or push this project, or to make a new version.
---

1. Work on a branch, never on `main`. Run the three checks in CLAUDE.md. Stop and explain if one fails.
2. If the look changed, run `python tests/preview.py --readme`, then open `screenshot.png` and `office.png` and confirm they show sample data only.
3. Update `README.md`, and the help page in `index.html`, if setup or features changed.
4. If people who use the dashboard would notice the change, give it a version: patch for fixes, minor for features, major if they must set something up again. Several small changes can share one. Add it to the top of `CHANGELOG.md` with today's date, in words a user understands, and set the version in `README.md`, `VERSION` in `agent_monitor.py` and `index.html`, and `NEWS` there in both languages.
5. Show the person a short summary of the changes and the version. Commit and push only if they asked for that.
6. When GitHub's checks pass, and the person agreed, move `main` forward. Then tag that commit `v` plus the version and push the tag: GitHub makes the release from `CHANGELOG.md`. Never move or reuse a tag; fix a mistake with a new version.
7. The owner's artifact link is in `CLAUDE.local.md`, which git ignores. If you have a tool that updates artifacts, publish `index.html` to that same artifact and keep its declared connectors. If not, say so, and tell them to ask Claude in a chat to update it from the repository.
8. Never write the artifact link into a file that git tracks.
