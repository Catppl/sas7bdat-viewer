#!/usr/bin/env python3
"""Produce a Viewer-side CSV for the SAS WHERE function fixture.

This validation-only probe reads the SAS-generated SAS7BDAT or XPT fixture and
evaluates the expressions from the SAS result CSV through the production
FilterEngine compiler and SQLite function registration.  It does not use SAS
values as expected results; the SAS CSV supplies only the stable case matrix
and source-row keys.  The independent comparator then compares both exports.
"""

from __future__ import annotations

import argparse
import codecs
import csv
import math
import sqlite3
import sys
from pathlib import Path

import pyreadstat

# Keep the validation script runnable directly from a checkout.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from clinical_data_viewer.domain import VariableMetadata
from clinical_data_viewer.filter_engine import FilterEngine
from clinical_data_viewer.sqlite_access import connect_attachment_workspace
from clinical_data_viewer.where_parser import FunctionOperand, parse_where

OUTPUT_COLUMNS = (
    "case_id",
    "source_row_id",
    "function_name",
    "expression",
    "result_kind",
    "result_character",
    "result_character_hex",
    "result_numeric",
    "source_lengthc",
    "source_lengthn",
    "source_missing",
    "source_hex",
)
RESULT_CHARACTER_WIDTH = 200


def _read_fixture(path: Path) -> tuple[dict[str, list[object]], object]:
    if path.suffix.casefold() == ".xpt":
        return pyreadstat.read_xport(str(path), output_format="dict")
    return pyreadstat.read_sas7bdat(str(path), output_format="dict", user_missing=True)


def _normalise(value: object) -> object:
    if value is None:
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    return value


def _row_key(value: object) -> str:
    value = _normalise(value)
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, str):
        try:
            numeric = float(value)
        except ValueError:
            pass
        else:
            if numeric.is_integer():
                return str(int(numeric))
    return str(value)


def _columns(data: dict[str, list[object]]) -> dict[str, str]:
    return {name.casefold(): name for name in data}


def _source_rows(
    data: dict[str, list[object]], column_names: dict[str, str]
) -> dict[str, tuple[object, object]]:
    row_id_column = column_names.get("source_row_id") or column_names.get("row_id")
    required = {"text", "value"}
    missing = required - set(column_names)
    if row_id_column is None:
        missing.add("source_row_id (or row_id for XPORT V5)")
    if missing:
        raise ValueError("Fixture is missing columns: " + ", ".join(sorted(missing)))
    rows: dict[str, tuple[object, object]] = {}
    for index, raw_id in enumerate(data[row_id_column]):
        key = _row_key(raw_id)
        if key in rows:
            raise ValueError(f"Fixture contains duplicate source_row_id: {key}")
        rows[key] = (
            _normalise(data[column_names["text"]][index]),
            _normalise(data[column_names["value"]][index]),
        )
    return rows


def _encoding(metadata: object) -> str:
    name = str(getattr(metadata, "file_encoding", "") or "utf-8")
    aliases = {"latin1": "iso-8859-1", "latin-1": "iso-8859-1"}
    name = aliases.get(name.casefold(), name)
    try:
        return codecs.lookup(name).name
    except LookupError as error:
        raise ValueError(f"Unsupported fixture encoding: {name}") from error


def _width(metadata: object, variable: str, fallback: int = 80) -> int:
    widths = getattr(metadata, "variable_storage_width", {}) or {}
    for name, value in widths.items():
        if name.casefold() == variable.casefold() and value:
            return int(value)
    return fallback


def _source_metadata(
    metadata: object, encoding: str
) -> tuple[tuple[VariableMetadata, ...], int]:
    text_width = _width(metadata, "text")
    value_width = _width(metadata, "value")
    # The synthetic fixture's source row id is numeric and the two function
    # inputs are fixed-width character values.  Widths are only used for the
    # independent source metadata columns in the output CSV.
    del encoding
    return (
        (
            VariableMetadata("SOURCE_ROW_ID", kind="numeric"),
            VariableMetadata("TEXT", kind="character", length=text_width),
            VariableMetadata("VALUE", kind="character", length=value_width),
        ),
        max(text_width, value_width),
    )


