from __future__ import annotations

import copy
import json
import os
from pathlib import Path
from typing import Any

_BASE_DIR = Path(__file__).resolve().parent
_LOCAL_APPDATA = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local")))
_APPDATA = Path(os.environ.get("APPDATA", str(Path.home() / "AppData" / "Roaming")))

DEFAULT_CONFIG_FILE = _BASE_DIR / "config.json"
DEFAULT_CONVERSATION_ID = ""
DEFAULT_WORKSPACE_DIR = str(_BASE_DIR)
DEFAULT_TASKS_FILE = str(_BASE_DIR / "tasks.md")
DEFAULT_AGY_EXE = str(_LOCAL_APPDATA / "agy" / "bin" / "agy.exe")
DEFAULT_OBSIDIAN_VAULT_DIR = str(Path.home() / "Documents" / "Obsidian")
DEFAULT_OBSIDIAN_VAULT_NAME = "notes"

THEMES: dict[str, dict[str, str]] = {
    "Midnight Slate": {
        "bg": "#0f172a",
        "card": "#1e293b",
        "card_alt": "#273449",
        "accent": "#22d3ee",
        "accent_btn": "#0e7490",
        "mode_btn": "#1d4ed8",
        "danger_btn": "#b91c1c",
        "btn": "#334155",
        "text": "#f8fafc",
        "muted": "#94a3b8",
        "ok": "#34d399",
        "warn": "#fbbf24",
        "err": "#f87171",
        "input_bg": "#020617",
        "border": "#334155",
    },
    "Solarized Dark": {
        "bg": "#002b36",
        "card": "#073642",
        "card_alt": "#0b4352",
        "accent": "#2aa198",
        "accent_btn": "#268bd2",
        "mode_btn": "#6c71c4",
        "danger_btn": "#dc322f",
        "btn": "#114b5a",
        "text": "#eee8d5",
        "muted": "#93a1a1",
        "ok": "#859900",
        "warn": "#b58900",
        "err": "#dc322f",
        "input_bg": "#00212b",
        "border": "#1b5563",
    },
    "Tokyo Night": {
        "bg": "#1a1b26",
        "card": "#24283b",
        "card_alt": "#2f3549",
        "accent": "#7aa2f7",
        "accent_btn": "#3d59a1",
        "mode_btn": "#7dcfff",
        "danger_btn": "#c53b53",
        "btn": "#343b58",
        "text": "#c0caf5",
        "muted": "#787c99",
        "ok": "#9ece6a",
        "warn": "#e0af68",
        "err": "#f7768e",
        "input_bg": "#16161e",
        "border": "#414868",
    },
    "Emerald Terminal": {
        "bg": "#07110d",
        "card": "#0f211a",
        "card_alt": "#163026",
        "accent": "#10b981",
        "accent_btn": "#047857",
        "mode_btn": "#0d9488",
        "danger_btn": "#be123c",
        "btn": "#1b3b2f",
        "text": "#ecfdf5",
        "muted": "#6ee7b7",
        "ok": "#34d399",
        "warn": "#f59e0b",
        "err": "#fb7185",
        "input_bg": "#040a07",
        "border": "#1f4d3b",
    },
    "Clean Light": {
        "bg": "#f1f5f9",
        "card": "#ffffff",
        "card_alt": "#e2e8f0",
        "accent": "#0284c7",
        "accent_btn": "#0369a1",
        "mode_btn": "#2563eb",
        "danger_btn": "#dc2626",
        "btn": "#e2e8f0",
        "text": "#0f172a",
        "muted": "#475569",
        "ok": "#059669",
        "warn": "#d97706",
        "err": "#dc2626",
        "input_bg": "#f8fafc",
        "border": "#cbd5e1",
    },
    "Catppuccin Mocha": {
        "bg": "#1e1e2e",
        "card": "#26263a",
        "card_alt": "#313244",
        "accent": "#cba6f7",
        "accent_btn": "#8839ef",
        "mode_btn": "#74c7ec",
        "danger_btn": "#d20f39",
        "btn": "#3b3d54",
        "text": "#cdd6f4",
        "muted": "#a6adc8",
        "ok": "#a6e3a1",
        "warn": "#f9e2af",
        "err": "#f38ba8",
        "input_bg": "#181825",
        "border": "#45475a",
    },
    "Nord": {
        "bg": "#2e3440",
        "card": "#3b4252",
        "card_alt": "#434c5e",
        "accent": "#88c0d0",
        "accent_btn": "#5e81ac",
        "mode_btn": "#81a1c1",
        "danger_btn": "#bf616a",
        "btn": "#4c566a",
        "text": "#eceff4",
        "muted": "#d8dee9",
        "ok": "#a3be8c",
        "warn": "#ebcb8b",
        "err": "#bf616a",
        "input_bg": "#242933",
        "border": "#4c566a",
    },
    "Dracula": {
        "bg": "#282a36",
        "card": "#323546",
        "card_alt": "#3c4054",
        "accent": "#bd93f9",
        "accent_btn": "#6272a4",
        "mode_btn": "#ff79c6",
        "danger_btn": "#ff5555",
        "btn": "#44475a",
        "text": "#f8f8f2",
        "muted": "#a9b1d6",
        "ok": "#50fa7b",
        "warn": "#f1fa8c",
        "err": "#ff5555",
        "input_bg": "#1f212b",
        "border": "#4d516b",
    },
    "Gruvbox Dark": {
        "bg": "#1d2021",
        "card": "#282828",
        "card_alt": "#32302f",
        "accent": "#fabd2f",
        "accent_btn": "#d79921",
        "mode_btn": "#458588",
        "danger_btn": "#cc241d",
        "btn": "#3c3836",
        "text": "#ebdbb2",
        "muted": "#a89984",
        "ok": "#b8bb26",
        "warn": "#fe8019",
        "err": "#fb4934",
        "input_bg": "#161819",
        "border": "#504945",
    },
    "Rose Pine": {
        "bg": "#191724",
        "card": "#1f1d2e",
        "card_alt": "#26233a",
        "accent": "#ebbcba",
        "accent_btn": "#907aa9",
        "mode_btn": "#31748f",
        "danger_btn": "#eb6f92",
        "btn": "#2e2a45",
        "text": "#e0def4",
        "muted": "#908caa",
        "ok": "#9ccfd8",
        "warn": "#f6c177",
        "err": "#eb6f92",
        "input_bg": "#14121d",
        "border": "#403d52",
    },
}


