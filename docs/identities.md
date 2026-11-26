# Identities

An identity is one agent's own past: its memory, its journal and its reports, kept in a folder of its own. You need this page when you set up a new agent, connect a project to one, or run several agents side by side.

## One folder, one token

Each identity has:
- **a folder**, which is a git repository. Every save in it is a commit, so you can see and undo what changed. Inside it are the memory, the journal, the session reports and a `state/` folder for logs and scores, which git leaves out.
- **a token**, printed once when the identity is created. Whoever holds it reads and writes as that identity, and only that identity.

The app uses a separate **admin token**. It sees every identity, so the app can show them all, but it is nobody: it cannot write anyone's memory or journal.

An identity is not a model. The same identity can run on another model tomorrow and keep its memory.

## Connecting an agent

`ownpast connect <name>`, run in a project folder, makes the Claude Code sessions started there work as `<name>`. `npx ownpast connect <name>` does the same and installs Ownpast with uv first, when it is missing or older than the npm package. The command:
- it creates the identity if it does not exist yet;
- it puts the identity's token into the project's local Claude Code settings, never on screen;
- it adds Ownpast's plugin to your Claude Code settings (in an install, a copy in the state folder; in a clone, the clone's own folder), in place of another Ownpast plugin there;
- it adds Ownpast's recall rule to that config's `CLAUDE.md`, because a plugin cannot bring one;
- it starts the server if it is not running.

If git does not ignore the project's `.claude/settings.local.json`, `connect` tells you to add it to `.gitignore`. If the plugin it registered could not run Ownpast, it says why and how to fix it, and connects anyway.

With `--global`, the token goes into your Claude Code settings instead, and the agent works as this identity in every project.

To try Ownpast beside your usual Claude Code setup, connect a separate Claude Code config folder. The main README shows how, under "Try it next to your current setup".

## Several identities, several instances

You can keep as many identities as you like: one per agent, or one per kind of work. The Settings page lists them with their folders and counts.

Separately, Ownpast itself can run as several **instances**, each with its own port, state folder and admin token. A trial instance (`OWNPAST_INSTANCE=dev`) never writes into your real data unless `OWNPAST_IDENTITIES` points it at those folders, and the command line refuses to talk to an instance other than the one it was pointed at. `ownpast state-dir` prints the state folder of the instance a command is pointed at.

## Commands

| Command | What it does |
|---|---|
| `ownpast connect <name> [--global]` | Connects Claude Code in this folder (or everywhere) as `<name>` |
| `ownpast identity add <name>` | Creates an identity and prints its token once; it takes the admin token from the state folder, so it runs on the machine that keeps the server's state |

In the app: **Settings › Identities** lists the identities, creates new ones, gives one a new token (the old one stops working at once) and sets which one the app opens with. An identity can also get its own Claude Code config folder there, which the start lines of [curation](curation.md) and [migration](migration.md) use.
