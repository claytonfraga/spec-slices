# Spec Slices

## The problem

A task may depend on one requirement, a contract and an exception buried in a
long plan. When an agent opens every document, those pages compete with the
conversation, source code, test output and the next response for the same
context window. Splitting a file helps only when the agent can leave unrelated
parts unopened. A short excerpt can still lead to a wrong decision if it omits
the exception.

The goal is to preserve the decisions and deliverables of a standard Spec Kit
run when the available context shrinks. Fewer tokens are useful only if the
result remains correct. A smaller input alone does not establish equivalence.

## How it works

Spec Slices 0.2.3 is an experimental GitHub Spec Kit extension. It keeps the original
Markdown files in place, writes smaller files at Markdown block boundaries and
checks that joining them restores every byte. An index maps each part to the
source path, byte range, digest and token count. Identical parts share storage.

**The model decides what to read.** The extension presents a menu of source
ranges, maps literal references to pages and returns the original text of a
requested page. A model reviewing a rule about account removal might follow
its identifier to a contract, then check the plan for an exception about
retained records. The extension cannot infer that relationship. The model
must follow the evidence and reconcile conflicting instructions.

The extension uses standard Spec Kit commands and hooks. It has no dependency
on a particular coding agent, project vocabulary or programming language.
The current token counter requires a trusted local, single-model llama-server
with HTTP access to /v1/models, /props and /tokenize. It does not generate
answers. The server reports its capacity. Only the client knows how much
of its conversation is already in use. Missing usage appears as null.

## Install with Spec Kit

From the root of a project initialized with Spec Kit, run one command and
confirm the source when prompted.

```sh
specify extension add --from https://github.com/claytonfraga/spec-slices/releases/download/v0.2.3/spec-slices-0.2.3.zip
```

The release includes the Markdown parser and its dependencies. Use
Spec Kit 1.4.9 or later, Python 3.10+ available as `python3`, and a trusted
local llama-server. No checkout, virtual environment or pip step is needed.

The extension checks the loopback address on port 8080. If the connection
is refused it tries 18080. For another address, or if both ports are in use,
set `SPEC_SLICES_URL` in the agent environment to the intended loopback
server. Model detection identifies the server model. When the agent uses a
different provider, the measured tokens may not reflect its context.

## How to use

### Upgrade an existing installation

From the target project root, replace the installed extension with the
published release. Save any local edits to the installed extension first.
Confirm the download when prompted.

```sh
specify extension add --force --from https://github.com/claytonfraga/spec-slices/releases/download/v0.2.3/spec-slices-0.2.3.zip
specify extension info spec-slices
```

### Divide existing documents from a terminal

Start in the target project root. The first line sets a shell variable
silently. The second line starts the review. The last line displays the
captured menu. No agent prompt is required.

```sh
SLICES=.specify/extensions/spec-slices/scripts/slices.py
MENU=$(python3 "$SLICES" --review)
printf '%s\n' "$MENU" | python3 -m json.tool
```

If feature selection is ambiguous, use the directory name under `specs/`.
For example, in a workspace with `specs/001-adaptive-slices/`, replace the
second line above with the following command.

```sh
MENU=$(python3 "$SLICES" --review --feature 001-adaptive-slices)
```

Progress appears on standard error even while the shell captures the
JSON. The console reports the model, window, files processed and page
count. A successful run ends with `Done`. Stop on errors and resolve them
before proceeding. The original documents remain unchanged. The generated
Markdown files are in `.specify/.spec-slices/objects/`.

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

### Continue with Spec Kit

Continue with your normal Spec Kit commands. Installation registers
`speckit.spec-slices.sync` as a required hook after specify, clarify, plan,
tasks, constitution and implement, and before analyze and implement.
The agent must execute the hook instructions. Check for a refreshed
`.specify/.spec-slices/current` after a document change. A printed hook
announcement alone cannot confirm execution. For example, after generating
tasks, look for a JSON menu containing the model ID, window and page
ranges for the new tasks file. An available value of `null` means that
the client did not supply conversation usage. After an edit, get a fresh
review ID. Each ID has its own delivery record.

The review menu covers the active feature under `specs/` and shared
Markdown in `.specify/memory/`. The hook does not intercept other tools
or relax mandatory workflow checks. When a full audit is required, the
model must cover every relevant page and complete the prescribed checks.

### Check coverage before implementation

A review is a derived index. Keep the original Markdown files under version
control. Each lookup validates the current source hashes. Deleting a source
invalidates the review and can break native Spec Kit commands. Indexing a
file does not by itself send its text to the model. The agent can still open
original files directly.

An emitted page means the CLI wrote it to standard output. The record
does not tell you whether the agent read it twice, understood it, consulted
another source directly, or missed a relevant decision.

Before implementing, check the active workflow's required documents against
the review menu. For example, a task may name an import feature while a
separate research note mandates a particular parser without mentioning the
task ID. An exact lookup can find the task and miss the decision. Read the
required sources in bounded batches, record unresolved conflicts and revisit
the evidence before choosing an implementation. Refresh the review after
editing a source. Never infer that unread pages are irrelevant from a count.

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

## What the release tests establish

The [experiment record](experiments/results.md) covers ten documents.
Every original byte was recovered at both tested window limits. In a
separate targeted trial the model chose one page and correctly identified
two cancelled tasks. It was explicitly asked about those tasks. Whether
a full review preserves all correct decisions made by an unmodified
Spec Kit run with context compaction remains open.

## Verify or remove

To verify installation, run `specify extension info spec-slices` in the
target workspace. To remove the extension, run `specify extension remove spec-slices`.
The ignored `.specify/.spec-slices/` directory retains literal copies of old
documents. Remove it when no reader needs it. Protect it like the originals.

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
