"""TRACELY_DISCOVER.md links upstream Tracely and hub compose."""

from __future__ import annotations

from pathlib import Path

DOC = Path(__file__).resolve().parents[1] / "integrations" / "TRACELY_DISCOVER.md"


def test_tracely_doc_links_upstream_and_hub() -> None:
    text = DOC.read_text(encoding="utf-8")
    assert "Tracely" in text or "tracely" in text
    assert "TRACELY_DISCOVER_COMPOSE.md" in text
    assert "tracely-discover-import" in text
    assert "gate-run-sketch.json" in text