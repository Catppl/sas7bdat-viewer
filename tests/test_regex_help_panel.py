from __future__ import annotations

import importlib.util
import os
import tempfile
import unittest
from pathlib import Path

PYSIDE_AVAILABLE = importlib.util.find_spec("PySide6") is not None


class RegexHelpContentTests(unittest.TestCase):
    def test_catalog_has_four_tabs_and_valid_complete_expressions(self) -> None:
        from clinical_data_viewer.ui.regex_help_content import (
            COMMON_EXAMPLES,
            TABS,
            all_copyable_examples,
        )
        from clinical_data_viewer.where_parser import parse_where

        self.assertEqual(len(TABS), 4)
        self.assertEqual(
            [tab.key for tab in TABS],
            ["quick_start", "common_examples", "syntax", "modifiers"],
        )
        self.assertEqual(TABS[1].key, "common_examples")
        self.assertEqual(len(COMMON_EXAMPLES), 25)
        examples = all_copyable_examples()
        self.assertEqual(len(examples), 62)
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
        self.assertIn("VARIABLE NOT RE 'headache|migraine'", expressions)
        self.assertIn("VARIABLE RE 'headache|migraine|dizziness'", expressions)
        self.assertIn("VARIABLE RE '^(ALT|AST|ALP)$'", expressions)
        self.assertTrue(all("AETERM" not in expression for expression in expressions))
        self.assertTrue(all("VALUE" not in expression for expression in expressions))
        self.assertTrue(all("TEXT" not in expression for expression in expressions))
        self.assertTrue(all("PARAMCD" not in expression for expression in expressions))
        self.assertTrue(all("VISIT" not in expression for expression in expressions))

    def test_teaching_values_match_their_selected_labels(self) -> None:
        from clinical_data_viewer.prx_compat import prxmatch_position
        from clinical_data_viewer.ui.regex_help_content import all_copyable_examples
        from clinical_data_viewer.where_parser import (
            Comparison,
            FunctionOperand,
            parse_where,
        )

        def collect_prx_comparison(expression):
            comparisons = []

            def collect(node) -> None:
                if (
                    isinstance(node, Comparison)
                    and isinstance(node.left, FunctionOperand)
                    and node.left.name == "PRXMATCH"
                ):
                    comparisons.append((node.operator, node.left.arguments[0].value))
                for field in getattr(node, "__dataclass_fields__", {}):
                    child = getattr(node, field)
                    if hasattr(child, "__dataclass_fields__"):
                        collect(child)
                    elif isinstance(child, tuple):
                        for item in child:
                            if hasattr(item, "__dataclass_fields__"):
                                collect(item)

            collect(expression)
            return comparisons

        for example in all_copyable_examples():
            expression = parse_where(example.expression)
            comparisons = collect_prx_comparison(expression)
            self.assertEqual(len(comparisons), 1, example.expression)
            operator, pattern = comparisons[0]
            selected_expected = operator == ">"
            for values, expected in (
                (example.selected_values, selected_expected),
                (example.not_selected_values, not selected_expected),
            ):
                for value in values:
                    actual = prxmatch_position(pattern, value) > 0
                    self.assertEqual(actual, expected, (example.expression, value))

    def test_reviewed_teaching_values_are_preserved_per_tab(self) -> None:
        from clinical_data_viewer.ui.regex_help_content import TABS

        quick_word = TABS[0].sections[0].examples[-1]
        common_word = TABS[1].sections[0].examples[6]
        syntax_word = TABS[2].sections[0].examples[20]
        syntax_exact_digits = TABS[2].sections[0].examples[11]
        modifier_multiline = TABS[3].sections[0].examples[1]
        modifier_combined = TABS[3].sections[0].examples[3]

        self.assertEqual(
            quick_word.selected_values, ("Chest pain", "pain in leg", "pain-related")
        )
        self.assertEqual(common_word.selected_values, quick_word.selected_values)
        self.assertEqual(syntax_word.selected_values, ("pain", "chest pain"))
        self.assertEqual(syntax_word.not_selected_values, ("painful", "backpain"))
        self.assertEqual(syntax_exact_digits.selected_values, ("2024", "0000"))
        self.assertEqual(syntax_exact_digits.not_selected_values, ("24", "20240"))
        self.assertIn("INFO\\nERROR: failed", modifier_multiline.matches_zh)
        self.assertIn("MY HEADACHE", modifier_combined.matches_zh)

        optional = next(
            example
            for section in TABS[1].sections
            for example in section.examples
            if example.expression == "VARIABLE RE 'colou?r'"
        )
        self.assertIn("匹配 color 或 colour", optional.matches_zh)
        self.assertIn("? 表示前面的字符可出现 0 次或 1 次", optional.matches_zh)
        self.assertIn("Matches color or colour", optional.matches_en)
        self.assertIn("preceding character optional", optional.matches_en)

        repetition = next(
            example
            for section in TABS[1].sections
            for example in section.examples
            if example.expression == "VARIABLE RE '^A{2,4}$'"
        )
        self.assertIn("^ 表示从值的开头开始", repetition.matches_zh)
        self.assertIn("末尾换行", repetition.matches_zh)
        self.assertIn("anchors the match at the start", repetition.matches_en)
        self.assertIn("at the end", repetition.matches_en)
        self.assertEqual(
            repetition.not_selected_values,
            ("A", "AAAAA", "SAA", "AAAB"),
        )

        negated_set = next(
            example
            for section in TABS[1].sections
            for example in section.examples
            if example.expression == r"VARIABLE RE '[^0-9]'"
        )
        self.assertEqual(negated_set.purpose_zh, "匹配非数字字符")
        self.assertEqual(negated_set.purpose_en, "Match a non-digit character")
        self.assertIn("任意位置的一个非数字字符", negated_set.matches_zh)
        self.assertIn(
            "does not mean the entire value contains no digits", negated_set.matches_en
        )

        syntax_negated_set = TABS[2].sections[0].examples[7]
        self.assertIn("^ 在 [] 外表示从值开头匹配", syntax_negated_set.matches_zh)
        self.assertIn("^[^0-9] 才表示以非数字字符开头", syntax_negated_set.matches_zh)
        self.assertIn(
            "outside [] anchors the match at the start", syntax_negated_set.matches_en
        )
        self.assertIn(
            "^[^0-9] means starts with a non-digit character",
            syntax_negated_set.matches_en,
        )

    def test_reviewed_boundary_examples_are_present(self) -> None:
        from clinical_data_viewer.ui.regex_help_content import TABS

        common = {e.expression: e for e in TABS[1].sections[0].examples}
        syntax = {e.expression: e for e in TABS[2].sections[0].examples}
        self.assertEqual(common["VARIABLE RE 'pain'"].purpose_en, "Contains text")
        week = common[r"VARIABLE RE '^Week \d+$'"]
        self.assertEqual(week.purpose_en, "Week + digits format")
        self.assertIn("Week24", week.not_selected_values)
        self.assertIn("Week 24 Unscheduled", week.not_selected_values)
        decimal = common[r"VARIABLE RE '^\d+\.\d+$'"]
        for value in ("-12.34", ".5", "12."):
            self.assertIn(value, decimal.not_selected_values)
        dot = syntax["VARIABLE RE '.'"]
        self.assertIn("AB", dot.selected_values)
        self.assertIn("\n", dot.not_selected_values)
        self.assertIn("xpainful", syntax[r"VARIABLE RE '\Bpain'"].selected_values)
        self.assertIn("ALT\n", common["VARIABLE RE '^ALT$'"].selected_values)
        self.assertIn("123\n", common[r"VARIABLE RE '^\d+$'"].selected_values)
        self.assertIn("末尾换行", syntax["VARIABLE RE 'ABC$'"].matches_zh)

    def test_quick_start_explains_viewer_sas_semantic_bridge(self) -> None:
        from clinical_data_viewer.ui.regex_help_content import TABS

        quick_start = TABS[0].sections[0]
        for body in (quick_start.body_zh, quick_start.body_en):
            self.assertIn("PRXMATCH", body)
            self.assertIn("RE", body)
            self.assertIn("NOT RE", body)
            self.assertIn("Copy", body)
            self.assertIn("VARIABLE RE 'headache'", body)
            self.assertIn("VARIABLE NOT RE 'headache'", body)
            self.assertNotIn("Apply", body)
        self.assertEqual(TABS[1].sections[0].body_zh, "")
        self.assertEqual(TABS[1].sections[0].body_en, "")
        self.assertEqual(TABS[2].sections[0].body_zh, "")
        self.assertEqual(TABS[2].sections[0].body_en, "")
        self.assertEqual(
            TABS[3].sections[0].body_zh,
            "当前只支持 i、m、s。修饰符会被规范化。未知或重复的修饰符会被拒绝。",
        )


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
        from PySide6.QtWidgets import QLabel

        from clinical_data_viewer.ui.regex_help_panel import RegexHelpPanel

        panel = RegexHelpPanel()
        try:
            panel.setGeometry(20, 30, 760, 540)
            panel.tabs.setCurrentIndex(3)
            self.assertEqual(panel.language, "en")
            self.assertEqual(panel.windowTitle(), "Regex Help")
            self.assertEqual(panel.chinese_button.text(), "中文")
            self.assertGreaterEqual(panel.chinese_button.minimumWidth(), 72)
            self.assertEqual(panel.tabs.currentIndex(), 3)
            self.assertFalse(panel.isModal())
            self.assertEqual(panel.windowModality(), Qt.WindowModality.NonModal)

            geometry = panel.geometry()
            panel.set_language("zh")

            self.assertEqual(panel.language, "zh")
            self.assertEqual(panel.windowTitle(), "正则表达式帮助")
            self.assertEqual(panel.tabs.currentIndex(), 3)
            self.assertEqual(panel.geometry(), geometry)
            self.assertEqual(panel.tabs.tabText(3), "修饰符")
            hint = panel.findChild(QLabel, "regexHelpExpandHint")
            self.assertEqual(hint.text(), "点击任意一行查看示例")
        finally:
            panel.close()

    def test_panel_exposes_only_the_four_supported_help_tabs(self) -> None:
        from clinical_data_viewer.ui.regex_help_panel import RegexHelpPanel

        panel = RegexHelpPanel()
        try:
            self.assertEqual(panel.tabs.count(), 4)
            titles = [panel.tabs.tabText(index) for index in range(panel.tabs.count())]
            self.assertEqual(
                titles,
                ["Quick Start", "Common Examples", "Syntax", "Modifiers"],
            )
            self.assertNotIn("SAS PRXMATCH", titles)
            self.assertNotIn("Unsupported", titles)
            self.assertNotIn("Tips", titles)
        finally:
            panel.close()

    def test_copy_uses_complete_expression_only(self) -> None:
        from PySide6.QtWidgets import QApplication, QPushButton

        from clinical_data_viewer.ui.regex_help_panel import RegexHelpPanel

        panel = RegexHelpPanel()
        try:
            expression = "VARIABLE NOT RE 'headache|migraine'"
            copy_button = next(
                button
                for button in panel.findChildren(QPushButton)
                if button.objectName() == "regexHelpCopyButton"
                and button.property("expression") == expression
            )
            copy_button.click()
            self.application.processEvents()
            self.assertEqual(QApplication.clipboard().text(), expression)
            self.assertEqual(copy_button.toolTip(), "Copy Viewer expression")
            self.assertEqual(panel.copy_status.text(), "Copied")
            panel.set_language("zh")
            self.assertEqual(panel.copy_status.text(), "已复制")
            zh_copy_button = next(
                button
                for button in panel.tabs.widget(0).findChildren(QPushButton)
                if button.objectName() == "regexHelpCopyButton"
                and button.property("expression") == expression
            )
            self.assertEqual(zh_copy_button.toolTip(), "复制 Viewer 表达式")
        finally:
            panel.close()

    def test_rows_expand_independently_and_expand_all_preserves_state(self) -> None:
        from PySide6.QtWidgets import QWidget

        from clinical_data_viewer.ui.regex_help_content import TABS
        from clinical_data_viewer.ui.regex_help_panel import RegexHelpPanel

        panel = RegexHelpPanel()
        try:
            self.assertEqual(panel.tabs.currentIndex(), 1)
            first = TABS[1].sections[0].examples[0]
            key = (TABS[1].key, 0, first.row_id)
            self.assertNotIn(key, panel._expanded_rows)
            panel._toggle_row(key)
            self.assertIn(key, panel._expanded_rows)
            detail = panel.findChild(
                QWidget,
                f"regexHelpDetail_{first.row_id}",
            )
            self.assertIsNotNone(detail)

            panel._set_all_expanded(TABS[1], 0, True)
            self.assertEqual(
                len(panel._expanded_rows), len(TABS[1].sections[0].examples)
            )
            panel.set_language("zh")
            self.assertEqual(
                len(panel._expanded_rows), len(TABS[1].sections[0].examples)
            )
            panel._set_all_expanded(TABS[1], 0, False)
            self.assertFalse(panel._expanded_rows)
        finally:
            panel.close()

    def test_common_examples_use_three_columns_and_one_value_per_line(self) -> None:
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QLabel, QWidget

        from clinical_data_viewer.ui.regex_help_content import TABS
        from clinical_data_viewer.ui.regex_help_panel import RegexHelpPanel

        panel = RegexHelpPanel()
        try:
            labels = {label.text() for label in panel.findChildren(QLabel)}
            self.assertIn("Purpose", labels)
            self.assertIn("Viewer RE", labels)
            self.assertIn("SAS PRXMATCH", labels)
            hint = panel.findChild(QLabel, "regexHelpExpandHint")
            self.assertIsNotNone(hint)
            self.assertIn("Click any row", hint.text())
            arrow = panel.tabs.widget(1).findChild(QLabel, "regexHelpExpandArrow")
            self.assertIsNotNone(arrow)
            self.assertEqual(arrow.text(), "▶")
            self.assertEqual(arrow.cursor().shape(), Qt.CursorShape.PointingHandCursor)
            self.assertIn("Click to expand", arrow.toolTip())

            first = TABS[1].sections[0].examples[0]
            key = (TABS[1].key, 0, first.row_id)
            arrow.clicked.emit()
            self.application.processEvents()
            self.assertIn(key, panel._expanded_rows)
            detail = panel.findChild(QWidget, f"regexHelpDetail_{first.row_id}")
            self.assertIsNotNone(detail)
            expanded_row = panel.tabs.widget(1).findChild(
                QWidget,
                f"regexHelpRow_{first.row_id}",
            )
            expanded_arrow = expanded_row.findChild(QLabel, "regexHelpExpandArrow")
            self.assertEqual(expanded_arrow.text(), "▼")
            detail_text = "\n".join(
                label.text() for label in detail.findChildren(QLabel)
            )
            self.assertNotIn("、", detail_text)
            self.assertIn('"Chest pain"\n"painful"', detail_text)
        finally:
            panel.close()

    def test_example_values_show_quotes_and_escapes_in_both_languages(self) -> None:
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QLabel

        from clinical_data_viewer.ui.regex_help_content import RegexHelpExample
        from clinical_data_viewer.ui.regex_help_panel import RegexHelpPanel

        example = RegexHelpExample(
            "VARIABLE RE '.'",
            "展示",
            "Display",
            "说明",
            "Explanation",
            selected_values=(
                "",
                " ",
                "ALT ",
                "A\tB",
                "A\nB",
                "A\rB",
                r"A\B",
                r"A\nB",
                'A"B',
                "<b>A</b>",
            ),
            not_selected_values=(),
        )
        expected_lines = (
            '""',
            '" "',
            '"ALT "',
            r'"A\tB"',
            r'"A\nB"',
            r'"A\rB"',
            r'"A\\B"',
            r'"A\\nB"',
            r'"A\"B"',
            '"<b>A</b>"',
        )
        panel = RegexHelpPanel()
        try:
            for language in ("en", "zh"):
                panel.set_language(language)
                detail = panel._detail_widget(example, "Explanation")
                selected = detail.findChild(QLabel, "regexHelpSelectedValues")
                not_selected = detail.findChild(QLabel, "regexHelpNotSelectedValues")
                self.assertIsNotNone(selected)
                self.assertIsNotNone(not_selected)
                self.assertEqual(selected.text().splitlines()[1:], list(expected_lines))
                self.assertEqual(selected.textFormat(), Qt.TextFormat.PlainText)
                self.assertEqual(not_selected.text().splitlines()[1:], ["—"])
                hint = detail.findChild(QLabel, "regexHelpValueHint")
                self.assertIn(r"\n", hint.text())
                self.assertEqual(example.selected_values[4], "A\nB")
                detail.deleteLater()
        finally:
            panel.close()

    def test_real_mouse_click_on_arrow_toggles_one_time(self) -> None:
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QLabel, QWidget

        from clinical_data_viewer.ui.regex_help_content import TABS
        from clinical_data_viewer.ui.regex_help_panel import RegexHelpPanel

        panel = RegexHelpPanel()
        try:
            panel.show()
            self.application.processEvents()
            example = TABS[1].sections[0].examples[0]
            key = (TABS[1].key, 0, example.row_id)
            arrow = panel.tabs.widget(1).findChild(QLabel, "regexHelpExpandArrow")

            QTest.mouseClick(arrow, Qt.MouseButton.LeftButton)
            self.application.processEvents()

            self.assertIn(key, panel._expanded_rows)
            self.assertIsNotNone(
                panel.findChild(QWidget, f"regexHelpDetail_{example.row_id}")
            )

            expanded_arrow = panel.tabs.widget(1).findChild(
                QLabel, "regexHelpExpandArrow"
            )
            QTest.mouseClick(expanded_arrow, Qt.MouseButton.LeftButton)
            self.application.processEvents()
            self.assertNotIn(key, panel._expanded_rows)
        finally:
            panel.close()

    def test_sas_column_uses_production_renderer_and_has_own_copy_payload(self) -> None:
        from PySide6.QtWidgets import QApplication, QPushButton

        from clinical_data_viewer.ui.regex_help_panel import RegexHelpPanel

        panel = RegexHelpPanel()
        try:
            sas_button = next(
                button
                for button in panel.findChildren(QPushButton)
                if button.objectName() == "regexHelpCopyButton"
                and button.property("copyKind") == "SAS"
                and "PRXMATCH" in str(button.property("expression"))
            )
            expression = str(sas_button.property("expression"))
            self.assertIn("PRXMATCH", expression)
            sas_button.click()
            self.application.processEvents()
            self.assertEqual(QApplication.clipboard().text(), expression)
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
                self.assertIn("#1676bd", first.regexHelpButton.styleSheet())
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

    def test_copy_sas_button_renders_current_regex_where_without_applying(
        self,
    ) -> None:
        from PySide6.QtWidgets import QApplication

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
            dataset_directory = root / "temp" / "source"
            dataset_directory.mkdir(parents=True, exist_ok=True)
            metadata = DatasetMetadata(
                "AE",
                1,
                (VariableMetadata("AETERM", kind="character", length=40),),
            )
            handle = DatasetHandle(
                root / "ae.sas7bdat",
                dataset_directory / "ae.tmp",
                dataset_directory / "dataset.sqlite",
                metadata,
                1,
                True,
            )
            tab = window._make_dataset_tab(handle)
            window.tabs.addTab(tab, "AE")
            window.tabs.setCurrentWidget(tab)
            text = "AETERM RE '(?i)headache' OR AETERM NOT RE 'migraine'"
            tab.where_editor.setPlainText(text)
            window._sync_dataset_actions(tab)
            self.assertEqual(tab.copy_sas_button.text(), "Copy")
            self.assertEqual(tab.copy_sas_button.toolTip(), "Copy")
            self.assertTrue(tab.copy_sas_button.isEnabled())
            tab.copy_sas_button.click()
            self.application.processEvents()
            self.assertEqual(
                QApplication.clipboard().text(),
                "(PRXMATCH('/headache/i', AETERM) > 0 or "
                "PRXMATCH('/migraine/', AETERM) = 0)",
            )
            self.assertEqual(tab.where_editor.toPlainText(), text)
            self.assertEqual(tab.applied_where, "")
            window.close()
            self.application.processEvents()
