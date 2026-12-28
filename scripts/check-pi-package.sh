#!/bin/sh
set -eu
archive=$(realpath "$1")
build=$(mktemp -d)
trap 'rm -rf "$build"' EXIT
tar -xzf "$archive" -C "$build"
cd "$build/package"
test -s docs/pi-workflow.md
test -s extension/guidance/requirements.md
test -s extension/guidance/work-order.md
python3 -B -S extension/scripts/slices.py --help >/dev/null
printf 'Tests run: 3, Failures: 0, Errors: 0, Skipped: 0' | python3 -B -S extension/scripts/slices.py --compact | grep -q 'Tests run: 3'
mkdir -p specs/smoke
printf '%s\n' '- [ ] T001 Validate package' > specs/smoke/tasks.md
export XDG_STATE_HOME="$build/state"
python3 -B -S extension/scripts/slices.py --checkpoint active --expect T001 --note smoke >/dev/null
python3 -B -S extension/scripts/slices.py --history smoke | grep -q T001
node --input-type=module <<'JS'
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

const manifest = JSON.parse(readFileSync("package.json", "utf8"));
assert(manifest.keywords.includes("pi-package"));
const adapter = await import(manifest.pi.extensions[0]);
const hooks = new Map();
const commands = new Set();
adapter.default({
  registerCommand: (name) => { commands.add(name); },
  on: (name, fn) => hooks.set(name, fn)
});
for (const name of ["slice-run", "slice-focus", "slice-next", "slice-flow"]) assert(commands.has(name));
const response = hooks.get("before_agent_start")({
  messageType: "user",
  prompt: "Explain Spec Slices",
  systemPrompt: ""
});
assert(response.systemPrompt.includes(resolve("extension/scripts/slices.py")));
assert(response.systemPrompt.includes("# Unit work-order policy"));
JS
