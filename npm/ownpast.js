#!/usr/bin/env node
// Runs the ownpast CLI from PyPI: installs it as a uv tool when none is installed or the installed one is older than
// this package, then runs that tool's ownpast with the same arguments, stdio and exit code.
"use strict";

const { spawnSync } = require("node:child_process");
const { constants } = require("node:os");
const path = require("node:path");
const { version } = require("./package.json");

const NO_UV = `Ownpast runs on uv, which was not found on PATH. Install it:

  macOS and Linux:  curl -LsSf https://astral.sh/uv/install.sh | sh
  Windows:          powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"

Other ways: https://docs.astral.sh/uv/getting-started/installation/
Then open a new terminal and run this command again.`;

function uv(args, stdio) {
  // FORCE_COLOR or CLICOLOR_FORCE make uv colour even piped output, which the version and folder reads cannot parse
  const result = spawnSync("uv", args, { stdio, encoding: "utf8", env: { ...process.env, NO_COLOR: "1" } });
  if (result.error && result.error.code === "ENOENT") {
    console.error(NO_UV);
    process.exit(1);
  }
  if (result.error) throw result.error;
  return result;
}

function exitAs(result) {
  process.exit(result.signal ? 128 + constants.signals[result.signal] : result.status);
}

// compares the numbers, so 0.10.0 is newer than 0.9.0
function older(installed, wanted) {
  const a = installed.split(".").map((part) => parseInt(part, 10) || 0);
  const b = wanted.split(".").map((part) => parseInt(part, 10) || 0);
  for (let i = 0; i < Math.max(a.length, b.length); i++) {
    if ((a[i] || 0) !== (b[i] || 0)) return (a[i] || 0) < (b[i] || 0);
  }
  return false;
}

// stderr is captured too: uv prints "No tools installed" there
const installed = /^ownpast v(\S+)/m.exec(uv(["tool", "list"], "pipe").stdout);
if (!installed || older(installed[1], version)) {
  // a lower bound, not a pin, so `uv tool upgrade ownpast` keeps working and an older npx never downgrades;
  // uv's own output goes to stderr, so stdout carries only what ownpast prints
  const install = uv(["tool", "install", `ownpast>=${version}`], ["ignore", 2, 2]);
  if (install.status !== 0) exitAs(install);
}

const toolDir = uv(["tool", "dir"], ["ignore", "pipe", "inherit"]).stdout.trim();
const ownpast =
  process.platform === "win32"
    ? path.join(toolDir, "ownpast", "Scripts", "ownpast.exe")
    : path.join(toolDir, "ownpast", "bin", "ownpast");
const run = spawnSync(ownpast, process.argv.slice(2), { stdio: "inherit" });
if (run.error) {
  console.error(`could not run ${ownpast}: ${run.error.message}`);
  process.exit(1);
}
exitAs(run);
