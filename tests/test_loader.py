"""Unit tests for jurisdiction_loader package and loader.py."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

_SRC_ROOT = str(Path(__file__).resolve().parent.parent)
if _SRC_ROOT not in sys.path:
    sys.path.insert(0, _SRC_ROOT)

from jurisdiction_loader import install_skills, load_config, resolve_placeholders  # noqa: E402
from jurisdiction_loader.loader import _parse_toml  # noqa: E402


class TestJurisdictionLoader(unittest.TestCase):
    def test_parse_toml_handles_inline_comments_and_types(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "config.toml"
            cfg.write_text(
                '[jurisdiction]\n'
                'country = "UK" # inline comment\n'
                'regulator = "England & Wales (SRA / BSB)"\n'
                'flags = ["a", "b"]\n'
                "\n"
                "[audit]\n"
                "retention_days = 90 # days\n"
                "enabled = true\n",
                encoding="utf-8",
            )
            parsed = _parse_toml(str(cfg))
            self.assertEqual(parsed["jurisdiction"]["country"], "UK")
            self.assertEqual(
                parsed["jurisdiction"]["regulator"], "England & Wales (SRA / BSB)"
            )
            self.assertEqual(parsed["jurisdiction"]["flags"], ["a", "b"])
            self.assertEqual(parsed["audit"]["retention_days"], 90)
            self.assertIs(parsed["audit"]["enabled"], True)

    def test_load_config_reads_home_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            cfg_dir = home / ".ailawfirm_uk"
            cfg_dir.mkdir()
            (cfg_dir / "config.toml").write_text(
                '[jurisdiction]\ncountry = "UK"\nregulator = "SRA / BSB"\n',
                encoding="utf-8",
            )
            with mock.patch.object(Path, "home", return_value=home):
                loaded = load_config("uk")
                self.assertEqual(loaded["jurisdiction"]["regulator"], "SRA / BSB")
                with self.assertRaises(FileNotFoundError):
                    load_config("missing")

    def test_resolve_placeholders_uses_regulator_not_country(self):
        config = {
            "jurisdiction": {
                "country": "UK",
                "regulator": "England & Wales (SRA / BSB)",
                "citation_rule": "Conduct Rule 9.1",
                "direct_access_rules": "Public Access scheme",
                "direct_access_rules_path": "../uk/_direct_access.md",
            },
            "paths": {},
        }
        template = (
            "Regulator: {{JURISDICTION_REGULATOR}}\n"
            "Country: {{COUNTRY_LOWER}}\n"
            "Citation rule: {{JURISDICTION_CITATION_RULE}}\n"
            "DA label: {{JURISDICTION_DIRECT_ACCESS_RULES}}\n"
            "DA path: {{JURISDICTION_DIRECT_ACCESS_RULES_PATH}}\n"
        )
        resolved = resolve_placeholders(template, config)
        self.assertIn("Regulator: England & Wales (SRA / BSB)", resolved)
        self.assertIn("Country: uk", resolved)
        self.assertIn("Citation rule: Conduct Rule 9.1", resolved)
        self.assertIn("DA label: Public Access scheme", resolved)
        self.assertIn("DA path: ../uk/_direct_access.md", resolved)

    def test_resolve_placeholders_fails_on_missing_required_value(self):
        config = {"jurisdiction": {"country": "UK"}, "paths": {}}
        with self.assertRaises(ValueError):
            resolve_placeholders("Regulator: {{JURISDICTION_REGULATOR}}", config)

        non_strict = resolve_placeholders(
            "Regulator: {{JURISDICTION_REGULATOR}}", config, strict=False
        )
        self.assertEqual(non_strict, "Regulator: {{JURISDICTION_REGULATOR}}")

    def test_install_skills_resolves_all_canonical_agents(self):
        config = {
            "jurisdiction": {
                "country": "Testland",
                "regulator": "Test Bar Council",
                "citation_format": "TestCite 1st ed.",
                "citation_rule": "Rule 1.1",
                "court_hierarchy": "./courts.json",
                "bar_rules": "./bar_rules.json",
                "timezone": "UTC",
                "ai_caselaw": "./ai_caselaw.md",
                "risk_rubric": "./risk.yaml",
                "transparency_rule": "Rule 2.2",
                "direct_access_rules": "Direct Access Rule 3",
                "direct_access_rules_path": "./direct_access.md",
            },
            "paths": {
                "statute_corpus": "./statutes/",
                "drafting_corpus": "./drafts/",
            },
        }
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / ".claude" / "skills"
            written = install_skills("testland", out_dir, config=config)
            self.assertEqual(len(written), 11)
            for path in written:
                text = path.read_text(encoding="utf-8")
                self.assertNotIn("{{JURISDICTION_", text)
                self.assertNotIn("{{COUNTRY_LOWER}}", text)


if __name__ == "__main__":
    unittest.main()
