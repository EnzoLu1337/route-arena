# Route Arena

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
   3 ms and 12% of the current smoothed cost for two consecutive windows.
   Reasons are `initial`, `hold`, `confirm`, `improved`, `failover` and
   `unavailable`.

At a three-minute cadence two confirming windows can take up to six minutes.
Choose a cadence suitable for the application. Sparse probes can overstate
loss and miss short outages. Evaluate tail latency, failed requests and
switch count independently before using the policy for live traffic.
