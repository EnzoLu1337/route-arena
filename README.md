# Route Arena

**English** · [Русский](README.ru.md)

Route Arena picks one exit for each new measurement window. It keeps independent
TCP and UDP histories, waits for a consistent lead before switching healthy
paths and reacts to a failed path on the first observation. It runs offline
with Python 3.9+ and the standard library.

The output is a routing decision. The caller collects samples, applies decisions
to new connections and decides what to do when every route is down. Existing
connections stay under the caller's control.

## Try it

```sh
python3 -m unittest -v
python3 route_arena.py < example.jsonl
```

The example starts UDP on `east`. Two bad windows move it to `west`.
An independent TCP failure triggers immediate failover. The last UDP window
returns `null` because both paths failed.

## Check a policy change offline

Run `python3 cases.py` for the [starter suite](fixtures/starter-v1.json).
It checks 22 hand-authored scenarios, covering 657 decision windows. For one
case use `python3 cases.py --case tcp-setup-spike`. The process exits nonzero
on a mismatch, an impossible expectation or an exceeded switch budget.

Each case starts with a fresh selector. A step is a complete snapshot.
Numbers are milliseconds, `null` means a failed path, and objects accept
the measurement fields described below. An omitted route was withdrawn.
The decision follows the observation and applies to the **next** window.

```json
{
  "version": 1,
  "cases": [{
    "id": "short-outage",
    "mode": "udp",
    "purpose": "Fail over immediately and ignore an unstable recovery.",
    "max_switches": 1,
    "steps": [
      {"samples": {"a": 20, "b": 35}, "expect": "a", "repeat": 3},
      {"samples": {"a": null, "b": 35}, "expect": "b"},
      {"samples": {"a": 20, "b": 35}, "expect": "b"}
    ]
  }]
}
```

### Turn an incident into a regression test

1. Copy the relevant fixed-path samples and nearby context into a new suite
   **outside the repository**. Include warmup history. A short excerpt may
   start with different moving averages than the original session.
2. Replace names with aliases and discard identifiers, secrets and timestamps.
   Never use the previous algorithm's decisions as the expected answer.
3. Give each case an ID, a purpose and a mode. Set `expect` to the required
   path, a list of acceptable alternatives or `null` for total failure.
   A repeated step checks every repetition. Omit `expect` for context-only
   windows. At least one expectation is required per case.
4. Optionally set `max_switches` to limit changes between nonempty selections,
   including across gaps. Run `python3 cases.py /path/to/private-suite.json`.
   Only add synthetic reproductions to the public fixtures after review.

### Compare policies

Run `python3 -m unittest` for the pass/fail scenarios, then
`python3 simulate.py` for a synthetic day. No proxy core, credentials, network
access or wall-clock sleeps are required. The tests cover transient spikes,
repeated degradation, loss, alternating challengers, common delay, complete
outages, missing paths and recovery. CI runs them on pushes and pull requests.

To compare two revisions, keep the simulator, Python version, seed and episode
count the same. Run the first command before editing the policy and the second
afterwards. The report file must be new.

```sh
python3 simulate.py --days 10 --seed 42 --save baseline.json
python3 simulate.py --days 10 --seed 42 --compare baseline.json
```

`delta` is current minus baseline. A negative switch count means fewer route
changes. A higher miss count means more windows without a usable selection
when an alternative was up. Check both. The simulator refuses to compare
different input fingerprints.

Each day starts with empty state and one warmup, followed by 480 scored
three-minute windows per protocol. The four paths experience a shared delay,
individual slowdowns, an outage, a withdrawal, sustained UDP impairment,
a global outage and recovery. Days repeat the event schedule with different
random noise. Only noisy observations reach the policy. Scoring uses the
previous decision and the hidden path state for the next window. This models
route choice, not throughput, actual calls or another proxy implementation.

### Replay measurements

```sh
python3 simulate.py --trace example.jsonl
```

Replace the example with local snapshots of **all candidate paths** in the
JSON Lines format below. Keep names anonymous and recordings out of Git.
The first sample for each protocol initializes the selector. Without independent
ground truth, the evaluator uses each later observation as a proxy for actual
quality. Frozen input cannot capture the effects of moving traffic between
paths. Validate promising changes on a separate live trial.

| Metric | Interpretation |
| --- | --- |
| `windows` | Scored intervals, excluding warmup |
| `switches` | Changes between nonempty routes used within each episode |
| `unavailable` | No path could serve the interval |
| `missed` | At least one path was usable, but the prior selection was missing or down |
| `median_ms`, `p95_ms` | Nearest-rank delays of usable selections |
| `p95_variation_ms`, `mean_loss_pct` | Variation and mean per-window loss on usable selections |

Unavailable and missed windows are excluded from latency and loss statistics.
Read their counts alongside percentiles.

## Use it in a measurement loop

```python
from route_arena import Balancer, Sample

voice = Balancer("udp")
decision = voice.update({
    "east": Sample(ms=15, jitter=4, loss=0.02),
    "west": Sample(ms=24, jitter=1, loss=0),
})
assert decision.route == "west"
print(decision.reason, decision.costs)
```

Keep a balancer instance for each independent service and protocol. Feed it
one complete snapshot per interval, including measurements of alternative
paths. Missing paths become ineligible and their history is discarded.
Use stable nonempty route names. An empty snapshot clears the selection.
The caller must enforce cadence and sample freshness.

## JSON Lines

Each input line holds `mode` (`tcp` or `udp`) and a `samples` object keyed by
route ID. The CLI keeps one balancer per mode for the life of the process.
Each measurement uses the following fields.

| Field | Unit | Suggested measurement |
| --- | --- | --- |
| `ms` | ms | TCP time to first byte or median warmed UDP round trip |
| `jitter` | ms | Mean absolute difference between successive UDP round trips, default 0 |
| `loss` | fraction | Unanswered share from 0 to 1, default 0 |

Use `{"ms": null, "loss": 1}` for complete failure. Supply a fraction such as
0.02 for 2% loss. A UDP round-trip variation estimate cannot measure one-way
playout jitter. Measure startup separately to keep a cold handshake from
dominating the steady-state estimate.

Each output contains `prior`, `next`, `costs`, `mode` and `reason`.
When benchmarking, score **prior** against the current window. Scoring
**next** on the measurements that produced it leaks future information.
Exclude the initial window from comparisons.

## Selection policy

1. Compute a cost in milliseconds. TCP uses `ms + 1000 × loss`. UDP uses
   `ms + 2 × jitter + 500 × loss`. These weights are starting assumptions.
2. Smooth each path using 60% previous cost and 40% latest cost. Initialize a
   new path from its first measurement. Resolve exact ties by route name.
3. Switch immediately if the current path disappears or loses every sample.
   If no candidate remains, return `unavailable`.
4. A healthy path keeps its place unless the same challenger saves at least
   3 ms and 12% on both fresh and smoothed costs for two consecutive windows.
   This prevents a single outlier from supplying two votes after smoothing.
   Reasons are `initial`, `hold`, `confirm`, `improved`, `failover` and
   `unavailable`.

At a three-minute cadence, two fresh confirmations can take six minutes.
Smoothing can further delay the first qualifying observation.
Choose a cadence suitable for the application. Sparse probes can overstate
loss and miss short outages. Evaluate tail latency, failed requests and
switch count independently before using the policy for live traffic.

## Contributing

Read the [project rules](PROJECT_RULES.md) before making changes. Include a regression case and a counterexample for each policy change. Update both READMEs together. CI compares the examples, scans for secrets and runs the offline checks. Successful builds on main publish a source archive and checksum keyed by commit SHA.
