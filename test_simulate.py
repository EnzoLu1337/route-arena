"""Exercise the evaluator independently of policy-specific scenarios."""
import json
import unittest

from route_arena import Sample
from simulate import compare, day, evaluate, trace


class SimulationTests(unittest.TestCase):
    def test_scoring_uses_previous_decision_and_hidden_truth(self):
        up = {"x": Sample(1), "y": Sample(10)}
        changed = {"x": Sample(None, 1), "y": Sample(11)}
        frames = [("udp", up, up), ("udp", changed, changed),
                  ("udp", up, {"x": Sample(3), "y": Sample(42)})]
        stats = evaluate([frames])["metrics"]["udp"]
        self.assertEqual((stats["windows"], stats["missed"]), (2, 1))
        self.assertEqual((stats["median_ms"], stats["switches"]), (42, 1))

    def test_network_outage_is_distinct_from_missed_service(self):
        up = {"x": Sample(3)}
        frames = [("tcp", s, s) for s in (up, {}, up, up)]
        stats = evaluate([frames])["metrics"]["tcp"]
        self.assertEqual((stats["unavailable"], stats["missed"]), (1, 1))
        self.assertEqual(stats["switches"], 0)

    def test_modes_and_episodes_warm_up_separately(self):
        up = {"x": Sample(5)}
        frames = [(m, up, up) for m in ("udp", "tcp", "udp", "tcp")]
        result = evaluate([frames, frames])
        for stats in result["metrics"].values():
            self.assertEqual(stats["windows"], 2)
        with self.assertRaises(ValueError):
            compare(result, evaluate([frames + frames]))

    def test_trace_and_fingerprint(self):
        lines = [json.dumps({"mode": "tcp", "samples": {"a": {"ms": x}}})
                 for x in (4, 8, 10)]
        report = evaluate([trace(lines)])
        self.assertEqual(report["metrics"]["tcp"]["median_ms"], 8)
        self.assertEqual(compare(report, report)["tcp"]["switches"], 0)
        with self.assertRaises(ValueError):
            compare(report, evaluate([trace(reversed(lines))]))
        with self.assertRaises(ValueError):
            evaluate([trace(lines[:1])])

    def test_seeded_day(self):
        a = evaluate([day(42)])
        self.assertEqual(a, evaluate([day(42)]))
        for mode, stats in a["metrics"].items():
            with self.subTest(mode=mode):
                self.assertEqual(stats["windows"], 480)
                self.assertEqual(stats["unavailable"], 3)
                # Hard failures are only discoverable at the end of a window.
                self.assertLessEqual(stats["missed"], 4)
                self.assertGreaterEqual(stats["switches"], 4)
                self.assertLessEqual(stats["switches"], 15)


if __name__ == "__main__":
    unittest.main()
