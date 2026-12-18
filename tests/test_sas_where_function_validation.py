from __future__ import annotations

import csv
import tempfile
import unittest
from pathlib import Path

from scripts.compare_sas_where_functions import compare

COLUMNS = (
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
VALIDATION_PROGRAM = (
    Path(__file__).resolve().parents[1]
    / "docs"
    / "validation"
    / "sas-where-functions-v1-validation.sas"
)


def _write(path: Path, result_character: str = "PAIN") -> None:
    row = {column: "" for column in COLUMNS}
    row.update(
        {
            "case_id": "strip_source",
            "source_row_id": "1",
            "function_name": "STRIP",
            "expression": "STRIP(TEXT)",
            "result_kind": "character",
            "result_character": result_character,
            "source_lengthc": "80",
            "source_lengthn": "4",
            "source_missing": "0",
            "source_hex": "5041494E",
        }
    )
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerow(row)


class SasWhereFunctionValidationTests(unittest.TestCase):
    def test_validation_program_clears_typed_result_columns_for_each_case(self) -> None:
        program = VALIDATION_PROGRAM.read_text(encoding="utf-8")
        self.assertEqual(
            program.count(
                "call missing(result_character, result_character_hex, result_numeric);"
            ),
            12,
        )
        self.assertIn(
            "keep case_id function_name expression result_kind result_character",
            program,
        )
        self.assertIn(
            "set work.sas_where_function_fixture (rename=(source_row_id=row_id));",
            program,
        )

    def test_comparator_accepts_independent_matching_exports(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            sas = root / "sas.csv"
            viewer = root / "viewer.csv"
            _write(sas)
            _write(viewer)
            self.assertEqual(compare(sas, viewer), [])

    def test_comparator_reports_value_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            sas = root / "sas.csv"
            viewer = root / "viewer.csv"
            _write(sas)
            _write(viewer, result_character="WRONG")
            differences = compare(sas, viewer)
            self.assertEqual(len(differences), 1)
            self.assertIn("result_character", differences[0])


if __name__ == "__main__":
    unittest.main()
