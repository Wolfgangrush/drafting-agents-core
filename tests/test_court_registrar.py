"""Smoke test for Court Registrar agent."""

import re
import unittest
from pathlib import Path

_SKILL_PATH = (
    Path(__file__).resolve().parent.parent / "agents" / "court_registrar" / "SKILL.md"
)


def _active_body() -> str:
    raw = _SKILL_PATH.read_text(encoding="utf-8")
    return re.sub(r"<!--.*?-->", "", raw, flags=re.DOTALL)


class TestCourtRegistrar(unittest.TestCase):
    def test_no_jurisdiction_leak(self):
        body = _active_body()
        for token in (
            "UK Supreme Court",
            "CJEU",
            "Court of Appeal",
            "OSCOLA",
            "BSB",
            "EWHC",
            "UKSC",
        ):
            self.assertNotIn(token, body)


if __name__ == "__main__":
    unittest.main()
