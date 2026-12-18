import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import obsidian

SAMPLE_TEMPLATE = """tags : [[Daily Notes]] 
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


class TestObsidianIntegration(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.vault = Path(self.tmpdir.name)
        (self.vault / "Templates").mkdir(parents=True)
        (self.vault / "Templates" / "Daily Note Template.md").write_text(
            SAMPLE_TEMPLATE, encoding="utf-8"
        )

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def test_ensure_daily_note_copies_template_verbatim(self) -> None:
        note = obsidian.ensure_daily_note(self.vault, target_date=date(2026, 11, 21))
        self.assertEqual(note, self.vault / "Documentation" / "Diary" / "2026-11-21.md")
        self.assertTrue(note.exists())
        self.assertEqual(note.read_text(encoding="utf-8"), SAMPLE_TEMPLATE)

    def test_list_add_and_toggle_daily_tasks(self) -> None:
        note = obsidian.ensure_daily_note(self.vault, target_date=date(2026, 11, 21))
        tasks = obsidian.list_daily_tasks(note)
        self.assertEqual(len(tasks), 1)
        self.assertEqual(tasks[0]["text"], "Set plans")
        self.assertFalse(tasks[0]["done"])

        # Adding a task should fill the empty "- [ ] " slot first
        obsidian.add_daily_task(note, "Finish Desktop Bridge")
        content = note.read_text(encoding="utf-8")
        self.assertIn("- [ ] Finish Desktop Bridge", content)
        self.assertNotIn("- [ ] \n", content)

        # Adding a second task inserts before ---
        obsidian.add_daily_task(note, "Review lecture slides")
        tasks = obsidian.list_daily_tasks(note)
        self.assertEqual([t["text"] for t in tasks], ["Set plans", "Finish Desktop Bridge", "Review lecture slides"])

        # Toggle first task to done
        new_state = obsidian.toggle_daily_task(note, tasks[0]["line_index"])
        self.assertTrue(new_state)
        self.assertIn("- [x] Set plans", note.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
