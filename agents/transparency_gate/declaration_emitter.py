"""
declaration_emitter.py — Jurisdiction-specific AI-use declaration generator.

Emits a parallel declaration artifact alongside any AI-assisted draft, in the
format required by the matter's jurisdiction. Companion to the transparency_gate
SKILL — invoked AFTER Gate 1 (Client Disclosure) returns YES.

Supported jurisdictions (v0.1):
    - IN-SC-Reg43-2026  — India · Supreme Court · Regulation 43(3) declaration
      (Note: IN-SC-Reg43-2026 is the only declaration config implemented in v0.1;
      the six target jurisdictions in README.md are planned for v0.2.)

Planned (v0.2):
    - US-ABA-Op512-Client-Consent       — ABA Formal Op 512, Mod Rule 1.4
    - US-FedCourt-AI-Certification      — federal court standing-order AI cert
    - UK-BSB-rC19                       — BSB Handbook rC19 client disclosure
    - EU-AIAct-Art50                    — EU AI Act Art 50 transparency
    - SG-LSRA / AU-FedCourt / DIFC      — to follow

Pipeline:
    matter_metadata
        ↓
    load jurisdiction config (./<firm>/_declarations/<code>.config.yaml)
        ↓
    load template (./<firm>/_declarations/<code>.template.md)
        ↓
    substitute placeholders
        ↓
    render to .docx (pandoc shell-out preferred; python-docx fallback)
        ↓
    emit .conformance.json manifest alongside .docx
        ↓
    log emission event to ~/.ailawfirm_<country>/audit_logs/
        ↓
    return paths

Usage from a drafter agent:

    from agents.transparency_gate.declaration_emitter import emit_declaration

    artifact = emit_declaration(
        jurisdiction_code="IN-SC-Reg43-2026",
        firm_path=Path("/path/to/ai-law-firm/india"),
        matter_metadata={
            "COURT_NAME": "Supreme Court",
            "CASE_NUMBER": "Writ Petition No. ____ of 2026",
            ...
        },
        output_dir=Path("./out/matter-XYZ/"),
    )

    print(artifact.declaration_docx_path)
    print(artifact.conformance_manifest_path)
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)

WRCS_AILF_VERSION = "0.1"
DRAFTING_AGENTS_CORE_VERSION = "0.1"
TEMPLATE_VERSION_PATTERN = re.compile(r"\{\{([A-Z_][A-Z0-9_]*)\}\}")


@dataclass
class DeclarationArtifact:
    """Paths and metadata returned by emit_declaration()."""

    jurisdiction_code: str
    declaration_md_path: Path
    declaration_docx_path: Optional[Path]
    conformance_manifest_path: Path
    audit_log_path: Path
    generated_at: str
    wrcs_ailf_level: int
    template_version: str
    unresolved_placeholders: list[str] = field(default_factory=list)


def _strip_inline_yaml_comment(raw_value: str) -> str:
    """Strip an unquoted trailing YAML comment."""
    in_single = False
    in_double = False
    for idx, ch in enumerate(raw_value):
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif ch == "#" and not in_single and not in_double:
            if idx == 0 or raw_value[idx - 1].isspace():
                return raw_value[:idx].rstrip()
    return raw_value.strip()


def _coerce_yaml_scalar(raw_value: str) -> Any:
    """Parse a scalar YAML value without PyYAML."""
    cleaned = _strip_inline_yaml_comment(raw_value)
    if (cleaned.startswith('"') and cleaned.endswith('"')) or (
        cleaned.startswith("'") and cleaned.endswith("'")
    ):
        return cleaned[1:-1]
    lower = cleaned.lower()
    if lower in ("true", "yes"):
        return True
    if lower in ("false", "no"):
        return False
    if lower in ("null", "~"):
        return None
    if re.fullmatch(r"-?\d+", cleaned):
        return int(cleaned)
    return cleaned


def _parse_yaml_min(path: Path) -> dict[str, Any]:
    """Minimal YAML reader — uses PyYAML if installed, else an indented-section fallback."""
    try:
        import yaml  # type: ignore[import-not-found]

        with path.open(encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    except ImportError:
        logger.warning("PyYAML not installed; using indented fallback YAML parser.")
        config: dict[str, Any] = {}
        stack: list[tuple[int, Any, Optional[dict[str, Any]], Optional[str]]] = [
            (-1, config, None, None)
        ]
        with path.open(encoding="utf-8") as f:
            for raw in f:
                line = raw.rstrip()
                stripped = line.lstrip()
                if not stripped or stripped.startswith("#"):
                    continue
                indent = len(line) - len(stripped)

                while len(stack) > 1 and indent <= stack[-1][0]:
                    stack.pop()

                parent_indent, container, parent_dict, parent_key = stack[-1]

                if stripped.startswith("- "):
                    item_val = _coerce_yaml_scalar(stripped[2:].strip())
                    if (
                        isinstance(container, dict)
                        and not container
                        and isinstance(parent_dict, dict)
                        and parent_key is not None
                    ):
                        new_list: list[Any] = []
                        parent_dict[parent_key] = new_list
                        stack[-1] = (parent_indent, new_list, parent_dict, parent_key)
                        container = new_list
                    if isinstance(container, list):
                        container.append(item_val)
                    continue

                if ":" in stripped:
                    key, _, raw_val = stripped.partition(":")
                    key = key.strip()
                    val_part = _strip_inline_yaml_comment(raw_val.strip())
                    if not isinstance(container, dict):
                        continue
                    if val_part:
                        container[key] = _coerce_yaml_scalar(val_part)
                    else:
                        nested: dict[str, Any] = {}
                        container[key] = nested
                        stack.append((indent, nested, container, key))
        return config


def _load_jurisdiction_config(firm_path: Path, jurisdiction_code: str) -> dict[str, Any]:
    """Load the per-jurisdiction declaration config from the firm's _declarations dir."""
    config_path = firm_path / "_declarations" / f"{jurisdiction_code}.config.yaml"
    if not config_path.exists():
        raise FileNotFoundError(
            f"Declaration config not found: {config_path}\n"
            f"Available jurisdictions for this firm: "
            f"{[p.stem.replace('.config', '') for p in (firm_path / '_declarations').glob('*.config.yaml')]}"
        )
    return _parse_yaml_min(config_path)


