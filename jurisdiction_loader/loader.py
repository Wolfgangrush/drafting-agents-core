"""
loader.py — Jurisdiction config loader.

Each firm calls this to load its corpus paths into agents. Reads
~/.ailawfirm_<country>/config.toml and returns paths for statute_corpus,
drafting_corpus, audit_log_dir, and other jurisdiction-specific config.

Usage:
    from jurisdiction_loader import load_config, resolve_placeholders

    config = load_config("uk")
    print(config["paths"]["statute_corpus"])  # ../uk/_statute_corpus/
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path
from typing import Any, Optional

try:
    import tomllib
except ImportError:  # Python < 3.11
    import tomli as tomllib  # type: ignore[import-not-found,no-redef]

logger = logging.getLogger(__name__)


def _parse_toml(path: str) -> dict[str, Any]:
    """Parse config.toml using tomllib (or tomli on Python 3.10)."""
    with open(path, "rb") as f:
        return tomllib.load(f)


def load_config(country: str) -> dict[str, Any]:
    """Load the firm config for a given country code.

    Reads ~/.ailawfirm_<country>/config.toml and returns a structured dict
    with jurisdiction, paths, audit, and llm sections.
    """
    config_path = Path.home() / f".ailawfirm_{country}" / "config.toml"

    if not config_path.exists():
        raise FileNotFoundError(
            f"Config not found at {config_path}. "
            f"Run './setup.sh' from your firm directory to create it."
        )

    return _parse_toml(str(config_path))


def resolve_placeholders(
    skill_body: str,
    config: dict[str, Any],
    *,
    strict: bool = True,
) -> str:
    """Resolve {{JURISDICTION_*}} and {{COUNTRY_*}} placeholders in a skill body.

    Given a SKILL.md body with placeholders and a loaded config dict,
    returns the body with all placeholders substituted.

    If ``strict=True`` (default), raises ``ValueError`` when any placeholder
    present in ``skill_body`` is missing or empty in ``config`` rather than
    silently substituting an empty string. When ``strict=False``, logs a
    warning and leaves missing placeholders intact.
    """
    jurisdiction = config.get("jurisdiction", {})
    paths = config.get("paths", {})
    country_raw = jurisdiction.get("country", "")

    replacements = {
        "{{JURISDICTION_CITATION_FORMAT}}": jurisdiction.get("citation_format", ""),
        "{{JURISDICTION_CITATION_RULE}}": jurisdiction.get("citation_rule", ""),
        "{{JURISDICTION_COURT_HIERARCHY}}": jurisdiction.get("court_hierarchy", ""),
        "{{JURISDICTION_BAR_RULES}}": jurisdiction.get("bar_rules", ""),
        "{{JURISDICTION_TIMEZONE}}": jurisdiction.get("timezone", ""),
        "{{JURISDICTION_REGULATOR}}": jurisdiction.get("regulator", ""),
        "{{JURISDICTION_STATUTE_CORPUS_PATH}}": paths.get("statute_corpus", ""),
        "{{JURISDICTION_DRAFTING_CORPUS_PATH}}": paths.get("drafting_corpus", ""),
        "{{JURISDICTION_AI_CASELAW}}": jurisdiction.get("ai_caselaw", ""),
        "{{JURISDICTION_RISK_RUBRIC}}": jurisdiction.get("risk_rubric", ""),
        "{{JURISDICTION_TRANSPARENCY_RULE}}": jurisdiction.get("transparency_rule", ""),
        "{{JURISDICTION_DIRECT_ACCESS_RULES}}": jurisdiction.get(
            "direct_access_rules", ""
        ),
        "{{JURISDICTION_DIRECT_ACCESS_RULES_PATH}}": jurisdiction.get(
            "direct_access_rules_path", ""
        ),
        "{{COUNTRY_LOWER}}": str(country_raw).lower() if country_raw else "",
    }

    missing: list[str] = []
    result = skill_body
    for placeholder, value in replacements.items():
        if placeholder not in result:
            continue
        if value is None or str(value).strip() == "":
            missing.append(placeholder)
            continue
        result = result.replace(placeholder, str(value))

    if missing:
        if strict:
            raise ValueError(
                "Missing required config value(s) for placeholder(s): "
                + ", ".join(missing)
            )
        logger.warning(
            "Missing config value(s) for placeholder(s) (left unresolved): %s",
            ", ".join(missing),
        )

    return result


def install_skills(
    country: str,
    output_dir: Path | str,
    agents_dir: Optional[Path | str] = None,
    *,
    strict: bool = True,
    config: Optional[dict[str, Any]] = None,
) -> list[Path]:
    """Resolve all agents/*/SKILL.md templates and write them into output_dir."""
    resolved_config = config if config is not None else load_config(country)
    source_root = (
        Path(agents_dir).expanduser()
        if agents_dir is not None
        else Path(__file__).resolve().parent.parent / "agents"
    )
    target_root = Path(output_dir).expanduser()
    written: list[Path] = []

    for skill_file in sorted(source_root.glob("*/SKILL.md")):
        agent_name = skill_file.parent.name
        resolved_body = resolve_placeholders(
            skill_file.read_text(encoding="utf-8"),
            resolved_config,
            strict=strict,
        )
        dest_file = target_root / agent_name / "SKILL.md"
        dest_file.parent.mkdir(parents=True, exist_ok=True)
        dest_file.write_text(resolved_body, encoding="utf-8")
        written.append(dest_file)

    return written


def main(argv: Optional[list[str]] = None) -> int:
    """CLI entry point to install resolved SKILL.md files into .claude/skills/."""
    parser = argparse.ArgumentParser(
        description="Resolve agent SKILL.md templates for a firm's config.toml."
    )
    parser.add_argument("country", help="Country code for ~/.ailawfirm_<country>/config.toml")
    parser.add_argument(
        "output_dir",
        nargs="?",
        default=".claude/skills",
        help="Target skills directory (default: .claude/skills)",
    )
    parser.add_argument(
        "--non-strict",
        action="store_true",
        help="Warn instead of failing on missing placeholder values",
    )
    args = parser.parse_args(argv)
    written = install_skills(
        args.country,
        args.output_dir,
        strict=not args.non_strict,
    )
    print(f"Installed {len(written)} resolved skills to {args.output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
