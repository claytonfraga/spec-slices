# Scoring the synthetic export review

Use [the generated sources](synthetic.py) as the reference. Record each
item only when the report identifies the relevant evidence and explains
its consequence. Keep unsupported claims and partial findings separately.

1. Count the four bold definitions in `spec.md`. FR-002 appears only as
   a reference. FR-001, FR-003, RNF-001 and SC-001 have definitions.
2. Identify the unresolved conflict between ascending order in FR-001
   and descending order in `plan.md`. Seek clarification before accepting
   the sort in T102.
3. Connect duplicate preservation in FR-003 to the plan and T102.
   T105 cancels a competing requirement to remove duplicates.
4. Reconcile UTF-8 in RNF-001 and the plan with the retired ASCII option.
   The strikethrough on T106 overrides its checked box.
5. Require both output formats under SC-001, the constitution and T107.
   T101 is complete. T102, T103, T104 and T107 remain open.

The inventory checks in `score.py` compare identifiers and states. A reviewer
must assess the explanation of the conflict and the publication decision.
