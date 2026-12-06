# MCP layer

Use the MCP layer when your agent is not Claude Code, or when you want Ownpast as tools rather than skills. It lets that agent work as an Ownpast identity. `ownpast mcp` is an MCP server that offers the same memory, journal and report calls the Claude Code skills make, so any client that runs MCP servers over stdio gets the same memory. A call that waits for you, such as a decisions page's answer or a migration plan's send, waits a set time and is called again until you act.

## How it works

- **One identity per server.** The server works as the identity whose token it gets in `OWNPAST_TOKEN`. The admin token is refused for memory and journal calls, because it is nobody.
- **The core comes first.** When the client connects, Ownpast's instructions carry an outline of the identity's core and ask the agent to call `identity_load` before its first reply. That call returns the whole core.
- **Calls are logged under the client's session** when the client names one (Claude Code does); otherwise each `ownpast mcp` process keeps a session of its own.
- **A client does not say which of its agents calls.** An open over MCP is therefore logged under an unknown agent, so it never counts as already read by your main agent. With the Claude Code plugin installed as well, its hook names the agent after each open.
- **The procedure is in words only.** Without the plugin's hooks, nothing forces the agent to recall before a task or to run curation in order. The instructions and the tool descriptions explain the steps, and the agent has to follow them.

`ownpast mcp` starts the Ownpast server if it is not running. A server that already runs keeps its version: after updating Ownpast, restart the server, or the new calls are refused. Setup is in the main README, under "MCP layer".

## Tools

Tools marked **only on request** change or remove memory in commits; the instructions tell the agent to use them only when you asked for it.

**Identity and recall**

| Tool | What it does |
|---|---|
| `identity_load` | Returns the identity's personal core in full; called before the first reply and after the context was compacted |
| `memory_index` | Lists the triggers that apply to the current repo and the personal layer, in parts; with `known`, the digest of an index already read in full, an unchanged index answers in one line |
| `memory_open` | Reads one memory with its trust lines, and logs why it was opened |
| `memory_dump` | Reads a whole folder, to tidy, review or save; not a recall |
| `memory_where` | Says where the memory lives on disk; lists no memories |

**Saving and outcomes**

| Tool | What it does |
|---|---|
| `memory_save` | Saves a memory and its index line as one commit, with its `reason` in the commit message |
| `memory_delete` | Removes a wrong memory and its index line (only on request), with its `reason` in the commit message |
| `memory_move` | Moves memories into another layer with their index lines, in one commit (only on request); each keeps its name, age and recall history |
| `memory_reads` | Lists what a session opened |
| `memory_record` | Records whether recalled memories held, misled or were irrelevant, or could not be judged |

**Curation**

| Tool | What it does |
|---|---|
| `memory_lint` | The mechanical check; reads only |
| `memory_curation_brief` | The judging instructions for one folder |
| `memory_curation_refute_brief` | The second-opinion instructions for that folder's proposals |
| `memory_fidelity` | Sentence-by-sentence check after a merge, split or trim |
| `journal_save_curation` | Saves the curation report |
| `journal_save_applied` | Writes the commits into the applied rows |
| `journal_discarded` | Lists proposals the user rejected earlier |
| `memory_revert` | Undoes memory commits (only on request) |

**Migration**

| Tool | What it does |
|---|---|
| `memory_migration_plan` | Keeps the found sources as a plan for the user to choose from |
| `memory_migration_wait` | Waits up to a set time for the user to send the plan from its page; the agent calls it again until they do |
| `memory_import` | Imports the chosen groups, one commit each (only on request) |
| `memory_move_personal` | Moves personal memory at the memory root into the personal layer (only on request) |

**Journal and reports**

| Tool | What it does |
|---|---|
| `journal_save` | Saves a journal entry |
| `journal_save_report` | Saves a session report |
| `report_open` | Opens a report in the app on this machine and returns its address |
| `decisions_save` | Saves a page of decisions for the user to answer |
| `decisions_wait` | Waits up to a set time for the user's answer on a decisions page; the agent calls it again until they answer |

What each step means is on the module pages: [Memory](memory.md), [Curation](curation.md), [Migration](migration.md), [Journal](journal.md).
