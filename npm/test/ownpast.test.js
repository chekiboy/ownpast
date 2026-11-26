"use strict";

const assert = require("node:assert/strict");
const { spawnSync } = require("node:child_process");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const test = require("node:test");

const SHIM = path.join(__dirname, "..", "ownpast.js");
// each run copies the shim beside a package.json of this version
const VERSION = "0.9.0";
const INSTALL = `tool install ownpast>=${VERSION}`;

// A fake uv answers `tool list` from FAKE_INSTALLED, fails `tool install` with FAKE_INSTALL_STATUS and logs every call.
// Like uv, it colours even piped output when FORCE_COLOR is set, unless NO_COLOR is.
const FAKE_UV = `#!/bin/sh
echo "$*" >> "$FAKE_LOG"
if [ -n "$FORCE_COLOR" ] && [ -z "$NO_COLOR" ]; then on="$(printf '\\033[1m')"; off="$(printf '\\033[0m')"; fi
case "$1 $2" in
  "tool list")
    if [ -n "$FAKE_INSTALLED" ]; then
      printf '%sownpast v%s%s\\n- ownpast\\n' "$on" "$FAKE_INSTALLED" "$off"
    else
      echo "No tools installed" >&2
    fi ;;
  "tool install") echo "Installed 1 executable: ownpast"; exit "\${FAKE_INSTALL_STATUS:-0}" ;;
  "tool dir") echo "$on$FAKE_TOOL_DIR$off" ;;
esac
`;

const FAKE_OWNPAST = `#!/bin/sh
echo "ownpast ran" >> "$FAKE_LOG"
for arg in "$@"; do echo "arg: $arg"; done
if [ -n "$FAKE_SIGNAL" ]; then kill -"$FAKE_SIGNAL" $$; fi
exit "\${FAKE_OWNPAST_STATUS:-0}"
`;

function writeScript(file, text) {
  fs.mkdirSync(path.dirname(file), { recursive: true });
  fs.writeFileSync(file, text, { mode: 0o755 });
}

function shim(args, env, { withUv = true } = {}) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "ownpast-npm-"));
  fs.mkdirSync(path.join(dir, "package"));
  fs.copyFileSync(SHIM, path.join(dir, "package", "ownpast.js"));
  fs.writeFileSync(path.join(dir, "package", "package.json"), JSON.stringify({ version: VERSION }));
  if (withUv) writeScript(path.join(dir, "bin", "uv"), FAKE_UV);
  writeScript(path.join(dir, "tools", "ownpast", "bin", "ownpast"), FAKE_OWNPAST);
  const log = path.join(dir, "log");
  fs.writeFileSync(log, "");
  const result = spawnSync(process.execPath, [path.join(dir, "package", "ownpast.js"), ...args], {
    encoding: "utf8",
    env: { PATH: path.join(dir, "bin"), FAKE_LOG: log, FAKE_TOOL_DIR: path.join(dir, "tools"), ...env },
  });
  const calls = fs.readFileSync(log, "utf8").trim().split("\n");
  fs.rmSync(dir, { recursive: true });
  return { ...result, calls };
}

test("without uv it prints how to install uv and fails", () => {
  const result = shim(["--help"], {}, { withUv: false });
  assert.equal(result.status, 1);
  assert.match(result.stderr, /curl -LsSf https:\/\/astral\.sh\/uv\/install\.sh \| sh/);
  assert.match(result.stderr, /irm https:\/\/astral\.sh\/uv\/install\.ps1 \| iex/);
  assert.match(result.stderr, /run this command again\.\n$/);
});

test("installs at least its own version when ownpast is not installed, then runs it", () => {
  const result = shim(["--help"], { FAKE_INSTALLED: "" });
  assert.deepEqual(result.calls, ["tool list", INSTALL, "tool dir", "ownpast ran"]);
  assert.equal(result.status, 0);
});

test("does not install when its own version is installed", () => {
  const result = shim(["--help"], { FAKE_INSTALLED: VERSION });
  assert.deepEqual(result.calls, ["tool list", "tool dir", "ownpast ran"]);
});

test("installs over an older version", () => {
  const result = shim(["--help"], { FAKE_INSTALLED: "0.8.5" });
  assert.deepEqual(result.calls, ["tool list", INSTALL, "tool dir", "ownpast ran"]);
});

test("keeps a newer version, compared by number: 0.10.0 is newer than 0.9.0", () => {
  const result = shim(["--help"], { FAKE_INSTALLED: "0.10.0" });
  assert.deepEqual(result.calls, ["tool list", "tool dir", "ownpast ran"]);
});

test("a failed install ends with uv's exit code and runs nothing", () => {
  const result = shim(["--help"], { FAKE_INSTALLED: "", FAKE_INSTALL_STATUS: "2" });
  assert.equal(result.status, 2);
  assert.deepEqual(result.calls, ["tool list", INSTALL]);
});

test("uv's install output goes to stderr and its tool listing nowhere, so stdout holds only ownpast's", () => {
  const result = shim([], { FAKE_INSTALLED: "" });
  assert.equal(result.stdout, "");
  assert.equal(result.stderr, "Installed 1 executable: ownpast\n");
});

test("passes the arguments as they are and ownpast's exit code back", () => {
  const result = shim(["connect", "my project", '--name="x y"'], { FAKE_INSTALLED: VERSION, FAKE_OWNPAST_STATUS: "7" });
  assert.equal(result.stdout, 'arg: connect\narg: my project\narg: --name="x y"\n');
  assert.equal(result.status, 7);
});

test("ownpast killed by a signal ends the shim with 128 plus the signal number", () => {
  const result = shim([], { FAKE_INSTALLED: VERSION, FAKE_SIGNAL: "TERM" });
  assert.equal(result.status, 128 + os.constants.signals.SIGTERM);
});

test("reads uv's answers even when FORCE_COLOR is set", () => {
  const result = shim(["--help"], { FAKE_INSTALLED: VERSION, FORCE_COLOR: "1" });
  assert.deepEqual(result.calls, ["tool list", "tool dir", "ownpast ran"]);
  assert.equal(result.status, 0);
});

test("a missing ownpast in the tool folder ends with an error, not success", () => {
  const missing = path.join(os.tmpdir(), "ownpast-npm-none");
  const result = shim(["--help"], { FAKE_INSTALLED: VERSION, FAKE_TOOL_DIR: missing });
  assert.equal(result.status, 1);
  assert.match(result.stderr, /^could not run .*ownpast-npm-none/);
});
