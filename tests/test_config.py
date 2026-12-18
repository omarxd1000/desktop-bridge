import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import config


class TestConfig(unittest.TestCase):
    def test_default_config_has_themes_apps_and_modes(self) -> None:
        cfg = config.default_config()
        self.assertIn(cfg["theme"], config.THEMES)
        self.assertGreaterEqual(len(config.THEMES), 10)
        self.assertIn("obsidian", cfg["apps"])
        self.assertIn("study", cfg["modes"])
        self.assertTrue(cfg["terminal"]["autostart"])
        self.assertTrue(cfg["terminal"]["run_as_admin"])

    def test_save_and_load_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "config.json"
            cfg = config.default_config()
            cfg["theme"] = "Solarized Dark"
            cfg["apps"]["notepad"] = {
                "label": "Notepad",
                "path": r"C:\Windows\notepad.exe",
                "process": "notepad.exe",
                "accepts_url": False,
            }
            cfg["modes"]["writing"] = {
                "label": "Writing",
                "description": "Open Obsidian & Notepad",
                "open": ["obsidian", "notepad"],
                "close": ["spotify"],
                "urls": ["https://example.com"],
            }
            config.save_config(cfg, path)
            loaded = config.load_config(path)
            self.assertEqual(loaded["theme"], "Solarized Dark")
            self.assertIn("notepad", loaded["apps"])
            self.assertIn("writing", loaded["modes"])
            self.assertEqual(loaded["modes"]["writing"]["urls"], ["https://example.com"])

    def test_load_missing_or_corrupt_returns_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            missing = Path(tmpdir) / "missing.json"
            self.assertIn("obsidian", config.load_config(missing)["apps"])

            corrupt = Path(tmpdir) / "corrupt.json"
            corrupt.write_text("{broken json", encoding="utf-8")
            self.assertIn("obsidian", config.load_config(corrupt)["apps"])


if __name__ == "__main__":
    unittest.main()
