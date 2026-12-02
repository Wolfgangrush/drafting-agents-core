"""
audit_logger.py — 90-day retention audit logger with ICS/CSV/JSON export.

Usage:
    from shared.audit_logger import AuditLogger

    logger = AuditLogger(storage_dir="~/.ailawfirm_uk/audit_logs/")
    logger.log(agent="citation_clerk", prompt_summary="validated AIR 1973 SC 1461",
               output_summary="Well-formed, VERIFIED")
    logger.export_ics("2026-05-01", "2026-05-20")
"""

from __future__ import annotations

import csv
import json
import os
import sqlite3
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo

AUDIT_RECORD_FIELDS = (
    "log_id",
    "timestamp",
    "agent",
    "session_id",
    "matter_id",
    "prompt_summary",
    "output_summary",
    "risk_classification",
    "user_confirmed",
    "citation_verified",
    "transparency_gate_passed",
)


class AuditLogger:
    """Always-on audit logger. >=30-day retention (default 90). ICS/CSV/JSON export."""

    def __init__(
        self,
        storage_dir: str,
        retention_days: int = 90,
        timezone_name: str = "UTC",
        purge_on_start: bool = True,
    ):
        if retention_days < 30:
            raise ValueError("retention_days must be >= 30")
        self.storage_dir = Path(storage_dir).expanduser()
        self.retention_days = retention_days
        self.timezone_name = timezone_name
        self._tz = ZoneInfo(timezone_name)
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.storage_dir / "audit.db"
        self._init_db()
        if purge_on_start:
            self.purge()

    def _init_db(self) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS audit_logs (
                    log_id TEXT PRIMARY KEY,
                    timestamp TEXT NOT NULL,
                    agent TEXT NOT NULL,
                    session_id TEXT NOT NULL,
                    matter_id TEXT NOT NULL,
                    prompt_summary TEXT NOT NULL,
                    output_summary TEXT NOT NULL,
                    risk_classification TEXT NOT NULL,
                    user_confirmed INTEGER NOT NULL,
                    citation_verified INTEGER,
                    transparency_gate_passed INTEGER NOT NULL
                )
                """
            )
            conn.commit()

    def _now(self) -> datetime:
        return datetime.now(self._tz)

    @staticmethod
    def _parse_iso_datetime(value: str) -> datetime:
        normalized = value.strip()
        if normalized.endswith("Z"):
            normalized = normalized[:-1] + "+00:00"
        return datetime.fromisoformat(normalized)

    @classmethod
    def _parse_date_bound(cls, value: str) -> date:
        return cls._parse_iso_datetime(value).date()

    @staticmethod
    def _best_effort_overwrite_unlink(path: Path) -> None:
        """Best-effort overwrite with zero bytes before unlinking.

        Note: on SSDs and copy-on-write filesystems (APFS, Btrfs, ZFS),
        overwriting in place does not guarantee erasure of prior physical blocks.
        """
        try:
            size = path.stat().st_size
            if size > 0:
                with path.open("r+b") as f:
                    remaining = size
                    chunk = b"\x00" * 8192
                    while remaining > 0:
                        to_write = min(remaining, len(chunk))
                        f.write(chunk[:to_write])
                        remaining -= to_write
                    f.flush()
                    os.fsync(f.fileno())
        finally:
            path.unlink()

    def log(
        self,
        agent: str,
        prompt_summary: str,
        output_summary: str,
        session_id: Optional[str] = None,
        matter_id: Optional[str] = None,
        risk_classification: str = "LOW",
        user_confirmed: bool = False,
        citation_verified: Optional[bool] = None,
        transparency_gate_passed: bool = False,
    ) -> str:
        """Append an audit record to daily JSONL and local SQLite. Returns the log_id."""
        now = self._now()
        record = {
            "log_id": str(uuid.uuid4()),
            "timestamp": now.isoformat(),
            "agent": agent,
            "session_id": session_id or "",
            "matter_id": matter_id or "",
            "prompt_summary": prompt_summary,
            "output_summary": output_summary,
            "risk_classification": risk_classification,
            "user_confirmed": user_confirmed,
            "citation_verified": citation_verified,
            "transparency_gate_passed": transparency_gate_passed,
        }
        date_str = now.strftime("%Y-%m-%d")
        log_file = self.storage_dir / f"audit_{date_str}.jsonl"
        with open(log_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(record) + "\n")

        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO audit_logs (
                    log_id, timestamp, agent, session_id, matter_id,
                    prompt_summary, output_summary, risk_classification,
                    user_confirmed, citation_verified, transparency_gate_passed
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record["log_id"],
                    record["timestamp"],
                    record["agent"],
                    record["session_id"],
                    record["matter_id"],
                    record["prompt_summary"],
                    record["output_summary"],
                    record["risk_classification"],
                    int(bool(record["user_confirmed"])),
                    None
                    if record["citation_verified"] is None
                    else int(bool(record["citation_verified"])),
                    int(bool(record["transparency_gate_passed"])),
                ),
            )
            conn.commit()
        return record["log_id"]

    def query(
        self,
        start_date: str,
        end_date: str,
        agent: Optional[str] = None,
        matter_id: Optional[str] = None,
        risk_classification: Optional[str] = None,
    ) -> list[dict]:
        """Query audit records in a date range, optionally filtered."""
        results: list[dict] = []
        start = self._parse_date_bound(start_date)
        end = self._parse_date_bound(end_date)
        current = start
        while current <= end:
            day_pattern = f"audit_{current.strftime('%Y-%m-%d')}.jsonl"
            for log_file in sorted(self.storage_dir.rglob(day_pattern)):
                with open(log_file, encoding="utf-8") as f:
                    for raw_line in f:
                        line = raw_line.strip()
                        if not line:
                            continue
                        record = json.loads(line)
                        if agent and record.get("agent") != agent:
                            continue
                        if matter_id and record.get("matter_id") != matter_id:
                            continue
                        if (
                            risk_classification
                            and record.get("risk_classification") != risk_classification
                        ):
                            continue
                        results.append(record)
            current += timedelta(days=1)
        return results

    def export_csv(self, start_date: str, end_date: str, output_path: str) -> str:
        """Export audit records as CSV (always writes header row)."""
        records = self.query(start_date, end_date)
        fieldnames = (
            list(records[0].keys()) if records else list(AUDIT_RECORD_FIELDS)
        )
        with open(output_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            if records:
                writer.writerows(records)
        return output_path

    def export_json(self, start_date: str, end_date: str, output_path: str) -> str:
        """Export audit records as JSON array."""
        records = self.query(start_date, end_date)
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(records, f, indent=2)
        return output_path

    @staticmethod
    def _escape_ics_text(value: str) -> str:
        return (
            value.replace("\\", "\\\\")
            .replace(";", "\\;")
            .replace(",", "\\,")
            .replace("\r\n", "\\n")
            .replace("\n", "\\n")
        )

    @classmethod
    def _format_ics_timestamp(cls, iso_ts: str) -> str:
        dt = cls._parse_iso_datetime(iso_ts)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    def export_ics(
        self,
        start_date: str,
        end_date: str,
        output_path: Optional[str] = None,
    ) -> str:
        """Export audit records as an RFC 5545 ICS calendar feed."""
        records = self.query(start_date, end_date)
        if output_path is None:
            safe_start = self._parse_date_bound(start_date).isoformat()
            safe_end = self._parse_date_bound(end_date).isoformat()
            output_path = str(self.storage_dir / f"audit_{safe_start}_{safe_end}.ics")

        dtstamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        lines = [
            "BEGIN:VCALENDAR",
            "VERSION:2.0",
            "PRODID:-//AI Law Firm//AuditLogger//EN",
        ]
        for rec in records:
            uid = self._escape_ics_text(str(rec.get("log_id") or uuid.uuid4()))
            ts_raw = str(rec.get("timestamp") or "")
            try:
                dt_start_dt = self._parse_iso_datetime(ts_raw)
            except ValueError:
                dt_start_dt = datetime.now(timezone.utc)
            if dt_start_dt.tzinfo is None:
                dt_start_dt = dt_start_dt.replace(tzinfo=timezone.utc)
            dt_start_utc = dt_start_dt.astimezone(timezone.utc)
            dt_end_utc = dt_start_utc + timedelta(minutes=15)

            risk = rec.get("risk_classification", "LOW")
            agent_name = rec.get("agent", "unknown")
            summary = self._escape_ics_text(f"[{risk}] {agent_name}")
            desc_parts = [
                f"Matter: {rec.get('matter_id') or 'N/A'}",
                f"Prompt: {rec.get('prompt_summary', '')}",
                f"Output: {rec.get('output_summary', '')}",
                f"User confirmed: {bool(rec.get('user_confirmed', False))}",
                f"Transparency gate: {bool(rec.get('transparency_gate_passed', False))}",
            ]
            description = self._escape_ics_text("\n".join(desc_parts))
            lines.extend(
                [
                    "BEGIN:VEVENT",
                    f"UID:{uid}@drafting-agents-core",
                    f"DTSTAMP:{dtstamp}",
                    f"DTSTART:{dt_start_utc.strftime('%Y%m%dT%H%M%SZ')}",
                    f"DTEND:{dt_end_utc.strftime('%Y%m%dT%H%M%SZ')}",
                    f"SUMMARY:{summary}",
                    f"DESCRIPTION:{description}",
                    "END:VEVENT",
                ]
            )
        lines.append("END:VCALENDAR")

        Path(output_path).write_text("\r\n".join(lines) + "\r\n", encoding="utf-8")
        return output_path

    def purge(self) -> int:
        """Enforce retention policy across all JSONL logs and SQLite. Returns count deleted."""
        cutoff = self._now() - timedelta(days=self.retention_days)
        cutoff_utc = cutoff.astimezone(timezone.utc)
        deleted = 0

        for f in self.storage_dir.rglob("audit_*.jsonl"):
            try:
                date_str = f.stem.replace("audit_", "")
                file_date = datetime.strptime(date_str, "%Y-%m-%d").replace(
                    tzinfo=self._tz
                )
                if file_date.date() < cutoff.date():
                    self._best_effort_overwrite_unlink(f)
                    deleted += 1
            except (ValueError, OSError):
                continue

        for emission_file in self.storage_dir.rglob("declaration_emissions.jsonl"):
            try:
                kept: list[str] = []
                removed = 0
                for raw_line in emission_file.read_text(encoding="utf-8").splitlines():
                    stripped = raw_line.strip()
                    if not stripped:
                        continue
                    record = json.loads(stripped)
                    ts_raw = record.get("timestamp")
                    if not ts_raw:
                        kept.append(stripped)
                        continue
                    ts = self._parse_iso_datetime(str(ts_raw))
                    if ts.tzinfo is None:
                        ts = ts.replace(tzinfo=timezone.utc)
                    if ts.astimezone(timezone.utc) < cutoff_utc:
                        removed += 1
                    else:
                        kept.append(stripped)
                if removed > 0:
                    if kept:
                        emission_file.write_text(
                            "\n".join(kept) + "\n", encoding="utf-8"
                        )
                        deleted += removed
                    else:
                        self._best_effort_overwrite_unlink(emission_file)
                        deleted += removed
            except (ValueError, OSError):
                continue

        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute("SELECT log_id, timestamp FROM audit_logs")
            expired_ids: list[str] = []
            for log_id, ts_raw in cursor.fetchall():
                try:
                    ts = self._parse_iso_datetime(ts_raw)
                    if ts.tzinfo is None:
                        ts = ts.replace(tzinfo=timezone.utc)
                    if ts.astimezone(timezone.utc) < cutoff_utc:
                        expired_ids.append(log_id)
                except ValueError:
                    continue
            if expired_ids:
                conn.executemany(
                    "DELETE FROM audit_logs WHERE log_id = ?",
                    [(lid,) for lid in expired_ids],
                )
                conn.commit()

        return deleted

    def stats(self, start_date: str, end_date: str) -> dict:
        """Summary statistics for the date range."""
        records = self.query(start_date, end_date)
        agents: dict[str, int] = {}
        risks = {"HIGH": 0, "MEDIUM": 0, "LOW": 0}
        for r in records:
            agents[r["agent"]] = agents.get(r["agent"], 0) + 1
            risks[r.get("risk_classification", "LOW")] = (
                risks.get(r.get("risk_classification", "LOW"), 0) + 1
            )
        return {
            "total_queries": len(records),
            "by_agent": agents,
            "by_risk": risks,
            "date_range": f"{start_date} – {end_date}",
        }
