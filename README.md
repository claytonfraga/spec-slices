# Spec Slices

[Release 0.9.1](https://github.com/claytonfraga/spec-slices/releases/tag/v0.9.1) ·
[Spec Kit catalog](https://github.com/claytonfraga/spec-slices/releases/download/v0.9.1/catalog.json) ·
[npm](https://www.npmjs.com/package/@claytonfraga/spec-slices/v/0.9.1) ·
[Pi guide](docs/pi-workflow.md) ·
[Prompt em português](docs/pi-workflow.md#portuguese-prompt-for-pi)

Spec Slices is a Spec Kit extension that helps a large language model (LLM)
read a software specification within the context available in a session.
It works with local and hosted models. When the selected Markdown fits,
Spec Slices tells you that you can develop from the original documents.
When it exceeds the available space, the model can request linked passages
that preserve the exact wording and source identifiers.

This can be especially useful for **local inference** on a computer with
limited memory or processing capacity. A model server may be configured
with a smaller context window than the model supports. Instructions,
conversation history and tool results already occupy part of that window,
and the model needs room to respond. Reading just the relevant passages
can reduce the number of input tokens processed in a turn. It does not
expand the context window or guarantee a faster run.

For example, to check a timeout, the model can read the requirement and
the corresponding exception in the contract without loading every other
feature. The model decides which passages to follow. Spec Slices lets you
restore the original files byte for byte.

## Start in Pi

With Python 3.10 or later available as `python3`, install the package once.

```sh
pi install npm:@claytonfraga/spec-slices@0.9.1
```

Restart Pi in a trusted project, select your model and run `/slice-assess`.
Pi supplies session measurements to the extension. Use `/slice-budget explain`
to inspect the window, usage and response reserve. For a unit with approved
local checks, use `/slice-verify T003.1` with its actual identifier.

## Start in a Spec Kit project

Spec Kit 1.4.9 or later installs the project commands and hooks separately
from the Pi package. From the project root, install the extension and check
the active specification without changing it.

```sh
specify extension add --from https://github.com/claytonfraga/spec-slices/releases/download/v0.9.1/spec-slices-0.9.1.zip
SLICES=.specify/extensions/spec-slices/scripts/slices.py
python3 -B "$SLICES" --assess
```

The sync hook includes this assessment. If several features exist, select
one with `--feature`. Spec Slices also reads TLC specifications under
`.specs/features/`. For a standalone shell, see
[how to supply session measurements](docs/reference.md#codex-and-other-harnesses).

## Interpret the result

| Status | What to do |
| --- | --- |
| `fits` | Develop from the original documents. Spec Slices leaves their layout intact. |
| `slice` | Read selected passages. If `slice_budget` is null, even the minimum page cannot fit. Free context first. |
| `unknown` | Check the model window and current usage. Missing measurements do not establish that the text fits. |
| `empty` | Check the feature path and the Markdown files it contains. |

For example, a session with a 32,768-token window, 12,000 tokens already
used and 4,096 reserved leaves 16,672 tokens. A specification requiring
9,000 tokens including source labels fits in full. After usage increases to
24,000 tokens, the same specification exceeds the remaining 4,672 tokens.
The page limit only applies when reading individual pages. If a matching
tokenizer is unavailable, the assessment labels its UTF-8 byte estimate.

## Read a passage or inspect a task

With the Spec Kit path set above, request a page menu while retaining the
originals, or look up a task directly by its exact identifier.

```sh
python3 -B "$SLICES" --review --keep-originals
python3 -B "$SLICES" --task T003
python3 -B "$SLICES" --facts T003
```

An ordinary `--review` can convert long Markdown files into indexes and
linked parts when slicing is necessary. Keep the parts and indexes together.
Use `--restore` before running tools that require complete source files.

The model interprets dependencies and decides how to work. Spec Slices
reports source declarations, preserves identifiers and verifies approved
checks on request. A context fit says nothing about requirement completeness
or acceptance. Inspect the evidence for each applicable criterion.

## Documentation

- [Install, upgrade and migrate existing commands](docs/reference.md#migration-and-task-access)
- [Configure token budgets for local or hosted inference](docs/reference.md#context-budget)
- [Read TLC specifications](docs/reference.md#slice-tlc-specifications)
- [Verify units and evidence](docs/reference.md#structured-unit-verification)
- [Restore documents and remove the extension](docs/reference.md#remove-the-extension)
- [Tests, limitations and further reading](docs/reference.md#what-the-tests-establish)

[Clayton Vieira Fraga Filho](https://github.com/claytonfraga) ·
[MIT License](https://github.com/claytonfraga/spec-slices/blob/v0.9.1/LICENSE)
