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
from .models import EfficacyCategoricalConfig


@dataclass(frozen=True, slots=True)
class EfficacyCategoricalCell:
    block_id: str
    cell_role: str
    context_values: tuple[object, ...]
    level_values: tuple[object, ...]
    treatment_role: str


def lookup_header(result: DatasetHandle, column_name: str) -> str | None:
    with closing(
        sqlite3.connect(result.database_path.resolve().as_uri() + "?mode=ro", uri=True)
    ) as connection:
        row = connection.execute(
            "SELECT treatment_role FROM efficacy_categorical_header_map "
            "WHERE column_name = ?",
            (column_name,),
        ).fetchone()
    return None if row is None else str(row[0])


def build_header_filter(
    population: DatasetHandle,
    config: EfficacyCategoricalConfig,
    treatment_role: str,
) -> tuple[str, tuple[object, ...]]:
    clauses: list[tuple[str, tuple[object, ...]]] = []
    if config.population_filter.sql:
        clauses.append(
            (config.population_filter.sql, config.population_filter.parameters)
        )
    treatment_name = config.population_treatment_variable or config.treatment_variable
    treatment = _field(population.metadata, treatment_name)
    if treatment_role == "control":
        clauses.append(_exact_clause(treatment, config.control_value))
    elif treatment_role == "treatment":
        clauses.append(_exact_clause(treatment, config.treatment_value))
    else:
        raise ValueError(f"Unknown treatment role {treatment_role!r}.")
    return _and(*clauses)


def lookup_cell(
    result: DatasetHandle,
    result_source_row: int,
    column_name: str,
) -> EfficacyCategoricalCell | None:
    with closing(
        sqlite3.connect(result.database_path.resolve().as_uri() + "?mode=ro", uri=True)
    ) as connection:
        row = connection.execute(
            "SELECT block_id, cell_role, context_json, level_json, treatment_role "
            "FROM efficacy_categorical_cell_map WHERE row_order = ? AND column_name = ?",
            (result_source_row, column_name),
        ).fetchone()
    if row is None or row[1] in {"section", "blank"}:
        return None
    return EfficacyCategoricalCell(
        row[0], row[1], tuple(json.loads(row[2])), tuple(json.loads(row[3])), row[4]
    )


def build_cell_filter(
    source: DatasetHandle,
    config: EfficacyCategoricalConfig,
    cell: EfficacyCategoricalCell,
) -> tuple[str, tuple[object, ...]]:
    block = next(value for value in config.blocks if value.block_id == cell.block_id)
    clauses: list[tuple[str, tuple[object, ...]]] = []
    if config.compiled_filter.sql:
        clauses.append((config.compiled_filter.sql, config.compiled_filter.parameters))
    for name, value in zip(block.context_variables, cell.context_values):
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
    outcome = _field(source.metadata, block.outcome_variable)
    clauses.append((_missing_sql(outcome.name, outcome.kind, missing=False), ()))
    if cell.cell_role in {"level", "event"} and cell.level_values:
        placeholders = ", ".join("?" for _ in cell.level_values)
        clauses.append(
            (
                f"{quote_identifier(outcome.name)} IN ({placeholders})",
                tuple(cell.level_values),
            )
        )
    if cell.cell_role == "model":
        for name in block.strata_variables:
            variable = _field(source.metadata, name)
            clauses.append(
                (_missing_sql(variable.name, variable.kind, missing=False), ())
            )
        if block.include_interaction and block.interaction_variable:
            variable = _field(source.metadata, block.interaction_variable)
            clauses.append(
                (_missing_sql(variable.name, variable.kind, missing=False), ())
            )
    return _and(*clauses)


__all__ = [
    "CategoricalQueryBuilder",
    "EfficacyCategoricalCell",
    "build_cell_filter",
    "build_header_filter",
    "lookup_cell",
    "lookup_header",
]
