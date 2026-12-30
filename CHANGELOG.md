# Changelog

## 0.9.1

- Separate Pi package commands from Spec Kit project commands in the quick start.
  Ship the full reference in both archives and verify the release links and
  documented commands against the packaged adapter. The runtime is unchanged.

## 0.9.0

- Assess the active Markdown against the measured context before slicing.
  A fitting specification remains intact. Missing usage stays unknown.
- Read tasks by exact ID and inspect literal declarations with `--facts`.
  The calling model interprets requirements and dependencies.
- **Breaking change.** Remove scheduling, worker reservations, automatic
  continuation, queue management, hardware probes and implicit task selection.
  Use `--verify-unit` or `--gate-unit` explicitly for approved checks.
- Replace the Pi orchestration tools with a read-only assessment. Preserve
  document restoration, budget discovery, source navigation and evidence checks.

## Earlier releases
Historical entries below describe retired interfaces.

## 0.6.16

- Let read-only queue queries share a POSIX lock and retry short contention
  before entry. Keep mutations and evidence checks exclusive.

- Include members declared in an enabled scheduling manifest in assisted
  story gates. Diagnose contradictory membership before admission.
- Support an explicit choice in one measured session without requiring a
  pool. Add a session-scoped selection tool to the optional Pi adapter.
- Replace project-derived benchmark inputs and examples with synthetic data.

## 0.6.15

- Add opt-in assisted selection to pull queues. Inspect all candidates,
  choose by full ID and version, then reserve under the existing lock.
  Keep deterministic selection and legacy order policies.
- Preview prerequisites, acceptance gates, preserved evidence and potential
  migration conflicts without writing to the workspace.
- Check typed receipts for each assisted increment and its dependencies.
  Retain worker identity across structured resume and context recovery.

## 0.6.14

- Pull independent tasks in one story and across stories. Preserve the
  strict queue, flexible groups and explicit project ceilings. Omit
  `max_workers` for adaptive capacity.
- Add task write scopes, shared reads, exclusive resources and priorities.
  Report pending dependencies, active reservations and capacity limits.
- Distinguish total, occupied and free isolated workers. A missing
  measurement or zero capacity blocks new batch grants. Current-agent
  previews remain available. Refresh the host snapshot on each vacancy.
- Check reservations against relevant Git changes and verification inputs.
  Reconcile old Git leases without a revision before renewing them.
- Include portable context and story schedule schemas, CLI reproduction
  and regression cases for competing processes and capacity changes.

## 0.6.13

- Share pull admission between resume, next, offline supervision and batch planning.
- Respect declared waits, flexible peers, story predecessors and active reservations.
- Add dependency-based pull order, portable worker capacity and local worker leases.
- Test concurrent requests, changing policies and continuous Pi work around a blocked task.

## 0.6.12

- Expose a read-only queue-state command for lifecycle adapters and CI.
- Add Pi queue supervision across normal turn stops, with explicit start,
  cancellation, dependency preflight and bounded no-progress retries.
- Verify the transition between independent tasks and the stalled case in Pi 1.12.0 with
  a deterministic model fixture.

## 0.6.11

- Preserve complete Markdown elements when they fit. Link oversized elements across review pages and editable files in both directions.
- Keep navigation separate from source bytes, task offsets and hashes. Validate continuation links on read and restoration. Read existing v1 indexes and emit v2 only for documents with continuations.
- Guide the active model through all parts of a relevant element before it evaluates meaning, exceptions and acceptance criteria.

## 0.6.10

- Read the active Codex session window and last usage. Accept host snapshots and remote Pi sessions without a local model server.
- Report the counter and context source. Support local tokenizer files and labelled byte estimates. Reject reviews after a tokenizer change.

## 0.6.9

- Bind opt-in unit checks to an exact criterion and freshly produced JUnit case results.
- Expose a versioned offline gate decision and validate its local receipt without rerunning commands.
- Preserve legacy unit checks and automatic context recovery. Typed checks also apply during manual verification and resume.
- Compare evidence decisions against 0.6.8 in CI and exercise the gate during real Pi recovery with a local model fixture.

## 0.6.8

- Treat context pressure during a unit resume as a recoverable state with a dedicated exit status, a saved attempt and budget diagnostics (#20).
- Add a structured Pi resume tool that uses native compaction, measures fresh context and retries the same work order once. Keep the unit verification and acceptance checks in force.
- Publish a host-independent recovery contract and test it through the real Pi lifecycle with a local model fixture.

## 0.6.7

- Add a TLC document reader and explicit feature selection across profiles (#11). Keep native TLC files intact and use the shared context budget, lossless slicing engine and closure checks.
- Link TLC work items to requirement IDs and explicitly referenced checks without executing native commands.

## 0.6.6

- Detect impossible queue and acceptance dependencies before publishing indexes or resuming work (#10).
- Add offline `--check-order`, versioned closure policies, flexible groups, post-acceptance releases and diagnostics with both sources. Keep existing task documents and evidence intact.

## 0.6.5

- Apply the bundled requirements gate by default in Spec Kit templates, task work orders and Pi guidance.
- Link observable functional and nonfunctional criteria to authoritative sources and revision-relevant evidence. Keep readiness and completion objective.
- Add `requirements.acceptance_automation` with `required` as the default and documented manual-observation modes.
- Package the policy for offline use and preserve the 0.6.4 task, verification, budget and document formats.

## 0.6.4

- Resolve per-slot percentage budgets with configurable bounds, strict headroom and Pi output protection. Preserve fixed project limits.
- Add `/slice-budget explain`, CLI diagnostics, schema and offline replay results.

## 0.6.3

- Bundle the full Pi workflow guide, English and Portuguese prompts, verification examples and recovery instructions.
- Link directly to the guide from npm and the Pi gallery. Keep the 0.6.2 runtime and command set.

## 0.6.2

- Add approved unit check plans and offline manual execution through `--verify-unit` and `/slice-verify`.
- Run the same configured checks before returning a work order requested with `--task resume --after`.
- Keep structured results and complete logs in private local state. Preserve the 0.6 task and Markdown formats.

## 0.6.1

- Publish the Pi tarball using an explicit local path and exercise that path with a dry run before publishing.
- Update installation, Gherkin and trusted publishing instructions.

## 0.6.0

- Bootstrap a project-local Playwright-BDD suite from either package. Validate Portuguese Gherkin against shared steps and attach browser screenshots to each step.
- Guide Pi and Spec Kit acceptance tasks through generation, validation and execution. Verify the packaged starter in CI.

## 0.5.0

- Preserve complete hyphenated task IDs and recognize bold Markdown task labels across lookup, indexes, scheduling and the Pi adapter.
- Preview capacity-aware scheduling and resume one verified task unit at a time. Integrate and validate increments individually.
- Install the Pi adapter from a Git tag or the Pi package. The built Pi tarball contains the Python runtime and its dependencies.
- Test and package each release tag in GitHub Actions. npm publishing uses a trusted publisher.
