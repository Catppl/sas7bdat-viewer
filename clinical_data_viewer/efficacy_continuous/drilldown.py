from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from dataclasses import dataclass

from ..categorical.drilldown import (
    CategoricalQueryBuilder,
    _and,
    _exact_clause,
    _field,
    _missing_sql,
)
from ..domain import DatasetHandle
from ..filter_engine import quote_identifier
from .models import EfficacyContinuousConfig


@dataclass(frozen=True, slots=True)
class EfficacyContinuousCell:
    context_values: tuple[object, ...]
    cell_role: str
    treatment_role: str


def lookup_cell(
    result: DatasetHandle,
    result_source_row: int,
    column_name: str,
) -> EfficacyContinuousCell | None:
    with closing(
        sqlite3.connect(result.database_path.resolve().as_uri() + "?mode=ro", uri=True)
    ) as connection:
        row = connection.execute(
            "SELECT context_json, cell_role, treatment_role "
            "FROM efficacy_continuous_cell_map "
            "WHERE row_order = ? AND column_name = ?",
            (result_source_row, column_name),
        ).fetchone()
    if row is None or row[1] == "section":
        return None
    return EfficacyContinuousCell(tuple(json.loads(row[0])), row[1], row[2])


def build_cell_filter(
    source: DatasetHandle,
    config: EfficacyContinuousConfig,
    cell: EfficacyContinuousCell,
    *,
    subjects: bool = False,
) -> tuple[str, tuple[object, ...]]:
    clauses: list[tuple[str, tuple[object, ...]]] = []
    if config.compiled_filter.sql:
        clauses.append((config.compiled_filter.sql, config.compiled_filter.parameters))
    for name, value in zip(config.context_variables, cell.context_values):
        clauses.append(_exact_clause(_field(source.metadata, name), value))
    treatment = _field(source.metadata, config.treatment_variable)
    if cell.treatment_role == "control":
        clauses.append(_exact_clause(treatment, config.control_value))
    elif cell.treatment_role == "treatment":
        clauses.append(_exact_clause(treatment, config.treatment_value))
    else:
        clauses.append(
            (
                f"{quote_identifier(treatment.name)} IN (?, ?)",
                (config.control_value, config.treatment_value),
            )
        )
    outcome = _field(source.metadata, config.outcome_variable)
    clauses.append((_missing_sql(outcome.name, outcome.kind, missing=False), ()))
    if subjects:
        subject = _field(source.metadata, config.subject_variable)
        clauses.append((_missing_sql(subject.name, subject.kind, missing=False), ()))
    return _and(*clauses)


__all__ = [
    "CategoricalQueryBuilder",
    "EfficacyContinuousCell",
    "build_cell_filter",
    "lookup_cell",
]
