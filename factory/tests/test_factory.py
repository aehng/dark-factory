import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import check_specs
import gate

GOOD = """# Spec: x

Status: ready

## Intent
a

## Behavior
b

## Acceptance
- c

## Out of scope
- d
"""


class CheckSpecs(unittest.TestCase):
    def test_good(self):
        self.assertEqual(check_specs.check_spec(GOOD), [])

    def test_bad_status_and_missing_section(self):
        bad = GOOD.replace("ready", "wip").replace("## Acceptance\n- c\n\n", "")
        errs = check_specs.check_spec(bad)
        self.assertTrue(any("invalid status" in e for e in errs))
        self.assertTrue(any("Acceptance" in e for e in errs))

    def test_empty_section(self):
        errs = check_specs.check_spec(GOOD.replace("- d\n", ""))
        self.assertTrue(any("empty" in e for e in errs))


class Gate(unittest.TestCase):
    def test_parse_verdict(self):
        self.assertTrue(gate.parse_verdict("ok\nVERDICT: PASS"))
        self.assertFalse(gate.parse_verdict("VERDICT: FAIL"))
        self.assertFalse(gate.parse_verdict("no verdict here"))

    def test_two_of_three(self):
        self.assertTrue(gate.scenario_passes([True, False, True], 2))
        self.assertFalse(gate.scenario_passes([True, False, False], 2))
        self.assertTrue(gate.scenario_passes([True], 2))
        self.assertFalse(gate.scenario_passes([False], 2))
        self.assertTrue(gate.needs_escalation([False]))
        self.assertFalse(gate.needs_escalation([True]))
        self.assertFalse(gate.needs_escalation([False, True, True]))

    def test_threshold(self):
        self.assertTrue(gate.gate([], 0.9))
        self.assertFalse(gate.gate([True] * 8 + [False] * 2, 0.9))
        self.assertTrue(gate.gate([True] * 9 + [False], 0.9))

    def run_file(self, data):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "v.json"
            p.write_text(json.dumps(data))
            return gate.main([str(p)])

    def test_main(self):
        self.assertEqual(self.run_file({"a": [True, True, False]}), 0)
        self.assertEqual(self.run_file({"a": [True, False, False]}), 1)
        self.assertEqual(self.run_file({}), 0)


if __name__ == "__main__":
    unittest.main()
