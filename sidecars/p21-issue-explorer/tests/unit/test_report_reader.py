from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from openpyxl import Workbook
from p21_issue_explorer.report import (
    FixedLayoutError,
    MissingWorksheetError,
    P21ReportReader,
    WorkbookReadError,
)

FIXTURES = Path(__file__).parents[1] / "fixtures"


class P21ReportReaderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.reader = P21ReportReader()

    def test_reads_only_eligible_issue_details_rows(self) -> None:
        report = self.reader.read(FIXTURES / "p21_synthetic_report.xlsx")

        self.assertEqual(report.worksheet_name, "Issue Details")
        self.assertEqual(report.diagnostics.header_row, 6)
        self.assertEqual(report.diagnostics.eligible_issue_rows, 10)
        self.assertEqual(report.diagnostics.ignored_count_present_rows, 1)
        self.assertEqual(report.diagnostics.ignored_record_blank_rows, 0)
        self.assertEqual(report.domains, ("AE", "LB"))
        self.assertEqual(len(report.issues), 10)
        self.assertTrue(report.issues[0].issue_id.endswith(":7"))
        self.assertEqual(len(report.fingerprint), 64)

    def test_preserves_comma_containing_values_for_matching_phase(self) -> None:
        report = self.reader.read(FIXTURES / "p21_synthetic_report.xlsx")

        issue = next(item for item in report.issues if item.rule_id == "SYNTH-COMMA")
        self.assertEqual(
            issue.values,
            "SYNTH-001, SUBJ-002, Headache, severe, MILD, 2026-01-02",
        )

    def test_sd1344_count_exception_preserves_one_complete_value(self) -> None:
        with TemporaryDirectory() as directory:
            source = Path(directory) / "sd1344.xlsx"
            workbook = Workbook()
            worksheet = workbook.active
            worksheet.title = "Issue Details"
            headers = (
                "Dataset",
                "Record",
                "Count",
                "Variables",
                "Values",
                "Rule ID",
                "Message",
                "Impact",
                "Type",
            )
            values = (
                "CM",
                None,
                1,
                "CMDECODE",
                "ROOT:PINELLA TERNATA;TUBER:POLYPORUS",
                "SD1344",
                "Value for CMDECODE not found in WHODrug dictionary",
                "Medium",
                "Error",
            )
            for column, value in enumerate(headers, start=2):
                worksheet.cell(6, column, value)
            for column, value in enumerate(values, start=2):
                worksheet.cell(7, column, value)
            workbook.save(source)
            workbook.close()

            report = self.reader.read(source)

        self.assertEqual(len(report.issues), 1)
        self.assertEqual(report.issues[0].rule_id, "SD1344")
        self.assertEqual(report.issues[0].record, "")
        self.assertEqual(
            report.issues[0].values,
            "ROOT:PINELLA TERNATA;TUBER:POLYPORUS",
        )
        self.assertEqual(report.diagnostics.ignored_count_present_rows, 0)

    def test_ct2005_without_record_is_eligible_for_value_matching(self) -> None:
        with TemporaryDirectory() as directory:
            source = Path(directory) / "ct2005.xlsx"
            workbook = Workbook()
            worksheet = workbook.active
            worksheet.title = "Issue Details"
            headers = (
                "Dataset",
                "Record",
                "Count",
                "Variables",
                "Values",
                "Rule ID",
                "Message",
                "Impact",
                "Type",
            )
            values = (
                "DS",
                None,
                None,
                "DSCAT, DSSCAT",
                "DISPOSITION EVENT, END OF STUDY",
                "CT2005",
                "DSSCAT value not found in codelist",
                "Medium",
                "Warning",
            )
            for column, value in enumerate(headers, start=2):
                worksheet.cell(6, column, value)
            for column, value in enumerate(values, start=2):
                worksheet.cell(7, column, value)
            workbook.save(source)
            workbook.close()

            report = self.reader.read(source)

        self.assertEqual(len(report.issues), 1)
        self.assertEqual(report.issues[0].rule_id, "CT2005")
        self.assertEqual(report.issues[0].record, "")

    def test_blank_record_ignores_count_value(self) -> None:
        with TemporaryDirectory() as directory:
            source = Path(directory) / "sd0037.xlsx"
            workbook = Workbook()
            worksheet = workbook.active
            worksheet.title = "Issue Details"
            headers = (
                "Dataset",
                "Record",
                "Count",
                "Variables",
                "Values",
                "Rule ID",
                "Message",
                "Impact",
                "Type",
            )
            values = (
                "DM",
                None,
                16,
                "RACE",
                "MULTIPLE",
                "SD0037",
                "Value for RACE not found in codelist",
                "Medium",
                "Error",
            )
            for column, value in enumerate(headers, start=2):
                worksheet.cell(6, column, value)
            for column, value in enumerate(values, start=2):
                worksheet.cell(7, column, value)
            workbook.save(source)
            workbook.close()

            report = self.reader.read(source)

        self.assertEqual(len(report.issues), 1)
        self.assertEqual(report.issues[0].rule_id, "SD0037")
        self.assertEqual(report.issues[0].record, "")
        self.assertEqual(report.issues[0].count, "16")

    def test_sd1075_and_sd1076_ignore_record_and_count_for_import(self) -> None:
        with TemporaryDirectory() as directory:
            headers = (
                "Dataset",
                "Record",
                "Count",
                "Variables",
                "Values",
                "Rule ID",
                "Message",
                "Impact",
                "Type",
            )
            for rule_id, variable, values_text in (
                ("SD1075", "DSOCCUR", "DSOCCUR"),
                ("SD1076", "VISTNUM", "VISTNUM"),
                ("SD1078", "PROCCUR", "PROCCUR, 0"),
            ):
                source = Path(directory) / f"{rule_id.lower()}.xlsx"
                workbook = Workbook()
                worksheet = workbook.active
                worksheet.title = "Issue Details"
                values = (
                    "DS",
                    42,
                    16,
                    "VARIABLE",
                    values_text,
                    rule_id,
                    "Model permissible variable added into standard domain",
                    "Low",
                    "Notice",
                )
                for column, value in enumerate(headers, start=2):
                    worksheet.cell(6, column, value)
                for column, value in enumerate(values, start=2):
                    worksheet.cell(7, column, value)
                workbook.save(source)
                workbook.close()

                report = self.reader.read(source)

                with self.subTest(rule_id=rule_id):
                    self.assertEqual(len(report.issues), 1)
                    self.assertEqual(report.issues[0].rule_id, rule_id)
                    self.assertEqual(report.issues[0].record, "42")
                    self.assertEqual(report.issues[0].count, "16")
                    self.assertEqual(report.diagnostics.ignored_count_present_rows, 0)

    def test_requires_exact_issue_details_worksheet_name(self) -> None:
        with self.assertRaisesRegex(
            MissingWorksheetError, "Issue Details.*Available worksheets"
        ):
            self.reader.read(FIXTURES / "p21_missing_issue_details.xlsx")

    def test_finds_issue_details_by_logical_name_in_non_first_sheet(self) -> None:
        with TemporaryDirectory() as directory:
            source = Path(directory) / "multiple-sheets.xlsx"
            workbook = Workbook()
            workbook.active.title = "Summary"
            workbook.create_sheet("Configuration")
            worksheet = workbook.create_sheet("\u00a0Issue Details\u00a0")
            headers = (
                "Dataset",
                "Record",
                "Count",
                "Variables",
                "Values",
                "Rule ID",
                "Message",
                "Impact",
                "Type",
            )
            values = (
                "AE",
                "1",
                None,
                "AETERM",
                "Headache",
                "RULE-1",
                "Demo",
                "",
                "",
            )
            for column, value in enumerate(headers, start=2):
                worksheet.cell(6, column, value)
            for column, value in enumerate(values, start=2):
                worksheet.cell(7, column, value)
            workbook.save(source)
            workbook.close()

            report = self.reader.read(source)

        self.assertEqual(report.worksheet_name, "\u00a0Issue Details\u00a0")
        self.assertEqual(len(report.issues), 1)
        self.assertEqual(report.issues[0].rule_id, "RULE-1")

    def test_reads_rows_beyond_incorrect_declared_worksheet_dimension(self) -> None:
        with TemporaryDirectory() as directory:
            source = Path(directory) / "incorrect-dimension.xlsx"
            workbook = Workbook()
            workbook.active.title = "Overview"
            workbook.create_sheet("Rules")
            worksheet = workbook.create_sheet("Issue Details")
            headers = (
                "Dataset",
                "Record",
                "Count",
                "Variables",
                "Values",
                "Rule ID",
                "Message",
                "Impact",
                "Type",
            )
            values = (
                "AE",
                "1",
                None,
                "AETERM",
                "Headache",
                "RULE-1",
                "Demo",
                "",
                "",
            )
            for column, value in enumerate(headers, start=2):
                worksheet.cell(6, column, value)
            for column, value in enumerate(values, start=2):
                worksheet.cell(7, column, value)
            workbook.save(source)
            workbook.close()
            _replace_worksheet_dimension(source, "xl/worksheets/sheet3.xml", "A1:J6")

            report = self.reader.read(source)

        self.assertEqual(report.diagnostics.scanned_data_rows, 1)
        self.assertEqual(len(report.issues), 1)
        self.assertEqual(report.issues[0].rule_id, "RULE-1")

    def test_reports_missing_required_column(self) -> None:
        with self.assertRaises(FixedLayoutError) as context:
            self.reader.read(FIXTURES / "p21_missing_column.xlsx")

        self.assertIn("J6 expected 'Type', found None", str(context.exception))

    def test_reports_duplicate_required_column(self) -> None:
        with self.assertRaises(FixedLayoutError) as context:
            self.reader.read(FIXTURES / "p21_duplicate_column.xlsx")

        self.assertIn("C6 expected 'Record', found 'Dataset'", str(context.exception))

    def test_missing_file_is_a_user_facing_error(self) -> None:
        with self.assertRaisesRegex(WorkbookReadError, "does not exist"):
            self.reader.read(FIXTURES / "not-present.xlsx")

    def test_corrupt_workbook_is_a_user_facing_error(self) -> None:
        with TemporaryDirectory() as directory:
            corrupt = Path(directory) / "corrupt.xlsx"
            corrupt.write_text("not an xlsx archive", encoding="utf-8")

            with self.assertRaisesRegex(WorkbookReadError, "Unable to read"):
                self.reader.read(corrupt)


def _replace_worksheet_dimension(
    source: Path, worksheet_member: str, dimension: str
) -> None:
    with ZipFile(source, "r") as archive:
        members = [
            (member, archive.read(member.filename)) for member in archive.infolist()
        ]

    old_prefix = b'<dimension ref="'
    with ZipFile(source, "w", compression=ZIP_DEFLATED) as archive:
        for member, payload in members:
            if member.filename == worksheet_member:
                start = payload.index(old_prefix) + len(old_prefix)
                end = payload.index(b'"', start)
                payload = payload[:start] + dimension.encode() + payload[end:]
            archive.writestr(member, payload)


if __name__ == "__main__":
    unittest.main()
