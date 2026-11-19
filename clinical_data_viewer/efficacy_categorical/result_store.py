from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from ..domain import DatasetHandle, DatasetMetadata, VariableMetadata
from ..temp_manager import TempManager

RESULT_VARIABLES = (
    VariableMetadata("ITEM", "Analysis Item"),
    VariableMetadata("CONTEXT", "Context"),
    VariableMetadata("STATISTIC", "Statistic"),
    VariableMetadata("CONTROL", "Control"),
    VariableMetadata("TREATMENT", "Treatment"),
    VariableMetadata("DIFFERENCE", "Treatment Difference"),
)


@dataclass(frozen=True, slots=True)
class ResultRow:
    block_id: str
    item: str
    context: str
    statistic: str
    control: str
    treatment: str
    difference: str
    context_values: tuple[object, ...]
    cell_role: str
    level_values: tuple[object, ...] = ()


class EfficacyCategoricalResultWriter:
    def __init__(self, database_path: Path) -> None:
        self.database_path = database_path
        self.connection = sqlite3.connect(database_path)
        self.connection.execute(
            "CREATE TABLE dataset ("
            "_source_row INTEGER PRIMARY KEY, ITEM TEXT, CONTEXT TEXT, STATISTIC TEXT, "
            "CONTROL TEXT, TREATMENT TEXT, DIFFERENCE TEXT)"
        )
        self.connection.execute(
            "CREATE TABLE efficacy_categorical_long ("
            "row_order INTEGER, block_id TEXT, item TEXT, context TEXT, statistic TEXT, "
            "column_name TEXT, display_value TEXT)"
        )
        self.connection.execute(
            "CREATE TABLE efficacy_categorical_cell_map ("
            "row_order INTEGER, column_name TEXT, block_id TEXT, cell_role TEXT, "
            "context_json TEXT, level_json TEXT, treatment_role TEXT)"
        )
        self.connection.execute(
            "CREATE TABLE efficacy_categorical_diagnostics ("
            "block_id TEXT, context_json TEXT, diagnostic_type TEXT, status TEXT, message TEXT)"
        )
        self.connection.execute(
            "CREATE TABLE efficacy_categorical_exclusions ("
            "block_id TEXT, reason TEXT, excluded_rows INTEGER)"
        )
        self.connection.execute(
            "CREATE TABLE efficacy_categorical_header_map ("
            "column_name TEXT PRIMARY KEY, treatment_role TEXT)"
        )
        self.connection.executemany(
            "INSERT INTO efficacy_categorical_header_map VALUES (?, ?)",
            (("CONTROL", "control"), ("TREATMENT", "treatment")),
        )
        self.row_order = 0

    def add_row(self, row: ResultRow) -> None:
        self.row_order += 1
        self.connection.execute(
            "INSERT INTO dataset VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                self.row_order,
                row.item,
                row.context,
                row.statistic,
                row.control,
                row.treatment,
                row.difference,
            ),
        )
        context_json = json.dumps(
            row.context_values, ensure_ascii=False, separators=(",", ":")
        )
        level_json = json.dumps(
            row.level_values, ensure_ascii=False, separators=(",", ":")
        )
        for column_name, display_value, treatment_role in (
            ("CONTROL", row.control, "control"),
            ("TREATMENT", row.treatment, "treatment"),
            ("DIFFERENCE", row.difference, "both"),
        ):
            self.connection.execute(
                "INSERT INTO efficacy_categorical_long VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    self.row_order,
                    row.block_id,
                    row.item,
                    row.context,
                    row.statistic,
                    column_name,
                    display_value,
                ),
            )
            self.connection.execute(
                "INSERT INTO efficacy_categorical_cell_map VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    self.row_order,
                    column_name,
                    row.block_id,
                    row.cell_role
                    if display_value or row.cell_role == "section"
                    else "blank",
                    context_json,
                    level_json,
                    treatment_role,
                ),
            )

    def add_diagnostic(
        self,
        block_id: str,
        context_values: tuple[object, ...],
        diagnostic_type: str,
        status: str,
        message: str,
    ) -> None:
        self.connection.execute(
            "INSERT INTO efficacy_categorical_diagnostics VALUES (?, ?, ?, ?, ?)",
            (
                block_id,
                json.dumps(context_values, ensure_ascii=False, separators=(",", ":")),
                diagnostic_type,
                status,
                message,
            ),
        )

    def add_exclusion(self, block_id: str, reason: str, count: int) -> None:
        self.connection.execute(
            "INSERT INTO efficacy_categorical_exclusions VALUES (?, ?, ?)",
            (block_id, reason, count),
        )

    def finish(
        self,
        directory: Path,
        source: DatasetHandle,
        configuration_path: Path,
        control_label: str,
        treatment_label: str,
        control_n: int,
        treatment_n: int,
    ) -> DatasetHandle:
        self.connection.execute(
            "CREATE TABLE cache_info (cached_rows INTEGER NOT NULL, total_rows INTEGER, complete INTEGER NOT NULL)"
        )
        self.connection.execute(
            "INSERT INTO cache_info VALUES (?, ?, 1)", (self.row_order, self.row_order)
        )
        self.connection.commit()
        self.connection.close()
        variables = list(RESULT_VARIABLES)
        variables[3] = VariableMetadata("CONTROL", f"{control_label} (N={control_n:,})")
        variables[4] = VariableMetadata(
            "TREATMENT", f"{treatment_label} (N={treatment_n:,})"
        )
        marker = directory / "efficacy-categorical.tmp"
        marker.touch()
        return DatasetHandle(
            source.source_path.parent / "Efficacy Categorical Result",
            marker,
            self.database_path,
            DatasetMetadata(
                "Efficacy Categorical Result",
                self.row_order,
                tuple(variables),
                efficacy_categorical_drilldown_columns=(
                    "CONTROL",
                    "TREATMENT",
                    "DIFFERENCE",
                ),
            ),
            self.row_order,
            True,
            kind="efficacy_categorical",
            display_source=f"Efficacy Categorical result from {source.source_path}",
            configuration_path=configuration_path,
        )

    def abort(self, temp_manager: TempManager, directory: Path) -> None:
        self.connection.close()
        temp_manager.remove_dataset(directory)


__all__ = ["EfficacyCategoricalResultWriter", "ResultRow"]
