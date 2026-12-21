# Spec Slices

## Why divide a specification?

An implementation task may refer to a rule in the specification, a field in a
contract and an exception in the plan. Reading every document leaves less
room for the conversation, the code and the next test result. Reading only
the task risks losing the exception.

Spec Slices 0.3.0 is an experimental extension for GitHub Spec Kit. It gives
the model a way to follow evidence across documents while keeping each
request small enough to inspect. The goal is to preserve correct decisions
as the available context shrinks. Lower token use alone cannot establish
that the result is correct.

## What changes in your project

**A default review changes files in your working tree.** Save your current
work before the first review. The extension divides Markdown at block
boundaries and verifies that joining the parts reproduces the source bytes.
For a document spanning multiple pages, the original path becomes a
Markdown index with relative links to numbered files next to it. Documents
that fit on one page remain unchanged.

For example, a long task list might become

```text
specs/001-library/
├── tasks.md                 generated navigation index
└── slices/
    └── tasks/
        ├── 001.md           editable source text
        └── 002.md           editable source text
```

**Edit the numbered parts. Never edit the generated index.** Run another
review after changes. Commit the index and all its parts together so a
fresh checkout can recover the document. The ignored local cache under
`.specify/.spec-slices/` has a different purpose. It holds review data and
may contain old text. Keep it private and out of Git.

**The model chooses which pages to request.** The extension locates
literal terms, serves the requested passages and records delivery. The
model interprets those passages, follows references and asks for additional
evidence. A lookup can miss an exception that uses different wording.

## Install with Spec Kit

Use Spec Kit 1.4.9 or later and Python 3.10+ available as `python3`. The
release includes the Markdown parser and its dependencies. From the root of
the target Spec Kit project, run the installation command and confirm the
source when prompted.

```sh
specify extension add --from https://github.com/claytonfraga/spec-slices/releases/download/v0.3.0/spec-slices-0.3.0.zip
specify extension info spec-slices
```

Review requires a trusted local, single-model llama-server offering
`/v1/models`, `/props` and `/tokenize`. The extension uses these routes for
metadata and token counts. It does not request generated answers. It tries
loopback port 8080 first and 18080 if the connection is refused. Set
`SPEC_SLICES_URL` in the agent environment to choose a specific server.

```sh
export SPEC_SLICES_URL=http://127.0.0.1:18080
```

The extension uses public Spec Kit commands and events. It has no
agent-specific runtime dependency. When the agent uses a different model,
the local tokenizer may report a different count.

### Upgrade

Save changes to the installed extension. If the installed version already
uses editable parts, restore the complete documents first as described
below. From the target project root, run

```sh
specify extension add --force --from https://github.com/claytonfraga/spec-slices/releases/download/v0.3.0/spec-slices-0.3.0.zip
specify extension info spec-slices
```

## How to use

**The first sync changes tracked Markdown files.** Start with a saved
baseline. Keep the entire generated directory, including the hidden
`.spec-slices` ownership file in each part folder. Commit it together
with the corresponding index. Do not run concurrent edits during a
conversion. Each document is staged separately. After an interrupted
workspace operation, inspect the Git changes before continuing.

### Run a review

Installation registers the workflow commands. After installation or
upgrade, reload the client so it can discover them. In Pi, request a
review with

```text
/speckit.spec-slices.sync
```

The equivalent terminal command runs from the target project root. Use
the same shell for subsequent examples.

```sh
SLICES=.specify/extensions/spec-slices/scripts/slices.py
MENU=$(python3 "$SLICES" --review)
printf '%s\n' "$MENU" | python3 -m json.tool
```

Progress goes to standard error. The JSON menu identifies the review and
maps logical document paths to page ranges. Stop if the command fails.
The review covers the active feature and shared Markdown in
`.specify/memory/`. If the feature is ambiguous, specify the directory
name under `specs/`, for example

```sh
MENU=$(python3 "$SLICES" --review --feature 001-library)
```

### Keep full documents available to native tools

Some scripts read checkboxes or sections directly from `tasks.md` or
`spec.md`. An index at the expected path cannot satisfy a parser that
expects the full text. **Restore before running such commands.** A workflow
may read the files before it dispatches a hook. If in doubt, restore
explicitly instead of relying on automatic event timing.

In Pi, run

```text
/speckit.spec-slices.restore
```

For offline restoration, run the CLI from the workspace root. It needs no
model server. It restores **all indexed documents** in the workspace,
including edits made to the numbered parts, and removes the generated
parts. Check the resulting files before proceeding.

```sh
python3 .specify/extensions/spec-slices/scripts/slices.py --restore
```

Run the native command or edit the complete documents. Then run `--review`
again to rebuild the indexed layout. For workflows that need the original
layout throughout, start with intact or restored documents and use

```sh
MENU=$(python3 "$SLICES" --review --keep-originals)
```

Use this option on each compatibility review. It does not restore an
existing indexed layout. An ordinary review can split documents again.
When committing a restored layout, stage the restored documents and removed
parts together. Review the staged diff before committing either layout.

