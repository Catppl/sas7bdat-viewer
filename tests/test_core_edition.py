from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QUrl
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QApplication

from clinical_data_viewer.domain import (
    ComparedRow,
    DatasetHandle,
    DatasetMetadata,
    RowComparisonResult,
    VariableMetadata,
)
from clinical_data_viewer.edition import BASE_CAPABILITIES, CORE_CAPABILITIES
from clinical_data_viewer.filter_engine import FilterEngine
from clinical_data_viewer.filter_history import FilterHistory
from clinical_data_viewer.settings import AppSettings
from clinical_data_viewer.temp_manager import TempManager
from clinical_data_viewer.ui.main_window import MainWindow
from clinical_data_viewer.workspace import WorkspaceFavoritesStore


class TestSettings(AppSettings):
    def save(self, path=None):
        return None


class CoreEditionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.application = QApplication.instance() or QApplication([])

    def test_capabilities_are_immutable_and_edition_specific(self) -> None:
        self.assertFalse(CORE_CAPABILITIES.analysis)
        self.assertFalse(CORE_CAPABILITIES.table_builders)
        self.assertTrue(CORE_CAPABILITIES.compare)
        self.assertTrue(BASE_CAPABILITIES.analysis)
        with self.assertRaises(AttributeError):
            CORE_CAPABILITIES.analysis = True

    def test_app_import_does_not_import_main_window_before_bootstrap(self) -> None:
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                (
                    "import sys; import clinical_data_viewer.app; "
                    "assert 'clinical_data_viewer.ui.main_window' not in sys.modules"
                ),
            ],
            check=True,
            capture_output=True,
            text=True,
            env={**os.environ, "QT_QPA_PLATFORM": "offscreen"},
        )
        self.assertEqual(result.returncode, 0)

    def test_core_window_is_constructible_without_removed_runtime_modules(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            window = MainWindow(
                TestSettings(),
                TempManager(root / "temp"),
                FilterHistory(root / "history.sqlite"),
                WorkspaceFavoritesStore(root / "favorites.sqlite"),
                capabilities=CORE_CAPABILITIES,
            )
            try:
                self.assertEqual(window.windowTitle(), "SASDataViewer Core")
                self.assertFalse(hasattr(window, "analysis_controller"))
                self.assertFalse(hasattr(window, "analysis_panel"))
                actions = {action.text() for action in window.findChildren(QAction)}
                for removed in (
                    "PROC MEANS Builder",
                    "PROC MEANS Table Builder (Vertical)",
                    "Table Shell Gallery",
                    "Settings…",
                    "Listing Generator",
                    "AE Table Builder",
                ):
                    self.assertNotIn(removed, actions)
                self.assertIn("Compare Datasets", actions)
                self.assertIn("Merge Datasets", actions)
                self.assertIn("User Guide…", actions)
                for export_action in (
                    window.export_action,
                    window.export_excel_action,
                    window.export_metadata_action,
                ):
                    self.assertFalse(export_action.icon().isNull())
                window.user_guide_action.trigger()
                guide = window._user_guide_dialog
                self.assertTrue(guide.isVisible())
                self.assertEqual(guide.contents.count(), 22)
                guide.contents.setCurrentRow(5)
                self.assertEqual(
                    guide.contents.currentItem().text(), "6. WHERE 中的 Regex"
                )
                self.assertGreater(guide.reader.textCursor().position(), 0)
                guide.reader.anchorClicked.emit(QUrl("#appendix-c"))
                self.assertEqual(
                    guide.contents.currentItem().text(), "附录 C：Regex Viewer/SAS 对照"
                )
                guide.close()
                window.user_guide_action.trigger()
                self.assertIs(window._user_guide_dialog, guide)
            finally:
                window.close()
                self.application.processEvents()

    def test_about_credit_is_present_in_core_and_full_viewer(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for capabilities, expected_title in (
                (CORE_CAPABILITIES, "About SASDataViewer Core"),
                (BASE_CAPABILITIES, "About SASDataViewer"),
            ):
                window = MainWindow(
                    TestSettings(),
                    TempManager(root / f"temp-{capabilities.edition}"),
                    FilterHistory(root / f"history-{capabilities.edition}.sqlite"),
                    WorkspaceFavoritesStore(
                        root / f"favorites-{capabilities.edition}.sqlite"
                    ),
                    capabilities=capabilities,
                )
                try:
                    help_menu = next(
                        action.menu()
                        for action in window.menuBar().actions()
                        if action.text() == "&Help"
                    )
                    assert help_menu is not None
                    about_action = next(
                        action
                        for action in help_menu.actions()
                        if action.text() == expected_title
                    )
                    with patch(
                        "clinical_data_viewer.ui.main_window.QMessageBox.about"
                    ) as about:
                        about_action.trigger()
                    message = about.call_args.args[2]
                    self.assertIn("Author: April Cai", message)
                    self.assertIn("<i>Built with my dearest Sol 5.6.</i>", message)
                finally:
                    window.close()
                    self.application.processEvents()

    def test_core_window_subprocess_keeps_removed_modules_unloaded(self) -> None:
        script = r"""
import sys
import tempfile
from pathlib import Path
from PySide6.QtWidgets import QApplication
from clinical_data_viewer.edition import CORE_CAPABILITIES
from clinical_data_viewer.filter_history import FilterHistory
from clinical_data_viewer.settings import AppSettings
from clinical_data_viewer.temp_manager import TempManager
from clinical_data_viewer.ui.main_window import MainWindow
from clinical_data_viewer.workspace import WorkspaceFavoritesStore

class TestSettings(AppSettings):
    def save(self, path=None):
        return None

app = QApplication([])
with tempfile.TemporaryDirectory() as temporary:
    root = Path(temporary)
    window = MainWindow(
        TestSettings(), TempManager(root / "temp"),
        FilterHistory(root / "history.sqlite"),
        WorkspaceFavoritesStore(root / "favorites.sqlite"),
        capabilities=CORE_CAPABILITIES,
    )
    assert not hasattr(window, "analysis_controller")
    denied_prefixes = (
        "clinical_data_viewer.controllers.analysis_controller",
        "clinical_data_viewer.ui.analysis_panel",
        "clinical_data_viewer.statistics",
        "clinical_data_viewer.ui.settings_dialog",
        "clinical_data_viewer.integrations.p21",
    )
    assert not any(
        name == prefix or name.startswith(prefix + ".")
        for name in sys.modules
        for prefix in denied_prefixes
    ), [name for name in sys.modules if any(name == prefix or name.startswith(prefix + ".") for prefix in denied_prefixes)]
    window.close()
    app.processEvents()
"""
        result = subprocess.run(
            [sys.executable, "-c", script],
            check=True,
            capture_output=True,
            text=True,
            env={**os.environ, "QT_QPA_PLATFORM": "offscreen"},
        )
        self.assertEqual(result.returncode, 0)

    def test_core_context_menus_do_not_create_removed_actions(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            window = MainWindow(
                TestSettings(),
                TempManager(root / "temp"),
                FilterHistory(root / "history.sqlite"),
                WorkspaceFavoritesStore(root / "favorites.sqlite"),
                capabilities=CORE_CAPABILITIES,
            )
            try:
                handle = DatasetHandle(
                    root / "adae.sas7bdat",
                    root / "temp" / "adae.tmp",
                    root / "temp" / "adae.sqlite",
                    DatasetMetadata(
                        "ADAE",
                        1,
                        (
                            VariableMetadata("USUBJID"),
                            VariableMetadata("AVAL", kind="numeric"),
                        ),
                    ),
                    1,
                    True,
                )
                tab = window._make_dataset_tab(handle)
                window.tabs.addTab(tab, "ADAE")
                tab.show()
                window.show()
                self.application.processEvents()
                with patch.object(tab.filter_header, "logicalIndexAt", return_value=0):
                    menus = [
                        tab.table._build_context_menu(QPoint(1, 1)),
                        tab._build_header_context_menu(QPoint(1, 1)),
                    ]
                self.assertIsNotNone(menus[1])
                for menu in menus:
                    assert menu is not None
                    action_texts = {
                        action.text() for action in menu.actions() if action.text()
                    }
                    self.assertNotIn("PROC MEANS (Simple)", action_texts)
                    self.assertNotIn("Settings…", action_texts)
                    self.assertNotIn("Drill Down to Source Rows", action_texts)
                self.assertIn(
                    "Compare Selected Rows",
                    {action.text() for action in menus[0].actions()},
                )
            finally:
                window.close()
                self.application.processEvents()

    def test_core_rejects_direct_analysis_routes(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            window = MainWindow(
                TestSettings(),
                TempManager(root / "temp"),
                FilterHistory(root / "history.sqlite"),
                WorkspaceFavoritesStore(root / "favorites.sqlite"),
                capabilities=CORE_CAPABILITIES,
            )
            try:
                with self.assertRaisesRegex(RuntimeError, "Core"):
                    window.show_ae_table_builder()
                with self.assertRaisesRegex(RuntimeError, "Core"):
                    window.show_settings()
            finally:
                window.close()
                self.application.processEvents()

    def test_core_row_comparison_panel_renders_shared_result(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            window = MainWindow(
                TestSettings(),
                TempManager(root / "temp"),
                FilterHistory(root / "history.sqlite"),
                WorkspaceFavoritesStore(root / "favorites.sqlite"),
                capabilities=CORE_CAPABILITIES,
            )
            try:
                metadata = DatasetMetadata(
                    "ADAE",
                    2,
                    (
                        VariableMetadata("USUBJID"),
                        VariableMetadata("AVAL", kind="numeric"),
                    ),
                )
                result = RowComparisonResult(
                    (
                        ComparedRow(0, ("01", 1)),
                        ComparedRow(1, ("01", 2)),
                    ),
                    ("AVAL",),
                )
                window.row_comparison_panel.show_comparison(result, metadata)
                self.assertEqual(window.row_comparison_panel.table.rowCount(), 1)
                self.assertEqual(
                    window.row_comparison_panel.table.item(0, 0).text(), "AVAL"
                )
                self.assertIn(
                    "1 variables differ", window.row_comparison_panel.scope.text()
                )
            finally:
                window.close()
                self.application.processEvents()

    def test_core_where_and_row_comparison_use_shared_datastore_path(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            database = root / "temp" / "adae" / "adae.sqlite"
            database.parent.mkdir(parents=True)
            with sqlite3.connect(database) as connection:
                connection.execute(
                    "CREATE TABLE dataset (_source_row INTEGER, USUBJID TEXT, ARM TEXT, AVAL REAL)"
                )
                connection.executemany(
                    "INSERT INTO dataset VALUES (?, ?, ?, ?)",
                    ((0, "01", "A", 1), (1, "02", "A", 2), (2, "03", "B", 3)),
                )
            window = MainWindow(
                TestSettings(),
                TempManager(root / "temp"),
                FilterHistory(root / "history.sqlite"),
                WorkspaceFavoritesStore(root / "favorites.sqlite"),
                capabilities=CORE_CAPABILITIES,
            )
            handle = DatasetHandle(
                root / "adae.sas7bdat",
                root / "temp" / "adae" / "adae.tmp",
                database,
                DatasetMetadata(
                    "ADAE",
                    3,
                    (
                        VariableMetadata("USUBJID"),
                        VariableMetadata("ARM"),
                        VariableMetadata("AVAL", kind="numeric"),
                    ),
                ),
                3,
                True,
            )
            tab = window._make_dataset_tab(handle)
            tab.compiled_filter = FilterEngine(handle.metadata.variables).compile(
                "ARM = 'A'"
            )
            window.tabs.addTab(tab, "ADAE")
            window.tabs.setCurrentWidget(tab)

            class ImmediateWorker:
                cancelled = False

                def report(self, *_args, **_kwargs):
                    return None

            def submit(owner, function, completed, _failed, **_kwargs):
                completed(function(ImmediateWorker()))

            with patch.object(window, "_submit", side_effect=submit):
                window._compare_rows(tab, [0, 1])
            self.assertEqual(window.row_comparison_panel.table.rowCount(), 2)
            self.assertEqual(
                {
                    window.row_comparison_panel.table.item(row, 0).text()
                    for row in range(window.row_comparison_panel.table.rowCount())
                },
                {"USUBJID", "AVAL"},
            )
            window.close()
            self.application.processEvents()

    def test_core_reload_and_close_do_not_require_analysis_controller(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            window = MainWindow(
                TestSettings(),
                TempManager(root / "temp"),
                FilterHistory(root / "history.sqlite"),
                WorkspaceFavoritesStore(root / "favorites.sqlite"),
                capabilities=CORE_CAPABILITIES,
            )
            handle = DatasetHandle(
                root / "adae.sas7bdat",
                root / "temp" / "adae" / "adae.tmp",
                root / "temp" / "adae" / "adae.sqlite",
                DatasetMetadata("ADAE", 1, (VariableMetadata("USUBJID"),)),
                1,
                True,
            )
            tab = window._make_dataset_tab(handle)
            window.tabs.addTab(tab, "ADAE")
            window.tabs.setCurrentWidget(tab)
            with patch.object(window, "_submit") as submit:
                window.reload_current()
                self.assertTrue(tab.reload_in_progress)
                self.assertTrue(submit.called)
            window.close_tab(window.tabs.indexOf(tab))
            self.assertEqual(window.tabs.indexOf(tab), -1)
            window.close()
            self.application.processEvents()


if __name__ == "__main__":
    unittest.main()
