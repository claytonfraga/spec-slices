# Develop a project with Pi and Spec Slices 0.6.16

Run `/slice-budget explain` before starting work. Existing projects with `limit` keep fixed mode. To use the percentage defaults, set `"budget":{"mode":"percent"}` in `.specify/spec-slices.json`. See [context budget](https://github.com/claytonfraga/spec-slices/blob/release/0.6/README.md#context-budget).

A **task** is a checkbox in the project's Markdown queue. A **unit** is one
action and its check within that task. For example, returning a library book
and issuing a receipt can be two units of one task. The original task still
owns the acceptance criteria. Pi can implement the changes, run checks and
update the queue. Spec Slices supplies the current work order and runs checks
that the project has configured. Version 0.6.16 also applies the bundled
requirements policy in Spec Slices prompts, queue commands and their scheduled
workers, linking observable criteria to sources and revision-relevant
evidence. It does not alter unrelated Pi conversations. Its installed copy
works offline.

In Pi, the adapter adds queue guidance when a request mentions Spec Slices and
when `/slice-run` dispatches work. Scheduled workers receive the policy text
directly, so they do not need to open a package path outside their restricted
worktree.

## Start from the project root

Use Python 3.10+ as `python3` and select your model in Pi. For local
llama.cpp models, the adapter checks the configured endpoint and uses
`/v1/models`, `/props` and `/tokenize`. For hosted sessions, it uses Pi's
context metadata and local counting. Without a matching tokenizer file,
the budget report labels the UTF-8 byte estimate. The offline verification commands also work while the model
server is stopped. Check that your feature has a `specs/<feature>/tasks.md`
with top-level items such as `- [ ] T010 Return a book.`

```sh
pi list
pi --list-models
npm dist-tag ls @claytonfraga/spec-slices
```

For a new Pi installation, run `pi install npm:@claytonfraga/spec-slices@0.6.16`.
If another adapter is active, keep one copy and restart Pi. With the default
user-level npm installation, the terminal commands below use this path:

```sh
SLICES="$HOME/.pi/agent/npm/node_modules/@claytonfraga/spec-slices/extension/scripts/slices.py"
python3 "$SLICES" --help
```

If you also use Spec Kit prompts and hooks, follow the
[Spec Kit installation steps](../README.md#install-with-spec-kit) and check
`specify extension info spec-slices`. Those prompts can call a separate copy.
Set `SLICES=.specify/extensions/spec-slices/scripts/slices.py` to test the
project copy. Check for `--verify-unit` in each copy's help. The Pi npm
package alone does not install the project's `/speckit.*` prompts.

When running outside Pi, the CLI normally tries loopback ports 8080 and
18080. If your local server is configured through Pi, merge
`{"harness":"pi"}` into `.specify/spec-slices.json`, preserving existing
settings. This reads the default provider and model from Pi settings.
An explicit `SPEC_SLICES_URL` takes precedence. With the server running,
preview the queue before requesting edits:

```sh
python3 "$SLICES" --task resume
```

Check the returned task, source, action and expected result. For ambiguous
features, append `--feature 001-library` to each CLI call, substituting the
actual directory name. Use the CLI for explicit feature selection.
Start `pi` in this folder. To select a model explicitly use the names
from `pi --list-models`, for example
`pi --provider llama-local-8080 --model Qwen4-35B-A3B` if listed.

## Read across pages

Check the active model in `/slice-budget explain`. If a passage starts
or ends on another page, follow `prev:N` and `next:N` in the source label
with `python3 "$SLICES" --page N --review-id "$ID"`. Substitute the linked
number and retain the current review ID. In editable Markdown, follow
**Prev** and **Next** at the top. Keep the generated line and separator
unchanged. Review all relevant fragments in source order with the active
model. Include governing rules and exceptions before deciding whether a
criterion is satisfied. If a fragment is missing, report which one.

## One prompt for the whole queue

The adapter uses the [automatic execution order](../README.md#automatic-execution-order).
A single queue run checks readiness on every turn and resumes one admitted
task at a time. A flexible group or a declared pull policy permits moving
past an external wait. No separate order check or scheduling prompt is needed.
Use `/slice-run` for isolated workers in a trusted Linux workspace with a
clean Git root. This is a separate dispatch action. The continuous queue
uses the current agent and does not require child workers.

### Capacity, reservations and integration

The dispatcher checks that the installed Pi can isolate children, then
asks `--pull --isolated-runtime` for a preview. With a verified local model,
the selected server supplies slot measurements. Each idle slot needs room
for the observed input, output reserve, slice and one token of margin.
Admission also checks server activity, two logical CPUs per worker,
2048 MiB of available RAM per new worker and 1024 MiB of free GPU memory
overall. These conservative limits do not predict throughput.

Remote hosts can supply measured `isolated_workers` or
`available_workers` alongside the native context. An optional project
`max_workers` can reduce capacity. To remove a project ceiling, omit the
field. [Configure scopes and occupancy](../README.md#adaptive-story-scheduling)
before delegating. A missing measurement, zero vacancies or an unsafe
workspace prevents a new worker from starting. The CLI reports reasons
without switching the active model.

Each admitted worker has its own ID, branch and temporary Git worktree.
The child receives the chosen provider and model, restricted writes and
no shell. Empty worktrees release capacity and the dispatcher can pull
another task while other children run. It skips tasks already attempted
in this run. Changed or uncertain worktrees retain their reservations for
review. Inspect untracked files, reconcile edits and revalidate the combined
candidate, including affected acceptance checks. Reservations expire after
30 minutes. Renew before expiry through the coordinator with
`--pull --worker-id ID` or stop writing. After reconciling a stopped worker,
run `--release-worker ID` in that coordinator. Refresh the snapshot and
pull again. No worker commits, accepts a story or deploys automatically.

### Continue a queue in the current session

Run `/slice-continue` while Pi is idle in a trusted project. To authorize
the same run with an ordinary message, submit the following sentence by
itself:

```text
Spec Slices: continue until the queue is complete.
```

The adapter consults the current project's default feature using the
offline queue-state command. Pi continues into the next eligible task
after a normal turn stop, including a final message that says it will
resume later. Requirements, approval rules, checks and publication
permissions still come from the project. Existing verification evidence
remains available. The supervisor reads the queue and leaves execution
of each check to the existing workflow.

If a follow-up also produces neither a task closure nor a newly verified unit, the adapter pauses and
reports the next task. Provider errors, invalid order and a changed
session or feature also stop supervision. For an indispensable decision
or permission, the agent records the reason with
`spec_slices_pause_queue`. After resolving the cause, use
`/slice-continue` again to resume from the current queue. Use
`/slice-stop` to cancel automatic continuation or Escape to interrupt
the active run. A new ordinary request begins a separate run. This mode
uses Pi's turn boundary API from Pi 1.12.0.

### Portuguese prompt for Pi

```text
Spec Slices: continue até concluir a fila.
```

## Configure checks before relying on automatic verification

Continue the [library example](../README.md#before-and-after-one-task).
The file `task-units.json` describes what to prove. The separate
`unit-checks.json` declares which commands can prove it. Place both beside
`tasks.md`. This example assumes two existing Python tests. Replace the
test names and inputs with actual files and tests in your project.

```json
{
  "T010.1": [
    {"id": "return", "argv": ["python3", "-m", "unittest", "test_library.ReturnTest"],
     "inputs": ["library.py", "test_library.py"], "timeout": 30}
  ],
  "T010.2": [
    {"id": "receipt", "argv": ["python3", "-m", "unittest", "test_library.ReceiptTest"],
     "inputs": ["library.py", "test_library.py"], "timeout": 30}
  ]
}
```

Use a test that fails when the required behavior is missing. For example,
a successful build alone cannot demonstrate that a receipt contains the
right title. Check for skipped tests and empty suites in the output.

1. Run `python3 "$SLICES" --check-plan`. Review the whole feature plan,
   including executables, arguments, working directories and referenced
   scripts. Commands inherit the permissions of the current user.
2. After review, run `python3 "$SLICES" --approve-checks REVIEWED_SHA256`,
   replacing the placeholder with the exact `sha256` from step 1. Approval
   applies to this worktree, feature and plan content. Review edits again.
3. Run `/slice-verify T010.1` in an idle, trusted Pi session or use the
   terminal below. Manual verification leaves the queue in place.

### Verify, record and advance

Run each block only after implementing the corresponding unit. The examples
save the JSON result inside the project because the private log directory
usually lies outside it. Use a fresh evidence filename for each attempt.

```sh
mkdir -p reports
python3 "$SLICES" --verify-unit T010.1 > reports/return-1.json
```

Inspect the exit code and the receipt. A passing result has `status`
equal to `passed`. Check the individual exit codes, test totals and logs.
After confirming that the evidence covers the requirement, request the
next work order:

```sh
python3 "$SLICES" --task resume --after T010.1 --evidence reports/return-1.json
```

This **runs the configured checks again** for T010.1. Success prints the
receipt path on stderr and returns T010.2 on stdout. Failure blocks that
request. Manual verification is optional if you already have current,
reviewed project evidence. Repeat for the second unit:

```sh
python3 "$SLICES" --verify-unit T010.2 > reports/receipt-1.json
```

After reviewing that result, run:

```sh
python3 "$SLICES" --task resume --after T010.2 --evidence reports/receipt-1.json
```

Expect `review_parent: true`. Review both units, the original task and its
regression and acceptance requirements. Follow the project's process to
mark the source checkbox complete. For indexed documents check all paths in
`sources`, update the checkbox where it appears and refresh with `--review` after editing. Then call `--task resume`
again. The library example now returns T011.

**Scope of the automatic check.** Only the ID named by `--after` runs.
Earlier units are the caller's responsibility. A plain `--task resume`,
a checkbox edit or a Git commit does not invoke this runner. A missing
entry for an ID leaves that unit without automatic check coverage. A task
without numbered units can use `--verify-unit T011` with a matching entry.
Use its original task acceptance process to close it.

A project that opts into [typed evidence gates](../README.md#evaluate-a-typed-evidence-gate-offline)
gets the same check decision from structured resume, manual unit verification
and the offline CI gate. Use the receipt ID to revalidate the recorded check
before closure. Review each applicable criterion and any untyped units for
parent acceptance.

## Resume after a stop

For a structured resume, Pi handles a recoverable context event automatically.
The tool uses the pending attempt to distinguish a current failure from a
previous one. The first new model response after compaction supplies a fresh
usage measurement. On a failed recovery, the adapter reports the reason
and keeps the pending work available. See the
[host recovery contract](../README.md#recover-a-context-constrained-resume).

A plain resume starts at the first unit of the selected task. Keep a
record of the last verified unit, revision, evidence file and remaining
work. After a restart or compaction, use this message:

```text
Read the selected task with Spec Slices. Compare existing evidence with
the current sources and unit definitions. Recheck any stale or missing
evidence. Resume after the last contiguous verified unit, then continue
the implementation and verification cycle through the remaining queue.
```

If the model declines the broad request before using tools, start with a
diagnostic prompt to identify the specific obstacle:

```text
Use Spec Slices to inspect the selected task now. Report the unit ID,
its acceptance check and the first concrete operation you can perform.
If you cannot run that operation, quote the exact error or restriction.
```

| Symptom | How to proceed |
|---|---|
| Pi cannot find a command | Check `pi list`, restart Pi and check both installation paths. Use the stable adapter. |
| The tokenizer is unavailable | Check the selected local model and server URL. Use [server configuration](../README.md#install-with-spec-kit) to select the endpoint. |
| No plan or no configured checks | Check the feature, its mappings and the exact ID. Inspect and approve the reviewed plan before retrying. |
| `failed`, `launch_error`, `timeout` or `not_run` | Inspect the first failing log and exit code. Correct the check or implementation. Later commands may have been skipped. |
| `changed_inputs` | Inspect the revision, task, evidence, plan and declared files. Recheck a stable candidate. |
| The same unit appears again | Check whether the previous call used `--after` with the current evidence. Confirm the parent checkbox before expecting a new task. |
| Missing or ambiguous task | Inspect the selected feature for duplicate IDs or an exhausted queue. Confirm completion against the original criteria before reporting it. |

## Queue conflicts

Version 0.6.16 checks declared closure dependencies before resuming. If a conflict appears, show the user both sources and ask which order or release classification is intended. See the [offline check](https://github.com/claytonfraga/spec-slices/blob/v0.6.16/README.md#check-the-closure-order-offline).

## TLC projects

Select `--feature .specs/features/NAME` for a TLC queue. Inspect `--task resume` and honor native approvals before executing work. [TLC slicing and limits](https://github.com/claytonfraga/spec-slices/blob/v0.6.16/README.md#slice-tlc-specifications).

## Choose an eligible task with the current model

Use the [assisted selection example](https://github.com/claytonfraga/spec-slices/blob/release/0.6/README.md#assisted-task-selection)
to preview migration and opt into assisted pull. Pi exposes
`spec_slices_select` to the active model. With `operation: candidates` the
model receives eligible IDs and a short page of alternatives. Pass
`next_offset` as `offset` for another page. Check the version before choosing.
Use `operation: claim` with `task`, `queue_version` and a short public `reason`
or omit all three for deterministic selection. Only a successful reservation
authorizes work. Pass `reservation.worker` as `worker_id` to
`spec_slices_resume`. After reconciling edits, use `operation: release` and
refresh the queue. The tool derives the worker ID from the current session.

The active session does not require a second model slot. It needs measured
context and respects explicit limits. Parallel dispatch remains a separate
operation. The CLI fallback uses `--current-session` for both query and
claim. Existing projects retain their declared queue policy. Verify each
unit with approved typed evidence before marking the task complete.
