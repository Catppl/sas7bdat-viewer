"""Non-modal, bilingual Regex V1 reference panel."""

from __future__ import annotations

import html
import json
import re
from functools import lru_cache

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFontDatabase, QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ..codegen.sas.filter_renderer import sas_filter_expression
from ..filter_ast import FilterAstSerializer
from ..where_parser import parse_where
from .regex_help_content import TABS, RegexHelpExample, RegexHelpSection, RegexHelpTab

_COLORS = {
    "variable": "#1976a8",
    "keyword": "#8e44ad",
    "modifier": "#2e8b57",
    "anchor": "#d97706",
    "class": "#0891b2",
    "plain": "#343a40",
    "delimiter": "#6b7280",
}
_TOKEN_RE = re.compile(r"(\\.|\(\?[ims]+\)|\^|\$|\\[bBDdSsWw]|[.*+?{}]|[|()\[\]])")


_PANEL_STYLE = """
QDialog#regexHelpPanel {
    background-color: #eaf4ff;
}
QDialog#regexHelpPanel QTabWidget::pane {
    background-color: #ffffff;
    border: 1px solid #c8deef;
}
QDialog#regexHelpPanel QScrollArea,
QDialog#regexHelpPanel #regexHelpPage {
    background-color: #ffffff;
}
QDialog#regexHelpPanel QTabBar::tab {
    background-color: #f4faff;
    border: 1px solid #c8deef;
    padding: 6px 10px;
}
QDialog#regexHelpPanel QTabBar::tab:selected {
    background-color: #d8edff;
    color: #0f4f78;
}
QDialog#regexHelpPanel QPushButton {
    background-color: #ffffff;
    border: 1px solid #b8d5e8;
    border-radius: 4px;
    padding: 4px 8px;
}
QDialog#regexHelpPanel QPushButton:checked {
    background-color: #1676bd;
    color: #ffffff;
}
QDialog#regexHelpPanel #regexHelpLanguageBar {
    background-color: #f4faff;
}
QDialog#regexHelpPanel #regexHelpLanguageBar QPushButton {
    background-color: #ffffff;
    border-color: #c8deef;
    color: #0f4f78;
}
QDialog#regexHelpPanel #regexHelpLanguageBar QPushButton:checked {
    background-color: #0f4f78;
    color: #ffffff;
}
"""


def _span(text: str, color: str) -> str:
    return f'<span style="color:{color}">{html.escape(text)}</span>'


def _highlight_expression(expression: str) -> str:
    """Highlight syntax for display only; copy always uses the source text."""

    match = re.match(
        r"^([A-Za-z_][A-Za-z0-9_]*)(\s+)(NOT\s+RE|RE)(\s+)(.*)$", expression
    )
    if match is None:
        return html.escape(expression)
    variable, whitespace, operator, after_operator, pattern = match.groups()
    output = _span(variable, _COLORS["variable"])
    output += html.escape(whitespace)
    output += _span(operator, _COLORS["keyword"])
    output += html.escape(after_operator)
    if len(pattern) >= 2 and pattern[0] == pattern[-1] == "'":
        output += _span("'", _COLORS["delimiter"])
        body = pattern[1:-1]
        cursor = 0
        for token in _TOKEN_RE.finditer(body):
            output += _span(body[cursor : token.start()], _COLORS["plain"])
            value = token.group(0)
            if value.startswith("(?"):
                color = _COLORS["modifier"]
            elif value.startswith("\\"):
                color = _COLORS["class"]
            elif value in {"^", "$", "*", "+", "?", "{", "}"}:
                color = _COLORS["anchor"]
            elif value in {"|", "(", ")", "[", "]"}:
                color = _COLORS["keyword"]
            else:
                color = _COLORS["plain"]
            output += _span(value, color)
            cursor = token.end()
        output += _span(body[cursor:], _COLORS["plain"])
        output += _span("'", _COLORS["delimiter"])
    else:
        output += _span(pattern, _COLORS["plain"])
    return output


