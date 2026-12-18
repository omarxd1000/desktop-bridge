from __future__ import annotations

import ctypes
import os
import subprocess
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

from config import (
    DEFAULT_AGY_EXE,
    DEFAULT_CONVERSATION_ID,
    DEFAULT_OBSIDIAN_VAULT_DIR,
    DEFAULT_OBSIDIAN_VAULT_NAME,
    DEFAULT_TASKS_FILE,
    DEFAULT_WORKSPACE_DIR,
    default_config,
)
from obsidian import build_obsidian_uri, ensure_daily_note

CONVERSATION_ID: str = DEFAULT_CONVERSATION_ID
WORKSPACE_DIR: str = DEFAULT_WORKSPACE_DIR
TASKS_FILE: Path = Path(DEFAULT_TASKS_FILE)
AGY_EXE: str = DEFAULT_AGY_EXE

_DEFAULT_CFG = default_config()
ALLOWED_APPS: dict[str, dict[str, Any]] = _DEFAULT_CFG["apps"]
WORKFLOW_MODES: dict[str, dict[str, Any]] = _DEFAULT_CFG["modes"]

_FORBIDDEN_URL_CHARS = set(' ;|&`$\n\r\t"\'<>')


def validate_url(url: str) -> str:
    cleaned = url.strip()
    if not cleaned or any(ch in _FORBIDDEN_URL_CHARS for ch in cleaned):
        raise ValueError(f"Invalid URL: {url!r}")
    parsed = urlparse(cleaned)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError(f"Only http:// and https:// URLs are allowed: {url!r}")
    return cleaned


def _default_shell_execute(verb: str, exe: str, params: str, cwd: str = WORKSPACE_DIR) -> int:
    result = ctypes.windll.shell32.ShellExecuteW(None, verb, exe, params, cwd, 1)
    return int(result)


def open_obsidian_note(relative_file: str, *, cfg: dict[str, Any] | None = None) -> str:
    active_cfg = cfg if cfg is not None else default_config()
    vault_name = str(active_cfg.get("obsidian", {}).get("vault_name", DEFAULT_OBSIDIAN_VAULT_NAME))
    uri = build_obsidian_uri(vault_name, relative_file)
    os.startfile(uri)  # type: ignore[attr-defined]
    return f"Opened Obsidian note: {relative_file}"


def launch_app(
    app_name: str,
    url: str | None = None,
    *,
    cfg: dict[str, Any] | None = None,
    popen: Callable[..., object] = subprocess.Popen,
    shell_execute: Callable[[str, str, str], int] | None = None,
    exists: Callable[[str], bool] = os.path.exists,
) -> str:
    active_cfg = cfg if cfg is not None else default_config()
    apps: dict[str, dict[str, Any]] = active_cfg.get("apps", ALLOWED_APPS)
    term_cfg: dict[str, Any] = active_cfg.get("terminal", {})
    obs_cfg: dict[str, Any] = active_cfg.get("obsidian", {})

    key = app_name.strip().lower()
    if key not in apps:
        raise ValueError(f"App {app_name!r} is not in the allowlist: {sorted(apps)}")

    spec = apps[key]
    exe = str(spec["path"])
    if not exists(exe):
        raise FileNotFoundError(f"Executable not found for {key}: {exe}")

    if key == "terminal":
        agy_exe = str(term_cfg.get("agy_exe", AGY_EXE))
        if not exists(agy_exe):
            raise FileNotFoundError(f"Antigravity CLI not found: {agy_exe}")
        conv_id = str(term_cfg.get("conversation_id", CONVERSATION_ID)).strip()
        workspace = str(term_cfg.get("workspace_dir", WORKSPACE_DIR)).strip() or WORKSPACE_DIR
        prompt = str(term_cfg.get("startup_prompt", "")).strip()

        if obs_cfg.get("use_daily_note_for_startup", False):
            vault_dir = Path(str(obs_cfg.get("vault_dir", DEFAULT_OBSIDIAN_VAULT_DIR)))
            if vault_dir.exists():
                daily = ensure_daily_note(vault_dir)
                prompt = (
                    f"Read today's Obsidian Daily Note ({daily}), summarize my pending tasks, "
                    "and ask me which workflow or apps I want to run before opening anything."
                )

        run_as_admin = bool(term_cfg.get("run_as_admin", True))

        agy_args = f'"{agy_exe}"'
        if conv_id:
            agy_args += f" --conversation {conv_id}"
        if prompt:
            safe_prompt = prompt.replace('"', "'")
            agy_args += f' -i "{safe_prompt}"'
        params = f'-d "{workspace}" {agy_args}'

        if run_as_admin:
            runner = shell_execute or (lambda v, e, p: _default_shell_execute(v, e, p, workspace))
            code = runner("runas", exe, params)
            if code <= 32:
                raise RuntimeError(f"Admin Terminal launch declined or failed (ShellExecute code {code})")
            return f"Launched Admin Terminal -> agy --conversation {conv_id or 'new'}"
        else:
            popen([exe, "-d", workspace, agy_exe] + (["--conversation", conv_id] if conv_id else []) + (["-i", prompt] if prompt else []))
            return f"Launched Terminal -> agy --conversation {conv_id or 'new'}"

    cmd = [exe]
    if url:
        if not spec.get("accepts_url", key == "edge"):
            raise ValueError(f"URL argument is not enabled for {key!r}")
        cmd.append(validate_url(url))

    popen(cmd)
    return f"Launched {spec.get('label', key)}" + (f" ({cmd[1]})" if len(cmd) > 1 else "")


def close_app(
    app_name: str,
    *,
    cfg: dict[str, Any] | None = None,
    runner: Callable[..., object] = subprocess.run,
) -> str:
    active_cfg = cfg if cfg is not None else default_config()
    apps: dict[str, dict[str, Any]] = active_cfg.get("apps", ALLOWED_APPS)

    key = app_name.strip().lower()
    if key not in apps or not apps[key].get("process"):
        raise ValueError(f"App {app_name!r} cannot be closed via Desktop Bridge")

    proc_name = str(apps[key]["process"])
    runner(
        ["taskkill", "/IM", proc_name],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    return f"Closed {apps[key].get('label', key)}"


def run_mode(
    mode_name: str,
    *,
    cfg: dict[str, Any] | None = None,
    launch_fn: Callable[[str, str | None], str] | None = None,
    close_fn: Callable[[str], str] | None = None,
) -> list[str]:
    active_cfg = cfg if cfg is not None else default_config()
    modes: dict[str, dict[str, Any]] = active_cfg.get("modes", WORKFLOW_MODES)

    key = mode_name.strip().lower()
    if key not in modes:
        raise ValueError(f"Unknown mode {mode_name!r}. Valid modes: {sorted(modes)}")

    do_launch = launch_fn or (lambda a, u=None: launch_app(a, u, cfg=active_cfg))
    do_close = close_fn or (lambda a: close_app(a, cfg=active_cfg))

    spec = modes[key]
    actions: list[str] = []
    for app_key in spec.get("close", []):
        actions.append(do_close(app_key))
    for app_key in spec.get("open", []):
        actions.append(do_launch(app_key, None))
    for url in spec.get("urls", []):
        if isinstance(url, str) and url.strip():
            actions.append(do_launch("edge", url.strip()))
    return actions
