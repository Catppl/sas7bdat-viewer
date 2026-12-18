#!/usr/bin/env python3
"""Compare a Viewer export with the SAS WHERE function fixture output.

The script intentionally compares two independently produced CSV files.  It
does not calculate an expected result from either side and therefore cannot
turn the Viewer implementation into its own oracle.
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

KEY_COLUMNS = ("case_id", "source_row_id")
COMPARE_COLUMNS = (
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


def _read(path: Path) -> dict[tuple[str, str], dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as stream:
        rows = list(csv.DictReader(stream))
    if not rows:
        raise ValueError(f"{path} contains no rows")
    missing = set(KEY_COLUMNS + COMPARE_COLUMNS) - set(rows[0])
    if missing:
        raise ValueError(f"{path} is missing columns: {', '.join(sorted(missing))}")
    result: dict[tuple[str, str], dict[str, str]] = {}
    for row in rows:
        key = tuple(row[column] for column in KEY_COLUMNS)
        if key in result:
            raise ValueError(f"{path} contains duplicate key: {key}")
        result[key] = {column: row[column] for column in COMPARE_COLUMNS}
    return result


def compare(sas_path: Path, viewer_path: Path) -> list[str]:
    sas = _read(sas_path)
    viewer = _read(viewer_path)
    differences: list[str] = []
    for key in sorted(set(sas) | set(viewer)):
        if key not in sas:
            differences.append(f"{key}: missing from SAS output")
            continue
        if key not in viewer:
            differences.append(f"{key}: missing from Viewer output")
            continue
        for column in COMPARE_COLUMNS:
            if sas[key][column] != viewer[key][column]:
                differences.append(
                    f"{key} {column}: SAS={sas[key][column]!r} "
                    f"Viewer={viewer[key][column]!r}"
                )
    return differences


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sas", type=Path, required=True, help="SAS results CSV")
    parser.add_argument(
        "--viewer", type=Path, required=True, help="independently produced Viewer CSV"
    )
    args = parser.parse_args()
    try:
        differences = compare(args.sas, args.viewer)
    except (OSError, ValueError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 2
    print(f"SAS rows: {len(_read(args.sas))}")
    print(f"Viewer rows: {len(_read(args.viewer))}")
    print(f"Differences: {len(differences)}")
    for difference in differences:
        print(difference)
    return 1 if differences else 0


if __name__ == "__main__":
    raise SystemExit(main())
