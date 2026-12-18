# Memory

The memory module is what the agent remembers between sessions. The agent decides what is worth keeping and writes it; Ownpast checks it, saves it as a commit and puts it back in front of the agent when a task calls for it.

## A memory is a short note with a trigger

Each memory is a small markdown file: a rule or a fact in one to three sentences, why it matters, and how to apply it. Its most important part is the **trigger**, one line that says *when* the memory should be read, not what it says. For example: "Before pushing to the shared remote".

There are three kinds:
- **feedback:** how to work ("run the linter before every commit");
- **project:** a fact about a codebase or a domain ("this service keeps prices in cents");
- **reference:** a recipe or a pointer ("how to reset the local database").

Memories about the user in the personal layer, such as the core's profile, use a fourth kind, **user**.

## Layers: where a memory is true

A memory lives at the level it holds for:

| Layer | Holds | Example |
|---|---|---|
| Global | What is true everywhere | "Ask before deleting a branch" |
| Project | What is true for a group of repos | Shared environments, a team's ticket fields |
| Repo | What is true for one codebase | Its test setup, its traps |
| Personal | The user, the agent itself, and how they work together | "The user wants short answers" |

The personal layer has a **core**: a few files read at the start of every session, so the agent knows who it is and who it works with before its first reply. A core file with `reach: every-agent` in its header also reaches every helper agent a session starts. Keep each core file under about 8,800 characters: Claude Code caps what one start hook may hand over, so a larger file is not handed over at the start; the agent reads it with a separate call and asks you to split it into smaller core files.

Ownpast finds a repo's layer from its git remote: `…/acme/shop.git` becomes `acme/shop`. A repo without a remote is `local/<its folder name>`, and a clone of a local folder takes that folder's remote. A new project or repo needs no setup; its folder appears with its first memory.

Each folder has an index, `MEMORY.md`, with one line per memory: the file name and its trigger. The index is what the agent scans; it opens only the files whose trigger fits.

## Recall: reading the right memory at the right time

Recall happens in two steps:
1. **index:** the agent says what it is doing, and Ownpast lists the triggers of every layer that applies to the current repo. A long index comes in parts, each ending with which part to ask for next. An agent that still holds an index it read in full passes its digest back as `known=` and gets one line when nothing changed, or only the changed lines when a few did. Outside a repo, `repo=<group>/<repo>` names the repo.
2. **open:** for each trigger that fits, the agent opens that memory and says which words of the trigger matched which part of the task.

Every open is logged with its reason, so you can later see which trigger fired for which task. A memory the agent recorded as irrelevant twice or more shows up in [curation](curation.md) as a trigger to rewrite.

A third call, **dump**, reads a whole folder at once. It is meant for tidying or reviewing memory, not for recall, and is logged as such. An open to save, curate or review a memory says so with `purpose=`: it is logged apart from recall, and no outcome can be recorded for it.

## Trust: how far a memory can be relied on

A recalled memory arrives with one line that tells the agent how much to rely on it, followed by a `⚠` line when part of it is weak. Below the memory, its linked memories are listed by their triggers, so the agent can open the ones that fit; a linked memory's trust is shown only when it is weak. The memories the agent opens in one call share one note of about 9,500 characters, so it opens each in its own call; one that does not fit is named at the top of the note.