### Find a reference, read a page and check delivery

Use the same shell session. This example looks up T010 and prints its page
numbers. Use an identifier present in your own specification.

```sh
ID=$(printf '%s\n' "$MENU" | python3 -c 'import json,sys; print(json.load(sys.stdin)["review_id"])')
python3 "$SLICES" --map T010 --review-id "$ID"
```

Replace 12 below with a page returned by the lookup. Page numbers belong
to a specific review and may change with the model, budget or documents.

```sh
PAGE=12
python3 "$SLICES" --page "$PAGE" --review-id "$ID"
python3 "$SLICES" --status --review-id "$ID"
```

Use `--quiet` to hide progress in scripts. Errors remain visible. Run
`python3 "$SLICES" --help` for all options. To highlight a literal in a
new menu, add `--focus FR-001` to `--review`. Highlighting keeps all
source ranges visible.

- `--map` locates identifiers or single-line literal text. If wording
  differs, try another term and inspect related sections. A search miss
  cannot establish that a rule is absent.
- `--page` returns one exact page. The model chooses what to read next.
  Check preambles, exceptions, cancellations and cross-file references.
- `--status` lists pages emitted and remaining for the review. Delivery
  does not prove that the model understood or applied a rule.

Keep the same configured model and server during a review. Request a new
menu if sources or settings change. Resolve errors before relying on a
partial review. Older scripts can still use `--find KEY` and
`--find KEY --read LIMIT` for standalone literal selection.

### Verify workflow delivery

Spec Kit registers restore before implementation and analysis. It registers
sync after specification, clarification, planning, task generation,
implementation and constitution updates. An analysis may leave full
documents in place. Run sync again when the analysis is finished. The host
must execute the registered commands. A printed hook announcement alone
cannot confirm execution. After a document change, check for a successful
refresh and a menu for the current sources. Each review ID has its own
delivery record. A stale ID must be replaced after a source change.

The extension does not intercept every file read. Restore before any
operation that expects the full Markdown at a source path, including
native maintenance scripts. The CLI can search indexed documents using
their reconstructed content. A tool that simply opens the path sees
the navigation index.

### Check coverage before implementation

An import task might name a field while a separate research note requires a
particular parser without mentioning the task. A literal lookup can find
the task and miss that decision. Inspect the sources required by the
workflow, request further evidence as needed and report unresolved conflicts.
The model remains responsible for interpreting the evidence. Mandatory
checks still apply even when the first page seems sufficient.

### Budget and limits

Use `--limit` with `--review` to set the per-page allowance. Supply
current usage only when the client can report it reliably.

```sh
python3 "$SLICES" --review --window 32768 --used 20000 --reserve 8192 --limit 1800
```

The example leaves 4,576 tokens at inventory time. Each page has a target
limit of 1,800 tokens including source labels. Agent formatting, tool
results and later messages consume additional space. Recheck the budget
as the conversation grows. Pass an updated `--used N` on each page request when available. If usage is unknown, a successful read cannot
guarantee that the conversation will fit. Use `--model` to require a
specific server ID. If an indivisible block cannot fit, resolve the budget
constraint before continuing.

## What the tests establish

In 0.3.0, three profiles recovered all 102,607 bytes across ten documents.
The 65,536-token profile with an 18,432-token reserve produced four indexes
and nine editable parts. The six other documents stayed intact. Actual
counts depend on the budget. We also verified sync and restore in an
isolated Pi workspace and restored a checkout without the review cache.

The [experiment record](experiments/results.md) covers ten documents.
Every original byte was recovered at both tested window limits. In a
separate targeted trial the model chose one page and correctly identified
two cancelled tasks. It was explicitly asked about those tasks. Whether
a full review preserves all correct decisions made by an unmodified
Spec Kit run with context compaction remains open.

These historical measurements do not establish acceptance of the 0.3.0
storage layout or guarantee automatic hook execution in every client.

## Remove the extension

Restore all indexed sources while the extension is still installed. Verify
that the complete files include your latest edits. Only then remove the
extension.

```sh
python3 .specify/extensions/spec-slices/scripts/slices.py --restore
```

```sh
specify extension remove spec-slices
```

The ignored review cache may contain old documents. Keep it protected
and remove it when no reader needs it.

## Contribute

See [Contributing an experiment](experiments/CONTRIBUTING.md) for a
reproducible example and an evidence template. Contributors working from
a source checkout can run these checks from the extension directory after
installing the packages in requirements.txt.

```sh
python3 -m unittest discover -s tests
python3 tests/corpus.py
python3 tests/portability.py
sh tests/matrix.sh
```

The matrix checks registration and removal for Codex, Claude Code,
Antigravity and Pi configurations. Live agent behavior and end-to-end
token savings require [paired acceptance tests](specs/001-adaptive-slices/acceptance.md).

## Authorship and citation

Spec Slices was created by [Clayton Vieira Fraga Filho](https://github.com/claytonfraga).
Use the [citation metadata](CITATION.cff) to cite the software. When reporting an experiment, include the exact release or commit you tested.
