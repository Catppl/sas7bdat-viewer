"""Non-modal Regex V1 documentation panel."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QFontDatabase, QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .regex_help_content import TABS, RegexHelpExample, RegexHelpSection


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
        self.setWindowTitle("正则表达式帮助 / Regex Help")
        self.setModal(False)
        self.setWindowModality(Qt.WindowModality.NonModal)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, False)
        self.setMinimumSize(620, 420)
        self.resize(920, 680)
        self._language = "en"
        self._scroll_values: dict[int, int] = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(10, 8, 10, 8)
        root.setSpacing(8)

        language_row = QHBoxLayout()
        language_row.addStretch(1)
        self.chinese_button = QPushButton("中文")
        self.chinese_button.setObjectName("regexHelpChineseButton")
        self.chinese_button.setCheckable(True)
        self.chinese_button.clicked.connect(lambda: self.set_language("zh"))
        language_row.addWidget(self.chinese_button)
        self.english_button = QPushButton("English")
        self.english_button.setObjectName("regexHelpEnglishButton")
        self.english_button.setCheckable(True)
        self.english_button.clicked.connect(lambda: self.set_language("en"))
        language_row.addWidget(self.english_button)
        root.addLayout(language_row)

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
            page = self._build_tab_page(tab.sections)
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

    def _build_tab_page(self, sections: tuple[RegexHelpSection, ...]) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(14)
        for section in sections:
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
                layout.addWidget(self._build_examples(section.examples))
        layout.addStretch(1)
        return page

    def _build_examples(self, examples: tuple[RegexHelpExample, ...]) -> QWidget:
        container = QWidget()
        grid = QGridLayout(container)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(6)
        headers = ("用途", "Regex expression", "能匹配什么", "")
        if self._language == "en":
            headers = ("Purpose", "Regex expression", "Matches", "")
        for column, text in enumerate(headers):
            header = QLabel(text)
            header.setStyleSheet("font-weight: 600;")
            grid.addWidget(header, 0, column)
        fixed_font = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
        for row, example in enumerate(examples, start=1):
            purpose = (
                example.purpose_zh if self._language == "zh" else example.purpose_en
            )
            matches = (
                example.matches_zh if self._language == "zh" else example.matches_en
            )
            grid.addWidget(QLabel(purpose), row, 0)
            expression = QLineEdit(example.expression)
            expression.setObjectName("regexHelpExpression")
            expression.setReadOnly(True)
            expression.setFont(fixed_font)
            expression.setCursorPosition(0)
            grid.addWidget(expression, row, 1)
            match_label = QLabel(matches)
            match_label.setWordWrap(True)
            grid.addWidget(match_label, row, 2)
            copy_button = QPushButton("Copy")
            copy_button.setObjectName("regexHelpCopyButton")
            copy_button.setProperty("expression", example.expression)
            copy_button.setToolTip("复制表达式 / Copy expression")
            copy_button.clicked.connect(
                lambda _checked=False, value=example.expression: self._copy(value)
            )
            grid.addWidget(copy_button, row, 3)
        grid.setColumnStretch(1, 2)
        grid.setColumnStretch(2, 2)
        return container

    def _copy(self, expression: str) -> None:
        QApplication.clipboard().setText(expression)
        self.copy_status.setText("已复制 / Copied")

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
