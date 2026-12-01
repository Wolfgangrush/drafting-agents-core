"""Tests for shared.pseudonymisation fail-closed and gateway integration."""

import sys
import types
import unittest
from pathlib import Path
from unittest import mock

_SRC_ROOT = str(Path(__file__).resolve().parent.parent)
if _SRC_ROOT not in sys.path:
    sys.path.insert(0, _SRC_ROOT)

import shared.pseudonymisation as pseudonymisation  # noqa: E402
from shared.pseudonymisation import PseudonymisationResult, Pseudonymiser  # noqa: E402


class _FakeTokenMap:
    def __init__(self, entries: dict[str, str]):
        self.entries = dict(entries)


class _OpaqueTokenMap:
    def __init__(self, data: dict[str, str]):
        self._data = dict(data)


class _SanitizeOutput:
    def __init__(self, text: str, token_map: object):
        self.text = text
        self.token_map = token_map


def _make_fake_gateway_module(object_return: bool = False):
    init_calls: list[dict] = []

    class FakeResidueReport:
        clean = True

    class FakeGateway:
        def __init__(
            self,
            jurisdictions=(),
            include_shared=True,
            *,
            parties_file=None,
            audit_log_path=None,
        ):
            init_calls.append(
                {
                    "jurisdictions": list(jurisdictions),
                    "include_shared": include_shared,
                    "parties_file": parties_file,
                    "audit_log_path": audit_log_path,
                }
            )

        def sanitize(self, text: str):
            replacements = {
                "John Smith": "[NAME_01]",
                "AB123456C": "[UK_NIN_01]",
            }
            masked = text
            reverse: dict[str, str] = {}
            for original, token in replacements.items():
                if original in masked:
                    masked = masked.replace(original, token)
                    reverse[token] = original
            if object_return:
                return _SanitizeOutput(masked, _OpaqueTokenMap(reverse))
            return masked, _FakeTokenMap(reverse)

        def desanitize(self, text: str, token_map) -> str:
            if isinstance(token_map, _FakeTokenMap):
                mapping = token_map.entries
            elif isinstance(token_map, _OpaqueTokenMap):
                mapping = token_map._data
            else:
                raise TypeError(f"Expected TokenMap instance, got {type(token_map)}")
            restored = text
            for token, original in mapping.items():
                restored = restored.replace(token, original)
            return restored

        def is_safe_for_cloud(self, text: str):
            return ("[NAME_01]" in text or "John Smith" not in text, [])

        def scan_residue(self, text: str):
            return FakeResidueReport()

    mod = types.ModuleType("pseudonymisation_gateway")
    mod.PseudonymisationGateway = FakeGateway
    mod.TokenMap = _OpaqueTokenMap if object_return else _FakeTokenMap
    mod.ResidueReport = FakeResidueReport
    return mod, init_calls


class TestPseudonymiser(unittest.TestCase):
    def test_missing_gateway_fails_closed(self):
        exc_cls = getattr(pseudonymisation, "PseudonymisationUnavailable", None)
        self.assertIsNotNone(exc_cls, "PseudonymisationUnavailable must be defined")

        with mock.patch.dict(sys.modules, {"pseudonymisation_gateway": None}):
            p = Pseudonymiser(jurisdiction="uk")
            with self.assertRaises(exc_cls):
                p.pseudonymise("Client John Smith's PAN is ABCDE1234F")
            with self.assertRaises(exc_cls):
                p.reveal("Client [NAME_01]", {})

    def test_allow_passthrough_opt_in_marks_result_unsafe(self):
        with mock.patch.dict(sys.modules, {"pseudonymisation_gateway": None}):
            p = Pseudonymiser(jurisdiction="in")
            result = p.pseudonymise(
                "Client Aadhaar 1234-5678-9012", allow_passthrough=True
            )
            self.assertIsInstance(result, PseudonymisationResult)
            self.assertEqual(result.original, "Client Aadhaar 1234-5678-9012")
            self.assertEqual(result.pseudonymised, "Client Aadhaar 1234-5678-9012")
            self.assertEqual(result.map_entries, {})
            self.assertEqual(result.jurisdiction, "in")
            self.assertTrue(getattr(result, "unsafe", False))

            p_init = Pseudonymiser(jurisdiction="in", allow_passthrough=True)
            res_init = p_init.pseudonymise("Sensitive text")
            self.assertTrue(getattr(res_init, "unsafe", False))
            self.assertEqual(
                p_init.reveal(res_init.pseudonymised, res_init.map_entries),
                "Sensitive text",
            )

    def test_gateway_tuple_sanitize_and_reveal(self):
        fake_mod, init_calls = _make_fake_gateway_module(object_return=False)
        with mock.patch.dict(sys.modules, {"pseudonymisation_gateway": fake_mod}):
            p = Pseudonymiser(jurisdiction="uk")
            self.assertEqual(len(init_calls), 1)
            self.assertEqual(init_calls[0]["jurisdictions"], ["uk"])

            text = "Client John Smith's NIN is AB123456C"
            result = p.pseudonymise(text)
            self.assertEqual(result.original, text)
            self.assertNotIn("John Smith", result.pseudonymised)
            self.assertNotIn("AB123456C", result.pseudonymised)
            self.assertEqual(
                result.pseudonymised, "Client [NAME_01]'s NIN is [UK_NIN_01]"
            )
            self.assertEqual(
                result.map_entries,
                {"[NAME_01]": "John Smith", "[UK_NIN_01]": "AB123456C"},
            )
            self.assertEqual(result.jurisdiction, "uk")
            self.assertFalse(getattr(result, "unsafe", False))

            restored = p.reveal(result.pseudonymised, result.map_entries)
            self.assertEqual(restored, text)
            self.assertEqual(len(init_calls), 1)

    def test_gateway_object_sanitize_and_opaque_token_map_reveal(self):
        fake_mod, init_calls = _make_fake_gateway_module(object_return=True)
        with mock.patch.dict(sys.modules, {"pseudonymisation_gateway": fake_mod}):
            p = Pseudonymiser(jurisdiction="uk")
            self.assertEqual(len(init_calls), 1)
            self.assertEqual(init_calls[0]["jurisdictions"], ["uk"])

            text = "Client John Smith's NIN is AB123456C"
            result = p.pseudonymise(text)
            self.assertEqual(
                result.pseudonymised, "Client [NAME_01]'s NIN is [UK_NIN_01]"
            )
            self.assertFalse(getattr(result, "unsafe", False))

            restored = p.reveal(result.pseudonymised, result.map_entries)
            self.assertEqual(restored, text)


if __name__ == "__main__":
    unittest.main()
