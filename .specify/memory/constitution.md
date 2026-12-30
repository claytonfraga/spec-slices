# Spec Slices Constitution

1. Treat source documents as authoritative and immutable during indexing.
2. Use public Spec Kit interfaces and keep host and domain assumptions out of the core.
3. Preserve unknown values. Refuse incomplete selections and surface failures.
4. Test changes against observable outcomes. Distinguish simulated, local and live evidence.
5. Write repository content in English. Require regression tests for defects.
6. Specify functional and nonfunctional obligations as observable, verifiable and traceable requirements. Use the installed requirements policy by default. Keep readiness and completion evidence-based, automate objective acceptance by default, and leave semantic judgments to the agent.
7. Preserve agent autonomy over valid strategies and work order. Resolve ambiguity from governing sources, escalate indispensable decisions only, and continue work independent of a blocker.

Amendments must explain the affected guarantee and its replacement test.

Amendment 1.1.0 (2026-12-28): Adds default traceable, evidence-based requirement
readiness and completion, automated acceptance by default, and agent autonomy
with scoped blockers. Regressions: test_requirement_policy_defaults_and_project_overrides,
the unit work-order checks, and the full Pi extension suite.

Version: 1.1.0 | Ratified: 2026-12-20 | Last Amended: 2026-12-28
