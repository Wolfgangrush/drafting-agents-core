"""
pseudonymisation.py — Optional interface for the PII pseudonymisation gateway.

This module defines a Python wrapper around the separate
``pseudonymisation-gateway`` repository (github.com/Wolfgangrush/pseudonymisation-gateway).

Important data-flow notice (v0.1):
    The v0.1 Claude Code SKILL.md agents do NOT invoke this module automatically
    before cloud LLM calls. Any case documents or prompts loaded into Claude Code
    (or Gemini) are sent to the cloud AI model with real names, numbers, and
    figures. If confidentiality requires masking client identifiers, remove or
    mask them before loading documents (for example, manually via the separate
    ``pseudonymisation-gateway`` repository as an optional manual step).

Fail-closed guarantee (when invoked directly):
    Without the ``pseudonymisation_gateway`` package installed,
    ``Pseudonymiser.pseudonymise()`` fails closed by raising
    ``PseudonymisationUnavailable`` rather than passing unmasked PII through.
    Tests may opt in to passthrough via ``allow_passthrough=True``, which marks
    the returned ``PseudonymisationResult`` with ``unsafe=True``.

Usage:
    from shared.pseudonymisation import Pseudonymiser

    p = Pseudonymiser(jurisdiction="uk")
    result = p.pseudonymise("Client John Smith's NIN is AB123456C")
    # → result.pseudonymised == "Client [NAME_01]'s NIN is [UK_NIN_01]"
    restored = p.reveal(result.pseudonymised, result.map_entries)
"""

import importlib
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Optional


class PseudonymisationUnavailable(RuntimeError):
    """Raised when the pseudonymisation_gateway package is unavailable."""


@dataclass
class PseudonymisationResult:
    original: str
    pseudonymised: str
    map_entries: dict[str, str]  # {token: pseudonym} for reconstruction
    jurisdiction: str
    unsafe: bool = False
    token_map: Any = field(default=None, repr=False)


class PseudonymiserInterface(ABC):
    """Abstract interface for PII pseudonymisation. Implementations live in
    the pseudonymisation-gateway repo (separate, MIT)."""

    @abstractmethod
    def pseudonymise(self, text: str) -> PseudonymisationResult: ...

    @abstractmethod
    def reveal(self, text: str, map_entries: dict[str, str]) -> str: ...


class Pseudonymiser(PseudonymiserInterface):
    """Default pseudonymiser — delegates to pseudonymisation_gateway.

    Builds one ``PseudonymisationGateway(jurisdictions=[self.jurisdiction])``
    instance when the package is installed and fails closed with
    ``PseudonymisationUnavailable`` when it is absent (unless
    ``allow_passthrough=True`` is explicitly passed for tests).
    """

    def __init__(self, jurisdiction: str, allow_passthrough: bool = False):
        self.jurisdiction = jurisdiction
        self.allow_passthrough = allow_passthrough
        self._gateway_error: Optional[str] = None
        self._gateway = self._build_gateway(self._load_gateway())
        self._token_maps: dict[int, tuple[dict[str, str], Any]] = {}
        self._last_token_map: Any = None

    def _load_gateway(self) -> Any:
        """Attempt to load the pseudonymisation_gateway module."""
        try:
            # The gateway is a separate MIT-licensed repo.
            # It may or may not be installed alongside drafting-agents-core.
            return importlib.import_module("pseudonymisation_gateway")
        except ImportError:
            return None

    def _build_gateway(self, module: Any) -> Any:
        """Instantiate one PseudonymisationGateway for this jurisdiction."""
        if module is None:
            return None
        gateway_cls = getattr(module, "PseudonymisationGateway", None)
        if gateway_cls is not None:
            return gateway_cls(jurisdictions=[self.jurisdiction])
        if callable(getattr(module, "sanitize", None)) and callable(
            getattr(module, "desanitize", None)
        ):
            return module
        self._gateway_error = (
            "Module 'pseudonymisation_gateway' does not export "
            "'PseudonymisationGateway'."
        )
        return None

    @staticmethod
    def _unpack_sanitize_result(raw: Any) -> tuple[str, Any]:
        if hasattr(raw, "text") and hasattr(raw, "token_map"):
            return raw.text, raw.token_map
        if isinstance(raw, (tuple, list)) and len(raw) == 2:
            return raw[0], raw[1]
        raise TypeError(
            "Gateway sanitize() must return (text, TokenMap) or an object "
            "with .text and .token_map."
        )

    @staticmethod
    def _extract_map_entries(token_map: Any) -> dict[str, str]:
        if token_map is None:
            return {}
        if isinstance(token_map, dict):
            return dict(token_map)
        for attr in ("to_dict", "as_dict"):
            method = getattr(token_map, attr, None)
            if callable(method):
                data = method()
                if isinstance(data, dict):
                    return dict(data)
        for attr in ("entries", "tokens", "mapping", "token_to_original"):
            value = getattr(token_map, attr, None)
            if isinstance(value, dict):
                return dict(value)
        items = getattr(token_map, "items", None)
        if callable(items):
            try:
                return dict(items())
            except (TypeError, ValueError):
                pass
        return {}

    def _remember_token_map(
        self, map_entries: dict[str, str], token_map: Any
    ) -> None:
        self._last_token_map = token_map
        if len(self._token_maps) >= 1024:
            self._token_maps.pop(next(iter(self._token_maps)))
        self._token_maps[id(map_entries)] = (map_entries, token_map)

    def _resolve_token_map(self, map_entries: Any) -> Any:
        if map_entries is None:
            return self._last_token_map
        if type(map_entries) is not dict:
            return map_entries
        entry = self._token_maps.get(id(map_entries))
        if entry is not None and entry[0] is map_entries:
            return entry[1]
        if map_entries:
            for saved_entries, saved_token_map in self._token_maps.values():
                if saved_entries == map_entries:
                    return saved_token_map
        return map_entries

    def _unavailable_error(self) -> PseudonymisationUnavailable:
        reason = (
            self._gateway_error
            or "The 'pseudonymisation_gateway' package is not installed."
        )
        return PseudonymisationUnavailable(
            f"Pseudonymisation unavailable (failing closed): {reason} "
            "Install 'pseudonymisation-gateway' or pass allow_passthrough=True "
            "for tests only."
        )

    def pseudonymise(
        self, text: str, allow_passthrough: bool = False
    ) -> PseudonymisationResult:
        if self._gateway is None:
            if allow_passthrough or self.allow_passthrough:
                return PseudonymisationResult(
                    original=text,
                    pseudonymised=text,
                    map_entries={},
                    jurisdiction=self.jurisdiction,
                    unsafe=True,
                )
            raise self._unavailable_error()

        raw = self._gateway.sanitize(text)
        sanitised_text, token_map = self._unpack_sanitize_result(raw)
        map_entries = self._extract_map_entries(token_map)
        self._remember_token_map(map_entries, token_map)
        return PseudonymisationResult(
            original=text,
            pseudonymised=sanitised_text,
            map_entries=map_entries,
            jurisdiction=self.jurisdiction,
            unsafe=False,
            token_map=token_map,
        )

    def reveal(
        self,
        text: str,
        map_entries: Any = None,
        allow_passthrough: bool = False,
    ) -> str:
        if self._gateway is None:
            if allow_passthrough or self.allow_passthrough:
                return text
            raise self._unavailable_error()

        token_map = self._resolve_token_map(map_entries)
        return self._gateway.desanitize(text, token_map)
