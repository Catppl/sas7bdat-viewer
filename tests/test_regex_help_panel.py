from __future__ import annotations

import importlib.util
import os
import tempfile
import unittest
from pathlib import Path

PYSIDE_AVAILABLE = importlib.util.find_spec("PySide6") is not None


class RegexHelpContentTests(unittest.TestCase):
    def test_catalog_has_seven_tabs_and_valid_complete_expressions(self) -> None:
        from clinical_data_viewer.ui.regex_help_content import (
            COMMON_EXAMPLES,
            TABS,
            all_copyable_examples,
        )
        from clinical_data_viewer.where_parser import parse_where

        self.assertEqual(len(TABS), 7)
        self.assertEqual(TABS[1].key, "common_examples")
        self.assertEqual(len(COMMON_EXAMPLES), 25)
        examples = all_copyable_examples()
        self.assertEqual(len(examples), 64)
        for example in examples:
            self.assertNotIn("&#124;", example.expression)
            self.assertNotIn(r"\|", example.expression)
            parse_where(example.expression)

    def test_alternation_and_not_re_are_complete_copy_payloads(self) -> None:
        from clinical_data_viewer.ui.regex_help_content import (
            COMMON_EXAMPLES,
            QUICK_START_EXAMPLES,
        )

        expressions = {
            example.expression for example in (*QUICK_START_EXAMPLES, *COMMON_EXAMPLES)
        }
        self.assertIn("AETERM NOT RE '(?i)headache|migraine'", expressions)
        self.assertIn("AETERM RE '(?i)headache|migraine|dizziness'", expressions)
        self.assertIn("PARAMCD RE '^(ALT|AST|ALP)$'", expressions)


@unittest.skipUnless(PYSIDE_AVAILABLE, "PySide6 is not installed")
class RegexHelpPanelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication

        cls.application = QApplication.instance() or QApplication([])

    def test_panel_defaults_to_english_and_switch_preserves_tab_and_geometry(
        self,
    ) -> None:
        from PySide6.QtCore import Qt

        from clinical_data_viewer.ui.regex_help_panel import RegexHelpPanel

        panel = RegexHelpPanel()
        try:
            panel.setGeometry(20, 30, 760, 540)
            panel.tabs.setCurrentIndex(4)
            self.assertEqual(panel.language, "en")
            self.assertEqual(panel.tabs.currentIndex(), 4)
            self.assertFalse(panel.isModal())
            self.assertEqual(panel.windowModality(), Qt.WindowModality.NonModal)

            geometry = panel.geometry()
            panel.set_language("zh")

            self.assertEqual(panel.language, "zh")
            self.assertEqual(panel.tabs.currentIndex(), 4)
            self.assertEqual(panel.geometry(), geometry)
            self.assertEqual(panel.tabs.tabText(4), "SAS PRXMATCH")
        finally:
            panel.close()

    def test_copy_uses_complete_expression_only(self) -> None:
        from PySide6.QtWidgets import QApplication, QPushButton

        from clinical_data_viewer.ui.regex_help_panel import RegexHelpPanel

        panel = RegexHelpPanel()
        try:
            expression = "AETERM NOT RE '(?i)headache|migraine'"
            copy_button = next(
                button
                for button in panel.findChildren(QPushButton)
                if button.objectName() == "regexHelpCopyButton"
                and button.property("expression") == expression
            )
            copy_button.click()
            self.application.processEvents()
            self.assertEqual(QApplication.clipboard().text(), expression)
            self.assertEqual(panel.copy_status.text(), "已复制 / Copied")
        finally:
            panel.close()


@unittest.skipUnless(PYSIDE_AVAILABLE, "PySide6 is not installed")
class RegexHelpMainWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication

        cls.application = QApplication.instance() or QApplication([])

    def test_re_is_one_global_toggle_across_dataset_tabs(self) -> None:
        from clinical_data_viewer.domain import (
            DatasetHandle,
            DatasetMetadata,
            VariableMetadata,
        )
        from clinical_data_viewer.filter_history import FilterHistory
        from clinical_data_viewer.settings import AppSettings
        from clinical_data_viewer.temp_manager import TempManager
        from clinical_data_viewer.ui.main_window import MainWindow

        class TestSettings(AppSettings):
            def save(self, path=None):
                return None

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            window = MainWindow(
                TestSettings(),
                TempManager(root / "temp"),
                FilterHistory(root / "history.sqlite"),
            )

            def make_handle(name: str) -> DatasetHandle:
                dataset_directory = root / "temp" / name
                dataset_directory.mkdir(parents=True, exist_ok=True)
                metadata = DatasetMetadata(
                    name.upper(),
                    1,
                    (VariableMetadata("AETERM"),),
                )
                return DatasetHandle(
                    root / f"{name}.sas7bdat",
                    dataset_directory / f"{name}.tmp",
                    dataset_directory / "dataset.sqlite",
                    metadata,
                    1,
                    True,
                )

            first = window._make_dataset_tab(make_handle("first"))
            second = window._make_dataset_tab(make_handle("second"))
            window.tabs.addTab(first, "First")
            window.tabs.addTab(second, "Second")
            window.show()
            self.application.processEvents()
            try:
                self.assertEqual(
                    first.regexHelpButton.toolTip(), "Regex Help / 正则表达式帮助"
                )
                first.where_editor.setPlainText("AETERM RE 'pain'")
                first.regexHelpButton.click()
                self.application.processEvents()
                panel = window.regex_help_panel
                self.assertTrue(panel.isVisible())
                panel.set_language("zh")
                panel.tabs.setCurrentIndex(3)

                window.tabs.setCurrentWidget(second)
                second.regexHelpButton.click()
                self.assertFalse(panel.isVisible())
                self.assertIs(window.regex_help_panel, panel)

                first.regexHelpButton.click()
                self.assertTrue(panel.isVisible())
                self.assertEqual(panel.language, "zh")
                self.assertEqual(panel.tabs.currentIndex(), 3)
                self.assertEqual(first.where_editor.toPlainText(), "AETERM RE 'pain'")
            finally:
                window.close()
                self.application.processEvents()
