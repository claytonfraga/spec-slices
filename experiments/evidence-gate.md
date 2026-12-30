# Comparing evidence checks on synthetic data

The [comparison script](evidence_gate_compare.py) generates export and
import cases in separate temporary directories. A Python command emits a
JUnit report or simulates an absent artifact. The control uses a plain
verification command from v0.6.8. The current checkout requires an explicit
criterion and named test cases. Both receive the same inputs.

| Synthetic case | Expected | Plain verification | Typed gate |
| --- | --- | --- | --- |
| Preview only, complete export required | Incomplete | Passed | Incomplete |
| Successful command, zero test cases | Incomplete | Passed | Incomplete |
| Both export formats verified | Passed | Passed | Passed |
| Old report only | Incomplete | Passed | Incomplete |
| Required import case skipped | Incomplete | Passed | Incomplete |
| Both import formats verified | Passed | Passed | Passed |
| Failed command with a passing report | Failed | Failed | Failed |

One run per case with Python 3.14.4 produced the decisions above. The
comparison also confirmed that changing a declared input or criterion
invalidated the export receipt. An unrelated edit preserved the decision
without rerunning the command. The test cases are synthetic and measure
the behavior of the gate under these inputs.

From a checkout with the v0.6.8 tag, run the following commands.

```sh
baseline=$(mktemp -d)
git archive v0.6.8 | tar -x -C "$baseline"
python3 -B experiments/evidence_gate_compare.py "$baseline" "$PWD"
```

The separate `evidence_gate_playwright.py` experiment takes the path to
a local `node_modules` containing `@playwright/test`. It verifies JUnit
case names from two synthetic configurations and reuses a typed receipt.
