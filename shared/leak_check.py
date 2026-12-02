"""
leak_check.py — Cross-layer leak detection and boundary enforcement.

Checks output for internal paths, personal identifiers, and custom firm-configured
sensitive tokens that should never leave the local environment.

Usage:
    from shared.leak_check import LeakCheck, LeakError

    lc = LeakCheck()
    hits = lc.scan("some text containing ~/.claude/projects/...")
    if hits:
        raise LeakError(f"Leak detected: {hits}")
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Optional

try:
    import tomllib
except ImportError:  # Python < 3.11
    import tomli as tomllib  # type: ignore[import-not-found,no-redef]


class LeakError(Exception):
    pass


class LeakCheck:
    """Cross-layer boundary enforcement. Prevents internal data from leaking into outputs."""

    DEFAULT_PATTERNS: list[tuple[str, str]] = [
        ("LOCAL_STORE_PATH", r"(?:~/?|/(?:Users|home)/[^/\s]+/)(\.localstore|Desktop/localstore)"),
        ("CLAUDE_PROJECTS", r"(?:~|/(?:Users|home)/[^/\s]+)/\.claude/projects"),
        ("PERSONAL_EMAIL", r"(?i)@gmail\.com"),
    ]
    # Retained for backwards compatibility with callers referencing FORBIDDEN_PATTERNS
    FORBIDDEN_PATTERNS: list[tuple[str, str]] = DEFAULT_PATTERNS

    def __init__(
        self,
        config_path: Optional[str] = None,
        extra_patterns: Optional[list[tuple[str, str]]] = None,
    ):
        self.patterns: list[tuple[str, str]] = list(self.DEFAULT_PATTERNS)
        expanded_claude_projects = re.escape(
            str(Path.home() / ".claude" / "projects")
        )
        self.patterns.append(("CLAUDE_PROJECTS_HOME", expanded_claude_projects))

        if config_path is not None:
            self.patterns.extend(self._load_config_patterns(config_path))
        if extra_patterns:
            self.patterns.extend(extra_patterns)

    @staticmethod
    def _load_config_patterns(config_path: str) -> list[tuple[str, str]]:
        """Load firm-specific leak-check patterns from [leak_check] in config.toml."""
        path = Path(config_path).expanduser()
        if not path.exists():
            raise FileNotFoundError(f"Config not found at {path}")
        with path.open("rb") as f:
            config = tomllib.load(f)

        section = config.get("leak_check", {})
        loaded: list[tuple[str, str]] = []
        for idx, term in enumerate(section.get("forbidden_terms", [])):
            term_str = str(term).strip()
            if term_str:
                loaded.append((f"CUSTOM_TERM_{idx + 1}", rf"\b{re.escape(term_str)}\b"))

        for entry in section.get("extra_patterns", []):
            if isinstance(entry, (list, tuple)) and len(entry) == 2:
                loaded.append((str(entry[0]), str(entry[1])))
            elif isinstance(entry, dict) and "label" in entry and "pattern" in entry:
                loaded.append((str(entry["label"]), str(entry["pattern"])))
        return loaded

    def scan(
        self, text: str, extra_patterns: Optional[list[tuple[str, str]]] = None
    ) -> list[tuple[str, str]]:
        """Scan text for forbidden patterns. Returns list of (pattern_label, match) tuples."""
        patterns = self.patterns + (extra_patterns or [])
        hits: list[tuple[str, str]] = []
        for label, pattern in patterns:
            matches = re.findall(pattern, text)
            for m in matches:
                hits.append((label, str(m)))
        return hits

    def scan_files(
        self, root_dir: str, exclude_dirs: Optional[list[str]] = None
    ) -> list[tuple[str, str, str]]:
        """Recursively scan all text files in root_dir. Returns (file, label, match) tuples."""
        exclude = set(exclude_dirs or [])
        hits: list[tuple[str, str, str]] = []
        root = Path(root_dir)

        for path in root.rglob("*"):
            if path.is_file() and not any(p in exclude for p in path.parts):
                try:
                    content = path.read_text(encoding="utf-8")
                    for label, match in self.scan(content):
                        hits.append((str(path), label, match))
                except (UnicodeDecodeError, OSError):
                    continue
        return hits

    @staticmethod
    def assert_clean(
        text: str,
        context: str = "",
        config_path: Optional[str] = None,
        extra_patterns: Optional[list[tuple[str, str]]] = None,
    ) -> None:
        """Scan and raise LeakError if any forbidden pattern is found."""
        lc = LeakCheck(config_path=config_path, extra_patterns=extra_patterns)
        hits = lc.scan(text)
        if hits:
            labels = [h[0] for h in hits]
            raise LeakError(f"Leak detected in {context}: {labels}")
