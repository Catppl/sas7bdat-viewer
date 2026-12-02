from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from cdisc_rules_checker.engines import CancellationToken
from cdisc_rules_checker.models import RuleStatus, ValidationRequest
from cdisc_rules_checker.results import CoreJsonResultParser, SqliteResultStore
from cdisc_rules_checker.staging import DatasetStager

FIXTURE = Path(__file__).parents[1] / "fixtures" / "core_report.json"


class CoreResultTests(unittest.TestCase):
    def test_parser_preserves_rule_status_and_record_drilldown(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            job = self._job(Path(directory))
            result = CoreJsonResultParser().parse(FIXTURE, job)

            self.assertEqual(result.engine_version, "1.0.0")
            self.assertEqual(result.issue_count, 1)
            self.assertEqual(
                [outcome.status for outcome in result.outcomes],
                [
                    RuleStatus.SKIPPED,
                    RuleStatus.ISSUE_REPORTED,
                    RuleStatus.SUCCESS,
                ],
            )
            issue = result.outcomes[1].issues[0]
            self.assertEqual(issue.dataset, "DM")
            self.assertEqual(issue.row, 1)
            self.assertEqual(issue.usubjid, "UNI101")
            self.assertEqual(issue.variables, ("DTHFL", "DTHDTC"))
            self.assertEqual(issue.values, ("N", "2026-01-01"))

    def test_unknown_rule_status_is_visible_as_execution_error(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
            payload["Rules_Report"][0]["status"] = "NEW STATUS"
            report = root / "report.json"
            report.write_text(json.dumps(payload), encoding="utf-8")

            result = CoreJsonResultParser().parse(report, self._job(root))

            self.assertEqual(
                result.outcomes[0].status,
                RuleStatus.EXECUTION_ERROR,
            )

    def test_sqlite_store_normalizes_outcomes_issues_and_values(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            result = CoreJsonResultParser().parse(FIXTURE, self._job(root))
            store_path = root / "normalized.sqlite"

            SqliteResultStore().write(result, store_path)

            with closing(sqlite3.connect(store_path)) as connection:
                traceability = connection.execute(
                    "SELECT rules_source, rules_revision FROM run"
                ).fetchone()
                status_rows = connection.execute(
                    "SELECT status, COUNT(*) FROM rule_outcome GROUP BY status"
                ).fetchall()
                issue_row = connection.execute(
                    "SELECT dataset, row_number, usubjid FROM issue"
                ).fetchone()
                values = connection.execute(
                    "SELECT variable, value FROM issue_value ORDER BY position"
                ).fetchall()
            self.assertEqual(
                dict(status_rows),
                {"ISSUE REPORTED": 1, "SKIPPED": 1, "SUCCESS": 1},
            )
            self.assertEqual(
                traceability,
                ("core-contributor bundled cache", "unverified-development-cache"),
            )
            self.assertEqual(issue_row, ("DM", 1, "UNI101"))
            self.assertEqual(
                values,
                [("DTHFL", "N"), ("DTHDTC", "2026-01-01")],
            )

    def _job(self, root: Path):
        source = root / "SDTM"
        source.mkdir()
        (source / "dm.xpt").write_bytes(b"fixture")
        return DatasetStager(root / "runs").prepare(
            ValidationRequest(source, "3.4"),
            CancellationToken(),
        )


if __name__ == "__main__":
    unittest.main()
