"""Run a versioned set of offline route decision contracts."""
import argparse
import json
from pathlib import Path

from route_arena import Balancer, Sample

STARTER = Path(__file__).with_name("fixtures") / "starter-v1.json"


def sample(value):
    if value is None:
        return Sample(None, 1)
    if type(value) in (float, int):
        return Sample(value)
    if isinstance(value, dict):
        return Sample(**value)
    raise ValueError("use milliseconds, a sample object or null")


def load_cases(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    if set(data) != {"version", "cases"} or data["version"] != 1:
        raise ValueError("expected a version 1 suite")
    cases = data["cases"]
    if not isinstance(cases, list) or not cases:
        raise ValueError("empty suite")
    seen = set()
    for case in cases:
        name = case["id"]
        if not isinstance(name, str) or not name.strip() or name in seen:
            raise ValueError("case IDs must be unique nonempty strings")
        if not isinstance(case["purpose"], str) or not case["purpose"].strip():
            raise ValueError(f"{name}: missing purpose")
        seen.add(name)
    return cases


def check(case):
    """Check the decision for the next window after each complete snapshot."""
    name = case["id"]
    if set(case) - {"id", "purpose", "mode", "steps", "max_switches"}:
        raise ValueError(f"{name}: unexpected case field")
    selector = Balancer(case["mode"])
    limit = case.get("max_switches")
    if limit is not None and (type(limit) is not int or limit < 0):
        raise ValueError(f"{name}: invalid switch budget")
    count = switches = labels = 0
    last = None
    for step in case["steps"]:
        if set(step) - {"samples", "repeat", "expect"}:
            raise ValueError(f"{name}: unexpected step field")
        repeat = step.get("repeat", 1)
        if type(repeat) is not int or not 1 <= repeat <= 10000:
            raise ValueError(f"{name}: invalid repeat")
        samples = {k: sample(v) for k, v in step["samples"].items()}
        live = {k for k, v in samples.items() if v.ms is not None}
        eligible = live or {None}
        allowed = eligible
        if "expect" in step:
            value = step["expect"]
            allowed = set(value) if isinstance(value, list) else {value}
            if not allowed or not allowed <= eligible:
                raise ValueError(f"{name}: impossible expectation at window {count + 1}")
            labels += repeat
        for _ in range(repeat):
            count += 1
            decision = selector.update(samples)
            if decision.route not in allowed:
                raise AssertionError(
                    f"{name} window {count}: expected {step.get('expect', 'eligible')}, "
                    f"got {decision.route} ({decision.reason})")
            if decision.route is not None:
                switches += int(last is not None and last != decision.route)
                last = decision.route
    if not labels:
        raise ValueError(f"{name}: no reviewed expectations")
    if limit is not None and switches > limit:
        raise AssertionError(f"{name}: {switches} switches, budget {limit}")
    return count, switches


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", type=Path, nargs="?", default=STARTER)
    parser.add_argument("--case", help="run a single case ID")
    args = parser.parse_args()
    passed = windows = failures = 0
    try:
        cases = load_cases(args.suite)
        for case in cases:
            if args.case and args.case != case["id"]:
                continue
            try:
                frames, changes = check(case)
            except AssertionError as exc:
                print(f"FAIL {exc}")
                failures += 1
                continue
            passed += 1
            windows += frames
            print(f"PASS {case['id']} ({frames} windows, {changes} switches)")
    except (ValueError, KeyError, TypeError, AttributeError, OSError) as exc:
        parser.error(str(exc))
    if not passed and not failures:
        parser.error("no matching case")
    print(f"{passed} passed, {failures} failed, {windows} windows in passing cases")
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
