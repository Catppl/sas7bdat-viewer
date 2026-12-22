from __future__ import annotations

from PySide6.QtCore import QRect, QRegularExpression, QSize, Qt, Signal
from PySide6.QtGui import (
    QAction,
    QActionGroup,
    QColor,
    QFont,
    QKeyEvent,
    QKeySequence,
    QPainter,
    QPaintEvent,
    QResizeEvent,
    QShortcut,
    QSyntaxHighlighter,
    QTextCharFormat,
)
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMenu,
    QPlainTextEdit,
    QPushButton,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from ..column_filters import ColumnFilterSpec, combine_filters, compose_where_text
from ..dataset_utils import is_analysis_dataset
from ..domain import DatasetHandle, FindResult, PageResult, SortSpec
from ..edition import BASE_CAPABILITIES, ViewerCapabilities
from ..filter_ast import FilterAstSerializer
from ..filter_engine import CompiledFilter
from ..table_model import DatasetTableModel
from ..where_parser import Expression, parse_where
from .copy_table import MANUAL_HIGHLIGHTS, CopyTableView
from .filter_header import FilterHeaderView

XPT_SUBMISSION_SIZE_BYTES = 5_000_000_000


def xpt_submission_warning_text(handle: DatasetHandle) -> str:
    """Return the persistent FDA XPT-size reminder for an opened source."""
    if (
        handle.kind != "sas"
        or handle.source_path.suffix.lower() != ".xpt"
        or handle.source_size_bytes is None
        or handle.source_size_bytes <= XPT_SUBMISSION_SIZE_BYTES
    ):
        return ""
    size_gb = handle.source_size_bytes / 1_000_000_000
    return (
        f"Submission warning: This XPT file is {size_gb:.2f} GB. FDA recommends "
        "splitting individual datasets larger than 5 GB into files no larger "
        "than 5 GB before submission."
    )


class WhereEditor(QPlainTextEdit):
    apply_requested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.line_number_area = LineNumberArea(self)
        self.blockCountChanged.connect(self._update_line_number_width)
        self.updateRequest.connect(self._update_line_number_area)
        self._update_line_number_width()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if (
            event.key() in {Qt.Key_Return, Qt.Key_Enter}
            and event.modifiers() & Qt.ControlModifier
        ):
            self.apply_requested.emit()
            event.accept()
            return
        super().keyPressEvent(event)

    def line_number_width(self) -> int:
        digits = max(1, len(str(max(1, self.blockCount()))))
        return 10 + self.fontMetrics().horizontalAdvance("9") * digits

    def _update_line_number_width(self, _count: int = 0) -> None:
        self.setViewportMargins(self.line_number_width(), 0, 0, 0)

    def _update_line_number_area(self, rectangle: QRect, vertical_delta: int) -> None:
        if vertical_delta:
            self.line_number_area.scroll(0, vertical_delta)
        else:
            self.line_number_area.update(
                0, rectangle.y(), self.line_number_area.width(), rectangle.height()
            )
        if rectangle.contains(self.viewport().rect()):
            self._update_line_number_width()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        contents = self.contentsRect()
        self.line_number_area.setGeometry(
            QRect(
                contents.left(),
                contents.top(),
                self.line_number_width(),
                contents.height(),
            )
        )

    def paint_line_numbers(self, event: QPaintEvent) -> None:
        painter = QPainter(self.line_number_area)
        painter.fillRect(event.rect(), QColor("#f5f5f5"))
        painter.setPen(QColor("#777777"))
        block = self.firstVisibleBlock()
        number = block.blockNumber()
        top = round(
            self.blockBoundingGeometry(block).translated(self.contentOffset()).top()
        )
        bottom = top + round(self.blockBoundingRect(block).height())
        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible() and bottom >= event.rect().top():
                painter.drawText(
                    0,
                    top,
                    self.line_number_area.width() - 6,
                    self.fontMetrics().height(),
                    Qt.AlignRight,
                    str(number + 1),
                )
            block = block.next()
            top = bottom
            bottom = top + round(self.blockBoundingRect(block).height())
            number += 1


class LineNumberArea(QWidget):
    def __init__(self, editor: WhereEditor) -> None:
        super().__init__(editor)
        self.editor = editor

    def sizeHint(self) -> QSize:
        return QSize(self.editor.line_number_width(), 0)

    def paintEvent(self, event: QPaintEvent) -> None:
        self.editor.paint_line_numbers(event)


class WhereHighlighter(QSyntaxHighlighter):
    def __init__(self, document) -> None:
        super().__init__(document)
        keyword_format = QTextCharFormat()
        keyword_format.setForeground(QColor("#0067b8"))
        keyword_format.setFontWeight(QFont.DemiBold)
        self.keyword = (
            QRegularExpression(
                r"\b(?:AND|OR|NOT|IN|CONTAINS|MISSING|IS|NULL|BETWEEN|LIKE|ESCAPE|EQ|NE|GT|LT|GE|LE|INDEX|FIND|UPCASE|LOWCASE|RE|PRXMATCH|STRIP|COMPRESS|SCAN|SUBSTR|COUNTW)\b",
                QRegularExpression.CaseInsensitiveOption,
            ),
            keyword_format,
        )
        string_format = QTextCharFormat()
        string_format.setForeground(QColor("#d13438"))
        self.string = (
            QRegularExpression(r"(?:\"(?:\"\"|[^\"])*\"|'(?:''|[^'])*')"),
            string_format,
        )

    def highlightBlock(self, text: str) -> None:
        for expression, text_format in (self.keyword, self.string):
            iterator = expression.globalMatch(text)
            while iterator.hasNext():
                match = iterator.next()
                self.setFormat(
                    match.capturedStart(), match.capturedLength(), text_format
                )


