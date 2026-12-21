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

Spec Slices is an experimental GitHub Spec Kit extension. It keeps the original
Markdown files in place, writes smaller files at Markdown block boundaries and
checks that joining them restores every byte. An index maps each part to the
source path, byte range, digest and token count. Identical parts share storage.

The extension uses standard Spec Kit commands and hooks. It has no dependency
on a particular coding agent, project vocabulary or programming language.
The current token counter requires a trusted local, single-model llama-server
with HTTP access to /v1/models, /props and /tokenize. It does not generate
answers. The server reports its capacity. Only the client knows how much
of its conversation is already in use. Missing usage appears as null.

## Install once per workspace

Use Python 3.10 or later, a GitHub account with access to this repository and
a project initialized with GitHub Spec Kit. The tested CLI version is 1.4.9.
Run the following from the target project root in a POSIX shell. If you
already have the repository, point SRC to that checkout and skip the clone.

```sh
SRC="$HOME/projetos/spec-slices"
git clone git@github.com:claytonfraga/spec-slices.git "$SRC"
python3 -m venv "$SRC/.venv"
. "$SRC/.venv/bin/activate"
python3 -m pip install -r "$SRC/extension/requirements.txt"
specify extension add --dev "$SRC/extension"
specify extension info spec-slices
export SPEC_SLICES_URL=http://127.0.0.1:8080
```

Change the port to match your server. Launch or restart the agent with this
Python environment and URL available to its shell. The repository contains
its own development specification. Install the **extension/** directory only.

## Use your usual Spec Kit workflow

Continue with your normal Spec Kit commands. Installation registers
`speckit.spec-slices.sync` as a required hook after specify, clarify, plan,
tasks, constitution and implement, and before analyze and implement.
The agent must execute the hook instructions. Check for a refreshed
`.specify/.spec-slices/current` after a document change. A printed hook
announcement alone cannot confirm execution.

The extension scans Markdown under specs/ and .specify/memory/. It does not
override required full-document reads or intercept other tools. If your
client skips hooks, run the first command below explicitly in your workflow.

```sh
SLICES=.specify/extensions/spec-slices/scripts/slices.py
python3 "$SLICES"
python3 "$SLICES" --find FR-001
python3 "$SLICES" --find FR-001 --read 1800
```

Replace FR-001 with a literal identifier in your project. The first command
refreshes the index. The second lists matches. The third returns all matching
parts with source labels, or refuses the selection if it exceeds 1,800 tokens.
Each command refreshes the index. Check the governing rules, exceptions and
dependencies separately. A literal search cannot establish complete coverage.

If the client exposes reliable values, pass them for the current call.

```sh
python3 "$SLICES" --window 32768 --used 20000 --reserve 8192 --find FR-001 --read 1800
```

Here the remaining budget is 4,576 tokens. The explicit 1,800-token limit
still applies. With unknown usage, a successful read cannot certify that
the conversation will fit. The limit covers returned text, including labels,
and excludes host formatting. Use --model to require a specific server ID.

By default the divider reserves one third of capacity and targets one
sixteenth of the remainder per part. A known balance of at least 128 tokens
can lower that target. Smaller balances leave the layout intact for later
reads. Tables, code blocks and complete list items can exceed the target.
The reader still enforces its limit.

## Verify or remove

Run these checks from the extension directory of the checkout.

```sh
python3 -m unittest discover -s tests
python3 tests/corpus.py
python3 tests/portability.py
sh tests/matrix.sh
```

The matrix checks registration and removal for Codex, Claude Code,
Antigravity and Pi configurations. Live agent behavior and end-to-end
token savings require [paired acceptance tests](specs/001-adaptive-slices/acceptance.md).

From the target project, run `specify extension remove spec-slices`.
The ignored .specify/.spec-slices/ directory retains literal copies of old
documents. Remove it when no reader needs it. Protect it like the originals.
