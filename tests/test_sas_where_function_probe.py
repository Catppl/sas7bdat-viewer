from __future__ import annotations

import csv
import tempfile
import unittest
from pathlib import Path

import pandas as pd
import pyreadstat

from scripts.probe_sas_where_functions import OUTPUT_COLUMNS, probe


class SasWhereFunctionProbeTests(unittest.TestCase):
    def test_probe_reads_xpt_and_uses_production_function_runtime(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fixture = root / "fixture.xpt"
            sas_csv = root / "sas.csv"
            viewer_csv = root / "viewer.csv"
            pyreadstat.write_xport(
                pd.DataFrame(
                    {
                        "SOURCE_ROW_ID": [1],
                        "TEXT": ["  PAIN  "],
                        "VALUE": ["a1 2b"],
                    }
                ),
                str(fixture),
                table_name="FIXTURE",
            )
            with sas_csv.open("w", newline="", encoding="utf-8") as stream:
                writer = csv.DictWriter(stream, fieldnames=OUTPUT_COLUMNS)
                writer.writeheader()
                for case_id, function_name, expression, result_kind in (
                    ("strip_source", "STRIP", "STRIP(TEXT)", "character"),
                    (
                        "substr_first_three",
                        "SUBSTR",
                        "SUBSTR(TEXT,1,3)",
                        "character",
                    ),
                    (
                        "compress_keep_digits",
                        "COMPRESS",
                        "COMPRESS(VALUE,,'kd')",
                        "character",
                    ),
                    ("countw_dash", "COUNTW", "COUNTW(TEXT,'-')", "numeric"),
                ):
                    row = {column: "" for column in OUTPUT_COLUMNS}
                    row.update(
                        case_id=case_id,
                        source_row_id="1",
                        function_name=function_name,
                        expression=expression,
                        result_kind=result_kind,
                    )
                    writer.writerow(row)

            self.assertEqual(probe(sas_csv, fixture, viewer_csv), 4)
            with viewer_csv.open(newline="", encoding="utf-8") as stream:
                rows = {row["case_id"]: row for row in csv.DictReader(stream)}
            self.assertEqual(rows["strip_source"]["result_character"], "PAIN")
            self.assertTrue(
                rows["strip_source"]["result_character_hex"].startswith("5041494E")
            )
            self.assertEqual(rows["substr_first_three"]["result_character"], "P")
            self.assertTrue(
                rows["substr_first_three"]["result_character_hex"].startswith("202050")
            )
            self.assertEqual(rows["compress_keep_digits"]["result_character"], "12")
            self.assertEqual(rows["countw_dash"]["result_numeric"], "1")

    def test_probe_accepts_xport_v5_safe_row_id_alias(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fixture = root / "fixture.xpt"
            sas_csv = root / "sas.csv"
            viewer_csv = root / "viewer.csv"
            pyreadstat.write_xport(
                pd.DataFrame(
                    {
                        "ROW_ID": [1],
                        "TEXT": ["  PAIN  "],
                        "VALUE": ["a1 2b"],
                    }
                ),
                str(fixture),
                table_name="FIXTURE",
            )
            with sas_csv.open("w", newline="", encoding="utf-8") as stream:
                writer = csv.DictWriter(stream, fieldnames=OUTPUT_COLUMNS)
                writer.writeheader()
                row = {column: "" for column in OUTPUT_COLUMNS}
                row.update(
                    case_id="strip_source",
                    source_row_id="1",
                    function_name="STRIP",
                    expression="STRIP(TEXT)",
                    result_kind="character",
                )
                writer.writerow(row)

            self.assertEqual(probe(sas_csv, fixture, viewer_csv), 1)
            with viewer_csv.open(newline="", encoding="utf-8") as stream:
                row = next(csv.DictReader(stream))
            self.assertEqual(row["source_row_id"], "1")
            self.assertEqual(row["result_character"], "PAIN")


if __name__ == "__main__":
    unittest.main()
