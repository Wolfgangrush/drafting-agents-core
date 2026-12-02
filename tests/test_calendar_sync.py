"""Smoke test for Calendar Sync agent."""

import re
import unittest
from pathlib import Path

_SKILL_PATH = (
    Path(__file__).resolve().parent.parent / "agents" / "calendar_sync" / "SKILL.md"
)


def _active_body() -> str:
    raw = _SKILL_PATH.read_text(encoding="utf-8")
    return re.sub(r"<!--.*?-->", "", raw, flags=re.DOTALL)


class TestCalendarSync(unittest.TestCase):
    def test_no_false_calendar_privacy_claims(self):
        body = _active_body()
        self.assertNotIn("no data processor", body)
        self.assertNotIn("Google never sees your calendar data", body)
        self.assertNotIn("Microsoft never sees your calendar data", body)
        self.assertNotIn("Apple never sees your calendar data", body)
        self.assertNotIn("Never synced to third-party cloud", body)
        self.assertIn("Claude Code", body)

    def test_no_jurisdiction_leak(self):
        body = _active_body()
        for token in ("Europe/London", "BST", "OSCOLA", "BSB", "SRA", "EWHC", "UKSC"):
            self.assertNotIn(token, body)


if __name__ == "__main__":
    unittest.main()
