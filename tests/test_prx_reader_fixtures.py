from __future__ import annotations

import unittest
from pathlib import Path

import pyreadstat

from clinical_data_viewer.xpt_reader import XptSequentialReader

FIXTURE_DIR = Path(__file__).resolve().parents[1] / "docs" / "validation" / "fixtures"


class PrxReaderFixtureTests(unittest.TestCase):
    def test_sas7bdat_fixture_preserves_leading_values_and_reports_missing(
        self,
    ) -> None:
        values, metadata = pyreadstat.read_sas7bdat(
            str(FIXTURE_DIR / "sas_prxmatch_fixture.sas7bdat"),
            output_format="dict",
            user_missing=True,
        )

        self.assertEqual(metadata.column_names[0], "source_row_id")
        self.assertEqual(values["leading_text"], ["  ABC", "XYZ", " ABC"])
        self.assertEqual(values["escaped_text"][0], r"a/b a\b")
        self.assertEqual(values["multibyte_text"], ["頭痛ABC", "日本語", "éABC"])
        self.assertEqual(values["missing_text"], ["", "", ""])
        self.assertEqual(values["empty_text"], ["", "", ""])
        self.assertEqual(values["blank_text"], ["", "", ""])
        self.assertIsNone(values["numeric_value"][1])

    def test_xpt_fixture_exposes_reader_encoding_and_fixed_width_observations(
        self,
    ) -> None:
        with XptSequentialReader(FIXTURE_DIR / "sas_prxmatch_fixture.xpt") as reader:
            self.assertEqual(reader.total_rows, 3)
            self.assertEqual(reader.variables[0].name, "src_id")
            self.assertEqual(reader.variables[1].name, "fixedtxt")
            rows = reader.read_chunk(10).to_dict(orient="records")

        self.assertEqual([row["fixedtxt"] for row in rows], ["ABC", "XYZ", "ABC"])
        self.assertEqual([row["leadtxt"] for row in rows], ["  ABC", "XYZ", " ABC"])
        self.assertEqual([row["blanktxt"] for row in rows], ["", "", ""])
        self.assertEqual(rows[0]["escapetx"], r"a/b a\b")
        # XPT V5 is read through the project's lossless Latin-1 path. The
        # UTF-8 bytes are therefore intentionally visible as mojibake here;
        # SAS session encoding evidence determines the supported overlay path.
        self.assertEqual(rows[0]["multiby"], "é\xa0\xadç\x97\x9bABC")
        self.assertEqual(rows[1]["multiby"], "æ\x97¥æ\x9c¬èª\x9e")


if __name__ == "__main__":
    unittest.main()
