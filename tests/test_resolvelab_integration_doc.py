"""RESOLVELAB_DISCOVER.md links upstream ResolveLab and hub compose."""

from __future__ import annotations

from pathlib import Path

DOC = Path(__file__).resolve().parents[1] / "integrations" / "RESOLVELAB_DISCOVER.md"


def test_resolvelab_doc_links_upstream_and_hub() -> None:
    text = DOC.read_text(encoding="utf-8")
    assert "ResolveLab" in text
    assert "RESOLVELAB_DISCOVER_COMPOSE.md" in text
    assert "resolvelab-discover-import" in text
    assert "episode-summary-sketch.json" in text