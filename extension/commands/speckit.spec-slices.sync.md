---
description: Refresh lossless Markdown slices for this workspace
---
From the workspace root, run this command now.

    python3 .specify/extensions/spec-slices/scripts/slices.py

Use the configured local server. Supply --used, --window, --model and --reserve
only when reliable values are available. If synchronization fails, stop and
report the error. Never fall back to a stale index.

For a scoped task, use the same command with --find KEY --read LIMIT for each
required identifier and its dependencies. Choose a limit within the remaining
context. Treat null usage as unknown. Do not load the whole index into chat.
Include applicable governance, preambles, exceptions and prerequisites.
If any match is missing or too large, resolve it before continuing.
Never treat a literal match as a coverage check. Preserve all mandatory
Spec Kit checks. Only edit original sources. Resume the calling workflow.
