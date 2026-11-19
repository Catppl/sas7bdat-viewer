from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ..domain import DatasetMetadata
from .analysis_source_selector import AnalysisSourceSelector
from .change_from_baseline_builder import RowVariableEditor
from .widgets import ClickOnlyComboBox


@dataclass(frozen=True, slots=True)
class EfficacyCategoricalBlockSelection:
    block_id: str
    label: str
    outcome_variable: str
    event_values_text: str
    context_variables: tuple[str, ...]
    level_order_text: str
    strata_variables: tuple[str, ...]
    strata_reference_values_text: str
    interaction_variable: str
    interaction_reference_value_text: str
    include_unstratified: bool
    include_stratified: bool
    include_interaction: bool
    show_ci80: bool
    show_ci95: bool


@dataclass(frozen=True, slots=True)
class EfficacyCategoricalBuilderSelection:
    subject_variable: str
    treatment_variable: str
    control_value_text: str
    control_label: str
    treatment_value_text: str
    treatment_label: str
    filter_text: str
    population_subject_variable: str
    population_treatment_variable: str
    population_filter_text: str
    test_method: str
    percent_decimals: int
    effect_decimals: int
    p_value_decimals: int
    blocks: tuple[EfficacyCategoricalBlockSelection, ...]


class AnalysisBlockEditor(QWidget):
    validation_error = Signal(str)

    def __init__(self, number: int, parent=None) -> None:
        super().__init__(parent)
        self._metadata: DatasetMetadata | None = None
        form = QFormLayout(self)
        self.block_id = QLineEdit(f"analysis_{number}")
        self.label = QLineEdit(f"Categorical Outcome {number}")
        self.outcome_variable = ClickOnlyComboBox()
        self.event_values = QLineEdit()
        self.event_values.setPlaceholderText(
            "Raw values separated by |, e.g. Responder|Improved"
        )
        self.level_order = QLineEdit()
        self.level_order.setPlaceholderText("Optional raw display order separated by |")
        self.context_variables = RowVariableEditor()
        self.context_variables.validation_error.connect(self.validation_error)
        self.strata_variables = RowVariableEditor()
        self.strata_variables.validation_error.connect(self.validation_error)
        self.strata_reference_values = QLineEdit()
        self.strata_reference_values.setPlaceholderText(
            "One raw reference per stratum, separated by |"
        )
        self.interaction_variable = ClickOnlyComboBox()
        self.interaction_reference_value = QLineEdit()
        self.interaction_reference_value.setPlaceholderText("Raw reference value")
        self.include_unstratified = QCheckBox("Include unstratified odds")
        self.include_unstratified.setChecked(True)
        self.include_stratified = QCheckBox("Include stratified odds")
        self.include_interaction = QCheckBox(
            "Include treatment-by-factor interaction test"
        )
        self.show_ci80 = QCheckBox("80% CI")
        self.show_ci80.setChecked(True)
        self.show_ci95 = QCheckBox("95% CI")
        self.show_ci95.setChecked(True)
        form.addRow("Block ID", self.block_id)
        form.addRow("Display Label", self.label)
        form.addRow("Outcome Variable", self.outcome_variable)
        form.addRow("Event Levels", self.event_values)
        form.addRow("Context (ordered)", self.context_variables)
        form.addRow("Custom Level Order", self.level_order)
        form.addRow("Strata (categorical, ordered)", self.strata_variables)
        form.addRow("Strata Reference Values", self.strata_reference_values)
        form.addRow("Interaction Variable", self.interaction_variable)
        form.addRow("Interaction Reference Value", self.interaction_reference_value)
        form.addRow(self.include_unstratified)
        form.addRow(self.include_stratified)
        form.addRow(self.include_interaction)
        ci_row = QHBoxLayout()
        ci_row.addWidget(self.show_ci80)
        ci_row.addWidget(self.show_ci95)
        ci_row.addStretch(1)
        form.addRow("Confidence Intervals", ci_row)

    def set_metadata(self, metadata: DatasetMetadata | None) -> None:
        self._metadata = metadata
        outcome = self.outcome_variable.currentData()
        interaction = self.interaction_variable.currentData()
        contexts = tuple(name for name, _ascending in self.context_variables.selected())
        strata = tuple(name for name, _ascending in self.strata_variables.selected())
        self.outcome_variable.clear()
        self.interaction_variable.clear()
        self.interaction_variable.addItem("None", "")
        if metadata is not None:
            for variable in metadata.variables:
                self.outcome_variable.addItem(variable.name, variable.name)
                self.interaction_variable.addItem(variable.name, variable.name)
        for combo, value in (
            (self.outcome_variable, outcome),
            (self.interaction_variable, interaction),
        ):
            index = combo.findData(value)
            if index >= 0:
                combo.setCurrentIndex(index)
        self.context_variables.set_metadata(metadata)
        self.strata_variables.set_metadata(metadata)
        available = (
            {variable.name.casefold(): variable.name for variable in metadata.variables}
            if metadata
            else {}
        )
        self.context_variables.set_variables(
            tuple(
                (available[name.casefold()], True)
                for name in contexts
                if name.casefold() in available
            )
        )
        self.strata_variables.set_variables(
            tuple(
                (available[name.casefold()], True)
                for name in strata
                if name.casefold() in available
            )
        )

    def selection(self) -> EfficacyCategoricalBlockSelection:
        return EfficacyCategoricalBlockSelection(
            self.block_id.text().strip(),
            self.label.text().strip(),
            str(self.outcome_variable.currentData() or ""),
            self.event_values.text().strip(),
            tuple(name for name, _ascending in self.context_variables.selected()),
            self.level_order.text().strip(),
            tuple(name for name, _ascending in self.strata_variables.selected()),
            self.strata_reference_values.text().strip(),
            str(self.interaction_variable.currentData() or ""),
            self.interaction_reference_value.text().strip(),
            self.include_unstratified.isChecked(),
            self.include_stratified.isChecked(),
            self.include_interaction.isChecked(),
            self.show_ci80.isChecked(),
            self.show_ci95.isChecked(),
        )


