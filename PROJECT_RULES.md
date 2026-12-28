# Route Arena project rules

## Regression cases belong with policy changes

Every change to scoring, weights, smoothing, thresholds, tie-breaking, history, eligibility, failover or recovery must include new deterministic regression coverage in the same change.

1. Reproduce the behavior that motivated the edit. For a bug, demonstrate the failing window on the old algorithm before fixing it. For a deliberate policy change, describe how the desired decision differs.
2. Add a contrasting case where the new rule must **not** act. For a threshold, test just below, exactly at and just above it. For a stateful change, include warmup, the event, recovery and enough subsequent windows to catch oscillation.
3. Use a reviewed scenario in `fixtures/starter-v1.json` for a decision sequence or a focused `unittest` for an invariant the fixture format cannot express. Cover both TCP and UDP when changing shared code. For a protocol-specific change, check that the other protocol keeps its behavior.
4. Choose expectations from the intended behavior before inspecting the candidate's output. Give each case a unique ID and a specific purpose. Use `expect` for a route, an explicit set of acceptable routes or `null` for total outage. Omit it only for context. Use `max_switches` when testing stability.
5. Keep existing regressions. If a contract intentionally changes, explain the old and new expectations. Do not remove failures, widen accepted routes or increase switch budgets just to make a run pass. When extending the starter fixture, verify its case and window totals in `test_cases.py` and update the README.

## Coverage guide

| Change | Failure to reproduce | Counterexample to keep |
|---|---|---|
| Latency or smoothing | Sustained slowdown with a healthy challenger | A single spike, common delay or near tie |
| UDP loss or jitter | Repeated impairment at similar RTT | Isolated missed reply and healthy TCP |
| Confirmation or affinity | Persistent advantage on one alternative | Alternating challengers and long healthy sessions |
| Eligibility | Primary disappears during confirmation | An unrelated backup fails while the primary is healthy |
| Recovery | All routes disappear and then one returns | Brief recovery followed by another failure |
| Learning or cold start | An unmeasured path appears cheaper than a proven path | No history, stale evidence or an unhealthy reference |

Use the rows relevant to the change. Keep route names generic. Preserve exact window order and the original units. Latency and jitter are milliseconds. Loss is a fraction from zero to one. A missing route must never win. When every route is unavailable, return no route.

## Comparable runs

Run from the repository root using the same interpreter, simulator, seed and episode count on both revisions. Save the baseline outside the checkout before editing. The output path must be new.

```sh
baseline_dir="$(mktemp -d)"
python3 simulate.py --days 10 --seed 42 --save "$baseline_dir/before.json"
```

After editing, run the offline suite and compare against that baseline.

```sh
python3 -m unittest -v
python3 cases.py
python3 simulate.py --trace example.jsonl
python3 simulate.py --days 10 --seed 42 --compare "$baseline_dir/before.json"
```

Score each window using the decision made before its observations became available. Keep histories independent across protocols and episodes. Never use hidden truth as a policy input. If the simulator or scoring changes, run both policies through the same evaluation code and check the input fingerprints.

Report TCP and UDP separately. Inspect missed opportunities, complete outages, switches, median and p95 latency, loss and tail variation. A drop in switches can conceal a failure to leave a degraded route. Investigate worsening metrics even when the average improves. Record the seed, fingerprint, failing cases and trade-offs before recommending a rollout.

## Incidents and privacy

Keep recordings, private fixtures and credentials outside this repository. Reproduce the relevant pattern with synthetic data. Label injected failures explicitly. An untried exit has no observed outcome. Report probe results, simulations and actual connection outcomes separately.

## Git and documentation

Start from an up-to-date main, work on a branch and stage only reviewed files. Keep [English](README.md) and [Russian](README.ru.md) documentation in sync in the same commit, including examples and scenario counts. Run the checks locally and scan the staged source for secrets before pushing. Open a pull request, verify CI at its head and verify main again after merge. Main builds a source archive identified by commit SHA with a SHA-256 checksum. Reserve semantic version tags for approved releases. A source archive does not imply a deployment.
