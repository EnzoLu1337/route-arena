import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from cases import STARTER, check, load_cases


def suite(*steps):
    return {"id": "test", "purpose": "Check the runner.", "mode": "udp",
            "steps": list(steps)}


class CaseRunnerTests(unittest.TestCase):
    def test_starter_contracts(self):
        cases = load_cases(STARTER)
        self.assertEqual(len(cases), 22)
        windows = 0
        for case in cases:
            with self.subTest(case=case["id"]):
                windows += check(case)[0]
        self.assertEqual(windows, 657)

    def test_unreviewed_input_is_not_a_contract(self):
        with self.assertRaisesRegex(ValueError, "no reviewed"):
            check(suite({"samples": {"a": 20}}))

    def test_context_and_repeated_choices(self):
        data = suite({"samples": {"a": 10}},
                     {"samples": {"a": 50, "b": 10}, "repeat": 2, "expect": ["a", "b"]},
                     {"samples": {}, "expect": None},
                     {"samples": {"a": 30}, "expect": "a"})
        self.assertEqual(check(data), (5, 2))
        with self.assertRaisesRegex(AssertionError, "budget"):
            check(dict(data, max_switches=1))

    def test_repeated_step_checked_at_every_window(self):
        data = suite({"samples": {"a": 10}},
                     {"samples": {"a": 80, "b": 20}, "repeat": 2, "expect": "a"})
        with self.assertRaisesRegex(AssertionError, "window 3"):
            check(data)

    def test_duplicate_ids(self):
        with TemporaryDirectory() as root:
            path = Path(root) / "duplicates.json"
            path.write_text(json.dumps({"version": 1, "cases": [suite(), suite()]}))
            with self.assertRaisesRegex(ValueError, "unique"):
                load_cases(path)

    def test_invalid_fixtures(self):
        for step in ({"samples": {"a": None}, "expect": "a"},
                     {"samples": {"a": 5}, "expect": None},
                     {"samples": {"a": 5}, "expect": []},
                     {"samples": {}, "expect": None, "repeat": False},
                     {"samples": {"a": True}, "expect": "a"},
                     {"samples": {}, "expects": None}):
            with self.subTest(step=step), self.assertRaises(ValueError):
                check(suite(step))


if __name__ == "__main__":
    unittest.main()
