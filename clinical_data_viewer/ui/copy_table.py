from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction, QColor, QKeySequence, QPalette, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QMenu,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTableView,
)

from ..edition import BASE_CAPABILITIES, ViewerCapabilities

COMPARISON_HIGHLIGHT = QColor("#fff2b2")
WARNING_HIGHLIGHT = QColor("#ffd9d9")
MANUAL_HIGHLIGHTS = {
    "purple": QColor("#e8ddff"),
    "green": QColor("#dff3e5"),
    "orange": QColor("#ffe4c2"),
}


class ComparisonHighlightDelegate(QStyledItemDelegate):
    """Keep comparison cells yellow even while their rows are selected."""

    @staticmethod
    def is_comparison_cell(index) -> bool:
        model = index.model()
        columns = getattr(model, "columns", ())
        rows = getattr(model, "highlighted_rows", set())
        highlighted_columns = getattr(model, "highlighted_columns", set())
        page_highlights = getattr(model, "_page_highlights", {})
        page_size = getattr(model, "page_size", 1)
        page = page_highlights.get((index.row() // page_size) * page_size, ())
        local_row = index.row() % page_size
        generated_highlight = (
            local_row < len(page)
            and 0 <= index.column() < len(columns)
            and columns[index.column()] in page[local_row]
        )
        return generated_highlight or (
            index.isValid()
            and index.row() in rows
            and 0 <= index.column() < len(columns)
            and columns[index.column()] in highlighted_columns
        )

    @staticmethod
    def highlight_color(index):
        model = index.model()
        columns = getattr(model, "columns", ())
        column_name = (
            columns[index.column()]
            if index.isValid() and 0 <= index.column() < len(columns)
            else ""
        )
        metadata = getattr(model, "metadata", None)
        if (
            metadata is not None
            and column_name in getattr(metadata, "warning_columns", ())
        ) or getattr(model, "is_warning_row", lambda _row: False)(index.row()):
            return WARNING_HIGHLIGHT
        if ComparisonHighlightDelegate.is_comparison_cell(index):
            return COMPARISON_HIGHLIGHT
        manual_color = getattr(model, "manual_highlight_color", lambda _row: None)(
            index.row()
        )
        if manual_color is not None:
            return manual_color
        return None

    def initStyleOption(self, option, index) -> None:
        super().initStyleOption(option, index)
        color = self.highlight_color(index)
        if color is None:
            return
        option.backgroundBrush = color
        option.palette.setColor(QPalette.Highlight, color)
        text_color = QColor("#1f2937")
        option.palette.setColor(QPalette.Text, text_color)
        option.palette.setColor(QPalette.HighlightedText, text_color)

    def paint(self, painter, option, index) -> None:
        color = self.highlight_color(index)
        if color is None:
            super().paint(painter, option, index)
            return
        # Do not let the table's blue Selected state obscure a manual/compare
        # highlight.  Explicitly retain a dark text color so every value stays
        # readable on the pale row background.
        comparison_option = QStyleOptionViewItem(option)
        comparison_option.state &= ~QStyle.State_Selected
        comparison_option.backgroundBrush = color
        comparison_option.palette.setColor(QPalette.Base, color)
        comparison_option.palette.setColor(QPalette.AlternateBase, color)
        text_color = QColor("#1f2937")
        comparison_option.palette.setColor(QPalette.Text, text_color)
        comparison_option.palette.setColor(QPalette.HighlightedText, text_color)
        super().paint(painter, comparison_option, index)


class CopyTableView(QTableView):
    proc_means_requested = Signal(str)
    settings_requested = Signal()
    compare_rows_requested = Signal(object)
    clear_comparison_requested = Signal()
    drilldown_requested = Signal(object)
    manual_highlight_requested = Signal(object, str)
    clear_manual_highlight_requested = Signal(object)
    clear_all_manual_highlights_requested = Signal()

    def __init__(
        self,
        parent=None,
        *,
        capabilities: ViewerCapabilities = BASE_CAPABILITIES,
    ) -> None:
        super().__init__(parent)
        self.capabilities = capabilities
        self.setItemDelegate(ComparisonHighlightDelegate(self))
        self.setAlternatingRowColors(True)
        self.setSelectionMode(QTableView.ExtendedSelection)
        self.setSelectionBehavior(QTableView.SelectItems)
        # DatasetTab handles header clicks so the initial view keeps SAS source order.
        self.setSortingEnabled(False)
        self.setWordWrap(False)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._show_context_menu)
        QShortcut(QKeySequence.Copy, self, activated=self.copy_selection)

    def copy_selection(self, include_headers: bool = False) -> None:
        indexes = (
            self.selectionModel().selectedIndexes() if self.selectionModel() else []
        )
        if not indexes:
            return
        rows = sorted({index.row() for index in indexes})
        columns = sorted({index.column() for index in indexes})
        selected = {
            (index.row(), index.column()): index.data(Qt.DisplayRole) or ""
            for index in indexes
        }
        lines: list[str] = []
        if include_headers:
            lines.append(
                "\t".join(
                    str(self.model().headerData(column, Qt.Horizontal) or "")
                    for column in columns
                )
            )
        for row in rows:
            lines.append(
                "\t".join(str(selected.get((row, column), "")) for column in columns)
            )
        QApplication.clipboard().setText("\n".join(lines))

    def _build_context_menu(self, position) -> QMenu:
        self._context_index = self.indexAt(position)
        if self._context_index.isValid():
            selected_rows = self.selected_row_numbers()
            if self._context_index.row() not in selected_rows:
                self.setCurrentIndex(self._context_index)
        menu = QMenu(self)
        copy_action = QAction("Copy", self)
        copy_action.triggered.connect(self.copy_selection)
        menu.addAction(copy_action)
        headers_action = QAction("Copy with Headers", self)
        headers_action.triggered.connect(lambda: self.copy_selection(True))
        menu.addAction(headers_action)
        menu.addSeparator()
        row_action = QAction("Select Row", self)
        row_action.triggered.connect(self._select_context_row)
        menu.addAction(row_action)
        menu.addSeparator()
        if self.capabilities.simple_statistics:
            variable = self._context_variable()
            proc_means = QAction("PROC MEANS (Simple)", self)
            proc_means.setEnabled(self._context_variable_is_numeric())
            proc_means.triggered.connect(
                lambda: self.proc_means_requested.emit(variable) if variable else None
            )
            menu.addAction(proc_means)
            settings = QAction("Settings…", self)
            settings.triggered.connect(self.settings_requested)
            menu.addAction(settings)
        if self.capabilities.table_builders:
            drilldown = QAction("Drill Down to Source Rows", self)
            drilldown.setEnabled(
                self._context_variable_is_proc_means_statistic()
                or self._context_variable_is_proc_means_vertical_statistic()
                or self._context_variable_is_shift_table_statistic()
                or self._context_variable_is_change_from_baseline_statistic()
            )
            drilldown.triggered.connect(
                lambda: self.drilldown_requested.emit(self._context_index)
            )
            menu.addAction(drilldown)
        menu.addSeparator()
        selected_rows = self.selected_row_numbers()
        compare = QAction("Compare Selected Rows", self)
        compare.setEnabled(
            not bool(self.property("pairedDataset")) and 2 <= len(selected_rows) <= 20
        )
        compare.triggered.connect(
            lambda: self.compare_rows_requested.emit(self.selected_row_numbers())
        )
        menu.addAction(compare)
        clear_compare = QAction("Clear Row Comparison", self)
        clear_compare.triggered.connect(self.clear_comparison_requested)
        menu.addAction(clear_compare)
        if bool(self.property("allowManualHighlights")):
            menu.addSeparator()
            highlight_rows = self.manual_highlight_row_numbers()
            highlights = QMenu("Highlight Rows", menu)
            highlights.setEnabled(bool(highlight_rows))
            for key, label in (
                ("purple", "Light Purple"),
                ("green", "Light Green"),
                ("orange", "Light Orange"),
            ):
                action = QAction(label, self)
                action.triggered.connect(
                    lambda _checked=False, color=key: (
                        self.manual_highlight_requested.emit(
                            self.manual_highlight_row_numbers(), color
                        )
                    )
                )
                highlights.addAction(action)
            menu.addMenu(highlights)
            clear_highlight = QAction("Clear Highlight for Selected Rows", self)
            clear_highlight.setEnabled(bool(highlight_rows))
            clear_highlight.triggered.connect(
                lambda: self.clear_manual_highlight_requested.emit(
                    self.manual_highlight_row_numbers()
                )
            )
            menu.addAction(clear_highlight)
            clear_all_highlights = QAction("Clear All Row Highlights", self)
            clear_all_highlights.triggered.connect(
                self.clear_all_manual_highlights_requested
            )
            menu.addAction(clear_all_highlights)
        return menu

    def _show_context_menu(self, position) -> None:
        self._build_context_menu(position).exec(self.viewport().mapToGlobal(position))

    def _select_context_row(self) -> None:
        if getattr(self, "_context_index", None) and self._context_index.isValid():
            self.selectRow(self._context_index.row())

    def selected_row_numbers(self) -> list[int]:
        if not self.selectionModel():
            return []
        return sorted(index.row() for index in self.selectionModel().selectedRows())

    def manual_highlight_row_numbers(self) -> list[int]:
        """Return row targets for the Highlight Rows menu.

        A full-row selection keeps its existing multi-row behavior.  When the
        user right-clicks a single cell, use that cell's row directly so a
        prior Select Row action is not required.
        """

        rows = self.selected_row_numbers()
        if rows:
            return rows
        context = getattr(self, "_context_index", None)
        return [context.row()] if context is not None and context.isValid() else []

    def _context_variable(self) -> str:
        if (
            not getattr(self, "_context_index", None)
            or not self._context_index.isValid()
        ):
            return ""
        model = self.model()
        columns = getattr(model, "columns", [])
        column = self._context_index.column()
        return columns[column] if 0 <= column < len(columns) else ""

    def _context_variable_is_numeric(self) -> bool:
        if not bool(self.property("cacheComplete")):
            return False
        variable_name = self._context_variable()
        model = self.model()
        metadata = getattr(model, "metadata", None)
        if not variable_name or metadata is None:
            return False
        if metadata.pair_id_column:
            return False
        if not bool(self.property("allowProcMeans")):
            return False
        return any(
            variable.name == variable_name and variable.kind == "numeric"
            for variable in metadata.variables
        )

    def _context_variable_is_proc_means_statistic(self) -> bool:
        variable_name = self._context_variable()
        metadata = getattr(self.model(), "metadata", None)
        return bool(
            variable_name
            and metadata is not None
            and variable_name in dict(metadata.proc_means_statistic_keys)
        )

    def _context_variable_is_proc_means_vertical_statistic(self) -> bool:
        variable_name = self._context_variable()
        metadata = getattr(self.model(), "metadata", None)
        return bool(
            variable_name
            and metadata is not None
            and variable_name in metadata.proc_means_vertical_drilldown_columns
        )

    def _context_variable_is_change_from_baseline_statistic(self) -> bool:
        variable_name = self._context_variable()
        metadata = getattr(self.model(), "metadata", None)
        return bool(
            variable_name
            and metadata is not None
            and variable_name in dict(metadata.change_from_baseline_statistic_keys)
        )

    def _context_variable_is_shift_table_statistic(self) -> bool:
        variable_name = self._context_variable()
        metadata = getattr(self.model(), "metadata", None)
        return bool(
            variable_name
            and metadata is not None
            and variable_name in metadata.shift_table_drilldown_columns
        )
