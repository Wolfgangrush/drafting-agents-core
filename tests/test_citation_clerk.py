"""Smoke test for Citation Clerk agent."""

import re
import unittest
from pathlib import Path

_SKILL_PATH = (
    Path(__file__).resolve().parent.parent / "agents" / "citation_clerk" / "SKILL.md"
)


def _active_body() -> str:
    raw = _SKILL_PATH.read_text(encoding="utf-8")
    return re.sub(r"<!--.*?-->", "", raw, flags=re.DOTALL)


class TestCitationClerk(unittest.TestCase):
    def test_uses_citation_rule_placeholder(self):
        body = _active_body()
        self.assertIn("{{JURISDICTION_CITATION_RULE}}", body)

    def test_no_jurisdiction_leak(self):
        body = _active_body()
        for token in (
            "OSCOLA",
            "EWHC",
            "UKSC",
            "rC9.1",
            "BSB",
            "SRA",
            "AGLC",
            "Bluebook",
            "ECLI",
        ):
            self.assertNotIn(token, body)


if __name__ == "__main__":
    unittest.main()
