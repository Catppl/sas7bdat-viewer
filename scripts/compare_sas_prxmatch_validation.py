#!/usr/bin/env python3
"""Compare independent SAS PRXMATCH validation CSV output with Viewer output.

The SAS validation program writes one row per stable
(case_id, source_row_id, profile_version) key.  The Viewer side should use the
same synthetic cases and preserve the same comparison columns.  Differences
are written to a separate CSV; a non-zero exit status means the evidence is not
equivalent.  The script intentionally uses only the Python standard library.

Example::

    python scripts/compare_sas_prxmatch_validation.py \
        --sas sas_prxmatch_results.csv \
        --viewer viewer_prxmatch_results.csv \
        --failures prxmatch-diff.csv
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

KEY_COLUMNS = ("case_id", "source_row_id", "profile_version")
COMPARE_COLUMNS = (
    "pattern_literal",
    "pattern_body",
    "modifiers",
    "variable_name",
    "declared_length",
    "source_state",
    "source_value_hex",
    "source_value_byte_length",
    "source_value_character_length",
    "prx_position",
    "match_boolean",
    "not_re_boolean",
    "status",
    "error_class",
)


def _read_rows(path: Path) -> dict[tuple[str, ...], dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as stream:
        rows = csv.DictReader(stream)
        if not rows.fieldnames:
            raise ValueError(f"{path} has no CSV header")
        missing = set(KEY_COLUMNS + COMPARE_COLUMNS) - set(rows.fieldnames)
        if missing:
            raise ValueError(f"{path} is missing columns: {', '.join(sorted(missing))}")
        result: dict[tuple[str, ...], dict[str, str]] = {}
        for row_number, row in enumerate(rows, start=2):
            key = tuple((row.get(column) or "").strip() for column in KEY_COLUMNS)
            if not all(key):
                raise ValueError(f"{path}:{row_number} has an incomplete stable key")
            if key in result:
                raise ValueError(f"{path}:{row_number} duplicates stable key {key!r}")
            result[key] = {column: (row.get(column) or "") for column in row}
    return result


def _normalise(column: str, value: str) -> str:
    value = value.strip()
    if column == "source_value_hex":
        return "".join(value.split()).upper()
    if column in {"match_boolean", "not_re_boolean"}:
        return {"TRUE": "1", "FALSE": "0", ".": ""}.get(value.upper(), value)
    if column in {
        "declared_length",
        "source_value_byte_length",
        "source_value_character_length",
        "prx_position",
    }:
        if value in {".", ""}:
            return ""
        try:
            return str(int(float(value)))
        except ValueError:
            return value
    return value


def compare(sas_path: Path, viewer_path: Path, failures_path: Path) -> int:
    sas_rows = _read_rows(sas_path)
    viewer_rows = _read_rows(viewer_path)
    failures: list[dict[str, str]] = []

    for key in sorted(set(sas_rows) | set(viewer_rows)):
        sas_row = sas_rows.get(key)
        viewer_row = viewer_rows.get(key)
        if sas_row is None or viewer_row is None:
            failures.append(
                {
                    "case_id": key[0],
                    "source_row_id": key[1],
                    "profile_version": key[2],
                    "field": "row",
                    "sas_value": "present" if sas_row else "missing",
                    "viewer_value": "present" if viewer_row else "missing",
                }
            )
            continue
        for column in COMPARE_COLUMNS:
            expected = _normalise(column, sas_row.get(column, ""))
            actual = _normalise(column, viewer_row.get(column, ""))
            if expected != actual:
                failures.append(
                    {
                        "case_id": key[0],
                        "source_row_id": key[1],
                        "profile_version": key[2],
                        "field": column,
                        "sas_value": expected,
                        "viewer_value": actual,
                    }
                )

    failures_path.parent.mkdir(parents=True, exist_ok=True)
    with failures_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=(
                "case_id",
                "source_row_id",
                "profile_version",
                "field",
                "sas_value",
                "viewer_value",
            ),
        )
        writer.writeheader()
        writer.writerows(failures)

    print(f"SAS rows: {len(sas_rows)}")
    print(f"Viewer rows: {len(viewer_rows)}")
    print(f"Differences: {len(failures)}")
    if failures:
        print(f"Failure details: {failures_path}", file=sys.stderr)
        return 1
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sas", required=True, type=Path, help="SAS result CSV")
    parser.add_argument("--viewer", required=True, type=Path, help="Viewer result CSV")
    parser.add_argument(
        "--failures",
        required=True,
        type=Path,
        help="CSV path for independent mismatch details",
    )
    args = parser.parse_args()
    try:
        return compare(args.sas, args.viewer, args.failures)
    except (OSError, ValueError, csv.Error) as error:
        print(f"Comparison failed: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
