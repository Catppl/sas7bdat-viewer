from __future__ import annotations

import json
import sqlite3
from contextlib import closing

from ..categorical.drilldown import _and, _field, _missing_sql
from ..domain import DatasetHandle, DatasetMetadata
from ..filter_engine import quote_identifier
from ..temp_manager import TempManager
from .drilldown import AeTableCell, build_cell_filter
from .engine import TOTAL_KEY, _key


class AeWorstGradeCell:
    def __init__(
        self,
        row_type,
        scope_type,
        soc,
        pt,
        rule_type,
        rule_rank,
        treatment,
    ) -> None:
        self.row_type = row_type
        self.scope_type = scope_type
        self.soc = soc
        self.pt = pt
        self.rule_type = rule_type
        self.rule_rank = rule_rank
        self.treatment = treatment


def lookup_cell(result: DatasetHandle, result_source_row: int, column_name: str):
    with closing(
        sqlite3.connect(result.database_path.resolve().as_uri() + "?mode=ro", uri=True)
    ) as connection:
        row = connection.execute(
            "SELECT row_type,scope_type,soc_json,pt_json,grade_rule_type,"
            "grade_rank,treatment_json FROM ae_worst_grade_cell_map "
            "WHERE result_row=? AND column_name=?",
            (result_source_row, column_name),
        ).fetchone()
    if row is None:
        return None
    return AeWorstGradeCell(
        row[0],
        row[1],
        json.loads(row[2]),
        json.loads(row[3]),
        row[4],
        row[5],
        None if row[6] is None else json.loads(row[6]),
    )


def _eligible_hierarchy_clauses(metadata, config, *, include_pt: bool):
    clauses = []
    if config.base.missing_policy_for("soc") == "exclude":
        variable = _field(metadata, config.base.soc_variable)
        clauses.append((_missing_sql(variable.name, variable.kind, missing=False), ()))
    if include_pt and config.base.missing_policy_for("pt") == "exclude":
        variable = _field(metadata, config.base.pt_variable)
        clauses.append((_missing_sql(variable.name, variable.kind, missing=False), ()))
    return clauses


def build_source_filter(metadata, config, cell, *, denominator: bool = False):
    base_cell = AeTableCell(cell.row_type, cell.soc, cell.pt, cell.treatment)
    sql, parameters = build_cell_filter(
        metadata, config.base, base_cell, denominator=denominator
    )
    if denominator:
        return sql, parameters
    extra = []
    if cell.rule_type is not None:
        extra.extend(
            _eligible_hierarchy_clauses(
                metadata, config, include_pt=cell.scope_type in {"overall", "soc"}
            )
        )
    elif cell.row_type == "any_soc":
        extra.extend(_eligible_hierarchy_clauses(metadata, config, include_pt=False))
    elif cell.row_type in {"any_pt", "soc_any_pt"}:
        extra.extend(_eligible_hierarchy_clauses(metadata, config, include_pt=True))
    return _and((sql, parameters), *extra)


def contributing_subjects(result: DatasetHandle, cell) -> frozenset[str]:
    if cell.rule_type is None:
        return frozenset()
    treatment_key = TOTAL_KEY if cell.treatment is None else _key(cell.treatment)
    soc_key = _key(cell.soc)
    pt_key = _key(cell.pt)
    with closing(
        sqlite3.connect(result.database_path.resolve().as_uri() + "?mode=ro", uri=True)
    ) as connection:
        rows = connection.execute(
            "SELECT subject_json,worst_type,worst_rank "
            "FROM ae_worst_grade_subject_scope "
            "WHERE treatment_json=? AND scope_type=? AND soc_json=? AND pt_json=?",
            (treatment_key, cell.scope_type, soc_key, pt_key),
        ).fetchall()
    subjects = set()
    for subject_key, worst_type, worst_rank in rows:
        matches = (
            (cell.rule_type == "fatal" and worst_type == "fatal")
            or (cell.rule_type == "missing" and worst_type == "missing")
            or (
                cell.rule_type == "exact"
                and worst_type == "ranked"
                and worst_rank == cell.rule_rank
            )
            or (
                cell.rule_type == "threshold"
                and (
                    worst_type == "fatal"
                    or (worst_type == "ranked" and worst_rank >= cell.rule_rank)
                )
            )
        )
        if matches:
            subjects.add(subject_key)
    return frozenset(subjects)


class AeWorstGradeQueryBuilder:
    def __init__(self, temp_manager: TempManager) -> None:
        self.temp_manager = temp_manager

    def run(
        self,
        source: DatasetHandle,
        where_sql: str,
        parameters: tuple[object, ...],
        title: str,
        *,
        eligible_subjects: frozenset[str] | None = None,
        subject_id_variable: str | None = None,
    ) -> DatasetHandle:
        directory = self.temp_manager.create_dataset_directory()
        database = directory / "dataset.sqlite"
        subject = _field(source.metadata, subject_id_variable or "USUBJID")
        variables = (subject,) if subject_id_variable else source.metadata.variables
        definitions = ", ".join(
            f"{quote_identifier(variable.name)} "
            f"{'REAL' if variable.kind == 'numeric' else 'TEXT'}"
            for variable in variables
        )
        target = None
        try:
            target = sqlite3.connect(database)
            target.execute(
                "CREATE TABLE dataset (_source_row INTEGER PRIMARY KEY, "
                + definitions
                + ")"
            )
            source_uri = source.database_path.resolve().as_uri() + "?mode=ro"
            columns = [variable.name for variable in source.metadata.variables]
            selected = [subject.name] if subject_id_variable else columns
            subject_index = columns.index(subject.name)
            insert = "INSERT INTO dataset VALUES (" + ",".join(
                "?" for _ in range(len(selected) + 1)
            ) + ")"
            seen = set()
            row_count = 0
            where = f" WHERE {where_sql}" if where_sql else ""
            select_sql = (
                "SELECT _source_row, "
                + ",".join(quote_identifier(name) for name in columns)
                + f" FROM dataset{where} ORDER BY _source_row"
            )
            with closing(sqlite3.connect(source_uri, uri=True)) as connection:
                for row in connection.execute(select_sql, parameters):
                    source_row, values = row[0], row[1:]
                    subject_key = _key(values[subject_index])
                    if eligible_subjects is not None and subject_key not in eligible_subjects:
                        continue
                    if subject_id_variable:
                        if subject_key in seen:
                            continue
                        seen.add(subject_key)
                        output = (source_row, values[subject_index])
                    else:
                        output = (source_row, *values)
                    target.execute(insert, output)
                    row_count += 1
            target.execute(
                "CREATE TABLE cache_info "
                "(cached_rows INTEGER,total_rows INTEGER,complete INTEGER)"
            )
            target.execute("INSERT INTO cache_info VALUES (?,?,1)", (row_count, row_count))
            target.commit()
            target.close()
            target = None
            marker = directory / "ae-worst-grade-query.tmp"
            marker.touch()
            return DatasetHandle(
                source.source_path.parent / f"{title}.query",
                marker,
                database,
                DatasetMetadata(title, row_count, variables),
                row_count,
                True,
                kind="query",
                display_source=f"AE Worst Grade drill-down from {source.source_path}",
            )
        except BaseException:
            if target is not None:
                target.close()
            self.temp_manager.remove_dataset(directory)
            raise


__all__ = [
    "AeWorstGradeCell",
    "AeWorstGradeQueryBuilder",
    "build_source_filter",
    "contributing_subjects",
    "lookup_cell",
]
