from __future__ import annotations

import hmac
import json
import os
import secrets
from dataclasses import dataclass
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from queue import Queue
from threading import Event, Thread
from typing import Any, Callable

from config import DEFAULT_OBSIDIAN_VAULT_DIR, default_config
from launcher import close_app, launch_app, run_mode
from obsidian import add_daily_task, ensure_daily_note, list_daily_tasks


@dataclass(frozen=True, slots=True)
class BridgeEvent:
    timestamp: str
    level: str
    message: str


def _now() -> str:
    return datetime.now().strftime("%H:%M:%S")


class BridgeServer:
    def __init__(
        self,
        events: Queue[BridgeEvent],
        session_file: Path,
        launcher_fn: Callable[[str, str | None], str] | None = None,
        closer_fn: Callable[[str], str] | None = None,
        mode_fn: Callable[[str], list[str]] | None = None,
        get_config: Callable[[], dict[str, Any]] | None = None,
    ) -> None:
        self._events = events
        self._session_file = session_file
        self._get_config = get_config or default_config
        self._launcher_fn = launcher_fn or (lambda a, u=None: launch_app(a, u, cfg=self._get_config()))
        self._closer_fn = closer_fn or (lambda a: close_app(a, cfg=self._get_config()))
        self._mode_fn = mode_fn or (lambda m: run_mode(m, cfg=self._get_config()))
        self._paused = Event()
        self._token = secrets.token_urlsafe(24)
        self._httpd: ThreadingHTTPServer | None = None
        self._thread: Thread | None = None
        self._port: int = 0

    @property
    def is_paused(self) -> bool:
        return self._paused.is_set()

    def set_paused(self, paused: bool) -> None:
        if paused:
            self._paused.set()
            self._emit("INFO", "API paused by user")
        else:
            self._paused.clear()
            self._emit("INFO", "API resumed by user")

    def _emit(self, level: str, message: str) -> None:
        self._events.put(BridgeEvent(_now(), level, message))

    def _write_session_atomic(self, port: int) -> None:
        self._session_file.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._session_file.with_suffix(".tmp")
        payload = json.dumps(
            {
                "host": "127.0.0.1",
                "port": port,
                "url": f"http://127.0.0.1:{port}",
                "token": self._token,
                "pid": os.getpid(),
            },
            indent=2,
        )
        tmp.write_text(payload, encoding="utf-8")
        os.replace(tmp, self._session_file)

    def start(self) -> tuple[int, str]:
        if self._httpd is not None:
            return self._port, self._token

        bridge = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: object) -> None:
                return

            def _send_json(self, code: int, data: dict) -> None:
                raw = json.dumps(data).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def _read_authed_json(self) -> dict | None:
                auth = self.headers.get("Authorization", "")
                expected = f"Bearer {bridge._token}"
                if not hmac.compare_digest(auth, expected):
                    bridge._emit("WARN", f"Blocked unauthorized {self.path} request")
                    self._send_json(401, {"error": "Unauthorized"})
                    return None

                if bridge.is_paused:
                    bridge._emit("WARN", f"Blocked {self.path} while API is paused")
                    self._send_json(423, {"error": "Bridge API is paused"})
                    return None

                try:
                    length = int(self.headers.get("Content-Length", "0"))
                except ValueError:
                    self._send_json(400, {"error": "Invalid Content-Length"})
                    return None
                if length <= 0 or length > 8192:
                    self._send_json(400, {"error": "Invalid request body size"})
                    return None

                try:
                    body = json.loads(self.rfile.read(length).decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError):
                    self._send_json(400, {"error": "Malformed JSON"})
                    return None

                if not isinstance(body, dict):
                    self._send_json(400, {"error": "JSON object required"})
                    return None
                return body

            def do_GET(self) -> None:
                cfg = bridge._get_config()
                if self.path == "/health":
                    self._send_json(200, {"status": "ok", "paused": bridge.is_paused})
                elif self.path == "/apps":
                    apps = cfg.get("apps", {})
                    self._send_json(
                        200,
                        {"apps": {k: v.get("label", k) for k, v in apps.items()}},
                    )
                elif self.path == "/modes":
                    modes = cfg.get("modes", {})
                    self._send_json(
                        200,
                        {"modes": {k: v.get("description", k) for k, v in modes.items()}},
                    )
                elif self.path == "/obsidian/daily":
                    vault_dir = Path(str(cfg.get("obsidian", {}).get("vault_dir", DEFAULT_OBSIDIAN_VAULT_DIR)))
                    note = ensure_daily_note(vault_dir)
                    self._send_json(200, {"path": str(note), "tasks": list_daily_tasks(note)})
                else:
                    self._send_json(404, {"error": "Not found"})

            def do_POST(self) -> None:
                if self.path not in ("/launch", "/close", "/mode", "/obsidian/task"):
                    self._send_json(404, {"error": "Not found"})
                    return

                body = self._read_authed_json()
                if body is None:
                    return

                if self.path == "/obsidian/task":
                    task_text = body.get("text")
                    if not isinstance(task_text, str) or not task_text.strip():
                        self._send_json(400, {"error": "Field 'text' (non-empty string) is required"})
                        return
                    cfg = bridge._get_config()
                    vault_dir = Path(str(cfg.get("obsidian", {}).get("vault_dir", DEFAULT_OBSIDIAN_VAULT_DIR)))
                    note = ensure_daily_note(vault_dir)
                    add_daily_task(note, task_text)
                    bridge._emit("INFO", f"API -> Added Obsidian task: {task_text.strip()}")
                    self._send_json(200, {"status": "ok", "path": str(note), "task": task_text.strip()})
                    return

                if self.path == "/launch":
                    app_name = body.get("app")
                    url = body.get("url")
                    if not isinstance(app_name, str):
                        self._send_json(400, {"error": "Field 'app' (string) is required"})
                        return
                    if url is not None and not isinstance(url, str):
                        self._send_json(400, {"error": "Field 'url' must be a string"})
                        return
                    try:
                        msg = bridge._launcher_fn(app_name, url)
                    except ValueError as err:
                        bridge._emit("WARN", f"API rejected: {err}")
                        self._send_json(400, {"error": str(err)})
                        return
                    except (FileNotFoundError, RuntimeError) as err:
                        bridge._emit("ERROR", f"API launch failed: {err}")
                        self._send_json(500, {"error": str(err)})
                        return
                    bridge._emit("INFO", f"API -> {msg}")
                    self._send_json(200, {"status": "ok", "message": msg})
                    return

                if self.path == "/close":
                    app_name = body.get("app")
                    if not isinstance(app_name, str):
                        self._send_json(400, {"error": "Field 'app' (string) is required"})
                        return
                    try:
                        msg = bridge._closer_fn(app_name)
                    except ValueError as err:
                        bridge._emit("WARN", f"API rejected: {err}")
                        self._send_json(400, {"error": str(err)})
                        return
                    bridge._emit("INFO", f"API -> {msg}")
                    self._send_json(200, {"status": "ok", "message": msg})
                    return

                if self.path == "/mode":
                    mode_name = body.get("mode")
                    if not isinstance(mode_name, str):
                        self._send_json(400, {"error": "Field 'mode' (string) is required"})
                        return
                    try:
                        actions = bridge._mode_fn(mode_name)
                    except ValueError as err:
                        bridge._emit("WARN", f"API rejected: {err}")
                        self._send_json(400, {"error": str(err)})
                        return
                    except (FileNotFoundError, RuntimeError) as err:
                        bridge._emit("ERROR", f"API mode failed: {err}")
                        self._send_json(500, {"error": str(err)})
                        return
                    bridge._emit("INFO", f"API mode '{mode_name}' -> {', '.join(actions)}")
                    self._send_json(200, {"status": "ok", "mode": mode_name, "actions": actions})

        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._port = int(self._httpd.server_address[1])
        self._write_session_atomic(self._port)
        self._thread = Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()
        self._emit("INFO", f"Bridge listening on 127.0.0.1:{self._port}")
        return self._port, self._token

    def stop(self) -> None:
        if self._httpd is not None:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None
        try:
            if self._session_file.exists():
                self._session_file.unlink()
        except OSError:
            pass