class EfficacyCategoricalBuilder(QWidget):
    source_selected = Signal(object)
    population_selected = Signal(object)
    run_requested = Signal(object)
    sas_code_requested = Signal(object)
    shell_preview_requested = Signal()
    validation_error = Signal(str)
    cleared = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("efficacyCategoricalBuilder")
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

        roles = QGroupBox("Shared Variables")
        role_form = QFormLayout(roles)
        self.subject_variable = ClickOnlyComboBox()
        self.treatment_variable = ClickOnlyComboBox()
        role_form.addRow("Subject", self.subject_variable)
        role_form.addRow("Treatment", self.treatment_variable)
        layout.addWidget(roles)

        groups = QGroupBox("Two Groups and Direction")
        group_form = QFormLayout(groups)
        self.control_value = QLineEdit()
        self.control_value.setPlaceholderText("Raw value, e.g. Placebo or 0")
        self.control_label = QLineEdit("Placebo")
        self.treatment_value = QLineEdit()
        self.treatment_value.setPlaceholderText("Raw value, e.g. Drug A or 1")
        self.treatment_label = QLineEdit("Drug A")
        group_form.addRow("Control Raw Value", self.control_value)
        group_form.addRow("Control Header", self.control_label)
        group_form.addRow("Treatment Raw Value", self.treatment_value)
        group_form.addRow("Treatment Header", self.treatment_label)
        direction = QLabel(
            "Risk difference is Treatment minus Control. Odds ratio is Treatment divided by Control."
        )
        direction.setWordWrap(True)
        group_form.addRow(direction)
        layout.addWidget(groups)

        block_box = QGroupBox("Analysis Blocks")
        block_layout = QVBoxLayout(block_box)
        block_actions = QHBoxLayout()
        add_block = QPushButton("Add Block")
        add_block.clicked.connect(self.add_block)
        remove_block = QPushButton("Remove Current Block")
        remove_block.clicked.connect(self.remove_current_block)
        block_actions.addWidget(add_block)
        block_actions.addWidget(remove_block)
        block_actions.addStretch(1)
        block_layout.addLayout(block_actions)
        self.blocks = QTabWidget()
        block_layout.addWidget(self.blocks)
        layout.addWidget(block_box)

        analysis = QGroupBox("Categorical Test and Display")
        analysis_form = QFormLayout(analysis)
        self.test_method = ClickOnlyComboBox()
        self.test_method.addItem(
            "Pearson Chi-square (no Yates correction)", "chi_square"
        )
        self.test_method.addItem("Two-sided Fisher Exact", "fisher_exact")
        self.percent_decimals = QSpinBox()
        self.percent_decimals.setRange(0, 4)
        self.percent_decimals.setValue(1)
        self.effect_decimals = QSpinBox()
        self.effect_decimals.setRange(0, 4)
        self.effect_decimals.setValue(1)
        self.p_value_decimals = QSpinBox()
        self.p_value_decimals.setRange(0, 4)
        self.p_value_decimals.setValue(4)
        analysis_form.addRow("Categorical Test", self.test_method)
        note = QLabel(
            "The selected test is never changed automatically. Chi-square expected counts below 5 create a warning."
        )
        note.setWordWrap(True)
        analysis_form.addRow(note)
        analysis_form.addRow("Percent Decimals", self.percent_decimals)
        analysis_form.addRow("Odds / Effect Decimals", self.effect_decimals)
        analysis_form.addRow("P-value Decimals", self.p_value_decimals)
        layout.addWidget(analysis)

        filters = QGroupBox("Analysis Filter")
        filter_layout = QVBoxLayout(filters)
        self.filter_editor = QPlainTextEdit()
        self.filter_editor.setMaximumHeight(68)
        self.filter_editor.setPlaceholderText('e.g. EFFFL = "Y" and ANL01FL = "Y"')
        filter_layout.addWidget(self.filter_editor)
        layout.addWidget(filters)

        population_box = QGroupBox("Population Dataset for Header N")
        population_layout = QFormLayout(population_box)
        self.population_selector = AnalysisSourceSelector()
        self.population_selector.source_selected.connect(self.population_selected)
        population_layout.addRow(self.population_selector)
        self.population_label = QLabel("A separate Population Dataset is required.")
        self.population_label.setWordWrap(True)
        population_layout.addRow(self.population_label)
        self.population_subject_variable = ClickOnlyComboBox()
        self.population_treatment_variable = ClickOnlyComboBox()
        self.population_filter_editor = QPlainTextEdit()
        self.population_filter_editor.setMaximumHeight(68)
        self.population_filter_editor.setPlaceholderText('e.g. EFFFL = "Y"')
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
        self.add_block()
        self.set_dataset(None)
        self.set_population_dataset(None)

    @staticmethod
    def _fill_combo(combo, metadata) -> None:
        selected = combo.currentData()
        combo.clear()
        if metadata is not None:
            for variable in metadata.variables:
                combo.addItem(variable.name, variable.name)
        index = combo.findData(selected)
        if index >= 0:
            combo.setCurrentIndex(index)

    def add_block(self) -> None:
        editor = AnalysisBlockEditor(self.blocks.count() + 1)
        editor.validation_error.connect(self.validation_error)
        editor.set_metadata(self._metadata)
        index = self.blocks.addTab(editor, f"Block {self.blocks.count() + 1}")
        self.blocks.setCurrentIndex(index)

    def remove_current_block(self) -> None:
        if self.blocks.count() <= 1:
            self.validation_error.emit("At least one Analysis Block is required.")
            return
        index = self.blocks.currentIndex()
        widget = self.blocks.widget(index)
        self.blocks.removeTab(index)
        widget.deleteLater()

    def set_source_datasets(self, datasets, selected=None) -> None:
        self.source_selector.set_sources(datasets, selected)

    def set_population_datasets(self, datasets, selected=None) -> None:
        self.population_selector.set_sources(datasets, selected)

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
        self._fill_combo(self.treatment_variable, metadata)
        for index in range(self.blocks.count()):
            editor = self.blocks.widget(index)
            if isinstance(editor, AnalysisBlockEditor):
                editor.set_metadata(metadata)
        if not same:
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
            else "A separate Population Dataset is required."
        )
        self._fill_combo(self.population_subject_variable, metadata)
        self._fill_combo(self.population_treatment_variable, metadata)
        if metadata is not None and not same:
            self.population_filter_editor.setPlainText(current_filter)
        self._sync_busy()

    def selection(self) -> EfficacyCategoricalBuilderSelection:
        blocks = tuple(
            editor.selection()
            for index in range(self.blocks.count())
            if isinstance((editor := self.blocks.widget(index)), AnalysisBlockEditor)
        )
        return EfficacyCategoricalBuilderSelection(
            str(self.subject_variable.currentData() or ""),
            str(self.treatment_variable.currentData() or ""),
            self.control_value.text().strip(),
            self.control_label.text().strip(),
            self.treatment_value.text().strip(),
            self.treatment_label.text().strip(),
            self.filter_editor.toPlainText().strip(),
            str(self.population_subject_variable.currentData() or ""),
            str(self.population_treatment_variable.currentData() or ""),
            self.population_filter_editor.toPlainText().strip(),
            str(self.test_method.currentData()),
            self.percent_decimals.value(),
            self.effect_decimals.value(),
            self.p_value_decimals.value(),
            blocks,
        )

    def _run(self) -> None:
        if self._metadata is None:
            self.validation_error.emit("Select a fully loaded analysis dataset first.")
            return
        if self._population_metadata is None:
            self.validation_error.emit("Select a fully loaded Population Dataset.")
            return
        self.run_requested.emit(self.selection())

    def clear(self) -> None:
        self.control_value.clear()
        self.treatment_value.clear()
        self.control_label.setText("Placebo")
        self.treatment_label.setText("Drug A")
        self.filter_editor.clear()
        self.population_filter_editor.clear()
        self.test_method.setCurrentIndex(0)
        self.percent_decimals.setValue(1)
        self.effect_decimals.setValue(1)
        self.p_value_decimals.setValue(4)
        while self.blocks.count():
            widget = self.blocks.widget(0)
            self.blocks.removeTab(0)
            widget.deleteLater()
        self.add_block()
        self.cleared.emit()

    def set_busy(self, busy: bool, message: str = "") -> None:
        self._busy = busy
        self.status.setText(message)
        self._sync_busy()

    def _sync_busy(self) -> None:
        enabled = (
            self._metadata is not None
            and self._population_metadata is not None
            and not self._busy
        )
        self.run_button.setEnabled(enabled)
        self.sas_code_button.setEnabled(enabled and self._source_format == "sas7bdat")


__all__ = [
    "AnalysisBlockEditor",
    "EfficacyCategoricalBlockSelection",
    "EfficacyCategoricalBuilder",
    "EfficacyCategoricalBuilderSelection",
]
