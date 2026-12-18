# Changelog

What changed in each version of Ownpast (called Whaat before 0.6). The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the versions follow [Semantic Versioning](https://semver.org/spec/v2.0.0.html). Until 1.0, a new minor version (0.2, 0.3) may change the API, the CLI or the file formats.

## 0.9.0 (2026-12-18)

### Added

- **A check for updates button in the status bar.** Pressing it asks PyPI for the latest Ownpast release through a new admin-only `POST /api/v1/health/release`; the button then shows the newer version as a link to the changelog, says the running one is up to date, or says that PyPI did not answer. The server asks PyPI only when the button is pressed: there is no schedule and nothing is asked when the page loads.

### Changed

- **The personal core comes in four start hooks instead of three**, so about 8,800 more characters of core arrive whole at the start of a session.
- **A built-in helper agent without the Skill tool gets no Skill-tool calls at its start.** For the built-in `claude-code-guide` and `statusline-setup` agents, the SubagentStart hook leaves out the index call, the open calls for cut core files and the memory map's call, which they could not make; their core files and memory map arrive as before. Every other agent type gets the same text as before.
- **Where the code, the docs or another memory contradict a recalled memory, the agent names the difference at every trust level.** The recall skill now asks the agent to name the difference for a `certain` memory too, as it already did for a `likely` one, since even a certain memory describes the past.
- **A core load through the MCP `identity_load` tool is logged with its own reason**, apart from the session-start hook's, and still counts as already in the main agent's context.
- **The README's measured figures were taken again on 0.8.0**, with why the recalls that misled or were irrelevant did so; the behaviour test figures are no longer shown.
- Bumped the project version to 0.9.0.

### Fixed

- **A core file too large for one start hook is no longer half delivered.** Claude Code cuts a hook's output past 10,000 characters, yet such a file was logged as loaded, so a later open said it was already in context. Now it is not put in: the last start hook names it, gives the call that reads it, and asks the agent to tell you that the file needs splitting into smaller core files. Keep each core file under about 8,800 characters.
- **The last start hook stays under the cap with its closing lines.** With many core files cut by the hooks, or with files too large for any hook, the last part's open calls and notes could push it past the cap; files that do not fit beside them now move to the cut list.

## 0.8.0 (2026-12-09)

### Added

- **`ownpast --version` (`-v`) prints the version**, and `-h` works wherever `--help` does.

### Changed

- **The plugin's hooks start through `ownpast-hook`, with no uv.** The new command runs a hook from the scripts the package itself carries. In an install, `connect` and a server start write its full path into the plugin's copy, so starting a hook needs neither uv nor the command on the path; in a clone, the hooks run the clone's `server/.venv/bin/ownpast-hook`, which the first `ownpast` command or server start through uv puts in place. A session start that finds the server stopped starts it with the install's own `ownpast`, also without uv; in a clone it still starts it through `uv run`, so the clone's environment follows a pull.
- **The README opens with badges** for downloads, the license, Python, the platforms and DeepWiki.
- **A release also runs the UI's checks:** Biome and vitest run in the release job before the build.
- **The UI's end-to-end tests run only against a test instance.** They stop unless `OWNPAST_INSTANCE` names an instance other than the live one and `OWNPAST_PORT` gives its port, and the instance they start serves a few sample reports, so they no longer read or depend on your own data.
- Bumped the project version to 0.8.0.

### Fixed

- **A hook that fails no longer blocks the session.** A hook started through uv exited 2 when uv failed or the hook's script was missing, for instance while a plugin refresh replaced the copy, and Claude Code takes exit 2 as a block: every tool call, prompt or compaction was refused until it passed. `ownpast-hook` never exits 2, and a hook that cannot start at all is, by Claude Code's hooks documentation, a non-blocking error.
- **A forced recall open is read from its `opened:` line.** `ownpast memory open … force=1` ends that line with `force=1`, and the plugin's hook puts the memory in again from it; before, the hook looked for `force=1` in the command's text, which a call through a variable or a loop does not show, and which a `because` naming it showed by mistake.

## 0.7.0 (2026-12-06)

### Added

- **`unjudged`, an outcome for a recalled memory the agent cannot judge.** `ownpast memory record unjudged <paths>`, and `memory_record` over MCP, record that the agent weighed the memory and could not tell whether it held, misled or was irrelevant. It changes no score and does not show in the memory's held, misled and irrelevant counts. The end of a task now asks for an outcome on every recall, so a memory the agent weighed is told apart from one it skipped.
- **Three MCP tools for the steps that wait for you: `decisions_save`, `decisions_wait` and `memory_migration_wait`.** A client without the Claude Code skills can put a decisions page in front of you and get your answer, and wait while you choose on a migration plan's page. A wait asks for a set time, 50 seconds unless the call says otherwise and 120 at most, then answers that you have not acted yet, and the agent calls it again: how long a client lets one tool call run is up to the client. The tools tell the agent that you may take many minutes, so it is told to keep waiting rather than give up after a few calls. A plan you sent while no wait was asking, or whose send went to a wait the client had given up on, still reaches the next wait. A server that restarts, drops the connection or times out during a wait only delays it; one that stays down until the wait ends is reported as an error.
- **An index that changed since the agent read it answers with only the lines that changed.** An agent that passes `known=` with the digest of an index it read in full gets the lines that came, changed or went, and the new index counts as read only for an agent that read the old one. The whole index comes again, in parts, when its layers differ, when it moved to another repo, when the change does not fit in one part, or when the old index is no longer kept (Ownpast keeps the 20 newest, and none from before 0.7).

### Changed

- **The README and the command-line page name `npm install -g ownpast`** as a way to install: the `ownpast` command npm puts on the path installs Ownpast with uv on its first run, as `npx ownpast` does.
- **The README says where the MCP configuration goes**: how to find the `ownpast` command's path, and which file Claude Code and Gemini CLI read the server from.
- **The README says what of Self Journey works today**, where it called it a concept: an identity's private distillate of its transcripts, drawn by the memory page's Analysis view and faintly in the brain. The distillate is made outside Ownpast for now.
- **The README puts Getting started right after its introduction**, with what `ownpast connect` writes next to the step that runs it, and its pictures show the current app, without the terminal the app no longer has. It says that a release also tests the server and publishes to npm, and that native Windows is not supported yet.
- **`scripts/ownpast-app` starts the app from a clone.** `scripts/whaat-app` still works as a second name until 1.0.
- **The recall skill asks for one index part per call**, since several parts in one call outgrow what a client shows whole, and says to keep the output of `index` and `open` as it comes: the hook counts the parts read from it and puts the memory in from its `opened:` line.
- **A memory's note and an open name its version**, the base of a save that changes it.
- **The memory's scores are worked out again only when the memory changed**, no longer after a journal entry, report or decisions page was committed beside it, and once per note rather than once per memory in it.
- In the API: `POST /api/v1/memory/recall/delivered` is new; a save takes `base`, and a save's and an open's answer carry `version`; a refused save's 409 detail is `{message, version, content}`; and a memory's `outcomes` may now count `unjudged`.
- **A release checks every place that names its version.** `scripts/check-versions` also reads `server/uv.lock`, the README's three version lines and the CHANGELOG's latest heading; the release runs the tests from the lock file, so a stale lock stops it before anything is published; the install test checks the package's links; and the npm package names its homepage.
- Bumped the project version to 0.7.0.

### Fixed

- **A save that names the version it is based on no longer overwrites a change made since.** The save skill now sends that version as `base`; when the memory changed since, the save is refused (409) with the current text and version, and when the memory was deleted or moved, without a version. A save without `base` writes as before. A save reads its new version before another save can run.
- **A memory moved after the agent opened it can be given an outcome.** `ownpast memory reads` lists it under the path it has now, with the path it was opened at, and `ownpast memory record` takes either path. A new memory saved at the old path stays a memory of its own.
- **Over MCP, a helper agent's `memory_open` no longer counts as the main agent's.** Claude Code tells an MCP server nothing about which agent calls it, so such an open was logged as the main agent's, and the main agent's next open of that memory through the skill was told it already held it. The open is now logged under an unknown agent, and the plugin's hook names the agent that made the call.
- **A memory rewritten on the day it was scored shows its new score**: the day's scores are worked out again once the memory's history has moved on.
- **An index line reads its trigger after a dash or a colon alike**, in recall, in the links of an opened memory, in lint and in the scores.
- **An index read outside a repo says that the project and repo layers are left out.**
- **A folder named like a memory file (`….md`)** is refused as a save target, left out of the core and of a migration plan's layer counts, and a memory already in such a folder is still listed and can be deleted.
- **A memory with Windows line endings** is opened and put in with plain ones, and one that is not valid UTF-8 is left out of the note instead of failing the hook.
- **A memory in a folder whose name has a quote or a non-ASCII letter keeps its commit days**, so its score and its outcome counts are worked out like any other's; before, it had no dates.
- **The migration's origins file is written readable only by you**, and memories, journal entries, reports, migration plans, settings and preferences are written through one atomic writer.
- **The npm package carries the README and the LICENSE** also when it is published by hand.

## 0.6.0 (2026-11-29)

### Added

- **Ownpast installs from PyPI with `uv tool install ownpast`.** The package carries the built UI and the Claude Code plugin, so neither Node nor a clone is needed, and `ownpast connect <name>` works as from a clone. An installed Ownpast registers a copy of its plugin in its state folder, which `connect` and every server start keep at the installed version, so a `uv tool upgrade` onto another Python leaves the plugin path in place. `connect` says when the plugin could not run Ownpast, with the fix. A release is a version tag: a workflow builds the package, installs it on Linux and macOS as a user would, and publishes it.
- **`npx ownpast <command>` runs Ownpast from npm.** The npm package installs Ownpast from PyPI with uv when none is installed or the installed one is older than the package, then runs the command with its arguments, output and exit code. It never pins or downgrades, so `uv tool upgrade ownpast` keeps working. uv is still needed; without it, the command prints how to install uv. Tried on macOS and in a Debian container, not on Windows.
- **`ownpast memory move` moves memories into another layer without losing their age.** It moves the files and their index lines in one commit, as a git rename, and each memory keeps its file name, so links to it still resolve. Until now a move was a save at the new path and a delete of the old one, which restarted the memory's validity from that day. The same move is the `memory_move` MCP tool and `POST /api/v1/memory/memories/move`. The target is a layer recall reads: the root, a group, a repo, `personal` or `personal/core`. The move is refused, and nothing moves, when a target file already exists, two memories have the same name, the target is not such a layer, or git refuses the commit.

### Changed

- **A session start no longer puts the memory index into the context.** It puts in the personal core and the memory map, and tells the agent to read the index through the `memory-recall` skill, which gives all of it. Claude Code caps each hook's output, so the index came through seven fixed hooks, one part each: an index of one part answered six refused requests per session, and a longer one went on past the seventh part. A helper agent (SubagentStart) no longer gets the global index either: it gets the core files marked for every agent and the memory map, then the same Skill tool call. A global index longer than the four subagent hooks used to fill them, so the core files and the map never reached the helper agent. When the core files and the map run past those hooks, the last part names an open call for each core file left out. The `known=` rule is unchanged: an agent with no index in its context leaves `known` out.
- **Health names a commit only when the server runs from the top of a git checkout.** A package inside another repository, such as a home folder kept in git, reported that repository's commit; it now reports none.
- **Whaat is now Ownpast.** The command is `ownpast`, the plugin and its skills are `ownpast:*` (`/ownpast:memory-recall`), the settings are `OWNPAST_*`, a new install opens at `ownpast.localhost`, and the Python package and module are `ownpast`. The GitHub repository becomes `chekiboy/ownpast`; GitHub redirects the old address. An existing install keeps working: `whaat` still runs as a second name of the command; every `WHAAT_*` setting is still read when its `OWNPAST_*` name is not set, until 1.0; an existing `whaat` state folder (also `whaat-<instance>`) stays in use, and only a new install starts in an `ownpast` folder; an install that keeps its `whaat` folder, or names its folder in `WHAAT_STATE_DIR`, also keeps opening at `whaat.localhost`, where its browser kept the panel widths and unsent curation drafts; and a `CLAUDE.md` that still names `whaat:memory-recall` keeps working, because the session-start hook tells the agent the new skill names, while `ownpast connect` rewrites the rule. Restart a Claude Code session that was running during the update: it loaded the plugin under its old name.
- **A rename that leaves a memory's text as it was no longer counts as a change.** Its held, misled and irrelevant counts since its last change stay as they were, so moving a memory that misled does not clear that.
- **A release runs the server's tests before it publishes.** The release job runs the test suite, `ruff check` and `ruff format --check`, so a tag with a red suite stops before anything is published.
- **Agent-facing recall texts name the Skill tool call.** The recall rule that `ownpast connect` writes into `CLAUDE.md`, the note on each message, the memory map's line for another repo, the line after the map at session start and after a helper agent's start text, and the session-start line that names the core files left out, one call per file, now say to call the Skill tool with `ownpast:memory-recall` and its args. The bare `memory-recall index` and the full `ownpast memory open` commands they wrote before read like shell commands: agents skipped the skill, or opened several core files in one call and got only one of them. Running `ownpast connect` again replaces an earlier rule. In the API, `cli` of `POST /api/v1/memory/recall/start` is now optional and ignored.
- **Over MCP, the index's "Not complete yet" line names the `memory_index` call** for the parts still to read, as the other index footers do.
- **The memory write guard names the save as a Skill tool call.** When it declines a memory file written by hand, it tells the agent to call the Skill tool with `ownpast:memory`, and no longer asks it to write the index line by hand.
- The decisions skill tells the agent to keep the `report_id` that `ownpast decisions save` prints, which its wait step needs.
- The README says that the Claude Code plugin's hooks are POSIX-only: they expect `/`-separated paths.
- Bumped the project version to 0.6.0.

### Removed

- **Configuration: shared reports, live identities and the browser come only from `OWNPAST_SHARED_REPORTS`, `OWNPAST_LIVE_IDENTITIES` and `OWNPAST_BROWSER`.** The server no longer reads the older setting names of one private setup in their place. An install that set those names sets the `OWNPAST_*` ones instead.

### Fixed

- **The MCP server reports the package's version in `initialize`**, where its server info left the version empty.
- **Bold text that contains inline code or a lone backtick renders as bold** on the decisions and curation pages, where it was shown between literal `**`.
- **The default core files link to each other by their file names.** The four core files Ownpast ships are named by their file names, and a core file brought in by a migration is linked by its file name, so recall resolves the Related links between them instead of answering `no memory of that name`. Links that 0.5 already wrote into a core stay as they are.
- **Curation reports no longer show a false "private by location" warning.** An identity's curation folder is marked private when the identity is made, and an existing identity's with its next curation report.
- **The admin token is readable only by its owner from its first byte**, where it was readable under the umask for a moment after it was written.
- **`ownpast journal discarded` and `ownpast memory where` print one line when the server refuses**, instead of a Python traceback.
- **A refused migration-plan decision is no longer kept in the plan.** The choice is saved only once its sources and groups are valid.
- **A distillate whose phases name no user or carry other keys loads** instead of answering 500. In the API, a phase's `user` may now be `null`.
- **`ownpast memory validity level` scores a memory saved earlier the same day**, where it answered `not a memory in the store` until the next day.
- **`ownpast memory reads` and the outcome check take a full session id**, as well as its first 8 characters, which is how the logs name a session.
- **The macOS app shows the package's version**, where it always said 0.1.0, and its build no longer leaves a temporary icon folder behind.
- **Curation Send, Revert and Done send once.** The confirm button is disabled from its first click until the answer, where a double click sent the decisions twice. Closing and reopening the dialog while a send is on its way keeps the button disabled.
- **The Home check tile opens both the uncertain and the stale memories it counts**, where the list showed only the uncertain ones, and the module bar marks each level the list is filtered by; a click on a marked level takes it out of the filter.
- **The report page shows the report's title as its heading.**
- **A memory moved to the root shows the root as its destination** in the curation diagram, where it showed an unknown one.
- **A drawing's fetch error clears when a later fetch succeeds.**
- **The Sessions page says it is loading while its list loads**, where it said that no session matches.
- **A distillate phase without a user line no longer draws an empty user label.**
- **The analysis page names no date for a distillate without dates**, where it read "As of .", and its footer names the identity's distillate as its only source.

## 0.5.0 (2026-11-25)

### Added

- **`whaat state-dir`** prints the instance's state folder, where the admin token is, so a tool outside the server need not know the rule.
- **`whaat open` and `whaat app` print the address** when no browser can be started, so it can be opened by hand.
- **Each memory commit can say why.** A save takes a one-line `reason` (in the JSON, or `reason` in the MCP tool), and a delete takes `--reason`; it is appended to the commit message as `memory: update <path> — <reason>`, so the history shows why a memory changed. The memory, curation and migration skills give one with every change.
- **Linux, and WSL2 on Windows (WSL2 not tried yet).** Whaat reads which system it runs on in one place (`platform/system.py`) and acts on it: the state folder is the XDG data folder on Linux and WSL (`$XDG_DATA_HOME/whaat`, else `~/.local/share/whaat`), links open with `xdg-open`, or in the Windows browser through `wslview` on WSL, and `MEMORY_REPO_ROOTS` is split with the system's path separator. `WHAAT_STATE_DIR` still wins. Tested in a Debian container with no Mac files in it, where these worked: the server's tests, a server start, `whaat connect`, the app in its own window on a virtual screen, links through `xdg-open`, and four real Claude Code sessions that saved and recalled memories and recorded whether they held, through the plugin's hooks. Not tried on a Linux desktop or on WSL2. A new state folder is created private (mode 700); an existing one keeps its mode. macOS installs keep their state folder.
- **Native Windows groundwork, not tried on Windows yet.** The PowerShell start line stops when its folder is missing and puts `CLAUDE_CONFIG_DIR` back when claude ends (run in real PowerShell); the plugin's hooks run through uv in exec form, so they need neither a shell nor a `python3` name; the hook starts the server through uv rather than the bash launcher; token files are written without `os.fchmod`, which Windows lacks before Python 3.13; processes are detached with Windows' creation flags; the server's port is held with `SO_EXCLUSIVEADDRUSE`; a `C:\` origin counts as a local folder. The skills still call the bash launcher, so on Windows they need Git for Windows, which Claude Code's Bash tool needs too.
- **A `whaat` command that can neither reach nor start the server** (inside Claude Code's sandbox, for example) says so and names the port and the state folder to allow, instead of a traceback; a start that times out names them too.
- **The plugin's hooks need Claude Code 2.1.139 or newer**, which runs exec-form hooks.

### Removed

- **The experimental terminal**, with everything that existed only for it: the Terminal page and its menu item, tmux sessions, opening a session in Terminal or iTerm2, the machine's terminal themes, the saved project folders, and the terminal part of Settings (start command, where sessions open, colour theme). The server no longer needs tmux, and the UI no longer ships xterm. Curation and migration start from a line you paste into a terminal of your own (below).
- **API.** The `/api/v1/terminal/*` routes, and the `terminal` part of the preferences; an older preferences file loses it on its next save.
- **Configuration.** `WHAAT_TERMINAL_COMMAND` and `WHAAT_TERMINAL_CWD`.
- **Left behind by an earlier version.** Its terminal sessions keep running on their own tmux server until you stop them with `tmux -L whaat-<instance> kill-server` (`whaat-live` for the default instance), and `<state dir>/terminal/` can be deleted.

### Changed

- **Validity: a use after a long silence earns a week.** A `held` outcome still restarts a memory's clock when the memory was confirmed, added or held within the last 30 days; after a longer silence it winds the clock back one week only, so one use after months no longer makes an old memory certain again.
- **Validity: an unset source weighs 0.8 for a codebase's fact or recipe** (a `project` or `reference` memory in a repo folder), which the code can outdate; other memories without a source keep 0.9. When such a memory holds, whaat gives it `source: measured` and today's `confirmed` in a commit of its own, since a use that held has checked it against the code; one that misled since its last change is left for a fix. Expect some memories to drop a level on the first refresh after the upgrade.
- **An outcome needs a read.** `whaat memory record` skips a memory the session neither read nor recalled (an open to save, curate or review does not count, nor a Read after one), counts each session once per outcome, and rescores after any outcome, not only `held`.
- **Curation and migration no longer run in the app's terminal.** **Start curation** and the migration's start button show a line to paste into a terminal of your own; it starts the agent as the identity, in PowerShell syntax on Windows. The session then waits for the page of its own report or plan in the background (`whaat wait curation --report <id>`, `whaat wait migration --plan <id>`), and each click on that page reaches it through whaat instead of being typed into a tmux session. A call waits on disk until the session takes it, so a server restart in between loses nothing; one no session took within 10 minutes is dropped, never run later. When no session waits for that report or plan, the page shows the call to paste, as before.
- **The migration's folder picker is gone** with the terminal. The line starts in the identity's Claude Code config folder, as the picker did by default; change the folder in the line before pasting it to start elsewhere.
- **API.** `POST /api/v1/curation/start` and `POST /api/v1/memory/migration/start` return the line to paste (`command`) and whether a session already waits (`waiting`) instead of a terminal session. The curation and migration answers say `handed` instead of `typed` and no longer name a session. `POST /api/v1/curation/done` takes the `report_id` instead of the identity. New: `POST /api/v1/handoff/next` (`kind` and `work`, the report or plan id), which the waiting session asks with the identity's token. Removed: `GET /api/v1/curation/run-state`.
- The migrate skill no longer ends its turns with `[whaat] waiting for your answer` or `[whaat] done`: the page no longer follows the session's screen.
- The README's opening says why Whaat suits a coding agent's memory.
- Bumped the project version to 0.5.0.

### Fixed

- **Saving works on a machine with no git user.** When git cannot work out an author (no `user.name` or `user.email` on a fresh machine, in a container or in CI), whaat fills in only the missing part with `whaat` / `whaat@localhost` instead of failing, so a new identity and its memory are versioned from the first save. Where git can work out an author itself, nothing changes.

## 0.4.0 (2026-11-20)

### Added

- **Decisions pages.** A session that stops for your decisions puts its questions on a page in the app: each question with what it takes to decide it, its options and the one recommended. You pick an option or put the question to discussion, add a note, and send the answer once. The session waits in the background, reads your answer and goes on from it. The new `decisions` skill drives this through `whaat decisions save` and `whaat decisions wait`. The pages stay in the identity's private folder and are never shared. They are not offered over MCP, because their answer reaches a session through the waiting command.
- **Sessions page.** The Reports module lists every session that left a document, one line each, with its reports, journal and decisions pages, and marks the decisions pages that still wait for you. A line opens the session's report, else the decisions page that waits, else its newest document.
- **Your answers in the session report.** A session report links the session's decisions pages, and the journal skill records each answered question as one of your decisions, with your note as the reason.
- **API.** `POST /api/v1/journal/decisions` saves a decisions page, `POST /api/v1/journal/decisions/collect` returns its answer once you sent it, and `POST /api/v1/reports/{id}/answer` records your answer. A report's state can be `waiting`.
- **Documentation.** The README's measurements show how the agent treats a likely and an uncertain memory that the code contradicts.

### Changed

- **Validity fades four times faster.** A memory's score now loses 0.2 per 30 days instead of per 120 days since its latest anchor (`confirmed`, the last `held` outcome, the first commit). A memory nobody confirms or uses successfully reaches `stale` within two to three months instead of about a year; a confirmation or a successful use restarts the clock as before.
- **One memory per open call.** Memories opened in one call share one note of about 9,500 characters, so the recall skill opens each in its own call, and a note names a memory it left out at its top. A memory's trust fits on its first line, and its linked memories show their trust only when it is weak.
- Bumped the project version to 0.4.0.

### Fixed

- **recall-guard** declines a shell read of a memory file also when the path is built with shell variables, `cd`, globs or nested commands.
- **Saving or deleting `personal:x.md`**, the path recall names a personal memory by, now works in the personal folder.

## 0.3.1 (2026-11-17)

### Added

- **Paged recall index.** `memory index` (and `memory_index` over MCP) returns the index in parts, each under a client's output limit, with a digest of the whole index. Passing the digest back as `known=` answers an unchanged index in one line. The last part names the parts this session has not read yet, and an agent that has not read every part itself is asked to read it again.
- **Session start and compaction.** The SessionStart hook puts in the whole personal core and the index parts; a new PreCompact hook logs a compaction, so both are put in again after it.
- **Recall rule in `CLAUDE.md`.** `whaat connect` puts Whaat's recall rule at the top of the config's `CLAUDE.md`, between `<memory_handling>` tags; connecting again replaces only that block.
- **An opened memory ends with its own trust and its links:** the index lines and trust of the memories it links to, not their text.
- **Documentation.** `docs/` explains each module on its own page. The README opens with what Whaat is, then quick facts, security and privacy, our own measurements and an FAQ.
- **API.** `POST /api/v1/memory/recall/index` takes `known` and `part`, and answers with `digest`, `part`, `parts`, `missing`, `text` and `footer`.

### Changed

- **The recall skill says per trust level what to do:** follow a `certain` memory; follow a `likely` one and name where the code, the docs or another memory says otherwise; ask the user about an `uncertain` one that something contradicts; check a `stale` one against the code first; treat an inferred one as a hypothesis.
- **Recall before every reply.** The reminder asks for a recall on every user message, not only on a message that starts a task.
- **The journal, curation and migrate skills** name every branch of a conditional step.
- Bumped the project version to 0.3.1.

## 0.3.0 (2026-11-16)

### Added

- **MCP layer.** `whaat mcp` serves the calls the Claude Code skills make over MCP (stdio), as the identity whose token it gets in `WHAAT_TOKEN`. Its instructions carry an outline of the identity's personal core, and `identity_load` returns the whole core.
- **API.** `POST /api/v1/reports/{id}/open` opens a report in the UI. `GET /api/v1/memory/where` takes `key=<project>/<repo>` and names that project's and repo's folders. `recall/frame` takes `uncapped`, `recall/start` takes `outline`, and the two curation briefs take `dump` (`cli` or `mcp`).

### Changed

- **Saving a memory** returns what memory-lint finds in the saved file among its warnings; the save itself still goes through.
- **The outcome and read logs** record the time of each line, not only the day.
- **`memory record`** says that personal memories are not scored when it skips one.
- **The memory skill** asks to set `confirmed` after fixing what a memory says, since an edit alone does not reset its age.
- Bumped the project version to 0.3.0.

### Fixed

- An outcome recorded on the same day as a memory's last change, after it, now counts in "since its last change" and in memory-lint's misled and noisy lists.
- An Applied cell can no longer be written on a curation row the user did not decide as apply.

## 0.2.0 (2026-11-14)

### Changed

- **License.** This version is licensed under Business Source License 1.1 (BUSL-1.1), with no Additional Use Grant, a Change Date of 2030-11-14, and GPL-2.0-or-later as the Change License. Version 0.1.0 remains under Apache License 2.0.
- Bumped the project version to 0.2.0.

## 0.1.0 (2026-11-10)

The first version. It runs on macOS and connects to Claude Code.

### Added

- **Memory in layers.** Memories are markdown files with a trigger, kept at the level they are true for: everywhere, a group of repos, one repo, or the personal layer with its core. Each save and delete is a git commit.
- **Recall.** Hooks show the agent the core and the triggers that fit the repo it works in, and hand it a memory when it opens one. Each memory has a score that fades with age unless the memory is confirmed or proves right in use.
- **Curation.** A check and a report propose merges, moves, trims and fixes; you decide each on a page, and the agent applies them as commits you can undo.
- **Migration.** Brings in an existing memory store, a personal folder, Claude Code's auto-memory and a subagent's notes, and converts Claude Code's files to whaat's form. The sources are only read.
- **Journal and session reports.** The agent writes them at the end of a session; whaat keeps them in the identity's private folder.
- **Identities.** Each has its own folder, git history and token; the admin token, which the UI uses, sees all of them.
- **The app.** A home page per identity, the memory as a list, a brain and rings, the reports, the curation and migration pages and the settings, in English and Hungarian. The terminal that runs agent sessions in tmux is an experiment.
- **The Claude Code plugin.** Seven skills (`memory`, `memory-recall`, `memory-curation`, `memory-migrate`, `journal`, `session-end`, `skill-proposals`) and the hooks behind recall.
- **The CLI.** `whaat app`, `whaat ensure` and `whaat serve` run the server; `whaat connect <name>` connects Claude Code in a folder as an identity; the memory, journal and identity commands do what the skills call.
- **Instances.** Several whaat instances can run side by side, each with its own port, state folder and token.
