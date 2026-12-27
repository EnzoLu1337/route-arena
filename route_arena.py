"""Stateful route selection from independent per-path measurements."""
from dataclasses import dataclass
from math import isfinite
from typing import Dict, Mapping, Optional
import json
import sys


@dataclass(frozen=True)
class Sample:
    """One completed window. Loss is a fraction. Times are milliseconds."""

    ms: Optional[float]
    loss: float = 0.0
    jitter: float = 0.0

    def __post_init__(self):
        for v in (self.ms, self.loss, self.jitter):
            if v is not None and (type(v) not in (int, float) or not isfinite(v) or v < 0):
                raise ValueError("invalid measurement")
        if self.jitter is None or self.loss is None or self.loss > 1:
            raise ValueError("invalid jitter or loss")
        if (self.ms is None) != (self.loss == 1):
            raise ValueError("use ms=null exactly when loss=1")


@dataclass(frozen=True)
class Decision:
    route: Optional[str]
    reason: str
    costs: Dict[str, float]


class Balancer:
    """One instance per traffic class. Call update once per complete window."""

    def __init__(self, mode: str):
        if mode not in ("tcp", "udp"):
            raise ValueError("mode must be tcp or udp")
        self.mode = mode
        self.route = None
        self._costs: Dict[str, float] = {}
        self._pending = None
        self._wins = 0

    def update(self, measurements: Mapping[str, Sample]) -> Decision:
        """Choose the route for the NEXT window. Missing paths are ineligible."""
        if any(not isinstance(k, str) or not k.strip() for k in measurements):
            raise ValueError("route IDs must be nonempty strings")
        costs = {}
        latest = {}
        for name, sample in measurements.items():
            if sample.ms is None:
                continue
            if self.mode == "udp":
                instant = sample.ms + 2 * sample.jitter + 500 * sample.loss
            else:
                instant = sample.ms + 1000 * sample.loss
            if not isfinite(instant):
                raise ValueError("cost overflow")
            latest[name] = instant
            prev = self._costs.get(name, instant)
            costs[name] = 0.6 * prev + 0.4 * instant
        self._costs = costs
        winner = min(costs, key=lambda n: (costs[n], n), default=None)
        old = self.route
        reason = "hold"
        if winner is None:
            self.route = None
            reason = "unavailable"
        elif old not in costs:
            self.route = winner
            reason = "initial" if old is None else "failover"
        elif winner != old:
            # A single spike can linger in the moving average for several windows.
            # Require fresh evidence from the same challenger on every vote.
            if all(values[old] - values[winner] >= max(3.0, values[old] * 0.12)
                   for values in (costs, latest)):
                self._wins = self._wins + 1 if self._pending == winner else 1
                self._pending = winner
                reason = "confirm"
                if self._wins >= 2:
                    self.route = winner
                    reason = "improved"
        if reason != "confirm":
            self._wins = 0
            self._pending = None
        return Decision(self.route, reason, {k: round(v, 3) for k, v in costs.items()})


def replay(lines):
    """JSON Lines input, processed in order with separate protocol histories."""
    balancers = {mode: Balancer(mode) for mode in ("tcp", "udp")}
    for line in lines:
        row = json.loads(line)
        mode = row["mode"]
        balancer = balancers[mode]
        before = balancer.route
        samples = {k: Sample(**v) for k, v in row["samples"].items()}
        decision = balancer.update(samples)
        yield dict(mode=mode, prior=before, next=decision.route,
                   reason=decision.reason, costs=decision.costs)


if __name__ == "__main__":
    for record in replay(sys.stdin):
        print(json.dumps(record, sort_keys=True), flush=True)