def _highlight_sas_expression(expression: str) -> str:
    """Highlight the production SAS PRXMATCH WHERE expression."""

    match = re.match(
        r"^(PRXMATCH)\('/(.*?)/([ims]*)',\s*([A-Za-z_][A-Za-z0-9_]*)\)\s*([>=])\s*0$",
        expression,
    )
    if match is None:
        return html.escape(expression)
    function, body, modifiers, variable, operator = match.groups()
    output = _span(function, _COLORS["keyword"]) + html.escape("('/")
    cursor = 0
    for token in _TOKEN_RE.finditer(body):
        output += _span(body[cursor : token.start()], _COLORS["plain"])
        value = token.group(0)
        if value.startswith("\\"):
            color = _COLORS["class"]
        elif value in {"^", "$", "*", "+", "?", "{", "}"}:
            color = _COLORS["anchor"]
        elif value in {"|", "(", ")", "[", "]"}:
            color = _COLORS["keyword"]
        else:
            color = _COLORS["plain"]
        output += _span(value, color)
        cursor = token.end()
    output += _span(body[cursor:], _COLORS["plain"])
    output += html.escape("/")
    if modifiers:
        output += _span(modifiers, _COLORS["modifier"])
    output += html.escape("', ")
    output += _span(variable, _COLORS["variable"])
    output += html.escape(f") {operator} 0")
    return output


@lru_cache(maxsize=128)
def _sas_expression(expression: str) -> str:
    """Render the catalog expression through the production SAS renderer."""

    serialized = FilterAstSerializer(()).serialize(parse_where(expression))
    return sas_filter_expression(serialized)


class _ClickableLabel(QLabel):
    clicked = Signal()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)


class _ExampleRow(QFrame):
    clicked = Signal()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)