def _load_template(firm_path: Path, jurisdiction_code: str) -> str:
    """Load the declaration template markdown body."""
    template_path = firm_path / "_declarations" / f"{jurisdiction_code}.template.md"
    if not template_path.exists():
        raise FileNotFoundError(f"Declaration template not found: {template_path}")
    return template_path.read_text(encoding="utf-8")


def _substitute_placeholders(
    template_body: str, matter_metadata: dict[str, str]
) -> tuple[str, list[str]]:
    """Replace {{PLACEHOLDER}} tokens with matter_metadata values.

    Returns (rendered_body, list_of_unresolved_placeholders).
    Unresolved placeholders are left intact in the body for visibility,
    NOT silently swapped for empty strings — that hides errors.
    """
    unresolved: list[str] = []

    def replace(match: re.Match[str]) -> str:
        key = match.group(1)
        if key in matter_metadata:
            return str(matter_metadata[key])
        unresolved.append(key)
        return match.group(0)

    rendered = TEMPLATE_VERSION_PATTERN.sub(replace, template_body)
    return rendered, sorted(set(unresolved))


def _render_md_with_python_docx(md_body: str, out_path: Path) -> bool:
    """Fallback .docx renderer using python-docx when pandoc is unavailable."""
    try:
        import docx  # type: ignore[import-not-found]
    except ImportError:
        return False

    doc = docx.Document()
    for raw_line in md_body.splitlines():
        line = raw_line.rstrip()
        if not line:
            continue
        if line.startswith("### "):
            doc.add_heading(line[4:].strip(), level=3)
        elif line.startswith("## "):
            doc.add_heading(line[3:].strip(), level=2)
        elif line.startswith("# "):
            doc.add_heading(line[2:].strip(), level=1)
        elif line.startswith("- ") or line.startswith("* "):
            doc.add_paragraph(line[2:].strip(), style="List Bullet")
        else:
            doc.add_paragraph(line)
    doc.save(str(out_path))
    return True


def _render_md_to_docx(md_body: str, out_path: Path) -> bool:
    """Render markdown body to .docx. Prefers pandoc; falls back to python-docx.

    Returns True if a .docx file was rendered, False if neither tool is available.
    """
    md_intermediate = out_path.with_suffix(".md")
    md_intermediate.write_text(md_body, encoding="utf-8")

    if shutil.which("pandoc") is not None:
        subprocess.run(
            ["pandoc", str(md_intermediate), "-o", str(out_path), "--from=markdown", "--to=docx"],
            check=True,
        )
        return True

    if _render_md_with_python_docx(md_body, out_path):
        return True

    logger.warning(
        "Neither pandoc nor python-docx is available — .docx not rendered. .md written at %s",
        md_intermediate,
    )
    return False


