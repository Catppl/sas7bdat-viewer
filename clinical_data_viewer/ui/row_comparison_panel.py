"""Presentation-only panel for the shared row-comparison calculation."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..domain import DatasetMetadata, RowComparisonResult


class RowComparisonPanel(QWidget):
    """Render a DataStore comparison without owning its calculation."""

    locate_variable_requested = Signal(str)
    clear_requested = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        self.scope = QLabel("Select at least two rows to compare.")
        self.scope.setWordWrap(True)
        layout.addWidget(self.scope)
        self.table = QTableWidget(0, 0)
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.cellDoubleClicked.connect(self._comparison_activated)
        layout.addWidget(self.table, 1)
        buttons = QHBoxLayout()
        clear = QPushButton("Clear Comparison")
        clear.clicked.connect(self.clear_requested)
        copy = QPushButton("Copy")
        copy.clicked.connect(lambda: self._copy_table(self.table))
        buttons.addWidget(clear)
        buttons.addWidget(copy)
        layout.addLayout(buttons)

    def show_comparison(
        self, result: RowComparisonResult, metadata: DatasetMetadata
    ) -> None:
        by_name = {variable.name: variable for variable in metadata.variables}
        columns = ["Variable", "Label", "Type"] + [
            f"Row {row.view_row + 1}" for row in result.rows
        ]
        self.table.setColumnCount(len(columns))
        self.table.setHorizontalHeaderLabels(columns)
        self.table.setRowCount(len(result.differing_variables))
        positions = {
            variable.name: index for index, variable in enumerate(metadata.variables)
        }
        for table_row, name in enumerate(result.differing_variables):
            variable = by_name[name]
            self.table.setItem(table_row, 0, QTableWidgetItem(name))
            self.table.setItem(table_row, 1, QTableWidgetItem(variable.label))
            self.table.setItem(table_row, 2, QTableWidgetItem(variable.kind.title()))
            value_index = positions[name]
            for result_column, row in enumerate(result.rows, start=3):
                value = row.values[value_index]
                self.table.setItem(
                    table_row,
                    result_column,
                    QTableWidgetItem("(Missing)" if value is None else str(value)),
                )
        self.scope.setText(
            f"Compared {len(result.rows)} rows; "
            f"{len(result.differing_variables)} variables differ. "
            "Double-click a variable to locate its visible column."
        )
        self.table.resizeColumnsToContents()

    def clear_comparison(self) -> None:
        self.table.setRowCount(0)
        self.table.setColumnCount(0)
        self.scope.setText("Select at least two rows to compare.")

    def _comparison_activated(self, row: int, _column: int) -> None:
        item = self.table.item(row, 0)
        if item:
            self.locate_variable_requested.emit(item.text())

    @staticmethod
    def _copy_table(table: QTableWidget) -> None:
        lines = [
            "\t".join(
                table.horizontalHeaderItem(column).text()
                for column in range(table.columnCount())
            )
        ]
        for row in range(table.rowCount()):
            lines.append(
                "\t".join(
                    table.item(row, column).text() if table.item(row, column) else ""
                    for column in range(table.columnCount())
                )
            )
        QApplication.clipboard().setText("\n".join(lines))
