"""Behavior contracts. Every expected route is the decision AFTER that window."""
import unittest

from route_arena import Balancer, Sample


def sequence(mode, frames):
    selector = Balancer(mode)
    return [selector.update(frame).route for frame in frames]


def pair(first, second=30):
    return {"a": first if isinstance(first, Sample) else Sample(first),
            "b": Sample(second)}


GOOD = pair(15)
DOWN = Sample(None, 1)


class ScenarioTests(unittest.TestCase):
    def test_isolated_spike(self):
        for mode in ("tcp", "udp"):
            with self.subTest(mode=mode):
                frames = [GOOD] * 4 + [pair(250)] + [GOOD] * 12
                self.assertEqual(sequence(mode, frames), ["a"] * len(frames))

    def test_one_missing_datagram_out_of_five(self):
        frames = [GOOD, pair(Sample(15, .2))] + [GOOD] * 8
        self.assertEqual(sequence("udp", frames), ["a"] * len(frames))

    def test_sustained_udp_loss(self):
        bad = pair(Sample(15, .12))
        self.assertEqual(sequence("udp", [GOOD, bad, bad, bad]), list("aabb"))

    def test_udp_variation_does_not_move_tcp(self):
        frames = [GOOD] + [pair(Sample(15, jitter=30))] * 5
        self.assertEqual(sequence("udp", frames), list("aabbbb"))
        self.assertEqual(sequence("tcp", frames), list("aaaaaa"))

    def test_hard_failure_during_confirmation(self):
        frames = [GOOD, pair(180), pair(DOWN), pair(DOWN)]
        self.assertEqual(sequence("tcp", frames), list("aabb"))

    def test_global_outage_and_recovery(self):
        frames = [GOOD, {"a": DOWN, "b": DOWN}, {}, {"a": DOWN, "b": Sample(42)}]
        self.assertEqual(sequence("udp", frames), ["a", None, None, "b"])

    def test_withdrawn_route_is_never_reused(self):
        frames = [GOOD, {"b": Sample(30)}, {"c": Sample(80)}, {}, GOOD]
        self.assertEqual(sequence("tcp", frames), ["a", "b", "c", None, "a"])

    def test_near_ties_and_common_delay(self):
        frames = [pair(20, 21)]
        for i in range(120):
            extra = 100 if i % 4 == 0 else 0
            frames.append(pair(21 + extra, (19 if i % 2 else 22) + extra))
        self.assertEqual(sequence("udp", frames), ["a"] * len(frames))

    def test_flapping_recovery(self):
        frames = [pair(DOWN)] + [GOOD, pair(DOWN)] * 8 + [GOOD, GOOD]
        self.assertEqual(sequence("tcp", frames), ["b"] * 18 + ["a"])

    def test_rotating_challengers(self):
        frames = [{"a": Sample(20)}]
        for k in ["b", "c", "d"] * 5:
            frames.append({"a": Sample(80), k: Sample(15)})
        self.assertEqual(sequence("udp", frames), ["a"] * len(frames))

    def test_sustained_change_and_return(self):
        frames = [GOOD] * 4 + [pair(120)] * 10 + [GOOD] * 20
        routes = sequence("tcp", frames)
        self.assertEqual(routes[:6], list("aaaaab"))
        self.assertEqual(routes[-1], "a")
        self.assertEqual(sum(a != b for a, b in zip(routes, routes[1:])), 2)


if __name__ == "__main__":
    unittest.main()
