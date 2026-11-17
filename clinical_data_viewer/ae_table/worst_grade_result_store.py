from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from ..domain import DatasetHandle, DatasetMetadata, VariableMetadata
from ..filter_engine import quote_identifier


def _format(freq: int, denom: int, digits: int) -> str:
    if not denom:
        return "0 (—)"
    pct = (Decimal(freq) * 100 / Decimal(denom)).quantize(
        Decimal(1).scaleb(-digits), rounding=ROUND_HALF_UP
    )
    return f"{freq} ({pct:.{digits}f})"


class AeWorstGradeResultWriter:
    def __init__(self, database_path: Path, levels, config) -> None:
        self.database_path = database_path
        self.config = config
        self.levels = levels
        self.treatment_columns = [
            (key, f"TRT_{index}", label)
            for index, (key, _raw, label) in enumerate(levels, 1)
        ]
        if config.base.include_total:
            self.treatment_columns.append((None, "TOTAL", "Total"))
        self.variables = (
            VariableMetadata("ITEM", "Item / Level", "character"),
        ) + tuple(
            VariableMetadata(column, f"{label} n (%)", "character")
            for _key, column, label in self.treatment_columns
        )
        self.connection = sqlite3.connect(database_path)
        definitions = ", ".join(
            f"{quote_identifier(variable.name)} TEXT" for variable in self.variables
        )
        self.connection.execute(
            f"CREATE TABLE dataset (_source_row INTEGER PRIMARY KEY, {definitions})"
        )
        self.connection.execute(
            "CREATE TABLE ae_worst_grade_cell_map ("
            "result_row INTEGER NOT NULL, column_name TEXT NOT NULL, "
            "row_type TEXT NOT NULL, scope_type TEXT NOT NULL, "
            "soc_json TEXT, pt_json TEXT, grade_rule_type TEXT, grade_rank INTEGER, "
            "treatment_json TEXT, PRIMARY KEY(result_row, column_name))"
        )
        self.connection.execute(
            "CREATE TABLE ae_worst_grade_long ("
            "row_order INTEGER, trt_order INTEGER, row_type TEXT, scope_type TEXT, "
            "soc_json TEXT, pt_json TEXT, grade_rule_type TEXT, grade_rank INTEGER, "
            "item TEXT, indent INTEGER, trt_json TEXT, freq INTEGER, denom INTEGER, "
            "pct REAL, dataset_filter TEXT, denominator_type TEXT, count_type TEXT, "
            "count_variable TEXT)"
        )
        self.connection.execute(
            "CREATE TABLE ae_worst_grade_subject_scope ("
            "treatment_json TEXT, scope_type TEXT, soc_json TEXT, pt_json TEXT, "
            "subject_json TEXT, worst_type TEXT, worst_rank INTEGER, "
            "PRIMARY KEY(treatment_json, scope_type, soc_json, pt_json, subject_json))"
        )
        self.row_count = 0

    def add_subject_scope_rows(self, rows) -> None:
        self.connection.executemany(
            "INSERT OR REPLACE INTO ae_worst_grade_subject_scope VALUES (?,?,?,?,?,?,?)",
            rows,
        )

    def add_row(self, row, counts, denom) -> None:
        values = ["\u00a0" * (row["indent"] * 4) + row["item"]]
        for key, _column, _label in self.treatment_columns:
            count_key = "__ae_total__" if key is None else key
            frequency = len(counts.get(count_key, ()))
            denominator = denom.get(count_key, 0)
            values.append(
                _format(frequency, denominator, self.config.base.percent_digits)
            )
        columns = [variable.name for variable in self.variables]
        self.connection.execute(
            f"INSERT INTO dataset ({','.join(quote_identifier(column) for column in columns)}) "
            f"VALUES ({','.join('?' for _ in columns)})",
            values,
        )
        self.row_count += 1
        for trt_order, (key, column, _label) in enumerate(
            self.treatment_columns, 1
        ):
            count_key = "__ae_total__" if key is None else key
            frequency = len(counts.get(count_key, ()))
            denominator = denom.get(count_key, 0)
            treatment_json = None if key is None else key
            grade_rule = row.get("grade_rule") or {}
            common = (
                self.row_count,
                trt_order,
                row["row_type"],
                row["scope_type"],
                json.dumps(row.get("soc"), ensure_ascii=False),
                json.dumps(row.get("pt"), ensure_ascii=False),
                grade_rule.get("type"),
                grade_rule.get("rank"),
                row["item"],
                row["indent"],
                treatment_json,
                frequency,
                denominator,
                frequency * 100.0 / denominator if denominator else None,
                self.config.base.dataset_filter_text,
                self.config.base.denominator.type,
                "distinct",
                "USUBJID",
            )
            self.connection.execute(
                "INSERT INTO ae_worst_grade_cell_map VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    self.row_count,
                    column,
                    row["row_type"],
                    row["scope_type"],
                    json.dumps(row.get("soc"), ensure_ascii=False),
                    json.dumps(row.get("pt"), ensure_ascii=False),
                    grade_rule.get("type"),
                    grade_rule.get("rank"),
                    treatment_json,
                ),
            )
            self.connection.execute(
                "INSERT INTO ae_worst_grade_long VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                common,
            )

    def finish(self, directory: Path, source: DatasetHandle) -> DatasetHandle:
        self.connection.execute(
            "CREATE TABLE cache_info (cached_rows INTEGER,total_rows INTEGER,complete INTEGER)"
        )
        self.connection.execute(
            "INSERT INTO cache_info VALUES (?,?,1)",
            (self.row_count, self.row_count),
        )
        self.connection.commit()
        self.connection.close()
        marker = directory / "ae-worst-grade-result.tmp"
        marker.touch()
        return DatasetHandle(
            source.source_path.parent / f"AE Worst Grade - {source.metadata.name}",
            marker,
            self.database_path,
            DatasetMetadata(
                f"AE Worst Grade - {source.metadata.name}",
                self.row_count,
                self.variables,
                display_column_names=tuple(
                    (
                        variable.name,
                        "Item / Level"
                        if variable.name == "ITEM"
                        else variable.label,
                    )
                    for variable in self.variables
                ),
                categorical_item_level_column="ITEM",
            ),
            self.row_count,
            True,
            kind="ae_table",
            display_source=f"AE Worst Grade from {source.source_path}",
        )

    def abort(self, manager, directory: Path) -> None:
        self.connection.close()
        manager.remove_dataset(directory)


