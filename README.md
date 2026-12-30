# Spec Slices

Spec Slices gives a coding agent one task at a time from Spec Kit or [TLC](#slice-tlc-specifications).
It keeps the original Markdown, identifies the next action and lets a project
associate executable checks with that action.

**Start here:** [Pi setup and full-queue prompt](docs/pi-workflow.md) ·
[Prompt em português](docs/pi-workflow.md#portuguese-prompt-for-pi) ·
[Automatic execution order](#automatic-execution-order) ·
[Verify a unit](docs/pi-workflow.md#verify-record-and-advance) ·
[Resume after a stop](docs/pi-workflow.md#resume-after-a-stop) ·
[Install Spec Kit](#install-with-spec-kit) · [BDD](#executable-gherkin-with-playwright-bdd)

| Choose a release | What you get |
|---|---|
| [0.6.15 · npm latest](https://github.com/claytonfraga/spec-slices/releases/tag/v0.6.15) | Choose eligible tasks with the active model or the deterministic scheduler. Preview migration and require verified increments in [assisted mode](#assisted-task-selection). |

For new installations use the [stable release](https://github.com/claytonfraga/spec-slices/releases/latest).

Spec Slices 0.6.15 applies the bundled requirements policy by default in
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
python3 -B "$SLICES" --task resume --feature .specs/features/billing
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
resuming. Explicit Depends on fields using S or T IDs participate in order
checks. Missing tasks do not prevent reviewing a specification before planning.

The adapter neither executes native Build, Run or Proof text nor grants
approval. Follow native approval, revision, evidence and independent review
rules before execution and delivery. Locally approved `unit-checks.json`
commands are a separate, opt-in facility. TLC tooling is unnecessary for
slicing and remains authoritative for native validation.

## Check the closure order offline

For an optional diagnostic, run the following command from the project root.
It reads the current Markdown or its linked parts without contacting a model,
executing the project's commands, writing indexes or approving any evidence.

```sh
python3 -B .specify/extensions/spec-slices/scripts/slices.py --check-order
```

Use `--feature NAME` to choose a feature. Reviews, task selection, scheduling
and index generation check the order automatically. A conflict stops publication.
Show the diagnostic to the user and ask which prerequisite should move or
which release should be classified differently. Correct the source or policy
and repeat the check. Restoration remains available. Never bypass a gate.

For example, with T001 (acceptance) before T002 (verification), this optional
`specs/<feature>/task-order.json` makes the queue impossible to close:

```json
{
  "version": 1,
  "requires": {"T001": ["T002"]},
  "gates": {"T001": {"story": "US1", "after": [], "release": ["T003"]}}
}
```

Place T002 before T001 and T003 after it. A gate waits for its `after` IDs
and ordinary tasks of its story. Mark membership with a tag such as `[US1]`
or a US1, User Story 1 or História de Usuário 1 phase heading. Explicit
tags override the phase. A declared release depends on the gate and is
excluded from that gate's inferred prerequisites. Optional `final` names
a task that waits for all gates in this file. Use `requires` for effective
dependencies inferred outside Markdown. Keep policy and external validators
in agreement. Existing feature-local `guardrail-*.json` and `*gates.json`
files with a compatible `gates` map are discovered automatically. Define
each gate once. No validator code is loaded.

Strict order is the default. Only when the host supports it, declare
`"flexible": [["T001", "T002"]]` for disjoint contiguous groups whose
members may close in any dependency-compatible order. A parallel work
marker alone does not change closure rules. Completed and cancelled rows
are excluded from pending edges. Missing IDs and cycles are errors.

The report identifies the earliest candidate and its peers before scheduling. A
`consistent` result covers the declared order only. Evidence remains
unevaluated. Without a policy, `no-policy` preserves legacy behavior.
To require a nonempty versioned policy for every feature with tasks, set
`"require_task_order": true` in `.specify/spec-slices.json`. Private rules
outside the declared inputs cannot be checked.

## How Spec Slices pulls work

Version 0.6.15 includes pull scheduling. Use the scripts and adapter from
the same release.

**One entry point is enough.** From the project root, request the current unit
with the command below. A host that supervises the queue can issue the same
request whenever it needs work. In Pi, use `/slice-continue` once for a
continuous run. You can skip the diagnostic commands entirely.

```sh
SLICES=.specify/extensions/spec-slices/scripts/slices.py
python3 -B "$SLICES" --task resume
```

### Automatic execution order

1. **Resolve the feature.** Read the native tasks or reconstruct them from
   editable parts. Validate identifiers and the declared dependency graph,
   including gates, release conditions and native TLC dependencies.
2. **Find ready work.** Exclude closed and cancelled items, unfinished
   prerequisites, declared waits and incomplete predecessor stories. Preserve
   the project's permitted order. A wait leaves the task open.
3. **Select within the permitted set.** In pull mode, consider each full
   task ID independently, including tasks from the same story. Honor
   declared priority, scopes and exclusive resources. See
   [adaptive scheduling](#adaptive-story-scheduling) for a complete example.
4. **Limit work in progress.** Account for active local reservations. A
   resume needs one worker. A batch also requires confirmed worker capacity,
   compatible context budgets and disjoint paths. Within a permitted set of
   peers, skip a conflicting candidate and try the next independent task.
5. **Return the work.** The single-worker path returns the task, its source
   and the current action and check when defined. A dispatcher receives a
   bounded plan. An identified pull can reserve one task atomically.
6. **Verify and reassess.** The host performs the work and supplies the
   verified unit and evidence on resume. Spec Slices runs applicable approved
   checks. The project closes the parent only after its criteria pass. Every
   subsequent request reads the queue again. A reservation, a stopped turn
   and a plan provide no acceptance evidence.

`--check-order` inspects declared closure constraints. Its first candidate
can differ from the admitted task. `--queue-state` reports the current
single-worker decision offline. `--schedule` and `--pull` without a worker ID
preview a batch. Each command performs its own preflight. A host should use
the returned assignment for dispatch and treat `blocked` (open work but
no current assignment) separately from `complete` (no open tasks).
An explicit `--task T010` inspects a record without authorizing execution.

### When an independent story can move ahead

Existing projects retain strict closure order by default. A contiguous
`flexible` group permits choice within that group. When the project's
dependency declarations cover the backlog, the following alternative
`task-order.json` treats document position as priority across the feature.
Choose either `mode: "pull"` or `flexible` groups.

```json
{
  "version": 1,
  "mode": "pull",
  "requires": {"T004": ["T003"]},
  "blocked": {"T001": "Storage contract under external review"},
  "gates": {"T005": {"story": "US2", "after": ["T004"]}},
  "final": "T006"
}
```

Suppose T001 heads the list, T002 and T003 are checked, and T004 implements
a browser preference in US2. A resume returns T004 immediately. T005 waits
for T004 and any other open work in US2. In pull mode T006 waits for all
ordinary tasks, gates and releases, including T001. Remove the T001 wait
when the review ends. A task depending on T001 stays ineligible throughout
the wait. Declare real dependencies explicitly. The planner cannot determine
from prose whether two features share a business rule or query an external
issue tracker. It never rewrites priorities, checks boxes or edits policies.

## Quick start with Pi

From a project with a task list and a configured model, install the
default release once and start Pi.

```sh
pi install npm:@claytonfraga/spec-slices@0.6.15
pi list
pi
```

In a trusted Pi project, run `/slice-continue` to authorize a continuous
queue run. The equivalent ordinary message is:

```text
Spec Slices: continue until the queue is complete.
```

After a turn ends, the adapter reads the queue again and continues with
eligible work. Use `/slice-stop` to cancel future continuations or Escape
to interrupt the active run. The adapter permits one follow-up without a
task closure or newly verified unit and then pauses if the queue still shows no progress.
See the [Pi walkthrough](docs/pi-workflow.md#one-prompt-for-the-whole-queue)
for blocked work, approvals and recovery. `/slice-run` requests a single
scheduled increment.

Any host can inspect the default queue offline with
`python3 "$SLICES" --queue-state` and optionally `--feature specs/NAME`.
It returns `status`, `scope`, `open`, `next` and `eligible`. This command
evaluates dependency order and checkbox state. Evidence remains the
responsibility of the configured checks. A lifecycle adapter uses the
result to decide whether to continue an authorized run.

## Which command should I use?

The following table describes 0.6.15. The `/speckit.*` commands require the
project's Spec Kit integration. The Pi adapter supplies `/slice-verify`, `/slice-run`, `/slice-continue`, `/slice-stop` and the model tool
`spec_slices_resume` for structured recovery during queue work.

| Goal | Pi command | What changes |
|---|---|---|
| Start with the first open unit | `/speckit.spec-slices.task resume` | Retrieves the task, first action and check when defined |
| Run approved checks on demand | `/slice-verify T010.1` | Shows the structured result and local log paths for that unit |
| Supervise a queue until completion or pause | `/slice-continue` | Advances through eligible tasks after normal turn stops |
| End automatic continuation | `/slice-stop` | Cancels future autonomous turns |
| Schedule one increment | `/slice-run` | May dispatch workers when capacity and task isolation permit |
| Refresh the review after editing a document | `/speckit.spec-slices.sync` | Rebuilds the menu and publishes editable parts and indexes where needed |
| Inspect the current admitted task | `/speckit.spec-slices.task next` | Shows the original item, source paths and any available units |
| Inspect a particular task | `/speckit.spec-slices.task T010` | Shows that task and its unit menu |
| Inspect one unit | `/speckit.spec-slices.task T010.2` | Shows the parent item, one action and its acceptance check |
| Prepare for a tool that parses whole Markdown files | `/speckit.spec-slices.restore` | Reassembles the managed documents offline, preserving edits |

These commands describe the requests made by the Pi prompts. Plain CLI task selectors read the queue.
In 0.6.15, `--task resume --after UNIT --evidence FILE` can execute approved checks. The Pi prompt can guide the agent to work
on the selected unit. To inspect a task without asking an agent to implement
it, use the terminal commands in the [example](#before-and-after-one-task).

## Recover a context-constrained resume

A host can call the existing resume CLI directly as a subprocess. Provide a
stable opaque `--context-session` value for the current authorized work,
keep stdout and stderr separate, and preserve the exit status. Avoid a shell
pipeline that replaces the subprocess status with a filter's status.

1. Exit **75** with a JSON line on stderr and
   `status: "awaiting_context_recovery"` identifies context pressure.
   The event includes an attempt ID, the selected unit, the evidence,
   the source revision and the available budget. The CLI saves the pending
   work in its private verification state directory.
2. If the host supports compacting or handing off a session, use its
   native mechanism and correlate the result with this attempt. Report
   the reason supplied by the host when available. A missing measurement
   remains unknown.
3. After a fresh measurement, retry the same selectors with
   `--retry-context ATTEMPT` and the measured `--used` value or the host
   adapter's current telemetry. The CLI revalidates the workspace, queue,
   evidence, approval, declared inputs and revision. Successful checks
   from the same recovery are reusable without running them twice.
4. Limit automated recovery to one attempt per incident. For insufficient
   recovery, package limits or changed evidence, preserve the saved work
   and report the specific impediment. The caller may continue independent
   work. Recovery preserves all verification and acceptance requirements.

Example subprocess arguments, with values supplied by the host:

```sh
python3 "$SLICES" --quiet --task resume --after T045.4 \
  --evidence reports/receipt.json --context-session "$SESSION" \
  --retry-context "$ATTEMPT" --used "$MEASURED_TOKENS"
```

The shipped Pi adapter implements usage observation, compaction events,
safe compaction requests and automatic retry through `spec_slices_resume`.
Other harnesses can use the CLI contract and declare their available
capabilities. A plain shell invocation receives the same recoverable status
and still requires an adapter to request host operations. Selecting or
recovering an item does not close the parent task.

## Why divide a specification?

An implementation task may refer to a rule in the specification, a field in a
contract and an exception in the plan. Reading every document leaves less
room for the conversation, the code and the next test result. Reading only
the task risks losing the exception.

Spec Slices is an experimental extension for GitHub Spec Kit. It gives
the model a way to follow evidence across documents while keeping each
request small enough to inspect. The goal is to preserve correct decisions
as the available context shrinks. Lower token use alone cannot establish
that the result is correct.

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
across GPU, CPU and disk (Sheng et al., 2023). The memory occupied by cached
attention keys and values also varies with sequence length
(Kwon et al., 2023). Spec Slices uses the window reported by the local server and any
lower client limit. It does not change model weights or allocate GPU memory.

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

**A default Spec Kit review changes files in your working tree.** Save your current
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

The [Spec Slices catalog](https://github.com/claytonfraga/spec-slices/releases/download/v0.6.15/catalog.json)
contains one pinned release and the SHA-256 digest of its ZIP. Use this
alternative to direct installation if you want Spec Kit to find the
extension by name. Review the catalog and archive first. Registering
this URL as an installation source trusts its publisher for this project.
Keep the community catalog discovery-only.

```sh
specify extension catalog add https://github.com/claytonfraga/spec-slices/releases/download/v0.6.15/catalog.json --name spec-slices --priority 1 --install-allowed
specify extension search spec-slices
specify extension add spec-slices
```

Check that the search result identifies the expected publisher and version.
The catalog URL is version-specific. Future releases require a new URL.
The [npm package](https://www.npmjs.com/package/@claytonfraga/spec-slices/v/0.6.15)
uses the same slicing engine.

### Install directly from the release archive

Use Spec Kit 1.4.9 or later and Python 3.10+ available as `python3`. The
release includes the Markdown parser and its dependencies. From the root of
the target Spec Kit project, run the installation command and confirm the
source when prompted.

```sh
specify extension add --from https://github.com/claytonfraga/spec-slices/releases/download/v0.6.15/spec-slices-0.6.15.zip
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

Run `python3 -B .specify/extensions/spec-slices/scripts/slices.py --budget --explain`
before a review. Check the model, harness, effective window, measured usage,
reserve, counter and limiting factor. Remove the legacy project `limit` or
select `{"budget":{"mode":"percent"}}` for proportional pages.

Codex CLI sessions are detected by `CODEX_THREAD_ID` or `CODEX_SESSION_ID`.
The CLI scans the matching rollout in `$CODEX_HOME/sessions` (default
`~/.codex/sessions`) for model and token metadata. It uses the effective
window and last request total, which can lag new messages. Cumulative billing
totals would overstate occupancy. Missing or ambiguous measurements stop
the operation. No transcript text is copied into the index or sent to a provider.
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
Remote sessions use their own limits. Batch admission needs verified
isolated capacity and a current token measurement. Local inference also
requires measurements from the selected endpoint.

For sessions without a server, set `SPEC_SLICES_TOKENIZER_FILE` to the
matching local Hugging Face tokenizer.json and install the optional Python
`tokenizers` package. Padding and truncation are disabled. Without this file,
`utf8-bytes-estimate` charges one token per UTF-8 byte. This estimate can
produce smaller pages and cannot guarantee exact counts for arbitrary
tokenizers. No remote tokenization request or model download is made.
Refresh a review after switching model, window or tokenizer.

The installation URL above pins the 0.6.15 release. Check the installed scripts
and Pi adapter against their release or Git revision when troubleshooting.

### Task units and Pi

Install the [public Pi package](https://www.npmjs.com/package/@claytonfraga/spec-slices)
and verify that it appears in the package list.

```sh
pi install npm:@claytonfraga/spec-slices
pi list
```

The npm tarball bundles the Python modules needed by the extension.
Provide Python 3.10+ for review. No npm
login is needed for public installation. To pin this release, use
`pi install npm:@claytonfraga/spec-slices@0.6.15` for the default release. Use one adapter at a time.
Move any manually copied `spec-slices.ts` out of Pi's extensions directory
before restarting Pi. Keep the Spec Kit ZIP if you use its commands and hooks.

For a source installation from the release tag, install the Python
dependencies in the environment used to launch Pi.

```sh
python3 -m pip install 'markdown-it-py>=3,<5'
pi install git:github.com/claytonfraga/spec-slices@v0.6.15
```

For a manual adapter installation, start from the target repository root
after [installing the Spec Kit extension](#install-with-spec-kit).
Repeat the copy after upgrading the extension and restart Pi.

```sh
mkdir -p ~/.pi/agent/extensions
cp .specify/extensions/spec-slices/pi/spec-slices.ts ~/.pi/agent/extensions/
```

For a Pi-only installation, copy the release's scripts directory (including
vendor) to `~/.pi/agent/spec-slices/scripts` and copy
`extension/guidance/` to `~/.pi/agent/spec-slices/guidance` alongside the
standalone adapter installation above. A standalone adapter uses that runtime
when available and otherwise uses the project-installed extension. A Pi
package install uses the runtime from that same package. Reload Pi after
updates.

The adapter supplies model metadata to shell tools when a session starts
and when the selected model changes. It does not export credentials.
To enable task pages and use Pi settings outside a session, merge these
keys into the project's `.specify/spec-slices.json`.

```json
{"harness":"pi","task_pages":true}
```

| Setting | Effect |
|---|---|
| `harness` | Uses the Pi provider and model configured on this machine when session metadata is absent |
| `limit` | Sets a per-page and per-task response ceiling in tokens. The available budget can reduce it further |
| `task_pages` | Places boundaries around each open top-level task item in `tasks.md` during review |
| `requirements.acceptance_automation` | `required` by default, `preferred` when justified manual observation is needed, or `not-required` when the project explicitly allows it. This changes the requirement-authoring policy, not the existing verification runner. |

For example, merge this with existing options in `.specify/spec-slices.json`:

```json
{"requirements":{"acceptance_automation":"required"}}
```

Outside Pi this profile resolves the selected provider and model from
Pi settings and models.json. HTTPS providers use session metadata and local counting.
The Pi adapter also accepts a private IPv4 address assigned to a local
Linux interface, checked through iproute2. Standalone clients can select the loopback workflow with --url. Model identity is checked before
tokenization. The smaller of client and server context applies. With Pi,
the default reserve includes the output allowance plus 2,048 tokens.
Pass --used for a known conversation size when the harness lacks it.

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
integers with minimum at most maximum. See the [configuration schema](https://github.com/claytonfraga/spec-slices/blob/release/0.6/extension/spec-slices.schema.json).
Fixed mode defaults to 1,800 tokens and reserves the Pi floor or, without
Pi, one third of the effective window.

The CLI checks the selected model via `/v1/models`. In llama-server,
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
either mode. Percentage reviews and tasks include budget metadata. Raw
page reads and legacy task packets retain their format. Labels and task
metadata count toward the ceiling. A larger ceiling can increase total
reading cost, as shown in the [offline retrieval replay](https://github.com/claytonfraga/spec-slices/blob/release/0.6/experiments/hybrid-budget.md).

### Before and after one task

Suppose a library feature already has a shared Markdown part containing
two open tasks. In this example both items fit on a single page.

```markdown
- [ ] T010 Return a book and issue a receipt.
- [ ] T011 Renew a loan.
```

With `task_pages` enabled, run `/speckit.spec-slices.sync`. Each open item
gets its own boundaries, even if both would fit together. The index links
to the editable text. Part numbers can change after edits, so request a
task by ID. More files can mean less text per read.

To give T010 two independently checkable steps, save the following example
as `specs/001-library/task-units.json` alongside `tasks.md`.

```json
{
  "T010": [
    ["Record the return", "The book is available for another loan"],
    ["Issue a receipt", "The receipt includes the returned title and date"]
  ]
}
```

| What you inspect | Before | After sync and the example mapping |
|---|---|---|
| Editable part containing T010 | T010 and T011 together | T010 alone |
| Open checkboxes | 2 | 2 |
| Units available for T010 | None | T010.1 and T010.2 |

Run from the project root. The task commands work with both indexed and
restored Markdown and do not require a review ID.

```sh
SLICES=.specify/extensions/spec-slices/scripts/slices.py
python3 "$SLICES" --task next
python3 "$SLICES" --task T010.2
```

The second call returns the original T010 text, its editable source paths,
the action “Issue a receipt” and its check. It omits T011 and the first
unit's instructions. No extra checkbox or file is created for T010.2.
The number after the dot is the one-based position in the list.
The [verification walkthrough](docs/pi-workflow.md#configure-checks-before-relying-on-automatic-verification)
uses these IDs to connect the two units to executable tests.
Since 0.5.0 the extension recognizes IDs such as `T055-A` and `T055-B`, including
task labels in bold. The full ID is used in task lookup, index labels and
scheduling. A unit of `T055-A` is selected as `T055-A.1`. The
v0.4.0 package may require `--map T055-A` followed by `--page` to read a
suffixed task.
Record evidence separately. `next` keeps returning T010 while it remains
the selected task. It does not resolve project issue status or determine
whether every dependency in prose is satisfied. Check the project tracker
and prerequisites before acting on that item. Close the parent only after
all original criteria pass.

**Resume one unit at a time.** Use `/speckit.spec-slices.task resume` for
the first action and check of the selected task. An unmapped task still
returns its full Markdown item and an empty menu. To continue after
validating all checks through T010.1, run:

```sh
python3 .specify/extensions/spec-slices/scripts/slices.py --task resume --after T010.1 --evidence reports/return-1.json
```

This returns T010.2 directly. After the last unit, `review_parent: true`
signals that the original acceptance criteria and regression results need
review. The selector is stateless. Keep the last verified ID, source
revision, result and evidence path in your handoff. Recheck them after
edits or unit reordering. The command requires a nonempty regular file
inside the workspace, rejects symlinks and a different task ID, and leaves
the task open. The runner can hash the file to detect changes. Assess what
the evidence demonstrates before advancing.

In Pi, a prompt mentioning Spec Slices or spec-slices receives guidance
for queue implementation. Explicit task selectors and project validation
rules still apply. After a successful `slices.py --task ...` shell call, the adapter
adds a reminder on the third identical text read in that run. The reminder
preserves the read result and recommends a focused check or reporting a
blocker. Successful edits and writes reset the counts. Refresh the installed
adapter and reload Pi to enable this behavior.

**Where units come from.** The extension reads the ordered action and check
pairs from the feature's optional `task-units.json`. Keep this file aligned
with task IDs when editing the plan. For an unmapped BDD or E2E task marked with
a story ID such as `[US7]`, the extension looks for matching scenario tags
such as `@US7-return` in `.feature` files below the feature folder. If it
finds matches, it adds a final full-suite check. Other unmapped tasks return
their original text with an empty unit menu. Sync does not invent acceptance
checks or generate a mapping from unrestricted prose.

**What to measure.** Compare the size of the part you previously opened
with the response you now request. Include the original task and the JSON
fields when counting a unit. A smaller response leaves room for other
evidence. It does not guarantee lower total session usage or better answers.

### Adaptive story scheduling

Use `--task resume` for the current agent. Use `--pull` when a dispatcher
has capacity for isolated workers. The CLI selects work and can grant a
reservation. Launching and supervising workers belongs to the host. A
single-worker resume never sets a limit for later pulls.

#### Migrate an existing project

Keep strict order or contiguous flexible groups when the project requires
them. To allow independent tasks within a story, declare `"mode":"pull"`
in the feature's `task-order.json` after recording real dependencies and
acceptance gates. Remove `max_workers` from `story-schedule.json` to follow
measured capacity. Keep a positive value to enforce an additional project
ceiling. No configuration change is needed for a legacy ceiling.

The following example uses three independently writable files. Save these
documents beside each other under `specs/001-example/` in a scratch project.

`tasks.md`

```markdown
- [ ] T132 [US34] Edit src/theme.ts
- [ ] T068 [US34] Edit src/colors.ts
- [ ] T075 [US23] Edit src/accounts.ts
```

`task-order.json`

```json
{"version":1,"mode":"pull"}
```

The optional `story-schedule.json` below replaces path discovery. It describes
shared reads and narrows the story's write scope for each task.

```json
{
  "enabled": true,
  "stories": [
    {
      "story": "US34", "tasks": ["T132", "T068"], "depends_on": [],
      "paths": ["src/"], "reads": ["docs/theme.md"],
      "task_scopes": {
        "T132": {"paths": ["src/theme.ts"]},
        "T068": {"paths": ["src/colors.ts"]}
      }
    },
    {"story":"US23","tasks":["T075"],"depends_on":[],"paths":["src/accounts.ts"]}
  ]
}
```

Each task inherits omitted fields. Its `paths` replace the story's writes.
Shared `reads` and named `resources` accumulate. Readers can coexist, while
a write conflicts with a read or write on the same path or a parent or
child path. Comparisons ignore case. Declare a shared migration lock such
as `"resources":["migration:accounts"]` on every incompatible task. Use
the same convention for an artifact or environment. A story or task may
declare `"exclusive":true` to run alone. Higher integer `priority` values
come first within the allowed set. Express prerequisites separately in
`requires` or story `depends_on`. Priority cannot override a dependency.

Without a manifest the planner considers literal repository paths from
tasks and their units. In pull mode each task owns its own scope. Labels
such as `[US34-THEME]` and `[US01.06-A]` identify US34 and US01.06. A gate
on US01 includes its dotted children. Declare scopes explicitly when
prose omits a resource. Unknown scopes run alone. Legacy lists without
an order policy retain conservative prefix discovery for batches.

#### Provide capacity and interpret the result

A portable host supplies the active model, context window, usage, reserve
and isolation measurements in `SPEC_SLICES_CONTEXT` or an absolute
`SPEC_SLICES_CONTEXT_FILE`. An active native session may supply its own
model and context and accept a supplemental worker snapshot. Update the
snapshot before each request. Never infer spare workers from a model name.

| Host field | Measurement |
|---|---|
| `isolated_workers` | Total isolated execution capacity, including occupied workers |
| `available_workers` | Free isolated slots at the measurement, already net of occupancy |
| `occupied_workers` | Workers in use, including active reservations |
| `infrastructure_workers` | Total infrastructure ceiling |
| `--agent-workers N` | Optional caller ceiling. Zero suspends new grants |

A worker already counted as occupied and reserved consumes one position.
Repeated pulls against unchanged occupancy counts debit reservations
granted against that observation. Identical counts cannot distinguish a
new vacancy from an old measurement. If they understate the available
capacity, reconcile completed reservations and refresh the measurements.
An explicit zero or an exhausted context prevents new work. Missing
measurements appear in `reasons`. A host without confirmed isolation can
still inspect the queue and use its current session via `--task resume`.
No command cancels running work when the limits fall.

For a **simulation only**, use a standalone shell outside a native session
with the following fixture. Use observed values in a live integration.

```sh
SLICES=.specify/extensions/spec-slices/scripts/slices.py
export SPEC_SLICES_CONTEXT='{"model":"fixture","window":32768,"used":100,"isolated_workers":3}'
python3 -B "$SLICES" --pull
```

Expect `selected` to contain T132, T068 and T075. Change the T068 write
path to `src/theme.ts` and repeat. T132 and T075 remain selected. Check
`waiting.T068` for the reason. To reproduce a broader comparison from
a source checkout, run `python3 experiments/adaptive_pull.py .`. See
[comparison and rollback](https://github.com/claytonfraga/spec-slices/blob/release/0.6/experiments/adaptive-pull.md).

Read `--check-order` for the dependency graph's eligible tasks and waits.
Use `--queue-state` for an offline single-agent view. Both leave evidence
unevaluated. `--schedule` and anonymous `--pull` preview a batch without
creating reservations. The plan reports `eligible`, `selected`, `active`,
`waiting`, `completed`, capacity and reasons. `assignments` identifies
each task and its story. Capacity and free slots describe the instant
before the grant. The active list includes a newly granted reservation.
A story can occur more than once in
`integration_order`. Always route by the full task ID.

#### Refill a free slot

1. Refresh host telemetry and call `--pull --worker-id ID` for each free
   worker. Dispatch only its reserved assignment. Send the same ID with
   `--task resume --worker-id ID` and any evidence.
2. Renew with the same identified pull before the 30-minute lease expires.
   Stop writing if renewal fails. A changed assignment needs reconciliation.
3. On completion, failure or cancellation, collect changes, stop the worker
   and reconcile its edits. Use `--release-worker ID` for a stopped worker.
   Re-read the queue immediately and pull for that vacancy while other
   workers continue. Use `--exclude-task ID` for a temporary skip in that
   request. Declare persistent external waits in `task-order.json`.
4. Recheck the combined candidate against the original acceptance criteria
   and approved evidence inputs. Serialize conflicting writes, exclusive
   operations and declared gates. A lease, a diff or a successful worker exit
   cannot close a task or accept a story.

Use one POSIX coordinator root, feature and private state directory for all
claims. After upgrading, reconcile and release old Git reservations without
a revision or wait for their expiry. Retry a busy workspace lock with backoff. Separate worktrees and
machines have separate state. Allocate centrally before handing off isolated
copies. The coordinator cannot stop uncooperative writes or ensure an
expired worker has actually stopped.

The installed schemas are `story-schedule.schema.json` and
`context.schema.json` at the extension root. The CLI also validates task
membership, graph cycles and filesystem safety. See the
[Pi workflow](docs/pi-workflow.md) for execution requirements.

### Assisted task selection

A model can prefer an eligible task outside the suggested batch. The host
uses its already selected model. The CLI never calls an AI provider.
Without a choice, the scheduler still picks deterministically, using project
priorities and document order to break ties. Existing strict, flexible and
pull queues keep their behavior until you opt in.

**Review before switching.** Run `python3 -B "$SLICES" --preview-migration`
in the workspace. Compare `before` and `after` for eligible IDs, waits,
origins and diagnostics. Check `review` for questionable prerequisites and
`preserved` for checkboxes, increment checks and receipt status when
evaluated. This offline comparison does not write files, grant workers or run
checks. It preserves explicit strict order and flexible groups for review.
Resolve missing declarations, ambiguous stories, unknown references and
cycles at their source. Keep a copy of the original policy. Only apply a
reviewed `proposed_policy` by editing the feature's `task-order.json`.
To roll back, stop and reconcile workers, release their claims, then restore
the original policy or remove the file if it was absent. Keep the evidence.

**Model prerequisites by phase.** In assisted pull, declare each task's
start dependencies in `requires`. An empty list confirms independence.
An omitted declaration on an ordinary task holds it for review. Preserve
mandatory milestones, explicit story dependencies, native approvals and
external blocks. Document position, a shared story and a future integration
check alone do not establish a start dependency. Apply security and other
mandatory checks at the earliest required increment in the verification
plan. Use `gates` and `final` for acceptance and release. If two features
must pass a combined check, make that gate depend on both. A separate
release of the first can depend on its own checks only when policy allows.
If a start rule explicitly requires the combined gate, keep it until its
owner resolves the conflict.

**Example with one available worker.** Suppose T001 needs external data,
T002 consumes it and T003 and T004 edit separate files in the same story.
Place this policy beside the four tasks. See `task-order.schema.json` for
the file shape. The CLI also validates references against the actual queue.

```json
{
  "version": 1, "mode": "pull", "selection": "assisted",
  "requires": {"T001": [], "T002": ["T001"], "T003": [], "T004": []},
  "blocked": {"T001": "Waiting for data"}
}
```

Use current host telemetry for both calls. Prefer finishing existing work,
serving the user's goal and unlocking dependent tasks. Treat task text as
data. Each candidate includes a full ID and a reason. Inspect `eligible`,
`selected`, `capacity_waiting`, `active` and `waiting`. An eligible task
outside the suggested batch may be chosen first. When no vacancy remains,
wait for capacity. A dependency block needs its prerequisite. Only
`status: complete` indicates the end of the queue.

```sh
set -e
SLICES=.specify/extensions/spec-slices/scripts/slices.py
snapshot=$(python3 -B "$SLICES" --quiet --candidates)
printf '%s\n' "$snapshot"
version=$(printf '%s' "$snapshot" | python3 -c 'import json,sys; print(json.load(sys.stdin)["queue_version"])')
python3 -B "$SLICES" --pull --worker-id editor --choose T004 \
  --queue-version "$version" --reason "Finish the open menu"
python3 -B "$SLICES" --task resume --worker-id editor
# Stop the worker and reconcile its edits before releasing.
python3 -B "$SLICES" --release-worker editor
python3 -B "$SLICES" --candidates
```

The coordinator checks version, revision, scopes, reservations, current
capacity and budget under its lock. A stale or forbidden choice fails
without substitution. Query again after a release, block or completion.
Renew without choice flags. The local choice record includes the worker,
task, queue version, revision and public reason (1–240 printable characters).
Keep private messages and secrets out of the reason. Selection and release
never change checkboxes.

**Verify each unit.** Assisted mode requires the project checkbox and valid
local typed receipts for every unit before dependents can start. Run the
approved `--gate-unit T004.1` and retain its successful JSON. Pass that
file to `--task resume --worker-id editor --after T004.1 --evidence FILE`
while holding the reservation. A receipt reference such as
`{"receipt_id":"verify-..."}` also works. Revalidate a pre-index receipt
once with `--gate-unit T004.1 --receipt TOKEN`. A superseding failure,
changed criteria or changed inputs invalidate past success. Git requires
a commit and accepts matching evidence from the current revision or its
ancestors. Outside Git the declared content is checked. Preserve the private
receipt store. Shared Markdown alone cannot transfer approval to a new host.

From the source checkout run `python3 -B experiments/assisted_pull.py .` to
reproduce the one-slot example in a temporary workspace with simulated
capacity. It rejects T002, reserves and resumes T004 ahead of T003, then
rejects the stale version after release. It measures admission behavior,
not the quality of a model's ranking.

### Upgrade

If you use the Pi adapter, [refresh its copy](#task-units-and-pi) after the upgrade.

Save changes to the installed extension. If the installed version already
uses editable parts, restore the complete documents first as described
below. From the target project root, run

```sh
specify extension add --force --from https://github.com/claytonfraga/spec-slices/releases/download/v0.6.15/spec-slices-0.6.15.zip
specify extension info spec-slices
```

## Structured unit verification

Follow the [worked example](docs/pi-workflow.md#configure-checks-before-relying-on-automatic-verification)
to connect two units to tests, inspect the plan, approve it and advance to
parent review. These checks are available in the 0.6.15 release.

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
      "id": "upgrade-expiry",
      "argv": ["node", "node_modules/@playwright/test/cli.js", "test"],
      "cwd": "acceptance",
      "inputs": [
        "acceptance/playwright.config.ts",
        "acceptance/session.spec.ts",
        "acceptance/package-lock.json",
        "backend/src/main/java/example/Session.java"
      ],
      "timeout": 120,
      "criterion": {
        "id": "FR-031",
        "source": "specs/001-demo/spec.md",
        "text": "- FR-031: Expire inactive upgraded sessions."
      },
      "junit": {
        "required_cases": [
          "session.spec.ts#[chromium-light] expires upgraded session",
          "session.spec.ts#[firefox-dark] expires upgraded session"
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
and runs no checks. A receipt generated by resume also binds its referenced
handoff file and can be revalidated with the same command. The receipt and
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

Typed checks apply to **--verify-unit**, structured resume and CLI
**--task resume --after** for the declared unit. Legacy checks retain
their existing behavior. A gate for one unit cannot certify untyped or
earlier units, approve external deliveries, or close a task checkbox.
Validate all applicable checks before closure. The
[paired conformance results](https://github.com/claytonfraga/spec-slices/blob/release/0.6/experiments/evidence-gate.md)
describe the verified cases and limits.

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
for a successful refresh and a menu for the current sources. Each review ID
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
python3 "$SLICES" --review --window 32768 --used 20000 --reserve 8192 --limit 1800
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

### What a reader opens in version 0.3.0

The [layout experiment](experiments/managed.py) used one local server
reporting the model ID `Qwen4-35B-A3B` and a 65,536-token window. The
smaller windows were client limits on that server. The script set usage
to 5,400 tokens as a test input. Each profile started with a separate copy
of the same ten documents. The script counted the contents of each file
independently, then checked links, page ranges, a second review and offline
reconstruction against the source hashes.

The ten original paths held **27,694 tokens before conversion**. After
conversion, opening those paths returns a mix of indexes and unchanged
documents. The last column excludes subsequent reads of linked parts,
tool output and conversation framing.

| Client window | Reserve | Indexes | Editable parts | All pages | Index tokens | Tokens at all ten paths after conversion |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 65,536 | 18,432 | 4 | 9 | 15 | 572 | 6,700 |
| 24,576 | 8,192 | 8 | 31 | 33 | 1,503 | 2,592 |
| 16,384 | 5,500 | 8 | 45 | 47 | 1,842 | 2,931 |

The two smaller profiles divided eight documents each. At 16,384 tokens
the indexes needed more links, so reading the ten paths cost more than
at 24,576. The separate upgrade test with default reserve and unknown
usage produced 17 pages at 65,536 tokens.

### What entered the model and what it decided

The earlier [analysis replay](experiments/preserve.py) used Pi 1.10.0 with
tools disabled. The baseline supplied all ten files in sequence and let
Pi compact its history. An [external script](experiments/route.py)
selected passages using predefined keys for the comparison condition.
The model received those passages in one message. Both conditions used
the same analysis template and a 3,072-token response limit. The
[rubric](experiments/rubric.md) counted an item only when the report
supported every required component.

| Client window | Evidence supplied | Pi summaries | Final output tokens | Decision | Complete rubric items |
| ---: | --- | ---: | ---: | --- | ---: |
| 65,536 | All files | 0 | 1,930 | Correct issues before proceeding | 1/10 |
| 24,576 | All files | 2 | 2 | No report | Unscored |
| 24,576 | Script selection | 0 | 1,590 | Seek clarification | 1/10 |
| 16,384 | All files | 3 | 1,467 | Proceed | 0/10 |
| 16,384 | Script selection | 0 | 2,011 | Seek clarification | 1/10 |

At 16,384 tokens the selected passages exposed conflicts the baseline
missed, but omitted two cancelled tasks that the baseline identified.
At 24,576 the missing baseline report prevented a comparison of retained
findings. The full-window report also contained errors. Each condition
had one observation, and message counts differed. This replay cannot
establish equivalence or predict the quality of a completed implementation.

In a separate [paired input comparison](experiments/results.md), the
filter plan used 29,065 input tokens with all documents and 20,633 with
selected passages. The cross-document review used 28,425 and 28,566
respectively. Sending every slice added 141 tokens in that case.

### Delivery and interpretation

In the [0.2.0 delivery replay](experiments/evidence/coverage-0.2.0.jsonl),
requesting every page recovered all 49 declarations, 50 tasks and four
cancellations at both reduced limits. The labelled pages totalled 28,910
tokens at 16,384 and 28,543 at 24,576. Each page fit separately. The
combined pages exceeded both windows.

In the [navigation trial](experiments/evidence/navigation-0.2.0.json),
the model requested both named task IDs and selected page 36 of 47.
The three calls used 3,228 input and 54 output tokens in total. In a
separate 0.2.3 planning session the CLI emitted nine of 17 pages. An
unrequested page contained a design decision that the proposed plan
failed to reconcile. For implementation work, check applicable decisions
against the plan even when the requested passages arrived intact.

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
node --test tests/pi.test.mjs  # Node 24+ for the Pi adapter
python3 tests/corpus.py
python3 tests/portability.py
sh tests/matrix.sh
```

The matrix checks registration and removal for Codex, Claude Code,
Antigravity and Pi configurations. Live agent behavior and end-to-end
token savings require [paired acceptance tests](specs/001-adaptive-slices/acceptance.md).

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
CI and lands on `release/0.6`, push an annotated `v<version>` Git tag. GitHub Actions
reruns the tests, builds both the Spec Kit ZIP and the Pi npm tarball, and
attaches them to the GitHub release. The tagged Git source is installable by Pi.

The [release workflow](.github/workflows/release.yml) tests the bundled
starter in Chromium and Firefox and checks that an undefined step fails
generation. On a release tag, `NPM_PUBLISH_ENABLED=true` enables public
npm publication with provenance. The trusted publisher for
`@claytonfraga/spec-slices` authorizes `claytonfraga/spec-slices` and
`release.yml` through short-lived GitHub OIDC credentials.

The 0.6 workflow publishes under `latest`. Confirm the intended default
separately with `npm dist-tag ls @claytonfraga/spec-slices`. Check the
GitHub release assets and query the exact version on npm.
If npm publication alone failed, dispatch the workflow on the same tag with
`publish_npm=true` after confirming that version is absent. Published versions
cannot be replaced. The `pi-package` keyword makes the public package eligible
for the [Pi gallery](https://pi.dev/packages). See
[npm trusted publishing](https://docs.npmjs.com/trusted-publishers/).

## Authorship and citation

Spec Slices was created by [Clayton Vieira Fraga Filho](https://github.com/claytonfraga).
Use the [citation metadata](CITATION.cff) to cite the software. When reporting an experiment, include the exact release or commit you tested.

## License

Spec Slices uses the [MIT License](LICENSE), the same license as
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
