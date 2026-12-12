from __future__ import annotations

import json
import sqlite3
from contextlib import closing

from ..categorical.drilldown import _field
from ..domain import DatasetHandle, DatasetMetadata
from ..filter_engine import quote_identifier
from ..temp_manager import TempManager
from .conditions import (
    AeDrilldownCondition,
    DerivedWorstGradeSubjectScope,
    WorstGradeScopeInput,
    build_ae_drilldown_condition,
    render_sqlite,
)
from .drilldown import AeTableCell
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


def build_worst_grade_condition(
    metadata, config, cell, *, denominator: bool = False
) -> AeDrilldownCondition:
    base_cell = AeTableCell(cell.row_type, cell.soc, cell.pt, cell.treatment)
    return build_ae_drilldown_condition(
        metadata,
        config.base,
        base_cell,
        denominator=denominator,
        worst_grade_context=WorstGradeScopeInput.from_cell(cell),
    )


def build_source_filter(metadata, config, cell, *, denominator: bool = False):
    """Compatibility wrapper for the existing SQL-only Worst Grade callers."""
    condition = build_worst_grade_condition(
        metadata, config, cell, denominator=denominator
    )
    return render_sqlite(condition.row_predicate)


def contributing_subjects(
    result: DatasetHandle, scope: DerivedWorstGradeSubjectScope
) -> frozenset[str]:
    if scope.rule_type is None:
        return frozenset()
    treatment_key = TOTAL_KEY if scope.treatment is None else _key(scope.treatment)
    soc_key = _key(scope.soc)
    pt_key = _key(scope.pt)
    with closing(
        sqlite3.connect(result.database_path.resolve().as_uri() + "?mode=ro", uri=True)
    ) as connection:
        rows = connection.execute(
            "SELECT subject_json,worst_type,worst_rank "
            "FROM ae_worst_grade_subject_scope "
            "WHERE treatment_json=? AND scope_type=? AND soc_json=? AND pt_json=?",
            (treatment_key, scope.scope_type, soc_key, pt_key),
        ).fetchall()
    subjects = set()
    for subject_key, worst_type, worst_rank in rows:
        matches = (
            (scope.rule_type == "fatal" and worst_type == "fatal")
            or (scope.rule_type == "missing" and worst_type == "missing")
            or (
                scope.rule_type == "exact"
                and worst_type == "ranked"
                and worst_rank == scope.rule_rank
            )
            or (
                scope.rule_type == "threshold"
                and (
                    worst_type == "fatal"
                    or (worst_type == "ranked" and worst_rank >= scope.rule_rank)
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
            insert = (
                "INSERT INTO dataset VALUES ("
                + ",".join("?" for _ in range(len(selected) + 1))
                + ")"
            )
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
                    if (
                        eligible_subjects is not None
                        and subject_key not in eligible_subjects
                    ):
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
            target.execute(
                "INSERT INTO cache_info VALUES (?,?,1)", (row_count, row_count)
            )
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
    "build_worst_grade_condition",
    "contributing_subjects",
    "lookup_cell",
]
