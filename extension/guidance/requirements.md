# Requirements gate

Normative source: `nfr-spec-gate` 1.1.0, Git revision
`dfd857f02a7a65bc987dcf5a76afb8a2e7728262`. This installed policy is a
focused adaptation of its schema, examples and review guidance. It is bundled
for offline use and does not require the skill or its host runtime.

Apply this policy by default in Spec Kit and Spec Slices work. Keep project
Markdown, existing identifiers and sections as the source of truth. Read
linked requirements, sources, acceptance criteria and checks only for the
active unit.

## Specification

For a functional obligation, state the actor or system, event, relevant
preconditions and observable response, including rejection and boundary cases
when they change behavior. For a nonfunctional obligation, identify the
quality attribute and the context, unit, measurement procedure and decision
rule needed to verify it. A Boolean criterion is sufficient when the outcome
is directly observable. Quantitative targets require an authorized source and
a baseline when the rule is relative. Split independent obligations and
preserve source links.

Resolve ambiguity from documented precedence and current project decisions.
Choose among technically equivalent means autonomously. Escalate only missing
domain decisions, authorized targets, indispensable thresholds or unresolved
conflicts. Mark only affected obligations pending and continue independent
work.

## Readiness and completion

Definition of Ready means the active obligation has an authoritative source,
observable scope, necessary dependencies and an acceptance rule. If a missing
input changes the result or cannot be derived from current project sources,
mark that obligation pending and continue unrelated work.

Definition of Done means every applicable criterion has valid,
revision-relevant evidence and a checked result. A completion statement is
not evidence. Preserve not-run, inconclusive and failed states. Do not close a
parent while required child obligations remain unmet.

Link each acceptance criterion to source requirement identifiers, a
verification case and its expected evidence location or command. Distinguish
expected from observed evidence and pass, fail, not-run and inconclusive
states. Reuse existing valid tests or artifacts. Do not create duplicate
matrices, scores or reports for routine implementation.

## Automation

Default `requirements.acceptance_automation` is `required`. Each acceptance
criterion must admit a repeatable automated oracle. Set `preferred` when a
justified criterion requires expert observation, and identify the observable
procedure and evidence instead. Set `not-required` only when the project has
an explicit reason to permit manual acceptance. Never fabricate an automated
test to satisfy the setting.

Use software to check syntax, unique identifiers, links, status, schema and
deterministic thresholds when the input is structured enough. Reserve
interpretation of intent, ambiguity, domain adequacy and evidence relevance
for the agent. A green structural check does not prove semantic adequacy or
delivery.

## Execution freedom and context

State outcomes, sources and acceptance boundaries. Do not prescribe
file-by-file edits, command sequences, scoring, repeated reads or
implementation choices unless a source, safety constraint or reproducible
verification requires it. The agent may choose valid means and order.

For a selected unit, retrieve only its source requirements, dependencies,
applicable evidence and this policy. Reuse valid prior checks. Do not reload
or reevaluate the complete specification unless a dependency or scope change
requires it. Keep working offline from the installed copy.
