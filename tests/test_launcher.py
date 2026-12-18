import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import launcher


class TestLauncher(unittest.TestCase):
    def test_rejects_unknown_app(self) -> None:
        with self.assertRaises(ValueError):
            launcher.launch_app("calc", exists=lambda _: True)

    def test_rejects_non_http_url(self) -> None:
        for bad in ("file:///C:/Windows/win.ini", "javascript:alert(1)", "cmd.exe", "https://example.com; calc"):
            with self.subTest(url=bad):
                with self.assertRaises(ValueError):
                    launcher.validate_url(bad)

    def test_launches_edge_with_valid_url(self) -> None:
        calls: list[list[str]] = []

        def fake_popen(args: list[str], **_kwargs: object) -> object:
            calls.append(args)
            return object()

        msg = launcher.launch_app(
            "edge",
            url="https://example.com/docs",
            popen=fake_popen,
            exists=lambda _: True,
        )
        self.assertIn("edge", msg.lower())
        self.assertEqual(len(calls), 1)
        self.assertTrue(calls[0][0].lower().endswith("msedge.exe"))
        self.assertEqual(calls[0][1], "https://example.com/docs")

    def test_launches_terminal_as_admin_with_conversation(self) -> None:
        calls: list[tuple[str, str, str]] = []

        def fake_shell_execute(verb: str, exe: str, params: str) -> int:
            calls.append((verb, exe, params))
            return 42

        cfg = launcher.default_config()
        cfg["terminal"]["conversation_id"] = "test-conv-123"

        msg = launcher.launch_app(
            "terminal",
            cfg=cfg,
            shell_execute=fake_shell_execute,
            exists=lambda _: True,
        )
        self.assertIn("terminal", msg.lower())
        self.assertEqual(len(calls), 1)
        verb, exe, params = calls[0]
        self.assertEqual(verb, "runas")
        self.assertTrue(exe.lower().endswith("wt.exe"))
        self.assertIn("--conversation test-conv-123", params)
        self.assertIn("-i", params)

    def test_missing_executable_raises_file_not_found(self) -> None:
        with self.assertRaises(FileNotFoundError):
            launcher.launch_app("obsidian", exists=lambda _: False)

    def test_close_app_uses_allowlisted_process_name(self) -> None:
        ran: list[list[str]] = []

        def fake_run(args: list[str], **_kwargs: object) -> object:
            ran.append(args)
            return object()

        msg = launcher.close_app("spotify", runner=fake_run)
        self.assertIn("spotify", msg.lower())
        self.assertEqual(ran, [["taskkill", "/IM", "Spotify.exe"]])

    def test_close_app_rejects_unknown_or_terminal(self) -> None:
        with self.assertRaises(ValueError):
            launcher.close_app("explorer")
        with self.assertRaises(ValueError):
            launcher.close_app("terminal")

    def test_run_mode_executes_open_and_close_steps(self) -> None:
        opened: list[str] = []
        closed: list[str] = []

        actions = launcher.run_mode(
            "study",
            launch_fn=lambda a, u=None: (opened.append(a) or f"Launched {a}"),
            close_fn=lambda a: (closed.append(a) or f"Closed {a}"),
        )
        self.assertEqual(opened, ["obsidian"])
        self.assertEqual(closed, ["spotify"])
        self.assertEqual(len(actions), 2)

    def test_run_mode_rejects_unknown_mode(self) -> None:
        with self.assertRaises(ValueError):
            launcher.run_mode("gaming")


if __name__ == "__main__":
    unittest.main()
