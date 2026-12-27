import json
import unittest

from route_arena import Balancer, Sample, replay


class SelectorTests(unittest.TestCase):
    def setUp(self):
        self.b = Balancer("udp")

    def test_loss_and_jitter_outweigh_small_latency_gain(self):
        d = self.b.update({"a": Sample(15, .02, 4), "b": Sample(24, 0, 1)})
        self.assertEqual(d.route, "b")
        self.assertEqual(d.costs, {"a": 33, "b": 26})

    def test_no_flapping(self):
        self.b.update({"a": Sample(10), "b": Sample(11)})
        for _ in range(10):
            self.assertEqual(self.b.update({"a": Sample(12), "b": Sample(10)}).route, "a")

    def test_confirmation_and_reset(self):
        self.b.update({"a": Sample(10)})
        self.assertEqual(self.b.update({"a": Sample(80), "b": Sample(10)}).reason, "confirm")
        self.b.update({"a": Sample(10)})
        bad = {"a": Sample(80), "b": Sample(8)}
        self.assertEqual(self.b.update(bad).route, "a")
        self.assertEqual(self.b.update(bad).route, "b")

    def test_full_loss_then_outage_then_recovery(self):
        self.b.update({"a": Sample(1)})
        self.assertEqual(self.b.update({"a": Sample(None, 1), "b": Sample(30)}).reason, "failover")
        self.assertIsNone(self.b.update({}).route)
        self.assertEqual(self.b.update({"b": Sample(51)}).costs["b"], 51)

    def test_no_lookahead_and_separate_histories(self):
        lines = [json.dumps({"mode": m, "samples": {k: {"ms": 10}}})
                 for m, k in [("udp", "a"), ("tcp", "b"), ("udp", "c")]]
        self.assertEqual([r["prior"] for r in replay(lines)], [None, None, "a"])

    def test_lexical_tie(self):
        self.assertEqual(self.b.update({"z": Sample(25), "b": Sample(25)}).route, "b")

    def test_invalid_input(self):
        for args in [(None,), (1, 1), (-1,), (1, .2, -1), (float("nan"),),
                     (1, 2), (True,), (1, None), (1, 0, float("inf"))]:
            with self.assertRaises(ValueError):
                Sample(*args)
        with self.assertRaises(ValueError):
            Balancer("other")
        with self.assertRaises(ValueError):
            self.b.update({"": Sample(10)})


if __name__ == "__main__":
    unittest.main()
