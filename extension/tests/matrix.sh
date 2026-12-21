#!/bin/sh
set -eu
src=$(cd "$(dirname "$0")/.." && pwd)
cd "$(mktemp -d)"
invocation='python3 .specify/extensions/spec-slices/scripts/slices.py --review'
for name in codex claude agy pi; do
  specify init "$name" --integration "$name" --ignore-agent-tools --non-interactive > "$name.log"
  (
    cd "$name"
    specify extension add --dev "$src"
    grep -q spec-slices .specify/extensions/.registry
    for hook in after_specify after_plan after_tasks before_implement before_analyze after_clarify after_implement after_constitution; do
      case "$hook" in
        before_*) action=restore; flag=restore ;;
        *) action=sync; flag=review ;;
      esac
      entry=$(grep -A7 "^  $hook:" .specify/extensions.yml)
      printf '%s\n' "$entry" | grep -Fq "command: speckit.spec-slices.$action"
      printf '%s\n' "$entry" | grep -Fq 'optional: false'
      printf '%s\n' "$entry" | grep -Fq "scripts/slices.py --$flag"
    done
    test -f .specify/extensions/spec-slices/scripts/slices.py
    case "$name" in
      pi) command=.pi/prompts/speckit.spec-slices.sync.md ;;
      claude) command=.claude/skills/speckit-spec-slices-sync/SKILL.md ;;
      *) command=.agents/skills/speckit-spec-slices-sync/SKILL.md ;;
    esac
    restore=$(printf '%s' "$command" | sed 's/sync/restore/')
    grep -Fq -- '--restore' "$restore"
    grep -Fq "$invocation" "$command"
    grep -Fq -- '--page N --review-id ID' "$command"
    specify extension remove spec-slices --force
    test ! -e "$command"
    test ! -e "$restore"
    test ! -e .specify/extensions/spec-slices
    if test -f .specify/extensions.yml && grep -Fq speckit.spec-slices.sync .specify/extensions.yml; then
      echo "Stale hook for $name" >&2
      exit 1
    fi
    echo "$name: registered eight mandatory hooks and removed $command"
  )
done
