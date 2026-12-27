"""Fast, offline route-selection experiments. No network or real-time waits."""
import argparse
import hashlib
import json
import math
import random
import statistics
from dataclasses import dataclass, field
from pathlib import Path

from route_arena import Balancer, Sample


def day(seed):
    """Generate an independent 24-hour episode. One warmup, then 480 windows."""
    rng = random.Random(seed)
    for tick in range(481):
        # Shared shocks, per-path incidents, withdrawal, total outage and recovery.
        common = 60 if 100 <= tick < 125 else 0
        for mode in ("tcp", "udp"):
            truth, observed = {}, {}
            for rank, name in enumerate("abcd"):
                if rank == 1 and 215 <= tick < 230:
                    continue
                if 320 <= tick < 323 or (rank == 0 and 210 <= tick < 232):
                    truth[name] = observed[name] = Sample(None, 1)
                    continue
                latency = (18, 27, 38, 45)[rank] + common + rng.uniform(-1, 1)
                jitter, loss = 1.0, 0.0
                if rank == 0 and 140 <= tick < 180:
                    latency += 65
                if rank == 0 and 265 <= tick < 310 and mode == "udp":
                    jitter, loss = 15, .12
                if rank == 1 and 355 <= tick < 415:
                    latency -= 16
                if mode == "tcp":
                    latency *= 4
                    jitter = 0
                truth[name] = Sample(latency, loss, jitter)
                # The selector sees sparse, noisy probes, never the latent path state.
                delay = latency + rng.uniform(-2, 2)
                if rng.random() < .015:
                    delay += 250
                if mode == "udp":
                    missing = sum(rng.random() < loss for _ in range(5))
                    observed[name] = (Sample(None, 1) if missing == 5 else
                                      Sample(delay, missing / 5, jitter * rng.uniform(.5, 1.5)))
                else:
                    observed[name] = Sample(delay)
            yield mode, observed, truth


def trace(lines):
    """Accept the same complete snapshots as the library's JSON Lines interface."""
    for line in lines:
        row = json.loads(line)
        samples = {k: Sample(**v) for k, v in row["samples"].items()}
        yield row["mode"], samples, samples


def percentile(values, p):
    if values:
        return round(sorted(values)[math.ceil(p * len(values)) - 1], 3)


@dataclass
class Metrics:
    windows: int = 0
    switches: int = 0
    unavailable: int = 0
    missed: int = 0
    delays: list = field(default_factory=list)
    losses: list = field(default_factory=list)
    variation: list = field(default_factory=list)

    def record(self, route, truth):
        self.windows += 1
        if not any(s.ms is not None for s in truth.values()):
            self.unavailable += 1
            return
        if route not in truth or truth[route].ms is None:
            self.missed += 1
            return
        sample = truth[route]
        self.delays.append(sample.ms)
        self.losses.append(sample.loss)
        self.variation.append(sample.jitter)

    def summary(self):
        return dict(windows=self.windows, switches=self.switches,
                    unavailable=self.unavailable, missed=self.missed,
                    median_ms=percentile(self.delays, .5),
                    p95_ms=percentile(self.delays, .95),
                    p95_variation_ms=percentile(self.variation, .95),
                    mean_loss_pct=(round(100 * statistics.mean(self.losses), 4)
                                   if self.losses else None))


def evaluate(episodes):
    """Reset histories between episodes and evaluate before observing each window."""
    digest = hashlib.sha256()
    metrics = {}
    for frames in episodes:
        digest.update(b"episode\n")
        selectors = {}
        last_used = {}
        for mode, observed, truth in frames:
            digest.update(repr((mode, sorted(observed.items()), sorted(truth.items()))).encode())
            if mode not in selectors:
                selectors[mode] = Balancer(mode)
                metrics.setdefault(mode, Metrics())
            else:
                stats = metrics[mode]
                prior = selectors[mode].route
                stats.record(prior, truth)
                if prior is not None:
                    if mode in last_used and prior != last_used[mode]:
                        stats.switches += 1
                    last_used[mode] = prior
            decision = selectors[mode].update(observed)
            live = {k for k, v in observed.items() if v.ms is not None}
            if decision.route not in (live or {None}):
                raise AssertionError("policy selected an ineligible route")
    if not metrics or not any(m.windows for m in metrics.values()):
        raise ValueError("need at least two snapshots for one mode")
    return {"fingerprint": digest.hexdigest(),
            "metrics": {k: v.summary() for k, v in metrics.items()}}


def compare(current, baseline):
    if current["fingerprint"] != baseline["fingerprint"]:
        raise ValueError("different inputs or window boundaries, comparison refused")
    return {mode: {k: round(v - baseline["metrics"][mode][k], 5)
                   for k, v in fields.items()
                   if v is not None and baseline["metrics"][mode][k] is not None}
            for mode, fields in current["metrics"].items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--days", type=int, help="independent synthetic days (default 1)")
    parser.add_argument("--seed", type=int, help="first synthetic seed (default 42)")
    parser.add_argument("--trace", type=Path, help="replay a private JSONL recording")
    parser.add_argument("--save", type=Path, help="write the aggregate JSON report")
    parser.add_argument("--compare", type=Path, help="show current minus saved report")
    args = parser.parse_args()
    if args.trace and (args.days is not None or args.seed is not None):
        parser.error("--trace cannot be combined with --days or --seed")
    if args.days is not None and args.days < 1:
        parser.error("--days must be positive")
    try:
        if args.trace:
            with args.trace.open() as f:
                result = evaluate([trace(f)])
        else:
            start = args.seed if args.seed is not None else 42
            result = evaluate(day(start + n) for n in range(args.days or 1))
        if args.compare:
            result["delta"] = compare(result, json.loads(args.compare.read_text()))
        output = json.dumps(result, indent=2, sort_keys=True)
        if args.save:
            with args.save.open("x") as f:
                f.write(output + "\n")
        print(output)
    except (ValueError, KeyError, TypeError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
