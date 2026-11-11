from __future__ import annotations

import sqlite3
import tempfile
import unittest
import xml.etree.ElementTree as ET
from contextlib import closing
from pathlib import Path
from zipfile import ZipFile

from clinical_data_viewer.domain import DatasetHandle, DatasetMetadata, VariableMetadata
from clinical_data_viewer.integrations.p21.excel_export import (
    P21DomainExcelExporter,
    P21DomainExportSpec,
)

NS = {"x": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def _sheet(book: ZipFile, index: int) -> ET.Element:
    return ET.fromstring(book.read(f"xl/worksheets/sheet{index}.xml"))


def _value(xml: ET.Element, cell_ref: str) -> str | None:
    cell = xml.find(f".//x:c[@r='{cell_ref}']", NS)
    if cell is None:
        return None
    inline = cell.find("x:is/x:t", NS)
    number = cell.find("x:v", NS)
    return (
        inline.text
        if inline is not None
        else number.text
        if number is not None
        else None
    )


class P21ExcelExportTests(unittest.TestCase):
    def test_rule_sheets_preserve_duplicate_rows_and_include_all_variables(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = self._source(root)
            spec = P21DomainExportSpec.from_payload(
                {
                    "domain": "AE",
                    "report_name": "p21-report.xlsx",
                    "source_fingerprint": "source-fingerprint",
                    "match_mode": "Record Match",
                    "rules": [
                        {
                            "rule_id": "CT2002",
                            "p21_issue_count": 2,
                            "rows": [
                                self._row(
                                    1,
                                    "Matched – Exact",
                                    "issue-1",
                                    8,
                                    "First P21 message",
                                ),
                                self._row(
                                    1,
                                    "Review – Partial/Lenient Match",
                                    "issue-2",
                                    9,
                                    "Second P21 message",
                                ),
                                self._row(
                                    2,
                                    "Matched – Exact",
                                    "issue-2",
                                    9,
                                    "Second P21 message",
                                ),
                            ],
                        },
                        {
                            "rule_id": "NO-MATCH",
                            "p21_issue_count": 1,
                            "rows": [],
                        },
                    ],
                }
            )
            destination = root / "p21.xlsx"

            exported = P21DomainExcelExporter().export(source, spec, destination)

            self.assertEqual(exported, 3)
            with ZipFile(destination) as book:
                workbook = ET.fromstring(book.read("xl/workbook.xml"))
                names = [
                    item.attrib["name"] for item in workbook.findall(".//x:sheet", NS)
                ]
                self.assertEqual(names, ["Export Summary", "Export Info", "CT2002 (3)"])
                summary = _sheet(book, 1)
                data = _sheet(book, 3)
                self.assertEqual(_value(summary, "E2"), "3")
                self.assertEqual(_value(summary, "E3"), "0")
                self.assertEqual(
                    [_value(data, reference) for reference in ("A2", "A3", "A4")],
                    ["STUDY", "STUDY", "STUDY"],
                )
                self.assertEqual(
                    [_value(data, reference) for reference in ("B2", "B3", "B4")],
                    ["01", "01", "02"],
                )
                self.assertEqual(_value(data, "E1"), "_P21_RECORD")
                self.assertEqual(_value(data, "F1"), "_P21_RULE_ID")
                self.assertEqual(_value(data, "G1"), "_P21_MATCH_STATUS")
                self.assertEqual(_value(data, "H3"), "issue-2")
                self.assertEqual(_value(data, "I3"), "9")
                self.assertEqual(_value(data, "J3"), "Second P21 message")
                self.assertIsNone(_value(data, "K1"))
                self.assertEqual(_value(data, "E3"), "1")
                exact_style = data.find(".//x:c[@r='A2']", NS).attrib["s"]
                review_style = data.find(".//x:c[@r='A3']", NS).attrib["s"]
                self.assertNotEqual(exact_style, review_style)
                styles = book.read("xl/styles.xml").decode("utf-8").upper()
                self.assertIn("FFDFF3E5", styles)
                self.assertIn("FFFFF2B2", styles)
                export_info = _sheet(book, 2)
                self.assertEqual(_value(export_info, "A7"), "Match Mode")
                self.assertEqual(_value(export_info, "B7"), "Record Match")
                self.assertEqual(_value(export_info, "A8"), "Duplicate Policy")
                self.assertIn("Preserved", _value(export_info, "B8"))

    def test_sheet_names_are_sanitized_and_collision_safe(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = self._source(root)
            spec = P21DomainExportSpec.from_payload(
                {
                    "domain": "AE",
                    "report_name": "report.xlsx",
                    "source_fingerprint": "source-fingerprint",
                    "rules": [
                        {
                            "rule_id": "ABC/DEF",
                            "p21_issue_count": 1,
                            "rows": [self._row(1, "Matched – Exact", "one", 2)],
                        },
                        {
                            "rule_id": "ABC:DEF",
                            "p21_issue_count": 1,
                            "rows": [self._row(2, "Matched – Exact", "two", 3)],
                        },
                    ],
                }
            )
            destination = root / "names.xlsx"
            P21DomainExcelExporter().export(source, spec, destination)
            with ZipFile(destination) as book:
                workbook = ET.fromstring(book.read("xl/workbook.xml"))
                names = [
                    item.attrib["name"] for item in workbook.findall(".//x:sheet", NS)
                ]
            self.assertEqual(names[2:], ["ABC_DEF (1)", "ABC_DEF~2 (1)"])
            self.assertTrue(all(len(name) <= 31 for name in names))

    def test_comparison_export_keeps_removed_issue_and_adds_change_status(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = self._source(root)
            spec = P21DomainExportSpec.from_payload(
                {
                    "domain": "AE",
                    "report_name": "latest.xlsx",
                    "source_fingerprint": "source-fingerprint",
                    "comparison_active": True,
                    "previous_report_name": "previous.xlsx",
                    "previous_report_fingerprint": "previous-fingerprint",
                    "only_new": True,
                    "comparison_rows": [
                        self._comparison_row("NEW", "CT2002", "8", ""),
                        self._comparison_row("REMOVED", "CT9999", "", "14"),
                    ],
                    "rules": [
                        {
                            "rule_id": "CT2002",
                            "p21_issue_count": 1,
                            "rows": [
                                {
                                    **self._row(
                                        1,
                                        "Matched – Exact",
                                        "new-issue",
                                        8,
                                        "New issue",
                                    ),
                                    "change_status": "NEW",
                                }
                            ],
                        }
                    ],
                }
            )
            destination = root / "comparison.xlsx"

            exported = P21DomainExcelExporter().export(source, spec, destination)

            self.assertEqual(exported, 1)
            with ZipFile(destination) as book:
                workbook = ET.fromstring(book.read("xl/workbook.xml"))
                names = [
                    item.attrib["name"] for item in workbook.findall(".//x:sheet", NS)
                ]
                self.assertEqual(
                    names,
                    [
                        "Issue Comparison",
                        "Export Summary",
                        "Export Info",
                        "CT2002 (1)",
                    ],
                )
                comparison = _sheet(book, 1)
                summary = _sheet(book, 2)
                info = _sheet(book, 3)
                records = _sheet(book, 4)
                self.assertEqual(_value(comparison, "A1"), "_P21_CHANGE_STATUS")
                self.assertEqual(_value(comparison, "A2"), "NEW")
                self.assertEqual(_value(comparison, "A3"), "REMOVED")
                self.assertEqual(_value(comparison, "G3"), "14")
                self.assertEqual(_value(summary, "A3"), "CT9999")
                self.assertEqual(_value(summary, "E3"), "1")
                self.assertEqual(_value(info, "A11"), "Previous P21 Report")
                self.assertEqual(_value(info, "B11"), "previous.xlsx")
                self.assertEqual(_value(info, "A13"), "Only New Filter")
                self.assertEqual(_value(info, "B13"), "Yes")
                self.assertEqual(_value(records, "K1"), "_P21_CHANGE_STATUS")
                self.assertEqual(_value(records, "K2"), "NEW")

    @staticmethod
    def _row(
        source_row: int,
        status: str,
        issue_id: str,
        sheet_row: int,
        message: str = "",
    ):
        return {
            "source_row": source_row,
            "status": status,
            "issue_id": issue_id,
            "issue_sheet_row": sheet_row,
            "message": message,
        }

    @staticmethod
    def _comparison_row(
        change_status: str,
        rule_id: str,
        latest_record: str,
        previous_record: str,
    ):
        return {
            "change_status": change_status,
            "dataset": "AE",
            "rule_id": rule_id,
            "variables": "STUDYID, USUBJID",
            "values": "STUDY, 01",
            "latest_record": latest_record,
            "previous_record": previous_record,
            "latest_message": "Latest message" if latest_record else "",
            "previous_message": "Previous message" if previous_record else "",
            "impact": "High",
            "issue_type": "Error",
            "current_match_status": "Matched – Exact" if latest_record else "",
            "current_match_count": 1 if latest_record else 0,
        }

    @staticmethod
    def _source(root: Path) -> DatasetHandle:
        database = root / "dataset.sqlite"
        with closing(sqlite3.connect(database)) as connection:
            connection.execute(
                "CREATE TABLE dataset (_source_row INTEGER PRIMARY KEY, "
                "STUDYID TEXT, USUBJID TEXT, AETERM TEXT, AVAL REAL)"
            )
            connection.executemany(
                "INSERT INTO dataset VALUES (?, ?, ?, ?, ?)",
                (
                    (1, "STUDY", "01", "Headache", 1.0),
                    (2, "STUDY", "02", "Nausea", 2.0),
                ),
            )
            connection.commit()
        source = root / "AE.sas7bdat"
        source.touch()
        return DatasetHandle(
            source,
            source,
            database,
            DatasetMetadata(
                "AE",
                2,
                (
                    VariableMetadata("STUDYID", kind="character"),
                    VariableMetadata("USUBJID", kind="character"),
                    VariableMetadata("AETERM", kind="character"),
                    VariableMetadata("AVAL", kind="numeric"),
                ),
            ),
        )


if __name__ == "__main__":
    unittest.main()
