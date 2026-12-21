#!/bin/sh
set -eu
src=$(cd "$(dirname "$0")/.." && pwd)
cd "$(mktemp -d)"
for name in codex claude agy pi; do
  specify init "$name" --integration "$name" --ignore-agent-tools --non-interactive > "$name.log"
  (
    cd "$name"
    specify extension add --dev "$src"
    grep -q spec-slices .specify/extensions/.registry
    for hook in after_specify after_plan after_tasks before_implement before_analyze after_clarify after_implement after_constitution; do
      grep -A4 "^  $hook:" .specify/extensions.yml | grep -q 'command: speckit.spec-slices.sync'
    done
    test -f .specify/extensions/spec-slices/scripts/slices.py
    entry=$(find . -not -path './.specify/*' -iname '*spec-slices*' | head -1)
    test -n "$entry"
    specify extension remove spec-slices --force
    test ! -e "$entry"
    echo "$name: registered eight hooks and removed $entry"
  )
done
