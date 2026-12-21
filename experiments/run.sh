#!/bin/sh
set -eu
: "${PI_CODING_AGENT_DIR:?Set an isolated Pi profile}"
: "${PI_PROVIDER:?Set a local provider}"
: "${PI_MODEL:?Set a local model ID}"
root=$(pwd)
for label in E F G H I J K L; do
  case "$label" in
    E|H|I|K|L) workspace=base ;;
    *) workspace=slices ;;
  esac
  test ! -e "$label.jsonl" || { echo "Output already exists for $label" >&2; exit 1; }
  (
    cd "$workspace"
    pi --offline --agent-dir "$PI_CODING_AGENT_DIR" --mode json --no-session \
       --no-extensions --no-skills --no-prompt-templates --no-context-files \
       --no-tools --provider "$PI_PROVIDER" --model "$PI_MODEL" --thinking off \
       --print < "$root/$label.txt" > "$root/$label.jsonl"
  )
done
