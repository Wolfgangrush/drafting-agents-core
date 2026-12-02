"""Smoke test for Matter Manager agent."""

import re
import unittest
from pathlib import Path

_SKILL_PATH = (
    Path(__file__).resolve().parent.parent / "agents" / "matter_manager" / "SKILL.md"
)


def _active_body() -> str:
    raw = _SKILL_PATH.read_text(encoding="utf-8")
    return re.sub(r"<!--.*?-->", "", raw, flags=re.DOTALL)


class TestMatterManager(unittest.TestCase):
    def test_matter_schema_defined(self):
        """Matter schema is defined in the SKILL.md."""
        body = _active_body()
        self.assertIn("## Matter Schema", body)
        for field in (
            "matter_id:",
            "title:",
            "parties:",
            "prayers:",
            "hearings:",
            "orders:",
            "draft_state:",
            "created:",
            "modified:",
        ):
            self.assertIn(field, body)

    def test_no_false_privacy_claims(self):
        body = _active_body()
        self.assertNotIn("Never synced to third-party cloud", body)
        self.assertIn("Claude Code", body)

    def test_no_jurisdiction_leak(self):
        body = _active_body()
        for token in (
            "OSCOLA",
            "BSB",
            "SRA",
            "CCBE",
            "LSRA",
            "UK Supreme Court",
            "Europe/London",
        ):
            self.assertNotIn(token, body)


if __name__ == "__main__":
    unittest.main()
