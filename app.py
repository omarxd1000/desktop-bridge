from __future__ import annotations

import argparse
import ctypes
import sys
import tkinter as tk
from datetime import date, datetime
from pathlib import Path
from queue import Empty, Queue
from tkinter import filedialog, messagebox
from typing import Any, Callable

from config import (
    DEFAULT_CONFIG_FILE,
    DEFAULT_OBSIDIAN_VAULT_DIR,
    DEFAULT_OBSIDIAN_VAULT_NAME,
    THEMES,
    default_config,
    load_config,
    save_config,
)
from launcher import close_app, launch_app, open_obsidian_note, run_mode
from obsidian import ensure_daily_note
from server import BridgeEvent, BridgeServer

DEFAULT_SESSION_FILE = Path(__file__).resolve().parent / "bridge_session.json"


def _enable_windows_dpi_awareness() -> None:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass


def _resource_path(relative: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / relative


def _contrast_fg(hex_color: str) -> str:
    h = hex_color.lstrip("#")
    if len(h) != 6:
        return "#ffffff"
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    luminance = (0.299 * r + 0.587 * g + 0.114 * b) / 255.0
    return "#0f172a" if luminance > 0.62 else "#ffffff"


class DesktopBridgeApp(tk.Tk):
    def __init__(
        self,
        *,
        autostart_terminal: bool | None = None,
        session_file: Path = DEFAULT_SESSION_FILE,
        config_file: Path = DEFAULT_CONFIG_FILE,
        launcher_fn: Callable[[str, str | None], str] | None = None,
        closer_fn: Callable[[str], str] | None = None,
        mode_fn: Callable[[str], list[str]] | None = None,
    ) -> None:
        super().__init__()
        self.title("Desktop Bridge")
        self.geometry("580x450")
        self.minsize(520, 400)

        ico = _resource_path("assets/logo.ico")
        if ico.exists():
            try:
                self.iconbitmap(str(ico))
            except tk.TclError:
                pass

        self.config_file = config_file
        self.cfg: dict[str, Any] = load_config(config_file)
        self.theme_name = self.cfg.get("theme", "Midnight Slate")
        if self.theme_name not in THEMES:
            self.theme_name = "Midnight Slate"

        self._launcher_fn = launcher_fn or (lambda a, u=None: launch_app(a, u, cfg=self.cfg))
        self._closer_fn = closer_fn or (lambda a: close_app(a, cfg=self.cfg))
        self._mode_fn = mode_fn or (lambda m: run_mode(m, cfg=self.cfg))
        self._closed = False
        self._poll_id: str | None = None
        self._active_tab = "dashboard"
        self._log_entries: list[tuple[str, str, str]] = []

        self.events: Queue[BridgeEvent] = Queue()
        self.bridge = BridgeServer(
            events=self.events,
            session_file=session_file,
            launcher_fn=self._launcher_fn,
            closer_fn=self._closer_fn,
            mode_fn=self._mode_fn,
            get_config=lambda: self.cfg,
        )
        self.port, self.token = self.bridge.start()

        self._build_shell()
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self._poll_id = self.after(50, self.poll_events)

        should_autostart = (
            autostart_terminal
            if autostart_terminal is not None
            else bool(self.cfg.get("terminal", {}).get("autostart", True))
        )
        if should_autostart:
            self.after(250, lambda: self.quick_launch("terminal"))

    @property
    def t(self) -> dict[str, str]:
        return THEMES[self.theme_name]

    def _vault_dir(self) -> Path:
        return Path(str(self.cfg.get("obsidian", {}).get("vault_dir", DEFAULT_OBSIDIAN_VAULT_DIR)))

    def _apply_dwm_style(self) -> None:
        try:
            self.update_idletasks()
            hwnd = ctypes.windll.user32.GetParent(self.winfo_id()) or self.winfo_id()
            dark = 0 if self.theme_name == "Clean Light" else 1
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, 20, ctypes.byref(ctypes.c_int(dark)), 4
            )
            # Rounded corners preference on Windows 11 (DWMWCP_ROUND = 2)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, 33, ctypes.byref(ctypes.c_int(2)), 4
            )
        except Exception:
            pass

    def _card(self, parent: tk.Widget, *, padx: int = 10, pady: int = 8) -> tk.Frame:
        th = self.t
        return tk.Frame(
            parent,
            bg=th["card"],
            padx=padx,
            pady=pady,
            highlightthickness=1,
            highlightbackground=th["border"],
            highlightcolor=th["border"],
        )

    def _soft_button(
        self,
        parent: tk.Widget,
        *,
        text: str,
        command: Callable[[], object],
        bg: str,
        fg: str | None = None,
        font: tuple = ("Segoe UI", 8, "bold"),
        padx: int = 8,
        pady: int = 4,
    ) -> tk.Button:
        th = self.t
        resolved_fg = fg if fg is not None else _contrast_fg(bg)
        btn = tk.Button(
            parent,
            text=text,
            command=command,
            bg=bg,
            fg=resolved_fg,
            activebackground=th["accent"],
            activeforeground=_contrast_fg(th["accent"]),
            relief="flat",
            bd=0,
            highlightthickness=1,
            highlightbackground=th["border"],
            font=font,
            padx=padx,
            pady=pady,
            cursor="hand2",
        )
        btn.bind("<Enter>", lambda _e, b=btn: b.configure(highlightbackground=th["accent"]))
        btn.bind("<Leave>", lambda _e, b=btn: b.configure(highlightbackground=th["border"]))
        return btn

    def _make_scrollable(self, parent: tk.Widget) -> tk.Frame:
        th = self.t
        canvas = tk.Canvas(parent, bg=th["bg"], highlightthickness=0, bd=0)
        scrollbar = tk.Scrollbar(parent, orient="vertical", command=canvas.yview)
        inner = tk.Frame(canvas, bg=th["bg"])

        win_id = canvas.create_window((0, 0), window=inner, anchor="nw")
        inner.bind(
            "<Configure>",
            lambda _e: canvas.configure(scrollregion=canvas.bbox("all")),
        )
        canvas.bind(
            "<Configure>",
            lambda e: canvas.itemconfigure(win_id, width=e.width),
        )
        canvas.configure(yscrollcommand=scrollbar.set)

        def _on_wheel(event: tk.Event) -> None:
            if canvas.winfo_exists():
                canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

        canvas.bind_all("<MouseWheel>", _on_wheel)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        return inner

    def _build_shell(self) -> None:
        self.unbind_all("<MouseWheel>")
        for child in self.winfo_children():
            child.destroy()

        th = self.t
        self.configure(bg=th["bg"])
        self._apply_dwm_style()

        # Top header bar
        header = tk.Frame(self, bg=th["bg"], padx=12, pady=8)
        header.pack(fill="x")

        title_col = tk.Frame(header, bg=th["bg"])
        title_col.pack(side="left")
        tk.Label(
            title_col,
            text="Desktop Bridge",
            bg=th["bg"],
            fg=th["text"],
            font=("Segoe UI", 12, "bold"),
        ).pack(anchor="w")
        tk.Label(
            title_col,
            text=f"http://127.0.0.1:{self.port}",
            bg=th["bg"],
            fg=th["accent"],
            font=("Consolas", 8),
        ).pack(anchor="w")

        right_col = tk.Frame(header, bg=th["bg"])
        right_col.pack(side="right")

        self.theme_var = tk.StringVar(value=self.theme_name)
        theme_menu = tk.OptionMenu(
            right_col,
            self.theme_var,
            *THEMES.keys(),
            command=self.set_theme,
        )
        theme_menu.configure(
            bg=th["card"],
            fg=th["text"],
            activebackground=th["accent"],
            activeforeground=_contrast_fg(th["accent"]),
            highlightthickness=1,
            highlightbackground=th["border"],
            relief="flat",
            bd=0,
            font=("Segoe UI", 8),
        )
        theme_menu["menu"].configure(bg=th["card"], fg=th["text"])
        theme_menu.pack(side="left", padx=(0, 8))

        is_paused = self.bridge.is_paused
        self.status_badge = tk.Label(
            right_col,
            text="● Paused" if is_paused else "● Listening",
            bg=th["card"],
            fg=th["warn"] if is_paused else th["ok"],
            highlightthickness=1,
            highlightbackground=th["border"],
            font=("Segoe UI", 8, "bold"),
            padx=8,
            pady=4,
        )
        self.status_badge.pack(side="left")

        # Navigation tab bar
        nav = tk.Frame(self, bg=th["bg"], padx=12)
        nav.pack(fill="x", pady=(0, 6))

        self._tab_buttons: dict[str, tk.Button] = {}
        for key, label in (
            ("dashboard", "Dashboard"),
            ("customize", "Apps & Workflows"),
            ("settings", "Settings"),
        ):
            active = key == self._active_tab
            bg_tab = th["accent_btn"] if active else th["card"]
            btn = self._soft_button(
                nav,
                text=label,
                command=lambda k=key: self.switch_tab(k),
                bg=bg_tab,
                fg=_contrast_fg(bg_tab) if active else th["text"],
                font=("Segoe UI", 8, "bold" if active else "normal"),
                padx=10,
                pady=4,
            )
            btn.pack(side="left", padx=(0, 5))
            self._tab_buttons[key] = btn

        self.content = tk.Frame(self, bg=th["bg"], padx=12)
        self.content.pack(fill="both", expand=True, pady=(0, 10))

        self._render_active_tab()

    def switch_tab(self, tab_name: str) -> None:
        self._active_tab = tab_name
        th = self.t
        for key, btn in self._tab_buttons.items():
            active = key == tab_name
            bg_tab = th["accent_btn"] if active else th["card"]
            btn.configure(
                bg=bg_tab,
                fg=_contrast_fg(bg_tab) if active else th["text"],
                font=("Segoe UI", 8, "bold" if active else "normal"),
            )
        self._render_active_tab()

    def set_theme(self, theme_name: str) -> None:
        if theme_name not in THEMES:
            return
        self.theme_name = theme_name
        self.cfg["theme"] = theme_name
        save_config(self.cfg, self.config_file)
        self._build_shell()

    def _render_active_tab(self) -> None:
        self.unbind_all("<MouseWheel>")
        for child in self.content.winfo_children():
            child.destroy()
        if self._active_tab == "dashboard":
            self._build_dashboard_tab()
        elif self._active_tab == "customize":
            self._build_customize_tab()
        else:
            self._build_settings_tab()

    def _build_dashboard_tab(self) -> None:
        th = self.t

        # Quick Launch card
        launch_card = self._card(self.content, padx=10, pady=8)
        launch_card.pack(fill="x", pady=(0, 6))

        tk.Label(
            launch_card,
            text="Quick Launch  (Click = Open  |  × = Close)",
            bg=th["card"],
            fg=th["muted"],
            font=("Segoe UI", 8, "bold"),
        ).pack(anchor="w", pady=(0, 5))

        grid_frame = tk.Frame(launch_card, bg=th["card"])
        grid_frame.pack(fill="x")

        for idx, (key, spec) in enumerate(self.cfg.get("apps", {}).items()):
            col = idx % 4
            row = idx // 4
            pill = tk.Frame(
                grid_frame,
                bg=th["card_alt"],
                highlightthickness=1,
                highlightbackground=th["border"],
            )
            pill.grid(row=row, column=col, sticky="ew", padx=(0, 5), pady=(0, 4))
            grid_frame.columnconfigure(col, weight=1)

            bg_btn = th["accent_btn"] if key == "terminal" else th["btn"]
            tk.Button(
                pill,
                text=str(spec.get("label", key)),
                command=lambda k=key: self.quick_launch(k),
                bg=bg_btn,
                fg=_contrast_fg(bg_btn),
                activebackground=th["accent"],
                activeforeground=_contrast_fg(th["accent"]),
                relief="flat",
                bd=0,
                font=("Segoe UI", 8, "bold"),
                padx=6,
                pady=3,
                cursor="hand2",
            ).pack(side="left", fill="x", expand=True)

            if spec.get("process"):
                tk.Button(
                    pill,
                    text="×",
                    command=lambda k=key: self.quick_close(k),
                    bg=th["card_alt"],
                    fg=th["muted"],
                    activebackground=th["danger_btn"],
                    activeforeground="#ffffff",
                    relief="flat",
                    bd=0,
                    font=("Segoe UI", 9, "bold"),
                    padx=5,
                    pady=2,
                    cursor="hand2",
                ).pack(side="right")

        url_row = tk.Frame(launch_card, bg=th["card"])
        url_row.pack(fill="x", pady=(4, 0))
        tk.Label(
            url_row,
            text="URL:",
            bg=th["card"],
            fg=th["muted"],
            font=("Segoe UI", 8),
        ).pack(side="left", padx=(0, 6))
        self.url_entry = tk.Entry(
            url_row,
            bg=th["input_bg"],
            fg=th["text"],
            insertbackground=th["accent"],
            relief="flat",
            highlightthickness=1,
            highlightbackground=th["border"],
            highlightcolor=th["accent"],
            font=("Consolas", 8),
        )
        self.url_entry.pack(side="left", fill="x", expand=True, ipady=2)

        # Workflow Modes card
        mode_card = self._card(self.content, padx=10, pady=7)
        mode_card.pack(fill="x", pady=(0, 6))

        tk.Label(
            mode_card,
            text="Workflow Modes",
            bg=th["card"],
            fg=th["muted"],
            font=("Segoe UI", 8, "bold"),
        ).pack(anchor="w", pady=(0, 5))

        mode_grid = tk.Frame(mode_card, bg=th["card"])
        mode_grid.pack(fill="x")
        for idx, (key, spec) in enumerate(self.cfg.get("modes", {}).items()):
            col = idx % 4
            row = idx // 4
            btn = self._soft_button(
                mode_grid,
                text=str(spec.get("label", key)),
                command=lambda k=key: self.trigger_mode(k),
                bg=th["mode_btn"],
                padx=6,
                pady=4,
            )
            btn.grid(row=row, column=col, sticky="ew", padx=(0, 5), pady=(0, 4))
            mode_grid.columnconfigure(col, weight=1)

        # Controls bar
        ctrl_bar = self._card(self.content, padx=10, pady=5)
        ctrl_bar.pack(fill="x", pady=(0, 6))

        self.pause_btn = self._soft_button(
            ctrl_bar,
            text="Resume API" if self.bridge.is_paused else "Pause API",
            command=self.toggle_pause,
            bg=th["btn"],
            fg=th["text"],
            font=("Segoe UI", 8),
            padx=8,
            pady=3,
        )
        self.pause_btn.pack(side="left", padx=(0, 6))

        self._soft_button(
            ctrl_bar,
            text="Copy Info",
            command=self.copy_session_info,
            bg=th["btn"],
            fg=th["text"],
            font=("Segoe UI", 8),
            padx=8,
            pady=3,
        ).pack(side="left", padx=(0, 6))

        self._soft_button(
            ctrl_bar,
            text="Today's Note",
            command=self._open_todays_note,
            bg=th["btn"],
            fg=th["text"],
            font=("Segoe UI", 8),
            padx=8,
            pady=3,
        ).pack(side="left")

        self._soft_button(
            ctrl_bar,
            text="Clear Log",
            command=self.clear_log,
            bg=th["btn"],
            fg=th["muted"],
            font=("Segoe UI", 8),
            padx=8,
            pady=3,
        ).pack(side="right")

        # Activity Log (font kept at Consolas 9)
        log_wrap = tk.Frame(
            self.content,
            bg=th["input_bg"],
            highlightthickness=1,
            highlightbackground=th["border"],
        )
        log_wrap.pack(fill="both", expand=True)

        self.log_text = tk.Text(
            log_wrap,
            bg=th["input_bg"],
            fg=th["text"],
            relief="flat",
            bd=0,
            font=("Consolas", 9),
            state="disabled",
            wrap="word",
            padx=8,
            pady=6,
        )
        self.log_text.tag_configure("INFO", foreground=th["ok"])
        self.log_text.tag_configure("WARN", foreground=th["warn"])
        self.log_text.tag_configure("ERROR", foreground=th["err"])
        self.log_text.pack(fill="both", expand=True)

        for ts, level, msg in self._log_entries:
            self._write_log_widget(ts, level, msg)

    def _open_todays_note(self) -> None:
        try:
            vault = self._vault_dir()
            if vault.exists():
                ensure_daily_note(vault)
            msg = open_obsidian_note(f"Documentation/Diary/{date.today().isoformat()}", cfg=self.cfg)
            self._append_log(datetime.now().strftime("%H:%M:%S"), "INFO", msg)
        except Exception as err:
            self._append_log(datetime.now().strftime("%H:%M:%S"), "ERROR", str(err))

    def _build_customize_tab(self) -> None:
        th = self.t
        body = self._make_scrollable(self.content)
        split = tk.Frame(body, bg=th["bg"])
        split.pack(fill="both", expand=True, padx=(0, 4))
        split.columnconfigure(0, weight=1)
        split.columnconfigure(1, weight=1)

        # Left column: Apps Manager
        apps_card = self._card(split, padx=10, pady=10)
        apps_card.grid(row=0, column=0, sticky="nsew", padx=(0, 5))

        tk.Label(
            apps_card,
            text="Allowlisted Apps",
            bg=th["card"],
            fg=th["accent"],
            font=("Segoe UI", 9, "bold"),
        ).pack(anchor="w", pady=(0, 4))

        self.apps_list = tk.Listbox(
            apps_card,
            bg=th["input_bg"],
            fg=th["text"],
            selectbackground=th["accent_btn"],
            selectforeground=_contrast_fg(th["accent_btn"]),
            highlightthickness=1,
            highlightbackground=th["border"],
            relief="flat",
            height=4,
            font=("Consolas", 8),
        )
        self.apps_list.pack(fill="x", pady=(0, 6))
        for k in self.cfg["apps"]:
            self.apps_list.insert("end", k)
        self.apps_list.bind("<<ListboxSelect>>", self._on_select_app)

        self.app_key_var = tk.StringVar()
        self.app_label_var = tk.StringVar()
        self.app_path_var = tk.StringVar()
        self.app_proc_var = tk.StringVar()
        self.app_url_var = tk.BooleanVar(value=False)

        self._form_field(apps_card, "Key (e.g. vscode):", self.app_key_var)
        self._form_field(apps_card, "Display Label:", self.app_label_var)

        path_row = tk.Frame(apps_card, bg=th["card"])
        path_row.pack(fill="x", pady=2)
        tk.Label(path_row, text="Exe Path:", bg=th["card"], fg=th["muted"], font=("Segoe UI", 8)).pack(anchor="w")
        p_in = tk.Frame(path_row, bg=th["card"])
        p_in.pack(fill="x")
        tk.Entry(
            p_in,
            textvariable=self.app_path_var,
            bg=th["input_bg"],
            fg=th["text"],
            insertbackground=th["accent"],
            relief="flat",
            highlightthickness=1,
            highlightbackground=th["border"],
            font=("Consolas", 8),
        ).pack(side="left", fill="x", expand=True, ipady=2)
        self._soft_button(p_in, text="...", command=self._browse_exe, bg=th["btn"], fg=th["text"], padx=6, pady=2).pack(side="right", padx=(4, 0))

        self._form_field(apps_card, "Process Name (for closing):", self.app_proc_var)
        tk.Checkbutton(
            apps_card,
            text="Accepts URL argument",
            variable=self.app_url_var,
            bg=th["card"],
            fg=th["text"],
            selectcolor=th["input_bg"],
            activebackground=th["card"],
            activeforeground=th["text"],
            font=("Segoe UI", 8),
        ).pack(anchor="w", pady=(3, 6))

        app_btns = tk.Frame(apps_card, bg=th["card"])
        app_btns.pack(fill="x")
        self._soft_button(app_btns, text="Save App", command=self._save_app_entry, bg=th["accent_btn"], padx=8, pady=4).pack(side="left", padx=(0, 6))
        self._soft_button(app_btns, text="Delete", command=self._delete_app_entry, bg=th["danger_btn"], fg="#ffffff", padx=8, pady=4).pack(side="left")

        # Right column: Custom Workflow Modes Manager
        modes_card = self._card(split, padx=10, pady=10)
        modes_card.grid(row=0, column=1, sticky="nsew", padx=(5, 0))

        tk.Label(
            modes_card,
            text="Custom Workflow Modes",
            bg=th["card"],
            fg=th["accent"],
            font=("Segoe UI", 9, "bold"),
        ).pack(anchor="w", pady=(0, 4))

        self.modes_list = tk.Listbox(
            modes_card,
            bg=th["input_bg"],
            fg=th["text"],
            selectbackground=th["accent_btn"],
            selectforeground=_contrast_fg(th["accent_btn"]),
            highlightthickness=1,
            highlightbackground=th["border"],
            relief="flat",
            height=4,
            font=("Consolas", 8),
        )
        self.modes_list.pack(fill="x", pady=(0, 6))
        for k in self.cfg["modes"]:
            self.modes_list.insert("end", k)
        self.modes_list.bind("<<ListboxSelect>>", self._on_select_mode)

        self.mode_key_var = tk.StringVar()
        self.mode_label_var = tk.StringVar()
        self.mode_desc_var = tk.StringVar()
        self.mode_open_var = tk.StringVar()
        self.mode_close_var = tk.StringVar()
        self.mode_urls_var = tk.StringVar()

        self._form_field(modes_card, "Mode Key (e.g. coding):", self.mode_key_var)
        self._form_field(modes_card, "Button Label:", self.mode_label_var)
        self._form_field(modes_card, "Description:", self.mode_desc_var)
        self._form_field(modes_card, "OPEN apps (comma-separated):", self.mode_open_var)
        self._form_field(modes_card, "CLOSE apps (comma-separated):", self.mode_close_var)
        self._form_field(modes_card, "Edge URLs (comma-separated):", self.mode_urls_var)

        mode_btns = tk.Frame(modes_card, bg=th["card"])
        mode_btns.pack(fill="x", pady=(6, 0))
        self._soft_button(mode_btns, text="Save Mode", command=self._save_mode_entry, bg=th["accent_btn"], padx=8, pady=4).pack(side="left", padx=(0, 6))
        self._soft_button(mode_btns, text="Delete", command=self._delete_mode_entry, bg=th["danger_btn"], fg="#ffffff", padx=8, pady=4).pack(side="left")

    def _build_settings_tab(self) -> None:
        th = self.t
        body = self._make_scrollable(self.content)
        card = self._card(body, padx=12, pady=10)
        card.pack(fill="x", padx=(0, 4))

        tk.Label(
            card,
            text="Startup, Terminal & Obsidian Settings",
            bg=th["card"],
            fg=th["accent"],
            font=("Segoe UI", 10, "bold"),
        ).pack(anchor="w", pady=(0, 6))

        term = self.cfg.get("terminal", {})
        obs = self.cfg.get("obsidian", {})
        self.set_autostart = tk.BooleanVar(value=bool(term.get("autostart", True)))
        self.set_admin = tk.BooleanVar(value=bool(term.get("run_as_admin", True)))
        self.set_use_daily = tk.BooleanVar(value=bool(obs.get("use_daily_note_for_startup", True)))
        self.set_vault_dir = tk.StringVar(value=str(obs.get("vault_dir", DEFAULT_OBSIDIAN_VAULT_DIR)))
        self.set_vault_name = tk.StringVar(value=str(obs.get("vault_name", DEFAULT_OBSIDIAN_VAULT_NAME)))
        self.set_conv = tk.StringVar(value=str(term.get("conversation_id", "")))
        self.set_ws = tk.StringVar(value=str(term.get("workspace_dir", "")))
        self.set_prompt = tk.StringVar(value=str(term.get("startup_prompt", "")))

        chk_row = tk.Frame(card, bg=th["card"])
        chk_row.pack(fill="x", pady=(0, 2))
        tk.Checkbutton(
            chk_row,
            text="Auto-launch Terminal on startup",
            variable=self.set_autostart,
            bg=th["card"],
            fg=th["text"],
            selectcolor=th["input_bg"],
            activebackground=th["card"],
            activeforeground=th["text"],
            font=("Segoe UI", 8),
        ).pack(side="left", padx=(0, 12))
        tk.Checkbutton(
            chk_row,
            text="Run Terminal as Admin (UAC)",
            variable=self.set_admin,
            bg=th["card"],
            fg=th["text"],
            selectcolor=th["input_bg"],
            activebackground=th["card"],
            activeforeground=th["text"],
            font=("Segoe UI", 8),
        ).pack(side="left")

        tk.Checkbutton(
            card,
            text="On startup, check today's Obsidian Daily Note & ask me which workflow to run",
            variable=self.set_use_daily,
            bg=th["card"],
            fg=th["accent"],
            selectcolor=th["input_bg"],
            activebackground=th["card"],
            activeforeground=th["accent"],
            font=("Segoe UI", 8, "bold"),
        ).pack(anchor="w", pady=(0, 6))

        self._form_field(card, "Obsidian Vault Directory:", self.set_vault_dir)
        self._form_field(card, "Obsidian Vault Name:", self.set_vault_name)
        self._form_field(card, "Conversation ID (blank = new chat):", self.set_conv)
        self._form_field(card, "Workspace Directory:", self.set_ws)
        self._form_field(card, "Custom Startup Prompt (when Daily Note startup is off):", self.set_prompt)

        btns = tk.Frame(card, bg=th["card"])
        btns.pack(fill="x", pady=(10, 0))
        self._soft_button(
            btns,
            text="Save Settings",
            command=self._save_settings,
            bg=th["accent_btn"],
            padx=12,
            pady=5,
        ).pack(side="left", padx=(0, 8))
        self._soft_button(
            btns,
            text="Reset Defaults",
            command=self._reset_defaults,
            bg=th["danger_btn"],
            fg="#ffffff",
            padx=12,
            pady=5,
        ).pack(side="left")

        self.settings_status = tk.Label(
            btns,
            text="",
            bg=th["card"],
            fg=th["ok"],
            font=("Segoe UI", 8, "bold"),
        )
        self.settings_status.pack(side="right")

    def _form_field(self, parent: tk.Widget, label: str, var: tk.StringVar) -> None:
        th = self.t
        wrap = tk.Frame(parent, bg=th["card"])
        wrap.pack(fill="x", pady=2)
        tk.Label(wrap, text=label, bg=th["card"], fg=th["muted"], font=("Segoe UI", 8)).pack(anchor="w")
        tk.Entry(
            wrap,
            textvariable=var,
            bg=th["input_bg"],
            fg=th["text"],
            insertbackground=th["accent"],
            relief="flat",
            highlightthickness=1,
            highlightbackground=th["border"],
            highlightcolor=th["accent"],
            font=("Consolas", 8),
        ).pack(fill="x", ipady=2)

    def _browse_exe(self) -> None:
        chosen = filedialog.askopenfilename(
            title="Select Executable",
            filetypes=[("Executables", "*.exe;*.bat;*.cmd"), ("All files", "*.*")],
        )
        if chosen:
            self.app_path_var.set(chosen)
            if not self.app_proc_var.get().strip():
                self.app_proc_var.set(Path(chosen).name)

    def _on_select_app(self, _event: object) -> None:
        sel = self.apps_list.curselection()
        if not sel:
            return
        key = self.apps_list.get(sel[0])
        spec = self.cfg["apps"].get(key, {})
        self.app_key_var.set(key)
        self.app_label_var.set(str(spec.get("label", key)))
        self.app_path_var.set(str(spec.get("path", "")))
        self.app_proc_var.set(str(spec.get("process", "")))
        self.app_url_var.set(bool(spec.get("accepts_url", False)))

    def _save_app_entry(self) -> None:
        key = self.app_key_var.get().strip().lower().replace(" ", "_")
        path = self.app_path_var.get().strip()
        if not key or not path:
            messagebox.showwarning("Missing fields", "App key and Exe path are required.")
            return
        self.cfg["apps"][key] = {
            "label": self.app_label_var.get().strip() or key.title(),
            "path": path,
            "process": self.app_proc_var.get().strip(),
            "accepts_url": bool(self.app_url_var.get()),
        }
        save_config(self.cfg, self.config_file)
        self._append_log(datetime.now().strftime("%H:%M:%S"), "INFO", f"Saved app '{key}'")
        self._render_active_tab()

    def _delete_app_entry(self) -> None:
        key = self.app_key_var.get().strip().lower()
        if key in self.cfg["apps"] and key != "terminal":
            del self.cfg["apps"][key]
            save_config(self.cfg, self.config_file)
            self._append_log(datetime.now().strftime("%H:%M:%S"), "WARN", f"Deleted app '{key}'")
            self._render_active_tab()

    def _on_select_mode(self, _event: object) -> None:
        sel = self.modes_list.curselection()
        if not sel:
            return
        key = self.modes_list.get(sel[0])
        spec = self.cfg["modes"].get(key, {})
        self.mode_key_var.set(key)
        self.mode_label_var.set(str(spec.get("label", key)))
        self.mode_desc_var.set(str(spec.get("description", "")))
        self.mode_open_var.set(", ".join(spec.get("open", [])))
        self.mode_close_var.set(", ".join(spec.get("close", [])))
        self.mode_urls_var.set(", ".join(spec.get("urls", [])))

    def _save_mode_entry(self) -> None:
        key = self.mode_key_var.get().strip().lower().replace(" ", "_")
        if not key:
            messagebox.showwarning("Missing key", "Mode key is required.")
            return
        parse_list = lambda raw: [x.strip() for x in raw.split(",") if x.strip()]
        self.cfg["modes"][key] = {
            "label": self.mode_label_var.get().strip() or key.title(),
            "description": self.mode_desc_var.get().strip() or "Custom workflow mode",
            "open": [x.lower() for x in parse_list(self.mode_open_var.get())],
            "close": [x.lower() for x in parse_list(self.mode_close_var.get())],
            "urls": parse_list(self.mode_urls_var.get()),
        }
        save_config(self.cfg, self.config_file)
        self._append_log(datetime.now().strftime("%H:%M:%S"), "INFO", f"Saved workflow mode '{key}'")
        self._render_active_tab()

    def _delete_mode_entry(self) -> None:
        key = self.mode_key_var.get().strip().lower()
        if key in self.cfg["modes"]:
            del self.cfg["modes"][key]
            save_config(self.cfg, self.config_file)
            self._append_log(datetime.now().strftime("%H:%M:%S"), "WARN", f"Deleted mode '{key}'")
            self._render_active_tab()

    def _save_settings(self) -> None:
        self.cfg.setdefault("obsidian", {})
        self.cfg["obsidian"]["use_daily_note_for_startup"] = bool(self.set_use_daily.get())
        self.cfg["obsidian"]["vault_dir"] = self.set_vault_dir.get().strip()
        self.cfg["obsidian"]["vault_name"] = self.set_vault_name.get().strip()
        self.cfg["terminal"]["autostart"] = bool(self.set_autostart.get())
        self.cfg["terminal"]["run_as_admin"] = bool(self.set_admin.get())
        self.cfg["terminal"]["conversation_id"] = self.set_conv.get().strip()
        self.cfg["terminal"]["workspace_dir"] = self.set_ws.get().strip()
        self.cfg["terminal"]["startup_prompt"] = self.set_prompt.get().strip()
        save_config(self.cfg, self.config_file)
        self._append_log(datetime.now().strftime("%H:%M:%S"), "INFO", "Saved settings to config.json")
        if hasattr(self, "settings_status") and self.settings_status.winfo_exists():
            self.settings_status.configure(text="Saved ✓")

    def _reset_defaults(self) -> None:
        if messagebox.askyesno("Reset Defaults", "Reset all apps, workflow modes, theme, and settings to defaults?"):
            self.cfg = default_config()
            self.theme_name = self.cfg["theme"]
            save_config(self.cfg, self.config_file)
            self._build_shell()

    def _write_log_widget(self, ts: str, level: str, msg: str) -> None:
        if not hasattr(self, "log_text") or not self.log_text.winfo_exists():
            return
        self.log_text.configure(state="normal")
        self.log_text.insert("end", f"{ts}  [{level}] ", level)
        self.log_text.insert("end", f"{msg}\n")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def _append_log(self, ts: str, level: str, msg: str) -> None:
        self._log_entries.append((ts, level, msg))
        if len(self._log_entries) > 250:
            self._log_entries = self._log_entries[-250:]
        self._write_log_widget(ts, level, msg)

    def clear_log(self) -> None:
        self._log_entries.clear()
        if hasattr(self, "log_text") and self.log_text.winfo_exists():
            self.log_text.configure(state="normal")
            self.log_text.delete("1.0", "end")
            self.log_text.configure(state="disabled")

    def quick_launch(self, app_name: str) -> None:
        spec = self.cfg.get("apps", {}).get(app_name, {})
        url = None
        if spec.get("accepts_url") and hasattr(self, "url_entry") and self.url_entry.winfo_exists():
            url = self.url_entry.get().strip() or None
        try:
            msg = self._launcher_fn(app_name, url)
            self._append_log(datetime.now().strftime("%H:%M:%S"), "INFO", msg)
        except Exception as err:
            self._append_log(datetime.now().strftime("%H:%M:%S"), "ERROR", str(err))

    def quick_close(self, app_name: str) -> None:
        try:
            msg = self._closer_fn(app_name)
            self._append_log(datetime.now().strftime("%H:%M:%S"), "INFO", msg)
        except Exception as err:
            self._append_log(datetime.now().strftime("%H:%M:%S"), "ERROR", str(err))

    def trigger_mode(self, mode_name: str) -> None:
        try:
            actions = self._mode_fn(mode_name)
            self._append_log(
                datetime.now().strftime("%H:%M:%S"),
                "INFO",
                f"Mode '{mode_name}' -> {', '.join(actions)}",
            )
        except Exception as err:
            self._append_log(datetime.now().strftime("%H:%M:%S"), "ERROR", str(err))

    def toggle_pause(self) -> None:
        paused = not self.bridge.is_paused
        self.bridge.set_paused(paused)
        th = self.t
        if paused:
            self.status_badge.configure(text="● Paused", fg=th["warn"])
            if hasattr(self, "pause_btn") and self.pause_btn.winfo_exists():
                self.pause_btn.configure(text="Resume API")
        else:
            self.status_badge.configure(text="● Listening", fg=th["ok"])
            if hasattr(self, "pause_btn") and self.pause_btn.winfo_exists():
                self.pause_btn.configure(text="Pause API")

    def copy_session_info(self) -> None:
        info = f"URL: http://127.0.0.1:{self.port} | Token: {self.token}"
        self.clipboard_clear()
        self.clipboard_append(info)
        self._append_log(datetime.now().strftime("%H:%M:%S"), "INFO", "Copied API info to clipboard")

    def poll_events(self) -> None:
        if self._closed:
            return
        try:
            while True:
                ev = self.events.get_nowait()
                self._append_log(ev.timestamp, ev.level, ev.message)
        except Empty:
            pass
        self._poll_id = self.after(50, self.poll_events)

    def on_close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self.unbind_all("<MouseWheel>")
        if self._poll_id is not None:
            try:
                self.after_cancel(self._poll_id)
            except tk.TclError:
                pass
            self._poll_id = None
        self.bridge.stop()
        try:
            self.destroy()
        except tk.TclError:
            pass


def main() -> None:
    parser = argparse.ArgumentParser(description="Desktop Bridge Companion App")
    parser.add_argument(
        "--no-autostart",
        action="store_true",
        help="Do not auto-launch Admin Windows Terminal on startup",
    )
    args = parser.parse_args()

    _enable_windows_dpi_awareness()
    app = DesktopBridgeApp(autostart_terminal=False if args.no_autostart else None)
    app.mainloop()


if __name__ == "__main__":
    main()
