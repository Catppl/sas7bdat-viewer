from __future__ import annotations

import json
import math
import sqlite3
from contextlib import closing

from ..categorical.drilldown import _and, _exact_clause, _field, _missing_sql
from ..domain import DatasetHandle
from ..filter_engine import quote_identifier


class AeTableCell:
    def __init__(self, row_type, soc, pt, treatment):
        self.row_type, self.soc, self.pt, self.treatment = row_type, soc, pt, treatment


def _hierarchy_clause(metadata, variable_name: str, value: object, config):
    """Match the engine's merged Uncoded level back to source values."""
    variable = _field(metadata, variable_name)
    level = (
        "soc" if variable_name.casefold() == config.soc_variable.casefold() else "pt"
    )
    if config.missing_policy_for(level) == "uncoded" and value == "Uncoded":
        # The engine maps missing and the literal value Uncoded to one level.
        return (
            f"({_missing_sql(variable.name, variable.kind, missing=True)} OR {quote_identifier(variable.name)} = ?)",
            ("Uncoded",),
        )
    return _exact_clause(variable, value)


def lookup_cell(result: DatasetHandle, result_source_row: int, column_name: str):
    with closing(
        sqlite3.connect(result.database_path.resolve().as_uri() + "?mode=ro", uri=True)
    ) as conn:
        row = conn.execute(
            "SELECT row_type,soc_json,pt_json,treatment_json FROM ae_table_cell_map WHERE result_row=? AND column_name=?",
            (result_source_row, column_name),
        ).fetchone()
    if row is None:
        return None
    return AeTableCell(
        row[0],
        json.loads(row[1]),
        json.loads(row[2]),
        None if row[3] is None else json.loads(row[3]),
    )


def build_cell_filter(metadata, config, cell, *, denominator=False):
    clauses = []
    if denominator and config.denominator.type == "population":
        clauses.append(
            (
                config.denominator.population_filter.sql,
                config.denominator.population_filter.parameters,
            )
        )
    else:
        clauses.append((config.dataset_filter.sql, config.dataset_filter.parameters))
    subject = _field(metadata, config.subject_id_variable)
    clauses.append((_missing_sql(subject.name, subject.kind, missing=False), ()))
    if cell.treatment is not None:
        treatment_variable = (
            config.denominator.population_treatment_variable
            or config.treatment_variable
            if denominator and config.denominator.type == "population"
            else config.treatment_variable
        )
        clauses.append(
            _exact_clause(_field(metadata, treatment_variable), cell.treatment)
        )
    # Denominator subjects represent the denominator universe for the whole
    # table.  SOC/PT are numerator-only row constraints and must never leak
    # into denominator drill-downs (the population dataset may not even have
    # those variables).
    if not denominator:
        if cell.soc is not None:
            clauses.append(
                _hierarchy_clause(metadata, config.soc_variable, cell.soc, config)
            )
        if cell.pt is not None:
            clauses.append(
                _hierarchy_clause(metadata, config.pt_variable, cell.pt, config)
            )
    return _and(*clauses)


def _literal(value: object, variable) -> str:
    if variable.kind == "character":
        return '"' + str(value).replace('"', '""') + '"'
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{variable.name} requires a numeric value.")
    numeric = float(value)
    if not math.isfinite(numeric):
        raise ValueError(f"{variable.name} requires a finite value.")
    return format(numeric, ".15g")


def _missing_text(variable, *, missing: bool) -> str:
    return f"{'missing' if missing else 'not missing'}({variable.name})"


def _hierarchy_text(metadata, variable_name: str, value: object, config) -> str:
    variable = _field(metadata, variable_name)
    level = (
        "soc" if variable_name.casefold() == config.soc_variable.casefold() else "pt"
    )
    if config.missing_policy_for(level) == "uncoded" and value == "Uncoded":
        return (
            f"({_missing_text(variable, missing=True)} or "
            f"{variable.name} = {_literal(value, variable)})"
        )
    return f"{variable.name} = {_literal(value, variable)}"


def build_cell_where_text(metadata, config, cell, *, denominator=False) -> str:
    """Build the readable provenance WHERE shown on an AE drill-down tab."""
    clauses: list[str] = []
    filter_text = (
        config.denominator.population_filter_text
        if denominator and config.denominator.type == "population"
        else config.dataset_filter_text
    )
    if filter_text.strip():
        clauses.append(f"({filter_text.strip()})")

    subject = _field(metadata, config.subject_id_variable)
    clauses.append(_missing_text(subject, missing=False))

    if cell.treatment is not None:
        treatment_name = (
            config.denominator.population_treatment_variable
            or config.treatment_variable
            if denominator and config.denominator.type == "population"
            else config.treatment_variable
        )
        treatment = _field(metadata, treatment_name)
        clauses.append(f"{treatment.name} = {_literal(cell.treatment, treatment)}")

    if not denominator:
        if cell.soc is not None:
            clauses.append(
                _hierarchy_text(metadata, config.soc_variable, cell.soc, config)
            )
        if cell.pt is not None:
            clauses.append(
                _hierarchy_text(metadata, config.pt_variable, cell.pt, config)
            )
    return " and ".join(clauses)


__all__ = [
    "AeTableCell",
    "build_cell_filter",
    "build_cell_where_text",
    "lookup_cell",
]
