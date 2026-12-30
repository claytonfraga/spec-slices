# Adaptive pull comparison

The same synthetic queue ran against v0.6.13, v0.6.14 and the current
checkout. The current checkout matched the v0.6.14 results below.
The four tasks have disjoint paths, two in US10 and two in US20. The portable
host fixture reports a window of 32,768 tokens and 100 tokens in use.

| Scenario | 0.6.13 | 0.6.14 |
|---|---|---|
| 0 isolated workers | Rejected value | No grant |
| 1 | T101 | T101 |
| 2 | T101, T103 | T101, T102 |
| 3 | T101, T103 | T101, T102, T103 |
| 4 or 8 | T101, T103 | T101, T102, T103, T104 |
| Strict order, 4 | T101 | T101 |
| Task scopes without a ceiling | Rejected manifest | All four |
| T102 writes T101's file, project cap 2 | Unsupported scope fields | T101, T103 |

In the old planner, path discovery merged both write sets, candidate selection
removed a second story member and admission checked the story a second time.
A strict rank still limits the eligible set. A missing host measurement now
prevents a grant even when the project permits several tasks.

## Reproduce

From a checkout with the release tags and Python requirements installed, run

```sh
base=$(mktemp -d)
git archive v0.6.13 | tar -x -C "$base"
python3 -B experiments/adaptive_pull.py "$base" --baseline
candidate=$(mktemp -d)
git archive v0.6.14 | tar -x -C "$candidate"
python3 -B experiments/adaptive_pull.py "$candidate"
python3 -B experiments/adaptive_pull.py .
PYTHONPATH=extension python3 -B -m unittest discover -s extension/tests
node --test extension/tests/pi.test.mjs
npm exec --yes --package=@earendil-works/pi-coding-agent@1.12.0 -- node extension/tests/pi-adaptive-live.mjs
```

The last test uses actual Pi processes, local Git worktrees and a loopback
provider with three simulated slots. Two requests stay in flight while
T101 finishes. T104 must arrive before the other two finish. No task is
checked off. Other tests exercise simultaneous CLI processes contending
for one free slot, changed revisions, interrupted writes, lease expiry
and gate evidence. The host measurements are simulated.

## Recovery

Stop dispatching and reconcile pending worktrees before changing versions.
Keep the original queue and evidence. To restore the previous behavior,
restore the previous scheduling files, including the original explicit
worker ceiling and story paths. Remove fields unsupported by the old CLI.
Reinstall the matching v0.6.13 archive and adapter from the
[previous release](https://github.com/claytonfraga/spec-slices/releases/tag/v0.6.13).
Keep backups of overrides and inspect the restored queue before dispatching.
