import json
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from queue import Queue

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import server


class TestBridgeServer(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.session_file = Path(self.tmpdir.name) / "bridge_session.json"
        self.events: Queue[server.BridgeEvent] = Queue()
        self.launched: list[tuple[str, str | None]] = []
        self.closed: list[str] = []
        self.modes: list[str] = []

        def fake_launcher(app_name: str, url: str | None = None) -> str:
            if app_name == "bad":
                raise ValueError("Unknown app")
            self.launched.append((app_name, url))
            return f"Launched {app_name}"

        def fake_closer(app_name: str) -> str:
            if app_name == "bad":
                raise ValueError("Unknown app")
            self.closed.append(app_name)
            return f"Closed {app_name}"

        def fake_mode(mode_name: str) -> list[str]:
            if mode_name == "bad":
                raise ValueError("Unknown mode")
            self.modes.append(mode_name)
            return [f"Applied {mode_name}"]

        self.bridge = server.BridgeServer(
            events=self.events,
            session_file=self.session_file,
            launcher_fn=fake_launcher,
            closer_fn=fake_closer,
            mode_fn=fake_mode,
        )
        self.port, self.token = self.bridge.start()
        self.base_url = f"http://127.0.0.1:{self.port}"

    def tearDown(self) -> None:
        self.bridge.stop()
        self.tmpdir.cleanup()

    def _request(
        self,
        method: str,
        path: str,
        body: bytes | None = None,
        token: str | None = None,
    ) -> tuple[int, dict]:
        headers = {}
        if body is not None:
            headers["Content-Type"] = "application/json"
        if token is not None:
            headers["Authorization"] = f"Bearer {token}"
        req = urllib.request.Request(
            f"{self.base_url}{path}", data=body, headers=headers, method=method
        )
        try:
            with urllib.request.urlopen(req, timeout=3) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as err:
            with err:
                return err.code, json.loads(err.read().decode("utf-8"))

    def test_health_apps_and_modes_endpoints(self) -> None:
        status, data = self._request("GET", "/health")
        self.assertEqual(status, 200)
        self.assertEqual(data["status"], "ok")

        status, apps = self._request("GET", "/apps")
        self.assertEqual(status, 200)
        self.assertEqual(set(apps["apps"].keys()), {"obsidian", "spotify", "edge", "terminal"})

        status, modes = self._request("GET", "/modes")
        self.assertEqual(status, 200)
        self.assertEqual(set(modes["modes"].keys()), {"study", "dev", "focus", "chill"})

    def test_launch_requires_valid_bearer_token(self) -> None:
        payload = json.dumps({"app": "edge"}).encode("utf-8")
        status, _ = self._request("POST", "/launch", body=payload, token=None)
        self.assertEqual(status, 401)
        status, _ = self._request("POST", "/launch", body=payload, token="wrong-token")
        self.assertEqual(status, 401)
        self.assertEqual(self.launched, [])

    def test_launch_close_and_mode_endpoints(self) -> None:
        status, data = self._request(
            "POST",
            "/launch",
            body=json.dumps({"app": "edge", "url": "https://example.com"}).encode("utf-8"),
            token=self.token,
        )
        self.assertEqual(status, 200)
        self.assertEqual(data["message"], "Launched edge")
        self.assertEqual(self.launched, [("edge", "https://example.com")])

        status, data = self._request(
            "POST",
            "/close",
            body=json.dumps({"app": "spotify"}).encode("utf-8"),
            token=self.token,
        )
        self.assertEqual(status, 200)
        self.assertEqual(self.closed, ["spotify"])

        status, data = self._request(
            "POST",
            "/mode",
            body=json.dumps({"mode": "focus"}).encode("utf-8"),
            token=self.token,
        )
        self.assertEqual(status, 200)
        self.assertEqual(self.modes, ["focus"])
        self.assertEqual(data["actions"], ["Applied focus"])

    def test_requests_rejected_when_paused(self) -> None:
        self.bridge.set_paused(True)
        for path, body in (
            ("/launch", {"app": "obsidian"}),
            ("/close", {"app": "spotify"}),
            ("/mode", {"mode": "focus"}),
        ):
            status, _ = self._request(
                "POST", path, body=json.dumps(body).encode("utf-8"), token=self.token
            )
            self.assertEqual(status, 423)

    def test_malformed_json_and_bad_values_return_400(self) -> None:
        status, _ = self._request("POST", "/launch", body=b"{not-json", token=self.token)
        self.assertEqual(status, 400)

        status, _ = self._request(
            "POST", "/mode", body=json.dumps({"mode": "bad"}).encode("utf-8"), token=self.token
        )
        self.assertEqual(status, 400)

    def test_stop_removes_session_file(self) -> None:
        self.assertTrue(self.session_file.exists())
        self.bridge.stop()
        self.assertFalse(self.session_file.exists())


if __name__ == "__main__":
    unittest.main()
