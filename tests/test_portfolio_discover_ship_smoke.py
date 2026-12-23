"""Portfolio sketches: discover import → discover-ship-gate expected decisions."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tracebench.cli import main
from tracebench.discover_ship_receipt import grade_relai_discover_for_ship

ROOT = Path(__file__).resolve().parents[1]

# Curated cross-repo compose contracts (see agent-evals-lab hub manifest).
SHIP_CASES: list[tuple[str, list[str], str]] = [
    (
        "chartscope-abstain",
        [
            "abstain-discover-import",
            str(ROOT / "examples/abstain/chartscope-gemma-sketch.json"),
        ],
        "hold",
    ),
    (
        "ds-abstain-summary",
        [
            "abstain-discover-import",
            str(ROOT / "examples/abstain/summary-sketch.json"),
        ],
        "hold",
    ),
    (
        "skillevaluator-fail",
        [
            "skillevaluator-discover-import",
            str(ROOT / "examples/skillevaluator/summary-sketch.json"),
        ],
        "hold",
    ),
    (
        "verdict-pricer",
        [
            "verdict-discover-import",
            str(ROOT / "examples/verdict/summary-sketch.json"),
        ],
        "hold",
    ),
    (
        "verdict-credit-card",
        [
            "verdict-discover-import",
            str(ROOT / "examples/verdict/credit-card-sketch.json"),
        ],
        "hold",
    ),
    (
        "autofa-kga",
        [
            "autofa-discover-import",
            str(ROOT / "examples/autofa/kga-skillevaluator-tier1-sketch.json"),
        ],
        "abstain_review",
    ),
    (
        "harbor-run-failures",
        [
            "harbor-run-discover-import",
            str(ROOT / "examples/harbor/run-summary-sketch.json"),
        ],
        "hold",
    ),
    (
        "inspect-eval-failures",
        [
            "inspect-eval-discover-import",
            str(ROOT / "examples/inspect/run-summary-sketch.json"),
        ],
        "hold",
    ),
    (
        "langextract-alignment-failures",
        [
            "langextract-discover-import",
            str(ROOT / "examples/langextract/run-summary-sketch.json"),
        ],
        "hold",
    ),
    (
        "bloom-elicitation-failures",
        [
            "bloom-rollout-discover-import",
            str(ROOT / "examples/bloom/run-summary-sketch.json"),
        ],
        "hold",
    ),
    (
        "harness-eval-verdict-fail",
        [
            "harness-eval-verdict-discover-import",
            str(ROOT / "examples/harness-eval/verdict-sketch.json"),
        ],
        "hold",
    ),
    (
        "claw-eval-pass3-failures",
        [
            "claw-eval-discover-import",
            str(ROOT / "examples/claw-eval/pass3-summary-sketch.json"),
        ],
        "hold",
    ),
    (
        "tau2-run-failures",
        [
            "tau2-discover-import",
            str(ROOT / "examples/tau2/run-summary-sketch.json"),
        ],
        "hold",
    ),
    (
        "agent-skills-eval-with-skill-regression",
        [
            "agent-skills-eval-discover-import",
            str(ROOT / "examples/agent-skills-eval/report-sketch.json"),
        ],
        "hold",
    ),
    (
        "skillgrade-sub-threshold-task",
        [
            "skillgrade-discover-import",
            str(ROOT / "examples/skillgrade/summary-sketch.json"),
        ],
        "hold",
    ),
    (
        "frontier-harness-task-failures",
        [
            "frontier-harness-discover-import",
            str(ROOT / "examples/frontier-harness/run-summary-sketch.json"),
        ],
        "hold",
    ),
    (
        "sanityharness-task-failures",
        [
            "sanityharness-discover-import",
            str(ROOT / "examples/sanityharness/summary-sketch.json"),
        ],
        "hold",
    ),
    (
        "resolvelab-episode-failures",
        [
            "resolvelab-discover-import",
            str(ROOT / "examples/resolvelab/episode-summary-sketch.json"),
        ],
        "hold",
    ),
    (
        "tracely-gate-regression",
        [
            "tracely-discover-import",
            str(ROOT / "examples/tracely/gate-run-sketch.json"),
        ],
        "hold",
    ),
    (
        "rsi-eval-trial-failures",
        [
            "rsi-eval-discover-import",
            str(ROOT / "examples/rsi-eval/run-summary-sketch.json"),
        ],
        "hold",
    ),
    (
        "dab-query-validation-failures",
        [
            "dab-discover-import",
            str(ROOT / "examples/dab/summary-sketch.json"),
        ],
        "hold",
    ),
    (
        "mcpmark-task-verification-failures",
        [
            "mcpmark-discover-import",
            str(ROOT / "examples/mcpmark/report-sketch.json"),
        ],
        "hold",
    ),
    (
        "evalview-golden-regression",
        [
            "evalview-discover-import",
            str(ROOT / "examples/evalview/diff-sketch.json"),
        ],
        "hold",
    ),
    (
        "browsecomp-judge-failures",
        [
            "browsecomp-discover-import",
            str(ROOT / "examples/browsecomp/summary-sketch.json"),
        ],
        "hold",
    ),
    (
        "tinman-openclaw-attack-failures",
        [
            "tinman-openclaw-discover-import",
            str(ROOT / "examples/tinman-openclaw/report-sketch.json"),
        ],
        "hold",
    ),
    (
        "agent-crop-friction-ship",
        [
            "agent-crop-discover-import",
            str(ROOT / "examples/agent-crop/events-sketch.jsonl"),
            "--export-id",
            "portfolio-discover-smoke",
        ],
        "ship",
    ),
    (
        "autofa-discover-cards",
        [
            "autofa-discover-import",
            str(ROOT / "examples/autofa/discover-sketch.json"),
        ],
        "abstain_review",
    ),
]


class PortfolioDiscoverShipSmokeTests(unittest.TestCase):
    def test_feed_health_relai_sketch_holds(self) -> None:
        path = ROOT / "examples/feed-health/sketch-relai-audit.json"
        if not path.is_file():
            self.skipTest("feed-health sketch missing")
        receipt = grade_relai_discover_for_ship(json.loads(path.read_text(encoding="utf-8")))
        self.assertEqual(receipt.decision, "hold")

    def test_compose_sketches_ship_gate(self) -> None:
        for name, base_argv, expected in SHIP_CASES:
            with self.subTest(sketch=name):
                with tempfile.TemporaryDirectory() as tmp:
                    discover = Path(tmp) / f"{name}-discover.json"
                    receipt_path = Path(tmp) / "ship-receipt.json"
                    argv = [*base_argv, "--json-out", str(discover)]
                    self.assertEqual(main(argv), 0, msg=f"{name} import failed")
                    self.assertEqual(
                        main(["discover-ship-gate", str(discover), "--json-out", str(receipt_path)]),
                        1 if expected != "ship" else 0,
                        msg=f"{name} ship gate CLI",
                    )
                    body = json.loads(receipt_path.read_text(encoding="utf-8"))
                    self.assertEqual(body["decision"], expected)


if __name__ == "__main__":
    unittest.main()