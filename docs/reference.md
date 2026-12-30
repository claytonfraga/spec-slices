# Spec Slices reference

[Quick start](https://github.com/claytonfraga/spec-slices/blob/v0.9.1/README.md) · [Pi guide](https://github.com/claytonfraga/spec-slices/blob/v0.9.1/docs/pi-workflow.md)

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

## Start with a read-only assessment

After installing the extension, run these commands from the workspace root.
An integrated host can supply context automatically. For a standalone shell
see [context discovery](#codex-and-other-harnesses).

```sh
SLICES=.specify/extensions/spec-slices/scripts/slices.py
python3 -B "$SLICES" --assess
```

The Spec Kit sync command uses `--review`, which includes this assessment.
For a trusted Pi session use `/slice-assess`. No separate planning step is
required. Relay the result to the user before requesting pages.

| Status | Meaning and behavior of `--review` |
|---|---|
| `fits` | The complete selected text fits the measured reading allowance. Develop without slicing. No index, parts or review cache are created. |
| `slice` | The text exceeds the allowance. The review builds pages if the minimum page fits. With `slice_budget: null` it leaves the files untouched. |
| `unknown` | Window or current usage is unavailable. Check the host measurement and try again. No files change. |
| `empty` | No nonblank feature Markdown was found. Select the intended feature. |

For example, a 32,768-token session with 12,000 tokens used and 4,096
reserved leaves 16,672 tokens. A specification costing 9,000 tokens
including source labels fits even if one page is limited to 983 tokens.
After usage grows to 24,000 tokens the same documents need paging.
The comparison requires a positive gap after adding the estimated document
cost, usage and reserve. It includes shared Markdown in the active scope,
counts each logically restored file once and ignores generated navigation.
The byte counter is an estimate. Results apply only to the measured turn.
The assessment does not certify completeness, correctness or acceptance.

If the documents already have managed parts, a fit leaves them intact.
Use `--restore` to reassemble them. For an explicit page menu with a known
model and window, use `--review --force-slices --keep-originals`.
This option still checks the budget. Omit `--keep-originals` only if you
want to convert oversized Spec Kit documents into editable parts.

## Migration and task access

If you are migrating from a release with execution management, update your scripts. The host and model decide
order, concurrency and continuation. Replace scripted queue calls, worker
reservations and `--task resume` with direct document access. Existing
project policies remain in place for the host to interpret. Old indexes
can be read and restored. A global package upgrade does not change a
project-local Spec Kit copy.

```sh
python3 -B "$SLICES" --task T010
python3 -B "$SLICES" --task T010.1
python3 -B "$SLICES" --facts T010
```

The first two commands read an exact task or unit. A unit includes the
original task, action, check and source paths. Configure optional units
in the feature's `task-units.json`, for example
`{"T010":[["Check exports","Verify every row against the source"]]}`.
Tagged acceptance scenarios can also supply units. When a task exceeds
its budget, use the review pages for the complete text.

`--facts` reports the checkbox marker and explicit declarations with their
sources, including standalone `Depends on:` or `Depende de:` fields, TLC
fields and relevant entries in existing JSON manifests. It does not
infer relationships from prose, select work or enforce order. An empty
result leaves independence unresolved. Read the source, contracts and
acceptance criteria to distinguish implementation and integration needs.

Spec Slices 0.9.1 applies the bundled requirements policy by default in
Spec Kit and Pi. It keeps existing project Markdown and identifiers, links
observable acceptance criteria to sources and evidence, and checks objective
readiness and completion. The policy works offline from the installed
package. Automated acceptance is the default. A project can select
`preferred` or `not-required` when expert observation is justified.

## Slice TLC specifications

Spec Slices discovers [TLC Spec-Driven Development](https://agent-skills.techleads.club/skills/tlc-spec-driven/)
features in `.specs/features/NAME/`. Use the same CLI, context discovery,
token budgets, block boundaries, hashes, page selectors and round-trip checks
as for Spec Kit. A TLC slice is a work item. It can span several context
pages without becoming several work items.

```sh
SLICES=.specify/extensions/spec-slices/scripts/slices.py
python3 -B "$SLICES" --review --feature .specs/features/billing
python3 -B "$SLICES" --task S1 --feature .specs/features/billing
```

Use an installed script path if the project has no Spec Kit installation.
A unique feature can be selected by name. If two profiles have the same
feature name, use the full relative path, such as `specs/billing`.
A selected TLC review includes the feature Markdown and optional
`.specs/STATE.md`. Its pages live in the private Spec Slices cache.
Native documents remain unchanged so TLC validators can read them directly.
Use the returned review ID with `--map`, `--page` or `--status`. The
`--restore` command has nothing to reconstruct for this profile.

The TLC 5.1 list form `- [ ] **S1** Record a payment - BILL-01..03`
retains the checkbox, ID, range and indented details. The task packet
links checks that explicitly name the requirement, with source lines for
their proof declarations. Unlinked checks stay available through the review.
Legacy S and T headings can be read by ID. Headings alone have no reliable
closure state and remain pending. Review their native evidence before
development. Use `--facts` to inspect explicit Depends on fields. Missing tasks do not prevent reviewing a specification before planning.

The adapter neither executes native Build, Run or Proof text nor grants
approval. Follow native approval, revision, evidence and independent review
rules before execution and delivery. Locally approved `unit-checks.json`
commands are a separate, opt-in facility. TLC tooling is unnecessary for
slicing and remains authoritative for native validation.

## Why divide a specification?

An implementation task may refer to a rule in the specification, a field in a
contract and an exception in the plan. Reading every document leaves less
room for the conversation, the code and the next test result. Reading only
the task risks losing the exception.

Following links between the requirement, contract and plan lets the
model check all three sources. The number of tokens saved says nothing
about whether the model found the exception.

### Context windows in specification-driven development with LLMs

A software specification gives an agent criteria for deciding whether a
change meets a requirement. A test can pass while the change still violates
a constraint recorded elsewhere. ArchCode uses functional and non-functional
requirements to generate code and tests (Han et al., 2024). ChatDev studies
how agents exchange information across design, coding and testing
(Qian et al., 2024). In a Spec Kit workflow, each of those steps can call for
a different passage from the same specification.

A large language model (LLM) has a context window measured in tokens. The
input, conversation history and generated response share that capacity.
Even when the input fits, the position of a fact can affect whether the
model uses it. Liu et al. (2024) observed lower accuracy when relevant
evidence appeared in the middle of the input in their retrieval tasks.
Hsieh et al. (2024) linked this pattern to an attention bias toward the
beginning and end of the sequence in the models they studied.

LLMLingua reduces prompt length by selecting tokens to retain
(Jiang et al., 2023). Spec Slices changes how the agent accesses the
document. A page preserves the original wording, and the agent can request
another page when a decision depends on an exception. The hypothesis is
that this access pattern can preserve correct findings when the client
would otherwise compact its history. A missed exception is evidence
against preservation even when the resulting prompt uses fewer tokens.

### Local LLMs, open-weight models and digital sovereignty

Running an open-weight model on hardware under your control lets you choose
where inference takes place, subject to the model license. Memory limits
still constrain deployment. FlexGen distributes model data and computation
across GPU, CPU and disk (Sheng et al., 2023). During generation, a transformer can reuse attention keys and values
stored in a [key–value (KV) cache](https://huggingface.co/docs/transformers/en/kv_cache).
With a growing cache, longer sequences generally require more memory
(Kwon et al., 2023). A server that preallocates the cache may keep the
same amount of GPU memory reserved even when a prompt is shorter.

Spec Slices uses the context window reported for the session and any
lower client limit. It measures the reading allowance in tokens, without
inferring it from system RAM or GPU memory. Requesting many separate
pages may add calls and increase total elapsed time.

Digital sovereignty concerns who can exercise control over digital
infrastructure and data (Pohle and Thiel, 2020). For a development team,
one decision is whether sending proprietary source code or requirements
to a third-party inference API is permitted. In a controlled study of 36
developers, participants using ChatGPT shared information at higher rates
than those using web search (Paz-Chen et al., 2026).

In local server mode the extension sends document text to the local tokenizer. The agent
separately determines where prompts, code and retrieved pages go for
generation. A team that requires local processing must also check the
agent's provider, tool permissions, log retention and repository access.
A local tokenizer alone cannot enforce that policy.

[Install](#install-with-spec-kit) · [Run a review](#run-a-review) · [Inspect the evidence](#what-the-tests-establish)

## What changes in your project

**A review that needs pages can change tracked files.** Save your current
work before the first review. The extension keeps elements together when
they fit the page budget. For longer elements it links the parts and
verifies that the logical content reconstructs the original bytes.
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

**Edit only the source text in the numbered parts.** Preserve the
generated index and any navigation line and blank separator at the top
of a part. Use `--restore` to recover a complete editable file. Run another
review after changes. Commit the index and all its parts together so a
fresh checkout can recover the document. The ignored local cache under
`.specify/.spec-slices/` has a different purpose. It holds review data and
may contain old text. Keep it private and out of Git.

**The model chooses which pages to request.** The extension locates
literal terms, serves the requested passages and records delivery. The
model interprets those passages, follows references and asks for additional
evidence. A lookup can miss an exception that uses different wording.

## Install with Spec Kit

### Install by name from the publisher's catalog

The [Spec Slices catalog](https://github.com/claytonfraga/spec-slices/releases/download/v0.9.1/catalog.json)
contains one pinned release and the SHA-256 digest of its ZIP. Use this
alternative to direct installation if you want Spec Kit to find the
extension by name. Review the catalog and archive first. Registering
this URL as an installation source trusts its publisher for this project.
Keep the community catalog discovery-only.

```sh
specify extension catalog add https://github.com/claytonfraga/spec-slices/releases/download/v0.9.1/catalog.json --name spec-slices --priority 1 --install-allowed
specify extension search spec-slices
specify extension add spec-slices
```

Check that the search result identifies the expected publisher and version.
The catalog URL is version-specific. Future releases require a new URL.
The [npm package](https://www.npmjs.com/package/@claytonfraga/spec-slices/v/0.9.1)
uses the same slicing engine.

### Install directly from the release archive

Use Spec Kit 1.4.9 or later and Python 3.10+ available as `python3`. The
release includes the Markdown parser and its dependencies. From the root of
the target Spec Kit project, run the installation command and confirm the
source when prompted.

```sh
specify extension add --from https://github.com/claytonfraga/spec-slices/releases/download/v0.9.1/spec-slices-0.9.1.zip
specify extension info spec-slices
```

Local server mode requires a trusted single-model llama-server offering
`/v1/models`, `/props` and `/tokenize`. The extension uses these routes for
metadata and token counts. It does not request generated answers. Outside a host session, set
`SPEC_SLICES_URL` in the agent environment to choose a specific server.

```sh
export SPEC_SLICES_URL=http://127.0.0.1:18080
```

### Codex and other harnesses

For a context diagnostic, run `python3 -B .specify/extensions/spec-slices/scripts/slices.py --budget --explain`. Check the model, harness, effective window, measured usage,
reserve, counter and limiting factor. Remove the legacy project `limit` or
select `{"budget":{"mode":"percent"}}` for proportional pages.

Codex CLI sessions are detected by `CODEX_THREAD_ID` or `CODEX_SESSION_ID`.
The CLI scans the matching rollout in `$CODEX_HOME/sessions` (default
`~/.codex/sessions`) for model and token metadata. It uses the effective
window and last request total, which can lag new messages. Cumulative billing
totals would overstate occupancy. Missing measurements produce an unknown assessment. No transcript text is copied into the index or sent to a provider.
An active Codex session takes precedence over a standalone server URL.

Any local or hosted model can provide a fresh snapshot for each invocation.
For example, a host with a 64K window can run

```sh
SPEC_SLICES_CONTEXT='{"harness":"editor","model":"example","window":65536,"used":18000,"output":4096,"reserve":8192}' \
  python3 -B .specify/extensions/spec-slices/scripts/slices.py --budget --explain
```

For a long-running integration, point `SPEC_SLICES_CONTEXT_FILE` at an
absolute, session-specific JSON path instead. Have the host atomically update
the file before each call and on model changes. The CLI rereads the metadata
before publishing. Model IDs are opaque. Claude, Gemini or any other host can
supply this same object without adding provider-specific code. A shell
without an adapter can pass `--model ID --window N --used N`.

Only `model` and `window` are required. Omit unknown usage to keep available
context unknown. An explicit usage figure can raise the measured occupancy.
The larger of the host reserve and output plus safety margin
sets a floor. Live Pi and Codex sessions take precedence over generic snapshots.
Pi records its inherited Codex thread so a nested session can select its own
model. The active session takes precedence over static settings, `--url` and `SPEC_SLICES_URL`. For local llama.cpp models
a host can include `tokenizer_url` in its snapshot. The CLI verifies the
model identity and respects both limits. It never probes default ports.
Missing context stops slicing. Offline operations remain available.
Local inference uses the selected endpoint for the tokenizer.

For sessions without a server, set `SPEC_SLICES_TOKENIZER_FILE` to the
matching local Hugging Face tokenizer.json and install the optional Python
`tokenizers` package. Padding and truncation are disabled. Without this file,
`utf8-bytes-estimate` charges one token per UTF-8 byte. This estimate can
produce smaller pages and cannot guarantee exact counts for arbitrary
tokenizers. No remote tokenization request or model download is made.
Refresh a review after switching model, window or tokenizer.

The versioned installation URL pins this release. Check the installed scripts
and Pi adapter against their release or Git revision when troubleshooting.

### Context budget

Run `/slice-budget` in a trusted Pi project, or `/slice-budget explain` for
the policy and limiting factor. Outside Pi, use
`python3 "$SLICES" --budget --explain --used 12000`. These commands inspect
metadata without starting generation or modifying project documents.

Existing projects with `limit` keep fixed mode. To opt in, merge the following
keys into `.specify/spec-slices.json`. An explicit mode takes precedence over
a stored limit. Where supported, `--limit N` selects fixed mode for one call.

```json
{
  "harness": "pi",
  "task_pages": true,
  "budget": {
    "mode": "percent",
    "slice_ratio": 0.03,
    "min_slice_tokens": 600,
    "max_slice_tokens": 2400,
    "reserve_ratio": 0.15,
    "min_reserve_tokens": 1024,
    "max_reserve_tokens": 4096,
    "safety_margin_tokens": 2048
  }
}
```

With neither a limit nor a mode, percentage mode uses the defaults above.
Both ratios must be positive and sum to less than one. Bounds are positive
integers with minimum at most maximum. See the [configuration schema](https://github.com/claytonfraga/spec-slices/blob/main/extension/spec-slices.schema.json).
Fixed mode defaults to 1,800 tokens and reserves the Pi floor or, without
Pi, one third of the effective window.

For llama-server, the CLI checks the selected model via `/v1/models`. In llama-server,
`/props.default_generation_settings.n_ctx` already describes one slot.
Dividing again by `total_slots` would undercount capacity. The smaller
of the slot and client limits determines the effective window. Neither
training length nor free memory sets this value.

| Effective tokens | Default slice | Slice at 10% | Default reserve before Pi floor |
|---:|---:|---:|---:|
| 4,096 | 600 | 600 | 1,024 |
| 16,384 | 600 | 1,638 | 2,457 |
| 32,768 | 983 | 2,400 | 4,096 |
| 131,072 | 2,400 | 2,400 | 4,096 |

Each fraction is rounded down and bounded. The Pi floor is the larger of
the reported compaction reserve and maximum output plus the safety margin.
It can exceed the percentage ceiling, even with an explicit `--reserve`.
For example, 32,768 output tokens require at least 34,816 reserved tokens
with the default margin. A slice shrinks to fit after usage, reserve and
a one-token gap. Percentage mode fails below its minimum. Fixed mode can
shrink to one token. Unknown usage appears as null, so the result is only
an upper bound until Pi reports usage or you supply `--used`.

Budget diagnostics go to stderr unless quiet. Use `--budget` for JSON in
either mode. Percentage reviews include budget metadata. Compact task packets can omit it. Raw
page reads and legacy task packets retain their format. Labels and task
metadata count toward the ceiling. A larger ceiling can increase total
reading cost. See the [synthetic retrieval example](https://github.com/claytonfraga/spec-slices/blob/main/experiments/hybrid-budget.md).


## Structured unit verification

The optional `unit-checks.json` maps task or unit IDs to reviewed commands.
Inspect the plan using `--check-plan`, approve its exact digest with
`--approve-checks SHA256`, then use `--verify-unit T010.1` or the typed
gate below. Only approve trusted commands. A changed plan requires a new
review. A task read never runs these commands or changes a checkbox.

| Field in `specs/<feature>/unit-checks.json` | Meaning |
|---|---|
| Top-level key | A unit ID such as `T010.1`, or an unsplit task ID for manual verification. Each key maps to one to eight commands in execution order. |
| `id` | Unique per unit. Use 1–64 letters from the English alphabet, digits, hyphens or underscores. |
| `argv` | Array of strings starting with the executable. The runner passes arguments directly, so shell pipes and redirects are not interpreted. |
| `cwd` | Optional project-relative working directory. Defaults to the project root. |
| `inputs` | Optional list of project-relative files checked for changes during execution. Paths are relative to the project root even when `cwd` differs. |
| `timeout` | Integer seconds per command, default 30. The sum per unit cannot exceed 300. |

The file limit is 64 KiB. Checks run sequentially. The first failure skips
remaining commands. Inspect `status`, each `exit_code` and the full logs
linked by the receipt. The summary recognizes selected test output from
the last 32 KiB of each log. A missing summary can mean the tool uses a
different output format. Receipts and logs live under
`$XDG_STATE_HOME/spec-slices-verification` or
`~/.local/state/spec-slices-verification` by default.

## Evaluate a typed evidence gate offline

Declare a typed check in the approved unit plan when a successful process
alone does not establish the expected evidence. Example for a split task:

~~~json
{
  "T010.1": [
    {
      "id": "export-complete",
      "argv": ["node", "node_modules/@playwright/test/cli.js", "test"],
      "cwd": "acceptance",
      "inputs": [
        "acceptance/playwright.config.ts",
        "acceptance/export.spec.ts",
        "acceptance/package-lock.json",
        "src/export.ts"
      ],
      "timeout": 120,
      "criterion": {
        "id": "FR-001",
        "source": "specs/001-demo/spec.md",
        "text": "- FR-001: Export every selected row."
      },
      "junit": {
        "required_cases": [
          "export.spec.ts#[chromium-light] exports every selected row",
          "export.spec.ts#[firefox-dark] exports every selected row"
        ],
        "min_passed": 2
      }
    }
  ]
}
~~~

Adapt the literal source line, command and input paths to the project. The
criterion line must occur exactly once in the losslessly reconstructed Markdown.
A typed check requires at least one explicit input. Declare every file that
can materially change that verification, including the test and runner
configuration. An undeclared dependency is outside the receipt's validity
scope.

Configure the verified command to write its report to the fresh absolute
**SPEC_SLICES_GATE_JUNIT** path supplied to that invocation. For Playwright,
this can be a JUnit reporter in **playwright.config.ts**:

~~~typescript
reporter: [
  ["junit", {
    outputFile: process.env.SPEC_SLICES_GATE_JUNIT ?? "results.junit.xml",
    includeProjectInTestName: true,
  }],
],
retries: 0,
~~~

A required key is the emitted JUnit **classname#name** pair. With Playwright
1.66.1 and **includeProjectInTestName**, the emitted case name includes the
project in brackets. Inspect a real report when choosing selectors. Another
runner can export or merge reports in its approved command, provided the
result is generated from that invocation. The gate supports UTF-8 JUnit
suites up to 2 MiB. Identifiers must be unique. Skips, missing cases, failed
cases, inconsistent suite counts and ambiguous report structures cannot
satisfy the corresponding criteria. If a runner hides retries in the
export, disable retries or choose an export that exposes them.

Approve the inspected plan in the active checkout, then run the gate:

~~~sh
python3 "$SLICES" --check-plan
python3 "$SLICES" --approve-checks SHA256_FROM_THE_REVIEWED_PLAN
python3 "$SLICES" --gate-unit T010.1
python3 "$SLICES" --gate-unit T010.1 --receipt ID_FROM_GATE_RESULT
~~~

For CI, pin the reviewed plan hash in trusted workflow configuration and
use the exit status and versioned JSON. Review changes to the plan and its
command inputs in the same way as changes to other CI scripts. Receipts
stay in private local state scoped to the checkout. Revalidation checks the
same criterion, plan and declared inputs against the saved report, retaining
both the original and current Git revisions. It permits unrelated changes
and runs no checks. A later verification invalidates the previous receipt for that unit. The receipt and
the report are mutable by processes
with the same local account. They are verification records within that
trust boundary. Cryptographic attestation and the tests' coverage of the
domain remain separate concerns.

| Gate exit | Interpretation |
|---|---|
| 0 | All configured checks and assertions passed. |
| 1 | A command or JUnit check failed, timed out or could not be launched. |
| 2 | Invalid or unapproved plan, invalid receipt or CLI misuse. |
| 3 | Missing or incomplete typed checks or evidence. |
| 4 | Receipt became stale or its inputs changed during verification. |

A gate covers the declared unit and its specified evidence. Verify the
remaining criteria separately. See the [evidence comparison](https://github.com/claytonfraga/spec-slices/blob/v0.9.1/experiments/evidence-gate.md).

## How to use

**A sync that publishes indexes changes tracked Markdown files.** Start with a saved
baseline. Keep the entire generated directory, including the hidden
`.spec-slices` ownership file in each part folder. Commit it together
with the corresponding index. Do not run concurrent edits during a
conversion. Each document is staged separately. After an interrupted
workspace operation, inspect the Git changes before continuing.

### Run a review

Installation registers the workflow commands. After installation or
upgrade, reload the client so it can discover them. With the Spec Kit integration for Pi installed in the project, use the
following Spec Kit prompt. The standalone Pi package provides
`/slice-assess` for the read-only assessment.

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

Progress goes to standard error. When the result has a review ID, the JSON menu identifies the review and
maps logical document paths to page ranges. Stop if the command fails.
The Spec Kit review covers the active feature and shared Markdown in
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

With the Spec Kit integration for Pi installed in the project, run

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
again to assess the updated layout. For workflows that need the original
layout throughout, start with intact or restored documents and use

```sh
MENU=$(python3 "$SLICES" --review --keep-originals)
```

Use this option on each compatibility review. It does not restore an
existing indexed layout. An ordinary review can split documents again.
When committing a restored layout, stage the restored documents and removed
parts together. Review the staged diff before committing either layout.

### Find a reference, read a page and check delivery

Use a menu containing a review ID. This example looks up T010 and prints its page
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
- `--page` returns a source label and exact page content. Follow links to
  complete relevant elements before checking preambles, exceptions,
  cancellations and cross-file references.
- `--status` lists pages emitted and remaining for the review. Delivery
  does not prove that the model understood or applied a rule.

Keep the same model, tokenizer and effective window during a review. Request a new
menu if sources or settings change. Resolve errors before relying on a
partial review. Older scripts can still use `--find KEY` and
`--find KEY --read LIMIT` for standalone literal selection.

### Read a complete element

A review uses Markdown structure to keep headings with their sections
and group scenarios with their conditions when the allowance permits.
If a section exceeds the limit, the planner considers its smaller units.
If a single block still exceeds the allowance, it prefers line endings,
then whitespace, then Unicode character boundaries. It preserves CRLF.
A long table or code block may render incompletely on one page. Restore
the document for tools that need a complete table or code fence.

A search can land in the middle of a table, paragraph or code block.
For example, a match on page 12 may have `prev:11` and `next:13` in its
source label. Request each linked page with the same review ID.

```sh
python3 "$SLICES" --page 11 --review-id "$ID"
python3 "$SLICES" --page 13 --review-id "$ID"
```

Follow remaining continuation labels in both directions until the
selected element is complete. Track pages already read to avoid loops.
Read the passages in source order, without the generated labels. Check
the current budget before each request. If a part is unavailable, identify
the gap and keep the affected decision pending.

When reading indexed Markdown directly, use the **Prev** and **Next**
links at the top of each linked part. They are relative to that document's
part directory. Page numbers in a review span multiple files and may
differ from the part numbers. Navigation has a cost in the page budget.
The CLI measures the labelled page and the editable part with its
navigation separately against the same ceiling. The logical source,
task positions and hashes exclude generated links.
Use `--restore` instead of concatenating files yourself.

Documents with continuation links use v2 indexes. This release also reads
v1 indexes. Restore with a compatible version before switching to an older
reader. If navigation has been changed or removed, recover the generated
lines from a known good copy while preserving edits to the source.

The active model checks whether the combined text preserves the intended
scope, conditions, exceptions and expected outcomes. For example, a table
row may depend on a unit in its header and a qualification immediately
after the table. Follow those references even when the continuation ends.
The CLI verifies structure and bytes. The active model determines what
the passage means for the current task.

With standalone `--find KEY --read LIMIT`, labels such as `prev:end=200`
and `next:start=600` identify adjacent byte boundaries. Use `--review`
and `--map` to get numbered pages and follow a continuation. A single
task response still has its own budget. If it exceeds that budget, use
the review to inspect its full content before selecting a smaller unit.

### Verify workflow delivery

The Spec Slices extension registers restore before implementation and
analysis, and hooks that apply the requirements policy after constitution,
specification, clarification, planning, tasks, checklist and implementation.
It also runs a read-only policy assessment after analysis. The post-analysis
hook checks claims against requirements and evidence, uses `--keep-originals`
and reports mismatches. The host must execute the registered commands. A
printed hook announcement alone cannot confirm execution. After a document change, check
for an assessment and, when needed, a menu for the current sources. Each review ID
has its own delivery record. A stale ID must be replaced after a source change.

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

Use `--limit` with `--review` or `--task` to set the allowance for a single page or task response. Supply
current usage only when the client can report it reliably.

```sh
python3 "$SLICES" --review --model example --window 32768 --used 20000 --reserve 8192 --limit 1800
```

The example leaves 4,576 tokens at inventory time. Each page has a target
limit of 1,800 tokens including source labels. Agent formatting, tool
results and later messages consume additional space. Recheck the budget
as the conversation grows. Pass an updated `--used N` on each page request when available. If usage is unknown, a successful read cannot
guarantee that the conversation will fit. Use `--model` to require a
specific model ID. If the allowance cannot fit the required labels,
navigation and source content, resolve the budget constraint before
continuing.

## What the tests establish

The suite exercises small and oversized inputs, changed sources, concurrent
reads, missing measurements, exact task lookup, reversible Markdown and
verified test reports. The [experiment guide](https://github.com/claytonfraga/spec-slices/blob/v0.9.1/experiments/README.md)
describes offline replication. Host integration tests use disposable
projects. They do not establish model accuracy across providers.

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

See [Contributing an experiment](https://github.com/claytonfraga/spec-slices/blob/v0.9.1/experiments/CONTRIBUTING.md) for a
reproducible example and an evidence template. Contributors working from
a source checkout can run these checks from the extension directory after
installing the packages in requirements.txt.

```sh
python3 -m unittest discover -s tests
node --test tests/pi.test.mjs  # Node 24+ for the Pi adapter
python3 tests/corpus.py
python3 tests/portability.py
sh tests/matrix.sh
```

The matrix checks registration and removal for Codex, Claude Code,
Antigravity and Pi configurations. Live agent behavior and end-to-end
token savings require [paired acceptance tests](https://github.com/claytonfraga/spec-slices/blob/v0.9.1/specs/001-adaptive-slices/acceptance.md).

## Executable Gherkin with Playwright-BDD

Initialize once from the project root with Node 24. With the npm
package installed in your Pi profile, run the first command below.
For Spec Kit use `node .specify/extensions/spec-slices/bdd/init.mjs` instead.
The starter refuses to overwrite an existing `acceptance/` directory.

```sh
node "${PI_CODING_AGENT_DIR:-$HOME/.pi/agent}/npm/node_modules/@claytonfraga/spec-slices/extension/bdd/init.mjs"
cd acceptance
npm ci
npx playwright install chromium firefox
```

Read `acceptance/steps/web.ts` and use its expressions in a tagged
feature under the project's `specs/` tree. For example, create
`specs/001-library/search.feature` for an app with the following controls.

```gherkin
# language: pt
Funcionalidade: Consulta
  @US1-C01
  Cenário: Consultar um livro
    Dado que estou na página "/"
    Quando preencho o campo "Título" com "Dom Casmurro"
    E aciono o botão "Buscar"
    Então devo ver o texto "Machado de Assis"
```

Run these commands from `acceptance/` with the isolated application
listening at your test URL. The starter does not provision services or data.

```sh
npm run check
export BDD_BASE_URL=http://127.0.0.1:4173
npm test -- --grep '@US1-C01(?![\w-])'
npm test
npx playwright show-report
```

Mark the task with `[US1]` and `BDD` or `E2E`. Spec Slices finds the
tagged units. Playwright-BDD generates the tests and fails on missing
definitions. The check only lists tests. Execution produces step screenshots,
`results.json` and `playwright-report/index.html`. A focused run helps
diagnose a scenario. Run the full suite before accepting a story.

Reuse existing phrases for new scenarios. For a new domain operation,
add a parameterized step under `acceptance/steps/` once. Keep selectors
and fixture setup there. Never edit generated test files.

## Releasing for Spec Kit and Pi

Open a release PR with matching versions in `extension/extension.yml`,
`package.json` and `CITATION.cff`, plus a changelog entry. After it passes
CI and lands on `main`, push an annotated `v<version>` Git tag. GitHub Actions
reruns the tests, builds both the Spec Kit ZIP and the Pi npm tarball, and
attaches them to the GitHub release. The tagged Git source is installable by Pi.

The [release workflow](https://github.com/claytonfraga/spec-slices/blob/v0.9.1/.github/workflows/release.yml) tests the bundled
starter in Chromium and Firefox and checks that an undefined step fails
generation. On a release tag, `NPM_PUBLISH_ENABLED=true` enables public
npm publication with provenance. The trusted publisher for
`@claytonfraga/spec-slices` authorizes `claytonfraga/spec-slices` and
`release.yml` through short-lived GitHub OIDC credentials.

The release workflow publishes under `latest`. Confirm the intended default
separately with `npm dist-tag ls @claytonfraga/spec-slices`. Check the
GitHub release assets and query the exact version on npm.
If npm publication alone failed, dispatch the workflow on the same tag with
`publish_npm=true` after confirming that version is absent. Published versions
cannot be replaced. The `pi-package` keyword makes the public package eligible
for the [Pi gallery](https://pi.dev/packages). See
[npm trusted publishing](https://docs.npmjs.com/trusted-publishers/).

## Authorship and citation

Spec Slices was created by [Clayton Vieira Fraga Filho](https://github.com/claytonfraga).
Use the [citation metadata](https://github.com/claytonfraga/spec-slices/blob/v0.9.1/CITATION.cff) to cite the software. When reporting an experiment, include the exact release or commit you tested.

## License

Spec Slices uses the [MIT License](https://github.com/claytonfraga/spec-slices/blob/v0.9.1/LICENSE), the same license as
[GitHub Spec Kit](https://github.com/github/spec-kit/blob/main/LICENSE).
The license file retains the copyright notice for material from Spec Kit.

## References

Han H, Kim J, Yoo J, Lee Y, Hwang S-W (2024) ArchCode: incorporating software requirements in code generation with large language models. In: Proceedings of the 62nd Annual Meeting of the Association for Computational Linguistics, vol 1. Association for Computational Linguistics, Bangkok, pp 13520–13552. <https://doi.org/10.18653/v1/2024.acl-long.730> [SciSpace](https://scispace.com/papers/archcode-incorporating-software-requirements-in-code-2s9s0eo47mur)

Hsieh C-Y, Chuang Y-S, Li C-L, Wang Z, Le L, Kumar A, Glass J, Ratner A, Lee C-Y, Krishna R, Pfister T (2024) Found in the middle: calibrating positional attention bias improves long context utilization. In: Findings of the Association for Computational Linguistics: ACL 2024. Association for Computational Linguistics, Bangkok, pp 14982–14995. <https://doi.org/10.18653/v1/2024.findings-acl.890> [SciSpace](https://scispace.com/papers/found-in-the-middle-calibrating-positional-attention-bias-15ic19b3i7)

Jiang H, Wu Q, Lin C-Y, Yang Y, Qiu L (2023) LLMLingua: compressing prompts for accelerated inference of large language models. In: Proceedings of the 2023 Conference on Empirical Methods in Natural Language Processing. Association for Computational Linguistics, Singapore, pp 13358–13376. <https://doi.org/10.18653/v1/2023.emnlp-main.825> [SciSpace](https://scispace.com/papers/llmlingua-compressing-prompts-for-accelerated-inference-of-iyuifrklx1)

Kwon W, Li Z, Zhuang S, Sheng Y, Zheng L, Yu CH, Gonzalez J, Zhang H, Stoica I (2023) Efficient memory management for large language model serving with PagedAttention. In: Proceedings of the 29th Symposium on Operating Systems Principles. ACM, New York, pp 611–626. <https://doi.org/10.1145/3600006.3613165> [SciSpace](https://scispace.com/papers/efficient-memory-management-for-large-language-model-serving-2pddu49whw)

Liu NF, Lin K, Hewitt J, Paranjape A, Bevilacqua M, Petroni F, Liang P (2024) Lost in the middle: how language models use long contexts. Trans Assoc Comput Linguist 12:157–173. <https://doi.org/10.1162/tacl_a_00638> [SciSpace](https://scispace.com/papers/lost-in-the-middle-how-language-models-use-long-contexts-30zo74j48w)

Paz-Chen M, Lanir J, Ayalon O (2026) Google it or ask ChatGPT? Impact of software developers' information search practices on organisational information security. Behav Inf Technol 45(20):4964–4990. <https://doi.org/10.1080/0144929X.2026.2654495> [SciSpace](https://scispace.com/papers/google-it-or-ask-chatgpt-impact-of-software-developers-1gk7ikga3dff)

Pohle J, Thiel T (2020) Digital sovereignty. Internet Policy Rev 9(4):1–19. <https://doi.org/10.14763/2020.4.1532> [SciSpace](https://scispace.com/papers/digital-sovereignty-hpi38iylbokg)

Qian C, Liu W, Liu H, Chen N, Dang Y, Li J, Yang C, Chen W, Su Y, Cong X, Xu J, Li D, Liu Z, Sun M (2024) ChatDev: communicative agents for software development. In: Proceedings of the 62nd Annual Meeting of the Association for Computational Linguistics, vol 1. Association for Computational Linguistics, Bangkok, pp 15174–15186. <https://doi.org/10.18653/v1/2024.acl-long.810> [SciSpace](https://scispace.com/papers/chatdev-communicative-agents-for-software-development-28hnwafczgxf)

Sheng Y, Zheng L, Yuan B, Li Z, Ryabinin M, Chen B, Liang P, Ré C, Stoica I, Zhang C (2023) FlexGen: high-throughput generative inference of large language models with a single GPU. In: Proceedings of the 40th International Conference on Machine Learning. Proc Mach Learn Res 202:31094–31116. <https://proceedings.mlr.press/v202/sheng23a.html> [SciSpace](https://scispace.com/papers/flexgen-high-throughput-generative-inference-of-large-2z6xqnsn)
