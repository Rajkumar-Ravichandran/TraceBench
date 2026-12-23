"""EVALVIEW.md links upstream eval-view and hub compose."""

from __future__ import annotations

from pathlib import Path

DOC = Path(__file__).resolve().parents[1] / "integrations" / "EVALVIEW.md"


def test_evalview_doc_links_upstream_and_hub() -> None:
    text = DOC.read_text(encoding="utf-8")
    assert "hidai25/eval-view" in text
    assert "EVALVIEW_DISCOVER_COMPOSE.md" in text
    assert "evalview-discover-import" in text