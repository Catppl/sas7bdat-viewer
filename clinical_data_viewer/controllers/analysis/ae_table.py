from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PySide6.QtWidgets import QMessageBox

from ...ae_table import (
    AeTableConfig,
    AeTableDenominator,
    AeTableEngine,
    AeTableLongResultBuilder,
    AeWorstGradeConfig,
    AeWorstGradeEngine,
    AeWorstGradeLongResultBuilder,
    WorstGradeLevel,
    WorstGradeThreshold,
    build_ae_table_configuration,
    build_ae_worst_grade_configuration,
)
from ...ae_table.drilldown import build_cell_filter as build_ae_cell_filter
from ...ae_table.drilldown import build_cell_where_text as build_ae_cell_where_text
from ...ae_table.drilldown import lookup_cell as lookup_ae_cell
from ...ae_table.worst_grade_drilldown import (
    AeWorstGradeQueryBuilder,
)
from ...ae_table.worst_grade_drilldown import (
    build_source_filter as build_ae_worst_grade_filter,
)
from ...ae_table.worst_grade_drilldown import (
    contributing_subjects as ae_worst_grade_subjects,
)
from ...ae_table.worst_grade_drilldown import (
    lookup_cell as lookup_ae_worst_grade_cell,
)
from ...categorical.drilldown import CategoricalQueryBuilder
from ...codegen.sas import SasAeTableGenerator, SasAeWorstGradeGenerator
from ...dataset_utils import is_analysis_dataset
from ...domain import DatasetHandle
from ...filter_engine import FilterEngine
from ...ui.ae_table_builder import AeTableBuilderSelection
from ...ui.dataset_tab import DatasetTab
from ...ui.sas_code_dialog import SasCodeDialog
from ...workers import Worker
from ._base import AnalysisModuleController


@dataclass(frozen=True, slots=True)
class AeTableResultContext:
    source: DatasetHandle
    population: DatasetHandle | None
    config: AeTableConfig | AeWorstGradeConfig


