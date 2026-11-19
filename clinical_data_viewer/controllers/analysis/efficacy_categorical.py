from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PySide6.QtWidgets import QMessageBox

from ...codegen.sas import SasEfficacyCategoricalGenerator
from ...dataset_utils import is_analysis_dataset
from ...domain import DatasetHandle
from ...efficacy_categorical import (
    EfficacyCategoricalBlock,
    EfficacyCategoricalConfig,
    EfficacyCategoricalEngine,
    build_efficacy_categorical_configuration,
)
from ...efficacy_categorical.drilldown import (
    CategoricalQueryBuilder,
    build_cell_filter,
    build_header_filter,
    lookup_cell,
    lookup_header,
)
from ...filter_engine import FilterEngine
from ...shell_assets import load_efficacy_categorical_shell_preview
from ...ui.dataset_tab import DatasetTab
from ...ui.efficacy_categorical_builder import EfficacyCategoricalBuilderSelection
from ...ui.sas_code_dialog import SasCodeDialog
from ...ui.shell_preview_dialog import ShellPreviewDialog
from ._base import AnalysisModuleController


@dataclass(frozen=True, slots=True)
class EfficacyCategoricalResultContext:
    source: DatasetHandle
    population: DatasetHandle
    config: EfficacyCategoricalConfig


