"""Smoke test for Drafting Assistant agent."""

import re
import unittest
from pathlib import Path

_SKILL_PATH = (
    Path(__file__).resolve().parent.parent
    / "agents"
    / "drafting_assistant"
    / "SKILL.md"
)


def _active_body() -> str:
    raw = _SKILL_PATH.read_text(encoding="utf-8")
    return re.sub(r"<!--.*?-->", "", raw, flags=re.DOTALL)


class TestDraftingAssistant(unittest.TestCase):
    def test_no_jurisdiction_leak(self):
        body = _active_body()
        for token in ("OSCOLA", "Bombay HC", "UK", "BSB", "SRA", "EWHC", "UKSC"):
            self.assertNotIn(token, body)


if __name__ == "__main__":
    unittest.main()
