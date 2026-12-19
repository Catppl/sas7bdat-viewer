from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ..domain import DatasetMetadata
from .analysis_source_selector import AnalysisSourceSelector
from .change_from_baseline_builder import RowVariableEditor
from .widgets import ClickOnlyComboBox


@dataclass(frozen=True, slots=True)
class EfficacyContinuousBuilderSelection:
    subject_variable: str
    outcome_variable: str
    treatment_variable: str
    context_variables: tuple[str, ...]
    control_value_text: str
    control_label: str
    treatment_value_text: str
    treatment_label: str
    filter_text: str
    method: str
    item_label: str
    unit: str
    value_decimals: int
    p_value_decimals: int
    population_subject_variable: str
    population_treatment_variable: str
    population_filter_text: str
    include_summary: bool
    summary_statistics: tuple[str, ...]
    include_analysis: bool
    analysis_statistics: tuple[str, ...]


class EfficacyContinuousBuilder(QWidget):
    source_selected = Signal(object)
    population_selected = Signal(object)
    run_requested = Signal(object)
    sas_code_requested = Signal(object)
    shell_preview_requested = Signal()
    validation_error = Signal(str)
    cleared = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("efficacyContinuousBuilder")
        self._metadata: DatasetMetadata | None = None
        self._population_metadata: DatasetMetadata | None = None
        self._source_text = ""
        self._population_source_text = ""
        self._source_format = ""
        self._busy = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(5)
        scroll.setWidget(content)
        outer.addWidget(scroll, 1)

        source_box = QGroupBox("Analysis Source")
        source_layout = QVBoxLayout(source_box)
        self.source_selector = AnalysisSourceSelector()
        self.source_selector.source_selected.connect(self.source_selected)
        source_layout.addWidget(self.source_selector)
        self.source_label = QLabel("Select a fully loaded analysis dataset.")
        self.source_label.setWordWrap(True)
        source_layout.addWidget(self.source_label)
        layout.addWidget(source_box)

        variables = QGroupBox("Variables")
        variable_form = QFormLayout(variables)
        self.subject_variable = ClickOnlyComboBox()
        self.outcome_variable = ClickOnlyComboBox()
        self.treatment_variable = ClickOnlyComboBox()
        variable_form.addRow("Subject", self.subject_variable)
        variable_form.addRow("Numeric Outcome", self.outcome_variable)
        variable_form.addRow("Treatment", self.treatment_variable)
        self.context_variables = RowVariableEditor()
        self.context_variables.validation_error.connect(self.validation_error)
        variable_form.addRow("Context (ordered)", self.context_variables)
        layout.addWidget(variables)

        groups = QGroupBox("Two Groups and Direction")
        group_form = QFormLayout(groups)
        self.control_value = QLineEdit()
        self.control_value.setPlaceholderText("Raw value, e.g. Placebo or 0")
        self.control_label = QLineEdit("Placebo")
        self.treatment_value = QLineEdit()
        self.treatment_value.setPlaceholderText("Raw value, e.g. Drug A or 1")
        self.treatment_label = QLineEdit("Drug A")
        group_form.addRow("Control raw value", self.control_value)
        group_form.addRow("Control header", self.control_label)
        group_form.addRow("Treatment raw value", self.treatment_value)
        group_form.addRow("Treatment header", self.treatment_label)
        direction = QLabel("Treatment Difference is always Treatment − Control.")
        direction.setWordWrap(True)
        group_form.addRow(direction)
        layout.addWidget(groups)

        output_sections = QGroupBox("Output Sections and Display Items")
        output_layout = QVBoxLayout(output_sections)
        self.summary_section = QGroupBox("Summary Statistics")
        self.summary_section.setCheckable(True)
        self.summary_section.setChecked(True)
        summary_layout = QGridLayout(self.summary_section)
        self.summary_items = self._add_statistic_checkboxes(
            summary_layout,
            (
                ("n", "n"),
                ("mean", "Mean"),
                ("sd", "SD"),
                ("se", "SE"),
                ("ci80_mean", "80% CI (Mean)"),
                ("ci95_mean", "95% CI (Mean)"),
                ("median", "Median"),
                ("q1_q3", "Q1, Q3"),
                ("min_max", "Min, Max"),
            ),
        )
        output_layout.addWidget(self.summary_section)

        self.analysis_section = QGroupBox("Unadjusted Analysis")
        self.analysis_section.setCheckable(True)
        self.analysis_section.setChecked(True)
        analysis_rows_layout = QGridLayout(self.analysis_section)
        self.analysis_items = self._add_statistic_checkboxes(
            analysis_rows_layout,
            (
                ("n", "n"),
                ("estimate", "Estimate"),
                ("se", "SE"),
                ("ci80", "80% CI"),
                ("ci95", "95% CI"),
                ("p_value", "p-value"),
            ),
        )
        output_layout.addWidget(self.analysis_section)
        layout.addWidget(output_sections)

        analysis = QGroupBox("Analysis Settings")
        analysis_form = QFormLayout(analysis)
        self.method = ClickOnlyComboBox()
        self.method.addItem("Welch (unequal variances)", "welch")
        self.method.addItem("Pooled Student t-test", "pooled")
        analysis_form.addRow("Method", self.method)
        note = QLabel(
            "Normality and variance diagnostics are reported for review only. "
            "They do not change this selection."
        )
        note.setWordWrap(True)
        analysis_form.addRow(note)
        self.item_label = QLineEdit("Analysis Variable")
        self.unit = QLineEdit()
        self.value_decimals = QSpinBox()
        self.value_decimals.setRange(0, 4)
        self.value_decimals.setValue(1)
        self.p_value_decimals = QSpinBox()
        self.p_value_decimals.setRange(0, 4)
        self.p_value_decimals.setValue(3)
        analysis_form.addRow("Item Label", self.item_label)
        analysis_form.addRow("Unit", self.unit)
        analysis_form.addRow("Value Decimals", self.value_decimals)
        analysis_form.addRow("P-value Decimals", self.p_value_decimals)
        layout.addWidget(analysis)

        filters = QGroupBox("Analysis Filter")
        filter_layout = QVBoxLayout(filters)
        self.filter_editor = QPlainTextEdit()
        self.filter_editor.setMaximumHeight(68)
        self.filter_editor.setPlaceholderText('e.g. SAFFL = "Y" and ANL01FL = "Y"')
        filter_layout.addWidget(self.filter_editor)
        layout.addWidget(filters)

        population_box = QGroupBox("Population Dataset for Header N")
        population_layout = QFormLayout(population_box)
        self.population_selector = AnalysisSourceSelector()
        self.population_selector.source_selected.connect(self.population_selected)
        population_layout.addRow(self.population_selector)
        self.population_label = QLabel("If omitted, the analysis source is used.")
        self.population_label.setWordWrap(True)
        population_layout.addRow(self.population_label)
        self.population_subject_variable = ClickOnlyComboBox()
        self.population_treatment_variable = ClickOnlyComboBox()
        self.population_filter_editor = QPlainTextEdit()
        self.population_filter_editor.setMaximumHeight(68)
        self.population_filter_editor.setPlaceholderText('e.g. SAFFL = "Y"')
        population_layout.addRow("Subject", self.population_subject_variable)
        population_layout.addRow("Treatment", self.population_treatment_variable)
        population_layout.addRow("Population WHERE", self.population_filter_editor)
        layout.addWidget(population_box)

        self.status = QLabel("")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        layout.addStretch(1)

        upper = QHBoxLayout()
        preview = QPushButton("Shell Preview…")
        preview.clicked.connect(self.shell_preview_requested)
        clear = QPushButton("Clear")
        clear.clicked.connect(self.clear)
        upper.addWidget(preview)
        upper.addWidget(clear)
        outer.addLayout(upper)
        lower = QHBoxLayout()
        self.sas_code_button = QPushButton("SAS Code Generator…")
        self.sas_code_button.clicked.connect(
            lambda: self.sas_code_requested.emit(self.selection())
        )
        self.run_button = QPushButton("Run")
        self.run_button.setDefault(True)
        self.run_button.clicked.connect(self._run)
        lower.addWidget(self.sas_code_button)
        lower.addWidget(self.run_button)
        outer.addLayout(lower)
        self.set_dataset(None)
        self.set_population_dataset(None)

    @staticmethod
    def _add_statistic_checkboxes(
        layout: QGridLayout,
        definitions: tuple[tuple[str, str], ...],
    ) -> dict[str, QCheckBox]:
        checkboxes: dict[str, QCheckBox] = {}
        for index, (key, label) in enumerate(definitions):
            checkbox = QCheckBox(label)
            checkbox.setChecked(True)
            layout.addWidget(checkbox, index // 2, index % 2)
            checkboxes[key] = checkbox
        return checkboxes

    def set_source_datasets(self, datasets, selected=None) -> None:
        self.source_selector.set_sources(datasets, selected)

    def set_population_datasets(self, datasets, selected=None) -> None:
        self.population_selector.set_sources(datasets, selected)

    @staticmethod
    def _fill_combo(combo, metadata, *, numeric_only=False) -> None:
        selected = combo.currentData()
        combo.clear()
        if metadata is not None:
            for variable in metadata.variables:
                if numeric_only and variable.kind != "numeric":
                    continue
                combo.addItem(variable.name, variable.name)
        if selected:
            index = combo.findData(selected)
            if index >= 0:
                combo.setCurrentIndex(index)

    def set_dataset(
        self,
        metadata: DatasetMetadata | None,
        source_text: str = "",
        current_filter: str = "",
    ) -> None:
        same = metadata is not None and source_text == self._source_text
        self._metadata = metadata
        self._source_text = source_text if metadata else ""
        self._source_format = (
            Path(source_text).suffix.casefold().lstrip(".") if metadata else ""
        )
        self.source_label.setText(
            f"Source: {source_text}"
            if metadata
            else "Select a fully loaded analysis dataset."
        )
        self._fill_combo(self.subject_variable, metadata)
        self._fill_combo(self.outcome_variable, metadata, numeric_only=True)
        self._fill_combo(self.treatment_variable, metadata)
        if not same:
            self.context_variables.set_metadata(metadata)
            self.filter_editor.setPlainText(current_filter)
        self._sync_busy()

    def set_source_unavailable(self) -> None:
        self.set_dataset(None)

    def set_population_dataset(
        self,
        metadata: DatasetMetadata | None,
        source_text: str = "",
        current_filter: str = "",
    ) -> None:
        same = metadata is not None and source_text == self._population_source_text
        self._population_metadata = metadata
        self._population_source_text = source_text if metadata else ""
        self.population_label.setText(
            f"Population: {source_text}"
            if metadata
            else "If omitted, the analysis source is used."
        )
        self._fill_combo(self.population_subject_variable, metadata)
        self._fill_combo(self.population_treatment_variable, metadata)
        if metadata is not None and not same:
            self.population_filter_editor.setPlainText(current_filter)

    def selection(self) -> EfficacyContinuousBuilderSelection:
        return EfficacyContinuousBuilderSelection(
            str(self.subject_variable.currentData() or ""),
            str(self.outcome_variable.currentData() or ""),
            str(self.treatment_variable.currentData() or ""),
            tuple(name for name, _ascending in self.context_variables.selected()),
            self.control_value.text().strip(),
            self.control_label.text().strip(),
            self.treatment_value.text().strip(),
            self.treatment_label.text().strip(),
            self.filter_editor.toPlainText().strip(),
            str(self.method.currentData()),
            self.item_label.text().strip(),
            self.unit.text().strip(),
            self.value_decimals.value(),
            self.p_value_decimals.value(),
            str(self.population_subject_variable.currentData() or ""),
            str(self.population_treatment_variable.currentData() or ""),
            self.population_filter_editor.toPlainText().strip(),
            self.summary_section.isChecked(),
            tuple(
                key
                for key, checkbox in self.summary_items.items()
                if checkbox.isChecked()
            ),
            self.analysis_section.isChecked(),
            tuple(
                key
                for key, checkbox in self.analysis_items.items()
                if checkbox.isChecked()
            ),
        )

    def _run(self) -> None:
        if self._metadata is None:
            self.validation_error.emit("Select a fully loaded analysis dataset first.")
            return
        self.run_requested.emit(self.selection())

    def clear(self) -> None:
        for combo in (
            self.subject_variable,
            self.outcome_variable,
            self.treatment_variable,
            self.population_subject_variable,
            self.population_treatment_variable,
        ):
            combo.setCurrentIndex(-1)
        self.context_variables.set_variables(())
        self.control_value.clear()
        self.treatment_value.clear()
        self.control_label.setText("Placebo")
        self.treatment_label.setText("Drug A")
        self.filter_editor.clear()
        self.population_filter_editor.clear()
        self.method.setCurrentIndex(0)
        self.item_label.setText("Analysis Variable")
        self.unit.clear()
        self.value_decimals.setValue(1)
        self.p_value_decimals.setValue(3)
        self.summary_section.setChecked(True)
        self.analysis_section.setChecked(True)
        for checkbox in (*self.summary_items.values(), *self.analysis_items.values()):
            checkbox.setChecked(True)
        self.cleared.emit()

    def set_busy(self, busy: bool, message: str = "") -> None:
        self._busy = busy
        self.status.setText(message)
        self._sync_busy()

    def _sync_busy(self) -> None:
        enabled = self._metadata is not None and not self._busy
        self.run_button.setEnabled(enabled)
        self.sas_code_button.setEnabled(enabled and self._source_format == "sas7bdat")


__all__ = ["EfficacyContinuousBuilder", "EfficacyContinuousBuilderSelection"]