class EfficacyCategoricalController(AnalysisModuleController):
    name = "efficacy_categorical"

    def __init__(self, owner: Any, temp_manager, settings) -> None:
        super().__init__(owner)
        self._host = owner._host
        self._panel = owner._panel
        self._engine = EfficacyCategoricalEngine(temp_manager)
        self._sas_generator = SasEfficacyCategoricalGenerator()
        self._query_builder = CategoricalQueryBuilder(temp_manager)
        self._source: DatasetTab | None = None
        self._population: DatasetTab | None = None
        self._input_tabs: set[DatasetTab] = set()
        self._results: dict[DatasetTab, EfficacyCategoricalResultContext] = {}

    @property
    def source(self) -> DatasetTab | None:
        if self._source is None or not self._host.is_open_dataset_tab(self._source):
            return None
        return self._source

    @property
    def population(self) -> DatasetTab | None:
        if self._population is None or not self._host.is_open_dataset_tab(
            self._population
        ):
            return None
        return self._population

    def is_input_tab(self, tab: object) -> bool:
        return tab in self._input_tabs

    def take_result_release_paths(self, tab: object) -> tuple[Path, ...] | None:
        context = self._results.pop(tab, None)
        if context is None:
            return None
        return tuple(
            dict.fromkeys(
                (
                    context.source.temporary_path.parent,
                    context.population.temporary_path.parent,
                )
            )
        )

    def refresh_sources(self, datasets=None) -> None:
        available = (
            list(datasets)
            if datasets is not None
            else self._host.available_analysis_dataset_tabs()
        )
        source = self.source
        population = self.population
        if self._source is not None and source is None:
            self._source = None
            self._set_source(None)
        elif source is not None:
            self._set_source(source)
        if self._population is not None and population is None:
            self._population = None
            self._set_population(None)
        elif population is not None:
            self._set_population(population)
        builder = self._panel.efficacy_categorical_builder
        builder.set_source_datasets(available, source)
        builder.set_population_datasets(available, population)

    def select_source(self, tab) -> None:
        if not isinstance(tab, DatasetTab):
            self._source = None
            self._set_source(None)
            return
        if not is_analysis_dataset(tab.handle) or not tab.cache_complete:
            return
        self._source = tab
        self._set_source(tab)

    def select_population(self, tab) -> None:
        if not isinstance(tab, DatasetTab):
            self._population = None
            self._set_population(None)
            return
        if not is_analysis_dataset(tab.handle) or not tab.cache_complete:
            return
        self._population = tab
        self._set_population(tab)

    def _set_source(self, tab: DatasetTab | None) -> None:
        builder = self._panel.efficacy_categorical_builder
        if tab is None:
            builder.set_source_unavailable()
            return
        builder.set_dataset(
            tab.handle.metadata, str(tab.handle.source_path), tab.current_where_text()
        )

    def _set_population(self, tab: DatasetTab | None) -> None:
        builder = self._panel.efficacy_categorical_builder
        if tab is None:
            builder.set_population_dataset(None)
            return
        builder.set_population_dataset(
            tab.handle.metadata, str(tab.handle.source_path), tab.current_where_text()
        )

    def show_builder(self) -> None:
        self.refresh_sources()
        self._panel.show_efficacy_categorical_tab()

    def show_shell_preview(self) -> None:
        dialog = ShellPreviewDialog(
            self._parent_widget(), load_efficacy_categorical_shell_preview()
        )
        dialog.setWindowTitle("Efficacy Categorical Shell Preview")
        dialog.exec()

    def clear_source(self) -> None:
        self._source = None
        self._population = None
        self._set_source(None)
        self._set_population(None)
        self.refresh_sources()

    def source_reload_started(self, tab: DatasetTab) -> None:
        if tab in {self._source, self._population}:
            self._panel.efficacy_categorical_builder.set_busy(
                True, "Source is reloading. Efficacy Categorical is unavailable."
            )

    def source_reload_completed(self, tab: DatasetTab) -> None:
        if self._source is tab:
            self._set_source(tab)
        if self._population is tab:
            self._set_population(tab)
        if tab in {self._source, self._population}:
            self._panel.efficacy_categorical_builder.set_busy(False, "Source reloaded.")

    def source_reload_failed(self, tab: DatasetTab) -> None:
        if tab in {self._source, self._population}:
            self._panel.efficacy_categorical_builder.set_busy(
                False, "Source reload failed; Builder configuration was retained."
            )

    @staticmethod
    def _variable(metadata, name: str, label: str):
        variable = next(
            (
                value
                for value in metadata.variables
                if value.name.casefold() == name.casefold()
            ),
            None,
        )
        if variable is None:
            raise ValueError(f'{label} variable "{name}" does not exist.')
        return variable

    @classmethod
    def _typed_value(
        cls, text: str, metadata, variable_name: str, label: str
    ) -> object:
        variable = cls._variable(metadata, variable_name, label)
        if variable.kind == "numeric":
            try:
                return float(text)
            except ValueError as error:
                raise ValueError(f"{label} raw value must be numeric.") from error
        if not text:
            raise ValueError(f"{label} raw value cannot be empty.")
        return text

    @classmethod
    def _typed_list(
        cls, text: str, metadata, variable_name: str, label: str
    ) -> tuple[object, ...]:
        values = tuple(value.strip() for value in text.split("|") if value.strip())
        return tuple(
            cls._typed_value(value, metadata, variable_name, label) for value in values
        )

    def _context(self, selection: EfficacyCategoricalBuilderSelection):
        tab = self.source
        population = self.population
        if tab is None or not tab.cache_complete or tab.reload_in_progress:
            QMessageBox.warning(
                self._parent_widget(),
                "Efficacy Categorical",
                "Open and select a fully loaded analysis dataset first.",
            )
            return None
        if (
            population is None
            or not population.cache_complete
            or population.reload_in_progress
        ):
            QMessageBox.warning(
                self._parent_widget(),
                "Efficacy Categorical",
                "Select a fully loaded Population Dataset.",
            )
            return None
        try:
            control_value = self._typed_value(
                selection.control_value_text,
                tab.handle.metadata,
                selection.treatment_variable,
                "Control",
            )
            treatment_value = self._typed_value(
                selection.treatment_value_text,
                tab.handle.metadata,
                selection.treatment_variable,
                "Treatment",
            )
            blocks = []
            for selected in selection.blocks:
                strata_references = tuple(
                    self._typed_value(
                        value, tab.handle.metadata, variable, "Stratum reference"
                    )
                    for variable, value in zip(
                        selected.strata_variables,
                        (
                            value.strip()
                            for value in selected.strata_reference_values_text.split(
                                "|"
                            )
                        ),
                    )
                    if value
                )
                interaction_reference = None
                if selected.include_interaction:
                    interaction_reference = self._typed_value(
                        selected.interaction_reference_value_text,
                        tab.handle.metadata,
                        selected.interaction_variable,
                        "Interaction reference",
                    )
                blocks.append(
                    EfficacyCategoricalBlock(
                        block_id=selected.block_id,
                        label=selected.label,
                        outcome_variable=selected.outcome_variable,
                        event_values=self._typed_list(
                            selected.event_values_text,
                            tab.handle.metadata,
                            selected.outcome_variable,
                            "Event Level",
                        ),
                        context_variables=selected.context_variables,
                        level_order=self._typed_list(
                            selected.level_order_text,
                            tab.handle.metadata,
                            selected.outcome_variable,
                            "Level Order",
                        ),
                        strata_variables=selected.strata_variables,
                        strata_reference_values=strata_references,
                        interaction_variable=selected.interaction_variable,
                        interaction_reference_value=interaction_reference,
                        include_unstratified=selected.include_unstratified,
                        include_stratified=selected.include_stratified,
                        include_interaction=selected.include_interaction,
                        show_ci80=selected.show_ci80,
                        show_ci95=selected.show_ci95,
                    )
                )
            config = EfficacyCategoricalConfig(
                subject_variable=selection.subject_variable,
                treatment_variable=selection.treatment_variable,
                control_value=control_value,
                treatment_value=treatment_value,
                control_label=selection.control_label,
                treatment_label=selection.treatment_label,
                blocks=tuple(blocks),
                compiled_filter=FilterEngine(tab.handle.metadata.variables).compile(
                    selection.filter_text
                ),
                filter_text=selection.filter_text,
                population_subject_variable=selection.population_subject_variable,
                population_treatment_variable=selection.population_treatment_variable,
                population_filter=FilterEngine(
                    population.handle.metadata.variables
                ).compile(selection.population_filter_text),
                population_filter_text=selection.population_filter_text,
                test_method=selection.test_method,
                percent_decimals=selection.percent_decimals,
                effect_decimals=selection.effect_decimals,
                p_value_decimals=selection.p_value_decimals,
            )
            config.validate(tab.handle.metadata, population.handle.metadata)
        except (TypeError, ValueError) as error:
            QMessageBox.warning(
                self._parent_widget(), "Efficacy Categorical", str(error)
            )
            return None
        return tab, population, config

    def run(self, selection: EfficacyCategoricalBuilderSelection) -> None:
        context = self._context(selection)
        if context is None:
            return
        tab, population, config = context
        builder = self._panel.efficacy_categorical_builder
        self._input_tabs = {tab, population}
        builder.set_busy(True, "Calculating Efficacy Categorical table…")

        def completed(handle: DatasetHandle) -> None:
            self._input_tabs.clear()
            builder.set_busy(
                False, f"Created {handle.metadata.row_count:,} result rows."
            )
            result_tab = self._host.create_analysis_result_tab(handle)
            self._host.retain_analysis_directory(tab.handle.temporary_path.parent)
            self._host.retain_analysis_directory(
                population.handle.temporary_path.parent
            )
            self._results[result_tab] = EfficacyCategoricalResultContext(
                tab.handle, population.handle, config
            )
            self._host.show_analysis_result_tab(
                result_tab, "Efficacy Categorical Result"
            )

        def failed(message: str, details: str) -> None:
            self._input_tabs.clear()
            builder.set_busy(False, "Efficacy Categorical failed.")
            self._host.show_analysis_error(
                "Efficacy Categorical Failed", message, details
            )

        self._host.submit_analysis_task(
            builder,
            lambda worker: self._engine.run(
                tab.handle, population.handle, config, worker.report
            ),
            completed,
            failed,
        )

    def generate_sas_code(self, selection: EfficacyCategoricalBuilderSelection) -> None:
        context = self._context(selection)
        if context is None:
            return
        tab, population, config = context
        if tab.handle.kind != "sas" or population.handle.kind != "sas":
            QMessageBox.warning(
                self._parent_widget(),
                "Efficacy Categorical",
                "SAS Code Generator supports SAS7BDAT sources only.",
            )
            return
        builder = self._panel.efficacy_categorical_builder
        builder.set_busy(True, "Generating Efficacy Categorical SAS code…")

        def completed(code: str) -> None:
            builder.set_busy(False, "SAS code generated.")
            SasCodeDialog(
                code,
                f"analysis.{tab.handle.metadata.name.casefold()}",
                f"{tab.handle.metadata.name.casefold()}_efficacy_categorical.sas",
                self._parent_widget(),
            ).exec()

        self._host.submit_analysis_task(
            builder,
            lambda _worker: self._sas_generator.generate(
                build_efficacy_categorical_configuration(
                    tab.handle, population.handle, config
                )
            ),
            completed,
            lambda message, details: self._host.show_analysis_error(
                "Efficacy Categorical SAS Code Generator Failed", message, details
            ),
        )

    def drilldown(
        self, tab: DatasetTab, view_row: int, column_name: str, display: str
    ) -> None:
        context = self._results.get(tab)
        source_row = tab.model.source_row_id(view_row)
        if context is None or source_row is None or not display:
            return
        cell = lookup_cell(tab.handle, source_row, column_name)
        if cell is None:
            return
        dialog, records, subjects, denominator = self._drilldown_dialog()
        dialog.setWindowTitle("Efficacy Categorical Drill-down")
        denominator.hide()
        dialog.exec()
        selected = dialog.selected_button
        if selected not in {records, subjects}:
            return
        where_sql, parameters = build_cell_filter(context.source, context.config, cell)
        title = self._host.unique_analysis_tab_title(
            "Query: Distinct Subjects"
            if selected is subjects
            else "Query: Contributing Records"
        )

        def completed(handle: DatasetHandle) -> None:
            if not self._host.is_open_dataset_tab(tab):
                self._host.discard_analysis_result(handle)
                return
            self._host.show_analysis_result_tab(
                self._host.create_analysis_result_tab(handle), title
            )

        self._host.submit_analysis_task(
            tab,
            lambda _worker: self._query_builder.run(
                context.source,
                where_sql,
                parameters,
                title,
                subject_id_variable=context.config.subject_variable
                if selected is subjects
                else None,
            ),
            completed,
            lambda message, details: self._host.show_analysis_error(
                "Efficacy Categorical Drill-down Failed", message, details
            ),
        )

    def drilldown_header(self, tab: DatasetTab, column_name: str) -> None:
        context = self._results.get(tab)
        if context is None:
            return
        treatment_role = lookup_header(tab.handle, column_name)
        if treatment_role is None:
            return
        try:
            where_sql, parameters = build_header_filter(
                context.population, context.config, treatment_role
            )
        except (KeyError, TypeError, ValueError) as error:
            QMessageBox.warning(
                self._parent_widget(),
                "Efficacy Categorical Population Drill-down",
                str(error),
            )
            return
        title = self._host.unique_analysis_tab_title("Query: Population Header N")

        def completed(handle: DatasetHandle) -> None:
            if not self._host.is_open_dataset_tab(tab):
                self._host.discard_analysis_result(handle)
                return
            self._host.show_analysis_result_tab(
                self._host.create_analysis_result_tab(handle), title
            )

        self._host.submit_analysis_task(
            tab,
            lambda _worker: self._query_builder.run(
                context.population,
                where_sql,
                parameters,
                title,
                subject_id_variable=None,
            ),
            completed,
            lambda message, details: self._host.show_analysis_error(
                "Efficacy Categorical Population Drill-down Failed",
                message,
                details,
            ),
        )


__all__ = ["EfficacyCategoricalController", "EfficacyCategoricalResultContext"]
