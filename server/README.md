# Ownpast server

The Python JSON API and CLI. Use this page to run the server, work on it, and look up its settings.

## Commands

```
uv sync
uv run ownpast serve      # run in the foreground
uv run ownpast ensure     # start in the background unless it already runs
uv run ownpast app        # start if needed and open the UI in an app window
uv run ownpast connect <name>  # connect Claude Code in this folder as <name> (--global: every project)
uv run ownpast mcp        # serve the skills' calls over MCP (stdio), as OWNPAST_TOKEN's identity
uv run ownpast openapi    # print the API contract
uv run ownpast --help     # every command: identity, memory, journal, …
```

## Checks before a push

```
uv run ruff format && uv run ruff check
uv run mypy src
uv run pytest
uv run ownpast openapi > ../openapi.json   # then `pnpm api` in ui/ when it changed
```

A route's docstring is part of the contract, so a changed docstring also means a new `openapi.json` and a new UI client.

## Releasing

A release is a `v<version>` tag; `.github/workflows/release.yml` builds the package, runs the install test on Linux and macOS, and publishes it to TestPyPI, then to PyPI, then the npm package in `npm/`, which installs that version from PyPI. The scripts below run from the repository root.

1. Put the new version into `pyproject.toml` (then `uv lock`), `connectors/claude_code/.claude-plugin/plugin.json`, `npm/package.json`, the LICENSE's Licensed Work, `openapi.json` (the checks in step 2 write it) and the README, and write its CHANGELOG section. `scripts/check-versions v<version>` says whether all of these but `openapi.json` agree, and checks `uv.lock` and the CHANGELOG's latest heading too; the workflow runs it on the tag, and its `uv run --locked` stops on a lock that `uv lock` did not update.
2. Run the checks before a push above, which the workflow does not run. Then build the package and install it as a user would: `scripts/build-dist`, then `scripts/install-test server/dist/ownpast-<version>-py3-none-any.whl`. A plain `uv build` leaves out the UI and the plugin.
3. Push the tag.

The workflow needs the GitHub environments `testpypi`, `pypi` and `npm`, with a required reviewer on `pypi`, and on test.pypi.org and pypi.org a trusted publisher for this repository's `release.yml` with that environment. After the tag, TestPyPI publishes first, then the PyPI job waits until the reviewer approves it, and the npm job publishes after it. An index refuses a version it already has, so pushing the same tag again stops at TestPyPI; rerunning only a run's failed jobs works.

npm takes a trusted publisher only for a package that already exists. Until the first version is on npm, the npm job skips with a notice, and that version is published by hand once PyPI has it. Packing copies the repository's README and LICENSE into `npm/` (the `prepack` script in `npm/package.json`), so a publish by hand carries them as the npm job's does, unless npm runs with scripts ignored (`ignore-scripts`):

```
git checkout v<version>
cd npm
npm login
npm publish --access public
```

From the next version on, the npm job publishes, through a trusted publisher you add shortly before pushing that version's tag: a new trusted publisher that has not published within 2 days expires. Add it on npmjs.com under the package's Settings › Trusted publishing: GitHub Actions with this repository, the workflow `release.yml` and the environment `npm`, with `npm publish` allowed. The npm job waits behind the PyPI approval, so the trusted publisher may expire before it runs; npm's documentation then says to "delete the expired configuration, create a new one, and complete the first publish within 2 days": do that, and rerun the run's failed npm job.

## Access

Every API call except health needs `Authorization: Bearer <token>`.

- **The admin token** is the `token` file in the state folder. It sees every identity, adds identities (`ownpast identity add <name>`, or `ownpast connect <name>`) and is the token the UI uses. It names no identity, so it cannot write anyone's journal or memory.
- **An identity's token** is printed once when the identity is added. The CLI and the Claude Code plugin read it from `OWNPAST_TOKEN`; it reads and writes only that identity's folder.

## Data

Each identity has its own folder, a git repository: `memory/` (the layers, with `personal/` and its `core/`), `journal/`, `session-reports/`, an optional `distilled/` (data for the analysis views) and `state/` (logs, scores and migration plans, outside git). A `.private` file marks what is never shared, even once sharing between identities comes. On an instance other than `live`, identities live under `<state folder>/identities/<name>` unless `OWNPAST_IDENTITIES` names their folders.

## Settings

Each setting is read from the environment, else from the `env` block of the Claude Code settings file (`$CLAUDE_CONFIG_DIR/settings.json`, or `~/.claude/settings.json`). Until 1.0, each `OWNPAST_*` setting that is not set is also read under its name from before 0.6, `WHAAT_*` (`WHAAT_TOKEN` for `OWNPAST_TOKEN`).

| Setting | What it does | Default |
|---|---|---|
| `OWNPAST_INSTANCE` | Names the instance; any name other than `live` gets its own port, state folder and host name | `live` |
| `OWNPAST_PORT` | The port | `1111` for `live`, `1112` otherwise |
| `OWNPAST_HOST` | The address the server binds and the CLI calls | `127.0.0.1` |
| `OWNPAST_HOSTNAME` | The host name in the URLs a browser opens | `ownpast.localhost`, `<instance>.ownpast.localhost`; `whaat.localhost` (`<instance>.whaat.localhost`) when the default state folder is a `whaat` one, or the folder is named in `WHAAT_STATE_DIR` |
| `OWNPAST_STATE_DIR` | The state folder: admin token, identity tokens, preferences, calls the curation and migration pages hand to a waiting session, server log | macOS: `~/Library/Application Support/ownpast[-<instance>]`; Linux and WSL: `$XDG_DATA_HOME/ownpast[-<instance>]`, else `~/.local/share/ownpast[-<instance>]`. An existing `whaat[-<instance>]` folder in the same place stays in use |
| `OWNPAST_DEFAULT_IDENTITY` | The identity a new install works with | `wHaat` |
| `OWNPAST_IDENTITIES` | A JSON object of identity name → its folder | none |
| `OWNPAST_TOKEN` | The calling identity's token, for the CLI and the plugin | none |
| `OWNPAST_UI_DIR` | A built UI to serve instead of `ui/dist` (served as it is, never rebuilt) | `ui/dist` |
| `MEMORY_REPO_ROOTS` | Folders, separated by `:` (`;` on Windows), where the memory lint looks for local clones, to check the paths memories name | none |
| `OWNPAST_LIVE_IDENTITIES` | A JSON object of identity name → its folder, read on the `live` instance only | none |
| `OWNPAST_SHARED_REPORTS` | Shared folders whose reports the UI also lists: a JSON object of a short key → `{"path": folder, "dirs": [report folders below it]}` | none |
| `OWNPAST_BROWSER` | The browser `ownpast open` uses: an app name on macOS (`Google Chrome`), a command elsewhere (`firefox`) | the default browser |

Several instances can run side by side: each binds its own port, and the CLI refuses a server that names another instance, so a trial never writes into the live data.
