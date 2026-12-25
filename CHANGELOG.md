# What's new

The newest version is at the top. Versions are numbered `major.minor.patch`: patch for fixes, minor for new features, major when you have to set something up again. Until 1.0.0, some parts have not been tried on every system; see [Limits](https://github.com/IsMoNgai/krilltown/blob/main/README.md#limits).

## 0.14.0 (2026-12-26)

A scheduled task can remind you, but Claude cannot see whether you did your part. Now you can tell it with one tap.

### Added
- **Did you do it?** After a scheduled task has run, the first page asks, for up to three days and about three tasks at most. Answer I did it or Not this time, without typing. You can take an answer back.
- Don't ask is for tasks that need nothing from you, such as a news summary. You can turn the question on again in the task's details.
- The last eight answers show as a row of tiles. A run you did not answer counts as nothing, not as a miss.
- In the office, a task that waits for your answer stays at its desk. Pick it and answer in its speech box.

### Changed
- Your answers are the same on every device, like your other choices. They hold the task's id, the time of the run, and yes or no, never its name or what it says. Close and reopen the Claude app after updating, or they stay in one place.

The local page cannot see scheduled tasks, so it does not ask.

## 0.13.0 (2026-12-26)

The town now asks about the projects you left behind, once a week and no more.

### Added
- **Who should wake up?** Once a week the first page asks about at most three projects or paused tasks that lie under the ice. Wake up sends one home for a week to wait for you, Sleep on leaves it, and Done takes it out of the town. You can take an answer back, or turn the question off.
- On the local page, Wake up opens a new conversation in the project's folder with a first message filled in. It asks where you stopped and what one small next step is, and nothing is sent until you press send. In the Claude app you get the message to copy.
- Every project has its own pace, in its speech box: every day, week, month or year, or whenever. It decides how long a project may rest before it goes under the ice. Until you choose, that is two weeks, as before. Scheduled tasks follow their own timetable.
- Whoever is done is listed below the ice. You can bring it back there, and it comes back by itself when you work on it again.

### Changed
- Your answers and paces are the same on every device, like your other choices. Close and reopen the local page and the Claude app after updating, or they stay in one place.

## 0.12.0 (2026-12-25)

The first step towards a town that looks after all your projects, so that none is forgotten.

### Changed
- The town has one boss for each project, who speaks for all its conversations. The one that needs you most comes first. The Dashboard page still shows every conversation.
- Hiding a boss in the town hides the whole project, with new conversations too, until you hire it back. The shark stops every conversation of the project that is at work, and says how many before it does.
- Two projects whose folders have the same name are told apart by the folder above.

### Added
- Scheduled tasks live in the town, in the Claude app. They are at home between two runs. A paused one goes under the ice after it has missed two runs, and at least a week.
- The town remembers a project after Claude Code has deleted its old conversations. The project's name, its folder and when you last used it are kept on your computer, in `~/.claude/dashboard-projects.json`, and nothing you said, except that a project from a throwaway folder is named after its conversation.
- Projects that do not fit under the ice or in the homes are listed below the floor.

## 0.11.1 (2026-12-25)

### Changed
- The doctor was checked against real records for the first time, and most of its warnings did not hold up. It now mentions a habit only if doing it differently would have saved at least 5% of the usage, and says how much.
- Usage is shown as a share, in the ranking, on the Doctor page and in the bar for the last five hours. It weighs every kind of token by the official prices, because a long conversation re-reads far more than it adds. The same sum gives the cost that Claude Code itself notes down.
- A long conversation is only called too long if shortening it at about 200K tokens would have paid off. Shortening has a price too, so doing it early often saves nothing.

### Added
- The doctor notices when a long break made the cache run out, so that the whole conversation had to be saved again.

### Fixed
- Pictures and files that a command made anew no longer count as read again without a change.
- Commands that only start alike no longer count as the same one, and only those that keep failing are mentioned.
- An agent is no longer blamed for reading something long, since that spares its boss from it.

## 0.11.0 (2026-12-25)

### Added
- A hospital, on top of the office. Every project has a bed there, a screen that shows its health, and its own doctor shrimp. Now and then a doctor takes the stairs down to the office and talks with a boss of its project, those with the worst health first. Pick a doctor to read its advice.
- Stairs between the floors. Whoever has not been heard from for a day walks home, also if that happened while the page was closed. Write in its conversation and it walks back up to work.
- Life in the town. Those who have finished get up now and then to walk about, fetch water or chat. At home they also play ball with their little ones. The little ones are only there for fun and stand for nothing. Those at work, and those who need you, stay at their desks, and everyone under the ice stays asleep. Nobody walks about if your system asks for less movement.

### Changed
- The floors no longer change places. Pick one, and those above it turn nearly invisible, so that you look down into it.

## 0.10.0 (2026-12-25)

### Changed
- The homes and the ice are now floors in the same style as the office, stacked below it. Pick a floor and it comes up to the top; the other two look out from under it. The page always opens at the office. You can pick, drag and fire anyone on every floor.

## 0.9.0 (2026-12-25)

### Added
- Homes. A boss without news for a day leaves the office and sleeps at home. After two weeks it sleeps under the ice, in a part that folds away. Write in its conversation and it comes back to work. Pick one to see its project and how long ago it stopped.
- With phone sync on, the titles of up to 40 resting conversations are saved in your artifact's database too, so your phone shows the same town.

### Changed
- When a session was last active now comes from its last message, not from the date of its file. An app update can touch old files, which made old sessions look new.
- Writers are now tintinnids and data analysts are radiolarians. Brine shrimp and coccolithophores moved to the earlier sea life.
- Picking other characters is put away for now. The Characters page shows the food chain and day or night. Anything you picked before still works, and you can still change it. All drawings stay in `index.html`.

## 0.8.0 (2026-12-25)

### Changed
- The dashboard is now called **Krilltown**, and its project on GitHub is `IsMoNgai/krilltown`. Old links lead to the new address. Nothing has to be set up again: the files, the `agent-monitor` entry and your saved choices keep their names.

### Added
- The name and version stand on the sand at the bottom of every page.

## 0.7.0 (2026-12-25)

### Added
- The office grows with your team. It starts with six small offices, and gets more when there are more bosses, up to 20 on a computer and 12 on a phone. The room is drawn smaller so that it still fits, and nobody has to change desks.

### Fixed
- Where people sit close together, picking or dragging gets whoever is nearest to your finger, not a neighbour.

## 0.6.0 (2026-12-25)

### Changed
- The phone has its own layout. The five pages are tabs along the bottom, pictures and cards are smaller, and the first page is about 40% shorter.
- On a phone the whole office fits the screen, with no scrolling sideways. Each of the six offices shows up to two agents there, and counts the rest.

### Fixed
- Opening a link straight to the office no longer jumps past its title.

## 0.5.0 (2026-12-25)

If you made your own artifact, ask Claude to add the tool `save_choices` to it. See [Update to a new version](https://github.com/IsMoNgai/krilltown/blob/main/README.md#update-to-a-new-version).

### Added
- Who you fired, your stars, suggestions, characters, and day or night are now the same on the local page, in the Claude app and, with phone sync, on your phone.
- Changes to different things on two devices are both kept. For the same thing, the newest wins.

### Fixed
- Choosing day or night no longer upsets the agents' characters.

## 0.4.0 (2026-12-25)

### Added
- **Office**: your agents as a cartoon, in a room with six small offices. Bosses sit with their team around them.
- Pick anyone and they wake up and tell you what they are doing. They stay awake for ten minutes.
- Pick someone up and drag them. The shark stops their work, and asks first if it is not finished. The submarine only hides them, and puts them out on the seabed.
- Version numbers, this list, and the news of the latest version on the Help page.

### Changed
- Those who are hidden walk along the seabed, and keep their place when someone joins them.

## 0.3.0 (2026-12-25)

### Added
- **Needs you**, a summary of the period, and alerts on the computer.
- A ranking of the bosses, a report for each one, and your own marks from 1 to 5 stars. Low marks bring more doctors.
- **Start**, which opens a new conversation with the text already typed in. You press send.
- Phone sync, off until you turn it on.
- Real stop, off until you allow it with `--allow-stop on`.
- An example for newcomers, `start.bat`, and the MIT licence.

## 0.2.0 (2026-12-25)

### Added
- A doctor shrimp for each project, in six breeds, and the `/project-doctor` check-up.
- **Fire** and **Hire back**.
- Accept or skip each suggestion.

### Changed
- Pictures in place of much of the text, and a real job for every agent.

## 0.1.0 (2026-12-24)

### Added
- The pixel art ocean, with bosses in suits and the agents they spawn.
- Scheduled tasks, Claude Code sessions in every project, and chats that check in.
- The local page that refreshes every second.
- Cantonese and English, day and night, and a choice of characters.
