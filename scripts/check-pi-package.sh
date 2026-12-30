#!/bin/sh
set -eu
archive=$(realpath "$1")
build=$(mktemp -d)
trap 'rm -rf "$build"' EXIT
tar -xzf "$archive" -C "$build"
cd "$build/package"
test -s docs/pi-workflow.md
test -s extension/guidance/requirements.md
grep -q 'installed requirements policy' extension/pi/spec-slices.ts
test -s extension/spec-slices.schema.json
python3 -B -S extension/scripts/slices.py --help >/dev/null
node --input-type=module <<'JS'
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

const manifest = JSON.parse(readFileSync("package.json", "utf8"));
assert(manifest.keywords.includes("pi-package"));
const readme = readFileSync("README.md", "utf8");
const guide = "https://github.com/claytonfraga/spec-slices/blob/release/0.6/docs/pi-workflow.md";
assert(readme.includes(guide + "#portuguese-prompt-for-pi"));
assert(!readme.includes("](docs/pi-workflow.md"));
const adapter = await import(manifest.pi.extensions[0]);
const hooks = new Map();
const commands = new Set();
const tools = new Set();
adapter.default({
  registerCommand: (name) => { commands.add(name); },
  registerTool: ({ name }) => { tools.add(name); },
  on: (name, fn) => hooks.set(name, fn)
});
assert(commands.has("slice-run"));
assert(tools.has("spec_slices_resume"));
assert(commands.has("slice-budget"));
assert(commands.has("slice-verify"));
const response = hooks.get("before_agent_start")({
  messageType: "user",
  prompt: "Explain Spec Slices",
  systemPrompt: ""
});
assert(response.systemPrompt.includes(resolve("extension/scripts/slices.py")));
JS

test -s "extension/scripts/profiles.py"
test -s "extension/scripts/tlc.py"
test -s "extension/scripts/task_order.py"
test -s "extension/scripts/schedule.py"
test -s "extension/scripts/leases.py"
test -s "extension/story-schedule.schema.json"
test -s "extension/context.schema.json"
test -s "extension/task-order.schema.json"
test -s "extension/scripts/recovery.py"

test -s "extension/scripts/gate.py"
