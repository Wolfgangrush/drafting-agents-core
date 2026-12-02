"""Smoke test for Audit Clerk agent."""

import re
import unittest
from pathlib import Path

_SKILL_PATH = (
    Path(__file__).resolve().parent.parent / "agents" / "audit_clerk" / "SKILL.md"
)


def _active_body() -> str:
    raw = _SKILL_PATH.read_text(encoding="utf-8")
    return re.sub(r"<!--.*?-->", "", raw, flags=re.DOTALL)


class TestAuditClerk(unittest.TestCase):
    def test_storage_and_cloud_disclosure_accurate(self):
        body = _active_body()
        self.assertIn("JSONL", body)
        self.assertIn("SQLite", body)
        self.assertNotIn("Never synced to cloud", body)
        self.assertIn("Claude Code", body)

    def test_no_jurisdiction_leak(self):
        body = _active_body()
        for token in ("UK", "EU", "BSB", "SRA", "OSCOLA", "EWHC", "UKSC"):
            self.assertNotIn(token, body)


if __name__ == "__main__":
    unittest.main()