def default_config() -> dict[str, Any]:
    return copy.deepcopy(
        {
            "theme": "Midnight Slate",
            "obsidian": {
                "vault_dir": DEFAULT_OBSIDIAN_VAULT_DIR,
                "vault_name": DEFAULT_OBSIDIAN_VAULT_NAME,
                "use_daily_note_for_startup": True,
            },
            "terminal": {
                "autostart": True,
                "run_as_admin": True,
                "conversation_id": DEFAULT_CONVERSATION_ID,
                "workspace_dir": DEFAULT_WORKSPACE_DIR,
                "tasks_file": DEFAULT_TASKS_FILE,
                "agy_exe": DEFAULT_AGY_EXE,
                "startup_prompt": f"Check {DEFAULT_TASKS_FILE} and start the workflow you see fit.",
            },
            "apps": {
                "obsidian": {
                    "label": "Obsidian",
                    "path": str(_LOCAL_APPDATA / "Programs" / "Obsidian" / "Obsidian.exe"),
                    "process": "Obsidian.exe",
                    "accepts_url": False,
                },
                "spotify": {
                    "label": "Spotify",
                    "path": str(_APPDATA / "Spotify" / "Spotify.exe"),
                    "process": "Spotify.exe",
                    "accepts_url": False,
                },
                "edge": {
                    "label": "Microsoft Edge",
                    "path": r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                    "process": "msedge.exe",
                    "accepts_url": True,
                },
                "terminal": {
                    "label": "Admin Terminal",
                    "path": str(_LOCAL_APPDATA / "Microsoft" / "WindowsApps" / "wt.exe"),
                    "process": "",
                    "accepts_url": False,
                },
            },
            "modes": {
                "study": {
                    "label": "Study",
                    "description": "Open Obsidian, close Spotify",
                    "open": ["obsidian"],
                    "close": ["spotify"],
                    "urls": [],
                },
                "dev": {
                    "label": "Dev",
                    "description": "Open Edge, close Spotify",
                    "open": ["edge"],
                    "close": ["spotify"],
                    "urls": [],
                },
                "focus": {
                    "label": "Focus (Save RAM)",
                    "description": "Close Spotify & Edge, keep Obsidian/Terminal",
                    "open": [],
                    "close": ["spotify", "edge"],
                    "urls": [],
                },
                "chill": {
                    "label": "Chill",
                    "description": "Open Spotify & Edge",
                    "open": ["spotify", "edge"],
                    "close": [],
                    "urls": [],
                },
            },
        }
    )


def load_config(path: Path = DEFAULT_CONFIG_FILE) -> dict[str, Any]:
    defaults = default_config()
    if not path.exists():
        return defaults
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(loaded, dict):
            return defaults
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return defaults

    if isinstance(loaded.get("theme"), str) and loaded["theme"] in THEMES:
        defaults["theme"] = loaded["theme"]
    if isinstance(loaded.get("obsidian"), dict):
        defaults["obsidian"].update(loaded["obsidian"])
    if isinstance(loaded.get("terminal"), dict):
        defaults["terminal"].update(loaded["terminal"])
    if isinstance(loaded.get("apps"), dict) and loaded["apps"]:
        defaults["apps"] = loaded["apps"]
    if isinstance(loaded.get("modes"), dict):
        defaults["modes"] = loaded["modes"]
    return defaults


def save_config(cfg: dict[str, Any], path: Path = DEFAULT_CONFIG_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    os.replace(tmp, path)
