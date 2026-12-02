"""Smoke test for Compliance Officer agent."""

import re
import unittest
from pathlib import Path

_SKILL_PATH = (
    Path(__file__).resolve().parent.parent
    / "agents"
    / "compliance_officer"
    / "SKILL.md"
)


def _active_body() -> str:
    raw = _SKILL_PATH.read_text(encoding="utf-8")
    return re.sub(r"<!--.*?-->", "", raw, flags=re.DOTALL)


class TestComplianceOfficer(unittest.TestCase):
    def test_no_jurisdiction_leak(self):
        body = _active_body()
        for token in ("BSB", "SRA", "CCBE", "LSRA", "OSCOLA", "EWHC", "UKSC"):
            self.assertNotIn(token, body)


if __name__ == "__main__":
    unittest.main()
