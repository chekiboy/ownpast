# Ownpast

[![PyPI downloads](https://img.shields.io/pepy/dt/ownpast?label=PyPI%20downloads)](https://pepy.tech/projects/ownpast)
[![npm downloads](https://img.shields.io/npm/dm/ownpast?label=npm%20downloads)](https://www.npmjs.com/package/ownpast)
[![License: BUSL-1.1](https://img.shields.io/badge/license-BUSL--1.1-blue)](https://github.com/chekiboy/ownpast/blob/main/LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)](https://pypi.org/project/ownpast/)
![Platform: macOS | Linux](https://img.shields.io/badge/platform-macOS%20%7C%20Linux-lightgrey)
[![Ask DeepWiki](https://img.shields.io/badge/Ask-DeepWiki-blue)](https://deepwiki.com/chekiboy/ownpast)

*Not just an agent. An agent with a past.*

Ownpast, formerly Whaat, is an **AI Identity Runtime**: a local-first system that gives AI agents persistent memory and identity continuity across sessions. It keeps an agent's memory, journal, history and session lifecycle on your own machine, so the identity does not start from zero every time a new session begins. Ownpast is for everyone who works with AI agents over time, developers included: anyone who wants more than a transcript or a pile of notes, and an agent whose past can inform its present while its memories stay inspectable, correctable and under their control. It runs on macOS and has been tested on Linux in a container, connects to Claude Code through a plugin and to any MCP (Model Context Protocol) client through its MCP server, and keeps every memory as a plain markdown file in a local Git repository.

For example: on Monday you correct how your agent runs the tests. On Friday, in a new session, the agent recalls that correction as soon as the task touches the tests, and you can open the markdown file where it is kept and see when it was written and changed.

It works just as well as a coding agent's memory. Memory sits in layers: practice that holds everywhere, facts shared by a group of repositories, one repository's own facts and traps, and a personal layer about you. In a session the agent sees one line per memory, and only for the layers that fit the repository it works in, so its context stays small. A trap found once, such as a column rename that skips a table's schema check, comes back when a later task touches that table. A fact nobody has confirmed or used for months is flagged for checking against the code instead of being trusted blindly. We keep the memory of our own development work in it, across eight repositories; how often recalled memories proved right is under [Measured](#measured-not-only-claimed).

The model is the reasoning engine. Ownpast provides the continuity around it: what the identity remembers, what it has experienced, what it has learned, and the context it carries into its next session. The model can change; the identity's stored history and memory can remain.

The agent decides what to remember and writes it; Ownpast saves it, puts the right memory in front of the agent at the right moment, and helps keep it tidy. Everything stays on your machine, in plain files. Ownpast initializes a local Git repository for the memory store by default, and every save or change is recorded as a commit. The memory therefore has a complete, inspectable change history that can be reviewed and rolled back.

![The memory drawn as a brain](https://raw.githubusercontent.com/chekiboy/ownpast/main/docs/screenshots/memory-brain.png)

## Getting started

### Requirements

- macOS, or Linux (tested in a container, not yet on a desktop).
- [uv](https://docs.astral.sh/uv/), which installs the Python (3.11 or newer) the server needs.
- Node.js and [pnpm](https://pnpm.io/), only to run Ownpast from a clone of this repository: the package from PyPI carries the built UI. Node.js 18 or newer alone is enough for `npm install -g ownpast` or `npx ownpast`.
- git.
- [Claude Code](https://docs.claude.com/en/docs/claude-code) 2.1.139 or newer for the plugin, whose hooks need it, or any client that runs MCP servers over stdio for the MCP layer.

### Install

1. Install Ownpast with uv:
   ```
   uv tool install ownpast
   ```
   uv puts the `ownpast` command into its tool folder, `~/.local/bin` by default. If your shell does not find the command, run `uv tool update-shell` and open a new terminal.

   Or install it with npm, which needs Node.js 18 or newer:
   ```
   npm install -g ownpast
   ```
   The `ownpast` command that npm puts on your path installs Ownpast with uv on its first run, into the same tool folder.

   With Node.js you can also skip this step and run each command below as `npx ownpast …`, such as `npx ownpast app`. The first one installs Ownpast with uv, which puts the `ownpast` command into the same tool folder; uv is needed either way.
2. Start the server and open the app:
   ```
   ownpast app
   ```
   The server listens on `127.0.0.1:1111`, and `http://ownpast.localhost:1111/ui/` opens in an app window of Chrome, Chromium, Edge or Brave (the default browser when none is installed). `ownpast ensure` starts the server in the background without a window.
3. Connect Claude Code from your project folder. Pick a name for the identity your agent works as: an identity is one agent's own memory, journal and reports, and one is enough to start.
   ```
   cd /path/to/your/project
   ownpast connect <name>
   ```
   The command starts the server if it is not running, creates the identity if it is new, and prints a line that starts with `connected:`.
4. Start `claude` in that folder. The plugin starts the server when it first needs it.
5. Bring existing memory in, if you have some: open the identity's page from the home page or from Settings › Identities, and start the migration.

To update, run `uv tool upgrade ownpast`, also after an install through npm or `npx`, then restart the server with the ↻ button in the UI, and start the open Claude Code sessions again.

### From a clone of this repository

To run the code you have checked out, build the UI first with `cd ui && pnpm install && pnpm build`. Then run each `ownpast` command through uv: `uv run ownpast …` in the `server` folder, or `uv run --project /path/to/ownpast/server ownpast …` from anywhere else. `connect` then registers the clone's own plugin folder, so the plugin always matches the code you run.

The plugin's skills run as `/ownpast:<name>`: `memory` (save), `memory-recall`, `memory-curation`, `memory-migrate`, `journal`, `decisions`, `session-end` and `skill-proposals`. The agent calls most of them by itself when the work fits.

### What `connect` writes

- **The identity's token** goes into the project's `.claude/settings.local.json` and is never printed. If git does not ignore that file, the command tells you to add it to `.gitignore`.
- **Ownpast's plugin**, which brings the skills and the hooks, goes into your Claude Code `settings.json` as a folder in its `env` value `CLAUDE_CODE_PLUGIN_DIRS`, because Claude Code does not load plugin folders from a project's settings. Claude Code loads it, and with it the hooks, when a session starts. It takes the place of another checkout's Ownpast plugin in that value; other plugins and keys stay. An Ownpast installed with uv registers a copy of its plugin in its state folder; `connect` and every server start keep that copy at the installed version, so an upgrade does not move it.
- **With `--global`** the token goes into your Claude Code `settings.json` instead, so the agent works as this identity in every project.
- **Ownpast's recall rule** goes at the top of the same config's `CLAUDE.md`, between `<memory_handling>` tags, because a plugin cannot bring a `CLAUDE.md` and an agent only recalls on its own when one asks it to. Every project of that config reads it; connecting again replaces only Ownpast's block.
- **A settings file that is not a JSON object**, or a `CLAUDE.md` that cannot be read or written, is left as it is, and nothing is written.

## Quick facts

| | |
|---|---|
| Category | AI Identity Runtime: persistent AI memory and identity continuity for AI agents |
| Version | 0.9.0, early software: the API, the CLI and the file formats may change before 1.0 |
| Platform | macOS; Linux tested in a container, not yet on a desktop; WSL2 not tried yet; native Windows not supported yet |
| Integrations | Claude Code (plugin with skills and hooks); any MCP client that runs servers over stdio |
| Storage | Local and file-based: markdown memories and JSON reports, one Git repository per identity |
| Interfaces | An app (in a browser or its own window), the `ownpast` command line, a JSON API on 127.0.0.1, an MCP server |
| Built with | Python (FastAPI, Typer, the MCP Python SDK, uv); a React UI (Vite, TanStack) |
| License | Business Source License 1.1 (source-available) from 0.2.0; 0.1.0 remains under Apache License 2.0 |

## Identity continuity: why an agent needs a past

A conversation is temporary. An identity should not be.

Ownpast separates the model that performs the reasoning from the persistent context that gives an agent continuity. An identity has its own memory, journal and reports, and can carry that history across sessions. This does not mean that every past detail is loaded all the time: a small core and a map of the memory are put in at session start, and the agent reads the relevant indexes and recalls specific memories when the task calls for them.

The system is built around five connected concerns:

- **Identity — who is this agent?** Its own core, working context, history and private archive.
- **Memory — what does it remember?** Layered knowledge that can be recalled, used, evaluated and maintained.
- **Session lifecycle — what happened?** A repeatable flow from session start through work to session-end reflection and journaling.
- **Curation — how reliable is its memory?** Review and maintenance that can propose corrections, merges, moves and other changes for approval.
- **Self Journey — how does the identity change over time?** Reflecting across sessions on decisions, commitments, recurring patterns and changes in self-understanding. It is in progress: the app draws an identity's private distillate of its transcripts, but the distillate is made outside Ownpast for now.

These concerns are related, but they are not interchangeable. Session end closes and records a working session. Curation maintains memory quality. Self Journey looks across sessions for longer-term development.

## Core capabilities

Each capability has its own page under [`docs/`](https://github.com/chekiboy/ownpast/blob/main/docs/README.md).

- **Memory in layers.** A memory is a short markdown file with a trigger: when to recall it. It lives at the level it is true for: everywhere, a group of repos, one repo, or the personal layer about the user and how you work together, with a small core read at every session start. Ownpast creates a local Git repository for the memory store by default; every save and subsequent change becomes its own commit, preserving the memory's history. [Memory](https://github.com/chekiboy/ownpast/blob/main/docs/memory.md)
- **Recall at the right moment.** Hooks show the agent the core and a map of the memory, remind it to recall the triggers that fit its task, hand it a memory when it opens one, and point direct reads and writes to Ownpast. Each memory outside the personal layer carries a score that fades with age unless the memory is confirmed or proves right in use. [Memory](https://github.com/chekiboy/ownpast/blob/main/docs/memory.md), [Claude Code plugin](https://github.com/chekiboy/ownpast/blob/main/docs/claude-code-plugin.md)
- **Session lifecycle.** At session start, Ownpast provides the compact core and a map of the memory rather than loading the entire archive. The agent then reads the memory index through recall and opens the task-relevant memories. At session end, its skills record what happened and what it learned, evaluate memories used during the session, and write a journal entry and session report. [Journal and session end](https://github.com/chekiboy/ownpast/blob/main/docs/journal.md)
- **Curation.** A mechanical check and a report propose merges, moves, trims and fixes; you decide each one on a page, and the agent applies them as commits you can undo. [Curation](https://github.com/chekiboy/ownpast/blob/main/docs/curation.md)
- **Migration.** Brings existing memory in: a memory store, a personal folder, Claude Code's own auto-memory and a subagent's notes. Each project's notes go to that project's layer, Claude Code's files are converted to Ownpast's form on the way, and the sources are only read. [Migration](https://github.com/chekiboy/ownpast/blob/main/docs/migration.md)
- **Journal and session reports.** At the end of a session the agent writes what happened and what it learned; Ownpast keeps it as JSON in the identity's private folder. [Journal and session end](https://github.com/chekiboy/ownpast/blob/main/docs/journal.md), [Reports](https://github.com/chekiboy/ownpast/blob/main/docs/reports.md)
- **Any MCP client.** `ownpast mcp` serves the same memory, journal and report calls over MCP, so an agent outside Claude Code can work as an identity too. [MCP layer](https://github.com/chekiboy/ownpast/blob/main/docs/mcp.md)
- **Several identities.** Each agent identity has its own folder, git history and token. A token reads and writes only its own identity; the admin token, which the UI uses, sees all of them. [Identities](https://github.com/chekiboy/ownpast/blob/main/docs/identities.md)
- **An app to look at it all.** A home page per identity, the memory as a list, a brain and rings, the reports, the curation and migration pages, and the settings. [The app](https://github.com/chekiboy/ownpast/blob/main/docs/app.md)

Every command is listed on one page: [Command line](https://github.com/chekiboy/ownpast/blob/main/docs/cli.md).

## Under the hood: what makes Ownpast different

Most memory systems focus on retrieval: store information, find relevant notes, and put them into a model's context. But retrieving a memory does not make it true, current, or safe to rely on.

Ownpast treats memory as an **inspectable, versioned and self-correcting knowledge lifecycle**. A memory is more than a piece of text: it has a source, a validity score, an outcome history and a place in an identity's evolving knowledge.

- **Epistemic scoring (`Truthness & Validity`).** Ownpast distinguishes where a memory came from from whether it is still valid. `Truthness` captures its source and subsequent outcomes (`held`, `misled`, `irrelevant`); `Validity` tracks its level, score and age. The validity score decays by 0.2 per 30 days, with confirmation and successful use feeding back into its lifecycle. Personal memories, the core included, are not scored and do not decay.

- **Enforced recall, not passive retrieval (`Recall & Write Guards`).** An agent should not have to remember to remember. Ownpast's Claude Code hooks route memory access through the runtime: a direct read of a memory file is turned into a logged recall with a stated reason, an opened memory is put into the session's context, and writes into other memory folders are pointed back to Ownpast's validated storage. Every hook is listed in [docs/claude-code-plugin.md](https://github.com/chekiboy/ownpast/blob/main/docs/claude-code-plugin.md).

- **Memory carries its own warnings.** Recalled memories include their Truthness and Validity information, including source, score and age. The agent is instructed to treat stale or uncertain information cautiously, regard weakly supported memories as assumptions rather than rules, and never apply historical records as current facts without checking.

- **Evidence-driven, human-controlled curation.** Memory maintenance is not simply an LLM being asked to clean up notes. Ownpast builds structured curation reports with candidate actions, reasons and evidence. Mechanical checks help constrain proposed changes; the user reviews the actions, and accepted changes are applied through Ownpast's versioned storage workflow.

- **Inspectable history, not a black box.** Memories are human-readable files in an identity-specific store. Ownpast records saves and subsequent changes as Git commits, so the evolution of an identity's knowledge can be inspected, reviewed and rolled back.

| Capability | Raw `CLAUDE.md` / Auto-memory | Vector-based RAG memory (retrieval-augmented generation) | **Ownpast** |
| :--- | :--- | :--- | :--- |
| Human-readable memory | Yes | Often indirect | **Yes** |
| Versioned memory history | Manual / external | Implementation-dependent | **Automatic Git commits** |
| Source and confidence awareness | Limited | Implementation-dependent | **Truthness & Validity** |
| Time-based validity and outcome feedback | No built-in lifecycle | Implementation-dependent | **Scored validity with outcome feedback** |
| Guided memory recall | Agent-dependent | Usually retrieval-driven | **Recall hooks and explicit access logging** |
| Session-aware memory lifecycle | Manual / custom | Implementation-dependent | **Session hooks, framing and outcomes** |
| Human-reviewed maintenance | Manual editing | Implementation-dependent | **Structured curation and approval** |

Ownpast does not just give an agent access to its past. It gives that past structure, provenance, feedback and a history that can be inspected and corrected.

## Measured, not only claimed

We measured these on version 0.8.0 on 2026-12-09, on our own working memory, which moved into Ownpast on 2026-11-13. The samples are small: read them as evidence, not as benchmarks.

### Our own memory in daily use

| Measure | Result |
|---|---|
| Memories in the store | 700 |
| Recalls since 2026-11-13 | 4,898 recalls of 535 different memories, in 124 sessions |
| Recalled memories that held (relied on and right) | 88% of 1,512 judgements on 376 memories |
| Irrelevant to the task | 10% |
| Misled | 2% |

The agent itself records at the end of each task whether a recalled memory held, was irrelevant or misled.

### Why a recall misled or was irrelevant (2026-11-13 to 2026-12-09)

| Outcome | Why | Cases |
|---|---|---|
| Misled | a fact that changed after the memory was written | 11 |
| Misled | a claim that was wrong or too loose when it was written | 12 |
| Misled | right content, opened for a case it did not cover | 10 |
| Misled | no fix followed | 3 |
| Irrelevant | opened ahead for a step the task did not reach or need | 123 |
| Irrelevant | the trigger's words matched, the situation was another | 18 |
| Irrelevant | the same memory judged again within one investigation | 4 |
| Irrelevant | no reason logged | 6 |

We read every misled and irrelevant judgement next to the recall that opened it and the change that followed. The reasons are our reading of those, not an automatic count.

### Speed

| Measure | Result | How |
|---|---|---|
| Recall index | about 24 ms | Server side, on our store of 700 memories |
| Memory graph | about 190 ms | Same store: 699 nodes and 1,234 links |
| Report list | about 40 ms | 396 reports |
| One hook call | about 0.045 s | A new process per event, as Claude Code starts it, without uv |

## What it looks like

The home page of an identity: who the agent is, what happened on the last active days, and what waits for you.

![The home page of an identity](https://raw.githubusercontent.com/chekiboy/ownpast/main/docs/screenshots/home.png)

The memory as a list, layer by layer, each memory with its type, its trigger and its score.

![The memory as a list](https://raw.githubusercontent.com/chekiboy/ownpast/main/docs/screenshots/memory-list.png)

The same memory as rings: the core in the middle, the layers around it.

![The memory as rings](https://raw.githubusercontent.com/chekiboy/ownpast/main/docs/screenshots/memory-rings.png)

The settings: the identities, each with its own folder and token, and the app's language.

![The settings page](https://raw.githubusercontent.com/chekiboy/ownpast/main/docs/screenshots/settings.png)

The pictures show generated sample data.

## Status: what works, what is planned

Version 0.9.0: early software. Until 1.0, the API, the CLI and the file formats may change from one version to the next. The app shows the running version in its status bar. What changed in each version is in [`CHANGELOG.md`](https://github.com/chekiboy/ownpast/blob/main/CHANGELOG.md).

- **Works today:** layered memory with recall and scoring, saving through the agent, curation, migration, the journal and session reports, several identities, the Claude Code plugin, the MCP layer and the app.
- **In progress:** Self Journey. An identity can keep a private distillate of its transcripts (its self-image, its relationship with you, its lexicon and its gotchas) in its own folder; the distillate is made outside Ownpast for now. The memory page's Analysis view draws it. The view shows an arc of growth; a heatmap of recurring failures across the batches, with the distillate's verdict on whether each failure really changed or only stopped coming up; the autonomy ladder of what you trusted the agent with and when; the superseded views; and the hub sessions. The brain view draws the distillate faintly, linked to the live memories it names.
- **Platform:** macOS, in daily use. Linux tested in a Debian container: the server, the app window and real Claude Code sessions through the plugin; not yet on a Linux desktop. WSL2 not tried yet. Native Windows is not supported yet.

## Upgrading from Whaat

Ownpast was called Whaat before 0.6, and an install from that time keeps working after the update:

- The `whaat` command still works as a second name for `ownpast`.
- Every `WHAAT_*` setting is still read when its `OWNPAST_*` name is not set, until 1.0. Rename them when it suits you. Renaming `WHAAT_STATE_DIR` to `OWNPAST_STATE_DIR` also moves the app to `ownpast.localhost`, and the panel widths and unsent curation drafts the browser kept stay at `whaat.localhost`.
- An existing state folder named `whaat` (macOS `~/Library/Application Support/whaat`, Linux `~/.local/share/whaat`, also `whaat-<instance>`) stays in use. Only a new install starts in an `ownpast` folder.
- An install that keeps its `whaat` state folder, or names its folder in `WHAAT_STATE_DIR`, also keeps opening at `whaat.localhost`, so the panel widths and unsent curation drafts the browser kept there stay. A new install, or one whose folder is named in `OWNPAST_STATE_DIR`, opens at `ownpast.localhost`.
- A `CLAUDE.md` that still names `whaat:memory-recall` keeps working: at session start the plugin tells the agent the new skill names, and `ownpast connect` rewrites the rule.

A Claude Code session that was running during the update loaded the plugin under its old name: start it again.

After updating Ownpast, restart its server (the ↻ button in the UI) and start the open Claude Code sessions again, or run `/reload-plugins` in them: a server keeps the code it started with, and a session keeps the hooks it loaded at its start.

For a single session without connecting, `claude --plugin-dir <plugin folder>` loads the plugin, with `OWNPAST_TOKEN` set in its environment. The plugin folder is `connector` in the state folder that `ownpast state-dir` prints, once the server has started, or `connectors/claude_code` in a clone.

## Try it next to your current setup

If you already run Claude Code with your own memory skills, hooks or `CLAUDE.md` rules, connect Ownpast to a separate Claude Code config instead of your regular one. Both then work in the same project folder: `claude` starts your usual setup, and the separate config starts an agent that works through Ownpast.

Claude Code takes its settings, skills, agents, hooks and session history from the folder in `CLAUDE_CONFIG_DIR` (`~/.claude` when it is not set). Ownpast does not create that folder for you yet, so you choose what goes into it.

1. Create the folder and copy in what you want to keep from your regular config, for example `skills/` and `agents/`. Leave out your own memory skills and memory hooks: Ownpast's plugin provides recall, saving and the session end.
   ```
   mkdir -p ~/.claude-ownpast
   ```
2. Connect it from your project folder, with `--global`:
   ```
   cd /path/to/your/project
   CLAUDE_CONFIG_DIR=~/.claude-ownpast ownpast connect <name> --global
   ```
   The token and the plugin go into `~/.claude-ownpast/settings.json`, and your regular `settings.json` is not touched. Without `--global` the token would go into the project's `.claude/settings.local.json`, which your regular setup reads too.
3. Start Claude Code with that config, in the same project folder:
   ```
   CLAUDE_CONFIG_DIR=~/.claude-ownpast claude
   ```
   The first start asks you to log in, because the login does not carry over from your regular config. The variable applies to this one start only: plain `claude` still opens your usual setup, and the two can run at the same time.
4. Bring your existing memory in with the migration (step 5 of Getting started). It only reads the sources, so your regular setup keeps working as before.

If your project lives inside your home folder, Claude Code can also load `~/.claude/CLAUDE.md` as a file of a parent folder. To keep its memory rules out of the Ownpast sessions, add the file's full path to `claudeMdExcludes` in `~/.claude-ownpast/settings.json`:
```json
"claudeMdExcludes": ["/Users/<you>/.claude/CLAUDE.md"]
```

## MCP layer

`ownpast mcp` is an MCP server over stdio. It serves the calls the Claude Code skills make, with the same inputs, and nothing more, as the identity whose token it gets. Every tool is listed in [docs/mcp.md](https://github.com/chekiboy/ownpast/blob/main/docs/mcp.md).

1. Create an identity, or use one you have. A new one prints its token once:
   ```
   ownpast identity add <name>
   ```
2. Find the full path of the `ownpast` command: it is the `ownpast` file in the folder that `uv tool dir --bin` prints. From a clone, use `/path/to/ownpast/connectors/claude_code/scripts/ownpast`.
3. Write the server into your client's MCP configuration, as a stdio server with that path and the token:
   ```json
   {
     "mcpServers": {
       "ownpast": {
         "command": "/full/path/to/ownpast",
         "args": ["mcp"],
         "env": { "OWNPAST_TOKEN": "<the identity's token>" }
       }
     }
   }
   ```
   Where the block goes depends on the client:

   | Client | File | How the client reads it |
   |---|---|---|
   | Claude Code | A file of your own, for example `~/ownpast-mcp.json`, holding the block above | Start it with `claude --mcp-config ~/ownpast-mcp.json` |
   | Gemini CLI | `.gemini/settings.json` in the folder you start `gemini` in; put the `mcpServers` key next to the settings already there | Read at start; in a folder Gemini does not trust yet, start it with `gemini --skip-trust`. In a project folder, keep that file out of git: it holds the token |
   | Another client | The file its documentation names for MCP servers | Give it the same `command`, `args` and `env` |

   Make the file readable only by you, for example with `chmod 600 ~/ownpast-mcp.json`: the token writes in the identity's name.
4. Start the client. `ownpast mcp` starts the Ownpast server if it is not running. A server that already runs keeps its version: after updating Ownpast, restart it, or the new calls are refused.

What the agent gets:
- **One identity, chosen by the token.** The admin token names no identity, so the memory and journal calls refuse it.
- **The identity's core at the start.** The server's instructions carry an outline of the personal core and ask the agent to call `identity_load`, which returns the whole core, before its first reply.
- **Its calls logged under the client's session.** When the client passes `CLAUDE_CODE_SESSION_ID` to its MCP servers, as Claude Code does, recall, outcomes and the journal use that session; otherwise each `ownpast mcp` process keeps one of its own.
- **The procedure in words only.** Without the plugin's skills and hooks, nothing enforces recall at the start of a task or the order of a curation run; the instructions and the tool descriptions describe them.

## How it is built

```
UI (browser or app window) ─┐
Claude Code plugin ─────────┤
ownpast CLI ──────────────────┼──> JSON API on 127.0.0.1 ──> services ──> files under git
MCP client ──> ownpast mcp ───┘
```

- **One way in.** The UI, the plugin, the CLI and the MCP layer call the same HTTP API. The UI has no back door of its own.
- **The contract is `openapi.json`.** It is generated from the server's schemas and committed; the UI's typed client is generated from it, so a renamed field breaks the UI build instead of showing wrong data.
- **One process, one port.** The server also serves the built UI under `/ui`. Node is needed only to build it.
- **The agent writes, Ownpast saves.** The plugin's skills tell the agent what to observe and write down; Ownpast checks it, saves it and commits it.
- **Instances.** Several Ownpast instances can run side by side, each with its own port, state folder and token (`OWNPAST_INSTANCE=dev` gives port 1112 and its own data), so a trial never writes into your real data.

## Security and privacy

- **Local only.** The server listens on 127.0.0.1, and every memory, journal and report is a file on your machine. The server calls no outside service on its own and never pushes a Git repository: it asks PyPI for the latest release only when you press check for updates in the status bar. The app also loads its fonts from Google Fonts.
- **One token per identity.** An identity's token reads and writes only that identity's folder. The admin token sees every identity but names none, so it cannot write anyone's memory or journal.
- **Tokens stay out of the memory.** The server checks a SHA-256 digest of each token. Tokens are kept in the state folder, never in an identity's Git repository, and `connect` writes them into settings files without printing them.
- **Private files.** Memory files are readable only by you (folders 700, files 600).
- **The app holds the admin token.** The server puts it into the page it serves, so anyone who can open the app on your machine can act as the admin. For a local app this is accepted.

## Repository layout

- `server/`: the Python API, the CLI and the MCP layer (FastAPI, Typer, the MCP Python SDK, uv). Commands and configuration: [`server/README.md`](https://github.com/chekiboy/ownpast/blob/main/server/README.md).
- `ui/`: the web UI (React, Vite, TanStack), a client of the API. Development: [`ui/README.md`](https://github.com/chekiboy/ownpast/blob/main/ui/README.md).
- `connectors/claude_code/`: the Claude Code plugin, its skills, hooks and the `ownpast` wrapper script.
- `docs/`: one page per module, in plain words: [`docs/README.md`](https://github.com/chekiboy/ownpast/blob/main/docs/README.md).
- `scripts/`: `ownpast-app` opens the app; `macos/build-app` builds a double-clickable `Ownpast.app`.
- `openapi.json`: the API contract.

## Working on Ownpast

Every check runs locally before a push. CI runs only for a release tag: it runs the server's tests and lint, builds the package, installs it on Linux and macOS as a user would, and publishes it to PyPI and npm. The commands are in [`server/README.md`](https://github.com/chekiboy/ownpast/blob/main/server/README.md) and [`ui/README.md`](https://github.com/chekiboy/ownpast/blob/main/ui/README.md).

## Frequently asked questions

### What is an AI Identity Runtime?
A system that keeps the persistent memory, history and context an AI agent needs to stay the same identity across sessions. Ownpast is one: it holds the identity's memory, journal and reports, and puts the relevant part in front of the agent when a session starts and when a task calls for it.

### Is Ownpast an AI model?
No. Ownpast is not a language model and runs no model. It provides the identity, memory and session lifecycle around an AI agent that runs on a model of its own.

### Does it work with different AI models?
Ownpast keeps the identity apart from the model: nothing in it depends on which model the agent runs on. It connects to Claude Code through its plugin and to other agents through its MCP server; which models those clients can use depends on the client.

### Does Ownpast store data in the cloud?
No. Memories, journals and reports stay on your machine, in plain files and local Git repositories, and the server calls no outside service on its own: it asks PyPI for the latest release only when you press check for updates. The app loads its fonts from Google Fonts. See [Security and privacy](#security-and-privacy).

### Does it support MCP?
Yes. `ownpast mcp` is an MCP (Model Context Protocol) server over stdio that offers the memory, journal and report calls as tools. Without the Claude Code plugin's hooks, recall is not enforced; the tool descriptions explain the steps.

### Does it replace Claude Code's own memory?
For the agent that works through Ownpast, yes: a hook declines writes into Claude Code's auto-memory and points the agent to Ownpast, and recall goes through Ownpast. Your `CLAUDE.md` files keep working, and `connect` adds a short recall rule to the config's `CLAUDE.md`. To keep your current setup untouched, see [Try it next to your current setup](#try-it-next-to-your-current-setup).

### Can I bring my existing memory in?
Yes. The migration reads a memory store, a personal memory folder, Claude Code's auto-memory and a subagent's memory, and imports the groups you choose. It never changes the sources. See [Migration](https://github.com/chekiboy/ownpast/blob/main/docs/migration.md).

### Which operating systems are supported?
macOS, which is where it is used every day. Linux has been tested in a Debian container, with the server, the app window and real Claude Code sessions, but not yet on a Linux desktop. WSL2 has groundwork in the code and has not been tried yet. Native Windows is not supported yet. The Claude Code plugin's hooks are POSIX-only: they expect `/`-separated paths.

### What license does Ownpast use?
Version 0.2.0 and later, including 0.9.0, are licensed under the Business Source License 1.1, which makes the code source-available, not open source. Release 0.1.0 remains under the Apache License 2.0. See [License](#license).

## Author

Robert Kovács: [LinkedIn](https://www.linkedin.com/in/robert-kovacs-122512118/), [robert.kovacs.ut@gmail.com](mailto:robert.kovacs.ut@gmail.com).

## License

Ownpast is licensed under the Business Source License 1.1 (BUSL-1.1) with an Additional Use Grant.

- **Personal use:** You may use, modify, and run Ownpast in production for your own personal purposes.
- **Internal business use:** You may use, modify, integrate, and run Ownpast in production within your own company or organization, including in internal applications, tools, and AI agents. This remains permitted even if your organization separately offers products or services to third parties, provided Ownpast supports only internal operations and does not provide functionality to those third parties as part of those offerings.
- **Client development:** Developers, contractors, and service providers may use Ownpast when developing or maintaining systems exclusively for a client's own internal business use. Those systems must not be made available to the client's customers or other third parties as products or services.
- **Third-party products and services:** The Additional Use Grant does not permit production use of Ownpast (or any modified version) as part of a product, application, platform, or service made available to third parties, whether free or paid. This includes SaaS, hosted or managed services, Memory-as-a-Service, Agent-Identity-as-a-Service, and AI-powered services, whether Ownpast is exposed directly or runs in the backend.
- **Commercial licensing:** Production use outside the permitted scope requires a separate commercial license from the Licensor.
- **Change Date:** The Change Date for this version is November 14, 2030, or the fourth anniversary of its first publicly available distribution under BUSL-1.1, whichever comes first. On that date, the Change License is GPL-2.0-or-later. Release 0.1.0 remains under Apache License 2.0.

See [LICENSE](LICENSE) for the complete licensing terms.
