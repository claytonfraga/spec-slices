#!/bin/sh
set -eu
archive=$(realpath "$1")
build=$(mktemp -d)
trap 'rm -rf "$build"' EXIT
tar -xzf "$archive" -C "$build"
cd "$build/package"
python3 -B -S extension/scripts/slices.py --help >/dev/null
node --input-type=module <<'JS'
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

const manifest = JSON.parse(readFileSync("package.json", "utf8"));
assert(manifest.keywords.includes("pi-package"));
const adapter = await import(manifest.pi.extensions[0]);
const hooks = new Map();
let command;
adapter.default({
  registerCommand: (name) => { command = name; },
  on: (name, fn) => hooks.set(name, fn)
});
assert.equal(command, "slice-run");
const response = hooks.get("before_agent_start")({
  messageType: "user",
  prompt: "Explain Spec Slices",
  systemPrompt: ""
});
assert(response.systemPrompt.includes(resolve("extension/scripts/slices.py")));
JS
