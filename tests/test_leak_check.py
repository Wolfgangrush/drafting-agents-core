"""Unit tests for shared.leak_check."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

_SRC_ROOT = str(Path(__file__).resolve().parent.parent)
if _SRC_ROOT not in sys.path:
    sys.path.insert(0, _SRC_ROOT)

from shared.leak_check import LeakCheck, LeakError  # noqa: E402


class TestLeakCheck(unittest.TestCase):
    def test_no_false_positives_on_common_legal_acronyms(self):
        lc = LeakCheck()
        legal_text = (
            "The SEC opened a market investigation; FTC and IRS reviewed the FDA filing "
            "before NHS submitted the bundle."
        )
        self.assertEqual(lc.scan(legal_text), [])
        lc.assert_clean(legal_text)

    def test_detects_expanded_claude_projects_path(self):
        fake_home = Path("/tmp/test-home-user")
        with mock.patch.object(Path, "home", return_value=fake_home):
            lc = LeakCheck()
            expanded_path = str(fake_home / ".claude" / "projects" / "matter1")
            hits = lc.scan(f"Log written to {expanded_path}")
            self.assertTrue(any(label.startswith("CLAUDE_PROJECTS") for label, _ in hits))
            tilde_hits = lc.scan("Check ~/.claude/projects/session.jsonl")
            self.assertTrue(any(label == "CLAUDE_PROJECTS" for label, _ in tilde_hits))

    def test_loads_custom_patterns_from_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "config.toml"
            cfg.write_text(
                '[leak_check]\n'
                'forbidden_terms = ["ProjectAtlas"]\n'
                'extra_patterns = [["INTERNAL_ID", "\\\\bFIRM-SECRET-\\\\d+\\\\b"]]\n',
                encoding="utf-8",
            )
            lc = LeakCheck(config_path=str(cfg))
            self.assertTrue(lc.scan("Confidential ProjectAtlas memo"))
            self.assertTrue(lc.scan("Ref FIRM-SECRET-42"))
            with self.assertRaises(LeakError):
                LeakCheck.assert_clean("Ref FIRM-SECRET-42", config_path=str(cfg))


if __name__ == "__main__":
    unittest.main()
