"""Runtime effective-value snapshots for Rule-Based results."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Mapping
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from ..domain import DatasetHandle, DatasetMetadata
from ..filter_engine import CompiledFilter, quote_identifier

SNAPSHOT_DATABASE_NAME = "rule_based_execution_snapshot.sqlite"
SNAPSHOT_SCHEMA = "rule_based_execution_snapshot"


@dataclass(frozen=True, slots=True)
class RuleBasedExecutionSnapshot:
    """Immutable runtime effective values owned by one Rule-Based result."""

    source_database_path: Path
    source_temporary_path: Path
    overlay_path: Path
    display_encodings: tuple[tuple[str, str], ...]

    @property
    def encoding_map(self) -> dict[str, str]:
        return dict(self.display_encodings)

    def validate_source(self, source: DatasetHandle) -> None:
        if source.database_path.resolve() != self.source_database_path.resolve():
            raise ValueError(
                "The Rule-Based execution snapshot belongs to another dataset."
            )
        if source.temporary_path.resolve() != self.source_temporary_path.resolve():
            raise ValueError(
                "The Rule-Based execution snapshot belongs to another source snapshot."
            )

    def attach(self, connection: sqlite3.Connection) -> None:
        connection.execute(
            f"ATTACH DATABASE ? AS {SNAPSHOT_SCHEMA}", (str(self.overlay_path),)
        )

    def effective_expression(
        self, variable: str, table_reference: str = "dataset"
    ) -> str:
        return effective_expression(variable, self, table_reference)

    def apply_filter(
        self, metadata: DatasetMetadata, compiled_filter: CompiledFilter
    ) -> CompiledFilter:
        return apply_execution_snapshot(metadata, compiled_filter, self)


def freeze_execution_snapshot(
    source: DatasetHandle,
    display_encodings: Mapping[str, str],
    result_directory: Path,
    *,
    filename: str = SNAPSHOT_DATABASE_NAME,
) -> RuleBasedExecutionSnapshot:
    """Copy only active effective-value overrides into a result-owned database."""
    normalized = tuple(
        sorted(
            (str(name), str(encoding))
            for name, encoding in display_encodings.items()
            if str(encoding)
        )
    )
    if not normalized:
        raise ValueError("A Rule-Based execution snapshot needs active encodings.")
    metadata_names = {
        variable.name.casefold(): variable.name
        for variable in source.metadata.variables
    }
    unknown = [
        name for name, _encoding in normalized if name.casefold() not in metadata_names
    ]
    if unknown:
        raise ValueError(
            "Display encoding override references unknown Rule-Based variable(s): "
            + ", ".join(unknown)
        )
    result_directory.mkdir(parents=True, exist_ok=True)
    overlay_path = result_directory / filename
    try:
        with closing(sqlite3.connect(overlay_path)) as target:
            target.execute(
                "CREATE TABLE display_encoding_overrides ("
                "_source_row INTEGER NOT NULL, variable TEXT NOT NULL, "
                "value TEXT, encoding TEXT NOT NULL, "
                "PRIMARY KEY (_source_row, variable))"
            )
            target.execute(
                "CREATE INDEX idx_rule_based_snapshot_variable_row "
                "ON display_encoding_overrides(variable, _source_row)"
            )
            source_uri = source.database_path.resolve().as_uri() + "?mode=ro"
            with closing(sqlite3.connect(source_uri, uri=True)) as source_connection:
                table_exists = source_connection.execute(
                    "SELECT 1 FROM sqlite_master WHERE type = 'table' "
                    "AND name = 'display_encoding_overrides'"
                ).fetchone()
                if table_exists is None:
                    raise ValueError(
                        "The source cache has no display-encoding override table."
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
                    "(_source_row, variable, value, encoding) "
                    "VALUES (?, ?, ?, ?)",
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
    except BaseException:
        overlay_path.unlink(missing_ok=True)
        result_directory.rmdir()
        raise
    return RuleBasedExecutionSnapshot(
        source.database_path.resolve(),
        source.temporary_path.resolve(),
        overlay_path.resolve(),
        normalized,
    )


def load_execution_snapshot(
    source: DatasetHandle,
    result_directory: Path,
    *,
    filename: str = SNAPSHOT_DATABASE_NAME,
) -> RuleBasedExecutionSnapshot:
    overlay_path = result_directory / filename
    with closing(sqlite3.connect(overlay_path)) as connection:
        row = connection.execute(
            "SELECT source_database, source_temporary, display_encodings "
            "FROM snapshot_meta"
        ).fetchone()
    if row is None:
        raise ValueError("The Rule-Based execution snapshot metadata is missing.")
    snapshot = RuleBasedExecutionSnapshot(
        Path(row[0]).resolve(),
        Path(row[1]).resolve(),
        overlay_path.resolve(),
        tuple(tuple(item) for item in json.loads(row[2])),
    )
    snapshot.validate_source(source)
    return snapshot


def effective_expression(
    variable: str,
    snapshot: RuleBasedExecutionSnapshot | None,
    table_reference: str = "dataset",
) -> str:
    quoted = quote_identifier(variable)
    if snapshot is None or variable not in snapshot.encoding_map:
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
    snapshot: RuleBasedExecutionSnapshot,
) -> CompiledFilter:
    """Adapt raw FilterEngine SQL to the result-owned effective overlay."""
    sql = compiled_filter.sql
    for variable in metadata.variables:
        if variable.name not in snapshot.encoding_map:
            continue
        quoted = quote_identifier(variable.name)
        if quoted in sql:
            sql = sql.replace(quoted, effective_expression(variable.name, snapshot))
    return CompiledFilter(sql, compiled_filter.parameters)


__all__ = [
    "RuleBasedExecutionSnapshot",
    "apply_execution_snapshot",
    "effective_expression",
    "freeze_execution_snapshot",
    "load_execution_snapshot",
]
