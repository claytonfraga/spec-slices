# Synthetic experiments

Spec Slices lets local and hosted language models read selected passages
when a specification exceeds the available context. These experiments
measure document access and preservation. A shorter input can matter on
resource-constrained machines, but token counts alone cannot establish
a reduction in latency or memory use.

All examples start from generated data. The [contributor guide](CONTRIBUTING.md)
describes the controls for independent replications.

## Offline replay

Install the Python dependencies from `extension/requirements.txt`. From the
checkout root, run the following commands in a POSIX shell with assertions
enabled. Use an empty temporary directory for each run.

```sh
exp="$PWD/experiments"
work=$(mktemp -d)
(
  set -eu
  cd "$work"
  python3 -B "$exp/synthetic.py"
  python3 -B "$exp/full.py"
  python3 -B "$exp/score.py"
  python3 -B "$exp/route.py"
  python3 -B "$exp/coverage.py"
  python3 -B "$exp/managed.py"
)
```

`synthetic.py` writes identical `base/` and `slices/` trees for a fictional
row export, creates a literal dictionary in `keys.json` and runs the CLI
against the second tree. The offline counter measures UTF-8 bytes.

`full.py` checks ordered reconstruction and builds eight evidence packets.
`score.py` reports the source inventory even when there are no model answers.
`route.py` selects intact ranges using the supplied literals. `coverage.py`
compares those selections with full reviews, checking offsets, identifiers,
cancellations and byte coverage. `managed.py` runs independently on fresh
temporary copies. It tests publication of indexes, literal lookup, page
delivery, repeat reviews and restoration with socket access disabled.

See the [observations](results.md), [budget comparison](hybrid-budget.md),
[synthetic scoring criteria](rubric.md) and [evidence comparison](evidence-gate.md).
For context fit and document preservation, run
`PYTHONPATH=extension python3 -B -m unittest discover -s extension/tests -p test_fit.py`
from the checkout root.

## Optional model runs

These are separate experiments. Use only an isolated Pi profile with an
explicitly selected local model. Keep model configuration, prompts, logs,
answers and private data outside the repository. No model is required for
the offline replay.

From the generated working directory, set `PI_CODING_AGENT_DIR` to the
absolute path of an isolated profile at `$work/agent`. Set `PI_PROVIDER`
and `PI_MODEL` to the configured provider and model IDs.

- `sh "$exp/run.sh"` submits E through L sequentially without tools.
  E, F and K ask for requirement definitions. H, G and L ask for task
  states. The first condition in each group includes every source, the
  second supplies the relevant document as slices and the third supplies
  that document directly. I and J compare all originals with all slices.
  Run `python3 -B "$exp/score.py"` again to score inventories and review
  the cross-document reports manually against the [rubric](rubric.md).
- `python3 -B "$exp/navigation.py"` asks Pi to choose searches and pages
  for two synthetic task states. Use `--resume` only with the same prompts.
- `python3 -B "$exp/preserve.py" original 16384` stages complete documents
  before requesting the consistency report. Use `parts` for the externally
  selected passages. The isolated `agent/models.json` must contain exactly
  one provider with one model. The same pair can run at 24576. Run
  `python3 -B "$exp/trace.py"` to inspect the event trail. The optional
  `summary` mode requires an original run with a recorded compaction.

The router receives its queries in advance. Report externally chosen
passages separately from pages selected by a model. Keep unsuccessful
runs in the experiment record.
