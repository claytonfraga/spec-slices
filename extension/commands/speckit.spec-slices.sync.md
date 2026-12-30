---
description: Refresh the document index and choose relevant pages for review
---
From the workspace root, use the shell tool to execute the review command and
wait for success. During the `after_analyze` hook, keep the restored source
documents intact:

    python3 .specify/extensions/spec-slices/scripts/slices.py --review --keep-originals

For other lifecycle stages, publish the refreshed slices:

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

   A label containing `prev:N` or `next:N` connects fragments of an element.
   Follow both directions with --page N and the same review ID. Skip pages
   already read. In physical files follow Prev and Next. Read the complete
   relevant element in source order. Use the active model to check meaning,
   conditions and exceptions against governing sources. If a fragment
   cannot be read, report the gap and leave that judgment pending.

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
Edit only source text in the linked parts and refresh after edits.
Preserve the generated index, navigation links and their blank separator.
Before a native parser or generator needs full files, use
speckit.spec-slices.restore. Review again after that operation. Resume that workflow after the hook.

For a single task use speckit.spec-slices.task with the ID or next.
Inspect all source paths returned by --task and edit only the selected task.

## Requirements policy during Spec Kit lifecycle hooks

The extension installed this policy at
`.specify/extensions/spec-slices/guidance/requirements.md`. When this command
is running as an automatic Spec Kit hook, identify the stage that just
finished and apply only the relevant part of that policy to the artifact
created or changed by that stage:

- After constitution, specification or clarification, check that obligations
  have authoritative sources, observable outcomes and stable identifiers.
- After planning, check that each requirement has a plausible design and
  verification approach without prescribing implementation choices.
- After task generation, check that tasks trace to requirements and evidence,
  and that readiness and completion are objective.
- After checklist generation, check that items assess the requirements artifact,
  cite a source or identify a gap, and are not described as delivery evidence.
- After implementation or analysis, check claims against revision-relevant
  evidence. Never treat a declaration as evidence or close a task here.

Correct only supported, local defects in the current artifact. After
`after_analyze`, this is a read-only assessment: compare the analysis with
relevant sources and evidence and report mismatches, but do not edit project
artifacts. If a decision or target cannot be derived from governing project
sources, identify only the affected obligation as pending and continue
independent work. Do not create a second requirement matrix or reload the full
specification when its relevant pages are already available. The refresh
command itself remains a lossless index operation and must not rewrite
generated indexes.

A closure conflict stops indexing. Show the reported queue and prerequisite
sources and ask the user which order or release classification is intended.
Never bypass a gate, reorder tasks or mark a checkbox to unblock publication.
After a correction, rerun the same review.

When generating or reviewing a queue, separate technical start dependencies,
checks required for each increment and gates for combined acceptance or
release. Apply mandatory checks, including security, at the earliest required
phase. Never infer an edge solely from document order, story membership or a
future combined check. Preserve explicit constraints. In assisted pull,
declare each start rule in task-order.json under requires. Use [] only for
confirmed independence. Run --preview-migration to review origins, omissions
and questionable gates before changing a policy. Leave uncertain edges for
traceable review.
