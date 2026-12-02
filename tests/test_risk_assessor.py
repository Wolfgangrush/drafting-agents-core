"""Smoke test for Risk Assessor agent."""

import re
import unittest
from pathlib import Path

_SKILL_PATH = (
    Path(__file__).resolve().parent.parent / "agents" / "risk_assessor" / "SKILL.md"
)


def _active_body() -> str:
    raw = _SKILL_PATH.read_text(encoding="utf-8")
    return re.sub(r"<!--.*?-->", "", raw, flags=re.DOTALL)


class TestRiskAssessor(unittest.TestCase):
    def test_matrix_covers_two_factor_combinations(self):
        body = _active_body()
        for combo in ("B-3-c", "A-3-c", "C-3-b", "C-3-a", "C-2-c", "C-1-c", "C-3-c"):
            self.assertIn(combo, body)

    def test_no_jurisdiction_leak(self):
        body = _active_body()
        for token in ("BSB", "rC", "SRA", "CCBE", "LSRA", "OSCOLA", "EWHC", "UKSC"):
            self.assertNotIn(token, body)


if __name__ == "__main__":
    unittest.main()
