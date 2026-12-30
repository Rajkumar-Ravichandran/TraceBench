#!/usr/bin/env python3
"""Run the offline end-to-end acceptance demo and assert the expected regression."""

from __future__ import annotations

import argparse
from pathlib import Path

from tracebench.evaluate import compare, evaluate_file, load_suite
from tracebench.report import write_html, write_json, write_junit

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"


def regressed_case_ids(result: dict) -> list[str]:
    """Return stable case IDs for regressions in a comparison result."""
    return [
        str(case.get("case_id", case.get("id", "unknown")))
        for case in result.get("cases", [])
        if case.get("change") == "regressed"
    ]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=ROOT / "output")
    args = parser.parse_args()

    suite_path = EXAMPLES / "suite.json"
    baseline = evaluate_file(suite_path, EXAMPLES / "baseline.otlp.json")
    candidate = evaluate_file(suite_path, EXAMPLES / "candidate.otlp.json")
    result = compare(load_suite(suite_path), baseline, candidate)
    if baseline["summary"]["status"] != "pass":
        raise SystemExit("acceptance demo failed: clean baseline did not pass")
    if result["summary"]["regressed"] != 3 or result["summary"]["status"] != "fail":
        raise SystemExit("acceptance demo failed: expected exactly three regressed cases")

    args.output.mkdir(parents=True, exist_ok=True)
    write_json(result, args.output / "comparison.json")
    write_html(result, args.output / "comparison.html")
    write_junit(result, args.output / "comparison.junit.xml")
    print(
        f"TraceBench demo passed: baseline {baseline['summary']['pass_rate']:.0%}; "
        f"candidate {candidate['summary']['pass_rate']:.0%}; "
        f"{result['summary']['regressed']} regressed cases."
    )
    regressions = regressed_case_ids(result)
    if regressions:
        print(f"Regressed cases: {', '.join(regressions)}")
    print(
        f"Reports: {args.output / 'comparison.json'}, {args.output / 'comparison.html'}, "
        f"and {args.output / 'comparison.junit.xml'}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
