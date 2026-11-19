from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ..domain import DatasetMetadata, RowComparisonResult
from ..settings import PROC_MEANS_STATISTICS
from ..statistics import StatisticsResult
from .ae_table_builder import AeTableBuilder
from .baseline_characteristics_builder import BaselineCharacteristicsBuilder
from .categorical_builder import CategoricalBuilder
from .change_from_baseline_builder import ChangeFromBaselineBuilder
from .efficacy_categorical_builder import EfficacyCategoricalBuilder
from .efficacy_continuous_builder import EfficacyContinuousBuilder
from .listing_builder import ListingBuilder
from .proc_means_builder import ProcMeansBuilder
from .proc_means_vertical_builder import ProcMeansVerticalBuilder
from .rule_based_builder import RuleBasedBuilder
from .shift_table_builder import ShiftTableBuilder


class AnalysisPanel(QWidget):
    locate_variable_requested = Signal(str)
    recalculate_requested = Signal()
    settings_requested = Signal()
    clear_comparison_requested = Signal()
    all_tabs_closed = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        self.tabs = QTabWidget()
        self.tabs.setTabsClosable(True)
        self.tabs.tabCloseRequested.connect(self._close_tab)
        layout.addWidget(self.tabs)
        self._create_statistics_tab()
        self._create_builder_tab()
        self._create_proc_means_vertical_tab()
        self._create_baseline_characteristics_tab()
        self._create_shift_table_tab()
        self._create_categorical_tab()
        self._create_rule_based_tab()
        self._create_ae_table_tab()
        self._create_change_from_baseline_tab()
        self._create_efficacy_continuous_tab()
        self._create_efficacy_categorical_tab()
        self._create_listing_tab()
        self._create_comparison_tab()

    def _create_statistics_tab(self) -> None:
        self.statistics_page = QWidget()
        layout = QVBoxLayout(self.statistics_page)
        self.statistics_scope = QLabel("Run PROC MEANS from a numeric column.")
        self.statistics_scope.setWordWrap(True)
        layout.addWidget(self.statistics_scope)
        self.statistics_table = QTableWidget(0, 2)
        self.statistics_table.setHorizontalHeaderLabels(["Statistic", "Value"])
        self.statistics_table.horizontalHeader().setStretchLastSection(True)
        self.statistics_table.setColumnWidth(0, 150)
        self.statistics_table.verticalHeader().hide()
        self.statistics_table.setEditTriggers(QTableWidget.NoEditTriggers)
        layout.addWidget(self.statistics_table, 1)
        buttons = QHBoxLayout()
        recalculate = QPushButton("Recalculate")
        recalculate.clicked.connect(self.recalculate_requested)
        settings = QPushButton("Settings…")
        settings.clicked.connect(self.settings_requested)
        copy = QPushButton("Copy")
        copy.clicked.connect(lambda: self._copy_table(self.statistics_table))
        buttons.addWidget(recalculate)
        buttons.addWidget(settings)
        buttons.addWidget(copy)
        layout.addLayout(buttons)

    def _create_builder_tab(self) -> None:
        self.builder = ProcMeansBuilder()

    def _create_proc_means_vertical_tab(self) -> None:
        self.proc_means_vertical_builder = ProcMeansVerticalBuilder()

    def _create_baseline_characteristics_tab(self) -> None:
        self.baseline_characteristics_builder = BaselineCharacteristicsBuilder()

    def _create_shift_table_tab(self) -> None:
        self.shift_table_builder = ShiftTableBuilder()

    def _create_comparison_tab(self) -> None:
        self.comparison_page = QWidget()
        layout = QVBoxLayout(self.comparison_page)
        self.comparison_scope = QLabel("Select at least two rows to compare.")
        self.comparison_scope.setWordWrap(True)
        layout.addWidget(self.comparison_scope)
        self.comparison_table = QTableWidget(0, 0)
        self.comparison_table.verticalHeader().hide()
        self.comparison_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.comparison_table.cellDoubleClicked.connect(self._comparison_activated)
        layout.addWidget(self.comparison_table, 1)
        buttons = QHBoxLayout()
        clear = QPushButton("Clear Comparison")
        clear.clicked.connect(self.clear_comparison_requested)
        copy = QPushButton("Copy")
        copy.clicked.connect(lambda: self._copy_table(self.comparison_table))
        buttons.addWidget(clear)
        buttons.addWidget(copy)
        layout.addLayout(buttons)

    def _create_categorical_tab(self) -> None:
        self.categorical_builder = CategoricalBuilder()

    def _create_rule_based_tab(self) -> None:
        self.rule_based_builder = RuleBasedBuilder()

    def _create_ae_table_tab(self) -> None:
        self.ae_table_builder = AeTableBuilder()

    def _create_change_from_baseline_tab(self) -> None:
        self.change_from_baseline_builder = ChangeFromBaselineBuilder()

    def _create_efficacy_continuous_tab(self) -> None:
        self.efficacy_continuous_builder = EfficacyContinuousBuilder()

    def _create_efficacy_categorical_tab(self) -> None:
        self.efficacy_categorical_builder = EfficacyCategoricalBuilder()

    def _create_listing_tab(self) -> None:
        self.listing_builder = ListingBuilder()

    def _activate(self, page: QWidget, title: str) -> None:
        index = self.tabs.indexOf(page)
        if index < 0:
            index = self.tabs.addTab(page, title)
        self.tabs.setCurrentIndex(index)

    def show_statistics_tab(self) -> None:
        self._activate(self.statistics_page, "PROC MEANS (Simple)")

    def show_builder_tab(self) -> None:
        self._activate(self.builder, "PROC MEANS Builder")

    def show_proc_means_vertical_tab(self) -> None:
        self._activate(
            self.proc_means_vertical_builder,
            "PROC MEANS Table Builder (Vertical)",
        )

    def show_baseline_characteristics_tab(self) -> None:
        self._activate(
            self.baseline_characteristics_builder,
            "Baseline Characteristics",
        )

    def show_shift_table_tab(self) -> None:
        self._activate(self.shift_table_builder, "Shift Table")

    def show_categorical_tab(self) -> None:
        self._activate(self.categorical_builder, "Categorical Table")

    def show_rule_based_tab(self) -> None:
        self._activate(self.rule_based_builder, "Rule-based Table")

    def show_ae_table_tab(self) -> None:
        self._activate(self.ae_table_builder, "AE Table")

    def show_change_from_baseline_tab(self) -> None:
        self._activate(
            self.change_from_baseline_builder,
            "Change from Baseline (Horizontal)",
        )

    def show_efficacy_continuous_tab(self) -> None:
        self._activate(
            self.efficacy_continuous_builder,
            "Efficacy Continuous",
        )

    def show_efficacy_categorical_tab(self) -> None:
        self._activate(
            self.efficacy_categorical_builder,
            "Efficacy Categorical",
        )

    def show_listing_tab(self) -> None:
        self._activate(self.listing_builder, "Listing Generator")

    def show_comparison_tab(self) -> None:
        self._activate(self.comparison_page, "Row Comparison")

    def _close_tab(self, index: int) -> None:
        page = self.tabs.widget(index)
        self.tabs.removeTab(index)
        if page is self.comparison_page:
            self.clear_comparison_requested.emit()
        if self.tabs.count() == 0:
            self.all_tabs_closed.emit()

    @staticmethod
    def _format(value: float | None, decimals: int) -> str:
        if value is None:
            return "—"
        if isinstance(value, int):
            return f"{value:,}"
        quantum = Decimal(1).scaleb(-decimals)
        rounded = Decimal(str(value)).quantize(quantum, rounding=ROUND_HALF_UP)
        return f"{rounded:,.{decimals}f}"

    def show_statistics(
        self,
        result: StatisticsResult,
        statistic_keys: list[str],
        decimal_offsets: dict[str, int],
        filter_description: str,
    ) -> None:
        labels = dict(PROC_MEANS_STATISTICS)
        self.statistics_scope.setText(
            f"{result.variable} — {result.label or 'Numeric'}\n"
            f"Scope: {result.filtered_rows:,} filtered rows; {filter_description}\n"
            f"Observed base decimals: {result.base_decimals}; maximum output: 4\n"
            f"Mean CI: {result.confidence * 100:g}% Student-t"
        )
        self.statistics_table.setRowCount(len(statistic_keys))
        for row, key in enumerate(statistic_keys):
            self.statistics_table.setItem(row, 0, QTableWidgetItem(labels[key]))
            self.statistics_table.setItem(
                row,
                1,
                QTableWidgetItem(
                    self._format(
                        result.values.get(key),
                        min(4, result.base_decimals + decimal_offsets.get(key, 0)),
                    )
                ),
            )
        self.show_statistics_tab()

    def mark_statistics_stale(self) -> None:
        if self.statistics_table.rowCount():
            self.statistics_scope.setText(
                "The filter, sort, or dataset changed. Recalculate to refresh this result."
            )

    def clear_statistics(self) -> None:
        self.statistics_table.setRowCount(0)
        self.statistics_scope.setText("Run PROC MEANS from a numeric column.")

    def show_comparison(
        self, result: RowComparisonResult, metadata: DatasetMetadata
    ) -> None:
        by_name = {variable.name: variable for variable in metadata.variables}
        columns = ["Variable", "Label", "Type"] + [
            f"Row {row.view_row + 1}" for row in result.rows
        ]
        self.comparison_table.setColumnCount(len(columns))
        self.comparison_table.setHorizontalHeaderLabels(columns)
        self.comparison_table.setRowCount(len(result.differing_variables))
        positions = {
            variable.name: index for index, variable in enumerate(metadata.variables)
        }
        for table_row, name in enumerate(result.differing_variables):
            variable = by_name[name]
            self.comparison_table.setItem(table_row, 0, QTableWidgetItem(name))
            self.comparison_table.setItem(
                table_row, 1, QTableWidgetItem(variable.label)
            )
            self.comparison_table.setItem(
                table_row, 2, QTableWidgetItem(variable.kind.title())
            )
            value_index = positions[name]
            for result_column, row in enumerate(result.rows, start=3):
                value = row.values[value_index]
                self.comparison_table.setItem(
                    table_row,
                    result_column,
                    QTableWidgetItem("(Missing)" if value is None else str(value)),
                )
        self.comparison_scope.setText(
            f"Compared {len(result.rows)} rows; "
            f"{len(result.differing_variables)} variables differ. "
            "Double-click a variable to locate its visible column."
        )
        self.comparison_table.resizeColumnsToContents()
        self.show_comparison_tab()

    def clear_comparison(self) -> None:
        self.comparison_table.setRowCount(0)
        self.comparison_table.setColumnCount(0)
        self.comparison_scope.setText("Select at least two rows to compare.")

    def _comparison_activated(self, row: int, _column: int) -> None:
        item = self.comparison_table.item(row, 0)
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
