"""Smoke test for Direct Access Detector agent."""

import re
import unittest
from pathlib import Path

_SKILL_PATH = (
    Path(__file__).resolve().parent.parent
    / "agents"
    / "direct_access_detector"
    / "SKILL.md"
)


def _active_body() -> str:
    raw = _SKILL_PATH.read_text(encoding="utf-8")
    return re.sub(r"<!--.*?-->", "", raw, flags=re.DOTALL)


class TestDirectAccessDetector(unittest.TestCase):
    def test_splits_rule_label_and_path_placeholders(self):
        body = _active_body()
        self.assertIn("{{JURISDICTION_DIRECT_ACCESS_RULES}}", body)
        self.assertIn("{{JURISDICTION_DIRECT_ACCESS_RULES_PATH}}", body)

    def test_no_jurisdiction_leak(self):
        body = _active_body()
        for token in ("BSB", "rC123", "SRA", "CCBE", "LSRA", "OSCOLA", "EWHC", "UKSC"):
            self.assertNotIn(token, body)


if __name__ == "__main__":
    unittest.main()
