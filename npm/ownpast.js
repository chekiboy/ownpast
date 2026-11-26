#!/usr/bin/env node
// Runs the ownpast CLI from PyPI: installs this package's version as a uv tool unless it is installed already, then
// runs that tool's ownpast with the same arguments, stdio and exit code.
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
  const result = spawnSync("uv", args, { stdio, encoding: "utf8" });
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

// stderr is captured too: uv prints "No tools installed" there
const tools = uv(["tool", "list"], "pipe").stdout.split(/\r?\n/);
if (!tools.includes(`ownpast v${version}`)) {
  // uv's own output goes to stderr, so stdout carries only what ownpast prints
  const install = uv(["tool", "install", `ownpast==${version}`], ["ignore", 2, 2]);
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
