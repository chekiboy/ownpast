# Command line

`ownpast` is one command with subcommands. Every command that talks to the server starts it first if it is not running, so you rarely start it by hand. Commands that read or write an identity's memory or journal need that identity's token in `OWNPAST_TOKEN`; without it they stop before sending anything.

Installed with `uv tool install ownpast`, it is the `ownpast` command. `npm install -g ownpast` puts an `ownpast` command from npm on your path, and `npx ownpast <command>` runs it from npm without `npm install -g`: both install Ownpast with uv the same way when it is missing or older than the npm package, then run the command. From a clone, run it in the server folder with `uv run ownpast …`, from anywhere with `uv run --project <ownpast>/server ownpast …`, or through the plugin's wrapper script `connectors/claude_code/scripts/ownpast`. `ownpast --help` (or `-h`) and `ownpast <command> --help` show the same list with every option; `ownpast --version` (or `-v`) prints the version.

`whaat`, the command's name before 0.6, still works as a second name, and every `WHAAT_*` setting (such as `WHAAT_TOKEN`) is still read when its `OWNPAST_*` name is not set, until 1.0.

## Running Ownpast

| Command | What it does |
|---|---|
| `ownpast serve` | Runs the server in the foreground |
| `ownpast ensure` | Starts the server in the background, unless it already runs |
| `ownpast app` | Opens the app in its own window, without tabs or an address bar (Chrome, Chromium, Edge or Brave; else the default browser), and prints its address |
| `ownpast open <report id>` | Opens a report in the app and prints its address |
| `ownpast show <report id>` | Prints a report as JSON |
| `ownpast openapi` | Prints the API contract |
| `ownpast state-dir` | Prints this instance's state folder, where its admin token, the identities' tokens and, in an install, the plugin are |

## Identities and connecting

| Command | What it does |
|---|---|
| `ownpast connect <name> [--global]` | Connects Claude Code in this folder (or everywhere) as `<name>`; creates the identity if needed |
| `ownpast identity add <name>` | Creates an identity and prints its token once |
| `ownpast mcp` | Serves the identity's memory and journal to an MCP client |

More: [Identities](identities.md), [MCP layer](mcp.md).

## Memory

| Command | What it does |
|---|---|
| `ownpast memory where [path]` | Where the memory of a folder lives; `--path store\|state\|personal` prints one location |
| `ownpast memory index task="…" [part=<n>] [known=<digest>] [path=<dir> \| repo=<key>]` | The triggers that apply to the current repo, in parts |
| `ownpast memory open file=… because="…" [purpose=…]` | Reads one memory and logs why |
| `ownpast memory dump dir=… purpose=… because="…"` | Reads a whole folder, to tidy, review or save |
| `ownpast memory save` | Saves a memory (JSON on stdin) and commits it, with the JSON's `reason` in the commit message |
| `ownpast memory delete <path> [--reason <why>]` | Removes a wrong memory and its index line |
| `ownpast memory move <paths> --to <layer> [--reason <why>]` | Moves memories into another layer with their index lines, in one commit; each keeps its name, age and recall history |
| `ownpast memory reads` | What this session opened |
| `ownpast memory record <outcome> <paths>` | Records whether recalled memories held, misled or were irrelevant, or could not be judged |
| `ownpast memory validity refresh` | Scores every memory |
| `ownpast memory validity level <paths>` | The score and level of the named memories |
| `ownpast memory revert <commits>` | Undoes memory commits |

More: [Memory](memory.md).

## Curation

| Command | What it does |
|---|---|
| `ownpast memory lint` | The mechanical check; reads only |
| `ownpast memory curation-brief dir=<dir>` | The judging instructions for one folder |
| `ownpast memory curation-refute-brief dir=<dir>` | The second-opinion instructions for a folder's proposals |
| `ownpast memory fidelity file=… new=…` | Sentence-by-sentence check after a merge, split or trim |
| `ownpast journal save-curation` | Saves a curation report |
| `ownpast journal save-applied` | Writes the commits into the applied rows |
| `ownpast journal discarded` | Proposals you rejected earlier |
| `ownpast wait curation --report <id>` / `ownpast wait migration --plan <id>` | Waits until you act on that report's or plan's page, then prints the call Ownpast composed from it |

More: [Curation](curation.md).

## Decisions pages

| Command | What it does |
|---|---|
| `ownpast decisions save` | Saves a decisions page read from stdin and prints its address |
| `ownpast decisions wait` | Waits until you answer a decisions page, then prints your answer, one line per question |

More: [Reports](reports.md).

## Migration

| Command | What it does |
|---|---|
| `ownpast memory migration-groups` | What the sources would bring in; reads only |
| `ownpast memory migration-plan` | Keeps the sources as a plan to choose from on the page |
| `ownpast memory import plan=<id>` | Imports the chosen groups |
| `ownpast memory move-personal` | Moves personal memory at the root into the personal layer |

More: [Migration](migration.md).

## Journal

| Command | What it does |
|---|---|
| `ownpast journal save` | Saves a journal entry (JSON on stdin) |
| `ownpast journal save-report` | Saves a session report, replacing that session's earlier one |

More: [Journal and session end](journal.md).
