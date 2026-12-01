from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

from ..models import ValidationResult


class SqliteResultStore:
    """Persist one normalized validation result for the future explorer."""

    def write(self, result: ValidationResult, destination: Path) -> None:
        temporary = destination.with_suffix(f"{destination.suffix}.partial")
        temporary.unlink(missing_ok=True)
        try:
            with closing(sqlite3.connect(temporary)) as connection, connection:
                self._create_schema(connection)
                self._insert_result(connection, result)
            temporary.replace(destination)
        finally:
            temporary.unlink(missing_ok=True)

    def _create_schema(self, connection: sqlite3.Connection) -> None:
        connection.executescript(
            """
            PRAGMA foreign_keys = ON;
            CREATE TABLE run (
                run_id TEXT PRIMARY KEY,
                engine_id TEXT NOT NULL,
                engine_version TEXT NOT NULL,
                rules_source TEXT NOT NULL,
                rules_revision TEXT NOT NULL,
                rules_sha256 TEXT NOT NULL,
                source_sha256 TEXT NOT NULL,
                standard_version TEXT NOT NULL,
                domain TEXT NOT NULL,
                source_path TEXT NOT NULL,
                status TEXT NOT NULL,
                started_at TEXT NOT NULL,
                finished_at TEXT NOT NULL
            );
            CREATE TABLE rule_outcome (
                outcome_id INTEGER PRIMARY KEY,
                run_id TEXT NOT NULL REFERENCES run(run_id),
                core_id TEXT NOT NULL,
                status TEXT NOT NULL,
                message TEXT NOT NULL,
                skip_reason TEXT NOT NULL
            );
            CREATE TABLE issue (
                issue_id INTEGER PRIMARY KEY,
                outcome_id INTEGER NOT NULL
                    REFERENCES rule_outcome(outcome_id),
                dataset TEXT NOT NULL,
                row_number INTEGER NOT NULL,
                usubjid TEXT NOT NULL
            );
            CREATE TABLE issue_value (
                issue_id INTEGER NOT NULL REFERENCES issue(issue_id),
                position INTEGER NOT NULL,
                variable TEXT NOT NULL,
                value TEXT NOT NULL,
                PRIMARY KEY (issue_id, position)
            );
            CREATE INDEX idx_outcome_status ON rule_outcome(status);
            CREATE INDEX idx_outcome_core_id ON rule_outcome(core_id);
            CREATE INDEX idx_issue_location ON issue(dataset, row_number);
            """
        )

    def _insert_result(
        self,
        connection: sqlite3.Connection,
        result: ValidationResult,
    ) -> None:
        connection.execute(
            """
            INSERT INTO run VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                result.run_id,
                result.engine_id,
                result.engine_version,
                result.rules_source,
                result.rules_revision,
                result.rules_sha256,
                result.source_sha256,
                result.request.standard_version,
                result.request.normalized_domain,
                str(result.request.source_path.resolve()),
                result.status.value,
                result.started_at.isoformat(),
                result.finished_at.isoformat(),
            ),
        )
        for outcome in result.outcomes:
            cursor = connection.execute(
                """
                INSERT INTO rule_outcome (
                    run_id, core_id, status, message, skip_reason
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (
                    result.run_id,
                    outcome.core_id,
                    outcome.status.value,
                    outcome.message,
                    outcome.skip_reason,
                ),
            )
            outcome_id = int(cursor.lastrowid)
            for issue in outcome.issues:
                cursor = connection.execute(
                    """
                    INSERT INTO issue (
                        outcome_id, dataset, row_number, usubjid
                    ) VALUES (?, ?, ?, ?)
                    """,
                    (outcome_id, issue.dataset, issue.row, issue.usubjid),
                )
                issue_id = int(cursor.lastrowid)
                width = max(len(issue.variables), len(issue.values))
                rows = [
                    (
                        issue_id,
                        position,
                        issue.variables[position]
                        if position < len(issue.variables)
                        else "",
                        issue.values[position] if position < len(issue.values) else "",
                    )
                    for position in range(width)
                ]
                connection.executemany(
                    """
                    INSERT INTO issue_value (
                        issue_id, position, variable, value
                    ) VALUES (?, ?, ?, ?)
                    """,
                    rows,
                )
