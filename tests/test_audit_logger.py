"""Unit tests for shared.audit_logger."""

import csv
import json
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

_SRC_ROOT = str(Path(__file__).resolve().parent.parent)
if _SRC_ROOT not in sys.path:
    sys.path.insert(0, _SRC_ROOT)

from shared.audit_logger import AUDIT_RECORD_FIELDS, AuditLogger  # noqa: E402


class TestAuditLogger(unittest.TestCase):
    def test_retention_days_minimum_enforced(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                AuditLogger(tmp, retention_days=29)

    def test_log_query_and_datetime_end_date_and_blank_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            logger = AuditLogger(tmp, timezone_name="Europe/London", purge_on_start=False)
            log_id = logger.log(
                agent="citation_clerk",
                prompt_summary="check cite",
                output_summary="VERIFIED",
                matter_id="MAT-1",
                risk_classification="LOW",
            )
            self.assertTrue(log_id)

            # Manually create multi-day JSONL with blank lines
            day2 = Path(tmp) / "audit_2026-05-02.jsonl"
            day2.write_text(
                "\n"
                + json.dumps(
                    {
                        "log_id": "id-2",
                        "timestamp": "2026-05-02T07:00:00+00:00",
                        "agent": "matter_manager",
                        "session_id": "",
                        "matter_id": "MAT-2",
                        "prompt_summary": "update",
                        "output_summary": "ok",
                        "risk_classification": "MEDIUM",
                        "user_confirmed": True,
                        "citation_verified": None,
                        "transparency_gate_passed": True,
                    }
                )
                + "\n\n",
                encoding="utf-8",
            )
            # Differing times of day must still include the end date
            results = logger.query("2026-05-01T12:00:00", "2026-05-02T08:00:00")
            self.assertEqual(len(results), 1)
            self.assertEqual(results[0]["log_id"], "id-2")

            # Verify SQLite persistence
            with sqlite3.connect(Path(tmp) / "audit.db") as conn:
                rows = conn.execute("SELECT log_id FROM audit_logs").fetchall()
                self.assertEqual([r[0] for r in rows], [log_id])

    def test_export_ics_and_empty_csv_header(self):
        with tempfile.TemporaryDirectory() as tmp:
            logger = AuditLogger(tmp, purge_on_start=False)
            empty_csv = Path(tmp) / "empty.csv"
            logger.export_csv("2026-01-01", "2026-01-02", str(empty_csv))
            with empty_csv.open(newline="", encoding="utf-8") as f:
                rows = list(csv.reader(f))
            self.assertEqual(rows, [list(AUDIT_RECORD_FIELDS)])

            logger.log(
                agent="risk_assessor",
                prompt_summary="classify, check; test",
                output_summary="MEDIUM",
                matter_id="MAT-9",
                risk_classification="MEDIUM",
            )
            today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            ics_path = logger.export_ics(today, today)
            ics_text = Path(ics_path).read_text(encoding="utf-8")
            self.assertIn("BEGIN:VCALENDAR", ics_text)
            self.assertIn("BEGIN:VEVENT", ics_text)
            self.assertIn("SUMMARY:[MEDIUM] risk_assessor", ics_text)
            self.assertIn("END:VCALENDAR", ics_text)

    def test_purge_traverses_subdirectories_and_declaration_emissions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            old_date = (datetime.now(timezone.utc) - timedelta(days=120)).strftime(
                "%Y-%m-%d"
            )
            old_ts = (datetime.now(timezone.utc) - timedelta(days=120)).isoformat()
            sub = root / "transparency_gate"
            sub.mkdir(parents=True)
            old_sub_log = sub / f"audit_{old_date}.jsonl"
            old_sub_log.write_text('{"agent":"transparency_gate"}\n', encoding="utf-8")
            emissions = sub / "declaration_emissions.jsonl"
            emissions.write_text(
                json.dumps({"event": "DECLARATION_EMITTED", "timestamp": old_ts}) + "\n",
                encoding="utf-8",
            )

            logger = AuditLogger(tmp, retention_days=90, purge_on_start=True)
            self.assertFalse(old_sub_log.exists())
            self.assertFalse(emissions.exists())

            # Explicit purge on newly added expired file
            old_top = root / f"audit_{old_date}.jsonl"
            old_top.write_text('{"agent":"audit_clerk"}\n', encoding="utf-8")
            deleted = logger.purge()
            self.assertEqual(deleted, 1)
            self.assertFalse(old_top.exists())


if __name__ == "__main__":
    unittest.main()
