---
description: Restore full Markdown files offline before native Spec Kit operations
---
From the workspace root execute the following shell command and check its exit status.

    python3 .specify/extensions/spec-slices/scripts/slices.py --restore

This reassembles all managed documents from the current parts, including
edits. Stop on failure. Never replace a modified index by hand. Report the
number of restored documents. Resume the calling workflow if any. Keep the
documents intact while native tools need them. After the workflow finishes,
use speckit.spec-slices.sync to publish fresh indexes.
