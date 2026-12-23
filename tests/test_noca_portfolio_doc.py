"""Portfolio: NOCA integration doc and demo fixtures stay wired."""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class NocaPortfolioTests(unittest.TestCase):
    def test_integration_doc_and_examples_present(self):
        self.assertTrue((ROOT / "integrations" / "NOCA.md").is_file())
        self.assertTrue((ROOT / "examples" / "noca-events-demo.json").is_file())
        self.assertTrue((ROOT / "examples" / "noca-demo-suite.json").is_file())


if __name__ == "__main__":
    unittest.main()