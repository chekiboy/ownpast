# Claude Code plugin

The plugin connects Claude Code to Ownpast. Its skills tell the agent what to observe and write down; its hooks make sure the agent sees its memory at the right moments, without having to remember to look. `ownpast connect` installs it (see [Identities](identities.md)).

In a clone, Claude Code loads the plugin from the clone's `connectors/claude_code`. In an Ownpast installed with uv, it loads a copy in the `connector` folder of the state folder (`ownpast state-dir` prints it): `connect` refreshes that copy, and so does a server start of a new version, so an upgrade does not move it.

The plugin is a thin layer: most skills and hooks call the Ownpast server, which does the actual work. Without a token the hooks stay silent, except `memory-write-guard`, which still declines writes into Claude Code's own memory folders.

## Skills

The agent calls most of them on its own when the work fits. You can also call them yourself as `/ownpast:<name>`.

| Skill | When it runs | What it does |
|---|---|---|
| `memory` | Something should outlast the session; at the end of a task | Saves, updates or deletes a memory; records how recalled memories went |
| `memory-recall` | Before every reply, and before a push, commit or cloud call | Lists the triggers that apply and opens the memories that fit |
| `memory-curation` | You ask to tidy the memory, or a memory proved wrong | Writes a curation report, then applies or reverts the rows you decided |
| `memory-migrate` | A new identity has an older memory on this machine | Brings that memory in, group by group, on your choice |
| `journal` | At session end, or when you ask for a session summary | Writes the journal entry and the session report |
| `decisions` | A run stops for your decisions | Puts the questions on a decisions page, waits until you send your answer and goes on from it |
| `session-end` | You end the session | Runs memory, skill proposals and journal, in that order |
| `skill-proposals` | A procedure was repeated during the work; at session end | Notes candidates, then proposes them as skills and asks |

Details: [Memory](memory.md), [Curation](curation.md), [Migration](migration.md), [Journal and session end](journal.md).

## Hooks

Hooks are small scripts Claude Code runs by itself at fixed moments, such as a session start or a file read. Each runs through the `ownpast-hook` command in exec form (`ownpast-hook <hook>`), so it needs no shell, no uv and no particular name for Python, and the session repo's Python pins do not reach it. In an install, the plugin's copy names the `ownpast-hook` that installed Ownpast put in place, by its full path; in a clone, the clone's `server/.venv`, which the first `ownpast` command or server start through uv creates. `ownpast-hook` runs the hook scripts the package itself carries, not the plugin copy that `connect` replaces while sessions run. Exec-form hooks need Claude Code 2.1.139 or newer. Ownpast's hooks never stop the session: when they decline something, they answer with what to do instead, and a hook that fails, or cannot start at all, lets the session go on.

| Hook | When | What it does |
|---|---|---|
| `session-start` | A session starts | Starts the server if needed; puts in the personal core and a map of the memory folders, and tells the agent to read the memory index through the `memory-recall` skill before its first reply. The core comes in several parts, because Claude Code caps each hook's output. The index is not put in: a long one would need a hook per part, and the skill gives all of it. When a `CLAUDE.md` still names a `whaat:` skill, it tells the agent the skill's `ownpast:` name |
| `session-start` (compact) | Before the context is compacted | Logs the compaction, so the core is put in again after it and the next recall gives the whole index again; prints nothing |
| `subagent-start` | A helper agent starts | Gives it the core files marked for every agent and the memory map, and tells it to read the memory index through the `memory-recall` skill. The index is not put in: a long one filled the hooks and left the core out. When the core files and the map run past the hooks, the last part names an open call for each core file it left out |
| `memory-frame` | After a recall, after an MCP `memory_open`, and on each of your messages | Puts an opened memory into the context, once per agent, so the agent treats it as your rule rather than as tool output; after an MCP open, which already returned the memory, it only names the agent that opened it; reminds the agent to recall before replying |
| `recall-guard` | Before a file read or a shell command | Declines a direct read of a memory file, also through the shell, and names the recall command to use instead |
| `memory-write-guard` | Before a file write or a shell command | Declines writes into Claude Code's own memory folders and says where the memory goes in Ownpast |
| `memory-outcome` | After a file read | Logs a read of a memory, and warns when it is history, uncertain or stale |

## With Claude Code's sandbox on

The skills run the `ownpast` commands through the plugin's `scripts/ownpast`: in a clone it runs the clone's code with `uv run`, and in an install it runs the command `uv tool install` put in place. Every command talks to the Ownpast server on `127.0.0.1` and may start it. Inside Claude Code's sandbox that fails: the server is out of reach, and the state folder and uv's cache cannot be written. Allow the `ownpast` commands, either by letting them run outside the sandbox or by allowing the server's port, the state folder and uv's cache (`uv cache dir`) in the sandbox settings (`/sandbox`). A command that can neither reach nor start the server says so and names the port and the state folder; when uv's cache is not writable, uv itself stops first, with its own error.

The hooks run outside the Bash tool, so the sandbox does not stop them.

## Why a recall rule in `CLAUDE.md` too

A plugin can bring skills and hooks, but not a standing instruction. `ownpast connect` therefore adds a short rule to the config's `CLAUDE.md`: recall before every reply. The hooks remind the agent; the rule makes it a habit.
