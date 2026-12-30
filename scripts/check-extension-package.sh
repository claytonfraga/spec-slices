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
test -s "$extension/context.schema.json"
for name in facts fit fingerprints gate; do
  test -s "$extension/scripts/$name.py"
done
for name in leases schedule task_order resources migration recovery; do
  test ! -e "$extension/scripts/$name.py"
done
python3 -B -S "$extension/scripts/slices.py" --help | grep -q -- '--assess'
