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
    item: str
    context: str
    statistic: str
    control: str
    treatment: str
    difference: str
    context_values: tuple[object, ...]
    control_role: str = "group"
    treatment_role: str = "group"
    difference_role: str = "difference"


class EfficacyContinuousResultWriter:
    def __init__(self, database_path: Path) -> None:
        self.database_path = database_path
        self.connection = sqlite3.connect(database_path)
        self.connection.execute(
            "CREATE TABLE dataset ("
            "_source_row INTEGER PRIMARY KEY, ITEM TEXT, CONTEXT TEXT, "
            "STATISTIC TEXT, CONTROL TEXT, TREATMENT TEXT, DIFFERENCE TEXT)"
        )
        self.connection.execute(
            "CREATE TABLE efficacy_continuous_long ("
            "row_order INTEGER, item TEXT, context TEXT, statistic TEXT, "
            "column_name TEXT, display_value TEXT)"
        )
        self.connection.execute(
            "CREATE TABLE efficacy_continuous_cell_map ("
            "row_order INTEGER, column_name TEXT, cell_role TEXT, "
            "context_json TEXT, treatment_role TEXT)"
        )
        self.connection.execute(
            "CREATE TABLE efficacy_continuous_diagnostics ("
            "context_json TEXT, group_role TEXT, subject_n INTEGER, "
            "shapiro_p REAL, variance_equality_p REAL, method TEXT)"
        )
        self.connection.execute(
            "CREATE TABLE efficacy_continuous_exclusions ("
            "reason TEXT PRIMARY KEY, excluded_rows INTEGER)"
        )
        self.row_order = 0

    def add_row(self, row: ResultRow) -> None:
        self.row_order += 1
        values = (
            row.item,
            row.context,
            row.statistic,
            row.control,
            row.treatment,
            row.difference,
        )
        self.connection.execute(
            "INSERT INTO dataset VALUES (?, ?, ?, ?, ?, ?, ?)",
            (self.row_order, *values),
        )
        context_json = json.dumps(
            row.context_values, ensure_ascii=False, separators=(",", ":")
        )
        for column_name, display_value, cell_role, treatment_role in (
            ("CONTROL", row.control, row.control_role, "control"),
            ("TREATMENT", row.treatment, row.treatment_role, "treatment"),
            ("DIFFERENCE", row.difference, row.difference_role, "both"),
        ):
            self.connection.execute(
                "INSERT INTO efficacy_continuous_long VALUES (?, ?, ?, ?, ?, ?)",
                (
                    self.row_order,
                    row.item,
                    row.context,
                    row.statistic,
                    column_name,
                    display_value,
                ),
            )
            self.connection.execute(
                "INSERT INTO efficacy_continuous_cell_map VALUES (?, ?, ?, ?, ?)",
                (
                    self.row_order,
                    column_name,
                    cell_role,
                    context_json,
                    treatment_role,
                ),
            )

    def add_diagnostic(
        self,
        context_values: tuple[object, ...],
        group_role: str,
        subject_n: int,
        shapiro_p: float | None,
        variance_equality_p: float | None,
        method: str,
    ) -> None:
        self.connection.execute(
            "INSERT INTO efficacy_continuous_diagnostics VALUES (?, ?, ?, ?, ?, ?)",
            (
                json.dumps(context_values, ensure_ascii=False, separators=(",", ":")),
                group_role,
                subject_n,
                shapiro_p,
                variance_equality_p,
                method,
            ),
        )

    def add_exclusion_summary(self, missing_context_rows: int) -> None:
        self.connection.execute(
            "INSERT INTO efficacy_continuous_exclusions VALUES (?, ?)",
            ("missing_context", missing_context_rows),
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
            "INSERT INTO cache_info VALUES (?, ?, 1)",
            (self.row_order, self.row_order),
        )
        self.connection.commit()
        self.connection.close()
        variables = list(RESULT_VARIABLES)
        variables[3] = VariableMetadata("CONTROL", f"{control_label} (N={control_n:,})")
        variables[4] = VariableMetadata(
            "TREATMENT", f"{treatment_label} (N={treatment_n:,})"
        )
        marker = directory / "efficacy-continuous.tmp"
        marker.touch()
        return DatasetHandle(
            source.source_path.parent / "Efficacy Continuous Result",
            marker,
            self.database_path,
            DatasetMetadata(
                "Efficacy Continuous Result",
                self.row_order,
                tuple(variables),
                efficacy_continuous_drilldown_columns=(
                    "CONTROL",
                    "TREATMENT",
                    "DIFFERENCE",
                ),
            ),
            self.row_order,
            True,
            kind="efficacy_continuous",
            display_source=f"Efficacy Continuous result from {source.source_path}",
            configuration_path=configuration_path,
        )

    def abort(self, temp_manager: TempManager, directory: Path) -> None:
        self.connection.close()
        temp_manager.remove_dataset(directory)


__all__ = ["EfficacyContinuousResultWriter", "ResultRow"]
