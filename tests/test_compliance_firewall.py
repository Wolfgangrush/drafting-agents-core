"""Unit tests for shared.compliance_firewall."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

_SRC_ROOT = str(Path(__file__).resolve().parent.parent)
if _SRC_ROOT not in sys.path:
    sys.path.insert(0, _SRC_ROOT)

from shared.compliance_firewall import ComplianceFirewall, RiskLevel  # noqa: E402


class TestComplianceFirewall(unittest.TestCase):
    def test_missing_config_raises_file_not_found(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileNotFoundError):
                ComplianceFirewall(str(Path(tmp) / "nonexistent.toml"))

    def test_missing_bar_rules_config_raises_value_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "config.toml"
            cfg.write_text('[jurisdiction]\ncountry = "UK"\n', encoding="utf-8")
            with self.assertRaises(ValueError):
                ComplianceFirewall(str(cfg))

    def test_loads_json_bar_rules_and_flags_violations_sorted_by_risk(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rules_path = root / "bar_rules.json"
            rules_path.write_text(
                json.dumps(
                    [
                        {
                            "name": "advertising_superlative",
                            "risk": "MEDIUM",
                            "patterns": ["best", "leading"],
                            "finding_template": "Superlative '{match}' may breach advertising rules",
                            "recommendation": "Remove unverified superlatives.",
                        },
                        {
                            "name": "free_solicitation",
                            "risk": "HIGH",
                            "patterns": ["free consultation"],
                            "finding_template": "Improper solicitation phrase '{match}'",
                            "recommendation": "Clarify fee terms neutrally.",
                        },
                    ]
                ),
                encoding="utf-8",
            )
            cfg = root / "config.toml"
            cfg.write_text(
                '[jurisdiction]\nbar_rules = "bar_rules.json"\n',
                encoding="utf-8",
            )

            fw = ComplianceFirewall(str(cfg))
            findings = fw.check("Best advocate in London — free consultation!")
            self.assertEqual(len(findings), 2)
            self.assertEqual(findings[0].risk, RiskLevel.HIGH)
            self.assertEqual(findings[0].rule, "free_solicitation")
            self.assertEqual(findings[1].risk, RiskLevel.MEDIUM)
            self.assertEqual(findings[1].rule, "advertising_superlative")

            # Word-boundary matching should not flag 'best' inside 'asbestos'
            clean = fw.check("Advisory note on asbestos litigation.")
            self.assertEqual(clean, [])

    def test_loads_markdown_bar_rules(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rules_md = root / "bar_rules.md"
            rules_md.write_text(
                "# Bar Rules\n\n"
                "## Guaranteed Outcome\n"
                "- Risk: HIGH\n"
                '- Patterns: "guaranteed win", "100% success"\n'
                "- Finding: Prohibited outcome guarantee '{match}'\n"
                "- Recommendation: Remove outcome guarantees.\n",
                encoding="utf-8",
            )
            cfg = root / "config.toml"
            cfg.write_text(
                '[jurisdiction]\nbar_rules = "bar_rules.md"\n',
                encoding="utf-8",
            )
            fw = ComplianceFirewall(str(cfg))
            findings = fw.check("We offer a guaranteed win in court.")
            self.assertEqual(len(findings), 1)
            self.assertEqual(findings[0].risk, RiskLevel.HIGH)
            self.assertIn("guaranteed win", findings[0].finding)


if __name__ == "__main__":
    unittest.main()
