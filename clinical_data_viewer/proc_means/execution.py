from __future__ import annotations

import json
import sqlite3
from collections.abc import Mapping
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from ..domain import DatasetHandle, DatasetMetadata
from ..filter_engine import CompiledFilter, quote_identifier

SNAPSHOT_DATABASE_NAME = "execution_snapshot.sqlite"
SNAPSHOT_SCHEMA = "execution_snapshot"


@dataclass(frozen=True, slots=True)
class ProcMeansExecutionSnapshot:
    """Runtime-only effective-value state owned by one completed result."""

    source_database_path: Path
    source_temporary_path: Path
    overlay_path: Path | None
    display_encodings: tuple[tuple[str, str], ...]

    @property
    def encoding_map(self) -> dict[str, str]:
        return dict(self.display_encodings)

    @property
    def has_overlay(self) -> bool:
        return self.overlay_path is not None

    def validate_source(self, source: DatasetHandle) -> None:
        if source.database_path.resolve() != self.source_database_path.resolve():
            raise ValueError(
                "The PROC MEANS execution snapshot belongs to another dataset."
            )
        if source.temporary_path.resolve() != self.source_temporary_path.resolve():
            raise ValueError(
                "The PROC MEANS execution snapshot belongs to another source snapshot."
            )


def freeze_execution_snapshot(
    source: DatasetHandle,
    display_encodings: Mapping[str, str] | None,
    result_directory: Path,
    *,
    filename: str = SNAPSHOT_DATABASE_NAME,
) -> ProcMeansExecutionSnapshot:
    """Freeze active display overrides without changing the source cache."""
    normalized = tuple(
        sorted(
            (str(name), str(encoding))
            for name, encoding in (display_encodings or {}).items()
            if str(encoding)
        )
    )
    overlay_path = result_directory / filename if normalized else None
    if overlay_path is not None:
        with closing(
            sqlite3.connect(
                source.database_path.resolve().as_uri() + "?mode=ro", uri=True
            )
        ) as source_connection:
            table_exists = source_connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' "
                "AND name = 'display_encoding_overrides'"
            ).fetchone()
            if table_exists is None:
                overlay_path = None
            else:
                with closing(sqlite3.connect(overlay_path)) as target:
                    target.execute(
                        "CREATE TABLE display_encoding_overrides ("
                        "_source_row INTEGER NOT NULL, variable TEXT NOT NULL, "
                        "value TEXT, encoding TEXT NOT NULL, "
                        "PRIMARY KEY (_source_row, variable))"
                    )
                    target.execute(
                        "CREATE INDEX idx_execution_snapshot_variable "
                        "ON display_encoding_overrides(variable)"
                    )
                    variables = tuple(name for name, _encoding in normalized)
                    placeholders = ", ".join("?" for _name in variables)
                    rows = source_connection.execute(
                        "SELECT _source_row, variable, value, encoding "
                        "FROM display_encoding_overrides "
                        f"WHERE variable IN ({placeholders})",
                        variables,
                    )
                    target.executemany(
                        "INSERT INTO display_encoding_overrides "
                        "(_source_row, variable, value, encoding) VALUES (?, ?, ?, ?)",
                        rows,
                    )
                    target.execute(
                        "CREATE TABLE snapshot_meta ("
                        "source_database TEXT NOT NULL, source_temporary TEXT NOT NULL, "
                        "display_encodings TEXT NOT NULL)"
                    )
                    target.execute(
                        "INSERT INTO snapshot_meta VALUES (?, ?, ?)",
                        (
                            str(source.database_path.resolve()),
                            str(source.temporary_path.resolve()),
                            json.dumps(normalized, ensure_ascii=False),
                        ),
                    )
                    target.commit()
    return ProcMeansExecutionSnapshot(
        source.database_path.resolve(),
        source.temporary_path.resolve(),
        overlay_path,
        normalized,
    )


def load_execution_snapshot(
    source: DatasetHandle,
    result_directory: Path,
    *,
    filename: str = SNAPSHOT_DATABASE_NAME,
) -> ProcMeansExecutionSnapshot:
    """Recreate the runtime snapshot descriptor from a completed result artifact."""
    overlay_path = result_directory / filename
    if not overlay_path.is_file():
        return ProcMeansExecutionSnapshot(
            source.database_path.resolve(), source.temporary_path.resolve(), None, ()
        )
    with closing(sqlite3.connect(overlay_path)) as connection:
        row = connection.execute(
            "SELECT source_database, source_temporary, display_encodings "
            "FROM snapshot_meta"
        ).fetchone()
    if row is None:
        raise ValueError("The PROC MEANS execution snapshot metadata is missing.")
    snapshot = ProcMeansExecutionSnapshot(
        Path(row[0]).resolve(),
        Path(row[1]).resolve(),
        overlay_path.resolve(),
        tuple(tuple(item) for item in json.loads(row[2])),
    )
    snapshot.validate_source(source)
    return snapshot


def attach_execution_snapshot(
    connection: sqlite3.Connection,
    snapshot: ProcMeansExecutionSnapshot | None,
) -> None:
    if snapshot is None or not snapshot.has_overlay:
        return
    connection.execute(
        f"ATTACH DATABASE ? AS {SNAPSHOT_SCHEMA}",
        (str(snapshot.overlay_path),),
    )


def effective_expression(
    variable: str,
    snapshot: ProcMeansExecutionSnapshot | None,
    table_reference: str = "dataset",
) -> str:
    quoted = quote_identifier(variable)
    if (
        snapshot is None
        or not snapshot.has_overlay
        or variable not in snapshot.encoding_map
    ):
        return f"{table_reference}.{quoted}"
    value_reference = f"{table_reference}.{quoted}"
    row_reference = f"{table_reference}._source_row"
    variable_literal = "'" + variable.replace("'", "''") + "'"
    return (
        f"COALESCE((SELECT value FROM {SNAPSHOT_SCHEMA}.display_encoding_overrides "
        f"AS override WHERE override._source_row = {row_reference} "
        f"AND override.variable = {variable_literal}), {value_reference})"
    )


def apply_execution_snapshot(
    metadata: DatasetMetadata,
    compiled_filter: CompiledFilter,
    snapshot: ProcMeansExecutionSnapshot | None,
) -> CompiledFilter:
    """Adapt raw predicate SQL to the result-owned effective overlay."""
    if snapshot is None or not snapshot.has_overlay or not snapshot.encoding_map:
        return compiled_filter
    sql = compiled_filter.sql
    for variable in metadata.variables:
        if variable.name not in snapshot.encoding_map:
            continue
        quoted = quote_identifier(variable.name)
        if quoted in sql:
            sql = sql.replace(quoted, effective_expression(variable.name, snapshot))
    return CompiledFilter(sql, compiled_filter.parameters)


__all__ = [
    "ProcMeansExecutionSnapshot",
    "apply_execution_snapshot",
    "attach_execution_snapshot",
    "effective_expression",
    "freeze_execution_snapshot",
    "load_execution_snapshot",
]
