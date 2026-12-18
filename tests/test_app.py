import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import app


class TestDesktopBridgeApp(unittest.TestCase):
    def test_app_initializes_switches_tabs_themes_and_shuts_down(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            session_file = Path(tmpdir) / "bridge_session.json"
            config_file = Path(tmpdir) / "config.json"
            launched: list[tuple[str, str | None]] = []
            modes: list[str] = []

            def fake_launcher(name: str, url: str | None = None) -> str:
                launched.append((name, url))
                return f"Launched {name}"

            def fake_mode(mode_name: str) -> list[str]:
                modes.append(mode_name)
                return [f"Applied {mode_name}"]

            window = app.DesktopBridgeApp(
                autostart_terminal=False,
                session_file=session_file,
                config_file=config_file,
                launcher_fn=fake_launcher,
                mode_fn=fake_mode,
            )
            try:
                window.update()
                self.assertTrue(session_file.exists())

                window.set_theme("Solarized Dark")
                self.assertEqual(window.theme_name, "Solarized Dark")
                self.assertTrue(config_file.exists())

                window.switch_tab("customize")
                window.update()
                window.switch_tab("settings")
                window.update()
                window.switch_tab("dashboard")
                window.update()

                window.toggle_pause()
                self.assertTrue(window.bridge.is_paused)

                window.quick_launch("obsidian")
                self.assertEqual(launched, [("obsidian", None)])

                window.trigger_mode("focus")
                self.assertEqual(modes, ["focus"])
            finally:
                window.on_close()

            self.assertFalse(session_file.exists())


if __name__ == "__main__":
    unittest.main()
