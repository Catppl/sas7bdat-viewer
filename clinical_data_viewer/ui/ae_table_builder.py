from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import Qt, Signal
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
    QVBoxLayout,
    QWidget,
)

from ..domain import DatasetMetadata
from .analysis_source_selector import AnalysisSourceSelector
from .widgets import ClickOnlyComboBox


@dataclass(frozen=True, slots=True)
class AeTableBuilderSelection:
    dataset_filter_text: str
    treatment_variable: str
    soc_variable: str
    pt_variable: str
    denominator_type: str
    population_tab: object | None
    population_treatment_variable: str
    population_filter_text: str
    include_any_ae: bool
    any_ae_label: str
    include_total: bool
    percent_digits: int
    soc_missing_policy: str
    pt_missing_policy: str
    layout: str = "soc_pt"
    grade_variable: str = ""
    grade_levels_text: str = ""
    fatal_variable: str = ""
    fatal_value_text: str = ""
    fatal_label: str = "Fatal"
    thresholds_text: str = ""
    grade_missing_label: str = "Missing"


class AeTableBuilder(QWidget):
    source_selected = Signal(object)
    run_requested = Signal(object)
    sas_code_requested = Signal(object)
    validation_error = Signal(str)
    browse_adsl_requested = Signal()
    cleared = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._metadata = None
        self._source_filter_snapshot = ""
        self._filter_text = ""
        self._busy = False
        self._source_kind = "sas"
        self._source_available = False
        self._adsl_user_selected = False
        self._population_treatment_user_selected = False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(6, 6, 6, 6)
        outer.addWidget(scroll, 1)
        source = QGroupBox("Source")
        form = QFormLayout(source)
        self.source_selector = AnalysisSourceSelector()
        self.source_selector.source_selected.connect(self.source_selected)
        form.addRow("Dataset", self.source_selector)
        self.source_label = QLabel("Select a fully loaded source dataset.")
        self.source_label.setWordWrap(True)
        form.addRow(self.source_label)
        self.layout_mode = ClickOnlyComboBox()
        self.layout_mode.addItem("SOC / Preferred Term", "soc_pt")
        self.layout_mode.addItem(
            "SOC / Preferred Term / Worst Grade", "soc_pt_worst_grade"
        )
        self.layout_mode.currentIndexChanged.connect(self._sync_layout_mode)
        form.addRow("Table layout", self.layout_mode)
        self.treatment = ClickOnlyComboBox()
        self.treatment.currentIndexChanged.connect(self._source_treatment_changed)
        form.addRow("Treatment variable", self.treatment)
        subject = QLabel("USUBJID")
        subject.setTextInteractionFlags(Qt.TextSelectableByMouse)
        form.addRow("Subject ID", subject)
        self.soc = ClickOnlyComboBox()
        form.addRow("SOC variable", self.soc)
        self.pt = ClickOnlyComboBox()
        form.addRow("PT variable", self.pt)
        self.soc_missing_policy = ClickOnlyComboBox()
        self.pt_missing_policy = ClickOnlyComboBox()
        for combo in (self.soc_missing_policy, self.pt_missing_policy):
            combo.addItem("Exclude", "exclude")
            combo.addItem('Show as "Uncoded"', "uncoded")
            combo.setCurrentIndex(combo.findData("uncoded"))
        self.soc_missing_label = QLabel("Missing SOC")
        self.pt_missing_label = QLabel("Missing PT")
        form.addRow(self.soc_missing_label, self.soc_missing_policy)
        form.addRow(self.pt_missing_label, self.pt_missing_policy)
        self.soc.currentTextChanged.connect(
            lambda value: self.soc_missing_label.setText(
                f"Missing SOC ({value})" if value else "Missing SOC"
            )
        )
        self.pt.currentTextChanged.connect(
            lambda value: self.pt_missing_label.setText(
                f"Missing PT ({value})" if value else "Missing PT"
            )
        )
        layout.addWidget(source)
        filters = QGroupBox("Dataset Filter")
        f = QVBoxLayout(filters)
        self.dataset_filter = QPlainTextEdit()
        self.dataset_filter.setPlaceholderText('e.g. TRTEMFL = "Y"')
        self.dataset_filter.setMaximumHeight(78)
        self.dataset_filter.textChanged.connect(
            lambda: setattr(
                self, "_filter_text", self.dataset_filter.toPlainText().strip()
            )
        )
        f.addWidget(self.dataset_filter)
        layout.addWidget(filters)
        self.grade_options = QGroupBox("Worst Grade")
        gf = QFormLayout(self.grade_options)
        self.grade_variable = ClickOnlyComboBox()
        gf.addRow("Grade variable", self.grade_variable)
        self.grade_levels = QPlainTextEdit()
        self.grade_levels.setPlaceholderText(
            "One ordered level per line, for example:\n"
            "1=Grade = 1\n2=Grade = 2\n3=Grade = 3\n4=Grade = 4"
        )
        self.grade_levels.setPlainText(
            "1=Grade = 1\n2=Grade = 2\n3=Grade = 3\n4=Grade = 4"
        )
        self.grade_levels.setMaximumHeight(108)
        gf.addRow("Grade levels", self.grade_levels)
        self.fatal_variable = ClickOnlyComboBox()
        gf.addRow("Fatal variable", self.fatal_variable)
        self.fatal_value = QLineEdit("FATAL")
        gf.addRow("Fatal value", self.fatal_value)
        self.fatal_label = QLineEdit("Fatal")
        gf.addRow("Fatal label", self.fatal_label)
        self.grade_thresholds = QPlainTextEdit()
        self.grade_thresholds.setPlaceholderText(
            "Rank=label, one threshold per line"
        )
        self.grade_thresholds.setPlainText(
            "2=Grade ≥ 2\n3=Grade ≥ 3\n4=Grade ≥ 4"
        )
        self.grade_thresholds.setMaximumHeight(86)
        gf.addRow("Threshold rows", self.grade_thresholds)
        self.grade_missing_label = QLineEdit("Missing")
        gf.addRow("Missing label", self.grade_missing_label)
        layout.addWidget(self.grade_options)
        denom = QGroupBox("Denominator")
        df = QFormLayout(denom)
        self.denominator_type = ClickOnlyComboBox()
        self.denominator_type.addItem("Population N (ADSL)", "population")
        self.denominator_type.addItem("Same-universe N", "same_universe")
        self.denominator_type.currentIndexChanged.connect(self._sync_denominator)
        df.addRow("Type", self.denominator_type)
        self.adsl = ClickOnlyComboBox()
        self.adsl.currentIndexChanged.connect(self._adsl_changed)
        row = QHBoxLayout()
        row.addWidget(self.adsl, 1)
        browse = QPushButton("Browse…")
        browse.clicked.connect(self.browse_adsl_requested)
        row.addWidget(browse)
        df.addRow("ADSL dataset", row)
        self.population_treatment = ClickOnlyComboBox()
        self.population_treatment.currentIndexChanged.connect(
            self._population_treatment_changed
        )
        df.addRow("ADSL treatment variable", self.population_treatment)
        self.population_where = QLineEdit()
        self.population_where.setPlaceholderText('e.g. SAFFL = "Y"')
        df.addRow("Population WHERE", self.population_where)
        layout.addWidget(denom)
        options = QGroupBox("Display")
        of = QFormLayout(options)
        self.include_any = QCheckBox("Include Any AE row")
        self.include_any.setChecked(True)
        of.addRow(self.include_any)
        self.any_label = QLineEdit("Any AE")
        of.addRow("Any AE label", self.any_label)
        self.include_total = QCheckBox("Include Total column")
        self.include_total.setChecked(True)
        of.addRow(self.include_total)
        self.percent_digits = QSpinBox()
        self.percent_digits.setRange(0, 4)
        self.percent_digits.setValue(1)
        of.addRow("Percent digits", self.percent_digits)
        layout.addWidget(options)
        layout.addStretch(1)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        scroll.setWidget(content)
        # Keep controls usable when the analysis dock is in its compact AE
        # layout; a horizontal row would force the whole page wide again.
        buttons = QVBoxLayout()
        clear = QPushButton("Clear")
        clear.clicked.connect(self.clear)
        buttons.addWidget(clear)
        self.sas_code_button = QPushButton("SAS Code Generator…")
        self.sas_code_button.clicked.connect(self._generate_sas_code)
        buttons.addWidget(self.sas_code_button)
        self.run_button = QPushButton("Run AE Table")
        self.run_button.setDefault(True)
        self.run_button.clicked.connect(self._run)
        buttons.addWidget(self.run_button, 1)
        outer.addLayout(buttons)
        self._sync_denominator()
        self._sync_layout_mode()
        self.set_dataset(None, "")

    def set_source_datasets(self, datasets, selected=None) -> None:
        self.source_selector.set_sources(datasets, selected)

    def set_dataset(
        self,
        metadata: DatasetMetadata | None,
        source_text: str,
        filter_text: str = "",
        source_kind: str = "sas",
    ):
        self._source_kind = source_kind
        self._source_available = metadata is not None
        if metadata is not None and metadata is not self._metadata:
            previous = {
                "treatment": self.treatment.currentText(),
                "soc": self.soc.currentText(),
                "pt": self.pt.currentText(),
                "soc_missing_policy": self.soc_missing_policy.currentData(),
                "pt_missing_policy": self.pt_missing_policy.currentData(),
                "grade": self.grade_variable.currentText(),
                "fatal": self.fatal_variable.currentText(),
            }
            self._metadata = metadata
            if self._filter_text == self._source_filter_snapshot:
                self._filter_text = filter_text.strip()
                self._source_filter_snapshot = self._filter_text
                self.dataset_filter.setPlainText(self._filter_text)
            names = [v.name for v in metadata.variables]
            for key, combo, preferred in (
                (
                    "treatment",
                    self.treatment,
                    ("TRT01A", "TRT01P", "TRTA", "TRT01AN", "TRTAN"),
                ),
                ("soc", self.soc, ("AEBODSYS",)),
                ("pt", self.pt, ("AEDECOD",)),
                (
                    "grade",
                    self.grade_variable,
                    ("AETOXGR", "AETOXGRN", "ATOXGR", "ATOXGRN"),
                ),
                ("fatal", self.fatal_variable, ("AEOUT",)),
            ):
                combo.clear()
                combo.addItems(names)
                if previous[key] in names:
                    combo.setCurrentText(previous[key])
                    continue
                for candidate in preferred:
                    index = combo.findText(candidate, Qt.MatchFixedString)
                    if index >= 0:
                        combo.setCurrentIndex(index)
                        break
            for combo, key in (
                (self.soc_missing_policy, "soc_missing_policy"),
                (self.pt_missing_policy, "pt_missing_policy"),
            ):
                index = combo.findData(previous[key])
                if index >= 0:
                    combo.setCurrentIndex(index)
            self._population_treatment_user_selected = False
            self._refresh_population_treatment_variables()
        self.source_label.setText(
            f"Source: {source_text}"
            if metadata
            else "Select a fully loaded source dataset."
        )
        enabled = self._source_available and not self._busy
        self.setEnabled(True)
        self.source_selector.setEnabled(not self._busy)
        self.run_button.setEnabled(enabled)
        self.sas_code_button.setEnabled(enabled and source_kind == "sas")
        self.sas_code_button.setToolTip(
            "SAS code generation for merged AE sources is not available yet."
            if source_kind == "merge"
            else "Generate reusable SAS code from the current AE configuration."
        )

    def inherit_current_filter(self, text: str):
        if self._filter_text == self._source_filter_snapshot:
            self._filter_text = text.strip()
            self._source_filter_snapshot = self._filter_text
            self.dataset_filter.setPlainText(self._filter_text)

    def current_filter_text(self):
        return self._filter_text

    def set_adsl_sources(self, datasets):
        current = self.adsl.currentData()
        self.adsl.blockSignals(True)
        self.adsl.clear()
        for tab, label in datasets:
            self.adsl.addItem(label, tab)
        if current is not None and self.adsl.findData(current) >= 0:
            self.adsl.setCurrentIndex(self.adsl.findData(current))
        elif datasets and not self._adsl_user_selected:
            for index in range(self.adsl.count()):
                tab = self.adsl.itemData(index)
                if (
                    getattr(getattr(tab, "handle", None), "metadata", None)
                    and tab.handle.metadata.name.casefold() == "adsl"
                ):
                    self.adsl.setCurrentIndex(index)
                    break
        self.adsl.blockSignals(False)
        self._sync_denominator()
        self._refresh_population_treatment_variables()

    def select_adsl(self, tab):
        index = self.adsl.findData(tab)
        if index >= 0:
            self._adsl_user_selected = True
            self.adsl.setCurrentIndex(index)

    def _adsl_changed(self, _index):
        if not self.adsl.signalsBlocked():
            self._adsl_user_selected = True
            self._refresh_population_treatment_variables()

    def _population_treatment_changed(self, _index):
        if not self.population_treatment.signalsBlocked():
            self._population_treatment_user_selected = True

    def _source_treatment_changed(self, _index):
        if (
            not self.treatment.signalsBlocked()
            and not self._population_treatment_user_selected
        ):
            self._refresh_population_treatment_variables()

    def _refresh_population_treatment_variables(self):
        selected = (
            self.population_treatment.currentText()
            if self._population_treatment_user_selected
            else ""
        )
        tab = self.adsl.currentData()
        metadata = getattr(getattr(tab, "handle", None), "metadata", None)
        names = [variable.name for variable in metadata.variables] if metadata else []
        self.population_treatment.blockSignals(True)
        self.population_treatment.clear()
        self.population_treatment.addItems(names)
        preferred = selected if selected in names else self.treatment.currentText()
        index = self.population_treatment.findText(preferred, Qt.MatchFixedString)
        if index < 0:
            index = next(
                (
                    position
                    for position, name in enumerate(names)
                    if name.casefold().startswith("trt")
                ),
                -1,
            )
        if index >= 0:
            self.population_treatment.setCurrentIndex(index)
        self.population_treatment.blockSignals(False)

    def _sync_denominator(self):
        population = self.denominator_type.currentData() == "population"
        self.adsl.setEnabled(population and not self._busy)
        self.population_treatment.setEnabled(population and not self._busy)
        self.population_where.setEnabled(population and not self._busy)

    def _sync_layout_mode(self):
        self.grade_options.setVisible(
            self.layout_mode.currentData() == "soc_pt_worst_grade"
        )

    def set_layout_mode(self, mode: str) -> None:
        index = self.layout_mode.findData(mode)
        if index >= 0:
            self.layout_mode.setCurrentIndex(index)

    def set_busy(self, busy: bool, message: str = ""):
        self._busy = busy
        self.source_selector.setEnabled(not busy)
        available = not busy and self._source_available
        self.run_button.setEnabled(available)
        self.sas_code_button.setEnabled(available and self._source_kind == "sas")
        self._sync_denominator()
        self.status.setText(message)

    def clear(self):
        self.dataset_filter.clear()
        self.population_where.clear()
        self.soc_missing_policy.setCurrentIndex(
            self.soc_missing_policy.findData("uncoded")
        )
        self.pt_missing_policy.setCurrentIndex(
            self.pt_missing_policy.findData("uncoded")
        )
        self.status.clear()
        self.cleared.emit()

    def _selection(self):
        if self._metadata is None:
            return
        population = (
            self.adsl.currentData()
            if self.denominator_type.currentData() == "population"
            else None
        )
        return AeTableBuilderSelection(
            self._filter_text,
            self.treatment.currentText(),
            self.soc.currentText(),
            self.pt.currentText(),
            self.denominator_type.currentData(),
            population,
            self.population_treatment.currentText(),
            self.population_where.text().strip(),
            self.include_any.isChecked(),
            self.any_label.text().strip() or "Any AE",
            self.include_total.isChecked(),
            self.percent_digits.value(),
            self.soc_missing_policy.currentData(),
            self.pt_missing_policy.currentData(),
            self.layout_mode.currentData(),
            self.grade_variable.currentText(),
            self.grade_levels.toPlainText().strip(),
            self.fatal_variable.currentText(),
            self.fatal_value.text().strip(),
            self.fatal_label.text().strip() or "Fatal",
            self.grade_thresholds.toPlainText().strip(),
            self.grade_missing_label.text().strip() or "Missing",
        )

    def _run(self):
        selection = self._selection()
        if selection is not None:
            self.run_requested.emit(selection)

    def _generate_sas_code(self):
        selection = self._selection()
        if selection is not None and self._source_kind == "sas" and not self._busy:
            self.sas_code_requested.emit(selection)
