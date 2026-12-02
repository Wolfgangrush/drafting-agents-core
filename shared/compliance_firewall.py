"""
compliance_firewall.py — Pluggable bar-rule firewall.

Checks text against jurisdiction-specific bar rules for advertising/solicitation
risk, confidentiality breaches, and professional-conduct violations.

Usage:
    from shared.compliance_firewall import ComplianceFirewall

    fw = ComplianceFirewall(config_path="~/.ailawfirm_uk/config.toml")
    results = fw.check("Best advocate in London — free consultation!")
    for r in results:
        print(f"{r.risk}: {r.finding}")
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Optional

try:
    import tomllib
except ImportError:  # Python < 3.11
    import tomli as tomllib  # type: ignore[import-not-found,no-redef]


class RiskLevel(Enum):
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


@dataclass
class ComplianceFinding:
    rule: str
    risk: RiskLevel
    finding: str
    recommendation: str


class ComplianceFirewall:
    """Pluggable bar-rule firewall. Loads rules from the firm's config.toml."""

    def __init__(self, config_path: str):
        self.config_path = config_path
        self.rules = self._load_rules()

    def _resolve_rules_path(self, raw_path: str, config_file: Path) -> Path:
        """Resolve a bar-rules file path relative to the config file or user home."""
        candidate = Path(raw_path).expanduser()
        if not candidate.is_absolute():
            rel = (config_file.parent / candidate).resolve()
            if rel.exists():
                return rel
        return candidate

    def _normalize_rules(self, raw_rules: Any) -> list[dict[str, Any]]:
        """Validate and normalize loaded rule entries."""
        if isinstance(raw_rules, dict):
            raw_rules = raw_rules.get("rules", [])
        if not isinstance(raw_rules, list):
            raise ValueError("Bar rules must be a list of rule mappings or {'rules': [...]}.")
        normalized: list[dict[str, Any]] = []
        for idx, entry in enumerate(raw_rules):
            if not isinstance(entry, dict):
                continue
            patterns = entry.get("patterns", [])
            if isinstance(patterns, str):
                patterns = [p.strip() for p in patterns.split(",") if p.strip()]
            risk_name = str(entry.get("risk", "LOW")).upper()
            if risk_name not in RiskLevel.__members__:
                risk_name = "LOW"
            normalized.append(
                {
                    "name": str(entry.get("name") or f"bar_rule_{idx + 1}"),
                    "patterns": [str(p) for p in patterns if str(p).strip()],
                    "risk": risk_name,
                    "finding_template": str(
                        entry.get("finding_template")
                        or "Matched restricted pattern '{match}'"
                    ),
                    "recommendation": str(entry.get("recommendation", "")),
                }
            )
        return normalized

    def _parse_markdown_rules(self, content: str) -> list[dict[str, Any]]:
        """Parse bar rules from a markdown document (fenced blocks or structured sections)."""
        fenced = re.findall(
            r"```(?:json|ya?ml|toml)\s*\n(.*?)```",
            content,
            flags=re.DOTALL | re.IGNORECASE,
        )
        for block in fenced:
            stripped = block.strip()
            if stripped.startswith("{") or stripped.startswith("["):
                return self._normalize_rules(json.loads(stripped))
            try:
                import yaml  # type: ignore[import-not-found]

                loaded = yaml.safe_load(stripped)
                if loaded:
                    return self._normalize_rules(loaded)
            except ImportError:
                pass
            try:
                loaded_toml = tomllib.loads(stripped)
                if loaded_toml:
                    return self._normalize_rules(loaded_toml)
            except Exception:
                pass

        rules: list[dict[str, Any]] = []
        current: Optional[dict[str, Any]] = None
        for raw_line in content.splitlines():
            line = raw_line.strip()
            if line.startswith("## ") or line.startswith("### "):
                if current and current.get("patterns"):
                    rules.append(current)
                current = {
                    "name": line.lstrip("#").strip(),
                    "patterns": [],
                    "risk": "MEDIUM",
                    "finding_template": "Matched restricted pattern '{match}'",
                    "recommendation": "",
                }
            elif current is not None:
                lower = line.lower().lstrip("-* ").strip()
                if lower.startswith("risk:"):
                    current["risk"] = lower.split(":", 1)[1].strip().upper()
                elif lower.startswith("patterns:"):
                    raw_pats = line.split(":", 1)[1]
                    quoted = re.findall(r'"([^"]+)"|\'([^\']+)\'', raw_pats)
                    if quoted:
                        current["patterns"] = [a or b for a, b in quoted]
                    else:
                        current["patterns"] = [
                            p.strip() for p in raw_pats.split(",") if p.strip()
                        ]
                elif lower.startswith("finding:") or lower.startswith("finding_template:"):
                    current["finding_template"] = line.split(":", 1)[1].strip()
                elif lower.startswith("recommendation:"):
                    current["recommendation"] = line.split(":", 1)[1].strip()
        if current and current.get("patterns"):
            rules.append(current)
        return self._normalize_rules(rules)

    def _load_rules_file(self, rules_path: Path) -> list[dict[str, Any]]:
        """Load rule definitions from JSON, YAML, TOML, or structured Markdown."""
        if not rules_path.exists():
            raise FileNotFoundError(f"Bar rules file not found: {rules_path}")

        suffix = rules_path.suffix.lower()
        content = rules_path.read_text(encoding="utf-8")
        if suffix == ".json":
            return self._normalize_rules(json.loads(content))
        if suffix in (".yaml", ".yml"):
            import yaml  # type: ignore[import-not-found]

            return self._normalize_rules(yaml.safe_load(content) or [])
        if suffix == ".toml":
            return self._normalize_rules(tomllib.loads(content))
        return self._parse_markdown_rules(content)

    def _load_rules(self) -> list[dict[str, Any]]:
        """Load bar rules from config.toml and the configured bar-rules file."""
        config_file = Path(self.config_path).expanduser()
        if not config_file.exists():
            raise FileNotFoundError(f"Config not found at {config_file}")

        with config_file.open("rb") as f:
            config = tomllib.load(f)

        inline_rules = config.get("compliance", {}).get("rules") or config.get("bar_rules")
        rules: list[dict[str, Any]] = []
        if inline_rules:
            rules.extend(self._normalize_rules(inline_rules))

        bar_rules_ref = config.get("jurisdiction", {}).get("bar_rules")
        if bar_rules_ref:
            rules_path = self._resolve_rules_path(str(bar_rules_ref), config_file)
            rules.extend(self._load_rules_file(rules_path))
        elif not rules:
            raise ValueError(
                f"No jurisdiction.bar_rules or compliance.rules configured in {config_file}"
            )

        return rules

    def check(
        self, text: str, context: Optional[dict] = None
    ) -> list[ComplianceFinding]:
        """Run all loaded rules against the input text. Returns findings sorted by risk."""
        findings: list[ComplianceFinding] = []
        for rule in self.rules:
            result = self._apply_rule(rule, text, context)
            if result:
                findings.append(result)
        order = [RiskLevel.HIGH, RiskLevel.MEDIUM, RiskLevel.LOW]
        findings.sort(key=lambda f: order.index(f.risk))
        return findings

    def _apply_rule(
        self, rule: dict, text: str, context: Optional[dict]
    ) -> Optional[ComplianceFinding]:
        """Apply a single rule pattern against text. Returns a finding if triggered."""
        for pattern in rule.get("patterns", []):
            if not pattern:
                continue
            prefix = r"\b" if pattern[0].isalnum() else ""
            suffix = r"\b" if pattern[-1].isalnum() else ""
            if re.search(f"{prefix}{re.escape(pattern)}{suffix}", text, re.IGNORECASE):
                return ComplianceFinding(
                    rule=rule["name"],
                    risk=RiskLevel[rule.get("risk", "LOW")],
                    finding=rule.get("finding_template", "").format(match=pattern),
                    recommendation=rule.get("recommendation", ""),
                )
        return None
