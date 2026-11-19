from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PySide6.QtWidgets import QMessageBox

from ...codegen.sas import SasEfficacyContinuousGenerator
from ...dataset_utils import is_analysis_dataset
from ...domain import DatasetHandle
from ...efficacy_continuous import (
    EfficacyContinuousConfig,
    EfficacyContinuousEngine,
    build_efficacy_continuous_configuration,
)
from ...efficacy_continuous.drilldown import (
    CategoricalQueryBuilder,
    build_cell_filter,
    lookup_cell,
)
from ...filter_engine import FilterEngine
from ...shell_assets import load_efficacy_continuous_shell_preview
from ...ui.dataset_tab import DatasetTab
from ...ui.efficacy_continuous_builder import EfficacyContinuousBuilderSelection
from ...ui.sas_code_dialog import SasCodeDialog
from ...ui.shell_preview_dialog import ShellPreviewDialog
from ._base import AnalysisModuleController


@dataclass(frozen=True, slots=True)
class EfficacyContinuousResultContext:
    source: DatasetHandle
    config: EfficacyContinuousConfig
    population: DatasetHandle | None = None


class EfficacyContinuousController(AnalysisModuleController):
    name = "efficacy_continuous"

    def __init__(self, owner: Any, temp_manager, settings) -> None:
        super().__init__(owner)
        self._host = owner._host
        self._panel = owner._panel
        self._engine = EfficacyContinuousEngine(temp_manager)
        self._sas_generator = SasEfficacyContinuousGenerator()
        self._query_builder = CategoricalQueryBuilder(temp_manager)
        self._source: DatasetTab | None = None
        self._population: DatasetTab | None = None
        self._input_tabs: set[DatasetTab] = set()
        self._results: dict[DatasetTab, EfficacyContinuousResultContext] = {}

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
        paths = [context.source.temporary_path.parent]
        if context.population is not None:
            paths.append(context.population.temporary_path.parent)
        return tuple(dict.fromkeys(paths))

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
        self._panel.efficacy_continuous_builder.set_source_datasets(available, source)
        self._panel.efficacy_continuous_builder.set_population_datasets(
            available, population
        )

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
        if tab is None:
            self._population = None
            self._set_population(None)
            return
        if (
            not isinstance(tab, DatasetTab)
            or not is_analysis_dataset(tab.handle)
            or not tab.cache_complete
        ):
            return
        self._population = tab
        self._set_population(tab)

    def _set_source(self, tab: DatasetTab | None) -> None:
        builder = self._panel.efficacy_continuous_builder
        if tab is None:
            builder.set_source_unavailable()
            return
        builder.set_dataset(
            tab.handle.metadata,
            str(tab.handle.source_path),
            tab.current_where_text(),
        )

    def _set_population(self, tab: DatasetTab | None) -> None:
        builder = self._panel.efficacy_continuous_builder
        if tab is None:
            builder.set_population_dataset(None)
            return
        builder.set_population_dataset(
            tab.handle.metadata,
            str(tab.handle.source_path),
            tab.current_where_text(),
        )

    def show_builder(self) -> None:
        self.refresh_sources()
        self._panel.show_efficacy_continuous_tab()

    def show_shell_preview(self) -> None:
        dialog = ShellPreviewDialog(
            self._parent_widget(), load_efficacy_continuous_shell_preview()
        )
        dialog.setWindowTitle("Efficacy Continuous Shell Preview")
        dialog.exec()

    def clear_source(self) -> None:
        self._source = None
        self._population = None
        self._set_source(None)
        self._set_population(None)
        self.refresh_sources()

    def source_reload_started(self, tab: DatasetTab) -> None:
        if tab in {self._source, self._population}:
            self._panel.efficacy_continuous_builder.set_busy(
                True, "Source is reloading. Efficacy Continuous is unavailable."
            )

    def source_reload_completed(self, tab: DatasetTab) -> None:
        if self._source is tab:
            self._set_source(tab)
        if self._population is tab:
            self._set_population(tab)
        if tab in {self._source, self._population}:
            self._panel.efficacy_continuous_builder.set_busy(False, "Source reloaded.")

    def source_reload_failed(self, tab: DatasetTab) -> None:
        if tab in {self._source, self._population}:
            self._panel.efficacy_continuous_builder.set_busy(
                False, "Source reload failed; Builder configuration was retained."
            )

    @staticmethod
    def _typed_value(text: str, metadata, variable_name: str, label: str) -> object:
        variable = next(
            (
                value
                for value in metadata.variables
                if value.name.casefold() == variable_name.casefold()
            ),
            None,
        )
        if variable is None:
            raise ValueError(f'{label} variable "{variable_name}" does not exist.')
        if variable.kind == "numeric":
            try:
                return float(text)
            except ValueError as error:
                raise ValueError(f"{label} raw value must be numeric.") from error
        if not text:
            raise ValueError(f"{label} raw value cannot be empty.")
        return text

    def _context(self, selection: EfficacyContinuousBuilderSelection):
        tab = self.source
        if tab is None or not tab.cache_complete or tab.reload_in_progress:
            QMessageBox.warning(
                self._parent_widget(),
                "Efficacy Continuous",
                "Open and select a fully loaded analysis dataset first.",
            )
            return None
        population = self.population
        population_handle = population.handle if population else tab.handle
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
            compiled = FilterEngine(tab.handle.metadata.variables).compile(
                selection.filter_text
            )
            population_filter = FilterEngine(
                population_handle.metadata.variables
            ).compile(selection.population_filter_text)
            config = EfficacyContinuousConfig(
                subject_variable=selection.subject_variable,
                outcome_variable=selection.outcome_variable,
                treatment_variable=selection.treatment_variable,
                control_value=control_value,
                treatment_value=treatment_value,
                control_label=selection.control_label,
                treatment_label=selection.treatment_label,
                context_variables=selection.context_variables,
                compiled_filter=compiled,
                filter_text=selection.filter_text,
                method=selection.method,
                item_label=selection.item_label,
                unit=selection.unit,
                value_decimals=selection.value_decimals,
                p_value_decimals=selection.p_value_decimals,
                population_subject_variable=(
                    selection.population_subject_variable or selection.subject_variable
                ),
                population_treatment_variable=(
                    selection.population_treatment_variable
                    or selection.treatment_variable
                ),
                population_filter=population_filter,
                population_filter_text=selection.population_filter_text,
                include_summary=selection.include_summary,
                summary_statistics=selection.summary_statistics,
                include_analysis=selection.include_analysis,
                analysis_statistics=selection.analysis_statistics,
            )
            config.validate(tab.handle.metadata, population_handle.metadata)
        except (TypeError, ValueError) as error:
            QMessageBox.warning(
                self._parent_widget(), "Efficacy Continuous", str(error)
            )
            return None
        return tab, population, config

    def run(self, selection: EfficacyContinuousBuilderSelection) -> None:
        context = self._context(selection)
        if context is None:
            return
        tab, population, config = context
        source = tab.handle
        builder = self._panel.efficacy_continuous_builder
        self._input_tabs = {tab} | ({population} if population else set())
        builder.set_busy(True, "Calculating Efficacy Continuous table…")

        def completed(handle: DatasetHandle) -> None:
            self._input_tabs.clear()
            builder.set_busy(
                False, f"Created {handle.metadata.row_count:,} result rows."
            )
            result_tab = self._host.create_analysis_result_tab(handle)
            self._host.retain_analysis_directory(source.temporary_path.parent)
            if population is not None:
                self._host.retain_analysis_directory(
                    population.handle.temporary_path.parent
                )
            self._results[result_tab] = EfficacyContinuousResultContext(
                source, config, population.handle if population else None
            )
            self._host.show_analysis_result_tab(
                result_tab, "Efficacy Continuous Result"
            )

        def failed(message: str, details: str) -> None:
            self._input_tabs.clear()
            builder.set_busy(False, "Efficacy Continuous failed.")
            self._host.show_analysis_error(
                "Efficacy Continuous Failed", message, details
            )

        self._host.submit_analysis_task(
            builder,
            lambda worker: self._engine.run(
                source,
                config,
                worker.report,
                population.handle if population else None,
            ),
            completed,
            failed,
        )

    def generate_sas_code(self, selection: EfficacyContinuousBuilderSelection) -> None:
        context = self._context(selection)
        if context is None:
            return
        tab, population, config = context
        if tab.handle.kind != "sas" or (
            population is not None and population.handle.kind != "sas"
        ):
            QMessageBox.warning(
                self._parent_widget(),
                "Efficacy Continuous",
                "SAS Code Generator supports SAS7BDAT sources only.",
            )
            return
        builder = self._panel.efficacy_continuous_builder
        source = tab.handle
        self._input_tabs = {tab} | ({population} if population else set())
        builder.set_busy(True, "Generating Efficacy Continuous SAS code…")

        def completed(code: str) -> None:
            self._input_tabs.clear()
            builder.set_busy(False, "SAS code generated.")
            SasCodeDialog(
                code,
                f"analysis.{source.metadata.name.casefold()}",
                f"{source.metadata.name.casefold()}_efficacy_continuous.sas",
                self._parent_widget(),
            ).exec()

        def failed(message: str, details: str) -> None:
            self._input_tabs.clear()
            builder.set_busy(False, "SAS Code Generator failed.")
            self._host.show_analysis_error(
                "Efficacy Continuous SAS Code Generator Failed", message, details
            )

        self._host.submit_analysis_task(
            builder,
            lambda _worker: self._sas_generator.generate(
                build_efficacy_continuous_configuration(
                    source,
                    config,
                    population=population.handle if population else None,
                )
            ),
            completed,
            failed,
        )

    def drilldown(
        self,
        tab: DatasetTab,
        view_row: int,
        column_name: str,
        display: str,
    ) -> None:
        context = self._results.get(tab)
        source_row = tab.model.source_row_id(view_row)
        if context is None or source_row is None or not display:
            return
        cell = lookup_cell(tab.handle, source_row, column_name)
        if cell is None:
            return
        dialog, records, subjects, denominator = self._drilldown_dialog()
        dialog.setWindowTitle("Efficacy Continuous Drill-down")
        denominator.hide()
        dialog.layout().itemAt(0).widget().setText(
            "Choose source rows contributing to this result cell."
        )
        dialog.exec()
        selected = dialog.selected_button
        if selected not in {records, subjects}:
            return
        where_sql, parameters = build_cell_filter(
            context.source,
            context.config,
            cell,
            subjects=selected is subjects,
        )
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
                subject_id_variable=(
                    context.config.subject_variable if selected is subjects else None
                ),
            ),
            completed,
            lambda message, details: self._host.show_analysis_error(
                "Efficacy Continuous Drill-down Failed", message, details
            ),
        )


__all__ = ["EfficacyContinuousController", "EfficacyContinuousResultContext"]
