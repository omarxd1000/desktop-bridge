# Desktop Bridge

Windows GUI launcher and authenticated local HTTP API (`127.0.0.1`) that lets CLI tools or AI agents open/close allowlisted desktop apps, trigger workspace modes, and read/append tasks in an Obsidian Daily Note.

## Features
- **Allowlisted app control:** Launch or close configured apps (Obsidian, Spotify, Edge, Windows Terminal, or custom apps) safely.
- **Workflow modes:** Bundle `open`, `close`, and `urls` actions into one-click or one-request modes (`study`, `dev`, `focus`, etc.).
- **Obsidian Daily Note integration:** Read and append tasks to `Documentation/Diary/YYYY-MM-DD.md` in your vault.
- **Bearer-token local HTTP API:** Writes active port and ephemeral token to `bridge_session.json` while running, with a **Pause API** toggle (`HTTP 423`) in the UI.
- **Tkinter GUI:** Themeable control panel for managing apps, modes, and server state.

## Setup
```powershell
copy config.example.json config.json
# Edit config.json with your local app paths and Obsidian vault path
python app.py
```

## Local API Endpoints
All `POST` endpoints require `Authorization: Bearer <token>` from `bridge_session.json`.

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/health` | Bridge health & pause state |
| `GET` | `/apps` | Configured allowlisted apps |
| `GET` | `/modes` | Configured workflow modes |
| `GET` | `/obsidian/daily` | Today's Obsidian Daily Note tasks |
| `POST` | `/launch` | Launch an allowlisted app (`{"app": "edge", "url": "https://..."}`) |
| `POST` | `/close` | Close an allowlisted app (`{"app": "spotify"}`) |
| `POST` | `/mode` | Run a workflow mode (`{"mode": "focus"}`) |
| `POST` | `/obsidian/task` | Append a task to today's Daily Note (`{"text": "..."}`) |

## Tests
```bash
python -m unittest discover -s tests -v
```

## Build Windows Executable (PyInstaller)
```powershell
pyinstaller DesktopBridge.spec
```
