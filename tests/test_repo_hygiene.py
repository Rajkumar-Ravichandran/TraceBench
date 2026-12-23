"""Regression guards against committing local output or bytecode."""

from __future__ import annotations

import subprocess
from pathlib import Path


def _tracked(prefix: str, root: Path) -> list[str]:
    proc = subprocess.run(
        ["git", "ls-files", prefix],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    return [line for line in proc.stdout.splitlines() if line.strip()]


def test_pycache_not_tracked() -> None:
    root = Path(__file__).resolve().parents[1]
    assert _tracked("__pycache__", root) == []


def test_output_dir_not_tracked() -> None:
    root = Path(__file__).resolve().parents[1]
    assert _tracked("output/", root) == []