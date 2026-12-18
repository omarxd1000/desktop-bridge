from __future__ import annotations

import os
import re
from datetime import date
from pathlib import Path
from typing import Any
from urllib.parse import quote

DEFAULT_VAULT_DIR = Path.home() / "Documents" / "Obsidian"
DEFAULT_VAULT_NAME = "notes"

FALLBACK_DAILY_TEMPLATE = """tags : [[Daily Notes]] 
# Tasks (ان شاء الله)
- [ ] Set plans
- [ ] 

---
# Memory bank
### What I ate today :
- 
----
# Things worth saying
"""

_TASK_RE = re.compile(r"^(\s*-\s*\[)([ xX])(\]\s*)(.*)$")


def daily_note_path(vault_dir: Path, target_date: date | None = None) -> Path:
    day = target_date or date.today()
    return vault_dir / "Documentation" / "Diary" / f"{day.isoformat()}.md"


def ensure_daily_note(vault_dir: Path, target_date: date | None = None) -> Path:
    note = daily_note_path(vault_dir, target_date)
    if note.exists():
        return note

    note.parent.mkdir(parents=True, exist_ok=True)
    template = vault_dir / "Templates" / "Daily Note Template.md"
    if template.exists():
        content = template.read_text(encoding="utf-8")
    else:
        content = FALLBACK_DAILY_TEMPLATE
    _atomic_write(note, content)
    return note


def _atomic_write(path: Path, text: str) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def _tasks_section_bounds(lines: list[str]) -> tuple[int, int]:
    start = -1
    for i, line in enumerate(lines):
        if line.strip().lower().startswith("# tasks"):
            start = i + 1
            break
    if start == -1:
        return 0, len(lines)

    for j in range(start, len(lines)):
        stripped = lines[j].strip()
        if stripped.startswith("---") or (stripped.startswith("#") and j > start):
            return start, j
    return start, len(lines)


def list_daily_tasks(note_path: Path) -> list[dict[str, Any]]:
    if not note_path.exists():
        return []
    lines = note_path.read_text(encoding="utf-8").splitlines()
    start, end = _tasks_section_bounds(lines)
    tasks: list[dict[str, Any]] = []
    for idx in range(start, end):
        match = _TASK_RE.match(lines[idx])
        if not match:
            continue
        text = match.group(4).strip()
        if not text:
            continue
        tasks.append(
            {
                "line_index": idx,
                "done": match.group(2).lower() == "x",
                "text": text,
            }
        )
    return tasks


def add_daily_task(note_path: Path, task_text: str) -> None:
    cleaned = task_text.strip()
    if not cleaned:
        raise ValueError("Task text cannot be empty")
    text = note_path.read_text(encoding="utf-8")
    lines = text.splitlines()
    start, end = _tasks_section_bounds(lines)

    for idx in range(start, end):
        match = _TASK_RE.match(lines[idx])
        if match and not match.group(4).strip():
            lines[idx] = f"- [ ] {cleaned}"
            _atomic_write(note_path, "\n".join(lines) + ("\n" if text.endswith("\n") else ""))
            return

    insert_at = end
    while insert_at > start and not lines[insert_at - 1].strip():
        insert_at -= 1
    lines.insert(insert_at, f"- [ ] {cleaned}")
    _atomic_write(note_path, "\n".join(lines) + ("\n" if text.endswith("\n") else ""))


def toggle_daily_task(note_path: Path, line_index: int) -> bool:
    text = note_path.read_text(encoding="utf-8")
    lines = text.splitlines()
    if line_index < 0 or line_index >= len(lines):
        raise IndexError(f"Line index out of range: {line_index}")
    match = _TASK_RE.match(lines[line_index])
    if not match:
        raise ValueError(f"Line {line_index} is not a task item")
    new_done = match.group(2).lower() != "x"
    mark = "x" if new_done else " "
    lines[line_index] = f"{match.group(1)}{mark}{match.group(3)}{match.group(4)}"
    _atomic_write(note_path, "\n".join(lines) + ("\n" if text.endswith("\n") else ""))
    return new_done


def build_obsidian_uri(vault_name: str, relative_file: str) -> str:
    clean_file = relative_file.replace("\\", "/").removesuffix(".md")
    return f"obsidian://open?vault={quote(vault_name)}&file={quote(clean_file)}"
