"""Smoke test for Receptionist (brain) agent."""

import re
import unittest
from pathlib import Path

_SKILL_PATH = (
    Path(__file__).resolve().parent.parent / "agents" / "receptionist" / "SKILL.md"
)


def _active_body() -> str:
    raw = _SKILL_PATH.read_text(encoding="utf-8")
    return re.sub(r"<!--.*?-->", "", raw, flags=re.DOTALL)


class TestReceptionist(unittest.TestCase):
    def test_frontmatter_present(self):
        raw = _SKILL_PATH.read_text(encoding="utf-8")
        self.assertTrue(raw.startswith("---\n"))
        self.assertIn("name: receptionist", raw)

    def test_intent_classification_exists(self):
        """The Receptionist SKILL.md defines intent categories."""
        body = _active_body()
        self.assertIn("## Intent Classification", body)
        expected_categories = [
            "matter_management",
            "citation",
            "court_info",
            "drafting",
            "compliance",
            "risk_assessment",
            "audit",
            "calendar",
            "direct_access",
            "general",
        ]
        for category in expected_categories:
            self.assertIn(f"**{category}**", body)

    def test_routing_map_complete(self):
        """Every intent category maps to a known specialist."""
        body = _active_body()
        expected_routes = [
            "matter_management → Matter Manager",
            "citation → Citation Clerk",
            "court_info → Court Registrar",
            "drafting → Drafting Assistant",
            "compliance → Compliance Officer",
            "risk_assessment → Risk Assessor",
            "audit → Audit Clerk",
            "calendar → Calendar Sync",
            "direct_access → Direct Access Detector",
            "general →",
        ]
        for route in expected_routes:
            self.assertIn(route, body)

    def test_no_jurisdiction_leak(self):
        """No raw jurisdiction tokens in the canonical body."""
        body = _active_body()
        for token in (
            "OSCOLA",
            "BSB",
            "SRA",
            "CCBE",
            "LSRA",
            "UK Supreme Court",
            "Europe/London",
            "rC9.1",
            "rC19",
            "rC123",
        ):
            self.assertNotIn(token, body)


if __name__ == "__main__":
    unittest.main()
