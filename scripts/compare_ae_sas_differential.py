#!/usr/bin/env python3
"""Compare a Base SAS AE output with a prepared Python reference result."""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path


def _read(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        if not reader.fieldnames:
            raise ValueError(f"{path} has no CSV header")
        names = [name.casefold() for name in reader.fieldnames]
        if len(names) != len(set(names)):
            raise ValueError(f"{path} has duplicate CSV columns")
        rows = []
        for row in reader:
            rows.append({name.casefold(): value or "" for name, value in row.items()})
    return names, rows


def _value(value: str) -> str:
    return value.replace("\u00a0", " ").rstrip()


def _compare_results(
    expected: Path, actual: Path, failures: list[dict[str, str]]
) -> None:
    expected_columns, expected_rows = _read(expected)
    actual_columns, actual_rows = _read(actual)
    if expected_columns != actual_columns:
        failures.append(
            {
                "artifact": "result",
                "row": "header",
                "field": "columns",
                "expected": repr(expected_columns),
                "actual": repr(actual_columns),
            }
        )
    if len(expected_rows) != len(actual_rows):
        failures.append(
            {
                "artifact": "result",
                "row": "count",
                "field": "rows",
                "expected": str(len(expected_rows)),
                "actual": str(len(actual_rows)),
            }
        )
    for row_number, (expected_row, actual_row) in enumerate(
        zip(expected_rows, actual_rows, strict=False), start=1
    ):
        for column in expected_columns:
            if _value(expected_row.get(column, "")) != _value(
                actual_row.get(column, "")
            ):
                failures.append(
                    {
                        "artifact": "result",
                        "row": str(row_number),
                        "field": column,
                        "expected": expected_row.get(column, ""),
                        "actual": actual_row.get(column, ""),
                    }
                )


def _compare_columns(
    expected: Path, actual: Path, failures: list[dict[str, str]]
) -> None:
    expected_columns, expected_rows = _read(expected)
    actual_columns, actual_rows = _read(actual)
    required = ["varnum", "name", "label"]
    if expected_columns != required or actual_columns != required:
        failures.append(
            {
                "artifact": "columns",
                "row": "header",
                "field": "columns",
                "expected": repr(required),
                "actual": f"{expected_columns!r} / {actual_columns!r}",
            }
        )
    for row_number, (expected_row, actual_row) in enumerate(
        zip(expected_rows, actual_rows, strict=False), start=1
    ):
        for field in required:
            if _value(expected_row.get(field, "")) != _value(actual_row.get(field, "")):
                failures.append(
                    {
                        "artifact": "columns",
                        "row": str(row_number),
                        "field": field,
                        "expected": expected_row.get(field, ""),
                        "actual": actual_row.get(field, ""),
                    }
                )
    if len(expected_rows) != len(actual_rows):
        failures.append(
            {
                "artifact": "columns",
                "row": "count",
                "field": "rows",
                "expected": str(len(expected_rows)),
                "actual": str(len(actual_rows)),
            }
        )


def compare(
    expected: Path,
    actual: Path,
    expected_columns: Path,
    actual_columns: Path,
    failures_path: Path,
) -> int:
    failures: list[dict[str, str]] = []
    _compare_results(expected, actual, failures)
    _compare_columns(expected_columns, actual_columns, failures)
    failures_path.parent.mkdir(parents=True, exist_ok=True)
    with failures_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=("artifact", "row", "field", "expected", "actual"),
        )
        writer.writeheader()
        writer.writerows(failures)
    print(f"Expected rows: {_row_count(expected)}")
    print(f"SAS rows: {_row_count(actual)}")
    print(f"Differences: {len(failures)}")
    if failures:
        print(f"Failure details: {failures_path}", file=sys.stderr)
        return 1
    return 0


def _row_count(path: Path) -> int:
    with path.open(newline="", encoding="utf-8-sig") as stream:
        return max(sum(1 for _ in stream) - 1, 0)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected", required=True, type=Path)
    parser.add_argument("--sas", required=True, type=Path)
    parser.add_argument("--expected-columns", required=True, type=Path)
    parser.add_argument("--sas-columns", required=True, type=Path)
    parser.add_argument("--failures", required=True, type=Path)
    args = parser.parse_args()
    try:
        return compare(
            args.expected,
            args.sas,
            args.expected_columns,
            args.sas_columns,
            args.failures,
        )
    except (OSError, ValueError, csv.Error) as error:
        print(f"Comparison failed: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
