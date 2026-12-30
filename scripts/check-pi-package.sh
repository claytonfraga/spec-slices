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
test -s extension/context.schema.json
python3 -B -S extension/scripts/slices.py --help | grep -q -- '--assess'
grep -qx '## Portuguese prompt for Pi' docs/pi-workflow.md
node --input-type=module <<'JS'
import assert from "node:assert/strict";
import { resolve } from "node:path";
import { execFileSync } from "node:child_process";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";

const manifest = JSON.parse(readFileSync("package.json", "utf8"));
assert(manifest.keywords.includes("pi-package"));
const readme = readFileSync("README.md", "utf8");
assert.match(readme, /https:\/\/github\.com\/claytonfraga\/spec-slices\/blob\/[^)\s]+\/docs\/pi-workflow\.md#portuguese-prompt-for-pi/);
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
assert.deepEqual(commands, new Set(["slice-assess", "slice-budget", "slice-verify"]));
assert.deepEqual(tools, new Set(["spec_slices_assess"]));
const guide = readFileSync("docs/reference.md", "utf8");
for (const cmd of commands) assert(readme.includes("/" + cmd));
assert(!readme.includes("/speckit.") && !readme.includes("--task resume"));
assert(readme.includes("local inference") && readme.includes("context window"));
for (const mention of readme.matchAll(/\b0\.\d+\.\d+\b/g)) assert.equal(mention[0], manifest.version);
const anchors = Array.from(guide.matchAll(/^#+ (.*)$/gm), m => m[1].toLowerCase().replaceAll(" ", "-"));
for (const link of readme.matchAll(/reference\.md#([a-z-]+)/g)) assert(anchors.includes(link[1]), link[1]);
assert(readme.includes("/blob/v" + manifest.version + "/docs/reference.md"));
const response = hooks.get("before_agent_start")({
  messageType: "user",
  prompt: "Explain Spec Slices",
  systemPrompt: ""
});
const script = resolve("extension/scripts/slices.py");
assert(response.systemPrompt.includes(script));
const cwd = resolve("../sample");
mkdirSync(cwd + "/specs/demo", { recursive: true });
writeFileSync(cwd + "/specs/demo/spec.md", "# Example\n");
const result = execFileSync("python3", ["-B", "-S", script, "--assess", "-q"], {
  cwd, env: { PATH: process.env.PATH, SPEC_SLICES_PI: JSON.stringify({
    model: "fixture", window: 65536, used: 100, output: 4096,
  }) }, encoding: "utf8"
});
assert.equal(JSON.parse(result).status, "fits");
JS

test -s "extension/scripts/profiles.py"
test -s "extension/scripts/tlc.py"
test -s "extension/scripts/facts.py"
test -s "extension/scripts/fit.py"
test -s "extension/scripts/verification.py"
test -s "extension/scripts/gate.py"