class AeWorstGradeLongResultBuilder:
    def __init__(self, temp_manager) -> None:
        self.temp_manager = temp_manager

    def run(self, result: DatasetHandle, source: DatasetHandle) -> DatasetHandle:
        directory = self.temp_manager.create_dataset_directory()
        database = directory / "dataset.sqlite"
        names = (
            "ROW_ORDER",
            "TRT_ORDER",
            "ROW_TYPE",
            "SCOPE_TYPE",
            "SOC",
            "PT",
            "GRADE_RULE_TYPE",
            "GRADE_RANK",
            "ITEM",
            "INDENT",
            "TRT",
            "FREQ",
            "DENOM",
            "PCT",
            "DATASET_FILTER",
            "DENOMINATOR_TYPE",
            "COUNT_TYPE",
            "COUNT_VARIABLE",
        )
        numeric = {
            "ROW_ORDER",
            "TRT_ORDER",
            "GRADE_RANK",
            "INDENT",
            "FREQ",
            "DENOM",
            "PCT",
        }
        variables = tuple(
            VariableMetadata(
                name,
                name.replace("_", " ").title(),
                "numeric" if name in numeric else "character",
            )
            for name in names
        )
        try:
            with (
                closing(sqlite3.connect(database)) as target,
                closing(
                    sqlite3.connect(
                        result.database_path.resolve().as_uri() + "?mode=ro",
                        uri=True,
                    )
                ) as source_connection,
            ):
                target.execute(
                    "CREATE TABLE dataset (_source_row INTEGER PRIMARY KEY, "
                    + ",".join(
                        f"{quote_identifier(variable.name)} "
                        f"{'REAL' if variable.kind == 'numeric' else 'TEXT'}"
                        for variable in variables
                    )
                    + ")"
                )
                rows = source_connection.execute(
                    "SELECT row_order,trt_order,row_type,scope_type,soc_json,pt_json,"
                    "grade_rule_type,grade_rank,item,indent,trt_json,freq,denom,pct,"
                    "dataset_filter,denominator_type,count_type,count_variable "
                    "FROM ae_worst_grade_long ORDER BY row_order,trt_order"
                ).fetchall()
                for row in rows:
                    values = list(row)
                    values[4] = None if values[4] == "null" else str(json.loads(values[4]))
                    values[5] = None if values[5] == "null" else str(json.loads(values[5]))
                    values[10] = "Total" if values[10] is None else str(json.loads(values[10]))
                    target.execute(
                        "INSERT INTO dataset VALUES ("
                        + ",".join("?" for _ in range(len(values) + 1))
                        + ")",
                        [None, *values],
                    )
                target.execute(
                    "CREATE TABLE cache_info (cached_rows INTEGER,total_rows INTEGER,complete INTEGER)"
                )
                target.execute(
                    "INSERT INTO cache_info VALUES (?,?,1)", (len(rows), len(rows))
                )
                target.commit()
            marker = directory / "ae-worst-grade-long-result.tmp"
            marker.touch()
            return DatasetHandle(
                source.source_path.parent / "AE Worst Grade Long Result",
                marker,
                database,
                DatasetMetadata("AE Worst Grade Long Result", len(rows), variables),
                len(rows),
                True,
                kind="ae_table_long",
                display_source=f"AE Worst Grade long result from {source.source_path}",
            )
        except BaseException:
            self.temp_manager.remove_dataset(directory)
            raise


__all__ = ["AeWorstGradeLongResultBuilder", "AeWorstGradeResultWriter"]
