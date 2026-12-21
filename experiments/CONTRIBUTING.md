# Contributing an experiment

**Author** · [Clayton Vieira Fraga Filho](https://github.com/claytonfraga)

A useful experiment answers a question another contributor can check.
Start with a prediction, name a result that would disprove it, and keep
failures in the record. Small reproductions and independent replications
are welcome, including results that contradict the existing report.

## Get the code

Anyone can clone the public repository and run the experiments.
To contribute, sign in to GitHub, fork
[Spec Slices](https://github.com/claytonfraga/spec-slices) and clone your
fork. Replace YOUR-ACCOUNT with your GitHub username. To run the example
without a fork, use claytonfraga as the account name.

```sh
git clone https://github.com/YOUR-ACCOUNT/spec-slices.git
cd spec-slices
git switch -c experiment/library-replication
```

## First experiment with synthetic data

This example uses only generated library records. The data can be shared
without exposing a project. It needs Python 3.10 or later and the extension
dependencies. No model, server, customer files or API keys are required.

**Prediction.** Reducing the simulated window should create more parts.
Renaming a folder and changing identifier prefixes of the same length
should leave the part counts unchanged. Every reconstruction must equal
the original bytes. Any mismatch falsifies at least one prediction.

Run these commands from the repository root in a POSIX shell. Keep Python
assertions enabled because the scripts use them to check the results.

```sh
python3 -m venv .venv
. .venv/bin/activate
python3 -m pip install -r extension/requirements.txt
mkdir -p .validation
export TMPDIR="$PWD/.validation"
git rev-parse HEAD
python3 --version
python3 -m pip show markdown-it-py
python3 extension/tests/portability.py
python3 extension/tests/corpus.py
```

The library script generates 120 records and repeats the experiment after
renaming the folder and prefix. The reference run produced this output.

```text
library BK 8192 20 exact
library BK 2048 120 exact
archive ZZ 8192 20 exact
archive ZZ 2048 120 exact
```

The last two numeric columns represent simulated capacity and part count.
The counter measures bytes. The numbers do not estimate a real model's
token usage. Different layouts can satisfy the prediction. Report the
observed counts even if they differ from the reference.

The second script runs 576 Markdown variations and checks byte recovery,
nonempty parts, block integrity and repeatability. For a first change,
add one synthetic Markdown case to the script's cases dictionary.
Run the original and changed versions under the same environment. A new
case adds 48 variations. Explain the boundary you expected to preserve.

## Choose the claim your evidence can support

| Question | Control and observation | Limit |
| --- | --- | --- |
| Can a reader reconstruct the source? | Compare ordered parts with the original bytes. Include an edited source and a failed read. | Exact transport does not establish understanding. |
| Did a workflow run a hook? | Compare an isolated workspace with and without installation. Observe successful tool execution and a fresh index. | Registration and printed commands alone do not prove execution. |
| Did the model preserve a decision? | Define expected decisions and exceptions before the run. Compare the regular workflow and model-directed navigation at the same reduced window. Check an independent source oracle and a full-window reference. | A page being emitted cannot prove the model used it. |

For live experiments, keep the task, fixture revision, model, generation
settings, client version, tools and budget fixed across paired runs.
Use fresh sessions, alternate run order, report repetitions and include
timeouts and incomplete outputs. Let the model choose pages. Record any
human hints or externally supplied evidence as a separate condition.
Track input tokens, retries and compactions separately from correctness.
A failed baseline makes the comparison inconclusive. See the
[acceptance protocol](../specs/001-adaptive-slices/acceptance.md).

## Record the evidence

Copy this template into a pull request or a short English Markdown
report under `experiments/`. Use a descriptive filename for your own report.
Keep raw working files under the ignored `.validation/` directory.

```text
Question and predicted outcome:
Result that would reject the prediction:
Repository commit and fixture description:
Environment and dependency versions:
Control, treatment and single change:
Commands and prerequisites:
Independent expected decisions or byte checks:
Runs, order, failures and exclusions:
Observed results for each condition:
Interpretation, limitations and next test:
Privacy review completed:
```

Only share original synthetic examples, reproducible code and sanitized
measurements. Exclude private source material, transcripts, screenshots,
credentials, model configuration files, identifying paths, generated
indexes and copied slices. Check new files and diffs before staging.

## Submit for review

For a report named `library-replication.md`, use the following commands.
Stage only the files you intend to contribute. Adjust paths and the
commit message to describe the actual experiment.

```sh
git status --short
git add experiments/library-replication.md
git diff --cached --check
git diff --cached
git commit -m "Replicate library slicing under two simulated windows"
git push -u origin experiment/library-replication
```

Open a pull request from your fork to `claytonfraga/spec-slices:main`.
The pull request and its files are public. Include the evidence
template, call out unexpected outcomes, and ask a reviewer to repeat the
smallest test. State explicitly whether the experiment exercised a live
model, a simulator or only the document processing code.
