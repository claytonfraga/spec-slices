# Implementation plan

Deliver a standalone Spec Kit extension under extension/. Use Python 3.10+
and markdown-it-py for block boundaries with byte offsets into the input.
Use the local llama-server HTTP interface for model identity, configured
capacity and token counts. Store immutable content objects beneath
.specify/.spec-slices/ and replace a current-index pointer atomically.

Use official extension commands and hooks. Treat usage as optional telemetry.
Bound reads by a caller allowance and any known remaining budget. Include
path labels in the count. Verify source and slice integrity before returning
a selection. Fail visibly if a prerequisite is unavailable.

Test the core with deterministic counters, the CLI with a local HTTP fixture,
and installation with four Spec Kit integrations. Keep live client acceptance
separate. No platform-specific hooks or remote model traffic.

The [model-directed review](../002-evidence-review/spec.md) adds a menu,
reference lookup and page delivery. The model chooses queries, follows
implicit dependencies and evaluates the evidence. Delivery status records
which pages were emitted. It cannot certify interpretation or correctness.

## Source layout in 0.3.0

Store editable source ranges in adjacent slices/<stem>/001.md and subsequent
numbered files. Replace a multi-page document with relative Markdown links
only after byte verification. Keep the index and parts under version control.
The local object cache is disposable. Resolve logical document text from
the current parts for CLI reads. Preserve single-page documents unchanged.