class AeTableController(AnalysisModuleController):
    name = "ae_table"

    @staticmethod
    def _compile_filter(filter_engine: FilterEngine, text: str, label: str):
        """Compile an AE filter while identifying the Builder field on failure."""
        try:
            return filter_engine.compile(text)
        except ValueError as error:
            raise ValueError(f"{label} has an error: {error}") from error

    def __init__(self, owner: Any, temp_manager, settings) -> None:
        super().__init__(owner)
        self._host = owner._host
        self._panel = owner._panel
        self._settings = settings
        self._ae_table_engine = AeTableEngine(temp_manager)
        self._ae_table_long_result_builder = AeTableLongResultBuilder(temp_manager)
        self._ae_worst_grade_engine = AeWorstGradeEngine(temp_manager)
        self._ae_worst_grade_long_result_builder = AeWorstGradeLongResultBuilder(
            temp_manager
        )
        self._ae_table_query_builder = CategoricalQueryBuilder(temp_manager)
        self._ae_worst_grade_query_builder = AeWorstGradeQueryBuilder(temp_manager)
        self._sas_ae_table_generator = SasAeTableGenerator()
        self._sas_ae_worst_grade_generator = SasAeWorstGradeGenerator()
        self._ae_table_source: DatasetTab | None = None
        self._ae_table_input_tabs: set[DatasetTab] = set()
        self._ae_table_results: dict[DatasetTab, AeTableResultContext] = {}

    def is_input_tab(self, tab: object) -> bool:
        """Return whether a dataset is retained by an active AE Table task."""
        return tab in self._ae_table_input_tabs

    def take_result_release_paths(self, tab: object) -> tuple[Path, ...] | None:
        """Detach an AE Table result and return retained source directories."""
        context = self._ae_table_results.pop(tab, None)
        if context is None:
            return None
        paths = {context.source.temporary_path.parent}
        if context.population is not None:
            paths.add(context.population.temporary_path.parent)
        return tuple(paths)

    @property
    def ae_table_source(self) -> DatasetTab | None:
        """Return AE Table Builder's fixed source while its tab remains open."""
        if self._ae_table_source is None:
            return None
        if not self._host.is_open_dataset_tab(self._ae_table_source):
            return None
        return self._ae_table_source

    def refresh_ae_table_adsl_sources(self, datasets=None) -> None:
        self._panel.ae_table_builder.set_adsl_sources(
            list(datasets)
            if datasets is not None
            else self._host.available_sas_dataset_tabs()
        )

    def refresh_ae_table_sources(self, datasets=None) -> None:
        available = (
            list(datasets)
            if datasets is not None
            else getattr(
                self._host,
                "available_analysis_dataset_tabs",
                self._host.available_sas_dataset_tabs,
            )()
        )
        selected = self.ae_table_source
        if self._ae_table_source is not None and selected is None:
            self._ae_table_source = None
            self._set_ae_table_dataset(None)
        elif selected is not None:
            self._set_ae_table_dataset(selected)
        self._panel.ae_table_builder.set_source_datasets(available, selected)

    def select_ae_table_source(self, tab) -> None:
        if not isinstance(tab, DatasetTab):
            self._ae_table_source = None
            self._set_ae_table_dataset(None)
            return
        if not is_analysis_dataset(tab.handle) or not tab.cache_complete:
            return
        self._ae_table_source = tab
        self._set_ae_table_dataset(tab)

    def select_ae_table_adsl(self, tab: DatasetTab) -> None:
        self._panel.ae_table_builder.select_adsl(tab)

    def show_ae_table_builder(self, layout: str = "soc_pt") -> None:
        """Open AE Table Builder and let the user choose its source."""
        self.refresh_ae_table_sources()
        self.refresh_ae_table_adsl_sources()
        self._panel.ae_table_builder.set_layout_mode(layout)
        self._panel.show_ae_table_tab()

    def show_ae_worst_grade_builder(self) -> None:
        self.show_ae_table_builder("soc_pt_worst_grade")

    def clear_ae_table_source(self) -> None:
        """Release AE Table Builder's fixed source only after Clear."""
        self._ae_table_source = None
        self._set_ae_table_dataset(None)
        self.refresh_ae_table_sources()

    def _set_ae_table_dataset(self, tab: DatasetTab | None) -> None:
        builder = self._panel.ae_table_builder
        if tab is None:
            builder.set_dataset(None, "", "", "sas")
            return
        builder.set_dataset(
            tab.handle.metadata,
            str(tab.handle.source_path),
            tab.current_where_text(),
            tab.handle.kind,
        )

    def _ae_table_context(
        self, selection: AeTableBuilderSelection
    ) -> tuple[
        DatasetTab,
        DatasetTab | None,
        AeTableConfig | AeWorstGradeConfig,
    ] | None:
        tab = self.ae_table_source
        if tab is None or not is_analysis_dataset(tab.handle) or not tab.cache_complete:
            QMessageBox.warning(
                self._parent_widget(),
                "AE Table",
                "The Builder source is unavailable. Open a fully loaded source dataset, then open the Builder again.",
            )
            return None
        population_tab = selection.population_tab
        if selection.denominator_type == "population" and (
            not isinstance(population_tab, DatasetTab)
            or not population_tab.cache_complete
        ):
            QMessageBox.warning(
                self._parent_widget(),
                "AE Table",
                "Open or browse a fully loaded ADSL dataset for Population N.",
            )
            return None
        try:
            dataset_filter = self._compile_filter(
                FilterEngine(tab.handle.metadata.variables),
                selection.dataset_filter_text,
                "Dataset Filter",
            )
            population_filter = (
                self._compile_filter(
                    FilterEngine(population_tab.handle.metadata.variables),
                    selection.population_filter_text,
                    "Population WHERE",
                )
                if isinstance(population_tab, DatasetTab)
                else self._compile_filter(
                    FilterEngine(tab.handle.metadata.variables), "", "Population WHERE"
                )
            )
            config = AeTableConfig(
                selection.soc_variable,
                selection.pt_variable,
                selection.treatment_variable,
                "USUBJID",
                dataset_filter,
                selection.dataset_filter_text,
                AeTableDenominator(
                    selection.denominator_type,
                    population_filter,
                    selection.population_filter_text,
                    selection.population_treatment_variable,
                ),
                selection.include_any_ae,
                selection.any_ae_label,
                selection.include_total,
                selection.percent_digits,
                soc_missing_policy=selection.soc_missing_policy,
                pt_missing_policy=selection.pt_missing_policy,
            )
            if selection.layout == "soc_pt_worst_grade":
                fields = {
                    variable.name.casefold(): variable
                    for variable in tab.handle.metadata.variables
                }

                def typed_value(variable_name: str, text: str):
                    variable = fields.get(variable_name.casefold())
                    if variable is None:
                        raise ValueError(
                            f'Variable "{variable_name}" does not exist in the source dataset.'
                        )
                    if variable.kind == "character":
                        return text
                    try:
                        number = float(text)
                    except ValueError as error:
                        raise ValueError(
                            f'{variable.name} requires a numeric configured value, not "{text}".'
                        ) from error
                    return int(number) if number.is_integer() else number

                grade_levels = []
                for order, line in enumerate(
                    selection.grade_levels_text.splitlines(), 1
                ):
                    if not line.strip():
                        continue
                    if "=" not in line:
                        raise ValueError(
                            "Each Grade level must use raw value=display label."
                        )
                    raw, label = line.split("=", 1)
                    grade_levels.append(
                        WorstGradeLevel(
                            typed_value(selection.grade_variable, raw.strip()),
                            label.strip(),
                            len(grade_levels) + 1,
                            order,
                        )
                    )
                thresholds = []
                for order, line in enumerate(
                    selection.thresholds_text.splitlines(), 1
                ):
                    if not line.strip():
                        continue
                    if "=" not in line:
                        raise ValueError(
                            "Each threshold row must use Grade rank=display label."
                        )
                    rank, label = line.split("=", 1)
                    try:
                        rank_value = int(rank.strip())
                    except ValueError as error:
                        raise ValueError(
                            f'Threshold rank "{rank.strip()}" must be an integer.'
                        ) from error
                    thresholds.append(
                        WorstGradeThreshold(
                            rank_value,
                            label.strip(),
                            len(grade_levels) + 1 + order,
                        )
                    )
                config = AeWorstGradeConfig(
                    base=config,
                    grade_variable=selection.grade_variable,
                    fatal_variable=selection.fatal_variable,
                    fatal_value=typed_value(
                        selection.fatal_variable, selection.fatal_value_text
                    ),
                    grade_levels=tuple(grade_levels),
                    thresholds=tuple(thresholds),
                    fatal_label=selection.fatal_label,
                    missing_label=selection.grade_missing_label,
                )
            config.validate(
                tab.handle.metadata,
                population_tab.handle.metadata
                if isinstance(population_tab, DatasetTab)
                else None,
            )
        except ValueError as error:
            QMessageBox.warning(self._parent_widget(), "AE Table", str(error))
            return None
        return (
            tab,
            population_tab if isinstance(population_tab, DatasetTab) else None,
            config,
        )

    def run_ae_table(self, selection: AeTableBuilderSelection) -> None:
        context = self._ae_table_context(selection)
        if context is None:
            return
        source_tab, population_tab, config = context
        source_handle = source_tab.handle
        population_handle = population_tab.handle if population_tab else None
        builder = self._panel.ae_table_builder
        self._ae_table_input_tabs = {source_tab}
        if population_tab:
            self._ae_table_input_tabs.add(population_tab)
        worst_grade = isinstance(config, AeWorstGradeConfig)
        builder.set_busy(
            True,
            "Calculating AE Worst Grade Table in the background…"
            if worst_grade
            else "Calculating AE Table in the background…",
        )

        def completed(handle: DatasetHandle) -> None:
            self._ae_table_input_tabs.clear()
            builder.set_busy(
                False, f"Created {handle.metadata.row_count:,} result rows."
            )
            result_tab = self._host.create_analysis_result_tab(handle)
            for directory in {
                source_handle.temporary_path.parent,
                *(
                    [population_handle.temporary_path.parent]
                    if population_handle
                    else []
                ),
            }:
                self._host.retain_analysis_directory(directory)
            self._ae_table_results[result_tab] = AeTableResultContext(
                source_handle, population_handle, config
            )
            self._host.show_analysis_result_tab(
                result_tab,
                "AE Worst Grade Table Result" if worst_grade else "AE Table Result",
            )

        def failed(message: str, details: str) -> None:
            self._ae_table_input_tabs.clear()
            builder.set_busy(False, "AE Table failed.")
            self._host.show_analysis_error("AE Table Failed", message, details)

        self._host.submit_analysis_task(
            builder,
            lambda worker: (
                self._ae_worst_grade_engine.run(
                    source_handle, config, population_handle, worker.report
                )
                if isinstance(config, AeWorstGradeConfig)
                else self._ae_table_engine.run(
                    source_handle, config, population_handle, worker.report
                )
            ),
            completed,
            failed,
        )

    def generate_ae_table_sas_code(self, selection: AeTableBuilderSelection) -> None:
        """Generate AE SAS from the current Builder snapshot without running a table."""
        context = self._ae_table_context(selection)
        if context is None:
            return
        source_tab, population_tab, config = context
        if source_tab.handle.kind != "sas":
            return
        source_handle = source_tab.handle
        population_handle = population_tab.handle if population_tab else None
        builder = self._panel.ae_table_builder
        self._ae_table_input_tabs = {source_tab}
        if population_tab is not None:
            self._ae_table_input_tabs.add(population_tab)
        builder.set_busy(True, "Generating AE SAS code…")

        def completed(code: str) -> None:
            self._ae_table_input_tabs.clear()
            builder.set_busy(False, "SAS code generated.")
            safe_name = self._safe_source_name(source_handle)
            SasCodeDialog(
                code,
                str(source_handle.source_path),
                (
                    f"{safe_name}_ae_soc_pt_worst_grade.sas"
                    if isinstance(config, AeWorstGradeConfig)
                    else f"{safe_name}_ae_soc_pt.sas"
                ),
                self._parent_widget(),
            ).exec()

        def failed(message: str, details: str) -> None:
            self._ae_table_input_tabs.clear()
            builder.set_busy(False, "SAS Code Generator failed.")
            self._host.show_analysis_error(
                "AE SAS Code Generator Failed", message, details
            )

        def generate(_worker: Worker) -> str:
            if isinstance(config, AeWorstGradeConfig):
                configuration = build_ae_worst_grade_configuration(
                    source_handle, config, population_handle, ()
                )
                return self._sas_ae_worst_grade_generator.generate(configuration)
            configuration = build_ae_table_configuration(
                source_handle, config, population_handle, ()
            )
            return self._sas_ae_table_generator.generate(configuration)

        self._host.submit_analysis_task(builder, generate, completed, failed)

    def drilldown_ae_table(
        self, tab: DatasetTab, view_row: int, column_name: str, display: str
    ) -> None:
        """Open source records or subjects represented by an AE Table cell."""
        context = self._ae_table_results.get(tab)
        source_row = tab.model.source_row_id(view_row)
        if context is None or source_row is None or not display:
            return
        worst_grade = isinstance(context.config, AeWorstGradeConfig)
        cell = (
            lookup_ae_worst_grade_cell(tab.handle, source_row, column_name)
            if worst_grade
            else lookup_ae_cell(tab.handle, source_row, column_name)
        )
        if cell is None:
            return
        dialog, records, subjects, denominator = self._drilldown_dialog()
        dialog.setWindowTitle("AE Table Drill-down")
        dialog.exec()
        selected = dialog.selected_button
        if selected not in {records, subjects, denominator}:
            return
        is_denominator = selected is denominator
        denominator_config = (
            context.config.base.denominator
            if worst_grade
            else context.config.denominator
        )
        target = (
            context.population
            if is_denominator and denominator_config.type == "population"
            else context.source
        )
        if target is None:
            return
        try:
            if worst_grade:
                where_sql, parameters = build_ae_worst_grade_filter(
                    target.metadata,
                    context.config,
                    cell,
                    denominator=is_denominator,
                )
                eligible_subjects = (
                    None
                    if is_denominator or cell.rule_type is None
                    else ae_worst_grade_subjects(tab.handle, cell)
                )
            else:
                where_sql, parameters = build_ae_cell_filter(
                    target.metadata,
                    context.config,
                    cell,
                    denominator=is_denominator,
                )
                eligible_subjects = None
            where_text = build_ae_cell_where_text(
                target.metadata,
                context.config.base if worst_grade else context.config,
                cell,
                denominator=is_denominator,
            )
        except (KeyError, TypeError, ValueError, StopIteration) as error:
            QMessageBox.warning(
                self._parent_widget(), "AE Table Drill-down", str(error)
            )
            return
        mode = (
            "Denominator Subjects"
            if is_denominator
            else "Numerator Subjects"
            if selected is subjects
            else "Numerator Records"
        )
        title = self._host.unique_analysis_tab_title(f"Query: {mode}")

        self._host.submit_analysis_task(
            tab,
            lambda _worker: (
                self._ae_worst_grade_query_builder.run(
                    target,
                    where_sql,
                    parameters,
                    title,
                    eligible_subjects=eligible_subjects,
                    subject_id_variable=(
                        context.config.base.subject_id_variable
                        if selected is subjects or is_denominator
                        else None
                    ),
                )
                if worst_grade
                else self._ae_table_query_builder.run(
                    target,
                    where_sql,
                    parameters,
                    title,
                    subject_id_variable=(
                        context.config.subject_id_variable
                        if selected is subjects or is_denominator
                        else None
                    ),
                )
            ),
            lambda handle: self._show_ae_drilldown_result(handle, title, where_text),
            lambda message, details: self._host.show_analysis_error(
                "AE Table Drill-down Failed", message, details
            ),
        )

    def _show_ae_drilldown_result(
        self, handle: DatasetHandle, title: str, where_text: str
    ) -> None:
        query_tab = self._host.create_analysis_result_tab(handle)
        query_tab.set_where_display(where_text)
        self._host.show_analysis_result_tab(query_tab, title)

    def open_ae_table_long_result(self) -> None:
        tab = self._host.current_dataset_tab()
        context = self._ae_table_results.get(tab) if tab is not None else None
        if tab is None or tab.handle.kind != "ae_table" or context is None:
            return
        title = self._host.unique_analysis_tab_title(
            "AE Worst Grade Long Result"
            if isinstance(context.config, AeWorstGradeConfig)
            else "AE Table Long Result"
        )

        def completed(handle: DatasetHandle) -> None:
            if not self._host.is_open_dataset_tab(tab):
                self._host.discard_analysis_result(handle)
                return
            long_tab = self._host.create_analysis_result_tab(handle)
            self._host.show_analysis_result_tab(long_tab, title)

        self._host.submit_analysis_task(
            tab,
            lambda _worker: (
                self._ae_worst_grade_long_result_builder.run(
                    tab.handle, context.source
                )
                if isinstance(context.config, AeWorstGradeConfig)
                else self._ae_table_long_result_builder.run(
                    tab.handle, context.source
                )
            ),
            completed,
            lambda message, details: self._host.show_analysis_error(
                "AE Table Long Result Failed", message, details
            ),
        )
