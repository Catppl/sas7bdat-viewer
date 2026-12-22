from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QApplication

from clinical_data_viewer.domain import DatasetHandle, DatasetMetadata, VariableMetadata
from clinical_data_viewer.edition import BASE_CAPABILITIES, CORE_CAPABILITIES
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


if __name__ == "__main__":
    unittest.main()
