from __future__ import annotations

import os
import time
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from p21_issue_explorer.app import configure_application, p21_icon_path
from p21_issue_explorer.ipc_client import P21IpcClient
from p21_issue_explorer.report import P21ReportReader
from p21_issue_explorer.ui import ExplorerPage, ImportPage, P21IssueExplorerWindow
from p21_issue_explorer.ui.theme import (
    CANNOT_EVALUATE_COLOR,
    EXACT_COLOR,
    NOT_FOUND_COLOR,
    REVIEW_COLOR,
    STYLE,
)

FIXTURES = Path(__file__).parents[1] / "fixtures"


class P21UiSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from PySide6.QtWidgets import QApplication

        cls.application = QApplication.instance() or QApplication([])

    def test_sidecar_application_icon_is_available_at_runtime(self) -> None:
        from PySide6.QtGui import QIcon

        icon_path = p21_icon_path()
        self.assertTrue(icon_path.is_file())
        configure_application(self.application)
        self.assertFalse(self.application.windowIcon().isNull())
        self.assertFalse(QIcon(str(icon_path)).isNull())

    def test_standalone_window_starts_without_sas_viewer(self) -> None:
        window = P21IssueExplorerWindow()
        try:
            window.show()
            self.application.processEvents()
            self.assertEqual(window.windowTitle(), "P21 Issue Explorer")
            self.assertIsInstance(window.scroll_area.widget(), ExplorerPage)
        finally:
            window.close()
            self.application.processEvents()

    def test_theme_uses_sas_viewer_palette_and_status_colors(self) -> None:
        self.assertEqual(EXACT_COLOR, "#dff3e5")
        self.assertEqual(REVIEW_COLOR, "#fff2b2")
        self.assertEqual(NOT_FOUND_COLOR, "#ffd9d9")
        self.assertEqual(CANNOT_EVALUATE_COLOR, "#edf5fc")
        for selector in (
            "QMainWindow, QWidget#explorerPage",
            "QWidget#issueCheckTab, QWidget#ruleCheckTab",
            "QTabBar::tab:selected",
            "QHeaderView::section",
            "QComboBox QAbstractItemView",
            "QPushButton:hover",
            "QProgressBar::chunk",
        ):
            self.assertIn(selector, STYLE)
        self.assertIn("background: #e7f3ff;", STYLE)
        self.assertIn("QPushButton:hover { background: #d5eaff;", STYLE)

    def test_explorer_remains_scrollable_at_compact_window_size(self) -> None:
        window = P21IssueExplorerWindow()
        try:
            window.explorer_page.apply_report(
                P21ReportReader().read(FIXTURES / "p21_synthetic_report.xlsx")
            )
            window.resize(900, 600)
            window.show()
            self.application.processEvents()
            self.assertEqual(window.size().width(), 900)
            self.assertEqual(window.size().height(), 600)
            self.assertTrue(window.scroll_area.verticalScrollBar().isVisible())
        finally:
            window.close()
            self.application.processEvents()

    def test_background_import_populates_domain_selector(self) -> None:
        page = ImportPage()
        try:
            page.load_report(FIXTURES / "p21_synthetic_report.xlsx")
            self._wait_until(lambda: page.report is not None)
            self.assertEqual(page.domain_combo.count(), 2)
            self.assertEqual(page.domain_combo.itemText(0), "AE")
            self.assertEqual(page.domain_combo.itemText(1), "LB")
            self.assertIn("Imported 10 eligible issues", page.status_label.text())
            self.assertTrue(page.import_button.isEnabled())
        finally:
            page.close()
            self.application.processEvents()

    def test_bad_report_shows_error_without_crashing(self) -> None:
        page = ImportPage()
        try:
            page.load_report(FIXTURES / "p21_missing_issue_details.xlsx")
            self._wait_until(lambda: page.import_button.isEnabled())
            self.assertIsNone(page.report)
            self.assertFalse(page.domain_combo.isEnabled())
            self.assertIn("Issue Details", page.status_label.text())
        finally:
            page.close()
            self.application.processEvents()

    def test_bad_previous_report_does_not_replace_current_previous_baseline(
        self,
    ) -> None:
        page = ImportPage()
        failures: list[str] = []
        page.previous_import_failed.connect(failures.append)
        try:
            previous = P21ReportReader().read(FIXTURES / "p21_synthetic_report.xlsx")
            page.apply_previous_report(previous)
            page.load_previous_report(FIXTURES / "p21_missing_issue_details.xlsx")
            self._wait_until(lambda: page.previous_import_button.isEnabled())
            self.assertIs(page.previous_report, previous)
            self.assertEqual(
                page.previous_report_label.text(), previous.source_path.name
            )
            self.assertTrue(failures)
            self.assertIn("Issue Details", failures[0])
        finally:
            page.close()
            self.application.processEvents()

    def test_dataset_status_distinguishes_viewer_connection_from_dataset_state(
        self,
    ) -> None:
        client = P21IpcClient("test-server", "test-token")
        window = P21IssueExplorerWindow(ipc_client=client)
        try:
            window.explorer_page.domain_combo.addItem("AE")
            client.dataset_status_changed.emit(
                "AE", False, "The dataset was closed in SASDataViewer."
            )
            self.application.processEvents()
            self.assertIn(
                "AE dataset is unavailable", window.statusBar().currentMessage()
            )

            client.dataset_status_changed.emit("AE", True, "")
            self.application.processEvents()
            self.assertIn("AE dataset available", window.statusBar().currentMessage())
        finally:
            window.close()
            self.application.processEvents()

    def _wait_until(self, predicate, timeout: float = 3.0) -> None:
        deadline = time.monotonic() + timeout
        while not predicate():
            if time.monotonic() >= deadline:
                self.fail("Timed out waiting for background UI operation")
            self.application.processEvents()
            time.sleep(0.01)


if __name__ == "__main__":
    unittest.main()
