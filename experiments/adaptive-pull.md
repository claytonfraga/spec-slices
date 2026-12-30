# Adaptive pull comparison

The same synthetic queue is exercised against v0.6.13 (9190afa) and the
0.6.14 candidate. This measures admission, with no inference throughput claim.
The four tasks have disjoint paths, two in US34 and two in US23. The portable
host fixture reports a window of 32,768 tokens and 100 tokens in use.

| Scenario | 0.6.13 | 0.6.14 |
|---|---|---|
| 0 isolated workers | Rejected value | No grant |
| 1 | T132 | T132 |
| 2 | T132, T075 | T132, T068 |
| 3 | T132, T075 | T132, T068, T075 |
| 4 or 8 | T132, T075 | T132, T068, T075, T076 |
| Strict order, 4 | T132 | T132 |
| Task scopes without a ceiling | Rejected manifest | All four |
| T068 writes T132's file, project cap 2 | Unsupported scope fields | T132, T075 |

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
python3 -B experiments/adaptive_pull.py .
PYTHONPATH=extension python3 -B -m unittest discover -s extension/tests
node --test extension/tests/pi.test.mjs
npm exec --yes --package=@earendil-works/pi-coding-agent@1.12.0 -- node extension/tests/pi-adaptive-live.mjs
```

The last test uses actual Pi processes, local Git worktrees and a loopback
provider with three simulated slots. Two requests stay in flight while
T132 finishes. T076 must arrive before the other two finish. No task is
checked off. Other tests exercise simultaneous CLI processes contending
for one free slot, changed revisions, interrupted writes, lease expiry
and gate evidence. Claude and Gemini telemetry is simulated. This does
not benchmark a particular language model, hardware or cloud deployment.

## Recovery

Stop dispatching and reconcile pending worktrees before changing versions.
Keep the original queue and evidence. To restore the previous behavior,
restore the previous scheduling files, including the original explicit
worker ceiling and story paths. Remove fields unsupported by the old CLI.
Reinstall the matching v0.6.13 archive and adapter from the
[previous release](https://github.com/claytonfraga/spec-slices/releases/tag/v0.6.13).
Keep backups of overrides and inspect the restored queue before dispatching.
