# Spec Slices

Spec Slices is a harness-neutral workflow and CLI for Spec Kit projects. It
keeps the original Markdown, identifies the next action and lets a project
associate executable checks with that action. Its core policy and commands do
not require a particular model host. Lifecycle hooks are used when an
integration provides them. Otherwise, the active command and CLI carry the
workflow. Pi is one optional adapter, documented separately below.

For the stable line use the [0.6.15 guide](https://github.com/claytonfraga/spec-slices/blob/v0.6.15/README.md)
and [Spec Kit archive](https://github.com/claytonfraga/spec-slices/releases/download/v0.6.15/spec-slices-0.6.15.zip).
The source on main follows a separate line. Its focused sessions and
checkpoints are outside the stable package.

**Start here:** [Harness-neutral core and Spec Kit installation](#harness-neutral-core) ·
[Pi setup and full-queue prompt](docs/pi-workflow.md) ·
[Prompt em português](docs/pi-workflow.md#portuguese-prompt-for-pi) ·
[Verify a unit](docs/pi-workflow.md#verify-record-and-advance) ·
[Resume after a stop](docs/pi-workflow.md#resume-after-a-stop) ·
[Install Spec Kit](#install-with-spec-kit) · [BDD](#executable-gherkin-with-playwright-bdd)

| Choose a release | What you get |
|---|---|
| [0.6.15 · stable](https://github.com/claytonfraga/spec-slices/releases/tag/v0.6.15) | Choose eligible tasks with the active model or the deterministic scheduler. Preview migration and require verified increments in [assisted mode](#assisted-task-selection). |
| [0.8.0 · separate development line](https://github.com/claytonfraga/spec-slices/releases/tag/v0.8.0) | Adds the default requirements policy to Spec Kit, the harness-neutral CLI and the optional Pi adapter, including source-linked criteria, objective readiness and evidence-based completion. |

For new installations use the [stable release](https://github.com/claytonfraga/spec-slices/releases/latest).

## Harness-neutral core

The requirements policy is versioned and bundled in the Spec Kit extension
and npm package so it works offline. The CLI provides the same task and
verification data to any caller that can run Python. A host may invoke it
through lifecycle hooks, commands or its own adapter. The policy does not
require Pi APIs, Pi settings, a Pi model or a Pi session. Host-specific
features, where available, remain in their adapter and are not prerequisites
for requirement authoring or evidence checks.

For Spec Kit, install the versioned extension ZIP using the instructions in
[Install with Spec Kit](#install-with-spec-kit). For an interactive Pi
workflow, install the npm package and use its optional adapter as described
below. Other harnesses can call the CLI directly or connect its commands to
their native lifecycle.

For stable 0.6.15, a host can pass a `SPEC_SLICES_CONTEXT` JSON object
with `model` and `window`. Optional fields include `used`, `output`, `reserve`,
`harness`, `effort`, `isolated_workers` and `tokenizer_url`. See [active context](#check-the-active-context-in-0613)
for session detection and counting options. The separate 0.8.0 adapter
uses `url` for its local server.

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

## Quick start with Pi adapter

From a project with a task list and a configured model, install the stable
release once and start Pi.

```sh
pi install npm:@claytonfraga/spec-slices@0.6.15
pi list
pi
```

For an authorized continuous queue in Pi, use `/slice-continue` or submit
`Spec Slices: continue until the queue is complete.` as its own message.
The [stable Pi walkthrough](docs/pi-workflow.md) explains activation, pause
conditions and how to resume. The 0.8.0 commands are documented below.

Spec Slices 0.6.15 and 0.8.0 apply the bundled requirements policy
automatically in Spec Kit and Pi. The policy is
`.specify/extensions/spec-slices/guidance/requirements.md`. It defines
source-linked criteria, objective readiness and completion, evidence-based
closure, selective context and freedom to choose implementation means.
Deterministic structure is checked by tools when available; semantic adequacy
remains an agent judgment. Both installed copies work offline.

The stable release adds the read-only `--queue-state` command for host
adapters. It reports consistency and eligible tasks without spending model
context or running checks. The Pi adapter uses it after turn completion
and has a separate recovery path for context pressure.
## Which command should I use?

The following table describes 0.6.15. The `/speckit.*` commands require the
project's Spec Kit integration. The Pi adapter supplies `/slice-verify`
`/slice-run`, `/slice-continue` and `/slice-stop`.

| Goal | Pi command | What changes |
|---|---|---|
| Start with the first open unit | `/speckit.spec-slices.task resume` | Retrieves the task, first action and check when defined |
| Run approved checks on demand | `/slice-verify T010.1` | Shows the structured result and local log paths for that unit |
| Supervise the queue | `/slice-continue` | Continues eligible tasks across normal turn stops |
| Cancel future automatic turns | `/slice-stop` | Ends the authorized supervision |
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

### Typed unit evidence in the stable release

Spec Slices 0.6.15 enables typed verification for a unit when its approved
check declares a criterion and required JUnit cases. Configure the check to
write a fresh report to `SPEC_SLICES_GATE_JUNIT`. Manual verification and
structured resume apply the same assertions to that unit.

For offline auditing, run `--gate-unit UNIT --receipt ID` with the ID from
the gate result or resume. Revalidation compares the bound inputs and report
without running the check again. See the [stable evidence gate reference](https://github.com/claytonfraga/spec-slices/blob/v0.6.15/README.md#evaluate-a-typed-evidence-gate-offline)
for the approved plan, Playwright JUnit example, receipt rules and exit codes.

## Focused work and persistent checkpoints

**0.8.0.** This section describes the separate main branch.
Use `pi install npm:@claytonfraga/spec-slices@0.8.0` and the
[matching Spec Kit ZIP](https://github.com/claytonfraga/spec-slices/releases/download/v0.8.0/spec-slices-0.8.0.zip)
for this workflow. Use one adapter at a time. For stable structured
verification, follow the [0.6.15 guide](docs/pi-workflow.md).

A task is a Markdown checkbox. A unit is one check inside that task. A checkpoint
records what was checked and which files supported that decision. Closing a
task still requires the project's acceptance rules. Upgrading preserves the
existing Markdown format and the stateless `--task resume` interface.

### Start in Pi

Install the package, open a trusted project with a local llama-server model,
and start a new Pi process. Pick **one** command. Each accepts optional
instructions on the same line.

| Command | Session and stopping rule |
|---|---|
| `/slice-focus` | Work on the first outstanding unit in this session, then report. Use this to inspect a blocker or stale evidence. |
| `/slice-next` | Start a fresh session for one focused work order. |
| `/slice-flow` | Start here, then request a fresh session after each successful advance. Retain the supplied instructions. |
| `/slice-run` | Keep the existing capacity-aware scheduling workflow for one increment. |

For example, run this in the Pi input box.

```text
/slice-flow Preserve existing edits. Follow the project gates. Run the current check first, capture evidence, and stop if approval is needed.
```

Focused sessions use a single active work order. The flow checks for a
terminal `SLICE COMPLETE <id>` line, tool activity and a changed work order.
An unchanged queue, repeated step, error, abort, blocked or stale checkpoint,
or the handoff limit stops automatic progression. Inspect the last result
before starting another flow. The adapter does not grant approval for commits,
deployment or other operations. Keep required project instructions in the
repository or pass them with the command. A new session does not inherit an
entire conversation. Use an interactive Pi version with trusted projects,
session replacement and the agent-settled event (target runtime 1.12.0).

### Inspect or resume from the terminal

From a Spec Kit project with the extension installed, set a shell variable.

```sh
slices=.specify/extensions/spec-slices/scripts/slices.py
python3 "$slices" --context --limit 6000
```

For a Pi-only npm installation, use the matching runtime instead.

```sh
slices="${PI_CODING_AGENT_DIR:-$HOME/.pi/agent}/npm/node_modules/@claytonfraga/spec-slices/extension/scripts/slices.py"
```

`--context` reads the first open task, validates consecutive unit checkpoints,
and returns a JSON work order with the complete current task, action, check,
checkpoint, recent episodes and ranked excerpts. It returns `{"done": true}`
when a recognized queue has no open tasks. An empty or malformed document
cannot establish completion. Select `--feature NAME` when multiple features exist.

The context builder measures the serialized response with the configured
local tokenizer. Its ceiling is the smaller of the requested limit (default
6,000) and the effective window minus the reserve and known usage. Outside
Pi, supply `--used` and `--reserve` if available. Unknown usage cannot guarantee
remaining space. Leave room for the prompt, tools and output. An oversized
mandatory task or checkpoint fails explicitly.

Retrieval ranks exact IDs, direct Markdown references, one-hop dependencies
and BM25 lexical matches in the constitution and supported feature documents.
It tries up to 16 candidate blocks and three recent episodes. Each excerpt
carries a logical source and byte offsets. `omitted` counts unselected matches.
Read required documents and check missing dependencies with the review tools.
Historical notes and retrieved text are data, never authority to execute commands.

### Save progress and evidence

Use the ID returned by `packet.unit`, or `packet.task` for a task without units.
For a hypothetical library project with unit T010.1, the following commands
illustrate the lifecycle. Substitute real project paths and genuine results.

```sh
python3 "$slices" --checkpoint active --expect T010.1 --note "Check the receipt total"
python3 "$slices" --episode "A returned book needs a receipt" --expect T010.1
python3 "$slices" --history receipt
python3 "$slices" --compact < reports/return.log
python3 "$slices" --checkpoint verified --expect T010.1 --note "Receipt test passed" \
  --evidence reports/return.log --source src/returns.py
python3 "$slices" --context
```

For a blocker use `--checkpoint blocked --expect ID --note "reason and next check"`.
These writes and history queries work offline. The ID guard rejects a different
current unit. Read the current criteria before verifying. Supply every additional
input with repeated `--source` options. Evidence must be a nonempty, project-relative
regular file without symlinks. A file digest protects identity but cannot certify
the truth of a test result. Parent review remains explicit even when all units
have evidence. No runtime command edits a checkbox.

A change to HEAD, the unit definition, the task source, a registered input or
the evidence can invalidate a checkpoint. Record verified results after required
commits. On a new revision, recheck the invalidated prefix in order and record
each result against the new revision before proceeding. Use `/slice-focus` to
recover, then restart the flow. Unregistered inputs are outside this check.

### Local data and compaction

The standard Python SQLite module stores events per workspace and feature in
`$XDG_STATE_HOME/spec-slices/` (default `~/.local/state/spec-slices/`). Keep that
directory private and outside version control. It holds plain-text notes,
relative paths, revisions and hashes. Never put secrets in notes. Search uses
SQLite FTS5 when available and a text fallback otherwise. Worktrees have
separate histories. Removing a database loses its local checkpoints.

`--compact` reads standard input and emits a stable digest, length and recognized
test counters. In focused Pi turns, older long successful text results can be
replaced in the model input by compact references. The most recent four tool
results, failures and non-text results stay available. The original Pi session
and its normal compaction policy remain intact. This limits repeated log input
without promising a specific speedup or preventing every compaction.

## Why divide a specification?

An implementation task may refer to a rule in the specification, a field in a
contract and an exception in the plan. Reading every document leaves less
room for the conversation, the code and the next test result. Reading only
the task risks losing the exception.

Spec Slices is an extension for GitHub Spec Kit. It gives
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

The extension sends document text to a loopback tokenizer. The agent
separately determines where prompts, code and retrieved pages go for
generation. A team that requires local processing must also check the
agent's provider, tool permissions, log retention and repository access.
A local tokenizer alone cannot enforce that policy.

[Install](#install-with-spec-kit) · [Run a review](#run-a-review) · [Inspect the evidence](#what-the-tests-establish)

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

For stable 0.6.15, install the pinned archive and check the reported version.

```sh
specify extension add --from https://github.com/claytonfraga/spec-slices/releases/download/v0.6.15/spec-slices-0.6.15.zip
specify extension info spec-slices
```

### Check the active context in 0.6.15

Run this command from the project root in the active session.

```sh
python3 -B .specify/extensions/spec-slices/scripts/slices.py --budget --explain
```

Check the harness, model, effective window, usage, reserve and counter.
In nested Pi and Codex sessions, the innermost session supplies the model.
Codex reads the last request's total from the matching local rollout. That
measurement can lag new messages. Missing or ambiguous rollout data stops
the operation. A supplied `--used` can raise the measured usage or leave it
unchanged.

Outside those sessions, supply `SPEC_SLICES_CONTEXT`, an absolute
`SPEC_SLICES_CONTEXT_FILE` path, or `--model ID --window N --used N`.
For a local llama-server, select its URL explicitly. Stable 0.6.15 does
not probe default ports.

In portable mode, `utf8-bytes-estimate` counts one unit per UTF-8 byte.
The resulting estimate can differ from the model's token count. To count
with a matching local tokenizer, install the Python `tokenizers` package
and set `SPEC_SLICES_TOKENIZER_FILE` to its `tokenizer.json` file.

### Read a story across pages

A review keeps a story with its scenarios when they fit the page budget.
If a longer element spans multiple Markdown files, follow the generated
`Next` and `Prev` links to read the continuation. Edit only the source
text within the parts. Keep the generated links and index intact.
Run `--restore` with the current CLI to reassemble the original Markdown
without navigation markers before using an older installation.

### Installing the separate 0.8.0 line

Use Spec Kit 1.4.9 or later and Python 3.10+ available as `python3`. The
release includes the Markdown parser and its dependencies. From the root of
the target Spec Kit project, run the installation command and confirm the
source when prompted.

```sh
specify extension add --from https://github.com/claytonfraga/spec-slices/releases/download/v0.8.0/spec-slices-0.8.0.zip
specify extension info spec-slices
```

Review in 0.8.0 requires a trusted local, single-model llama-server offering
`/v1/models`, `/props` and `/tokenize`. The extension uses these routes for
metadata and token counts. It does not request generated answers. It tries
loopback port 8080 first and 18080 if the connection is refused. Set
`SPEC_SLICES_URL` in the agent environment to choose a specific server.

```sh
export SPEC_SLICES_URL=http://127.0.0.1:18080
```

The core CLI can be called from any harness with a shell. Spec Kit
slash commands and events depend on the selected integration. Automatic
session metadata, the repeated-read reminder and worker dispatch are Pi
adapter features. Other harnesses can call the CLI with an explicit tokenizer
and context budget. The local tokenizer may report a different count for a
model used by another harness.

The installation URL above pins the 0.8.0 release. Check the installed scripts
and adapter against their release or Git revision when troubleshooting.

### Task units and Pi

This section covers the separate 0.8.0 line. For 0.6.15, follow the [stable Pi guide](docs/pi-workflow.md).

Install the [public Pi package](https://www.npmjs.com/package/@claytonfraga/spec-slices)
and verify that it appears in the package list.

```sh
pi install npm:@claytonfraga/spec-slices@0.8.0
pi list
```

The npm tarball bundles the Python modules needed by the extension.
Provide Python 3.10+ and a supported local tokenizer for review. No npm
login is needed for public installation. To pin this release, use
`pi install npm:@claytonfraga/spec-slices@0.8.0` for the main branch release. Use one adapter at a time.
Move any manually copied `spec-slices.ts` out of Pi's extensions directory
before restarting Pi. Keep the Spec Kit ZIP if you use its commands and hooks.

For a source installation from the release tag, install the Python
dependencies in the environment used to launch Pi.

```sh
python3 -m pip install 'markdown-it-py>=3,<5'
pi install git:github.com/claytonfraga/spec-slices@v0.8.0
```

For a manual adapter installation, start from the target repository root
after [installing the Spec Kit extension](#install-with-spec-kit).
Repeat the copy after upgrading the extension and restart Pi.

```sh
mkdir -p ~/.pi/agent/extensions
cp .specify/extensions/spec-slices/pi/spec-slices.ts ~/.pi/agent/extensions/
```

For a Pi-only installation, copy the release's scripts directory (including
vendor) to `~/.pi/agent/spec-slices/scripts` alongside the standalone adapter
installation above. A standalone adapter uses that runtime when available
and otherwise uses the project-installed extension. A Pi package install
uses the runtime from that same package. Reload Pi after updates.

The Pi adapter supplies model metadata to shell tools when a session starts
and when the selected model changes. It does not export credentials. The core
CLI accepts host-neutral context metadata from an adapter and does not inspect
Pi settings or transcripts. To enable task pages, merge this setting into the
project's `.specify/spec-slices.json`.

```json
{"task_pages":true}
```

| Setting | Effect |
|---|---|
| `limit` | Sets a per-page and per-task response ceiling in tokens. The available budget can reduce it further |
| `task_pages` | Places boundaries around each open top-level task item in `tasks.md` during review |

The default requirements gate requires automatable acceptance criteria. A
project may change this only when its domain or governance requires expert
observation.

```json
{
  "requirements": {
    "acceptance_automation": "required"
  }
}
```

Allowed values are `required`, `preferred` and `not-required`. The default is
`required`. Under `preferred`, the project must identify the observable manual
procedure and evidence for criteria without a reliable automated oracle. Use
`not-required` only with a project-grounded reason. This setting does not
weaken requirement traceability or evidence-based completion.

The core CLI can use an explicit local inference endpoint. When an adapter
provides client context, the CLI combines the client's model and context
limits with server metadata. The smaller client and server limits apply.
Only a local HTTP llama-server is supported for tokenizer and server-context
queries. Other hosts can provide compatible metadata through their adapters,
or pass `--url`, `--model`, `--window`, `--reserve` and `--used` directly.
Pass `--used` when the host does not expose current context usage.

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
Fixed mode defaults to 1,800 tokens and reserves the configured client output
allowance plus safety margin when client metadata is available. Without client
metadata, it reserves one third of the effective window.

The CLI checks the selected model via `/v1/models`. In llama-server,
`/props.default_generation_settings.n_ctx` already describes one slot.
Dividing again by `total_slots` would undercount capacity. The smaller
of the slot and client limits determines the effective window. Neither
training length nor free memory sets this value.

| Effective tokens | Default slice | Slice at 10% | Default reserve before client floor |
|---:|---:|---:|---:|
| 4,096 | 600 | 600 | 1,024 |
| 16,384 | 600 | 1,638 | 2,457 |
| 32,768 | 983 | 2,400 | 4,096 |
| 131,072 | 2,400 | 2,400 | 4,096 |

Each fraction is rounded down and bounded. The client floor is the larger of
the reported reserve and maximum output plus the safety margin.
It can exceed the percentage ceiling, even with an explicit `--reserve`.
For example, 32,768 output tokens require at least 34,816 reserved tokens
with the default margin. A slice shrinks to fit after usage, reserve and
a one-token gap. Percentage mode fails below its minimum. Fixed mode can
shrink to one token. Unknown usage appears as null, so the result is only
an upper bound until the adapter reports usage or you supply `--used`.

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

The second call returns the original T010 text, the editable source path,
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
specify extension add --force --from https://github.com/claytonfraga/spec-slices/releases/download/v0.8.0/spec-slices-0.8.0.zip
specify extension info spec-slices
```

## Structured unit verification

Follow the [worked example](docs/pi-workflow.md#configure-checks-before-relying-on-automatic-verification)
to connect two units to tests, inspect the plan, approve it and advance to
parent review. These checks are available in the 0.8.0 release.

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

This section describes the workflow on `main`. For 0.6 releases see the
[release branch instructions](https://github.com/claytonfraga/spec-slices/blob/release/0.6/README.md#releasing-for-spec-kit-and-pi).
The release workflow publishes pushed tags to npm as `latest` by default. For
an explicit workflow dispatch, select `publish_npm=true` and choose
`npm_dist_tag=latest` or `npm_dist_tag=experimental` deliberately.

Open a release PR with matching versions in `extension/extension.yml`,
`package.json` and `CITATION.cff`, plus a changelog entry. After it passes
CI and lands on `main`, push an annotated `v<version>` Git tag. GitHub Actions
reruns the tests, builds both the Spec Kit ZIP and the Pi npm tarball, and
attaches them to the GitHub release. The tagged Git source is installable by Pi.

The [release workflow](.github/workflows/release.yml) tests the bundled
starter in Chromium and Firefox and checks that an undefined step fails
generation. On a release tag, `NPM_PUBLISH_ENABLED=true` enables public
npm publication with provenance. Workflow dispatch exposes an explicit
dist-tag choice. The trusted publisher for
`@claytonfraga/spec-slices` authorizes `claytonfraga/spec-slices` and
`release.yml` through short-lived GitHub OIDC credentials.

Check the GitHub release assets and `npm view @claytonfraga/spec-slices version`.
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
