import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PLUGIN_ROOT = ROOT / "plugins" / "tracebench"


class PluginBundleTests(unittest.TestCase):
    def test_manifest_references_existing_skill_directory(self):
        manifest_path = PLUGIN_ROOT / ".codex-plugin" / "plugin.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

        self.assertEqual(manifest["name"], "tracebench")
        self.assertEqual(manifest["skills"], "./skills/")
        self.assertTrue((PLUGIN_ROOT / "skills").is_dir())
        self.assertEqual(manifest["interface"]["category"], "Developer Tools")

    def test_marketplace_points_to_local_plugin(self):
        marketplace_path = ROOT / ".agents" / "plugins" / "marketplace.json"
        marketplace = json.loads(marketplace_path.read_text(encoding="utf-8"))
        entry, = marketplace["plugins"]

        self.assertEqual(entry["name"], "tracebench")
        self.assertEqual(entry["source"]["source"], "local")
        self.assertEqual(entry["source"]["path"], "./plugins/tracebench")
        self.assertTrue((ROOT / entry["source"]["path"]).is_dir())

    def test_skill_has_valid_frontmatter_and_only_supported_commands(self):
        skill_path = PLUGIN_ROOT / "skills" / "tracebench" / "SKILL.md"
        content = skill_path.read_text(encoding="utf-8")
        self.assertTrue(content.startswith("---\n"))
        _, frontmatter, body = content.split("---", 2)
        self.assertIn("name: tracebench", frontmatter)
        self.assertIn("description:", frontmatter)
        for command in (
            "validate", "validate-suite", "score", "compare",
            "context-benchmark", "retrieval-benchmark",
        ):
            self.assertIn(f"tracebench {command}", body)
        for forbidden in ("curl ", "requests.", "urllib.request", "mcpServers"):
            self.assertNotIn(forbidden, content)

    def test_skill_and_manifest_do_not_reference_missing_paths(self):
        manifest = json.loads(
            (PLUGIN_ROOT / ".codex-plugin" / "plugin.json").read_text(encoding="utf-8")
        )
        for relative_path in (manifest["skills"],):
            self.assertTrue((PLUGIN_ROOT / relative_path).resolve().is_relative_to(PLUGIN_ROOT.resolve()))
            self.assertTrue((PLUGIN_ROOT / relative_path).exists())


if __name__ == "__main__":
    unittest.main()
