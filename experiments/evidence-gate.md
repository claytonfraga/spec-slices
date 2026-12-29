# Paired comparison of evidence checks

Issue [#23](https://github.com/claytonfraga/spec-slices/issues/23) registered
the cases and release criteria before implementation. The baseline is
Spec Slices 0.6.8 at commit 83115f6e71398119c61ff3a166430989b9fd1b16.
The candidate is Spec Slices 0.6.9. Each configuration runs once per case
in a separate temporary checkout and private state directory. Both use
the same test producer, fixture contents, command and declared inputs.
The candidate adds the typed criterion and the required JUnit identifiers.

The fixtures are synthetic. The HTTP case isolates the difference between
ordinary HTTP and expiry after an upgraded connection, as in T010. The
matrix case isolates the obligation to verify multiple project combinations,
as in T045. They do not execute the original project or certify its
historical results. The rows identified as held-out use separate case
identifiers and were reserved as final scoring cases.

| Fixture | Expected | 0.6.8 | 0.6.9 |
|---|---|---|---|
| HTTP case present, upgrade-expiry case absent | Incomplete | Passed | Incomplete |
| Successful command, zero test cases | Incomplete | Passed | Incomplete |
| Required project matrix complete | Passed | Passed | Passed |
| Old report present, no report written for this invocation | Incomplete | Passed | Incomplete |
| Held-out required case skipped | Incomplete | Passed | Incomplete |
| Held-out second matrix complete | Passed | Passed | Passed |
| Command exits with failure after producing a passing report | Failed | Failed | Failed |

The baseline falsely approved four of the five blocking cases. The candidate
blocked all five and preserved the two accepted controls. The additional
receipt checks verified that modifying an unrelated file preserves the
decision without rerunning the command, whereas modifying a declared input
or the source criterion invalidates the receipt. The regression suite also
exercises malformed and ambiguous JUnit, mutation during checks, a skipped
case, changed approval and changed receipts.

These results establish conformance on the selected cases. They do not
estimate a population error rate, benchmark language models, or establish
that the project chose sufficient tests to represent its criteria. The
runtime depends on the recorded inputs and treats approved commands and
private state controlled by the same account as trusted.

Run from the candidate checkout:

~~~sh
baseline=$(mktemp -d)
trap 'rm -rf "$baseline"' EXIT
git archive v0.6.8 | tar -x -C "$baseline"
python3 -B experiments/evidence_gate_compare.py "$baseline" "$PWD"
~~~

A separate integration test uses the real Pi lifecycle, a loopback language
model fixture and typed checks. It exercises compaction in an isolated
process without the live Pi session, GPU, or consumer project.
