"""Deterministic holdout gate. Stdlib only.

Input: JSON file {"scenario": [bool, bool, bool], ...} of evaluator verdicts.
A scenario with one verdict passes if it is true (adaptive: a first-run FAIL is
escalated to 3 runs by the orchestrator). With 2+ verdicts it passes if at least --need are true. The gate passes if at
least --threshold of scenarios pass. No scenarios passes vacuously. Prints only
counts, never scenario names, so the builder cannot learn the holdout set.
"""
import argparse
import json
import re
import sys
from pathlib import Path


def parse_verdict(text):
    """Last 'VERDICT: PASS|FAIL' line wins; anything else counts as FAIL."""
    m = re.findall(r"^VERDICT:\s*(PASS|FAIL)\s*$", text, re.M)
    return m[-1] == "PASS" if m else False


def scenario_passes(verdicts, need):
    """Adaptive: a lone PASS is accepted; a lone FAIL is not (escalate to 3 runs)."""
    if len(verdicts) == 1:
        return bool(verdicts[0])
    return sum(1 for v in verdicts if v) >= need


def needs_escalation(verdicts):
    """True when only the first run is in and it failed: run 2 more."""
    return len(verdicts) == 1 and not verdicts[0]


def gate(results, threshold):
    if not results:
        return True
    return sum(results) / len(results) >= threshold


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("verdicts_file")
    ap.add_argument("--need", type=int, default=2)
    ap.add_argument("--threshold", type=float, default=0.9)
    a = ap.parse_args(argv)
    data = json.loads(Path(a.verdicts_file).read_text(encoding="utf-8"))
    results = [scenario_passes(v, a.need) for v in data.values()]
    ok = gate(results, a.threshold)
    print(f"Holdout gate {'passed' if ok else 'failed'}: {sum(results)}/{len(results)} "
          f"scenarios passed (need {a.threshold:.0%}).")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
