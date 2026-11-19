from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from PySide6.QtCore import QObject
from PySide6.QtWidgets import (
    QDialog,
    QLabel,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..domain import DatasetHandle
from ..settings import AppSettings
from ..temp_manager import TempManager
from ..ui.ae_table_builder import AeTableBuilderSelection
from ..ui.analysis_panel import AnalysisPanel
from ..ui.baseline_characteristics_builder import (
    BaselineCharacteristicsBuilderSelection,
)
from ..ui.categorical_builder import CategoricalBuilderSelection
from ..ui.change_from_baseline_builder import ChangeFromBaselineBuilderSelection
from ..ui.dataset_tab import DatasetTab
from ..ui.efficacy_categorical_builder import EfficacyCategoricalBuilderSelection
from ..ui.efficacy_continuous_builder import EfficacyContinuousBuilderSelection
from ..ui.listing_builder import ListingBuilderSelection
from ..ui.proc_means_builder import ProcMeansBuilderSelection
from ..ui.proc_means_vertical_builder import ProcMeansVerticalBuilderSelection
from ..ui.rule_based_builder import RuleBasedBuilderSelection
from ..ui.shift_table_builder import ShiftTableBuilderSelection
from ..ui.table_shell_gallery import TableShellGalleryDialog
from ..workers import Worker
from .analysis import (
    AeTableController,
    BaselineCharacteristicsController,
    CategoricalController,
    ChangeFromBaselineController,
    EfficacyCategoricalController,
    EfficacyContinuousController,
    ListingController,
    ProcMeansController,
    ProcMeansVerticalController,
    RuleBasedController,
    ShiftTableController,
)
from .analysis.ae_table import AeTableResultContext as _AeTableResultContext
from .analysis.baseline_characteristics import (
    BaselineCharacteristicsResultContext as _BaselineCharacteristicsResultContext,
)
from .analysis.categorical import CategoricalResultContext as _CategoricalResultContext
from .analysis.listing import ListingResultContext as _ListingResultContext
from .analysis.proc_means import ProcMeansResultContext as _ProcMeansResultContext
from .analysis.proc_means_vertical import (
    ProcMeansVerticalResultContext as _ProcMeansVerticalResultContext,
)
from .analysis.rule_based import RuleBasedResultContext as _RuleBasedResultContext

# Backwards-compatible imports for callers that used the pre-migration module.
ListingResultContext = _ListingResultContext
RuleBasedResultContext = _RuleBasedResultContext
AeTableResultContext = _AeTableResultContext
BaselineCharacteristicsResultContext = _BaselineCharacteristicsResultContext
ProcMeansResultContext = _ProcMeansResultContext
ProcMeansVerticalResultContext = _ProcMeansVerticalResultContext
CategoricalResultContext = _CategoricalResultContext


@dataclass(frozen=True, slots=True)
class TabCloseBlocker:
    title: str
    message: str


class AnalysisControllerHost(Protocol):
    """Small MainWindow surface needed by the first controller migration."""

    def current_dataset_tab(self) -> DatasetTab | None: ...

    def is_open_dataset_tab(self, tab: DatasetTab) -> bool: ...

    def available_sas_dataset_tabs(self) -> list[tuple[DatasetTab, str]]: ...

    def available_analysis_dataset_tabs(self) -> list[tuple[DatasetTab, str]]: ...

    def create_analysis_result_tab(self, handle: DatasetHandle) -> DatasetTab: ...

    def show_analysis_result_tab(self, tab: DatasetTab, title: str) -> None: ...

    def submit_analysis_task(
        self,
        owner: QWidget,
        function: Callable[[Worker], object],
        completed: Callable[[object], None],
        failed: Callable[[str, str], None],
    ) -> None: ...

    def retain_analysis_directory(self, path: Path) -> None: ...

    def show_analysis_error(
        self, title: str, message: str, details: str = ""
    ) -> None: ...

    def browse_listing_adsl_dataset(self) -> None: ...

    def browse_rule_based_adsl_dataset(self) -> None: ...

    def browse_ae_table_adsl_dataset(self) -> None: ...

    def browse_categorical_adsl_dataset(self) -> None: ...

    def unique_analysis_tab_title(self, base: str) -> str: ...

    def discard_analysis_result(self, handle: DatasetHandle) -> None: ...

    def set_analysis_task_status(self, text: str) -> None: ...

    def show_proc_means_query_result(
        self,
        handle: DatasetHandle,
        title: str,
        where_text: str,
        analysis_variable: str,
    ) -> None: ...

    # MainWindow owns Analysis Dock visibility and module-specific sizing.
    # Gallery navigation uses these public entries rather than bypassing
    # that layout responsibility through the module controllers.
    def show_proc_means_vertical_builder(self) -> None: ...

    def show_baseline_characteristics_builder(self) -> None: ...

    def show_shift_table_builder(self) -> None: ...

    def show_shift_table_two_way_builder(self) -> None: ...

    def show_change_from_baseline_builder(self) -> None: ...

    def show_efficacy_continuous_builder(self) -> None: ...

    def show_efficacy_categorical_builder(self) -> None: ...

    def show_categorical_builder(self) -> None: ...

    def show_rule_based_builder(self) -> None: ...

    def show_ae_table_builder(self) -> None: ...

    def show_ae_worst_grade_builder(self) -> None: ...


class AnalysisController(QObject):
    """Coordinate Analysis UI workflows.

    Analysis Builder coordination lives here. Domain
    engines, UI widgets, workers, tab construction, and temporary-directory
    deletion keep their existing contracts while MainWindow supplies the small
    host surface above.
    """

    def __init__(
        self,
        host: AnalysisControllerHost,
        analysis_panel: AnalysisPanel,
        temp_manager: TempManager,
        settings: AppSettings,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._host = host
        self._panel = analysis_panel
        self._settings = settings

        # Per-module boundaries.  The facade keeps the established public
        # methods while each workflow is migrated into its own controller.
        self.listing = ListingController(self, temp_manager, settings)
        self.rule_based = RuleBasedController(self, temp_manager, settings)
        self.ae_table = AeTableController(self, temp_manager, settings)
        self.proc_means = ProcMeansController(self, temp_manager, settings)
        self.proc_means_vertical = ProcMeansVerticalController(
            self, temp_manager, settings
        )
        self.baseline_characteristics = BaselineCharacteristicsController(
            self, temp_manager, settings
        )
        self.shift_table = ShiftTableController(self, temp_manager, settings)
        self.categorical = CategoricalController(self, temp_manager, settings)
        self.change_from_baseline = ChangeFromBaselineController(
            self, temp_manager, settings
        )
        self.efficacy_continuous = EfficacyContinuousController(
            self, temp_manager, settings
        )
        self.efficacy_categorical = EfficacyCategoricalController(
            self, temp_manager, settings
        )
        self._table_shell_gallery: TableShellGalleryDialog | None = None

        builder = self._panel.listing_builder
        builder.run_requested.connect(self.listing.run_listing)
        builder.source_selected.connect(self.listing.select_listing_source)
        builder.sas_code_requested.connect(self.listing.generate_listing_sas_code)
        builder.browse_adsl_requested.connect(host.browse_listing_adsl_dataset)
        builder.cleared.connect(self.listing.clear_listing_source)

        rule_builder = self._panel.rule_based_builder
        rule_builder.run_requested.connect(self.rule_based.run_rule_based)
        rule_builder.source_selected.connect(self.rule_based.select_rule_based_source)
        rule_builder.sas_code_requested.connect(
            self.rule_based.generate_rule_based_sas_code
        )
        rule_builder.validation_error.connect(
            lambda message: QMessageBox.warning(
                self._parent_widget(), "Rule-based Table", message
            )
        )
        rule_builder.browse_adsl_requested.connect(host.browse_rule_based_adsl_dataset)
        rule_builder.cleared.connect(self.rule_based.clear_rule_based_source)

        ae_builder = self._panel.ae_table_builder
        ae_builder.run_requested.connect(self.ae_table.run_ae_table)
        ae_builder.source_selected.connect(self.ae_table.select_ae_table_source)
        ae_builder.sas_code_requested.connect(self.ae_table.generate_ae_table_sas_code)
        ae_builder.validation_error.connect(
            lambda message: QMessageBox.warning(
                self._parent_widget(), "AE Table", message
            )
        )
        ae_builder.browse_adsl_requested.connect(host.browse_ae_table_adsl_dataset)
        ae_builder.cleared.connect(self.ae_table.clear_ae_table_source)

        proc_builder = self._panel.builder
        proc_builder.run_requested.connect(self.proc_means.run_proc_means_builder)
        proc_builder.source_selected.connect(self.proc_means.select_proc_means_source)
        proc_builder.sas_code_requested.connect(
            self.proc_means.generate_proc_means_sas_code
        )
        proc_builder.r_code_requested.connect(
            self.proc_means.generate_proc_means_r_code
        )
        proc_builder.validation_error.connect(
            lambda message: QMessageBox.warning(
                self._parent_widget(), "PROC MEANS Builder", message
            )
        )
        proc_builder.cleared.connect(self.proc_means.clear_proc_means_source)

        vertical_builder = self._panel.proc_means_vertical_builder
        vertical_builder.run_requested.connect(self.proc_means_vertical.run)
        vertical_builder.sas_code_requested.connect(
            self.proc_means_vertical.generate_sas_code
        )
        vertical_builder.source_selected.connect(self.proc_means_vertical.select_source)
        vertical_builder.population_selected.connect(
            self.proc_means_vertical.select_population
        )
        vertical_builder.validation_error.connect(
            lambda message: QMessageBox.warning(
                self._parent_widget(), "PROC MEANS Table Builder (Vertical)", message
            )
        )
        vertical_builder.cleared.connect(self.proc_means_vertical.clear_source)

        baseline_builder = self._panel.baseline_characteristics_builder
        baseline_builder.run_requested.connect(self.baseline_characteristics.run)
        baseline_builder.sas_code_requested.connect(
            self.baseline_characteristics.generate_sas_code
        )
        baseline_builder.shell_preview_requested.connect(
            self.baseline_characteristics.show_shell_preview
        )
        baseline_builder.source_selected.connect(
            self.baseline_characteristics.select_source
        )
        baseline_builder.population_selected.connect(
            self.baseline_characteristics.select_population
        )
        baseline_builder.validation_error.connect(
            lambda message: QMessageBox.warning(
                self._parent_widget(), "Baseline Characteristics", message
            )
        )
        baseline_builder.cleared.connect(self.baseline_characteristics.clear_source)

        shift_builder = self._panel.shift_table_builder
        shift_builder.run_requested.connect(self.shift_table.run)
        shift_builder.sas_code_requested.connect(self.shift_table.generate_sas_code)
        shift_builder.shell_preview_requested.connect(
            self.shift_table.show_shell_preview
        )
        shift_builder.source_selected.connect(self.shift_table.select_source)
        shift_builder.population_selected.connect(self.shift_table.select_population)
        shift_builder.levels_requested.connect(self.shift_table.load_levels)
        shift_builder.validation_error.connect(
            lambda message: QMessageBox.warning(
                self._parent_widget(), "Shift Table", message
            )
        )
        shift_builder.cleared.connect(self.shift_table.clear_source)

        categorical_builder = self._panel.categorical_builder
        categorical_builder.run_requested.connect(self.categorical.run_categorical)
        categorical_builder.source_selected.connect(
            self.categorical.select_categorical_source
        )
        categorical_builder.sas_code_requested.connect(
            self.categorical.generate_categorical_sas_code
        )
        categorical_builder.validation_error.connect(
            lambda message: QMessageBox.warning(
                self._parent_widget(), "Categorical Table", message
            )
        )
        categorical_builder.browse_adsl_requested.connect(
            host.browse_categorical_adsl_dataset
        )
        categorical_builder.cleared.connect(self.categorical.clear_categorical_source)

        change_builder = self._panel.change_from_baseline_builder
        change_builder.run_requested.connect(self.change_from_baseline.run)
        change_builder.sas_code_requested.connect(
            self.change_from_baseline.generate_sas_code
        )
        change_builder.shell_preview_requested.connect(
            self.change_from_baseline.show_shell_preview
        )
        change_builder.source_selected.connect(self.change_from_baseline.select_source)
        change_builder.validation_error.connect(
            lambda message: QMessageBox.warning(
                self._parent_widget(), "Change from Baseline", message
            )
        )
        change_builder.cleared.connect(self.change_from_baseline.clear_source)

        efficacy_builder = self._panel.efficacy_continuous_builder
        efficacy_builder.run_requested.connect(self.efficacy_continuous.run)
        efficacy_builder.sas_code_requested.connect(
            self.efficacy_continuous.generate_sas_code
        )
        efficacy_builder.shell_preview_requested.connect(
            self.efficacy_continuous.show_shell_preview
        )
        efficacy_builder.source_selected.connect(self.efficacy_continuous.select_source)
        efficacy_builder.population_selected.connect(
            self.efficacy_continuous.select_population
        )
        efficacy_builder.validation_error.connect(
            lambda message: QMessageBox.warning(
                self._parent_widget(), "Efficacy Continuous", message
            )
        )
        efficacy_builder.cleared.connect(self.efficacy_continuous.clear_source)

        efficacy_categorical_builder = self._panel.efficacy_categorical_builder
        efficacy_categorical_builder.run_requested.connect(
            self.efficacy_categorical.run
        )
        efficacy_categorical_builder.sas_code_requested.connect(
            self.efficacy_categorical.generate_sas_code
        )
        efficacy_categorical_builder.shell_preview_requested.connect(
            self.efficacy_categorical.show_shell_preview
        )
        efficacy_categorical_builder.source_selected.connect(
            self.efficacy_categorical.select_source
        )
        efficacy_categorical_builder.population_selected.connect(
            self.efficacy_categorical.select_population
        )
        efficacy_categorical_builder.validation_error.connect(
            lambda message: QMessageBox.warning(
                self._parent_widget(), "Efficacy Categorical", message
            )
        )
        efficacy_categorical_builder.cleared.connect(
            self.efficacy_categorical.clear_source
        )

    @property
    def listing_source(self) -> DatasetTab | None:
        return self.listing.listing_source

    def refresh_listing_adsl_sources(self, datasets=None) -> None:
        self.listing.refresh_listing_adsl_sources(datasets)

    def refresh_listing_sources(self, datasets=None) -> None:
        self.listing.refresh_listing_sources(datasets)

    def select_listing_adsl(self, tab: DatasetTab) -> None:
        self.listing.select_listing_adsl(tab)

    def show_listing_builder(self) -> None:
        self.listing.show_listing_builder()

    def clear_listing_source(self) -> None:
        self.listing.clear_listing_source()

    def run_listing(self, selection: ListingBuilderSelection) -> None:
        self.listing.run_listing(selection)

    def generate_listing_sas_code(self, selection: ListingBuilderSelection) -> None:
        self.listing.generate_listing_sas_code(selection)

    @property
    def rule_based_source(self) -> DatasetTab | None:
        return self.rule_based.rule_based_source

    def refresh_rule_based_adsl_sources(self, datasets=None) -> None:
        self.rule_based.refresh_rule_based_adsl_sources(datasets)

    def refresh_rule_based_sources(self, datasets=None) -> None:
        self.rule_based.refresh_rule_based_sources(datasets)

    def select_rule_based_adsl(self, tab: DatasetTab) -> None:
        self.rule_based.select_rule_based_adsl(tab)

    def show_rule_based_builder(self) -> None:
        self.rule_based.show_rule_based_builder()

    def clear_rule_based_source(self) -> None:
        self.rule_based.clear_rule_based_source()

    def run_rule_based(self, selection: RuleBasedBuilderSelection) -> None:
        self.rule_based.run_rule_based(selection)

    def generate_rule_based_sas_code(
        self, selection: RuleBasedBuilderSelection
    ) -> None:
        self.rule_based.generate_rule_based_sas_code(selection)

    def drilldown_rule_based(self, tab, view_row, column_name, display) -> None:
        self.rule_based.drilldown_rule_based(tab, view_row, column_name, display)

    def open_rule_based_long_result(self) -> None:
        self.rule_based.open_rule_based_long_result()

    def bound_builder_titles(self, tab: object) -> list[str]:
        titles: list[str] = []
        if self.listing_source is tab:
            titles.append("Listing")
        if self.rule_based_source is tab:
            titles.append("Rule Based")
        if self.ae_table_source is tab:
            titles.append("AE Table")
        if self.proc_means_source is tab:
            titles.append("Proc Means")
        if self.proc_means_vertical.source is tab:
            titles.append("Proc Means Vertical")
        if self.baseline_characteristics.source is tab:
            titles.append("Baseline Characteristics")
        if self.shift_table.source is tab:
            titles.append("Shift Table")
        if self.categorical_source is tab:
            titles.append("Categorical")
        if self.change_from_baseline_source is tab:
            titles.append("Change from Baseline")
        if self.efficacy_continuous.source is tab:
            titles.append("Efficacy Continuous")
        if self.efficacy_categorical.source is tab:
            titles.append("Efficacy Categorical")
        return titles

    def _tab_activity_blocker(self, tab: object, action: str) -> TabCloseBlocker | None:
        if self.listing.is_input_tab(tab):
            return TabCloseBlocker(
                "Listing Running",
                f"This dataset is currently used by a Listing. Wait for the calculation to finish before {action} it.",
            )
        if self.rule_based.is_input_tab(tab):
            return TabCloseBlocker(
                "Rule-based Table Running",
                f"This dataset is currently used by a Rule-based Table. Wait for the calculation to finish before {action} it.",
            )
        if self.ae_table.is_input_tab(tab):
            return TabCloseBlocker(
                "AE Table Running",
                f"This dataset is currently used by an AE Table. Wait for the calculation to finish before {action} it.",
            )
        if self.proc_means.is_input_tab(tab):
            return TabCloseBlocker(
                "PROC MEANS Running",
                f"This dataset is currently being analyzed. Wait for PROC MEANS to finish before {action} it.",
            )
        if self.proc_means_vertical.is_input_tab(tab):
            return TabCloseBlocker(
                "PROC MEANS Vertical Running",
                f"This dataset is currently used by a vertical PROC MEANS table. Wait for the calculation to finish before {action} it.",
            )
        if self.baseline_characteristics.is_input_tab(tab):
            return TabCloseBlocker(
                "Baseline Characteristics Running",
                f"Wait for Baseline Characteristics to finish before {action} this dataset.",
            )
        if self.shift_table.is_input_tab(tab):
            return TabCloseBlocker(
                "Shift Table Running",
                f"Wait for Shift Table to finish before {action} this dataset.",
            )
        if self.categorical.is_input_tab(tab):
            return TabCloseBlocker(
                "Categorical Table Running",
                f"This dataset is currently used by a Categorical Table. Wait for the calculation to finish before {action} it.",
            )
        if self.change_from_baseline.is_input_tab(tab):
            return TabCloseBlocker(
                "Change from Baseline Running",
                f"This dataset is currently used by a Change from Baseline table. Wait for the calculation to finish before {action} it.",
            )
        if self.efficacy_continuous.is_input_tab(tab):
            return TabCloseBlocker(
                "Efficacy Continuous Running",
                f"Wait for Efficacy Continuous to finish before {action} this dataset.",
            )
        if self.efficacy_categorical.is_input_tab(tab):
            return TabCloseBlocker(
                "Efficacy Categorical Running",
                f"Wait for Efficacy Categorical to finish before {action} this dataset.",
            )
        return None

    def tab_close_blocker(self, tab: object) -> TabCloseBlocker | None:
        return self._tab_activity_blocker(tab, "closing")

    def tab_reload_blocker(self, tab: object) -> TabCloseBlocker | None:
        """Return an analysis-task blocker before replacing a tab handle."""
        return self._tab_activity_blocker(tab, "reloading")

    def source_reload_started(self, tab: DatasetTab) -> None:
        """Notify the bound analysis module before a dataset handle is replaced."""
        self.proc_means.source_reload_started(tab)
        # The vertical Builder keeps its own source selection; it will be
        # refreshed when the user reopens it after a source reload.
        change_from_baseline = getattr(self, "change_from_baseline", None)
        if change_from_baseline is not None:
            change_from_baseline.source_reload_started(tab)
        baseline = getattr(self, "baseline_characteristics", None)
        if baseline is not None:
            baseline.source_reload_started(tab)
        shift_table = getattr(self, "shift_table", None)
        if shift_table is not None:
            shift_table.source_reload_started(tab)
        categorical = getattr(self, "categorical", None)
        if categorical is not None:
            categorical.source_reload_started(tab)
        efficacy = getattr(self, "efficacy_continuous", None)
        if efficacy is not None:
            efficacy.source_reload_started(tab)
        efficacy_categorical = getattr(self, "efficacy_categorical", None)
        if efficacy_categorical is not None:
            efficacy_categorical.source_reload_started(tab)

    def source_reload_completed(self, tab: DatasetTab) -> None:
        """Notify the bound analysis module after a reload fully completes."""
        self.proc_means.source_reload_completed(tab)
        change_from_baseline = getattr(self, "change_from_baseline", None)
        if change_from_baseline is not None:
            change_from_baseline.source_reload_completed(tab)
        baseline = getattr(self, "baseline_characteristics", None)
        if baseline is not None:
            baseline.source_reload_completed(tab)
        shift_table = getattr(self, "shift_table", None)
        if shift_table is not None:
            shift_table.source_reload_completed(tab)
        categorical = getattr(self, "categorical", None)
        if categorical is not None:
            categorical.source_reload_completed(tab)
        efficacy = getattr(self, "efficacy_continuous", None)
        if efficacy is not None:
            efficacy.source_reload_completed(tab)
        efficacy_categorical = getattr(self, "efficacy_categorical", None)
        if efficacy_categorical is not None:
            efficacy_categorical.source_reload_completed(tab)

    def source_reload_failed(self, tab: DatasetTab) -> None:
        """Notify the bound analysis module that a reload failed."""
        self.proc_means.source_reload_failed(tab)
        change_from_baseline = getattr(self, "change_from_baseline", None)
        if change_from_baseline is not None:
            change_from_baseline.source_reload_failed(tab)
        baseline = getattr(self, "baseline_characteristics", None)
        if baseline is not None:
            baseline.source_reload_failed(tab)
        shift_table = getattr(self, "shift_table", None)
        if shift_table is not None:
            shift_table.source_reload_failed(tab)
        categorical = getattr(self, "categorical", None)
        if categorical is not None:
            categorical.source_reload_failed(tab)
        efficacy = getattr(self, "efficacy_continuous", None)
        if efficacy is not None:
            efficacy.source_reload_failed(tab)
        efficacy_categorical = getattr(self, "efficacy_categorical", None)
        if efficacy_categorical is not None:
            efficacy_categorical.source_reload_failed(tab)

    def take_result_release_paths(self, tab: object) -> tuple[Path, ...]:
        """Detach an analysis result and return source directories to release."""
        paths = self.listing.take_result_release_paths(tab)
        if paths is not None:
            return paths
        paths = self.rule_based.take_result_release_paths(tab)
        if paths is not None:
            return paths
        paths = self.ae_table.take_result_release_paths(tab)
        if paths is not None:
            return paths
        paths = self.proc_means.take_result_release_paths(tab)
        if paths is not None:
            return paths
        paths = self.proc_means_vertical.take_result_release_paths(tab)
        if paths is not None:
            return paths
        paths = self.baseline_characteristics.take_result_release_paths(tab)
        if paths is not None:
            return paths
        paths = self.shift_table.take_result_release_paths(tab)
        if paths is not None:
            return paths
        paths = self.categorical.take_result_release_paths(tab)
        if paths is not None:
            return paths
        paths = self.change_from_baseline.take_result_release_paths(tab)
        if paths is not None:
            return paths
        efficacy = getattr(self, "efficacy_continuous", None)
        if efficacy is not None:
            paths = efficacy.take_result_release_paths(tab)
            if paths is not None:
                return paths
        efficacy_categorical = getattr(self, "efficacy_categorical", None)
        if efficacy_categorical is not None:
            paths = efficacy_categorical.take_result_release_paths(tab)
            if paths is not None:
                return paths
        return ()

    @property
    def categorical_source(self) -> DatasetTab | None:
        return self.categorical.categorical_source

    def refresh_categorical_adsl_sources(self, datasets=None) -> None:
        self.categorical.refresh_categorical_adsl_sources(datasets)

    def refresh_categorical_sources(self, datasets=None) -> None:
        self.categorical.refresh_categorical_sources(datasets)

    def select_categorical_adsl(self, tab: DatasetTab) -> None:
        self.categorical.select_categorical_adsl(tab)

    def show_categorical_builder(self) -> None:
        self.categorical.show_categorical_builder()

    def clear_categorical_source(self) -> None:
        self.categorical.clear_categorical_source()

    def run_categorical(self, selection: CategoricalBuilderSelection) -> None:
        self.categorical.run_categorical(selection)

    def generate_categorical_sas_code(
        self, selection: CategoricalBuilderSelection
    ) -> None:
        self.categorical.generate_categorical_sas_code(selection)

    def drilldown_categorical(
        self, tab: DatasetTab, view_row: int, column_name: str, display: str
    ) -> None:
        self.categorical.drilldown_categorical(tab, view_row, column_name, display)

    def open_categorical_long_result(self) -> None:
        self.categorical.open_categorical_long_result()

    @property
    def change_from_baseline_source(self) -> DatasetTab | None:
        return self.change_from_baseline.source

    def refresh_change_from_baseline_sources(self, datasets=None) -> None:
        self.change_from_baseline.refresh_sources(datasets)

    def show_change_from_baseline_builder(self) -> None:
        self.change_from_baseline.show_builder()

    def clear_change_from_baseline_source(self) -> None:
        self.change_from_baseline.clear_source()

    def run_change_from_baseline(
        self, selection: ChangeFromBaselineBuilderSelection
    ) -> None:
        self.change_from_baseline.run(selection)

    def generate_change_from_baseline_sas_code(
        self, selection: ChangeFromBaselineBuilderSelection
    ) -> None:
        self.change_from_baseline.generate_sas_code(selection)

    def open_change_from_baseline_long_result(self) -> None:
        self.change_from_baseline.open_long_result()

    def drilldown_change_from_baseline(
        self, tab, view_row: int, column_name: str, display: str
    ) -> None:
        self.change_from_baseline.drilldown_change_from_baseline(
            tab, view_row, column_name, display
        )

    def refresh_efficacy_continuous_sources(self, datasets=None) -> None:
        self.efficacy_continuous.refresh_sources(datasets)

    def show_efficacy_continuous_builder(self) -> None:
        self.efficacy_continuous.show_builder()

    def run_efficacy_continuous(
        self, selection: EfficacyContinuousBuilderSelection
    ) -> None:
        self.efficacy_continuous.run(selection)

    def drilldown_efficacy_continuous(
        self, tab, view_row: int, column_name: str, display: str
    ) -> None:
        self.efficacy_continuous.drilldown(tab, view_row, column_name, display)

    def refresh_efficacy_categorical_sources(self, datasets=None) -> None:
        self.efficacy_categorical.refresh_sources(datasets)

    def show_efficacy_categorical_builder(self) -> None:
        self.efficacy_categorical.show_builder()

    def run_efficacy_categorical(
        self, selection: EfficacyCategoricalBuilderSelection
    ) -> None:
        self.efficacy_categorical.run(selection)

    def drilldown_efficacy_categorical(
        self, tab, view_row: int, column_name: str, display: str
    ) -> None:
        self.efficacy_categorical.drilldown(tab, view_row, column_name, display)

    def drilldown_efficacy_categorical_header(
        self, tab: DatasetTab, column_name: str
    ) -> None:
        self.efficacy_categorical.drilldown_header(tab, column_name)

    @property
    def ae_table_source(self) -> DatasetTab | None:
        return self.ae_table.ae_table_source

    def refresh_ae_table_adsl_sources(self, datasets=None) -> None:
        self.ae_table.refresh_ae_table_adsl_sources(datasets)

    def refresh_ae_table_sources(self, datasets=None) -> None:
        self.ae_table.refresh_ae_table_sources(datasets)

    def select_ae_table_adsl(self, tab: DatasetTab) -> None:
        self.ae_table.select_ae_table_adsl(tab)

    def show_ae_table_builder(self) -> None:
        self.ae_table.show_ae_table_builder()

    def show_ae_worst_grade_builder(self) -> None:
        self.ae_table.show_ae_worst_grade_builder()

    def clear_ae_table_source(self) -> None:
        self.ae_table.clear_ae_table_source()

    def run_ae_table(self, selection: AeTableBuilderSelection) -> None:
        self.ae_table.run_ae_table(selection)

    def generate_ae_table_sas_code(self, selection: AeTableBuilderSelection) -> None:
        self.ae_table.generate_ae_table_sas_code(selection)

    def drilldown_ae_table(self, tab, view_row, column_name, display) -> None:
        self.ae_table.drilldown_ae_table(tab, view_row, column_name, display)

    def open_ae_table_long_result(self) -> None:
        self.ae_table.open_ae_table_long_result()

    @property
    def proc_means_source(self) -> DatasetTab | None:
        return self.proc_means.proc_means_source

    def show_proc_means_builder(self) -> None:
        self.proc_means.show_proc_means_builder()

    def show_table_shell_gallery(self) -> None:
        if self._table_shell_gallery is not None:
            self._table_shell_gallery.show()
            self._table_shell_gallery.raise_()
            self._table_shell_gallery.activateWindow()
            return
        dialog = TableShellGalleryDialog(self._parent_widget())
        dialog.builder_requested.connect(self._open_table_shell_builder)
        dialog.finished.connect(lambda _result: self._clear_table_shell_gallery(dialog))
        self._table_shell_gallery = dialog
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()

    def _clear_table_shell_gallery(self, dialog: TableShellGalleryDialog) -> None:
        if self._table_shell_gallery is dialog:
            # Keep the standalone gallery alive and reusable.  It is parented
            # to the main window, and reusing it avoids creating/destroying a
            # tree of Qt child widgets every time the Tools action is opened.
            dialog.hide()

    def _open_table_shell_builder(self, key: str) -> None:
        if self._table_shell_gallery is not None:
            self._table_shell_gallery.close()
        host = self._parent_widget()
        host_routes = {
            "proc_means_vertical": "show_proc_means_vertical_builder",
            "baseline_characteristics": "show_baseline_characteristics_builder",
            "shift_table": "show_shift_table_builder",
            "shift_table_two_way_overall": "show_shift_table_two_way_builder",
            "change_from_baseline": "show_change_from_baseline_builder",
            "efficacy_continuous": "show_efficacy_continuous_builder",
            "efficacy_categorical": "show_efficacy_categorical_builder",
            "categorical": "show_categorical_builder",
            "rule_based": "show_rule_based_builder",
            "ae_table": "show_ae_table_builder",
            "ae_table_worst_grade": "show_ae_worst_grade_builder",
        }
        fallback_routes = {
            "proc_means_vertical": self.proc_means_vertical.show_builder,
            "change_from_baseline": self.change_from_baseline.show_builder,
            "categorical": self.categorical.show_categorical_builder,
            "rule_based": self.rule_based.show_rule_based_builder,
            "ae_table": self.ae_table.show_ae_table_builder,
            "ae_table_worst_grade": self.ae_table.show_ae_worst_grade_builder,
        }
        baseline = getattr(self, "baseline_characteristics", None)
        if baseline is not None:
            fallback_routes["baseline_characteristics"] = baseline.show_builder
        shift_table = getattr(self, "shift_table", None)
        if shift_table is not None:
            fallback_routes["shift_table"] = shift_table.show_builder
            fallback_routes["shift_table_two_way_overall"] = (
                shift_table.show_two_way_builder
            )
        efficacy = getattr(self, "efficacy_continuous", None)
        if efficacy is not None:
            fallback_routes["efficacy_continuous"] = efficacy.show_builder
        efficacy_categorical = getattr(self, "efficacy_categorical", None)
        if efficacy_categorical is not None:
            fallback_routes["efficacy_categorical"] = efficacy_categorical.show_builder
        host_route = getattr(host, host_routes.get(key, ""), None)
        route = host_route if callable(host_route) else fallback_routes.get(key)
        if route is not None:
            route()

    def refresh_proc_means_sources(self, datasets=None) -> None:
        self.proc_means.refresh_proc_means_sources(datasets)

    def clear_proc_means_source(self) -> None:
        self.proc_means.clear_proc_means_source()

    def generate_proc_means_sas_code(
        self, selection: ProcMeansBuilderSelection
    ) -> None:
        self.proc_means.generate_proc_means_sas_code(selection)

    def generate_proc_means_r_code(self, selection: ProcMeansBuilderSelection) -> None:
        self.proc_means.generate_proc_means_r_code(selection)

    def run_proc_means_builder(self, selection: ProcMeansBuilderSelection) -> None:
        self.proc_means.run_proc_means_builder(selection)

    def show_proc_means_vertical_builder(self) -> None:
        self.proc_means_vertical.show_builder()

    def show_baseline_characteristics_builder(self) -> None:
        self.baseline_characteristics.show_builder()

    def show_shift_table_builder(self) -> None:
        self.shift_table.show_builder()

    def show_shift_table_two_way_builder(self) -> None:
        self.shift_table.show_two_way_builder()

    def refresh_shift_table_sources(self, datasets=None) -> None:
        self.shift_table.refresh_sources(datasets)

    def run_shift_table(self, selection: ShiftTableBuilderSelection) -> None:
        self.shift_table.run(selection)

    def clear_shift_table_source(self) -> None:
        self.shift_table.clear_source()

    def open_shift_table_long_result(self) -> None:
        self.shift_table.open_long_result()

    def drilldown_shift_table(
        self, tab: DatasetTab, view_row: int, column_name: str, display: str
    ) -> None:
        self.shift_table.drilldown(tab, view_row, column_name, display)

    def drilldown_shift_table_header(self, tab: DatasetTab, column_name: str) -> None:
        self.shift_table.drilldown_header(tab, column_name)

    def refresh_baseline_characteristics_sources(self, datasets=None) -> None:
        self.baseline_characteristics.refresh_sources(datasets)

    def run_baseline_characteristics(
        self, selection: BaselineCharacteristicsBuilderSelection
    ) -> None:
        self.baseline_characteristics.run(selection)

    def clear_baseline_characteristics_source(self) -> None:
        self.baseline_characteristics.clear_source()

    def open_baseline_characteristics_long_result(self) -> None:
        self.baseline_characteristics.open_long_result()

    def drilldown_baseline_characteristics(
        self, tab: DatasetTab, view_row: int, column_name: str, display: str
    ) -> None:
        self.baseline_characteristics.drilldown(tab, view_row, column_name, display)

    def refresh_proc_means_vertical_sources(self, datasets=None) -> None:
        self.proc_means_vertical.refresh_sources(datasets)

    def run_proc_means_vertical(
        self, selection: ProcMeansVerticalBuilderSelection
    ) -> None:
        self.proc_means_vertical.run(selection)

    def clear_proc_means_vertical_source(self) -> None:
        self.proc_means_vertical.clear_source()

    def open_proc_means_vertical_long_result(self) -> None:
        self.proc_means_vertical.open_long_result()

    def drilldown_proc_means_vertical(
        self, tab: DatasetTab, view_row: int, column_name: str, display: str
    ) -> None:
        self.proc_means_vertical.drilldown(tab, view_row, column_name, display)

    def drilldown_proc_means(
        self, tab: DatasetTab, view_row: int, statistic_column: str, display: str
    ) -> None:
        self.proc_means.drilldown_proc_means(tab, view_row, statistic_column, display)

    def _drilldown_dialog(self):
        """Create the compact Rule-based drill-down chooser."""
        dialog = QDialog(self._parent_widget())
        dialog.setWindowTitle("Rule-based Table Drill-down")
        dialog.setModal(True)
        dialog.setMinimumSize(420, 250)
        dialog.selected_button = None
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel("Choose rows to display for this n (%) cell."))
        records = QPushButton("Show Numerator Records")
        subjects = QPushButton("Show Numerator Subjects")
        denominator = QPushButton("Show Denominator Subjects")
        cancel = QPushButton("Cancel")
        for button in (records, subjects, denominator):
            button.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

            def choose(_checked=False, selected_button=button):
                dialog.selected_button = selected_button
                dialog.accept()

            button.clicked.connect(choose)
            layout.addWidget(button)
        cancel.clicked.connect(dialog.reject)
        layout.addWidget(cancel)
        return dialog, records, subjects, denominator

    def _safe_source_name(self, source: DatasetHandle) -> str:
        return (
            "".join(
                character if character.isalnum() or character in {"-", "_"} else "_"
                for character in source.metadata.name
            ).strip("_")
            or "dataset"
        ).lower()

    def _parent_widget(self) -> QWidget | None:
        parent = self.parent()
        return parent if isinstance(parent, QWidget) else None
