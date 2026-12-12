from __future__ import annotations

import json
import sqlite3
from contextlib import closing

from ..domain import DatasetHandle
from .conditions import (
    build_ae_drilldown_condition,
    render_display,
    render_sqlite,
)


class AeTableCell:
    def __init__(self, row_type, soc, pt, treatment):
        self.row_type, self.soc, self.pt, self.treatment = row_type, soc, pt, treatment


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
    condition = build_ae_drilldown_condition(
        metadata, config, cell, denominator=denominator
    )
    return render_sqlite(condition.row_predicate)


def build_cell_where_text(metadata, config, cell, *, denominator=False) -> str:
    """Build the readable provenance WHERE shown on an AE drill-down tab."""
    condition = build_ae_drilldown_condition(
        metadata, config, cell, denominator=denominator
    )
    return render_display(condition)


__all__ = [
    "AeTableCell",
    "build_cell_filter",
    "build_cell_where_text",
    "lookup_cell",
]