class DatasetTab(QWidget):
    page_requested = Signal(int, int, int)
    apply_requested = Signal(str)
    clear_requested = Signal()
    history_requested = Signal()
    copy_sas_where_requested = Signal(str)
    sort_changed = Signal(object)
    find_requested = Signal(str, bool, int, int)
    column_filter_requested = Signal(str)
    proc_means_requested = Signal(str)
    settings_requested = Signal()
    compare_rows_requested = Signal(object)
    clear_comparison_requested = Signal()
    analysis_invalidated = Signal()
    comparison_invalidated = Signal()
    source_navigation_requested = Signal(int, str)
    proc_means_drilldown_requested = Signal(int, str, str)
    proc_means_vertical_drilldown_requested = Signal(int, str, str)
    baseline_characteristics_drilldown_requested = Signal(int, str, str)
    categorical_drilldown_requested = Signal(int, str, str)
    rule_based_drilldown_requested = Signal(int, str, str)
    ae_table_drilldown_requested = Signal(int, str, str)
    change_from_baseline_drilldown_requested = Signal(int, str, str)
    shift_table_drilldown_requested = Signal(int, str, str)
    shift_table_header_drilldown_requested = Signal(str)
    column_encoding_requested = Signal(str, str)
    efficacy_continuous_drilldown_requested = Signal(int, str, str)
    efficacy_categorical_drilldown_requested = Signal(int, str, str)
    efficacy_categorical_header_drilldown_requested = Signal(str)
    regex_help_requested = Signal()

    def __init__(
        self,
        handle: DatasetHandle,
        page_size: int,
        parent=None,
        *,
        apply_sas_date_time_formats: bool = False,
        capabilities: ViewerCapabilities = BASE_CAPABILITIES,
    ) -> None:
        super().__init__(parent)
        self.handle = handle
        self.capabilities = capabilities
        self.advanced_visible = False
        self.visible_columns = [
            variable.name
            for variable in handle.metadata.variables
            if variable.name not in handle.metadata.advanced_columns
        ]
        self.where_compiled_filter = CompiledFilter("", ())
        self.column_filters: dict[str, ColumnFilterSpec] = {}
        self.compiled_filter = CompiledFilter("", ())
        self.applied_where = ""
        self._committed_manual_expression: Expression | None = None
        self.materialized_where = False
        self._last_synced_where_text = ""
        self.pending_history_text = ""
        self.generation = 0
        self.recount_next = False
        self.cache_complete = handle.cache_complete
        self.cache_failed = False
        self.reload_in_progress = False
        self._pending_selection: tuple[int, int] | None = None
        self._page_size = page_size
        self.apply_sas_date_time_formats = apply_sas_date_time_formats
        # Per-tab display choices; the source file and normal cache remain unchanged.
        self.display_encodings: dict[str, str] = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(3)
        self.cache_notice = QLabel()
        self.cache_notice.setObjectName("cacheNotice")
        self.cache_notice.setVisible(not self.cache_complete)
        layout.addWidget(self.cache_notice)

        self.schema_notice = QLabel()
        self.schema_notice.setObjectName("cacheNotice")
        self.schema_notice.setWordWrap(True)
        messages = [
            message for _name, message in handle.metadata.warning_column_messages
        ]
        self.schema_notice.setText(
            "Schema warning: " + " ".join(messages) if messages else ""
        )
        self.schema_notice.setVisible(bool(messages))
        layout.addWidget(self.schema_notice)

        self.context_notice = QLabel()
        self.context_notice.setObjectName("contextNotice")
        self.context_notice.setWordWrap(True)
        self.context_notice.hide()
        layout.addWidget(self.context_notice)

        self.find_frame = QFrame()
        self.find_frame.setObjectName("findBar")
        find_layout = QHBoxLayout(self.find_frame)
        find_layout.setContentsMargins(6, 3, 6, 3)
        find_layout.addWidget(QLabel("Find:"))
        self.find_editor = QLineEdit()
        self.find_editor.setPlaceholderText("Search text in displayed columns")
        self.find_editor.returnPressed.connect(lambda: self._request_find(True))
        find_layout.addWidget(self.find_editor, 1)
        previous_button = QPushButton("Previous")
        previous_button.clicked.connect(lambda: self._request_find(False))
        find_layout.addWidget(previous_button)
        next_button = QPushButton("Next")
        next_button.clicked.connect(lambda: self._request_find(True))
        find_layout.addWidget(next_button)
        self.find_status = QLabel("")
        find_layout.addWidget(self.find_status)
        close_find = QPushButton("×")
        close_find.setFixedWidth(28)
        close_find.clicked.connect(self.find_frame.hide)
        find_layout.addWidget(close_find)
        self.find_frame.hide()
        layout.addWidget(self.find_frame)

        self.filter_frame = QFrame()
        self.filter_frame.setObjectName("columnFilterBar")
        self.filter_layout = QHBoxLayout(self.filter_frame)
        self.filter_layout.setContentsMargins(6, 3, 6, 3)
        self.filter_layout.setSpacing(4)
        self.filter_layout.addWidget(QLabel("Column filters:"))
        self.filter_layout.addStretch(1)
        clear_columns = QPushButton("Clear All")
        clear_columns.clicked.connect(self.clear_column_filters)
        self.filter_layout.addWidget(clear_columns)
        self.filter_frame.hide()
        layout.addWidget(self.filter_frame)

        self.table = CopyTableView(capabilities=capabilities)
        self.table.setProperty("pairedDataset", bool(handle.metadata.pair_id_column))
        self.table.setProperty(
            "allowProcMeans",
            capabilities.simple_statistics and is_analysis_dataset(handle),
        )
        self.table.setProperty("allowManualHighlights", handle.kind != "compare")
        self.filter_header = FilterHeaderView(self.table)
        self.table.setHorizontalHeader(self.filter_header)
        self.filter_header.setSectionsMovable(False)
        self.filter_header.setDefaultSectionSize(120)
        self.filter_header.setMinimumSectionSize(40)
        self.filter_header.setSortIndicatorShown(False)
        self.filter_header.sectionClicked.connect(self._header_clicked)
        self.filter_header.sectionDoubleClicked.connect(self._header_double_clicked)
        self.filter_header.filter_requested.connect(self._request_column_filter)
        self.filter_header.setContextMenuPolicy(Qt.CustomContextMenu)
        self.filter_header.customContextMenuRequested.connect(
            self._show_header_context_menu
        )
        self.table.verticalHeader().setDefaultSectionSize(22)
        self.table.verticalHeader().setSectionsClickable(True)
        self.table.proc_means_requested.connect(self.proc_means_requested)
        self.table.settings_requested.connect(self.settings_requested)
        self.table.compare_rows_requested.connect(self.compare_rows_requested)
        self.table.clear_comparison_requested.connect(self.clear_comparison_requested)
        self.table.manual_highlight_requested.connect(self._set_manual_row_highlight)
        self.table.clear_manual_highlight_requested.connect(
            self._clear_manual_row_highlight
        )
        self.table.clear_all_manual_highlights_requested.connect(
            lambda: self.model.clear_all_manual_highlights()
        )
        self.table.doubleClicked.connect(self._cell_double_clicked)
        self.table.drilldown_requested.connect(self._cell_double_clicked)
        layout.addWidget(self.table, 1)

        self.xpt_submission_warning = QLabel(xpt_submission_warning_text(handle))
        self.xpt_submission_warning.setObjectName("xptSubmissionWarning")
        self.xpt_submission_warning.setWordWrap(True)
        self.xpt_submission_warning.setVisible(bool(self.xpt_submission_warning.text()))
        layout.addWidget(self.xpt_submission_warning)

        where_frame = QFrame()
        where_frame.setObjectName("wherePanel")
        where_frame.setFrameShape(QFrame.StyledPanel)
        where_layout = QVBoxLayout(where_frame)
        where_layout.setContentsMargins(6, 4, 6, 5)
        where_layout.setSpacing(3)
        where_title_row = QHBoxLayout()
        where_title = QLabel("WHERE")
        where_title.setObjectName("whereTitle")
        where_title_row.addWidget(where_title)
        where_title_row.addStretch(1)
        self.regexHelpButton = QPushButton("RE")
        self.regex_help_button = self.regexHelpButton
        self.regexHelpButton.setObjectName("regexHelpButton")
        self.regexHelpButton.setToolTip("Regex Help / 正则表达式帮助")
        self.regexHelpButton.setFixedWidth(44)
        self.regexHelpButton.setStyleSheet(
            "QPushButton#regexHelpButton {"
            " background: #1676bd; border-color: #0f66a6; color: #ffffff;"
            " font-weight: 600; min-width: 0; padding: 5px 8px; }"
            "QPushButton#regexHelpButton:hover { background: #0f6cab; }"
            "QPushButton#regexHelpButton:pressed { background: #0b578d; }"
        )
        self.regexHelpButton.clicked.connect(self.regex_help_requested)
        where_title_row.addWidget(self.regexHelpButton)
        where_layout.addLayout(where_title_row)
        self.where_editor = WhereEditor()
        self.where_highlighter = WhereHighlighter(self.where_editor.document())
        self.where_editor.setPlaceholderText(
            'AESER = "Y" and TRTEMFL = "Y" and USUBJID = "101-001"'
        )
        self.where_editor.setMaximumHeight(78)
        self.where_editor.textChanged.connect(self._sync_copy_sas_button)
        self.where_editor.apply_requested.connect(self._emit_apply)
        where_layout.addWidget(self.where_editor)
        buttons = QHBoxLayout()
        self.apply_button = QPushButton("Apply")
        self.apply_button.setDefault(True)
        self.apply_button.clicked.connect(self._emit_apply)
        self.copy_sas_button = QPushButton("Copy")
        self.copy_sas_button.setObjectName("copySasWhereButton")
        self.copy_sas_button.setToolTip("Copy")
        self.copy_sas_button.setEnabled(False)
        self.copy_sas_button.clicked.connect(
            lambda: self.copy_sas_where_requested.emit(self.where_editor.toPlainText())
        )
        self.clear_button = QPushButton("Clear")
        self.clear_button.clicked.connect(self.clear_requested)
        history_button = QPushButton("History")
        history_button.clicked.connect(self.history_requested)
        buttons.addWidget(self.apply_button)
        buttons.addWidget(self.copy_sas_button)
        buttons.addWidget(self.clear_button)
        buttons.addWidget(history_button)
        buttons.addStretch(1)
        where_layout.addLayout(buttons)
        layout.addWidget(where_frame)
        self._install_model()
        QShortcut(QKeySequence.Find, self, activated=self.show_find)
        QShortcut(QKeySequence("F3"), self, activated=lambda: self._request_find(True))
        QShortcut(
            QKeySequence("Shift+F3"),
            self,
            activated=lambda: self._request_find(False),
        )
        QShortcut(QKeySequence("Ctrl+G"), self, activated=self.prompt_goto_row)
        self.set_cache_state(
            handle.cached_row_count,
            handle.metadata.row_count,
            handle.cache_complete,
            handle.total_rows_known,
        )

    def _install_model(self) -> None:
        old_model = self.table.model()
        self.model = DatasetTableModel(
            self.handle.metadata,
            self.visible_columns,
            self._page_size,
            apply_sas_date_time_formats=self.apply_sas_date_time_formats,
        )
        self.model.page_requested.connect(
            lambda offset, limit: self.page_requested.emit(
                self.generation, offset, limit
            )
        )
        self.model.sort_requested.connect(self._sort_requested)
        self.model.page_loaded.connect(self._finish_pending_selection)
        self.table.setModel(self.model)
        if old_model:
            old_model.deleteLater()

    def set_apply_sas_date_time_formats(self, enabled: bool) -> None:
        self.apply_sas_date_time_formats = enabled
        self.model.set_apply_sas_date_time_formats(enabled)

    def set_context_notice(self, text: str) -> None:
        self.context_notice.setText(text)
        self.context_notice.setVisible(bool(text))

    def set_source_row_highlights(self, colors: dict[int, str]) -> None:
        self.model.set_source_row_highlights(colors)

    def set_materialized_where_description(self, text: str) -> None:
        self.materialized_where = True
        self.where_editor.setPlainText(text)
        self.where_editor.setReadOnly(True)
        self.apply_button.setEnabled(False)

    def start(self) -> None:
        initial_count = (
            self.handle.metadata.row_count
            if self.cache_complete
            else self.handle.cached_row_count
        )
        self.model.reset_query(filtered_count=initial_count)

    def _emit_apply(self) -> None:
        if not self.cache_complete or not self.visible_columns:
            return
        self.apply_requested.emit(self.where_editor.toPlainText())

    def _sync_copy_sas_button(self) -> None:
        button = getattr(self, "copy_sas_button", None)
        if button is not None:
            button.setEnabled(
                not self.materialized_where
                and bool(self.where_editor.toPlainText().strip())
            )

    def _sort_requested(self, sort: SortSpec) -> None:
        self.comparison_invalidated.emit()
        self.generation += 1
        self.recount_next = False
        self.sort_changed.emit(sort)
        self.model.reset_query(filtered_count=self.model.filtered_count)

    def _header_clicked(self, column: int) -> None:
        if not self.cache_complete:
            return
        if not 0 <= column < len(self.visible_columns):
            return
        current = self.model.sort_spec
        ascending = (
            not current.ascending
            if current and current.variable == self.visible_columns[column]
            else True
        )
        self.table.horizontalHeader().setSortIndicatorShown(True)
        self.table.horizontalHeader().setSortIndicator(
            column, Qt.AscendingOrder if ascending else Qt.DescendingOrder
        )
        self.model.sort(column, Qt.AscendingOrder if ascending else Qt.DescendingOrder)

    def set_visible_columns(self, columns: list[str]) -> None:
        allowed = set(self.available_columns())
        columns = [column for column in columns if column in allowed]
        if columns == self.visible_columns:
            return
        self.visible_columns = list(columns)
        self.generation += 1
        self.recount_next = False
        self.model.reset_query(
            columns=self.visible_columns, filtered_count=self.model.filtered_count
        )
        self.apply_button.setEnabled(self.cache_complete and bool(self.visible_columns))
        self._sync_filtered_headers()

    def available_columns(self) -> list[str]:
        advanced = set(self.handle.metadata.advanced_columns)
        return [
            variable.name
            for variable in self.handle.metadata.variables
            if self.advanced_visible or variable.name not in advanced
        ]

    def set_advanced_visible(self, visible: bool) -> None:
        if self.handle.kind != "compare" or visible == self.advanced_visible:
            return
        advanced = set(self.handle.metadata.advanced_columns)
        self.advanced_visible = visible
        if visible:
            ordered = [variable.name for variable in self.handle.metadata.variables]
            selected = set(self.visible_columns) | advanced
            columns = [name for name in ordered if name in selected]
        else:
            columns = [name for name in self.visible_columns if name not in advanced]
        self.set_visible_columns(columns)

    def _cell_double_clicked(self, index) -> None:
        if not index.isValid():
            return
        column_name = self.visible_columns[index.column()]
        metadata = self.handle.metadata
        if self.handle.kind == "proc_means":
            statistic_columns = dict(metadata.proc_means_statistic_keys)
            if column_name in statistic_columns:
                self.proc_means_drilldown_requested.emit(
                    index.row(), column_name, str(index.data(Qt.DisplayRole) or "")
                )
            return
        if self.handle.kind == "proc_means_vertical":
            if column_name in metadata.proc_means_vertical_drilldown_columns:
                self.proc_means_vertical_drilldown_requested.emit(
                    index.row(), column_name, str(index.data(Qt.DisplayRole) or "")
                )
            return
        if self.handle.kind == "baseline_characteristics":
            if column_name in metadata.baseline_characteristics_drilldown_columns:
                self.baseline_characteristics_drilldown_requested.emit(
                    index.row(), column_name, str(index.data(Qt.DisplayRole) or "")
                )
            return
        if self.handle.kind == "shift_table":
            if column_name in metadata.shift_table_drilldown_columns:
                self.shift_table_drilldown_requested.emit(
                    index.row(), column_name, str(index.data(Qt.DisplayRole) or "")
                )
            return
        if self.handle.kind == "efficacy_continuous":
            if column_name in metadata.efficacy_continuous_drilldown_columns:
                self.efficacy_continuous_drilldown_requested.emit(
                    index.row(), column_name, str(index.data(Qt.DisplayRole) or "")
                )
            return
        if self.handle.kind == "efficacy_categorical":
            if column_name in metadata.efficacy_categorical_drilldown_columns:
                self.efficacy_categorical_drilldown_requested.emit(
                    index.row(), column_name, str(index.data(Qt.DisplayRole) or "")
                )
            return
        if self.handle.kind == "categorical":
            self.categorical_drilldown_requested.emit(
                index.row(), column_name, str(index.data(Qt.DisplayRole) or "")
            )
            return
        if self.handle.kind == "rule_based":
            self.rule_based_drilldown_requested.emit(
                index.row(), column_name, str(index.data(Qt.DisplayRole) or "")
            )
            return
        if self.handle.kind == "ae_table":
            self.ae_table_drilldown_requested.emit(
                index.row(), column_name, str(index.data(Qt.DisplayRole) or "")
            )
            return
        if self.handle.kind == "change_from_baseline":
            statistic_columns = dict(metadata.change_from_baseline_statistic_keys)
            if column_name in statistic_columns:
                self.change_from_baseline_drilldown_requested.emit(
                    index.row(), column_name, str(index.data(Qt.DisplayRole) or "")
                )
            return
        if self.handle.kind != "compare":
            return
        auxiliary = {
            metadata.pair_id_column,
            metadata.compare_side_column,
            metadata.source_obs_column,
            *metadata.advanced_columns,
        }
        if column_name in auxiliary:
            return
        if (
            self.model.is_generated_highlight(index.row(), column_name)
            or self.model.is_warning_row(index.row())
            or column_name in metadata.warning_columns
        ):
            self.source_navigation_requested.emit(index.row(), column_name)

    def _header_double_clicked(self, section: int) -> None:
        if not 0 <= section < len(self.visible_columns):
            return
        column_name = self.visible_columns[section]
        if (
            self.handle.kind == "shift_table"
            and column_name in self.handle.metadata.shift_table_drilldown_columns
        ):
            self.shift_table_header_drilldown_requested.emit(column_name)
        elif (
            self.handle.kind == "efficacy_categorical"
            and column_name
            in self.handle.metadata.efficacy_categorical_drilldown_columns
        ):
            self.efficacy_categorical_header_drilldown_requested.emit(column_name)

    def apply_filter(
        self, compiled: CompiledFilter, where_text: str, *, add_history: bool
    ) -> None:
        self.materialized_where = False
        self.where_editor.setReadOnly(False)
        self.column_filters.clear()
        self.where_compiled_filter = compiled
        self._committed_manual_expression = (
            parse_where(where_text) if where_text.strip() else None
        )
        self._rebuild_combined_filter()
        self.applied_where = where_text.strip()
        self._sync_where_editor()
        self.pending_history_text = self.current_where_text() if add_history else ""
        self.generation += 1
        self.recount_next = True
        self.model.reset_query(filtered_count=self.handle.metadata.row_count)
        self._rebuild_filter_chips()
        self.analysis_invalidated.emit()

    def commit_filter_page(
        self,
        compiled: CompiledFilter,
        where_text: str,
        page: PageResult,
        *,
        add_history: bool,
        column_filters: dict[str, ColumnFilterSpec] | None = None,
        manual_where_text: str | None = None,
        manual_filter: CompiledFilter | None = None,
    ) -> None:
        """Atomically install a successfully queried candidate filter/page."""

        self.materialized_where = False
        self.where_editor.setReadOnly(False)
        self.column_filters = dict(column_filters or {})
        self.where_compiled_filter = (
            compiled if manual_filter is None else manual_filter
        )
        manual_text = where_text if manual_where_text is None else manual_where_text
        self._committed_manual_expression = (
            parse_where(manual_text) if manual_text.strip() else None
        )
        self._rebuild_combined_filter()
        self.applied_where = manual_text.strip()
        self._sync_where_editor()
        self.pending_history_text = self.current_where_text() if add_history else ""
        self.generation += 1
        self.recount_next = False
        self._rebuild_filter_chips()
        self.model.set_page(
            0,
            page.rows,
            page.filtered_count,
            page.cell_highlights,
            page.row_warnings,
            page.row_decimal_bases,
            page.source_rows,
        )
        self.analysis_invalidated.emit()

    def set_where_display(self, where_text: str) -> None:
        """Show a provenance WHERE expression without re-querying this result.

        Analysis drill-down results are already materialized using the source
        expression. Their result schema may intentionally contain only the
        subject column, so applying the source filter again would reference
        columns that do not exist in the query result.
        """
        self.column_filters.clear()
        self.materialized_where = True
        self.where_compiled_filter = CompiledFilter("", ())
        self._committed_manual_expression = None
        self.applied_where = where_text.strip()
        self.where_editor.setReadOnly(True)
        self._sync_where_editor()
        self._rebuild_filter_chips()

    def reapply_current_filter(self, *, add_history: bool) -> None:
        self.pending_history_text = self.current_where_text() if add_history else ""
        self.generation += 1
        self.recount_next = True
        self.model.reset_query(filtered_count=self.handle.metadata.row_count)
        self.analysis_invalidated.emit()

    def clear_filter(self) -> None:
        self.materialized_where = False
        self.where_editor.setReadOnly(False)
        self._committed_manual_expression = None
        self.where_editor.clear()
        self.where_compiled_filter = CompiledFilter("", ())
        self.column_filters.clear()
        self._rebuild_combined_filter()
        self.applied_where = ""
        self.pending_history_text = ""
        self.generation += 1
        self.recount_next = False
        self.model.reset_query(filtered_count=self.handle.metadata.row_count)
        self._sync_where_editor()
        self._rebuild_filter_chips()
        self.analysis_invalidated.emit()

    def replace_handle(
        self,
        handle: DatasetHandle,
        visible_columns: list[str],
        compiled: CompiledFilter,
    ) -> None:
        previous_sort = self.model.sort_spec
        self.handle = handle
        self.cache_failed = False
        # Encoding overlays belong to the previous cache and cannot be reused
        # after reload creates a new dataset database.
        self.display_encodings.clear()
        self.xpt_submission_warning.setText(xpt_submission_warning_text(handle))
        self.xpt_submission_warning.setVisible(bool(self.xpt_submission_warning.text()))
        self.visible_columns = visible_columns
        self.where_compiled_filter = compiled
        known = {variable.name for variable in handle.metadata.variables}
        self.column_filters = {
            name: spec for name, spec in self.column_filters.items() if name in known
        }
        self._rebuild_combined_filter()
        self.generation += 1
        self.recount_next = bool(compiled.sql)
        self._install_model()
        if (
            handle.cache_complete
            and previous_sort
            and previous_sort.variable in visible_columns
        ):
            self.model.sort_spec = previous_sort
            section = visible_columns.index(previous_sort.variable)
            self.table.horizontalHeader().setSortIndicatorShown(True)
            self.table.horizontalHeader().setSortIndicator(
                section,
                Qt.AscendingOrder if previous_sort.ascending else Qt.DescendingOrder,
            )
        self.set_cache_state(
            handle.cached_row_count,
            handle.metadata.row_count,
            handle.cache_complete,
            handle.total_rows_known,
        )
        initial_count = (
            handle.metadata.row_count
            if handle.cache_complete
            else handle.cached_row_count
        )
        self.model.reset_query(filtered_count=initial_count)
        self._rebuild_filter_chips()
        self.analysis_invalidated.emit()

    def set_cache_state(
        self,
        cached_rows: int,
        total_rows: int,
        complete: bool,
        total_rows_known: bool = True,
    ) -> None:
        self.cache_complete = complete
        if complete:
            self.cache_failed = False
        self.cache_notice.setVisible(not complete)
        progress_text = (
            f"{cached_rows:,} / {total_rows:,} rows available"
            if total_rows_known
            else f"{cached_rows:,} rows available"
        )
        self.cache_notice.setText(
            "Preparing full dataset cache in the background — "
            f"{progress_text}. "
            "Filter, sort, find, go to row, and export will be enabled when complete."
        )
        self.apply_button.setEnabled(complete and bool(self.visible_columns))
        self.clear_button.setEnabled(complete)
        self.where_editor.setReadOnly(False)
        if not self.compiled_filter.sql and self.model.sort_spec is None:
            self.model.set_available_count(cached_rows)
        self.table.setProperty("cacheComplete", complete)

    def show_find(self) -> None:
        self.find_frame.show()
        self.find_editor.setFocus()
        self.find_editor.selectAll()

    def _request_find(self, forward: bool) -> None:
        if not self.cache_complete or not self.visible_columns:
            self.find_status.setText("Available after loading completes")
            return
        text = self.find_editor.text()
        if not text:
            self.show_find()
            return
        current = self.table.currentIndex()
        start_row = (
            current.row()
            if current.isValid()
            else (-1 if forward else self.model.filtered_count)
        )
        self.find_status.setText("Searching…")
        self.find_requested.emit(text, forward, start_row, self.generation)

    def show_find_result(self, result: FindResult | None) -> None:
        if result is None:
            self.find_status.setText("Not found")
            return
        try:
            column = self.visible_columns.index(result.column_name)
        except ValueError:
            column = 0
        self.find_status.setText(f"Row {result.row_index + 1:,}")
        self.select_position(result.row_index, column)

    def prompt_goto_row(self) -> None:
        if (
            not self.cache_complete
            or not self.visible_columns
            or self.model.filtered_count == 0
        ):
            self.cache_notice.setVisible(True)
            return
        row, accepted = QInputDialog.getInt(
            self,
            "Go to Row",
            f"Row number (1–{self.model.filtered_count:,}):",
            min(self.table.currentIndex().row() + 1, self.model.filtered_count)
            if self.table.currentIndex().isValid()
            else 1,
            1,
            max(1, self.model.filtered_count),
            1,
        )
        if accepted:
            self.select_position(row - 1, 0)

    def select_position(self, row: int, column: int) -> None:
        if not (0 <= row < self.model.filtered_count) or not self.visible_columns:
            return
        self._pending_selection = (row, column)
        self.model.request_row(row)
        self.table.scrollTo(self.model.index(row, column), QTableView.PositionAtCenter)
        if self.model.is_row_loaded(row):
            self._finish_pending_selection(row, row)

    def _finish_pending_selection(self, first: int, last: int) -> None:
        if self._pending_selection is None:
            return
        row, column = self._pending_selection
        if first <= row <= last:
            self.table.setCurrentIndex(self.model.index(row, column))
            self.table.scrollTo(
                self.model.index(row, column), QTableView.PositionAtCenter
            )
            self._pending_selection = None

    def locate_variable(self, variable: str) -> None:
        try:
            column = self.visible_columns.index(variable)
        except ValueError:
            return
        self.table.scrollTo(self.model.index(0, column), QTableView.PositionAtCenter)
        self.table.selectColumn(column)

    def _request_column_filter(self, column: int) -> None:
        if self.cache_complete and 0 <= column < len(self.visible_columns):
            self.column_filter_requested.emit(self.visible_columns[column])

    def _build_header_context_menu(self, position) -> QMenu | None:
        column = self.filter_header.logicalIndexAt(position)
        if not 0 <= column < len(self.visible_columns):
            return None
        variable_name = self.visible_columns[column]
        variable = next(
            item
            for item in self.handle.metadata.variables
            if item.name == variable_name
        )
        menu = QMenu(self)
        filter_action = QAction("Filter…", self)
        filter_action.setEnabled(self.cache_complete)
        filter_action.triggered.connect(
            lambda: self.column_filter_requested.emit(variable_name)
        )
        menu.addAction(filter_action)
        menu.addSeparator()
        if self.capabilities.simple_statistics:
            means_action = QAction("PROC MEANS (Simple)", self)
            means_action.setEnabled(
                self.cache_complete
                and variable.kind == "numeric"
                and is_analysis_dataset(self.handle)
            )
            means_action.triggered.connect(
                lambda: self.proc_means_requested.emit(variable_name)
            )
            menu.addAction(means_action)
            settings_action = QAction("Settings…", self)
            settings_action.triggered.connect(self.settings_requested)
            menu.addAction(settings_action)
        if (
            variable.kind == "character"
            and self.handle.temporary_path.suffix.lower() == ".sas7bdat"
            and self.handle.temporary_path.is_file()
        ):
            menu.addSeparator()
            encoding_menu = menu.addMenu("Display encoding")
            encoding_group = QActionGroup(encoding_menu)
            encoding_group.setExclusive(True)
            current_encoding = self.display_encodings.get(variable_name, "")
            options = (
                ("", "Automatic (current)"),
                ("UTF-8", "UTF-8"),
                ("SHIFT_JIS", "Japanese Shift-JIS (CP932)"),
                ("LATIN1", "Latin-1"),
            )
            for encoding, label in options:
                action = QAction(label, encoding_menu)
                action.setCheckable(True)
                action.setChecked(current_encoding == encoding)
                encoding_group.addAction(action)
                action.triggered.connect(
                    lambda _checked=False, value=encoding: (
                        self.column_encoding_requested.emit(variable_name, value)
                    )
                )
                encoding_menu.addAction(action)
        return menu

    def _show_header_context_menu(self, position) -> None:
        menu = self._build_header_context_menu(position)
        if menu is not None:
            menu.exec(self.filter_header.viewport().mapToGlobal(position))

    def set_display_encoding(self, variable: str, encoding: str | None) -> None:
        if encoding:
            self.display_encodings[variable] = encoding
        else:
            self.display_encodings.pop(variable, None)

    def filter_context_without(self, variable: str) -> CompiledFilter:
        filters = {
            name: spec for name, spec in self.column_filters.items() if name != variable
        }
        return combine_filters(
            self.where_compiled_filter, filters, self.handle.metadata.variables
        )

    def set_column_filter(
        self,
        variable: str,
        spec: ColumnFilterSpec | None,
        *,
        add_history: bool = True,
    ) -> None:
        if spec is None or (
            spec.mode == "exclude" and not spec.values and spec.include_missing
        ):
            self.column_filters.pop(variable, None)
        else:
            self.column_filters[variable] = spec
        self._rebuild_combined_filter()
        self._sync_where_editor()
        self.pending_history_text = self.current_where_text() if add_history else ""
        self.generation += 1
        self.recount_next = True
        self.model.reset_query(filtered_count=self.handle.metadata.row_count)
        self._rebuild_filter_chips()
        self.analysis_invalidated.emit()

    def clear_column_filter(self, variable: str) -> None:
        if variable in self.column_filters:
            self.set_column_filter(variable, None)

    def clear_column_filters(self, *, add_history: bool = True) -> None:
        if not self.column_filters:
            return
        self.column_filters.clear()
        self._rebuild_combined_filter()
        self._sync_where_editor()
        self.pending_history_text = self.current_where_text() if add_history else ""
        self.generation += 1
        self.recount_next = True
        self.model.reset_query(filtered_count=self.handle.metadata.row_count)
        self._rebuild_filter_chips()
        self.analysis_invalidated.emit()

    def restore_column_filters(
        self, filters: dict[str, ColumnFilterSpec], *, reset_query: bool = True
    ) -> None:
        known = {variable.name for variable in self.handle.metadata.variables}
        self.column_filters = {
            name: spec for name, spec in filters.items() if name in known
        }
        self._rebuild_combined_filter()
        self._sync_where_editor()
        self._rebuild_filter_chips()
        if reset_query:
            self.generation += 1
            self.recount_next = True
            self.model.reset_query(filtered_count=self.handle.metadata.row_count)
            self.analysis_invalidated.emit()

    def _rebuild_combined_filter(self) -> None:
        self.compiled_filter = combine_filters(
            self.where_compiled_filter,
            self.column_filters,
            self.handle.metadata.variables,
        )

    def committed_filter_ast(self) -> dict[str, object] | None:
        return FilterAstSerializer(
            self.handle.metadata.variables
        ).serialize_column_filters(
            self._committed_manual_expression,
            self.column_filters,
        )

    def current_where_text(self) -> str:
        return compose_where_text(
            self.applied_where,
            self.column_filters,
            self.handle.metadata.variables,
        )

    def where_editor_is_dirty(self) -> bool:
        return self.where_editor.toPlainText().strip() != self._last_synced_where_text

    def _sync_where_editor(self) -> None:
        text = self.current_where_text()
        self.where_editor.setPlainText(text)
        self._last_synced_where_text = text

    def _rebuild_filter_chips(self) -> None:
        while self.filter_layout.count() > 3:
            item = self.filter_layout.takeAt(1)
            widget = item.widget()
            if widget:
                widget.deleteLater()
        for variable in self.column_filters:
            chip = QPushButton(f"{variable}  ×")
            chip.setObjectName("filterChip")
            chip.setToolTip(f"Clear filter for {variable}")
            chip.clicked.connect(
                lambda _checked=False, name=variable: self.clear_column_filter(name)
            )
            self.filter_layout.insertWidget(self.filter_layout.count() - 2, chip)
        self.filter_frame.setVisible(bool(self.column_filters))
        self._sync_filtered_headers()

    def _sync_filtered_headers(self) -> None:
        sections = {
            index
            for index, name in enumerate(self.visible_columns)
            if name in self.column_filters
        }
        self.filter_header.set_filtered_sections(sections)

    def filter_description(self) -> str:
        text = self.current_where_text()
        return f"WHERE {text}" if text else "All rows"

    def show_comparison_highlights(
        self, variables: tuple[str, ...], rows: tuple[int, ...] = ()
    ) -> None:
        self.model.set_highlighted_cells(set(rows), set(variables))

    def clear_comparison_highlights(self) -> None:
        self.model.clear_highlights()

    def _set_manual_row_highlight(self, rows: list[int], color_name: str) -> None:
        color = MANUAL_HIGHLIGHTS.get(color_name)
        if color is not None:
            self.model.set_manual_row_highlight(set(rows), color)

    def _clear_manual_row_highlight(self, rows: list[int]) -> None:
        self.model.clear_manual_row_highlight(set(rows))

    def manual_highlights_for_export(self) -> dict[int, str]:
        return self.model.manual_highlights_for_export()
