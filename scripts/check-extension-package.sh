#!/bin/sh
set -eu
archive=$(realpath "$1")
build=$(mktemp -d)
trap 'rm -rf "$build"' EXIT
unzip -q "$archive" -d "$build"
extension="$build"
test -s "$extension/guidance/requirements.md"
test -s "$extension/commands/speckit.spec-slices.task.md"
test -s "$extension/commands/speckit.spec-slices.sync.md"
test -s "$extension/commands/speckit.spec-slices.restore.md"
grep -q 'nfr-spec-gate` 1.1.0' "$extension/guidance/requirements.md"
grep -q 'after_checklist:' "$extension/extension.yml"
grep -q 'after_analyze:' "$extension/extension.yml"
grep -q 'read-only assessment' "$extension/commands/speckit.spec-slices.sync.md"
grep -q '"acceptance_automation"' "$extension/spec-slices.schema.json"

test -s "$extension/scripts/profiles.py"
test -s "$extension/scripts/tlc.py"
test -s "$extension/scripts/task_order.py"
test -s "$extension/scripts/schedule.py"
test -s "$extension/scripts/leases.py"
test -s "$extension/story-schedule.schema.json"
test -s "$extension/context.schema.json"
test -s "$extension/task-order.schema.json"
test -s "$extension/scripts/recovery.py"

test -s "$extension/scripts/gate.py"