**Truthness** says what backs the memory, and how it went since its last change:
- its source: `measured`, `user-decision`, or `inference` (the agent's own conclusion);
- how many times it **held** (it was used and proved right), **misled** (it was wrong or out of date) or was **irrelevant** (it opened for a task it did not fit).

**Validity** is a score that fades with age. It starts from the source (1.0 for measured or user-decided, 0.75 for an inference) and loses 0.2 every 30 days. A memory without a source starts from 0.9, or from 0.8 when it is a codebase's fact or recipe (a `project` or `reference` memory in a repo folder), since the code can outdate it; when it holds, Ownpast gives it `source: measured` and today's `confirmed`, unless it misled since its last change. The clock restarts whenever the memory is confirmed or holds in use; a use after more than 30 days of silence winds it back one week only, so a single use after months does not make an old memory certain again. The score gives a level:

| Level | Score | What the agent does |
|---|---|---|
| certain | 0.8 and above | Follows it; where the code, the docs or another memory says otherwise, it names the difference |
| likely | 0.6 to 0.8 | Follows it; where the code, the docs or another memory says otherwise, it names the difference. The home page lists it as getting old |
| uncertain | 0.4 to 0.6 | Where something says otherwise, asks you before acting on it; where nothing does, follows it and names its age. The home page lists it to check |
| stale | below 0.4 | Checks it against the code first, then asks you or follows it as for uncertain; curation asks whether it still holds |

A memory backed only by an inference is treated as a hypothesis and checked first. Whatever the level, a step that is hard to undo waits for a check or a question to you.

A memory that was replaced by a newer one becomes **history**: it stays in the folder so the change can be traced, but the agent never acts on it. Personal memories are not scored.

At the end of a task the agent records, for each memory it recalled, whether it held, misled or was irrelevant. When it cannot tell, it records "unjudged", so a memory it weighed is told apart from one it skipped. Only "held" refreshes a memory's score; reading it alone does not, and "unjudged" changes nothing. An outcome counts only for a memory the session read or recalled, and each session counts once. A memory moved to another layer after it was opened is recorded under its new path.

## Saving

The agent saves a memory when the work taught something that should outlast the session, above all a correction or a decision from the user. Before saving, it looks for an existing memory on the same subject and updates that instead of adding a near-copy.

Ownpast writes the file and its index line together, as one commit. A memory that was simply wrong is fixed or deleted; one that held until the user changed course is replaced by a new one that names it, so the old one becomes history. A memory in the wrong layer is moved, not saved again: the move keeps its age and what its recalls showed, so its trust score goes on where it was.

Two agents cannot overwrite each other's change. Each recalled memory comes with its version, and the agent saves its change based on that version; when the memory changed in between, the save is refused with the current text, and the agent puts its change into that text and saves again.

Direct writes elsewhere are redirected. If the agent tries to write into Claude Code's own memory folders, a hook tells it where the memory belongs in Ownpast.

## Commands

Through the plugin, the agent uses the `/ownpast:memory` and `/ownpast:memory-recall` skills; it rarely needs to be asked. The commands underneath:

| Command | What it does |
|---|---|
| `ownpast memory where [path]` | Shows where the global, project and repo memory of a folder live |
| `ownpast memory index task="…" [part=<n>] [known=<digest>] [path=<dir> \| repo=<key>]` | Lists the triggers that apply to the current repo, in parts |
| `ownpast memory open file=… because="…" [purpose=…]` | Reads one memory and logs why |
| `ownpast memory dump dir=… purpose=… because="…"` | Reads a whole folder, to tidy, review or save |
| `ownpast memory save` | Saves a memory and its index line as one commit; its `reason` goes into the commit message |
| `ownpast memory delete <path> [--reason <why>]` | Removes a wrong memory and its index line |
| `ownpast memory move <paths> --to <layer> [--reason <why>]` | Moves memories into another layer with their index lines, in one commit; each keeps its name, age and recall history |
| `ownpast memory reads` | Lists what this session opened |
| `ownpast memory record <held\|misled\|irrelevant\|unjudged> <paths>` | Records how the recalled memories went |
| `ownpast memory validity refresh` | Scores every memory |
| `ownpast memory validity level <paths>` | The score and level of the named memories |
| `ownpast memory revert <commits>` | Undoes memory commits; a conflict cancels the whole run |

In the app, the **Memory** page shows every memory as a list, as a 3D "brain" of memories and their links, or as rings around the core, with filters by layer, type and trust.
