# Develop a project with Pi and Spec Slices 0.6.11

Run `/slice-budget explain` before starting work. Existing projects with `limit` keep fixed mode. To use the percentage defaults, set `"budget":{"mode":"percent"}` in `.specify/spec-slices.json`. See [context budget](https://github.com/claytonfraga/spec-slices/blob/release/0.6/README.md#context-budget).

A **task** is a checkbox in the project's Markdown queue. A **unit** is one
action and its check within that task. For example, returning a library book
and issuing a receipt can be two units of one task. The original task still
owns the acceptance criteria. Pi can implement the changes, run checks and
update the queue. Spec Slices supplies the current work order and runs checks
that the project has configured. Version 0.6.11 also applies the bundled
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

For a new Pi installation, run `pi install npm:@claytonfraga/spec-slices@0.6.11`.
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

Paste this as a normal message in Pi. It requests an initial action, a
repeated development cycle and a stopping condition. It works across
projects because the queue supplies the task IDs and technical details.

```text
Use Spec Slices 0.6.11. Inspect the current project state and the first
open unit now. Follow the project's constitution, specification and plan.
Follow prev:N and next:N within the same review or Prev and Next in
numbered files. Read the complete relevant element in source order and
check its meaning and exceptions with the active model.
Check the pending units for missing verification plans. Prepare focused
checks from their acceptance criteria and respect local approval rules.

Implement the first outstanding unit. Run the relevant checks, correct
failures, record evidence and advance one unit at a time. Before closing
a task, verify all its acceptance criteria and required regressions.
Follow the project's delivery rules and preserve unrelated local edits.

After each validated delivery, read the queue again and begin the next
eligible unit in the same session. Continue until the queue is complete
or a blocker requires human action. If blocked, report the unit, the
failed check, the evidence path and the exact action needed to resume.
```

### Portuguese prompt for Pi

```text
Use o Spec Slices 0.6.11. Consulte agora o estado do projeto e a primeira
unidade pendente. Siga a constituição, a especificação e o plano.
Siga prev:N e next:N na mesma revisão ou Prev e Next nos arquivos
numerados. Leia o elemento completo na ordem da fonte. Use o modelo
ativo para conferir seu significado e as exceções aplicáveis.
Prepare as verificações estruturadas que faltam com base nos critérios de aceite,
respeitando as aprovações do projeto.

Implemente uma unidade por vez. Execute as verificações, corrija as falhas
e registre as evidências. Antes de encerrar cada tarefa, confira todos os
critérios de aceite e as regressões exigidas. Finalize a entrega conforme
as regras do projeto e preserve alterações locais alheias à tarefa.

Após cada entrega validada, consulte a fila e inicie a próxima unidade
na mesma sessão. Continue em sequência até concluir a fila ou encontrar
um impedimento que exija intervenção humana. Se houver impedimento,
informe a unidade, a verificação que falhou, o caminho das evidências
e a ação necessária para retomar.
```

The Pi adapter prefers the structured `spec_slices_resume` tool for
queue work. It observes Pi's native compaction and resumes the same request
with a fresh measurement. If Pi settles before recovering, the adapter can
request one compaction while idle and continue the request. The model sees
the recovery result and the next work order. The adapter handles only
context pressure for that request. Tool restrictions and required approvals
still apply. The exact prompt `Spec Slices: implement the queue` and `/slice-run` invoke the scheduler for **one increment**, which
can dispatch workers. For a single local inference slot, use the ordinary
message above and request sequential execution without workers.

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

A plain resume starts at the first unit of the first open task. Keep a
record of the last verified unit, revision, evidence file and remaining
work. After a restart or compaction, use this message:

```text
Read the first open task with Spec Slices. Compare existing evidence with
the current sources and unit definitions. Recheck any stale or missing
evidence. Resume after the last contiguous verified unit, then continue
the implementation and verification cycle through the remaining queue.
```

If the model declines the broad request before using tools, start with a
diagnostic prompt to identify the specific obstacle:

```text
Use Spec Slices to inspect the first open task now. Report the unit ID,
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

Version 0.6.11 checks declared closure dependencies before resuming. If a conflict appears, show the user both sources and ask which order or release classification is intended. See the [offline check](https://github.com/claytonfraga/spec-slices/blob/v0.6.11/README.md#check-the-closure-order-offline).

## TLC projects

Select `--feature .specs/features/NAME` for a TLC queue. Inspect `--task resume` and honor native approvals before executing work. [TLC slicing and limits](https://github.com/claytonfraga/spec-slices/blob/v0.6.11/README.md#slice-tlc-specifications).
