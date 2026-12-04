from __future__ import annotations

import json
import os
import tempfile
import unittest
import zipfile
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from openpyxl import Workbook, load_workbook
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHeaderView

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from cdisc_rules_checker.engines import CancellationToken
from cdisc_rules_checker.models import (
    RuleOutcome,
    RuleStatus,
    ValidationIssue,
    ValidationRequest,
)
from cdisc_rules_checker.results import CoreJsonResultParser, export_enhanced_xlsx
from cdisc_rules_checker.rule_catalog import RuleCatalog
from cdisc_rules_checker.staging import DatasetStager
from cdisc_rules_checker.ui.result_explorer import DETAIL_PAGE_SIZE, ResultExplorer

FIXTURE = Path(__file__).parents[1] / "fixtures" / "core_report.json"
CATALOG_FIXTURE = Path(__file__).parents[1] / "fixtures" / "core_rule_catalog.json"


class ResultExplorerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from PySide6.QtWidgets import QApplication

        cls.application = QApplication.instance() or QApplication([])

    def test_result_tables_and_filters_use_normalized_model(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            result = self._result(Path(directory))
            explorer = ResultExplorer(rule_catalog=RuleCatalog.load(CATALOG_FIXTURE))
            try:
                explorer.set_result(result)
                self.assertEqual(explorer.rules_table.rowCount(), 3)
                self.assertEqual(explorer.summary_table.rowCount(), 1)
                self.assertEqual(explorer.details_table.rowCount(), 1)
                self.assertEqual(
                    explorer.rules_table.horizontalHeaderItem(2).text(), "Domain"
                )
                self.assertEqual(
                    explorer.details_table.horizontalHeaderItem(2).text(), "Message"
                )
                self.assertEqual(
                    explorer.details_table.item(0, 2).text(),
                    "DTHFL is not equal to Y or empty.",
                )
                self.assertEqual(explorer.catalog_table.rowCount(), 4)
                self.assertFalse(explorer.metadata_toggle.isChecked())
                self.assertEqual(explorer.catalog_splitter.count(), 2)
                self.assertEqual(
                    explorer.catalog_status.text(),
                    "SDTMIG references loaded; select a CORE ID",
                )

                explorer.status_filter.setCurrentIndex(
                    explorer.status_filter.findData(RuleStatus.SKIPPED.value)
                )
                self.assertEqual(explorer.rules_table.rowCount(), 1)
                self.assertEqual(explorer.details_table.rowCount(), 0)

                explorer.clear_filters()
                explorer.text_filter.setText("UNI101")
                self.assertEqual(explorer.rules_table.rowCount(), 1)
                self.assertEqual(explorer.details_table.rowCount(), 1)

                explorer.clear_filters()
                explorer._summary_cell_clicked(0, 1)
                self.assertEqual(explorer.core_filter.text(), "CORE-000006")
                self.assertEqual(explorer.result_tabs.currentIndex(), 3)
                self.assertEqual(explorer.catalog_table.rowCount(), 2)
                self.assertIn("Death Flag", explorer.catalog_details.toPlainText())

                explorer.clear_filters()
                explorer._rules_cell_clicked(1, 0)
                self.assertEqual(explorer.result_tabs.currentIndex(), 3)
                self.assertEqual(explorer.catalog_table.rowCount(), 4)
            finally:
                explorer.close()

    def test_issue_details_are_paginated(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            result = self._result(Path(directory))
            issues = tuple(
                ValidationIssue("DM", row + 1, f"SUBJ-{row + 1}", ("SEX",), ("F",))
                for row in range(DETAIL_PAGE_SIZE + 1)
            )
            outcome = RuleOutcome(
                "CORE-PAGE",
                RuleStatus.ISSUE_REPORTED,
                "Pagination fixture",
                issues=issues,
            )
            result = replace(result, outcomes=(outcome,))
            explorer = ResultExplorer()
            try:
                explorer.set_result(result)
                self.assertEqual(explorer.details_table.rowCount(), DETAIL_PAGE_SIZE)
                self.assertTrue(explorer.next_button.isEnabled())
                explorer.next_detail_page()
                self.assertEqual(explorer.details_table.rowCount(), 1)
                self.assertIn(
                    f"{DETAIL_PAGE_SIZE + 1}-{DETAIL_PAGE_SIZE + 1}",
                    explorer.page_label.text(),
                )
            finally:
                explorer.close()

    def test_message_columns_prioritize_readability_and_remain_resizable(self) -> None:
        explorer = ResultExplorer()
        try:
            for table in (
                explorer.rules_table,
                explorer.summary_table,
                explorer.details_table,
            ):
                headers = [
                    table.horizontalHeaderItem(column).text()
                    for column in range(table.columnCount())
                ]
                message_column = headers.index("Message")
                self.assertGreaterEqual(table.columnWidth(message_column), 420)
                self.assertEqual(
                    table.horizontalHeader().sectionResizeMode(message_column),
                    QHeaderView.ResizeMode.Interactive,
                )
                self.assertEqual(table.textElideMode(), Qt.TextElideMode.ElideNone)
        finally:
            explorer.close()

    def test_synthetic_long_unicode_message_and_no_match_state_are_visible(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            result = self._result(Path(directory))
            long_message = "日文メッセージ / guidance — " * 80
            result = replace(
                result,
                outcomes=(
                    RuleOutcome(
                        "CORE-UNICODE",
                        RuleStatus.ISSUE_REPORTED,
                        long_message,
                    ),
                ),
            )
            explorer = ResultExplorer(
                rule_catalog=RuleCatalog.empty("fixture mismatch")
            )
            try:
                explorer.set_result(result)
                self.assertEqual(explorer.rules_table.item(0, 3).text(), long_message)
                self.assertEqual(
                    explorer.catalog_status.text(), "No matching SDTMIG metadata"
                )
                self.assertIn("fixture mismatch", explorer.catalog_status.toolTip())
                self.assertTrue(explorer.export_xlsx_button.isEnabled())
                self.assertTrue(explorer.export_enhanced_xlsx_button.isEnabled())
            finally:
                explorer.close()

    def test_xpt_result_exports_enhanced_workbook_through_ui(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            result = self._result(root)
            source = root / "core-report.xlsx"
            workbook = Workbook()
            workbook.active.title = "Rules Report"
            workbook.active.append(["CORE ID", "Status", "Message"])
            workbook.active.append(["CORE-000006", "ISSUE REPORTED", "DTHFL issue"])
            workbook.save(source)
            result = replace(result, native_report_paths=(source,))
            destination = root / "xpt-enhanced.xlsx"
            explorer = ResultExplorer(rule_catalog=RuleCatalog.load(CATALOG_FIXTURE))
            try:
                explorer.set_result(result)
                self.assertTrue(explorer.export_xlsx_button.isEnabled())
                self.assertTrue(explorer.export_enhanced_xlsx_button.isEnabled())
                with patch(
                    "cdisc_rules_checker.ui.result_explorer.QFileDialog.getSaveFileName",
                    return_value=(str(destination), "Excel report (*.xlsx)"),
                ):
                    explorer.save_enhanced_xlsx()
                self.assertTrue(destination.is_file())
                enhanced = load_workbook(destination, read_only=True)
                try:
                    self.assertIn("SDTMIG Content", enhanced.sheetnames)
                finally:
                    enhanced.close()
            finally:
                explorer.close()

    def test_enhanced_xlsx_keeps_content_tab_when_catalog_has_no_match(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            result = self._result(root)
            source = root / "core-report.xlsx"
            workbook = Workbook()
            workbook.active.title = "Rules Report"
            workbook.active.append(["CORE ID", "Status", "Message"])
            workbook.active.append(["CORE-UNICODE", "ISSUE REPORTED", "message"])
            workbook.save(source)
            destination = root / "unmapped-enhanced.xlsx"
            export_enhanced_xlsx(
                source,
                destination,
                result=result,
                catalog=RuleCatalog.empty("fixture catalog does not match"),
            )
            enhanced = load_workbook(destination, read_only=True)
            try:
                self.assertIn("SDTMIG Content", enhanced.sheetnames)
                self.assertEqual(enhanced["SDTMIG Content"]["G2"].value, "NOT MAPPED")
            finally:
                enhanced.close()

    def test_enhanced_export_is_disabled_without_native_xlsx(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            result = self._result(Path(directory))
            result = replace(
                result,
                native_report_paths=(result.native_report_paths[0],),
            )
            explorer = ResultExplorer()
            try:
                explorer.set_result(result)
                self.assertFalse(explorer.export_xlsx_button.isEnabled())
                self.assertFalse(explorer.export_enhanced_xlsx_button.isEnabled())
            finally:
                explorer.close()

    def test_issue_detail_location_contains_resolved_dataset_path(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            result = self._result(Path(directory))
            explorer = ResultExplorer()
            try:
                explorer.set_result(result)
                item = explorer.details_table.item(0, 0)
                self.assertIsNotNone(item)
                location = item.data(Qt.ItemDataRole.UserRole)
                self.assertEqual(location[0], "DM")
                self.assertEqual(
                    location[1],
                    str((Path(directory) / "SDTM" / "dm.xpt").resolve()),
                )
                self.assertEqual(location[2], 1)
                self.assertEqual(location[5], "DTHFL")
                events: list[tuple[object, ...]] = []
                explorer.record_location_requested.connect(
                    lambda *args: events.append(args)
                )
                explorer._detail_double_clicked(0, 1)
                self.assertEqual(events, [tuple(location)])
            finally:
                explorer.close()

    def test_enhanced_xlsx_preserves_native_report_and_links_core_ids(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            result = self._result(root)
            source = root / "native.xlsx"
            workbook = Workbook()
            rules = workbook.active
            rules.title = "Rules Report"
            rules.append(["CORE ID", "Status", "Message"])
            rules.append(["CORE-000006", "ISSUE REPORTED", "DTHFL issue"])
            summary = workbook.create_sheet("Issue Summary")
            summary.append(["Dataset", "CORE ID", "Message"])
            summary.append(["DM", "CORE-000006", "DTHFL issue"])
            details = workbook.create_sheet("Issue Details")
            details.append(["CORE ID", "Dataset", "Message"])
            details.append(["CORE-000006", "DM", "DTHFL issue"])
            workbook.save(source)
            original_bytes = source.read_bytes()

            destination = root / "enhanced.xlsx"
            export_enhanced_xlsx(
                source,
                destination,
                result=result,
                catalog=RuleCatalog.load(CATALOG_FIXTURE),
            )

            self.assertEqual(source.read_bytes(), original_bytes)
            enhanced = load_workbook(destination)
            self.assertIn("SDTMIG Content", enhanced.sheetnames)
            content = enhanced["SDTMIG Content"]
            self.assertEqual(content["A1"].value, "CORE ID")
            self.assertEqual(content["B1"].value, "SDTMIG Version")
            self.assertEqual(content["A3"].value, "CORE-000006")
            self.assertEqual(content["G3"].value, "MAPPED")
            self.assertEqual(
                enhanced["Rules Report"]["A2"].hyperlink.target,
                "#'SDTMIG Content'!A3",
            )
            self.assertEqual(
                enhanced["Issue Summary"]["B2"].hyperlink.target,
                "#'SDTMIG Content'!A3",
            )
            self.assertEqual(
                enhanced["Issue Details"]["A2"].hyperlink.target,
                "#'SDTMIG Content'!A3",
            )
            enhanced.close()
            with self.assertRaises(ValueError):
                export_enhanced_xlsx(
                    source,
                    source,
                    result=result,
                    catalog=RuleCatalog.load(CATALOG_FIXTURE),
                )

    def test_diagnostics_zip_excludes_native_reports_and_issue_store(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            result = self._result(root)
            result.run_dir.joinpath("engine-run.json").write_text(
                "{}\n", encoding="utf-8"
            )
            result.run_dir.joinpath("logs/core-stderr.log").write_text(
                "potentially sensitive log", encoding="utf-8"
            )
            explorer = ResultExplorer()
            destination = root / "diagnostics.zip"
            try:
                explorer.set_result(result)
                explorer.write_diagnostics_zip(destination)
            finally:
                explorer.close()

            with zipfile.ZipFile(destination) as archive:
                names = set(archive.namelist())
                summary = json.loads(archive.read("diagnostic-summary.json"))
            self.assertIn("run-manifest.json", names)
            self.assertIn("engine-run.json", names)
            self.assertNotIn("logs/core-stderr.log", names)
            self.assertNotIn("core-report.json", names)
            self.assertFalse(summary["native_reports_included"])
            self.assertFalse(summary["core_logs_included"])

    def _result(self, root: Path):
        source = root / "SDTM"
        source.mkdir()
        (source / "dm.xpt").write_bytes(b"fixture")
        job = DatasetStager(root / "runs").prepare(
            ValidationRequest(source, "3.4"),
            CancellationToken(),
        )
        report_json = job.output_dir / "core-report.json"
        report_json.write_text(FIXTURE.read_text(encoding="utf-8"), encoding="utf-8")
        report_xlsx = job.output_dir / "core-report.xlsx"
        report_xlsx.write_bytes(b"xlsx")
        return CoreJsonResultParser().parse(
            report_json,
            job,
            native_report_paths=(report_json, report_xlsx),
        )


if __name__ == "__main__":
    unittest.main()
