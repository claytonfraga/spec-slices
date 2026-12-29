# Changelog

## 0.8.0

- Apply the bundled requirements policy by default across Spec Kit hooks, Spec Slices work orders and the optional Pi adapter. Keep the policy and CLI independent of a specific harness.
- Add project-level `requirements.acceptance_automation` modes and validate them when the installed CLI loads project settings.
- Keep the policy available offline and require source-linked acceptance evidence, objective readiness/completion and focused context.
- Pass active client metadata through the generic `SPEC_SLICES_CONTEXT` contract. Host settings and session inspection remain in adapters.

## Earlier focused-context development

- Build token-budgeted work orders with exact references, dependency expansion, BM25 and source ranges.
- Keep local SQLite checkpoints and searchable episodes scoped by workspace and feature. Recheck task identity, revision, inputs and evidence before resuming.
- Add `/slice-focus`, `/slice-next` and `/slice-flow` for focused work and guarded serial session handoffs.
- Compact older tool results in focused model input while retaining original session records. Summarize logs offline with `--compact`.
- Keep the 0.6.1 Markdown format, existing commands, scheduler and BDD starter. No model or server settings are changed.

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
