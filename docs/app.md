# The app

The app is where you look at an identity's past and decide what waits for you. It runs in a browser, or in a window of its own with `ownpast app`, and is served by the Ownpast server itself, so there is nothing else to run.

The app uses the same API as the agents, with the admin token; there is no separate way in. A few actions, such as the settings and creating identities, need that admin token, so an agent working as an identity cannot do them.

## Pages

| Page | What you find there |
|---|---|
| **Home** | Who the identity is (its core), what happened on its last active days, and what needs you: memories to check (uncertain or stale) and memories getting old |
| **Memory** | Every memory, as a list by layer, as a 3D "brain" of memories and their links, or as rings with the core in the middle. Filter by layer, type and trust; click a memory for its text and connections. Curation starts here |
| **Reports** | Journals, session reports, curation reports and decisions pages, filtered by kind and by identity, and a **Sessions** list with one line per session; see [Reports](reports.md) |
| **Settings** | Identities and the app's language |
| **Bring memory in** | The migration page of one identity, where you choose what to import; see [Migration](migration.md) |
| **About** | What Ownpast is and where it is heading |

The identity switcher changes which identity the pages show. A link that names an identity opens that one. `⌘K` or Ctrl+K opens a palette that searches the memory and the commands. The status bar shows the running version and a check for updates button, which asks PyPI whether a newer release is out and links its changelog; the app can also restart or stop the server.

## Settings

- **Identities:** the list with each identity's folder, memory and report counts; creating a new one; giving one a new token (the old one stops working at once); which identity the app opens with (a fixed one, or the last used); and an optional Claude Code config folder per identity, which the start lines of [curation](curation.md) and [migration](migration.md) use.
- **General:** the app's language, English or Hungarian. Memories, journals and reports stay in the language they were written in.

The settings are kept per Ownpast instance, in its state folder (`ownpast state-dir` prints it).
