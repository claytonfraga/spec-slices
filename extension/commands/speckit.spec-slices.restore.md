---
description: Restore full Markdown files offline before native Spec Kit operations
---
From the workspace root execute the following shell command and check its exit status.

    python3 .specify/extensions/spec-slices/scripts/slices.py --restore

This reassembles all managed documents from the current parts, including
edits. Restoration validates and strips generated Prev and Next navigation
before reassembling source bytes. Never concatenate numbered files by hand.
Stop on failure. Never replace a modified index by hand. Report the
number of restored documents. Resume the calling workflow if any. Keep the
documents intact while native tools need them. After an implementation
workflow finishes, use speckit.spec-slices.sync to assess document fit.
For the `before_analyze` hook, keep the restored documents intact through
analysis. Its `after_analyze` hook uses `--review --keep-originals`; do not
publish indexes after analysis.

For automatic `before_implement` and `before_analyze` hooks, load only the
relevant sections of `.specify/extensions/spec-slices/guidance/requirements.md`
after restoring the files. Before implementation, apply the policy's
readiness check to the active unit and its linked dependencies. Before
analysis, assess only the artifacts in the selected review scope. Keep valid
strategies, tools and operation order to the agent. Do not introduce manual
configuration or duplicate requirement records.
