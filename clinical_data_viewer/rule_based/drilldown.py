from __future__ import annotations

import json
from dataclasses import dataclass

from ..categorical.drilldown import (
    CategoricalQueryBuilder,
)
from ..domain import DatasetHandle, DatasetMetadata
from .models import RuleBasedConfig, RuleBasedRow
from .scope import (
    RuleBasedScope,
    build_denominator_scope,
    build_numerator_scope,
    render_scope,
)


@dataclass(frozen=True, slots=True)
class RuleBasedCell:
    row_id: str
    treatment: object | None


def build_cell_scope(
    metadata: DatasetMetadata,
    config: RuleBasedConfig,
    row: RuleBasedRow,
    treatment_value: object | None,
    *,
    denominator: bool = False,
    population: bool = False,
) -> RuleBasedScope:
    """Build the single semantic scope for one Rule-Based drill-down click."""

    if population:
        if not denominator:
            raise ValueError("Population Rule-Based scope must be a denominator.")
        return build_denominator_scope(
            metadata, config, treatment_value, population=True
        )
    return (
        build_denominator_scope(metadata, config, treatment_value)
        if denominator
        else build_numerator_scope(metadata, config, row, treatment_value)
    )


def lookup_cell(
    result: DatasetHandle, result_source_row: int, column_name: str
) -> RuleBasedCell | None:
    import sqlite3
    from contextlib import closing

    with closing(
        sqlite3.connect(result.database_path.resolve().as_uri() + "?mode=ro", uri=True)
    ) as connection:
        row = connection.execute(
            "SELECT row_id, treatment_json FROM rule_based_cell_map "
            "WHERE result_row = ? AND column_name = ?",
            (result_source_row, column_name),
        ).fetchone()
    if row is None:
        return None
    return RuleBasedCell(row[0], json.loads(row[1]))


def build_cell_filter(
    metadata: DatasetMetadata,
    config: RuleBasedConfig,
    row: RuleBasedRow,
    treatment_value: object | None,
    *,
    denominator: bool = False,
) -> tuple[str, tuple[object, ...]]:
    rendered = render_scope(
        build_cell_scope(
            metadata, config, row, treatment_value, denominator=denominator
        )
    )
    return rendered.sql, rendered.parameters


def build_population_cell_filter(
    metadata: DatasetMetadata,
    config: RuleBasedConfig,
    row: RuleBasedRow,
    treatment_value: object | None,
) -> tuple[str, tuple[object, ...]]:
    rendered = render_scope(
        build_cell_scope(
            metadata,
            config,
            row,
            treatment_value,
            denominator=True,
            population=True,
        )
    )
    return rendered.sql, rendered.parameters


__all__ = [
    "CategoricalQueryBuilder",
    "RuleBasedCell",
    "build_cell_filter",
    "build_cell_scope",
    "build_population_cell_filter",
    "lookup_cell",
]
