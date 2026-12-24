---
description: Refresh the document index and choose relevant pages for review
---
From the workspace root, use the shell tool to execute this command.
Wait for success before proceeding.

    python3 .specify/extensions/spec-slices/scripts/slices.py --review

Printing a command or an EXECUTE_COMMAND marker does not run the hook.
If the calling workflow already executed this exact request for the current
sources, reuse its successful result. Stop and report any failure.

The JSON menu shows the review ID, file ranges and page numbers. For a
refresh after an edit, report the inventory without loading the pages.

When the workflow requires reading sources, choose the pages yourself.
Use the request, applicable rules and evidence from previous reads to judge
relevance. Do not load every page by default.

1. To refine the menu, run --review with optional --feature NAME for the
   active feature, --limit N for the per-page token allowance or --focus ID
   to highlight a query. Highlighting never filters the complete menu.
   Set --limit when creating a review. Supply fresh --used N on each read if known. For a full audit, cover all relevant
   pages, including those outside any highlights.
2. To locate a reference, replace KEY with an identifier or a quoted,
   single-line literal string and ID with the current review ID. This
   lookup returns page numbers.

       python3 .specify/extensions/spec-slices/scripts/slices.py --map KEY --review-id ID

3. Choose a page from the menu or lookup, substitute its number for N,
   and request the exact text with these flags.

       python3 .specify/extensions/spec-slices/scripts/slices.py --page N --review-id ID

4. Check --status --review-id ID for emitted and remaining page numbers.
   Emission records successful output only. It cannot prove comprehension.

5. Follow additional references as needed. Check governing rules,
   exceptions, prerequisites, contracts and implicit dependencies even
   when an exact lookup misses them. Record what you actually read.
   Preserve all mandatory Spec Kit reads and validation steps. Never
   substitute a focused selection for required full coverage.

Treat missing usage as unknown. Check remaining context before each read.
If sources, settings or the review change, refresh the menu and reassess
coverage. Never rely on stale pages. The original paths of divided documents are generated indexes.
Edit only the linked parts and refresh after edits. Never edit the index.
Before a native parser or generator needs full files, use
speckit.spec-slices.restore. Review again after that operation. Resume that workflow after the hook.

For a single task use speckit.spec-slices.task with the ID or next.
Only edit the task in the source part returned by --task.
