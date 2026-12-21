# Feature specification: Adaptive document slices

**Author** · [Clayton Vieira Fraga Filho](https://github.com/claytonfraga)

**Feature**: 001-adaptive-slices  
**Status**: Approved scope, pending live client acceptance  
**Created**: 2026-12-20

## User scenarios and testing

### Story 1 — Preserve a specification (P1)

A maintainer needs the same decisions and correct deliverables when a smaller context window cannot hold the original Spec Kit workflow.
In version 0.3.0, a review replaces each multi-page document with a generated
Markdown index at the same path. The ordered parts reproduce the original
bytes and become the editable source. After editing a part, run another
review. Single-page documents remain intact. Never edit a generated index.

### Story 2 — Find the evidence for a task (P1)

A developer needs a requirement and its exceptions in a limited context.
Given a query and an explicit budget, when matching passages exceed that
budget, then the reader refuses the whole selection. Missing context usage
must remain visibly unknown. A literal match cannot certify completeness.

For a paged review, the model chooses what to read from the feature menu,
locates references and checks further pages when evidence is incomplete.
The extension supplies locations and original text. Responsibility for
relevance, interpretation and mandatory coverage stays with the model.

### Story 3 — Use the normal workflow (P1)

A team installs once. Given a supported workflow event, when the host
executes the registered command, then the index is refreshed without the
team having to request a split. Installation and actual execution are
separate acceptance checks.

## Requirements

- FR-001: Scan Markdown under specs and shared memory, independently of project names, programming languages and clients. Exclude symbolic links.
- FR-002: Keep source bytes recoverable and original paths navigable. Protect fenced code, tables and nested list items. Flag indivisible blocks over target.
- FR-003: Discover a single local model and its configured window. Respect lower client limits and record the observed model. Never assume a missing usage value is zero.
- FR-004: Publish an ordered, verified index only after successful reconstruction. Reject changes detected during indexing.
- FR-005: Provide literal lookup and bounded reading with source locations. Include every matching slice or refuse the selection. Report unknown usage explicitly.
- FR-006: Register refresh through Spec Kit extension events. Keep host-specific code out of the extension.
- FR-007: Keep source text on the local machine. Do not request generation. Track the navigation indexes and their adjacent source parts together. Exclude local review caches from version control.
- FR-008: Restore all indexed documents from current parts offline before native parsing or removal. Remove generated parts after restoration.
- FR-009: Support compatibility reviews on intact sources with --review --keep-originals.

## Edge cases

No documents, empty files, invalid encoding, unavailable or ambiguous model,
zero remaining space, nested Markdown, concurrent edits, model switches,
identical filenames in different features and missing matches.

## Key entities

A source has a path and a content digest. A slice is a byte range with a
token count. An index maps each source to ordered slices for one model
and budget. A selection contains the matching ranges and their origins.

## Success criteria

- SC-001: Exact reconstruction for every input. No newly failing acceptance tests.
- SC-002: Install the same extension in Codex, Claude Code, Antigravity and Pi configurations. Confirm command registration separately from live execution.
- SC-003: Under each reduced window, preserve every correct decision and evidence item from the standard workflow with native client compaction. Require completion, all mandatory requirements, no new unsupported claims and no new acceptance failures. Compare both conditions to the full-window baseline and source evidence. A broken baseline is inconclusive.
- SC-004: Record tokens, tool calls, compactions and retries as diagnostics. A token reduction is neither necessary nor sufficient for acceptance.
- SC-005: Adapt to the effective model window and available budget. Keep sources intact and deliver the slices requested by the model. Report failure if evidence cannot be supplied safely.

## Assumptions

The host is responsible for delivering events and reporting live usage.
When either capability is absent, document the limitation. Existing mandatory
workflow checks remain binding. Never summarize source text or alter the wording of a rule.
