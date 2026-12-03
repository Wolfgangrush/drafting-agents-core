"""Unit tests for agents.transparency_gate.declaration_emitter."""

import hashlib
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

_SRC_ROOT = str(Path(__file__).resolve().parent.parent)
if _SRC_ROOT not in sys.path:
    sys.path.insert(0, _SRC_ROOT)

from agents.transparency_gate.declaration_emitter import (  # noqa: E402
    _parse_yaml_min,
    emit_declaration,
)


def _setup_firm(firm_root: Path, yaml_text: str, template_text: str) -> None:
    decl_dir = firm_root / "_declarations"
    decl_dir.mkdir(parents=True, exist_ok=True)
    (decl_dir / "TEST-REG-1.config.yaml").write_text(yaml_text, encoding="utf-8")
    (decl_dir / "TEST-REG-1.template.md").write_text(template_text, encoding="utf-8")


class TestDeclarationEmitter(unittest.TestCase):
    def test_parse_yaml_min_fallback_parses_nested_sections(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "test.config.yaml"
            cfg.write_text(
                "country: uk\n"
                "version: 0.2 # inline comment\n"
                "conformance:\n"
                "  wrcs_ailf_minimum_level: 2\n"
                "  tags:\n"
                "    - disclosure\n"
                "    - audit\n",
                encoding="utf-8",
            )
            with mock.patch.dict(sys.modules, {"yaml": None}):
                parsed = _parse_yaml_min(cfg)
            self.assertEqual(parsed["country"], "uk")
            self.assertEqual(parsed["conformance"]["wrcs_ailf_minimum_level"], 2)
            self.assertEqual(parsed["conformance"]["tags"], ["disclosure", "audit"])

    def test_missing_country_raises_value_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            firm = root / "firm"
            _setup_firm(firm, "version: 0.1\n", "# Declaration\n")
            with mock.patch.object(Path, "home", return_value=root):
                with self.assertRaises(ValueError):
                    emit_declaration(
                        jurisdiction_code="TEST-REG-1",
                        firm_path=firm,
                        matter_metadata={},
                        output_dir=root / "out",
                    )

    def test_emit_declaration_python_docx_fallback_and_consistent_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            firm = root / "firm"
            out = root / "out"
            _setup_firm(
                firm,
                "country: uk\n"
                "template_version: UK-TEST v0.2\n"
                "conformance:\n"
                "  wrcs_ailf_minimum_level: 2\n",
                "# AI Declaration\n"
                "Court: {{COURT_NAME}}\n"
                "Manifest Digest: {{CONFORMANCE_MANIFEST_SHA256}}\n",
            )

            class FakeDocument:
                def __init__(self):
                    self.items = []

                def add_heading(self, text, level=1):
                    self.items.append(("heading", level, text))

                def add_paragraph(self, text, style=None):
                    self.items.append(("para", style, text))

                def save(self, path):
                    Path(path).write_bytes(b"FAKE-DOCX:" + repr(self.items).encode("utf-8"))

            fake_docx = types.ModuleType("docx")
            fake_docx.Document = FakeDocument

            with (
                mock.patch.object(Path, "home", return_value=root),
                mock.patch("shutil.which", return_value=None),
                mock.patch.dict(sys.modules, {"docx": fake_docx}),
            ):
                artifact = emit_declaration(
                    jurisdiction_code="TEST-REG-1",
                    firm_path=firm,
                    matter_metadata={"COURT_NAME": "High Court"},
                    output_dir=out,
                )

            self.assertEqual(artifact.template_version, "UK-TEST v0.2")
            self.assertEqual(artifact.wrcs_ailf_level, 2)
            self.assertNotIn("CONFORMANCE_MANIFEST_SHA256", artifact.unresolved_placeholders)
            self.assertIsNotNone(artifact.declaration_docx_path)
            self.assertTrue(artifact.declaration_docx_path.exists())

            manifest = json.loads(
                artifact.conformance_manifest_path.read_text(encoding="utf-8")
            )
            actual_sha = hashlib.sha256(
                artifact.declaration_docx_path.read_bytes()
            ).hexdigest()
            self.assertEqual(manifest["declaration_artifact"]["sha256"], actual_sha)
            self.assertEqual(
                manifest["unresolved_placeholders"], artifact.unresolved_placeholders
            )
            self.assertNotIn(
                "CONFORMANCE_MANIFEST_SHA256", manifest["unresolved_placeholders"]
            )
            self.assertTrue(artifact.audit_log_path.exists())

    def test_emit_declaration_expanduser_and_no_docx_renderer(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            firm = home / "firm"
            _setup_firm(firm, "country: sg\n", "# Declaration\n")

            with (
                mock.patch.object(Path, "home", return_value=home),
                mock.patch.dict(os.environ, {"HOME": str(home)}),
                mock.patch("shutil.which", return_value=None),
                mock.patch.dict(sys.modules, {"docx": None}),
            ):
                artifact = emit_declaration(
                    jurisdiction_code="TEST-REG-1",
                    firm_path=Path("~/firm"),
                    matter_metadata={},
                    output_dir=Path("~/out"),
                )

            self.assertIsNone(artifact.declaration_docx_path)
            self.assertEqual(artifact.template_version, "TEST-REG-1 v0.1")
            manifest = json.loads(
                artifact.conformance_manifest_path.read_text(encoding="utf-8")
            )
            self.assertFalse(manifest["declaration_artifact"]["rendered"])
            self.assertIsNone(manifest["declaration_artifact"]["path"])
            self.assertEqual(manifest["declaration_artifact"]["sha256"], "")


if __name__ == "__main__":
    unittest.main()
