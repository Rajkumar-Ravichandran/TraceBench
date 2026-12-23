"""HARNESS_EVAL_VERDICT.md links hub compose and importer."""

from __future__ import annotations

from pathlib import Path

DOC = Path(__file__).resolve().parents[1] / "integrations" / "HARNESS_EVAL_VERDICT.md"


def test_harness_eval_doc_links_hub_compose() -> None:
    text = DOC.read_text(encoding="utf-8")
    assert "harness-eval-verdict-discover-import" in text
    assert "HARNESS_EVAL_DISCOVER_COMPOSE.md" in text
    assert "verdict-sketch.json" in text