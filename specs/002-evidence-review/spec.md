# Feature specification: Model-directed evidence review

**Author** · [Clayton Vieira Fraga Filho](https://github.com/claytonfraga)

**Status**: Experimental
**Created**: 2026-12-21

## Objective

Preserve correct Spec Kit findings as the available context decreases. A model
must be able to inspect original passages, notice uncertainty and request
more evidence without having to guess object names. Semantic selection belongs
to the model. Mechanical navigation and integrity checks belong to the extension.

## User scenarios and testing

### Story 1. Discover sources (P1)

Given a standard Spec Kit workspace, a workflow event builds a compact menu
for the active feature and shared memory. If feature selection is ambiguous,
ask for a feature instead of mixing projects. Highlighting a task never hides
other evidence.

### Story 2. Follow evidence (P1)

Given a task or phrase, locate every literal occurrence with page numbers.
The model chooses pages, checks cross-file dependencies, exceptions and
contradictions and makes another lookup when evidence is incomplete.
A missing match means only that the exact wording was absent.

### Story 3. Detect loss (P1)

A user can reconstruct every indexed source from bounded, labelled pages.
Refuse changed documents, corrupt objects and over-budget requests. Record
unknown usage explicitly. Do not silently truncate to meet a budget.

## Requirements

- FR-001: Offer a feature-scoped menu, immutable review ID and source ranges.
- FR-002: Locate whole identifiers and literal phrases without inferring meaning.
- FR-003: Preserve all source bytes, including cancellations and superseded rules.
- FR-004: Count labels and content using the selected model. Enforce any known
  remaining budget at delivery. Permit a fresh index after changes.
- FR-005: Keep mandatory workflow instructions and expose missing evidence.
- FR-006: Retain the earlier standalone synchronization and lookup interfaces.

## Edge cases

Identical IDs across features, empty documents, nested lists, missing references,
duplicate headings, cancelled tasks, a changed model, very small budgets,
and an indivisible block larger than a page.

## Success criteria

- SC-001: Exact byte recovery and no oversized pages on supported inputs.
- SC-002: Recover all 50 original task states including four cancellations
  at both tested windows when the corresponding pages are requested.
- SC-003: A model chooses what to retrieve without fixture-specific keys in
  the extension. Report missing findings independently of page integrity.
- SC-004: Full acceptance still requires preservation of correct decisions,
  independent checks of evidence and no new acceptance failures.

## Version 0.3.0 source lifecycle

- FR-007: By default, place a generated Markdown index at each multi-page
  source path. Link to ordered, editable files in the adjacent
  slices/<stem>/ directory, starting at 001.md. Preserve single-page files.
- FR-008: Rebuild the menu after edits to parts. Keep the original logical
  path in lookups and page labels. Never edit the generated index.
- FR-009: From the workspace root, --restore must recover all indexed
  documents using the current parts and remove generated parts offline.
- FR-010: On intact sources, --review --keep-originals must leave the
  original layout available to tools that read full files.
- SC-005: A fresh checkout with committed indexes and parts can restore
  all source bytes without the original machine's cache or model server.