class RegexHelpPanel(QDialog):
    """One reusable, session-only, non-modal Regex Help window."""

    def __init__(self, parent=None) -> None:
        super().__init__(
            parent,
            Qt.WindowType.Tool
            | Qt.WindowType.WindowTitleHint
            | Qt.WindowType.WindowCloseButtonHint
            | Qt.WindowType.WindowMinMaxButtonsHint,
        )
        self.setObjectName("regexHelpPanel")
        self.setWindowTitle("Regex Help")
        self.setModal(False)
        self.setWindowModality(Qt.WindowModality.NonModal)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, False)
        self.setStyleSheet(_PANEL_STYLE)
        self.setMinimumSize(760, 440)
        self.resize(1040, 700)
        self._language = "en"
        self._scroll_values: dict[int, int] = {}
        self._expanded_rows: set[tuple[str, int, str]] = set()

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 8, 10, 8)
        root.setSpacing(8)
        language_bar = QWidget()
        language_bar.setObjectName("regexHelpLanguageBar")
        language_row = QHBoxLayout(language_bar)
        language_row.setContentsMargins(8, 4, 8, 4)
        language_row.addStretch(1)
        self.chinese_button = QPushButton("中文")
        self.chinese_button.setObjectName("regexHelpChineseButton")
        self.chinese_button.setMinimumWidth(72)
        self.chinese_button.setCheckable(True)
        self.chinese_button.clicked.connect(lambda: self.set_language("zh"))
        language_row.addWidget(self.chinese_button)
        self.english_button = QPushButton("English")
        self.english_button.setObjectName("regexHelpEnglishButton")
        self.english_button.setMinimumWidth(72)
        self.english_button.setCheckable(True)
        self.english_button.clicked.connect(lambda: self.set_language("en"))
        language_row.addWidget(self.english_button)
        root.addWidget(language_bar)

        self.tabs = QTabWidget()
        self.tabs.setObjectName("regexHelpTabs")
        root.addWidget(self.tabs, 1)
        self.copy_status = QLabel()
        self.copy_status.setObjectName("regexHelpCopyStatus")
        root.addWidget(self.copy_status)
        QShortcut(QKeySequence("Esc"), self, activated=self.hide)
        self._render_content()

    @property
    def language(self) -> str:
        return self._language

    def set_language(self, language: str) -> None:
        if language not in {"zh", "en"}:
            raise ValueError(f"Unsupported Regex Help language: {language}")
        if language == self._language:
            self._sync_language_buttons()
            return
        self._capture_scroll_values()
        current_index = self.tabs.currentIndex()
        self._language = language
        self._render_content(current_index=current_index)

    def _sync_language_buttons(self) -> None:
        self.chinese_button.setChecked(self._language == "zh")
        self.english_button.setChecked(self._language == "en")
        self.setWindowTitle(
            "正则表达式帮助" if self._language == "zh" else "Regex Help"
        )
        if self.copy_status.text() in {"已复制 / Copied", "已复制", "Copied"}:
            self.copy_status.setText("已复制" if self._language == "zh" else "Copied")

    def _capture_scroll_values(self) -> None:
        self._scroll_values = {
            index: self.tabs.widget(index).verticalScrollBar().value()
            for index in range(self.tabs.count())
            if isinstance(self.tabs.widget(index), QScrollArea)
        }

    def _render_content(self, *, current_index: int | None = None) -> None:
        if current_index is None:
            current_index = self.tabs.currentIndex()
        if current_index < 0:
            current_index = 1
        self.tabs.clear()
        for index, tab in enumerate(TABS):
            page = self._build_tab_page(tab)
            title = tab.title_zh if self._language == "zh" else tab.title_en
            scroll = QScrollArea()
            scroll.setObjectName(f"regexHelpScroll{index}")
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QScrollArea.Shape.NoFrame)
            scroll.setWidget(page)
            self.tabs.addTab(scroll, title)
            if index in self._scroll_values:
                scroll.verticalScrollBar().setValue(self._scroll_values[index])
        if self.tabs.count():
            self.tabs.setCurrentIndex(max(0, min(current_index, self.tabs.count() - 1)))
        self._sync_language_buttons()

    def _build_tab_page(self, tab: RegexHelpTab) -> QWidget:
        page = QWidget()
        page.setObjectName("regexHelpPage")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(14)
        for section_index, section in enumerate(tab.sections):
            heading = QLabel(
                section.title_zh if self._language == "zh" else section.title_en
            )
            heading.setStyleSheet("font-size: 16px; font-weight: 600;")
            layout.addWidget(heading)
            body = section.body_zh if self._language == "zh" else section.body_en
            if body:
                body_label = QLabel(body)
                body_label.setWordWrap(True)
                body_label.setTextInteractionFlags(
                    Qt.TextInteractionFlag.TextSelectableByMouse
                )
                layout.addWidget(body_label)
            if section.examples:
                layout.addWidget(self._build_examples(tab, section_index, section))
        layout.addStretch(1)
        return page

    def _build_examples(
        self, tab: RegexHelpTab, section_index: int, section: RegexHelpSection
    ) -> QWidget:
        container = QWidget()
        grid = QGridLayout(container)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(0)
        headers = ("用途", "Viewer RE", "SAS PRXMATCH")
        if self._language == "en":
            headers = ("Purpose", "Viewer RE", "SAS PRXMATCH")
        hint = QLabel(
            "点击任意一行查看示例"
            if self._language == "zh"
            else "Click any row to view examples"
        )
        hint.setObjectName("regexHelpExpandHint")
        hint.setStyleSheet("color: #4f6b7a; padding: 2px 2px 6px;")
        grid.addWidget(hint, 0, 0, 1, 3)
        for text, column in zip(headers, range(3)):
            header = QLabel(text)
            header.setStyleSheet("font-weight: 600; padding: 4px 2px;")
            grid.addWidget(header, 1, column)

        fixed_font = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
        row = 2
        for example in section.examples:
            key = (tab.key, section_index, example.row_id)
            purpose = (
                example.purpose_zh if self._language == "zh" else example.purpose_en
            )
            detail = (
                example.matches_zh if self._language == "zh" else example.matches_en
            )
            row_widget = _ExampleRow()
            row_widget.setObjectName(f"regexHelpRow_{example.row_id}")
            row_widget.setCursor(Qt.CursorShape.PointingHandCursor)
            row_widget.setStyleSheet(
                "QFrame { border-bottom: 1px solid #e4edf4; }"
                "QFrame:hover { background: #eaf4ff; }"
            )
            row_layout = QGridLayout(row_widget)
            row_layout.setContentsMargins(0, 5, 0, 5)
            row_layout.setHorizontalSpacing(8)
            expanded = key in self._expanded_rows
            arrow = _ClickableLabel("▼" if expanded else "▶")
            arrow.setObjectName("regexHelpExpandArrow")
            arrow.setAlignment(Qt.AlignmentFlag.AlignCenter)
            arrow.setFixedSize(22, 22)
            arrow.setCursor(Qt.CursorShape.PointingHandCursor)
            if expanded:
                arrow.setToolTip(
                    "收起示例" if self._language == "zh" else "Collapse example"
                )
            else:
                arrow.setToolTip(
                    "点击展开示例"
                    if self._language == "zh"
                    else "Click to expand example"
                )
            arrow.setStyleSheet(
                "QLabel { color: #1676bd; background: #eaf4ff; "
                "border: 1px solid #b8d5e8; border-radius: 11px; "
                "font-weight: 600; }"
                "QLabel:hover { color: #ffffff; background: #1676bd; }"
            )
            arrow.clicked.connect(row_widget.clicked)
            purpose_label = _ClickableLabel(purpose)
            purpose_label.setWordWrap(True)
            purpose_label.clicked.connect(row_widget.clicked)
            viewer_label = _ClickableLabel()
            viewer_label.setTextFormat(Qt.TextFormat.RichText)
            viewer_label.setText(_highlight_expression(example.expression))
            viewer_label.setFont(fixed_font)
            viewer_label.setTextInteractionFlags(
                Qt.TextInteractionFlag.TextSelectableByMouse
            )
            viewer_label.clicked.connect(row_widget.clicked)
            viewer_copy = self._copy_button(example.expression, "Viewer")
            sas = _sas_expression(example.expression)
            sas_label = _ClickableLabel()
            sas_label.setTextFormat(Qt.TextFormat.RichText)
            sas_label.setText(_highlight_sas_expression(sas))
            sas_label.setFont(fixed_font)
            sas_label.setTextInteractionFlags(
                Qt.TextInteractionFlag.TextSelectableByMouse
            )
            sas_label.clicked.connect(row_widget.clicked)
            sas_copy = self._copy_button(sas, "SAS")
            purpose_cell = self._cell(arrow, purpose_label, stretch_index=1)
            viewer_cell = self._cell(viewer_label, viewer_copy, stretch_index=0)
            sas_cell = self._cell(sas_label, sas_copy, stretch_index=0)
            for widget, column in (
                (purpose_cell, 0),
                (viewer_cell, 1),
                (sas_cell, 2),
            ):
                row_layout.addWidget(widget, 0, column)
            row_layout.setColumnStretch(0, 1)
            row_layout.setColumnStretch(1, 2)
            row_layout.setColumnStretch(2, 3)
            row_widget.clicked.connect(lambda key=key: self._toggle_row(key))
            grid.addWidget(row_widget, row, 0, 1, 3)
            row += 1
            if key in self._expanded_rows:
                grid.addWidget(self._detail_widget(example, detail), row, 0, 1, 3)
                row += 1

        controls = QHBoxLayout()
        controls.addStretch(1)
        expand = QPushButton("全部展开" if self._language == "zh" else "Expand all")
        expand.setObjectName("regexHelpExpandAllButton")
        expand.clicked.connect(lambda: self._set_all_expanded(tab, section_index, True))
        collapse = QPushButton("全部折叠" if self._language == "zh" else "Collapse all")
        collapse.setObjectName("regexHelpCollapseAllButton")
        collapse.clicked.connect(
            lambda: self._set_all_expanded(tab, section_index, False)
        )
        controls.addWidget(expand)
        controls.addWidget(collapse)
        grid.addLayout(controls, row, 0, 1, 3)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 2)
        grid.setColumnStretch(2, 3)
        return container

    @staticmethod
    def _cell(*widgets: QWidget, stretch_index: int | None = None) -> QWidget:
        cell = QWidget()
        layout = QHBoxLayout(cell)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        for index, widget in enumerate(widgets):
            layout.addWidget(widget, 1 if index == stretch_index else 0)
        return cell

    def _copy_button(self, value: str, kind: str) -> QPushButton:
        button = QPushButton()
        button.setObjectName("regexHelpCopyButton")
        button.setText("⧉")
        button.setFixedWidth(30)
        if kind == "Viewer":
            tooltip = (
                "复制 Viewer 表达式"
                if self._language == "zh"
                else "Copy Viewer expression"
            )
        else:
            tooltip = "复制 SAS WHERE" if self._language == "zh" else "Copy SAS WHERE"
        button.setToolTip(tooltip)
        button.setProperty("expression", value)
        button.setProperty("copyKind", kind)
        button.clicked.connect(lambda _checked=False, value=value: self._copy(value))
        return button

    def _detail_widget(self, example: RegexHelpExample, detail: str) -> QWidget:
        detail_widget = QWidget()
        detail_widget.setObjectName(f"regexHelpDetail_{example.row_id}")
        detail_widget.setStyleSheet("background: #f8fafc; padding: 8px;")
        layout = QVBoxLayout(detail_widget)
        explanation = QLabel(detail)
        explanation.setWordWrap(True)
        layout.addWidget(explanation)
        value_hint = QLabel(
            '值以双引号显示；"" 是空字符串，" " 是一个空格，— 表示没有示例。'
            r"\t = Tab，\n = 换行，\r = 回车，\\ = 字面反斜杠。"
            if self._language == "zh"
            else 'Values are quoted: "" is empty; " " is one space; — means no examples. '
            r"\t = tab, \n = newline, \r = carriage return, \\ = literal backslash."
        )
        value_hint.setObjectName("regexHelpValueHint")
        value_hint.setTextFormat(Qt.TextFormat.PlainText)
        value_hint.setWordWrap(True)
        layout.addWidget(value_hint)
        columns = QHBoxLayout()
        selected_title = "选中的值" if self._language == "zh" else "Selected values"
        not_selected_title = (
            "未选中的值" if self._language == "zh" else "Not selected values"
        )
        selected_values = (
            "\n".join(
                json.dumps(value, ensure_ascii=False)
                for value in example.selected_values
            )
            or "—"
        )
        not_selected_values = (
            "\n".join(
                json.dumps(value, ensure_ascii=False)
                for value in example.not_selected_values
            )
            or "—"
        )
        selected = QLabel(f"✓ {selected_title}\n{selected_values}")
        selected.setObjectName("regexHelpSelectedValues")
        selected.setStyleSheet("color: #198754; font-weight: 600;")
        not_selected = QLabel(f"✕ {not_selected_title}\n{not_selected_values}")
        not_selected.setObjectName("regexHelpNotSelectedValues")
        not_selected.setStyleSheet("color: #c0392b; font-weight: 600;")
        for values_label in (selected, not_selected):
            values_label.setTextFormat(Qt.TextFormat.PlainText)
            values_label.setTextInteractionFlags(
                Qt.TextInteractionFlag.TextSelectableByMouse
            )
            values_label.setWordWrap(True)
        columns.addWidget(selected)
        columns.addWidget(not_selected)
        columns.addStretch(1)
        layout.addLayout(columns)
        return detail_widget

    def _toggle_row(self, key: tuple[str, int, str]) -> None:
        if key in self._expanded_rows:
            self._expanded_rows.remove(key)
        else:
            self._expanded_rows.add(key)
        self._refresh_tab_page(self.tabs.currentIndex())

    def _set_all_expanded(
        self, tab: RegexHelpTab, section_index: int, expanded: bool
    ) -> None:
        keys = {
            (tab.key, section_index, example.row_id)
            for example in tab.sections[section_index].examples
        }
        if expanded:
            self._expanded_rows.update(keys)
        else:
            self._expanded_rows.difference_update(keys)
        self._refresh_tab_page(self.tabs.currentIndex())

    def _refresh_tab_page(self, index: int) -> None:
        """Refresh only the active tab after an expansion change."""

        if not 0 <= index < len(TABS):
            return
        scroll = self.tabs.widget(index)
        if not isinstance(scroll, QScrollArea):
            return
        scroll_value = scroll.verticalScrollBar().value()
        old_page = scroll.takeWidget()
        if old_page is not None:
            old_page.deleteLater()
        scroll.setWidget(self._build_tab_page(TABS[index]))
        scroll.verticalScrollBar().setValue(scroll_value)

    def _copy(self, expression: str) -> None:
        QApplication.clipboard().setText(expression)
        self.copy_status.setText("已复制" if self._language == "zh" else "Copied")

    def showEvent(self, event) -> None:
        screen = self.screen() or QGuiApplication.primaryScreen()
        if screen is not None:
            available = screen.availableGeometry()
            width = min(self.width(), available.width())
            height = min(self.height(), available.height())
            if width != self.width() or height != self.height():
                self.resize(width, height)
            x = min(max(self.x(), available.left()), available.right() - width + 1)
            y = min(max(self.y(), available.top()), available.bottom() - height + 1)
            self.move(x, y)
        super().showEvent(event)

    def reject(self) -> None:
        self.hide()

    def closeEvent(self, event) -> None:
        self.hide()
        event.ignore()


__all__ = ["RegexHelpPanel"]