def _compute_sha256(path: Path) -> str:
    """SHA-256 of a file, hex-encoded."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def _build_conformance_manifest(
    jurisdiction_code: str,
    config: dict[str, Any],
    declaration_docx_path: Optional[Path],
    matter_metadata: dict[str, str],
    generated_at: str,
) -> dict[str, Any]:
    """Construct the wolfgang_rush AI Law Firm conformance manifest."""
    docx_exists = declaration_docx_path is not None and declaration_docx_path.exists()
    return {
        "$schema": "https://raw.githubusercontent.com/Wolfgangrush/ailf-conformance-standard/main/MANIFEST.schema.json",
        "manifest_version": WRCS_AILF_VERSION,
        "jurisdiction_code": jurisdiction_code,
        "wrcs_ailf_level": int(config.get("conformance", {}).get("wrcs_ailf_minimum_level", 1))
        if isinstance(config.get("conformance"), dict)
        else 1,
        "drafting_agents_core_version": DRAFTING_AGENTS_CORE_VERSION,
        "generated_at": generated_at,
        "matter": {
            "court": matter_metadata.get("COURT_NAME", ""),
            "case_number": matter_metadata.get("CASE_NUMBER", ""),
            "filing_party": matter_metadata.get("PARTY_FILER_NAME", ""),
            "filing_date": matter_metadata.get("FILING_DATE", ""),
        },
        "ai_tool": {
            "name": matter_metadata.get("AI_TOOL_NAME", ""),
            "version": matter_metadata.get("AI_TOOL_VERSION", ""),
            "provider": matter_metadata.get("AI_TOOL_PROVIDER", ""),
            "deployment_mode": matter_metadata.get("AI_TOOL_DEPLOYMENT_MODE", ""),
            "privacy_primitive": matter_metadata.get("PRIVACY_PRIMITIVE", ""),
        },
        "declaration_artifact": {
            "path": str(declaration_docx_path) if docx_exists else None,
            "sha256": _compute_sha256(declaration_docx_path) if docx_exists else "",
            "rendered": docx_exists,
        },
        "publisher": {
            "organisation": "wolfgang_rush",
            "license": "MIT",
            "repository": "github.com/Wolfgangrush",
        },
    }


def _get_audit_logger(audit_root: Path):
    """Import AuditLogger, adding repo root to sys.path only if needed."""
    try:
        from shared.audit_logger import AuditLogger
    except ImportError:
        repo_root = str(Path(__file__).resolve().parents[2])
        if repo_root not in sys.path:
            sys.path.insert(0, repo_root)
        from shared.audit_logger import AuditLogger
    return AuditLogger(storage_dir=str(audit_root), purge_on_start=False)


def _write_audit_log(
    firm_country_lower: str,
    jurisdiction_code: str,
    artifact: DeclarationArtifact,
    matter_id: Optional[str] = None,
) -> Path:
    """Append the emission event via AuditLogger and declaration_emissions.jsonl."""
    audit_root = Path.home() / f".ailawfirm_{firm_country_lower}" / "audit_logs"
    audit_dir = audit_root / "transparency_gate"
    audit_dir.mkdir(parents=True, exist_ok=True)
    audit_path = audit_dir / "declaration_emissions.jsonl"
    entry = {
        "event": "DECLARATION_EMITTED",
        "timestamp": artifact.generated_at,
        "jurisdiction_code": jurisdiction_code,
        "declaration_docx_path": (
            str(artifact.declaration_docx_path)
            if artifact.declaration_docx_path is not None
            else None
        ),
        "conformance_manifest_path": str(artifact.conformance_manifest_path),
        "wrcs_ailf_level": artifact.wrcs_ailf_level,
        "unresolved_placeholders": artifact.unresolved_placeholders,
    }
    with audit_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")

    audit_logger = _get_audit_logger(audit_root)
    audit_logger.log(
        agent="transparency_gate",
        matter_id=matter_id,
        prompt_summary=f"Emit declaration {jurisdiction_code}",
        output_summary=f"Manifest: {artifact.conformance_manifest_path.name}",
        transparency_gate_passed=True,
    )
    return audit_path


def _extract_country_lower(config: dict[str, Any], jurisdiction_code: str) -> str:
    """Require country in config rather than falling back to a hardcoded default."""
    raw_country = config.get("country")
    if not raw_country and isinstance(config.get("jurisdiction"), dict):
        raw_country = config["jurisdiction"].get("country")
    if not raw_country or not str(raw_country).strip():
        raise ValueError(
            f"Missing required 'country' in declaration config for {jurisdiction_code}"
        )
    return str(raw_country).strip().lower()


def _extract_template_version(config: dict[str, Any], jurisdiction_code: str) -> str:
    """Derive template version from config or jurisdiction_code."""
    template_cfg = config.get("template")
    if isinstance(template_cfg, dict) and template_cfg.get("version"):
        return str(template_cfg["version"])
    if config.get("template_version"):
        return str(config["template_version"])
    if config.get("version"):
        return f"{jurisdiction_code} v{config['version']}"
    return f"{jurisdiction_code} v{WRCS_AILF_VERSION}"


def emit_declaration(
    jurisdiction_code: str,
    firm_path: Path,
    matter_metadata: dict[str, str],
    output_dir: Path,
) -> DeclarationArtifact:
    """Emit a jurisdiction-specific declaration alongside an AI-assisted draft.

    Args:
        jurisdiction_code: e.g. "IN-SC-Reg43-2026"
        firm_path: path to the AI law firm root (e.g. /path/to/ai-law-firm/india)
        matter_metadata: mapping of template placeholders to values
        output_dir: directory where declaration .docx + manifest .json land

    Returns:
        DeclarationArtifact with paths to every emitted file.

    Raises:
        FileNotFoundError: if the jurisdiction config or template is missing.
        ValueError: if required config fields (such as 'country') are missing.
    """
    firm_path = Path(firm_path).expanduser()
    output_dir = Path(output_dir).expanduser()
    output_dir.mkdir(parents=True, exist_ok=True)

    config = _load_jurisdiction_config(firm_path, jurisdiction_code)
    country_lower = _extract_country_lower(config, jurisdiction_code)
    template_version = _extract_template_version(config, jurisdiction_code)
    template_body = _load_template(firm_path, jurisdiction_code)

    generated_at = datetime.now(timezone.utc).isoformat()
    matter_metadata = {
        **matter_metadata,
        "GENERATED_AT_ISO": generated_at,
        "DRAFTING_AGENTS_CORE_VERSION": DRAFTING_AGENTS_CORE_VERSION,
        "WRCS_AILF_LEVEL": str(matter_metadata.get("WRCS_AILF_LEVEL", "1")),
    }

    rendered_body, unresolved = _substitute_placeholders(template_body, matter_metadata)

    safe_code = jurisdiction_code.lower().replace("-", "_")
    declaration_md_path = output_dir / f"declaration_{safe_code}.md"
    declaration_docx_path = output_dir / f"declaration_{safe_code}.docx"
    conformance_manifest_path = output_dir / f"declaration_{safe_code}.conformance.json"

    if "CONFORMANCE_MANIFEST_SHA256" in unresolved:
        unresolved = [p for p in unresolved if p != "CONFORMANCE_MANIFEST_SHA256"]
        pre_manifest = _build_conformance_manifest(
            jurisdiction_code=jurisdiction_code,
            config=config,
            declaration_docx_path=None,
            matter_metadata=matter_metadata,
            generated_at=generated_at,
        )
        pre_manifest["unresolved_placeholders"] = unresolved
        pre_sha = hashlib.sha256(
            json.dumps(pre_manifest, sort_keys=True, ensure_ascii=False).encode("utf-8")
        ).hexdigest()
        rendered_body = rendered_body.replace("{{CONFORMANCE_MANIFEST_SHA256}}", pre_sha)

    declaration_md_path.write_text(rendered_body, encoding="utf-8")
    docx_rendered = _render_md_to_docx(rendered_body, declaration_docx_path)
    final_docx_path: Optional[Path] = declaration_docx_path if docx_rendered else None

    manifest = _build_conformance_manifest(
        jurisdiction_code=jurisdiction_code,
        config=config,
        declaration_docx_path=final_docx_path,
        matter_metadata=matter_metadata,
        generated_at=generated_at,
    )
    manifest["unresolved_placeholders"] = unresolved
    conformance_manifest_path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    artifact = DeclarationArtifact(
        jurisdiction_code=jurisdiction_code,
        declaration_md_path=declaration_md_path,
        declaration_docx_path=final_docx_path,
        conformance_manifest_path=conformance_manifest_path,
        audit_log_path=Path(),
        generated_at=generated_at,
        wrcs_ailf_level=manifest["wrcs_ailf_level"],
        template_version=template_version,
        unresolved_placeholders=unresolved,
    )
    artifact.audit_log_path = _write_audit_log(
        country_lower,
        jurisdiction_code,
        artifact,
        matter_id=matter_metadata.get("CASE_NUMBER"),
    )
    return artifact