def _fixed_character(value: object, width: int) -> str:
    text = "" if value is None else str(value)
    return text.ljust(width)[:width]


def _result_text(value: object) -> str:
    # PROC EXPORT's CSV representation removes leading/trailing SAS blanks
    # from character fields.  The companion result_character_hex column keeps
    # the fixed-width result independently observable.
    return "" if value is None else str(value).strip(" ")


def _result_character_hex(value: object, encoding: str) -> str:
    raw_text = "" if value is None else str(value)
    return (
        _fixed_character(raw_text, RESULT_CHARACTER_WIDTH)
        .encode(encoding)
        .hex()
        .upper()
    )


def _result_number(value: object) -> str:
    if value is None:
        return ""
    number = float(value)
    if number.is_integer():
        return str(int(number))
    return format(number, ".15g")


def probe(sas_csv: Path, fixture: Path, output: Path) -> int:
    data, metadata = _read_fixture(fixture)
    names = _columns(data)
    rows = _source_rows(data, names)
    encoding = _encoding(metadata)
    variables, _max_width = _source_metadata(metadata, encoding)
    widths = {variable.name.casefold(): variable.length or 80 for variable in variables}
    engine = FilterEngine(variables)

    with sas_csv.open(newline="", encoding="utf-8-sig") as stream:
        source_cases = list(csv.DictReader(stream))
    if not source_cases:
        raise ValueError(f"{sas_csv} contains no result rows")
    missing = set(OUTPUT_COLUMNS) - set(source_cases[0])
    if missing:
        raise ValueError(f"{sas_csv} is missing columns: {', '.join(sorted(missing))}")

    connection = connect_attachment_workspace()
    try:
        connection.execute(
            'CREATE TABLE dataset ("SOURCE_ROW_ID" REAL, "TEXT" TEXT, "VALUE" TEXT)'
        )
        result: list[dict[str, str]] = []
        for case in source_cases:
            key = _row_key(case["source_row_id"])
            try:
                text, value = rows[key]
            except KeyError as error:
                raise ValueError(
                    f"SAS case references unknown source row: {key}"
                ) from error
            fixed_text = _fixed_character(text, widths["text"])
            fixed_value = _fixed_character(value, widths["value"])
            connection.execute("DELETE FROM dataset")
            connection.execute(
                "INSERT INTO dataset VALUES (?, ?, ?)",
                (float(key), fixed_text, fixed_value),
            )
            parsed = parse_where(f"{case['expression']} = 0")
            if not isinstance(parsed.left, FunctionOperand):
                raise TypeError(
                    f"Case is not a function expression: {case['expression']}"
                )
            sql, parameters, _metadata, _kind = engine._expression(parsed.left)
            actual = connection.execute(
                f"SELECT {sql} FROM dataset", parameters
            ).fetchone()[0]

            row = {column: case[column] for column in OUTPUT_COLUMNS}
            result_character = (
                _result_text(actual) if case["result_kind"] == "character" else ""
            )
            row.update(
                result_character=result_character,
                result_character_hex=(
                    _result_character_hex(actual, encoding)
                    if case["result_kind"] == "character"
                    else ""
                ),
                result_numeric=(
                    _result_number(actual) if case["result_kind"] == "numeric" else ""
                ),
                source_lengthc=str(widths["text"]),
                source_lengthn=str(len(fixed_text.rstrip(" "))),
                source_missing="1" if not fixed_text.strip() else "0",
                source_hex=fixed_text.encode(encoding).hex().upper(),
            )
            result.append(row)
    finally:
        connection.close()

    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=OUTPUT_COLUMNS)
        writer.writeheader()
        writer.writerows(result)
    print(f"Viewer rows: {len(result)}")
    return len(result)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sas", type=Path, required=True, help="SAS result CSV")
    parser.add_argument(
        "--fixture", type=Path, required=True, help="SAS7BDAT or XPT fixture"
    )
    parser.add_argument("--output", type=Path, required=True, help="Viewer result CSV")
    args = parser.parse_args()
    try:
        probe(args.sas, args.fixture, args.output)
    except (OSError, TypeError, ValueError, csv.Error, sqlite3.Error) as error:
        print(f"Probe failed: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
