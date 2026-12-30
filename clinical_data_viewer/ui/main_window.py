from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt, QThreadPool, QTimer
from PySide6.QtGui import QAction, QCloseEvent, QGuiApplication, QKeySequence
from PySide6.QtWidgets import (
    QDockWidget,
    QFileDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QSizePolicy,
    QStyle,
    QTabWidget,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..codegen.sas.filter_renderer import sas_filter_expression
from ..column_filters import combine_filters, compose_where_text
from ..compare_engine import DatasetComparer, recommend_group_variables
from ..controllers import WorkspaceController
from ..csv_exporter import CsvExporter
from ..data_store import DataStore
from ..dataset_utils import is_analysis_dataset
from ..domain import CacheProgress, DatasetHandle
from ..edition import BASE_CAPABILITIES, ViewerCapabilities
from ..excel_exporter import LARGE_EXPORT_BYTES, ExcelExporter, ExcelExportView
from ..filter_ast import FilterAstSerializer
from ..filter_engine import CompiledFilter, FilterEngine
from ..filter_history import FilterHistory
from ..merge_datasets import MergeDatasetsEngine
from ..prx_compat import DEFAULT_QUERY_TIMEOUT_SECONDS, RegexQueryContext
from ..resources import resource_path
from ..sas_reader import SasDatasetReader
from ..settings import (
    MIN_FOLDER_PANEL_WIDTH,
    MIN_VARIABLES_PANEL_WIDTH,
    AppSettings,
)
from ..temp_manager import TempManager
from ..where_parser import parse_where
from ..workers import Worker
from ..workspace import WorkspaceFavoritesStore
from ..workspace.models import normalize_workspace_path, workspace_path_key
from ..workspace_metadata_exporter import WorkspaceMetadataExporter
from .column_filter_dialog import ColumnFilterDialog
from .dataset_compare_panel import DatasetComparePanel
from .dataset_merge_panel import DatasetMergePanel
from .dataset_tab import DatasetTab
from .history_dialog import HistoryDialog
from .regex_help_panel import RegexHelpPanel
from .row_comparison_panel import RowComparisonPanel
from .user_guide_dialog import UserGuideDialog
from .variables_panel import VariablesPanel
from .workspace_panel import WorkspacePanel

if TYPE_CHECKING:
    from ..integrations.p21 import P21HostController, P21SidecarManifest
    from ..integrations.p21.result_view import P21ResultSpec


_ABOUT_CREDIT = "Author: April Cai<br><i>Built with my dearest Sol 5.6.</i>"


class LoadingPage(QWidget):
    def __init__(self, source_path: Path, parent=None) -> None:
        super().__init__(parent)
        self.source_path = source_path
        layout = QVBoxLayout(self)
        layout.addStretch(1)
        self.label = QLabel(f"Opening {source_path.name}…")
        self.label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.label)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setMaximumWidth(420)
        layout.addWidget(self.progress, alignment=Qt.AlignCenter)
        layout.addStretch(1)


@dataclass(frozen=True, slots=True)
class MergeResultContext:
    left: DatasetHandle
    right: DatasetHandle


class MainWindow(QMainWindow):
    @staticmethod
    def _regex_context_for_worker(
        worker: Worker, compiled: CompiledFilter
    ) -> RegexQueryContext | None:
        if "sas_prxmatch(" not in compiled.sql.casefold():
            return None
        return RegexQueryContext.with_timeout(
            DEFAULT_QUERY_TIMEOUT_SECONDS,
            cancellation=lambda: worker.cancelled,
        )

    def __init__(
        self,
        settings: AppSettings,
        temp_manager: TempManager,
        history: FilterHistory,
        workspace_favorites: WorkspaceFavoritesStore | None = None,
        parent=None,
        *,
        p21_manifest: P21SidecarManifest | None = None,
        capabilities: ViewerCapabilities = BASE_CAPABILITIES,
    ) -> None:
        super().__init__(parent)
        self.capabilities = capabilities
        self.settings = settings
        self.temp_manager = temp_manager
        self.history = history
        self.workspace_favorites = workspace_favorites or WorkspaceFavoritesStore(
            temp_manager.root / "workspace_favorites.sqlite"
        )
        self.reader = SasDatasetReader(temp_manager)
        self.comparer = DatasetComparer(temp_manager)
        self.merge_engine = MergeDatasetsEngine(temp_manager)
        self.store = DataStore()
        self.exporter = CsvExporter()
        self.excel_exporter = ExcelExporter()
        self.pool = QThreadPool.globalInstance()
        self._workers: dict[QWidget, set[Worker]] = {}
        self._filter_request_ids: dict[DatasetTab, int] = {}
        # Column re-decodes write to the same SQLite overlay.  Queue requests
        # per dataset so selecting several columns in succession cannot make
        # concurrent writers overwrite or lock one another.
        self._pending_column_encoding_requests: dict[DatasetTab, dict[str, str]] = {}
        self._active_column_encoding_tabs: set[DatasetTab] = set()
        self._closing = False
        self._pending_removals: dict[QWidget, list[Path]] = {}
        self._last_statistics_request: tuple[DatasetTab, str] | None = None
        self._statistics_owner: DatasetTab | None = None
        self._comparison_owner: DatasetTab | None = None
        self._compare_input_tabs: set[DatasetTab] = set()
        self._merge_input_tabs: set[DatasetTab] = set()
        # Each Builder is deliberately bound to the dataset that was active
        # when the user opened it.  Tab navigation must never silently change
        # a calculation's source or discard the Builder's in-progress input.
        self._merge_sources: dict[DatasetTab, MergeResultContext] = {}
        self._retained_directories: dict[Path, int] = {}
        self._deferred_directory_removals: set[Path] = set()
        self._pending_directory_releases: dict[QWidget, list[Path]] = {}
        self._compare_sources: dict[DatasetTab, dict[str, tuple[DatasetTab, Path]]] = {}
        self._recommendation_generation = 0
        self._folder_panel_width = self.settings.folder_panel_width
        self._variables_panel_width = self.settings.variables_panel_width
        if self.capabilities.p21:
            from ..integrations.p21 import discover_sidecar_manifest
            from ..integrations.p21.excel_export import P21DomainExcelExporter
            from ..integrations.p21.result_view import P21ResultBuilder

            self._p21_manifest = p21_manifest or discover_sidecar_manifest(
                resource_path(".")
            )
            self._p21_result_builder = P21ResultBuilder(temp_manager)
            self._p21_excel_exporter = P21DomainExcelExporter()
        else:
            self._p21_manifest = None
            self._p21_result_builder = None
            self._p21_excel_exporter = None
        self._p21_host: P21HostController | None = None
        self._p21_result_tab: DatasetTab | None = None
        self._p21_result_generation = 0
        self.regex_help_panel = RegexHelpPanel(self)
        self.setWindowTitle(
            "SASDataViewer Core"
            if self.capabilities.edition == "core"
            else "SASDataViewer"
        )
        self.resize(1280, 790)
        self.setMinimumSize(850, 560)
        self._create_actions()
        self._create_menu()
        self._create_toolbar()
        self._create_center()
        self._create_variables_panel()
        self._create_workspace_panel()
        if self.capabilities.analysis:
            from ..controllers.analysis_controller import AnalysisController
            from .analysis_panel import AnalysisPanel

            self._create_analysis_panel(AnalysisPanel)
            self.analysis_controller = AnalysisController(
                self, self.analysis_panel, temp_manager, settings, self
            )
        self.workspace_controller = WorkspaceController(
            self,
            self.workspace_panel,
            self.workspace_favorites,
            settings,
            self,
            WorkspaceMetadataExporter(self.reader.read_metadata),
        )
        self.workspace_controller.register_favorites_menu(self.favorite_workspaces_menu)
        self.workspace_controller.register_favorites_menu(
            self.toolbar_favorite_workspaces_menu
        )
        self._create_compare_panel()
        self._create_merge_panel()
        if not self.capabilities.analysis:
            self._create_row_comparison_panel()
        self._create_status_bar()
        if self.capabilities.p21:
            self._create_p21_host()
        self._sync_active_tab()

    def _create_actions(self) -> None:
        if not self.capabilities.analysis:
            self._create_core_actions()
            return
        style = self.style()
        self.open_action = QAction(
            style.standardIcon(QStyle.SP_DialogOpenButton), "Open Dataset(s)…", self
        )
        self.open_action.setShortcut(QKeySequence.Open)
        self.open_action.triggered.connect(self.open_files)
        self.open_workspace_action = QAction("Open Folder as Workspace…", self)
        self.open_workspace_action.setShortcut("Ctrl+Shift+O")
        self.open_workspace_action.triggered.connect(
            lambda: self.workspace_controller.browse()
        )
        self.reload_action = QAction(
            style.standardIcon(QStyle.SP_BrowserReload), "Reload", self
        )
        self.reload_action.setShortcut(QKeySequence.Refresh)
        self.reload_action.triggered.connect(self.reload_current)
        self.export_action = QAction(
            style.standardIcon(QStyle.SP_DialogSaveButton), "Export CSV", self
        )
        self.export_action.setShortcut("Ctrl+Shift+S")
        self.export_action.triggered.connect(self.export_current)
        self.export_excel_action = QAction(
            style.standardIcon(QStyle.SP_DialogSaveButton), "Export Excel", self
        )
        self.export_excel_action.triggered.connect(self.export_excel_current)
        self.export_metadata_action = QAction(
            style.standardIcon(QStyle.SP_DialogSaveButton), "Export Metadata", self
        )
        self.export_metadata_action.triggered.connect(self.export_metadata_current)
        self.clear_action = QAction(
            style.standardIcon(QStyle.SP_DialogResetButton), "Clear Filter", self
        )
        self.clear_action.setShortcut("Ctrl+Shift+L")
        self.clear_action.triggered.connect(self.clear_current_filter)
        self.history_action = QAction(
            style.standardIcon(QStyle.SP_FileDialogDetailedView), "Filter History", self
        )
        self.history_action.triggered.connect(self.show_history)
        self.copy_sas_expression_action = QAction("Copy SAS WHERE Expression", self)
        self.copy_sas_expression_action.triggered.connect(
            lambda: self._copy_sas_where(statement=False)
        )
        self.copy_sas_statement_action = QAction("Copy SAS WHERE Statement", self)
        self.copy_sas_statement_action.triggered.connect(
            lambda: self._copy_sas_where(statement=True)
        )
        self.copy_viewer_where_action = QAction("Copy Viewer WHERE", self)
        self.copy_viewer_where_action.triggered.connect(self._copy_viewer_where)
        self.close_tab_action = QAction("Close Dataset", self)
        self.close_tab_action.setShortcut(QKeySequence.Close)
        self.close_tab_action.triggered.connect(
            lambda: self.close_tab(self.tabs.currentIndex())
        )
        self.exit_action = QAction("Exit", self)
        self.exit_action.triggered.connect(self.close)
        self.variables_action = QAction("Variables Panel", self)
        self.variables_action.setCheckable(True)
        self.variables_action.setChecked(True)
        self.folder_action = QAction("Folder Panel", self)
        self.folder_action.setCheckable(True)
        self.folder_action.setChecked(self.settings.folder_panel_visible)
        self.sas_date_time_formats_action = QAction("Apply SAS Date/Time Formats", self)
        self.sas_date_time_formats_action.setCheckable(True)
        self.sas_date_time_formats_action.setChecked(
            self.settings.apply_sas_date_time_formats
        )
        self.sas_date_time_formats_action.triggered.connect(
            self._set_apply_sas_date_time_formats
        )
        self.open_categorical_long_action = QAction(
            "Open Categorical Long Result", self
        )
        self.open_categorical_long_action.triggered.connect(
            lambda: self.analysis_controller.open_categorical_long_result()
        )
        self.open_rule_based_long_action = QAction("Open Rule-based Long Result", self)
        self.open_rule_based_long_action.triggered.connect(
            lambda: self.analysis_controller.open_rule_based_long_result()
        )
        self.open_ae_table_long_action = QAction("Open AE Table Long Result", self)
        self.open_ae_table_long_action.triggered.connect(
            lambda: self.analysis_controller.open_ae_table_long_result()
        )
        self.open_change_from_baseline_long_action = QAction(
            "Open Change from Baseline Long Result", self
        )
        self.open_change_from_baseline_long_action.triggered.connect(
            lambda: self.analysis_controller.open_change_from_baseline_long_result()
        )
        self.open_proc_means_vertical_long_action = QAction(
            "Open PROC MEANS Vertical Long Result", self
        )
        self.open_proc_means_vertical_long_action.triggered.connect(
            lambda: self.analysis_controller.open_proc_means_vertical_long_result()
        )
        self.open_baseline_characteristics_long_action = QAction(
            "Open Baseline Characteristics Long Result", self
        )
        self.open_baseline_characteristics_long_action.triggered.connect(
            lambda: self.analysis_controller.open_baseline_characteristics_long_result()
        )
        self.open_shift_table_long_action = QAction(
            "Open Shift Table Long Result", self
        )
        self.open_shift_table_long_action.triggered.connect(
            lambda: self.analysis_controller.open_shift_table_long_result()
        )
        self.analysis_action = QAction("Analysis", self)
        self.analysis_action.setCheckable(True)
        self.analysis_action.setChecked(False)
        self.table_shell_gallery_action = QAction("Table Shell Gallery", self)
        self.table_shell_gallery_action.triggered.connect(self.show_table_shell_gallery)
        self.proc_means_builder_action = QAction("PROC MEANS Builder", self)
        self.proc_means_builder_action.triggered.connect(self.show_proc_means_builder)
        self.proc_means_vertical_builder_action = QAction(
            "PROC MEANS Table Builder (Vertical)", self
        )
        self.proc_means_vertical_builder_action.triggered.connect(
            self.show_proc_means_vertical_builder
        )
        self.baseline_characteristics_builder_action = QAction(
            "Baseline Characteristics Builder", self
        )
        self.baseline_characteristics_builder_action.triggered.connect(
            self.show_baseline_characteristics_builder
        )
        self.shift_table_builder_action = QAction("Shift Table Builder", self)
        self.shift_table_builder_action.triggered.connect(self.show_shift_table_builder)
        self.categorical_builder_action = QAction("Categorical Table Builder", self)
        self.categorical_builder_action.triggered.connect(self.show_categorical_builder)
        self.rule_based_builder_action = QAction("Rule-based Table Builder", self)
        self.rule_based_builder_action.triggered.connect(self.show_rule_based_builder)
        self.ae_table_builder_action = QAction("AE Table Builder", self)
        self.ae_table_builder_action.triggered.connect(self.show_ae_table_builder)
        self.change_from_baseline_builder_action = QAction(
            "Change from Baseline (Horizontal)", self
        )
        self.change_from_baseline_builder_action.triggered.connect(
            self.show_change_from_baseline_builder
        )
        self.efficacy_continuous_builder_action = QAction(
            "Efficacy Continuous Builder", self
        )
        self.efficacy_continuous_builder_action.triggered.connect(
            self.show_efficacy_continuous_builder
        )
        self.efficacy_categorical_builder_action = QAction(
            "Efficacy Categorical Builder", self
        )
        self.efficacy_categorical_builder_action.triggered.connect(
            self.show_efficacy_categorical_builder
        )
        self.listing_builder_action = QAction("Listing Generator", self)
        self.listing_builder_action.triggered.connect(self.show_listing_builder)
        self.compare_datasets_action = QAction("Compare Datasets", self)
        self.compare_datasets_action.setCheckable(True)
        self.compare_datasets_action.setChecked(False)
        self.merge_datasets_action = QAction("Merge Datasets", self)
        self.merge_datasets_action.setCheckable(True)
        self.merge_datasets_action.setChecked(False)
        self.settings_action = QAction("Settings…", self)
        self.settings_action.triggered.connect(self.show_settings)
        self.p21_issue_explorer_action: QAction | None = None
        if self._p21_manifest is not None:
            self.p21_issue_explorer_action = QAction("P21 Issue Explorer", self)
            self.p21_issue_explorer_action.triggered.connect(
                self._launch_p21_issue_explorer
            )

    def _create_core_actions(self) -> None:
        """Create only actions available in the standalone Core edition."""

        style = self.style()
        self.open_action = QAction(
            style.standardIcon(QStyle.SP_DialogOpenButton), "Open Dataset(s)…", self
        )
        self.open_action.setShortcut(QKeySequence.Open)
        self.open_action.triggered.connect(self.open_files)
        self.open_workspace_action = QAction("Open Folder as Workspace…", self)
        self.open_workspace_action.setShortcut("Ctrl+Shift+O")
        self.open_workspace_action.triggered.connect(
            lambda: self.workspace_controller.browse()
        )
        self.reload_action = QAction(
            style.standardIcon(QStyle.SP_BrowserReload), "Reload", self
        )
        self.reload_action.setShortcut(QKeySequence.Refresh)
        self.reload_action.triggered.connect(self.reload_current)
        self.export_action = QAction(
            style.standardIcon(QStyle.SP_DialogSaveButton), "Export CSV", self
        )
        self.export_action.setShortcut("Ctrl+Shift+S")
        self.export_action.triggered.connect(self.export_current)
        self.export_excel_action = QAction(
            style.standardIcon(QStyle.SP_DialogSaveButton), "Export Excel", self
        )
        self.export_excel_action.triggered.connect(self.export_excel_current)
        self.export_metadata_action = QAction(
            style.standardIcon(QStyle.SP_DialogSaveButton), "Export Metadata", self
        )
        self.export_metadata_action.triggered.connect(self.export_metadata_current)
        self.clear_action = QAction(
            style.standardIcon(QStyle.SP_DialogResetButton), "Clear Filter", self
        )
        self.clear_action.setShortcut("Ctrl+Shift+L")
        self.clear_action.triggered.connect(self.clear_current_filter)
        self.history_action = QAction(
            style.standardIcon(QStyle.SP_FileDialogDetailedView), "Filter History", self
        )
        self.history_action.triggered.connect(self.show_history)
        self.copy_sas_expression_action = QAction("Copy SAS WHERE Expression", self)
        self.copy_sas_expression_action.triggered.connect(
            lambda: self._copy_sas_where(statement=False)
        )
        self.copy_sas_statement_action = QAction("Copy SAS WHERE Statement", self)
        self.copy_sas_statement_action.triggered.connect(
            lambda: self._copy_sas_where(statement=True)
        )
        self.copy_viewer_where_action = QAction("Copy Viewer WHERE", self)
        self.copy_viewer_where_action.triggered.connect(self._copy_viewer_where)
        self.close_tab_action = QAction("Close Dataset", self)
        self.close_tab_action.setShortcut(QKeySequence.Close)
        self.close_tab_action.triggered.connect(
            lambda: self.close_tab(self.tabs.currentIndex())
        )
        self.exit_action = QAction("Exit", self)
        self.exit_action.triggered.connect(self.close)
        self.variables_action = QAction("Variables Panel", self)
        self.variables_action.setCheckable(True)
        self.variables_action.setChecked(True)
        self.folder_action = QAction("Folder Panel", self)
        self.folder_action.setCheckable(True)
        self.folder_action.setChecked(self.settings.folder_panel_visible)
        self.sas_date_time_formats_action = QAction("Apply SAS Date/Time Formats", self)
        self.sas_date_time_formats_action.setCheckable(True)
        self.sas_date_time_formats_action.setChecked(
            self.settings.apply_sas_date_time_formats
        )
        self.sas_date_time_formats_action.triggered.connect(
            self._set_apply_sas_date_time_formats
        )
        self.compare_datasets_action = QAction("Compare Datasets", self)
        self.compare_datasets_action.setCheckable(True)
        self.compare_datasets_action.setChecked(False)
        self.merge_datasets_action = QAction("Merge Datasets", self)
        self.merge_datasets_action.setCheckable(True)
        self.merge_datasets_action.setChecked(False)
        self.p21_issue_explorer_action = None

    def _create_menu(self) -> None:
        if not self.capabilities.analysis:
            self._create_core_menu()
            return
        file_menu = self.menuBar().addMenu("&File")
        file_menu.addAction(self.open_action)
        file_menu.addAction(self.open_workspace_action)
        self.favorite_workspaces_menu = file_menu.addMenu("Favorite Workspaces")
        file_menu.addAction(self.reload_action)
        file_menu.addAction(self.export_action)
        file_menu.addAction(self.export_excel_action)
        file_menu.addAction(self.export_metadata_action)
        file_menu.addSeparator()
        file_menu.addAction(self.close_tab_action)
        file_menu.addAction(self.exit_action)
        edit_menu = self.menuBar().addMenu("&Edit")
        edit_menu.addAction(self.clear_action)
        edit_menu.addAction(self.history_action)
        edit_menu.addSeparator()
        edit_menu.addAction(self.copy_sas_expression_action)
        edit_menu.addAction(self.copy_sas_statement_action)
        edit_menu.addAction(self.copy_viewer_where_action)
        view_menu = self.menuBar().addMenu("&View")
        view_menu.addAction(self.folder_action)
        view_menu.addAction(self.variables_action)
        view_menu.addAction(self.sas_date_time_formats_action)
        view_menu.addAction(self.open_categorical_long_action)
        view_menu.addAction(self.open_rule_based_long_action)
        view_menu.addAction(self.open_ae_table_long_action)
        view_menu.addAction(self.open_change_from_baseline_long_action)
        view_menu.addAction(self.open_proc_means_vertical_long_action)
        view_menu.addAction(self.open_baseline_characteristics_long_action)
        view_menu.addAction(self.open_shift_table_long_action)
        tools_menu = self.menuBar().addMenu("&Tools")
        tools_menu.addAction(self.table_shell_gallery_action)
        if self.p21_issue_explorer_action is not None:
            tools_menu.addAction(self.p21_issue_explorer_action)
        tools_menu.addSeparator()
        tools_menu.addAction(self.analysis_action)
        tools_menu.addAction(self.proc_means_builder_action)
        tools_menu.addAction(self.proc_means_vertical_builder_action)
        tools_menu.addAction(self.baseline_characteristics_builder_action)
        tools_menu.addAction(self.shift_table_builder_action)
        tools_menu.addAction(self.categorical_builder_action)
        tools_menu.addAction(self.rule_based_builder_action)
        tools_menu.addAction(self.ae_table_builder_action)
        tools_menu.addAction(self.change_from_baseline_builder_action)
        tools_menu.addAction(self.efficacy_continuous_builder_action)
        tools_menu.addAction(self.efficacy_categorical_builder_action)
        tools_menu.addAction(self.listing_builder_action)
        tools_menu.addAction(self.compare_datasets_action)
        tools_menu.addAction(self.merge_datasets_action)
        tools_menu.addSeparator()
        tools_menu.addAction(self.settings_action)
        help_menu = self.menuBar().addMenu("&Help")
        about = QAction("About SASDataViewer", self)
        about.triggered.connect(
            lambda: QMessageBox.about(
                self,
                "About SASDataViewer",
                "SASDataViewer 0.1.0<br>"
                "Read-only clinical SAS dataset browser.<br>"
                f"{_ABOUT_CREDIT}",
            )
        )
        help_menu.addAction(about)

    def _create_core_menu(self) -> None:
        """Build the Core menu without creating hidden analysis routes."""

        file_menu = self.menuBar().addMenu("&File")
        file_menu.addAction(self.open_action)
        file_menu.addAction(self.open_workspace_action)
        self.favorite_workspaces_menu = file_menu.addMenu("Favorite Workspaces")
        file_menu.addAction(self.reload_action)
        file_menu.addAction(self.export_action)
        file_menu.addAction(self.export_excel_action)
        file_menu.addAction(self.export_metadata_action)
        file_menu.addSeparator()
        file_menu.addAction(self.close_tab_action)
        file_menu.addAction(self.exit_action)

        edit_menu = self.menuBar().addMenu("&Edit")
        edit_menu.addAction(self.clear_action)
        edit_menu.addAction(self.history_action)
        edit_menu.addSeparator()
        edit_menu.addAction(self.copy_sas_expression_action)
        edit_menu.addAction(self.copy_sas_statement_action)
        edit_menu.addAction(self.copy_viewer_where_action)

        view_menu = self.menuBar().addMenu("&View")
        view_menu.addAction(self.folder_action)
        view_menu.addAction(self.variables_action)
        view_menu.addAction(self.sas_date_time_formats_action)

        tools_menu = self.menuBar().addMenu("&Tools")
        tools_menu.addAction(self.compare_datasets_action)
        tools_menu.addAction(self.merge_datasets_action)

        help_menu = self.menuBar().addMenu("&Help")
        self.user_guide_action = QAction("User Guide…", self)
        self.user_guide_action.triggered.connect(self.show_user_guide)
        help_menu.addAction(self.user_guide_action)
        about = QAction("About SASDataViewer Core", self)
        about.triggered.connect(
            lambda: QMessageBox.about(
                self,
                "About SASDataViewer Core",
                "SASDataViewer Core 0.1.0<br>"
                "Read-only clinical SAS dataset browser.<br>"
                f"{_ABOUT_CREDIT}",
            )
        )
        help_menu.addAction(about)

    def show_user_guide(self) -> None:
        dialog = getattr(self, "_user_guide_dialog", None)
        if dialog is None:
            dialog = UserGuideDialog(self)
            self._user_guide_dialog = dialog
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()

    def _create_toolbar(self) -> None:
        toolbar = QToolBar("Main")
        toolbar.setObjectName("mainToolbar")
        toolbar.setMovable(False)
        toolbar.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.open_tool_button = QToolButton()
        self.open_tool_button.setObjectName("openDatasetButton")
        self.open_tool_button.setDefaultAction(self.open_action)
        self.open_tool_button.setPopupMode(QToolButton.MenuButtonPopup)
        menu_gap = max(
            6,
            self.style().pixelMetric(QStyle.PM_LayoutHorizontalSpacing),
        )
        menu_indicator_width = self.style().pixelMetric(QStyle.PM_MenuButtonIndicator)
        self.open_tool_button.setProperty("menuGapPixels", menu_gap)
        self.open_tool_button.setStyleSheet(
            "QToolButton#openDatasetButton::menu-button {"
            f" width: {menu_indicator_width + menu_gap}px;"
            " border: none;"
            "}"
        )
        self.open_menu = QMenu(self.open_tool_button)
        self.open_menu.setObjectName("openDatasetMenu")
        self.open_menu.addAction(self.open_action)
        self.open_menu.addAction(self.open_workspace_action)
        self.toolbar_favorite_workspaces_menu = self.open_menu.addMenu(
            "Favorite Workspaces"
        )
        self.open_tool_button.setMenu(self.open_menu)
        self.open_tool_button.setProperty("menuExtraWidthPixels", 6 * menu_gap)
        self.open_tool_button.setMinimumWidth(
            self.open_tool_button.sizeHint().width() + (6 * menu_gap)
        )
        toolbar.addWidget(self.open_tool_button)
        toolbar.addSeparator()
        toolbar.addAction(self.reload_action)
        toolbar.addSeparator()
        toolbar.addAction(self.export_action)
        toolbar.addAction(self.export_excel_action)
        toolbar.addAction(self.export_metadata_action)
        toolbar.addSeparator()
        toolbar.addAction(self.clear_action)
        toolbar.addSeparator()
        toolbar.addAction(self.history_action)
        expanding = QWidget()
        expanding.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        toolbar.addWidget(expanding)
        self.variable_search = QLineEdit()
        self.variable_search.setPlaceholderText("Search Variable")
        self.variable_search.setClearButtonEnabled(True)
        self.variable_search.setMaximumWidth(220)
        toolbar.addWidget(self.variable_search)
        self.addToolBar(toolbar)

    def _create_center(self) -> None:
        self.tabs = QTabWidget()
        self.tabs.setTabsClosable(True)
        self.tabs.setMovable(True)
        self.tabs.setDocumentMode(True)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.tabs.currentChanged.connect(self._sync_active_tab)
        plus = QToolButton()
        plus.setText("+")
        plus.setToolTip("Open dataset")
        plus.clicked.connect(self.open_files)
        self.tabs.setCornerWidget(plus, Qt.TopRightCorner)
        self.setCentralWidget(self.tabs)

    def _create_variables_panel(self) -> None:
        self.variables_panel = VariablesPanel()
        self.variables_dock = QDockWidget("Variables", self)
        self.variables_dock.setObjectName("variablesDock")
        self.variables_dock.setAllowedAreas(
            Qt.LeftDockWidgetArea | Qt.RightDockWidgetArea
        )
        self.variables_dock.setFeatures(QDockWidget.DockWidgetMovable)
        self.variables_dock.setTitleBarWidget(QWidget())
        self.variables_dock.setWidget(self.variables_panel)
        self.variables_dock.setMinimumWidth(MIN_VARIABLES_PANEL_WIDTH)
        self.variables_dock.resize(self._variables_panel_width, self.height())
        self.addDockWidget(Qt.LeftDockWidgetArea, self.variables_dock)
        self.variables_action.toggled.connect(self._set_variables_panel_visible)
        self.variables_dock.visibilityChanged.connect(self.variables_action.setChecked)
        self.variables_panel.collapse_requested.connect(
            lambda: self._set_variables_panel_visible(False)
        )
        self.variables_panel.visibility_changed.connect(self._visible_columns_changed)
        self.variables_panel.variable_activated.connect(self._locate_variable)
        self.variable_search.textChanged.connect(self.variables_panel.set_search)
        self.variables_panel.search.textChanged.connect(self._sync_top_search)

    def _create_workspace_panel(self) -> None:
        self.workspace_panel = WorkspacePanel()
        self.folder_dock = QDockWidget("Folder Panel", self)
        self.folder_dock.setObjectName("folderDock")
        self.folder_dock.setAllowedAreas(Qt.LeftDockWidgetArea | Qt.RightDockWidgetArea)
        self.folder_dock.setFeatures(QDockWidget.DockWidgetMovable)
        self.folder_dock.setTitleBarWidget(QWidget())
        self.folder_dock.setWidget(self.workspace_panel)
        self.folder_dock.setMinimumWidth(MIN_FOLDER_PANEL_WIDTH)
        self.addDockWidget(Qt.LeftDockWidgetArea, self.folder_dock)
        self.splitDockWidget(self.folder_dock, self.variables_dock, Qt.Horizontal)
        self.resizeDocks(
            [self.folder_dock, self.variables_dock],
            [self._folder_panel_width, self._variables_panel_width],
            Qt.Horizontal,
        )
        self.folder_action.toggled.connect(self._set_folder_panel_visible)
        self.folder_dock.visibilityChanged.connect(self.folder_action.setChecked)
        self.workspace_panel.collapse_requested.connect(
            lambda: self._set_folder_panel_visible(False)
        )
        self.folder_dock.setVisible(self.settings.folder_panel_visible)
        QTimer.singleShot(0, self._restore_navigation_panel_widths)

    def _create_analysis_panel(self, panel_class) -> None:
        self.analysis_panel = panel_class()
        self.analysis_panel.builder.set_default_statistics(
            self.settings.proc_means_statistics
        )
        self.analysis_dock = QDockWidget("Analysis", self)
        self.analysis_dock.setObjectName("analysisDock")
        self.analysis_dock.setAllowedAreas(Qt.RightDockWidgetArea)
        self.analysis_dock.setWidget(self.analysis_panel)
        self.analysis_dock.setMinimumWidth(310)
        self.addDockWidget(Qt.RightDockWidgetArea, self.analysis_dock)
        self.analysis_dock.hide()
        self.analysis_action.toggled.connect(self.analysis_dock.setVisible)
        self.analysis_dock.visibilityChanged.connect(self.analysis_action.setChecked)
        self.analysis_panel.locate_variable_requested.connect(
            self._locate_comparison_variable
        )
        self.analysis_panel.settings_requested.connect(self.show_settings)
        self.analysis_panel.recalculate_requested.connect(self._recalculate_statistics)
        self.analysis_panel.clear_comparison_requested.connect(
            self._clear_row_comparison
        )
        self.analysis_panel.all_tabs_closed.connect(self.analysis_dock.hide)
        self.analysis_panel.builder.settings_requested.connect(self.show_settings)
        self.analysis_panel.proc_means_vertical_builder.settings_requested.connect(
            self.show_settings
        )

    def _create_compare_panel(self) -> None:
        self.compare_panel = DatasetComparePanel()
        self.compare_dock = QDockWidget("Dataset Compare", self)
        self.compare_dock.setObjectName("datasetCompareDock")
        self.compare_dock.setAllowedAreas(Qt.RightDockWidgetArea)
        self.compare_dock.setWidget(self.compare_panel)
        self.compare_dock.setMinimumWidth(430)
        self.addDockWidget(Qt.RightDockWidgetArea, self.compare_dock)
        self.compare_dock.hide()
        self.compare_datasets_action.toggled.connect(self.compare_dock.setVisible)
        self.compare_dock.visibilityChanged.connect(
            self.compare_datasets_action.setChecked
        )
        self.compare_panel.browse_requested.connect(self._browse_compare_dataset)
        self.compare_panel.compare_requested.connect(self._run_dataset_compare)
        self.compare_panel.recommendation_requested.connect(
            self._recommend_compare_groups
        )
        self.compare_panel.advanced_toggled.connect(self._set_compare_advanced)

    def _create_merge_panel(self) -> None:
        self.merge_panel = DatasetMergePanel()
        self.merge_dock = QDockWidget("Merge Datasets", self)
        self.merge_dock.setObjectName("mergeDatasetsDock")
        self.merge_dock.setAllowedAreas(Qt.RightDockWidgetArea)
        self.merge_dock.setWidget(self.merge_panel)
        self.merge_dock.setMinimumWidth(360)
        self.addDockWidget(Qt.RightDockWidgetArea, self.merge_dock)
        self.merge_dock.hide()
        self.merge_datasets_action.toggled.connect(self.merge_dock.setVisible)
        self.merge_dock.visibilityChanged.connect(self.merge_datasets_action.setChecked)
        self.merge_panel.merge_requested.connect(self._run_dataset_merge)

    def _create_row_comparison_panel(self) -> None:
        self.row_comparison_panel = RowComparisonPanel()
        self.row_comparison_dock = QDockWidget("Row Comparison", self)
        self.row_comparison_dock.setObjectName("rowComparisonDock")
        self.row_comparison_dock.setAllowedAreas(Qt.RightDockWidgetArea)
        self.row_comparison_dock.setWidget(self.row_comparison_panel)
        self.row_comparison_dock.setMinimumWidth(430)
        self.addDockWidget(Qt.RightDockWidgetArea, self.row_comparison_dock)
        self.row_comparison_dock.hide()
        self.row_comparison_panel.locate_variable_requested.connect(
            self._locate_comparison_variable
        )
        self.row_comparison_panel.clear_requested.connect(self._clear_row_comparison)

    def _sync_top_search(self, text: str) -> None:
        if self.variable_search.text() == text:
            return
        self.variable_search.blockSignals(True)
        self.variable_search.setText(text)
        self.variable_search.blockSignals(False)

    def _create_status_bar(self) -> None:
        self.rows_status = QLabel("Rows: —")
        self.columns_status = QLabel("Columns: —")
        self.filter_status = QLabel("")
        self.source_status = QLabel("Source: —")
        for label in (
            self.rows_status,
            self.columns_status,
            self.filter_status,
            self.source_status,
        ):
            label.setObjectName("statusSegment")
            self.statusBar().addWidget(label)
        self.source_status.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.task_status = QLabel("")
        self.statusBar().addPermanentWidget(self.task_status, 1)

    def current_dataset_tab(self) -> DatasetTab | None:
        widget = self.tabs.currentWidget()
        return widget if isinstance(widget, DatasetTab) else None

    def _require_analysis_capability(self, route: str) -> None:
        """Reject analysis-only host routes in the standalone Core edition."""

        if not self.capabilities.analysis:
            raise RuntimeError(f"{route} is unavailable in SASDataViewer Core")

    def _create_p21_host(self) -> None:
        if self._p21_manifest is None:
            return
        from ..integrations.p21 import P21HostController

        self._p21_host = P21HostController(
            self._p21_manifest,
            self.temp_manager,
            self._resolve_p21_dataset,
            self._p21_workspace_context,
            self._handle_p21_result_request,
            self,
            export_handler=self._handle_p21_export_request,
        )
        self._p21_host.status_changed.connect(self.task_status.setText)
        self._p21_host.launch_failed.connect(
            lambda message: self._show_error(
                "P21 Issue Explorer", f"The side-car could not be started: {message}"
            )
        )

    def _launch_p21_issue_explorer(self) -> None:
        if self._p21_host is not None:
            self._p21_host.launch()

    def _resolve_p21_dataset(self, domain: str) -> DatasetHandle | None:
        folded = domain.strip().casefold()
        current = self.current_dataset_tab()
        if (
            current is not None
            and current.handle.kind == "sas"
            and current.cache_complete
            and current.handle.metadata.name.casefold() == folded
        ):
            return current.handle
        for index in range(self.tabs.count()):
            tab = self.tabs.widget(index)
            if (
                isinstance(tab, DatasetTab)
                and tab.handle.kind == "sas"
                and tab.cache_complete
                and tab.handle.metadata.name.casefold() == folded
            ):
                return tab.handle
        return None

    def _p21_dataset_ready(self, tab: DatasetTab, when_ready=None) -> None:
        if self._p21_host is not None and tab.handle.kind == "sas":
            self._p21_host.notify_dataset_status(
                tab.handle.metadata.name,
                available=True,
                message="The dataset is open and ready in SASDataViewer.",
            )
        if when_ready is not None:
            when_ready(tab)

    def _p21_workspace_context(self) -> dict[str, object]:
        datasets = []
        for index in range(self.tabs.count()):
            tab = self.tabs.widget(index)
            if isinstance(tab, DatasetTab) and tab.handle.kind == "sas":
                datasets.append(
                    {
                        "domain": tab.handle.metadata.name,
                        "source_name": tab.handle.source_path.name,
                        "cache_complete": tab.cache_complete,
                    }
                )
        return {"datasets": datasets}

    def _handle_p21_result_request(
        self, message_type: str, payload: dict[str, object]
    ) -> dict[str, object]:
        from ..integrations.p21.dm_enrichment import build_dm_plan
        from ..integrations.p21.result_view import (
            EXACT_COLOR,
            REVIEW_COLOR,
            P21ResultSpec,
        )

        domain = payload.get("domain")
        rule_id = payload.get("rule_id")
        raw_rows = payload.get("source_rows", [])
        raw_styles = payload.get("row_styles", [])
        if not isinstance(domain, str) or not isinstance(rule_id, str):
            raise TypeError("P21 result request requires domain and rule_id.")
        if not isinstance(raw_rows, list):
            raise TypeError("P21 result source_rows must be an array.")
        try:
            source_rows = tuple(int(item) for item in raw_rows)
        except (TypeError, ValueError) as error:
            raise ValueError("P21 result source_rows must contain integers.") from error
        source = self._resolve_p21_dataset(domain)
        if source is None:
            raise ValueError(
                f"No open current dataset is available for domain {domain}."
            )
        dm_domain = payload.get("dm_domain", "")
        raw_dm_variables = payload.get("dm_variables", [])
        if not isinstance(dm_domain, str) or not isinstance(raw_dm_variables, list):
            raise TypeError("P21 DM selection is invalid.")
        if not all(isinstance(item, str) for item in raw_dm_variables):
            raise TypeError("P21 DM variables must be an array of strings.")
        dm_variables = tuple(item.strip() for item in raw_dm_variables if item.strip())
        dm_source = self._resolve_p21_dataset(dm_domain) if dm_domain.strip() else None
        dm_plan = build_dm_plan(source, dm_source, dm_variables)
        colors: dict[int, str] = {}
        if isinstance(raw_styles, list):
            for output_row, item in enumerate(raw_styles, start=1):
                if not isinstance(item, dict):
                    continue
                status = str(item.get("status", ""))
                color = EXACT_COLOR if "Exact" in status else REVIEW_COLOR
                colors[output_row] = color
        is_rule_summary = message_type == "update_result_view"
        where_text = str(payload.get("where_text", ""))
        expected_where = str(payload.get("expected_where", ""))
        issue_id = str(payload.get("issue_id", ""))
        match_mode = str(payload.get("match_mode", "Value Match"))
        if match_mode not in {"Value Match", "Record Match"}:
            raise ValueError(f"Unsupported P21 match mode: {match_mode}")
        description = str(
            payload.get("selection_description", "Materialized P21 candidate selection")
        )
        change_status = payload.get("change_status", "")
        change_status_summary = payload.get("change_status_summary", "")
        if not isinstance(change_status, str) or not isinstance(
            change_status_summary, str
        ):
            raise TypeError("P21 change status metadata must be text.")
        if change_status and change_status not in {"NEW", "EXISTING", "REMOVED"}:
            raise ValueError(f"Unsupported P21 change status: {change_status}")
        spec = P21ResultSpec(
            domain=domain,
            rule_id=rule_id,
            source_rows=source_rows,
            row_colors=tuple(colors.items()),
            where_text=where_text,
            expected_where=expected_where,
            issue_id=issue_id,
            materialized_description=description if is_rule_summary else "",
            dm_domain=dm_domain.strip(),
            dm_variables=dm_variables,
            dm_diagnostics=dm_plan.diagnostics,
            change_status=change_status,
            change_status_summary=change_status_summary,
        )
        self._p21_result_generation += 1
        generation = self._p21_result_generation
        retained_directories = {source.temporary_path.parent}
        if dm_source is not None:
            retained_directories.add(dm_source.temporary_path.parent)
        for directory in retained_directories:
            self._retain_directory(directory)
        self.task_status.setText(f"Building P21 Result View for {domain} / {rule_id}…")

        def completed(handle: DatasetHandle) -> None:
            for directory in retained_directories:
                self._release_directory(directory)
            if generation != self._p21_result_generation or self._closing:
                self._remove_dataset_directory(handle.temporary_path.parent)
                return
            self._show_p21_result(
                handle,
                payload,
                spec,
                colors,
                is_rule_summary=is_rule_summary,
            )

        def failed(message: str, details: str) -> None:
            for directory in retained_directories:
                self._release_directory(directory)
            if generation == self._p21_result_generation and not self._closing:
                self._show_error("P21 Result View Failed", message, details)

        self._submit(
            self,
            lambda worker: self._p21_result_builder.build(
                source,
                spec,
                dm_source=dm_source,
                cancelled=lambda: worker.cancelled,
                progress=lambda count: worker.report(
                    f"Building P21 Result View… {count:,} records"
                ),
            ),
            completed,
            failed,
        )
        return {
            "title": "P21 Result View",
            "record_count": len(source_rows),
            "accepted": True,
        }

    def _handle_p21_export_request(
        self, payload: dict[str, object]
    ) -> dict[str, object]:
        from ..integrations.p21.excel_export import P21DomainExportSpec
        from ..integrations.p21.snapshot import SnapshotBuilder

        spec = P21DomainExportSpec.from_payload(payload)
        source = self._resolve_p21_dataset(spec.domain)
        if source is None:
            raise ValueError(
                f"No open current dataset is available for domain {spec.domain}."
            )
        dm_source = (
            self._resolve_p21_dataset(spec.dm_domain) if spec.dm_domain else None
        )
        if SnapshotBuilder.source_fingerprint(source) != spec.source_fingerprint:
            raise ValueError(
                f"Current {spec.domain} data changed after P21 matching. "
                "Run the domain export again."
            )
        initial_directory = Path(
            self.settings.last_export_directory or str(source.source_path.parent)
        )
        timestamp = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S")
        suggested = initial_directory / (
            f"P21_Issues_{spec.domain.upper()}_{timestamp}.xlsx"
        )
        destination, _selected_filter = QFileDialog.getSaveFileName(
            self,
            "Export P21 Domain Matched Records",
            str(suggested),
            "Excel files (*.xlsx)",
        )
        if not destination:
            return {"accepted": False, "reason": "cancelled"}
        path = Path(destination)
        if path.suffix.lower() != ".xlsx":
            path = path.with_suffix(".xlsx")
        self.settings.last_export_directory = str(path.parent)
        self.settings.save()
        retained_directories = {source.temporary_path.parent}
        if dm_source is not None:
            retained_directories.add(dm_source.temporary_path.parent)
        for directory in retained_directories:
            self._retain_directory(directory)

        def completed(row_count: int) -> None:
            for directory in retained_directories:
                self._release_directory(directory)
            self.task_status.setText(
                f"Exported {row_count:,} P21 matched rows to {path.name}"
            )
            QMessageBox.information(
                self,
                "P21 Excel Export Complete",
                f"Exported {row_count:,} matched rows to:\n{path}",
            )

        def failed(message: str, details: str) -> None:
            for directory in retained_directories:
                self._release_directory(directory)
            self._show_error("P21 Excel Export Failed", message, details)

        self._submit(
            self,
            lambda worker: self._p21_excel_exporter.export(
                source,
                spec,
                path,
                dm_source=dm_source,
                progress=worker.report,
                cancelled=lambda: worker.cancelled,
            ),
            completed,
            failed,
        )
        return {
            "accepted": True,
            "destination": path.name,
            "planned_rows": sum(len(rule.rows) for rule in spec.rules),
        }

    def _show_p21_result(
        self,
        handle: DatasetHandle,
        payload: dict[str, object],
        spec: P21ResultSpec,
        colors: dict[int, str],
        *,
        is_rule_summary: bool,
    ) -> None:
        tab = self._replace_p21_result_tab(handle)
        tab.set_source_row_highlights(colors)
        match_mode = str(payload.get("match_mode", "Value Match"))
        dm_notice = (
            " | DM: " + "; ".join(spec.dm_diagnostics) if spec.dm_diagnostics else ""
        )
        change_notice = (
            f" | Change Status: {spec.change_status_summary}"
            if is_rule_summary and spec.change_status_summary
            else f" | Change Status: {spec.change_status}"
            if spec.change_status
            else ""
        )
        if is_rule_summary:
            issue_count = int(payload.get("p21_issue_count", 0))
            exact_count = int(payload.get("exact_record_count", 0))
            review_count = int(payload.get("review_record_count", 0))
            tab.set_context_notice(
                f"Domain: {spec.domain} | Rule ID: {spec.rule_id} | P21 issues: "
                f"{issue_count} | Exact candidate rows: {exact_count} | "
                f"Review candidate rows: {review_count} | Candidate rows: "
                f"{len(spec.source_rows)} | Match Mode: {match_mode}"
                f"{change_notice}{dm_notice}"
            )
            tab.set_materialized_where_description(spec.materialized_description)
        else:
            status = str(payload.get("status", ""))
            tab.set_context_notice(
                f"Domain: {spec.domain} | Rule ID: {spec.rule_id} | "
                f"Issue: {spec.issue_id} | Status: {status} | "
                f"Match Mode: {match_mode} | Candidates: {len(spec.source_rows)}"
                + (
                    " | Reference WHERE shown but not applied"
                    if match_mode == "Record Match"
                    else ""
                )
                + change_notice
                + dm_notice
            )
            reference_where = spec.where_text or spec.expected_where
            tab.where_editor.setPlainText(reference_where)
            if match_mode != "Record Match":
                self._apply_filter(tab, reference_where)

    def _replace_p21_result_tab(self, handle: DatasetHandle) -> DatasetTab:
        insert_at = self.tabs.count()
        if self._p21_result_tab is not None:
            current_index = self.tabs.indexOf(self._p21_result_tab)
            if current_index >= 0:
                insert_at = current_index
                self.close_tab(current_index)
        tab = self._make_dataset_tab(handle)
        self._p21_result_tab = tab
        self.tabs.insertTab(insert_at, tab, "P21 Result View")
        self.tabs.setCurrentWidget(tab)
        self._sync_active_tab()
        tab.start()
        return tab

    # WorkspaceController host surface. Workspace discovery and persistence
    # remain outside MainWindow; these adapters only expose existing UI/lifecycle
    # capabilities.
    def submit_workspace_task(self, owner, function, completed, failed) -> None:
        self._submit(owner, function, completed, failed)

    def show_folder_panel(self) -> None:
        self._set_folder_panel_visible(True)
        self.folder_dock.raise_()

    def set_startup_navigation_panels(
        self, *, folder_visible: bool, variables_visible: bool
    ) -> None:
        """Apply one launch-mode layout without changing later open behavior."""

        self._remember_navigation_panel_widths()
        self.folder_dock.setVisible(folder_visible)
        self.variables_dock.setVisible(variables_visible)
        QTimer.singleShot(0, self._restore_navigation_panel_widths)

    @staticmethod
    def _panel_is_open(dock: QDockWidget) -> bool:
        return not dock.isHidden()

    @staticmethod
    def _bounded_panel_width(width: int, minimum: int) -> int:
        return min(600, max(minimum, int(width)))

    def _remember_navigation_panel_widths(self) -> None:
        if hasattr(self, "folder_dock") and self._panel_is_open(self.folder_dock):
            self._folder_panel_width = self._bounded_panel_width(
                self.folder_dock.width(), MIN_FOLDER_PANEL_WIDTH
            )
        if hasattr(self, "variables_dock") and self._panel_is_open(self.variables_dock):
            self._variables_panel_width = self._bounded_panel_width(
                self.variables_dock.width(), MIN_VARIABLES_PANEL_WIDTH
            )

    def _restore_navigation_panel_widths(self) -> None:
        docks: list[QDockWidget] = []
        widths: list[int] = []
        if self._panel_is_open(self.folder_dock):
            docks.append(self.folder_dock)
            widths.append(self._folder_panel_width)
        if self._panel_is_open(self.variables_dock):
            docks.append(self.variables_dock)
            widths.append(self._variables_panel_width)
        if len(docks) == 2:
            self.splitDockWidget(self.folder_dock, self.variables_dock, Qt.Horizontal)
        if docks:
            minimums = [
                MIN_FOLDER_PANEL_WIDTH
                if dock is self.folder_dock
                else MIN_VARIABLES_PANEL_WIDTH
                for dock in docks
            ]
            # QMainWindow otherwise reuses the former dock-group width: one
            # remaining panel expands, while a reopened pair can be squeezed
            # into that single-panel width.  Fix each dock for one layout pass,
            # then release the limits so normal user resizing remains available.
            for dock, width in zip(docks, widths, strict=True):
                dock.setMinimumWidth(width)
                dock.setMaximumWidth(width)
                dock.resize(width, dock.height())
            self.resizeDocks(docks, widths, Qt.Horizontal)

            def release_width_limits() -> None:
                for dock, minimum in zip(docks, minimums, strict=True):
                    dock.setMinimumWidth(minimum)
                    dock.setMaximumWidth(16_777_215)

            QTimer.singleShot(0, release_width_limits)

    def _set_navigation_panel_visible(self, dock: QDockWidget, visible: bool) -> None:
        if self._panel_is_open(dock) == visible:
            return
        self._remember_navigation_panel_widths()
        dock.setVisible(visible)
        QTimer.singleShot(0, self._restore_navigation_panel_widths)

    def _set_folder_panel_visible(self, visible: bool) -> None:
        self._set_navigation_panel_visible(self.folder_dock, visible)

    def _set_variables_panel_visible(self, visible: bool) -> None:
        self._set_navigation_panel_visible(self.variables_dock, visible)

    def show_workspace_error(self, title: str, message: str, details: str = "") -> None:
        self._show_error(title, message, details)

    def open_or_focus_paths(self, paths: tuple[Path, ...]) -> None:
        for source_path in paths:
            normalized = normalize_workspace_path(source_path)
            key = workspace_path_key(normalized)
            existing_index = -1
            for index in range(self.tabs.count()):
                widget = self.tabs.widget(index)
                if isinstance(widget, LoadingPage):
                    candidate = widget.source_path
                elif isinstance(widget, DatasetTab):
                    candidate = widget.handle.source_path
                else:
                    continue
                if workspace_path_key(candidate) == key:
                    existing_index = index
                    break
            if existing_index >= 0:
                self.tabs.setCurrentIndex(existing_index)
            else:
                self._open_path(normalized)

    # AnalysisController host surface.  These are deliberately thin wrappers
    # around the existing MainWindow lifecycle mechanisms during Phase 1.
    def is_open_dataset_tab(self, tab: DatasetTab) -> bool:
        return self.tabs.indexOf(tab) >= 0

    def available_sas_dataset_tabs(self) -> list[tuple[DatasetTab, str]]:
        datasets: list[tuple[DatasetTab, str]] = []
        for index in range(self.tabs.count()):
            tab = self.tabs.widget(index)
            if isinstance(tab, DatasetTab) and tab.handle.kind == "sas":
                datasets.append(
                    (
                        tab,
                        f"{tab.handle.metadata.name} — {tab.handle.source_path.name}",
                    )
                )
        return datasets

    def available_analysis_dataset_tabs(self) -> list[tuple[DatasetTab, str]]:
        datasets: list[tuple[DatasetTab, str]] = []
        for index in range(self.tabs.count()):
            tab = self.tabs.widget(index)
            if (
                isinstance(tab, DatasetTab)
                and is_analysis_dataset(tab.handle)
                and tab.cache_complete
            ):
                datasets.append(
                    (
                        tab,
                        f"{tab.handle.metadata.name} — {tab.handle.source_path.name}",
                    )
                )
        return datasets

    def create_analysis_result_tab(self, handle: DatasetHandle) -> DatasetTab:
        self._require_analysis_capability("Analysis result tabs")
        return self._make_dataset_tab(handle)

    def show_analysis_result_tab(self, tab: DatasetTab, title: str) -> None:
        self._require_analysis_capability("Analysis result tabs")
        index = self.tabs.addTab(tab, title)
        self.tabs.setCurrentIndex(index)
        self._sync_active_tab()
        tab.start()

    def submit_analysis_task(self, owner, function, completed, failed) -> None:
        self._require_analysis_capability("Analysis tasks")
        self._submit(owner, function, completed, failed)

    def retain_analysis_directory(self, path: Path) -> None:
        self._require_analysis_capability("Analysis result retention")
        self._retain_directory(path)

    def show_analysis_error(self, title: str, message: str, details: str = "") -> None:
        self._require_analysis_capability("Analysis error handling")
        self._show_error(title, message, details)

    def browse_listing_adsl_dataset(self) -> None:
        self._require_analysis_capability("Listing Builder")
        self._browse_listing_adsl()

    def browse_rule_based_adsl_dataset(self) -> None:
        self._require_analysis_capability("Rule-based Builder")
        self._browse_rule_based_adsl()

    def browse_ae_table_adsl_dataset(self) -> None:
        self._require_analysis_capability("AE Table Builder")
        self._browse_ae_adsl()

    def unique_analysis_tab_title(self, base: str) -> str:
        return self._unique_dataset_tab_title(base)

    def _unique_dataset_tab_title(self, base: str) -> str:
        """Return a non-conflicting title for a generated dataset tab."""
        existing = {self.tabs.tabText(index) for index in range(self.tabs.count())}
        if base not in existing:
            return base
        suffix = 2
        while f"{base} ({suffix})" in existing:
            suffix += 1
        return f"{base} ({suffix})"

    def discard_analysis_result(self, handle: DatasetHandle) -> None:
        self._remove_dataset_directory(handle.temporary_path.parent)

    def set_analysis_task_status(self, text: str) -> None:
        self.task_status.setText(text)

    def show_proc_means_query_result(
        self,
        handle: DatasetHandle,
        title: str,
        where_text: str,
        analysis_variable: str,
    ) -> None:
        self._require_analysis_capability("PROC MEANS results")
        query_tab = self._make_dataset_tab(handle)
        query_tab.apply_filter(
            FilterEngine(handle.metadata.variables).compile(where_text),
            where_text,
            add_history=False,
        )
        self.show_analysis_result_tab(query_tab, title)
        query_tab.locate_variable(analysis_variable)

    def open_files(self) -> None:
        initial = self.settings.last_open_directory or str(Path.home())
        files, _filter = QFileDialog.getOpenFileNames(
            self,
            "Open SAS Dataset",
            initial,
            "SAS datasets (*.sas7bdat *.xpt);;All files (*)",
        )
        if not files:
            return
        self.settings.last_open_directory = str(Path(files[0]).parent)
        self.settings.save()
        self.open_paths(Path(value) for value in files)

    def open_paths(self, paths: Iterable[Path]) -> None:
        for source_path in paths:
            self._open_path(Path(source_path))

    def _open_path(self, source_path: Path, when_ready=None) -> None:
        loading = LoadingPage(source_path)
        index = self.tabs.addTab(loading, source_path.name)
        self.tabs.setCurrentIndex(index)

        def completed(handle: DatasetHandle) -> None:
            current_index = self.tabs.indexOf(loading)
            if current_index < 0:
                self._remove_dataset_directory(handle.temporary_path.parent)
                return
            tab = self._make_dataset_tab(handle)
            self.tabs.removeTab(current_index)
            self.tabs.insertTab(current_index, tab, source_path.name)
            self.tabs.setCurrentIndex(current_index)
            tab.start()
            if not handle.cache_complete:
                self._continue_cache(
                    tab,
                    lambda _handle: self._p21_dataset_ready(tab, when_ready),
                )
            else:
                self._p21_dataset_ready(tab, when_ready)
            self._refresh_compare_datasets()
            self._refresh_merge_datasets()
            self._refresh_categorical_sources()

        def failed(message: str, details: str) -> None:
            loading.progress.setRange(0, 1)
            loading.label.setText(f"Could not open {source_path.name}")
            self._show_error("Open Dataset Failed", message, details)

        self._submit(
            loading,
            lambda worker: self.reader.load_initial(source_path, worker.report),
            completed,
            failed,
        )

    def _browse_compare_dataset(self, side: str) -> None:
        initial = self.settings.last_open_directory or str(Path.home())
        filename, _filter = QFileDialog.getOpenFileName(
            self,
            f"Choose {side.title()} SAS Dataset",
            initial,
            "SAS datasets (*.sas7bdat *.xpt);;All files (*)",
        )
        if not filename:
            return
        source = Path(filename)
        self.settings.last_open_directory = str(source.parent)
        self.settings.save()

        def ready(tab: DatasetTab) -> None:
            self._refresh_compare_datasets()
            self._refresh_merge_datasets()
            self._refresh_categorical_sources()
            self.compare_panel.select_dataset(side, tab)

        self._open_path(source, ready)

    def _refresh_compare_datasets(self) -> None:
        if not hasattr(self, "compare_panel"):
            return
        datasets: list[tuple[object, str, bool]] = []
        for index in range(self.tabs.count()):
            tab = self.tabs.widget(index)
            if isinstance(tab, DatasetTab) and tab.handle.kind == "sas":
                datasets.append(
                    (
                        tab,
                        f"{tab.handle.source_path.name} — {tab.handle.source_path.parent}",
                        tab.cache_complete,
                    )
                )
        self.compare_panel.set_datasets(datasets)

    def _refresh_merge_datasets(self) -> None:
        if not hasattr(self, "merge_panel"):
            return
        datasets: list[tuple[object, str, bool]] = []
        for index in range(self.tabs.count()):
            tab = self.tabs.widget(index)
            if isinstance(tab, DatasetTab) and is_analysis_dataset(tab.handle):
                datasets.append(
                    (
                        tab,
                        f"{tab.handle.metadata.name} — {tab.handle.source_path.name}",
                        tab.cache_complete,
                    )
                )
        self.merge_panel.set_datasets(datasets)

    def _refresh_categorical_sources(self) -> None:
        if not self.capabilities.analysis:
            return
        datasets = self.available_sas_dataset_tabs()
        analysis_datasets = self.available_analysis_dataset_tabs()
        self.analysis_controller.refresh_proc_means_sources(analysis_datasets)
        self.analysis_controller.refresh_proc_means_vertical_sources(analysis_datasets)
        self.analysis_controller.refresh_baseline_characteristics_sources(
            analysis_datasets
        )
        self.analysis_controller.refresh_shift_table_sources(analysis_datasets)
        self.analysis_controller.refresh_categorical_sources(analysis_datasets)
        self.analysis_controller.refresh_listing_sources(analysis_datasets)
        self.analysis_controller.refresh_rule_based_sources(analysis_datasets)
        self.analysis_controller.refresh_ae_table_sources(analysis_datasets)
        self.analysis_controller.refresh_change_from_baseline_sources(analysis_datasets)
        self.analysis_controller.refresh_efficacy_continuous_sources(analysis_datasets)
        self.analysis_controller.refresh_efficacy_categorical_sources(analysis_datasets)
        self.analysis_controller.refresh_categorical_adsl_sources(datasets)
        self.analysis_controller.refresh_listing_adsl_sources(datasets)
        self.analysis_controller.refresh_rule_based_adsl_sources(datasets)
        self.analysis_controller.refresh_ae_table_adsl_sources(datasets)

    def _browse_categorical_adsl(self) -> None:
        initial = self.settings.last_open_directory or str(Path.home())
        filename, _filter = QFileDialog.getOpenFileName(
            self,
            "Choose ADSL Dataset",
            initial,
            "SAS datasets (*.sas7bdat *.xpt);;All files (*)",
        )
        if not filename:
            return
        source = Path(filename)
        self.settings.last_open_directory = str(source.parent)
        self.settings.save()

        def ready(tab: DatasetTab) -> None:
            self._refresh_categorical_sources()
            self.analysis_controller.select_categorical_adsl(tab)

        self._open_path(source, ready)

    def browse_categorical_adsl_dataset(self) -> None:
        """Host callback used by the Categorical Builder browse action."""
        self._browse_categorical_adsl()

    def _browse_rule_based_adsl(self) -> None:
        initial = self.settings.last_open_directory or str(Path.home())
        filename, _filter = QFileDialog.getOpenFileName(
            self,
            "Choose ADSL Dataset",
            initial,
            "SAS datasets (*.sas7bdat *.xpt);;All files (*)",
        )
        if not filename:
            return
        source = Path(filename)
        self.settings.last_open_directory = str(source.parent)
        self.settings.save()

        def ready(tab: DatasetTab) -> None:
            self._refresh_categorical_sources()
            self.analysis_controller.select_rule_based_adsl(tab)

        self._open_path(source, ready)

    def _browse_ae_adsl(self) -> None:
        initial = self.settings.last_open_directory or str(Path.home())
        filename, _filter = QFileDialog.getOpenFileName(
            self,
            "Choose ADSL Dataset",
            initial,
            "SAS datasets (*.sas7bdat *.xpt);;All files (*)",
        )
        if not filename:
            return
        source = Path(filename)
        self.settings.last_open_directory = str(source.parent)
        self.settings.save()

        def ready(tab: DatasetTab) -> None:
            self._refresh_categorical_sources()
            self.analysis_controller.select_ae_table_adsl(tab)

        self._open_path(source, ready)

    def _browse_listing_adsl(self) -> None:
        initial = self.settings.last_open_directory or str(Path.home())
        filename, _filter = QFileDialog.getOpenFileName(
            self,
            "Choose ADSL Dataset",
            initial,
            "SAS datasets (*.sas7bdat *.xpt);;All files (*)",
        )
        if not filename:
            self.analysis_panel.listing_builder.merge_enabled.setChecked(False)
            return
        source = Path(filename)
        self.settings.last_open_directory = str(source.parent)
        self.settings.save()

        def ready(tab: DatasetTab) -> None:
            self._refresh_categorical_sources()
            self.analysis_controller.select_listing_adsl(tab)

        self._open_path(source, ready)

    def _run_dataset_merge(
        self, left_tab: DatasetTab, right_tab: DatasetTab, config
    ) -> None:
        if (
            self.tabs.indexOf(left_tab) < 0
            or self.tabs.indexOf(right_tab) < 0
            or left_tab is right_tab
            or not left_tab.cache_complete
            or not right_tab.cache_complete
        ):
            QMessageBox.warning(
                self,
                "Merge Datasets",
                "Select two different, fully loaded datasets.",
            )
            return
        try:
            self.merge_engine.validate(left_tab.handle, right_tab.handle, config)
        except ValueError as error:
            QMessageBox.warning(self, "Merge Datasets", str(error))
            return
        self.merge_dock.show()
        self.merge_panel.set_busy(True, "Checking BY-key multiplicity…")
        self._merge_input_tabs = {left_tab, right_tab}
        left_handle = left_tab.handle
        right_handle = right_tab.handle

        def execute_merge() -> None:
            self.merge_panel.set_busy(
                True, "Merging source datasets in the background…"
            )

            def completed(result) -> None:
                self._merge_input_tabs.clear()
                handle = result.handle
                summary = result.summary
                sort_text = ", ".join(
                    f"{item.variable} {item.direction}" for item in config.sort_by
                )
                sort_clause = (
                    f" Sort order: {sort_text}."
                    if sort_text
                    else " Sort order: Default stable order."
                )
                self.merge_panel.set_busy(
                    False,
                    f"Created {handle.metadata.row_count:,} result rows: "
                    f"{summary.matched_rows:,} matched result rows, "
                    f"{summary.left_only_rows:,} left-only rows, "
                    f"{summary.right_only_rows:,} right-only rows." + sort_clause,
                )
                result_tab = self._make_dataset_tab(handle)
                self._retain_directory(left_handle.temporary_path.parent)
                self._retain_directory(right_handle.temporary_path.parent)
                self._merge_sources[result_tab] = MergeResultContext(
                    left_handle, right_handle
                )
                title = self._unique_dataset_tab_title(
                    f"Merge Result - {left_handle.metadata.name} + {right_handle.metadata.name}"
                )
                index = self.tabs.addTab(result_tab, title)
                self.tabs.setCurrentIndex(index)
                result_tab.start()

            def failed(message: str, details: str) -> None:
                self._merge_input_tabs.clear()
                self.merge_panel.set_busy(False, "Merge failed.")
                self._show_error("Merge Datasets Failed", message, details)

            self._submit(
                self.merge_panel,
                lambda worker: self.merge_engine.run(
                    left_handle, right_handle, config, worker.report
                ),
                completed,
                failed,
            )

        def inspected(summary) -> None:
            if self.tabs.indexOf(left_tab) < 0 or self.tabs.indexOf(right_tab) < 0:
                self._merge_input_tabs.clear()
                self.merge_panel.set_busy(False)
                return
            self._merge_input_tabs.clear()
            if summary.many_to_many:
                answer = QMessageBox.question(
                    self,
                    "Many-to-many join detected",
                    "Some BY combinations occur multiple times in both datasets.\n\n"
                    f"Left duplicated keys: {summary.left_duplicate_keys:,}\n"
                    f"Right duplicated keys: {summary.right_duplicate_keys:,}\n"
                    f"Many-to-many keys: {summary.many_to_many_keys:,}\n\n"
                    "The merge may expand the number of records. Continue?",
                    QMessageBox.Yes | QMessageBox.Cancel,
                    QMessageBox.Cancel,
                )
                if answer != QMessageBox.Yes:
                    self.merge_panel.set_busy(False, "Merge cancelled.")
                    return
            execute_merge()

        def failed(message: str, details: str) -> None:
            self._merge_input_tabs.clear()
            self.merge_panel.set_busy(False, "Merge pre-check failed.")
            self._show_error("Merge Datasets Failed", message, details)

        self._submit(
            self.merge_panel,
            lambda _worker: self.merge_engine.inspect(
                left_handle, right_handle, config
            ),
            inspected,
            failed,
        )

    def _run_dataset_compare(
        self, main_tab: DatasetTab, qc_tab: DatasetTab, config
    ) -> None:
        if (
            self.tabs.indexOf(main_tab) < 0
            or self.tabs.indexOf(qc_tab) < 0
            or not main_tab.cache_complete
            or not qc_tab.cache_complete
        ):
            QMessageBox.warning(
                self, "Dataset Compare", "Main and QC must both be fully loaded."
            )
            return
        self.compare_dock.show()
        self.compare_panel.set_busy(True, "Comparing datasets in the background…")
        self._compare_input_tabs = {main_tab, qc_tab}
        main_handle = main_tab.handle
        qc_handle = qc_tab.handle

        def completed(handle: DatasetHandle) -> None:
            self._compare_input_tabs.clear()
            self.compare_panel.set_busy(
                False, f"Created {handle.metadata.row_count:,} result rows."
            )
            tab = self._make_dataset_tab(handle)
            tab.set_advanced_visible(self.compare_panel.advanced.isChecked())
            self._compare_sources[tab] = {
                "Main": (main_tab, main_handle.database_path),
                "QC": (qc_tab, qc_handle.database_path),
            }
            title = (
                f"Compare Result: {main_handle.metadata.name} "
                f"vs {qc_handle.metadata.name}"
            )
            index = self.tabs.addTab(tab, title)
            self.tabs.setCurrentIndex(index)
            tab.start()

        def failed(message: str, details: str) -> None:
            self._compare_input_tabs.clear()
            self.compare_panel.set_busy(False, "Comparison failed.")
            self._show_error("Dataset Compare Failed", message, details)

        self._submit(
            self.compare_panel,
            lambda worker: self.comparer.compare(
                main_handle, qc_handle, config, worker.report
            ),
            completed,
            failed,
        )

    def _recommend_compare_groups(
        self, main_tab: DatasetTab, qc_tab: DatasetTab
    ) -> None:
        if (
            self.tabs.indexOf(main_tab) < 0
            or self.tabs.indexOf(qc_tab) < 0
            or not main_tab.cache_complete
            or not qc_tab.cache_complete
        ):
            return
        self._recommendation_generation += 1
        generation = self._recommendation_generation
        main_handle = main_tab.handle
        qc_handle = qc_tab.handle

        def completed(variables: tuple[str, ...]) -> None:
            if generation != self._recommendation_generation:
                return
            self.compare_panel.apply_group_recommendation(main_tab, qc_tab, variables)

        self._submit(
            self.compare_panel,
            lambda _worker: recommend_group_variables(main_handle, qc_handle, limit=3),
            completed,
            lambda message, details: self._show_error(
                "Group Recommendation Failed", message, details
            ),
        )

    def _set_compare_advanced(self, checked: bool) -> None:
        tab = self.current_dataset_tab()
        if tab is None or tab.handle.kind != "compare":
            return
        tab.set_advanced_visible(checked)
        self.variables_panel.set_dataset(
            tab.handle.metadata, tab.visible_columns, tab.available_columns()
        )
        self._refresh_status(tab)
        self._sync_dataset_actions(tab)

    def _make_dataset_tab(self, handle: DatasetHandle) -> DatasetTab:
        tab = DatasetTab(
            handle,
            self.settings.page_size,
            apply_sas_date_time_formats=self.settings.apply_sas_date_time_formats,
            capabilities=self.capabilities,
        )
        tab.regex_help_requested.connect(self._toggle_regex_help)
        tab.copy_sas_where_requested.connect(
            lambda text, owner=tab: self._copy_sas_where(tab=owner, where_text=text)
        )
        tab.page_requested.connect(
            lambda generation, offset, limit, owner=tab: self._load_page(
                owner, generation, offset, limit
            )
        )
        tab.apply_requested.connect(
            lambda text, owner=tab: self._apply_filter(owner, text)
        )
        tab.clear_requested.connect(lambda owner=tab: self._clear_filter(owner))
        tab.history_requested.connect(lambda owner=tab: self.show_history(owner))
        tab.sort_changed.connect(lambda _sort, owner=tab: self._refresh_status(owner))
        tab.find_requested.connect(
            lambda text, forward, start, generation, owner=tab: self._find_text(
                owner, text, forward, start, generation
            )
        )
        tab.column_filter_requested.connect(
            lambda variable, owner=tab: self._show_column_filter(owner, variable)
        )
        tab.column_encoding_requested.connect(
            lambda variable, encoding, owner=tab: self._change_column_encoding(
                owner, variable, encoding
            )
        )
        if self.capabilities.simple_statistics:
            tab.proc_means_requested.connect(
                lambda variable, owner=tab: self._run_proc_means(owner, variable)
            )
            tab.settings_requested.connect(self.show_settings)
        tab.compare_rows_requested.connect(
            lambda rows, owner=tab: self._compare_rows(owner, rows)
        )
        tab.clear_comparison_requested.connect(self._clear_row_comparison)
        tab.analysis_invalidated.connect(
            lambda owner=tab: self._analysis_invalidated(owner)
        )
        tab.comparison_invalidated.connect(
            lambda owner=tab: self._comparison_invalidated(owner)
        )
        tab.source_navigation_requested.connect(
            lambda row, variable, owner=tab: self._navigate_compare_source(
                owner, row, variable
            )
        )
        if self.capabilities.analysis:
            tab.proc_means_drilldown_requested.connect(
                lambda row, column, display, owner=tab: (
                    self.analysis_controller.drilldown_proc_means(
                        owner, row, column, display
                    )
                )
            )
            tab.proc_means_vertical_drilldown_requested.connect(
                lambda row, column, display, owner=tab: (
                    self.analysis_controller.drilldown_proc_means_vertical(
                        owner, row, column, display
                    )
                )
            )
            tab.baseline_characteristics_drilldown_requested.connect(
                lambda row, column, display, owner=tab: (
                    self.analysis_controller.drilldown_baseline_characteristics(
                        owner, row, column, display
                    )
                )
            )
            tab.shift_table_drilldown_requested.connect(
                lambda row, column, display, owner=tab: (
                    self.analysis_controller.drilldown_shift_table(
                        owner, row, column, display
                    )
                )
            )
            tab.shift_table_header_drilldown_requested.connect(
                lambda column, owner=tab: (
                    self.analysis_controller.drilldown_shift_table_header(owner, column)
                )
            )
            tab.categorical_drilldown_requested.connect(
                lambda row, column, display, owner=tab: (
                    self.analysis_controller.drilldown_categorical(
                        owner, row, column, display
                    )
                )
            )
            tab.rule_based_drilldown_requested.connect(
                lambda row, column, display, owner=tab: (
                    self.analysis_controller.drilldown_rule_based(
                        owner, row, column, display
                    )
                )
            )
            tab.ae_table_drilldown_requested.connect(
                lambda row, column, display, owner=tab: (
                    self.analysis_controller.drilldown_ae_table(
                        owner, row, column, display
                    )
                )
            )
            tab.change_from_baseline_drilldown_requested.connect(
                lambda row, column, display, owner=tab: (
                    self.analysis_controller.drilldown_change_from_baseline(
                        owner, row, column, display
                    )
                )
            )
            tab.efficacy_continuous_drilldown_requested.connect(
                lambda row, column, display, owner=tab: (
                    self.analysis_controller.drilldown_efficacy_continuous(
                        owner, row, column, display
                    )
                )
            )
            tab.efficacy_categorical_drilldown_requested.connect(
                lambda row, column, display, owner=tab: (
                    self.analysis_controller.drilldown_efficacy_categorical(
                        owner, row, column, display
                    )
                )
            )
            tab.efficacy_categorical_header_drilldown_requested.connect(
                lambda column, owner=tab: (
                    self.analysis_controller.drilldown_efficacy_categorical_header(
                        owner, column
                    )
                )
            )
        return tab

    def _toggle_regex_help(self) -> None:
        if self.regex_help_panel.isVisible():
            self.regex_help_panel.hide()
            return
        self.regex_help_panel.show()
        self.regex_help_panel.raise_()
        self.regex_help_panel.activateWindow()

    def _set_apply_sas_date_time_formats(self, enabled: bool) -> None:
        self.settings.apply_sas_date_time_formats = enabled
        self.settings.save()
        for index in range(self.tabs.count()):
            tab = self.tabs.widget(index)
            if isinstance(tab, DatasetTab):
                tab.set_apply_sas_date_time_formats(enabled)

    def _continue_cache(
        self, tab: DatasetTab, when_complete=None, when_failed=None
    ) -> None:
        initial_handle = tab.handle

        def progress_changed(progress: CacheProgress) -> None:
            if self.tabs.indexOf(tab) < 0:
                return
            metadata = replace(
                tab.handle.metadata,
                row_count=max(tab.handle.metadata.row_count, progress.total_rows),
            )
            tab.handle = replace(
                tab.handle,
                metadata=metadata,
                cached_row_count=progress.cached_rows,
                cache_complete=progress.complete,
                total_rows_known=progress.total_rows_known,
            )
            tab.set_cache_state(
                progress.cached_rows,
                progress.total_rows,
                progress.complete,
                progress.total_rows_known,
            )
            self._refresh_status(tab)

        def completed(handle: DatasetHandle) -> None:
            if self.tabs.indexOf(tab) < 0:
                return
            tab.handle = handle
            tab.set_cache_state(
                handle.cached_row_count,
                handle.metadata.row_count,
                True,
                handle.total_rows_known,
            )
            self._sync_active_tab()
            self._refresh_status(tab)
            self._refresh_compare_datasets()
            self._refresh_merge_datasets()
            if when_complete is not None:
                when_complete(handle)

        def failed(message: str, details: str) -> None:
            if when_failed is not None:
                when_failed()
            if self.tabs.indexOf(tab) < 0:
                return
            tab.cache_notice.setVisible(True)
            tab.cache_notice.setText(
                "Background caching stopped. Reload the dataset to try again."
            )
            tab.cache_failed = True
            self._sync_active_tab()
            self._show_error("Dataset Cache Failed", message, details)

        self._submit(
            tab,
            lambda worker: self.reader.continue_cache(
                initial_handle, worker.report, worker.report_data
            ),
            completed,
            failed,
            progress_data=progress_changed,
        )

    def _load_page(
        self, tab: DatasetTab, generation: int, offset: int, limit: int
    ) -> None:
        if self.tabs.indexOf(tab) < 0 or generation != tab.generation:
            return
        handle = tab.handle
        columns = tuple(tab.visible_columns)
        compiled = tab.compiled_filter
        sort = tab.model.sort_spec
        known_count = (
            None if offset == 0 and tab.recount_next else tab.model.filtered_count
        )

        def query(worker: Worker):
            return self.store.query_page(
                handle.database_path,
                handle.metadata,
                columns,
                compiled,
                sort,
                offset,
                limit,
                known_count,
                tab.display_encodings,
                regex_context=self._regex_context_for_worker(worker, compiled),
            )

        def completed(page) -> None:
            if self.tabs.indexOf(tab) < 0 or generation != tab.generation:
                return
            tab.recount_next = False
            displayed_count = page.filtered_count
            if not compiled.sql and sort is None:
                displayed_count = max(
                    displayed_count,
                    tab.handle.metadata.row_count
                    if tab.cache_complete
                    else tab.handle.cached_row_count,
                )
            tab.model.set_page(
                offset,
                page.rows,
                displayed_count,
                page.cell_highlights,
                page.row_warnings,
                page.row_decimal_bases,
                page.source_rows,
            )
            if offset == 0 and tab.pending_history_text:
                self.history.add(tab.handle.source_path, tab.pending_history_text)
                tab.pending_history_text = ""
            self._refresh_status(tab)

        def failed(message: str, details: str) -> None:
            if (
                self._closing
                or self.tabs.indexOf(tab) < 0
                or generation != tab.generation
            ):
                return
            tab.model.load_failed(offset)
            self._show_error("Dataset Query Failed", message, details)

        self._submit(tab, query, completed, failed)

    def _change_column_encoding(
        self, tab: DatasetTab, variable: str, encoding: str
    ) -> None:
        """Queue a session-only column re-decode for this dataset tab."""
        if self.tabs.indexOf(tab) < 0:
            return
        requests = self._pending_column_encoding_requests.setdefault(tab, {})
        requests[variable] = encoding
        self._start_next_column_encoding(tab)

    def _start_next_column_encoding(self, tab: DatasetTab) -> None:
        if self.tabs.indexOf(tab) < 0:
            self._pending_column_encoding_requests.pop(tab, None)
            self._active_column_encoding_tabs.discard(tab)
            return
        if tab in self._active_column_encoding_tabs:
            return
        requests = self._pending_column_encoding_requests.get(tab)
        if not requests:
            self._pending_column_encoding_requests.pop(tab, None)
            return
        variable, encoding = next(iter(requests.items()))
        del requests[variable]
        self._active_column_encoding_tabs.add(tab)
        handle = tab.handle

        if encoding:

            def decode(worker: Worker):
                self.reader.apply_column_encoding_override(
                    handle, variable, encoding, worker.report
                )

            def completed(_result) -> None:
                self._finish_column_encoding(
                    tab, handle, variable, encoding, failed=False
                )

            def failed(message: str, details: str) -> None:
                self._finish_column_encoding(
                    tab,
                    handle,
                    variable,
                    encoding,
                    failed=True,
                    message=message,
                    details=details,
                )

            self._submit(tab, decode, completed, failed)
            return

        def clear(_worker: Worker):
            self.reader.clear_column_encoding_override(handle.database_path, variable)

        def completed(_result) -> None:
            self._finish_column_encoding(tab, handle, variable, encoding, failed=False)

        def failed(message: str, details: str) -> None:
            self._finish_column_encoding(
                tab,
                handle,
                variable,
                encoding,
                failed=True,
                message=message,
                details=details,
            )

        self._submit(tab, clear, completed, failed)

    def _finish_column_encoding(
        self,
        tab: DatasetTab,
        handle: DatasetHandle,
        variable: str,
        encoding: str,
        *,
        failed: bool,
        message: str = "",
        details: str = "",
    ) -> None:
        self._active_column_encoding_tabs.discard(tab)
        if self.tabs.indexOf(tab) < 0:
            self._pending_column_encoding_requests.pop(tab, None)
            return
        if tab.handle is not handle:
            self._start_next_column_encoding(tab)
            return
        if failed:
            if encoding:
                self._show_error(
                    "Column Encoding Failed",
                    f'Column "{variable}" could not be decoded as {encoding}.',
                    details or message,
                )
            else:
                self._show_error(
                    "Column Encoding Reset Failed",
                    f'Could not reset the display encoding for column "{variable}".',
                    details or message,
                )
        else:
            tab.set_display_encoding(variable, encoding or None)
            tab.model.reset_query()
            self._refresh_status(tab)
        self._start_next_column_encoding(tab)

    def _find_text(
        self,
        tab: DatasetTab,
        text: str,
        forward: bool,
        start_row: int,
        generation: int,
    ) -> None:
        if (
            self.tabs.indexOf(tab) < 0
            or generation != tab.generation
            or not tab.cache_complete
            or not tab.visible_columns
        ):
            return
        handle = tab.handle
        columns = tuple(tab.visible_columns)
        compiled = tab.compiled_filter
        sort = tab.model.sort_spec

        def completed(result) -> None:
            if self.tabs.indexOf(tab) >= 0 and generation == tab.generation:
                tab.show_find_result(result)

        self._submit(
            tab,
            lambda worker: self.store.find_text(
                handle.database_path,
                handle.metadata,
                columns,
                compiled,
                sort,
                text,
                start_row,
                forward=forward,
                display_encodings=tab.display_encodings,
                regex_context=self._regex_context_for_worker(worker, compiled),
            ),
            completed,
            lambda message, details: self._show_error("Find Failed", message, details),
        )

    def _navigate_compare_source(
        self, compare_tab: DatasetTab, view_row: int, variable_name: str
    ) -> None:
        sources = self._compare_sources.get(compare_tab)
        if sources is None or self.tabs.indexOf(compare_tab) < 0:
            QMessageBox.information(
                self,
                "Source Navigation",
                "The source dataset link is no longer available for this result.",
            )
            return
        generation = compare_tab.generation

        def completed(target) -> None:
            if (
                target is None
                or generation != compare_tab.generation
                or self.tabs.indexOf(compare_tab) < 0
            ):
                return
            side, source_row = target
            source = sources.get(side)
            if source is None:
                return
            source_tab, original_database = source
            if (
                self.tabs.indexOf(source_tab) < 0
                or source_tab.handle.database_path != original_database
                or source_tab.reload_in_progress
            ):
                QMessageBox.information(
                    self,
                    "Source Navigation",
                    f"The {side} source tab was closed or reloaded after this "
                    "comparison. The viewer will not jump to potentially changed data.",
                )
                return
            source_variable = next(
                (
                    variable.name
                    for variable in source_tab.handle.metadata.variables
                    if variable.name.casefold() == variable_name.casefold()
                ),
                None,
            )
            if source_variable is None:
                QMessageBox.information(
                    self,
                    "Source Navigation",
                    f"{variable_name} does not exist on the {side} side.",
                )
                return
            self._locate_source_observation(
                source_tab, source_row, source_variable, allow_clear_prompt=True
            )

        self._submit(
            compare_tab,
            lambda worker: self.store.compare_navigation_target(
                compare_tab.handle.database_path,
                compare_tab.handle.metadata,
                compare_tab.compiled_filter,
                compare_tab.model.sort_spec,
                view_row,
                compare_tab.display_encodings,
                regex_context=self._regex_context_for_worker(
                    worker, compare_tab.compiled_filter
                ),
            ),
            completed,
            lambda message, details: self._show_error(
                "Source Navigation Failed", message, details
            ),
        )

    def _locate_source_observation(
        self,
        source_tab: DatasetTab,
        source_row: int,
        variable_name: str,
        *,
        allow_clear_prompt: bool,
    ) -> None:
        if self.tabs.indexOf(source_tab) < 0:
            return
        generation = source_tab.generation
        compiled = source_tab.compiled_filter
        sort = source_tab.model.sort_spec

        def completed(view_row: int | None) -> None:
            if self.tabs.indexOf(source_tab) < 0 or generation != source_tab.generation:
                return
            if view_row is None:
                if allow_clear_prompt and compiled.sql:
                    answer = QMessageBox.question(
                        self,
                        "Source Row Is Filtered Out",
                        "The source observation is hidden by the source tab's current "
                        "filter. Clear that filter and locate the observation?",
                    )
                    if answer == QMessageBox.Yes:
                        source_tab.clear_filter()
                        self._refresh_status(source_tab)
                        self._locate_source_observation(
                            source_tab,
                            source_row,
                            variable_name,
                            allow_clear_prompt=False,
                        )
                else:
                    QMessageBox.information(
                        self,
                        "Source Navigation",
                        "The source observation could not be found in the current "
                        "source dataset.",
                    )
                return
            if variable_name not in source_tab.visible_columns:
                source_tab.set_visible_columns(
                    [*source_tab.visible_columns, variable_name]
                )
            self.tabs.setCurrentWidget(source_tab)
            column = source_tab.visible_columns.index(variable_name)
            source_tab.select_position(view_row, column)

        self._submit(
            source_tab,
            lambda worker: self.store.source_row_view_index(
                source_tab.handle.database_path,
                source_tab.handle.metadata,
                compiled,
                sort,
                source_row,
                source_tab.display_encodings,
                regex_context=self._regex_context_for_worker(worker, compiled),
            ),
            completed,
            lambda message, details: self._show_error(
                "Source Navigation Failed", message, details
            ),
        )

    def _apply_filter(self, tab: DatasetTab, where_text: str) -> None:
        if tab.materialized_where or not tab.cache_complete or not tab.visible_columns:
            return
        preserve_column_filters = bool(
            tab.column_filters
            and where_text.strip()
            and not tab.where_editor_is_dirty()
        )
        try:
            compiled = (
                tab.compiled_filter
                if preserve_column_filters
                else FilterEngine(tab.handle.metadata.variables).compile(where_text)
            )
        except ValueError as error:
            QMessageBox.warning(self, "Invalid WHERE Condition", str(error))
            return
        candidate_text = (
            tab.current_where_text() if preserve_column_filters else where_text
        )
        candidate_columns = dict(tab.column_filters) if preserve_column_filters else {}
        self._submit_filter_candidate(
            tab,
            compiled,
            candidate_text,
            candidate_columns,
            add_history=True,
            manual_where_text=(
                tab.applied_where if preserve_column_filters else where_text
            ),
            manual_filter=(
                tab.where_compiled_filter if preserve_column_filters else compiled
            ),
        )

    def _submit_filter_candidate(
        self,
        tab: DatasetTab,
        compiled,
        candidate_text: str,
        candidate_columns: dict,
        *,
        add_history: bool,
        manual_where_text: str | None = None,
        manual_filter: CompiledFilter | None = None,
    ) -> None:
        request_id = self._filter_request_ids.get(tab, 0) + 1
        self._filter_request_ids[tab] = request_id
        generation = tab.generation
        handle = tab.handle
        sort = tab.model.sort_spec
        display_encodings = dict(tab.display_encodings)
        self.task_status.setText("Applying WHERE filter…")

        def completed(page) -> None:
            if (
                self.tabs.indexOf(tab) < 0
                or self._filter_request_ids.get(tab) != request_id
                or tab.generation != generation
            ):
                return
            tab.commit_filter_page(
                compiled,
                candidate_text,
                page,
                add_history=add_history,
                column_filters=candidate_columns,
                manual_where_text=manual_where_text,
                manual_filter=manual_filter,
            )
            if tab.pending_history_text:
                self.history.add(handle.source_path, tab.pending_history_text)
                tab.pending_history_text = ""
            self._refresh_status(tab)

        def failed(message: str, details: str) -> None:
            if (
                self.tabs.indexOf(tab) < 0
                or self._filter_request_ids.get(tab) != request_id
            ):
                return
            self._show_error("Dataset Query Failed", message, details)

        def query_candidate(worker: Worker):
            regex_context = (
                RegexQueryContext.with_timeout(
                    DEFAULT_QUERY_TIMEOUT_SECONDS,
                    cancellation=lambda: worker.cancelled,
                )
                if "sas_prxmatch(" in compiled.sql.casefold()
                else None
            )
            return self.store.query_page(
                handle.database_path,
                handle.metadata,
                tuple(tab.visible_columns),
                compiled,
                sort,
                0,
                self.settings.page_size,
                None,
                display_encodings,
                regex_context=regex_context,
            )

        self._submit(
            tab,
            query_candidate,
            completed,
            failed,
        )

    def _copy_sas_where(
        self,
        *,
        statement: bool = False,
        tab: DatasetTab | None = None,
        where_text: str | None = None,
    ) -> None:
        tab = self.current_dataset_tab() if tab is None else tab
        if tab is None or tab.materialized_where:
            return
        try:
            if where_text is None:
                ast = tab.committed_filter_ast()
            else:
                expression = parse_where(where_text)
                FilterEngine(tab.handle.metadata.variables).compile_expression(
                    expression
                )
                ast = FilterAstSerializer(tab.handle.metadata.variables).serialize(
                    expression
                )
        except ValueError as error:
            self._show_error(
                "Copy SAS WHERE Failed",
                "The current WHERE expression is not valid.",
                str(error),
            )
            return
        if ast is None:
            return
        expression = sas_filter_expression(ast)
        text = f"where {expression};" if statement else expression
        QGuiApplication.clipboard().setText(text)

    def _copy_viewer_where(self) -> None:
        tab = self.current_dataset_tab()
        if tab is None or tab.materialized_where:
            return
        QGuiApplication.clipboard().setText(tab.current_where_text())

    def _clear_filter(self, tab: DatasetTab) -> None:
        if tab.materialized_where or not tab.cache_complete:
            return
        self._apply_filter(tab, "")

    def clear_current_filter(self) -> None:
        tab = self.current_dataset_tab()
        if tab:
            self._clear_filter(tab)

    def _visible_columns_changed(self, columns: list[str]) -> None:
        tab = self.current_dataset_tab()
        if tab:
            tab.set_visible_columns(columns)
            self._refresh_status(tab)
            self._sync_dataset_actions(tab)

    def _locate_variable(self, variable: str) -> None:
        tab = self.current_dataset_tab()
        if tab:
            tab.locate_variable(variable)

    def _locate_comparison_variable(self, variable: str) -> None:
        """Locate a Row Comparison variable without discarding its result."""

        owner = self._comparison_owner
        if owner is not None and self.tabs.indexOf(owner) >= 0:
            self.tabs.setCurrentWidget(owner)
            owner.locate_variable(variable)
            return
        self._locate_variable(variable)

    def _show_column_filter(self, tab: DatasetTab, variable_name: str) -> None:
        if self.tabs.indexOf(tab) < 0 or not tab.cache_complete:
            return
        variable = next(
            (
                item
                for item in tab.handle.metadata.variables
                if item.name == variable_name
            ),
            None,
        )
        if variable is None:
            return
        editor_was_dirty = tab.where_editor_is_dirty()
        editor_text = tab.where_editor.toPlainText()
        promoted_filter = None
        if editor_was_dirty:
            try:
                promoted_filter = FilterEngine(tab.handle.metadata.variables).compile(
                    editor_text
                )
            except ValueError as error:
                QMessageBox.warning(self, "Invalid WHERE Condition", str(error))
                return
        generation = tab.generation
        context_filter = (
            promoted_filter
            if promoted_filter is not None
            else tab.filter_context_without(variable_name)
        )
        self.task_status.setText(f"Loading values for {variable_name}…")

        def completed(values) -> None:
            if (
                self.tabs.indexOf(tab) < 0
                or generation != tab.generation
                or tab is not self.current_dataset_tab()
            ):
                return
            if editor_was_dirty and tab.where_editor.toPlainText() != editor_text:
                self.task_status.setText(
                    "WHERE changed while values were loading; reopen the column filter."
                )
                return
            dialog = ColumnFilterDialog(
                variable,
                values,
                tab.column_filters.get(variable_name),
                self,
            )
            if dialog.exec():
                candidate_columns = (
                    {} if promoted_filter is not None else dict(tab.column_filters)
                )
                if dialog.result_spec is None:
                    candidate_columns.pop(variable_name, None)
                else:
                    candidate_columns[variable_name] = dialog.result_spec
                base_filter = (
                    promoted_filter
                    if promoted_filter is not None
                    else tab.where_compiled_filter
                )
                candidate_filter = combine_filters(
                    base_filter,
                    candidate_columns,
                    tab.handle.metadata.variables,
                )
                manual_text = (
                    editor_text if promoted_filter is not None else tab.applied_where
                )
                candidate_text = compose_where_text(
                    manual_text,
                    candidate_columns,
                    tab.handle.metadata.variables,
                )
                self._submit_filter_candidate(
                    tab,
                    candidate_filter,
                    candidate_text,
                    candidate_columns,
                    add_history=True,
                    manual_where_text=manual_text,
                    manual_filter=base_filter,
                )

        self._submit(
            tab,
            lambda worker: self.store.distinct_values(
                tab.handle.database_path,
                tab.handle.metadata,
                variable_name,
                context_filter,
                display_encodings=tab.display_encodings,
                regex_context=self._regex_context_for_worker(worker, context_filter),
            ),
            completed,
            lambda message, details: self._show_error(
                "Column Filter Failed", message, details
            ),
        )

    def show_settings(self) -> None:
        self._require_analysis_capability("Settings")
        from .settings_dialog import SettingsDialog

        dialog = SettingsDialog(self.settings, self)
        if dialog.exec():
            self.analysis_panel.builder.set_default_statistics(
                self.settings.proc_means_statistics
            )
            self.analysis_panel.proc_means_vertical_builder.set_default_statistics(
                self.settings.proc_means_statistics
            )
            if self._last_statistics_request is not None:
                self._recalculate_statistics()

    def show_proc_means_builder(self) -> None:
        self._require_analysis_capability("PROC MEANS Builder")
        self.analysis_controller.show_proc_means_builder()
        self.analysis_dock.setMinimumWidth(310)
        self.analysis_dock.show()

    def show_table_shell_gallery(self) -> None:
        self._require_analysis_capability("Table Shell Gallery")
        self.analysis_controller.show_table_shell_gallery()

    def show_proc_means_vertical_builder(self) -> None:
        self._require_analysis_capability("PROC MEANS Table Builder")
        self.analysis_controller.show_proc_means_vertical_builder()
        # Keep the vertical Builder to roughly one quarter of the main
        # window.  This is wide enough for the complete form without a
        # horizontal scrollbar, while preserving most of the data-view area.
        compact_width = max(320, min(400, self.width() // 4))
        self.analysis_dock.setMinimumWidth(compact_width)
        self.analysis_dock.resize(compact_width, self.analysis_dock.height())
        self.analysis_dock.show()

    def show_baseline_characteristics_builder(self) -> None:
        self._require_analysis_capability("Baseline Characteristics Builder")
        self.analysis_controller.show_baseline_characteristics_builder()
        # The Builder actions are arranged in two rows so this shell can use a
        # compact dock without forcing the data view to become narrow.
        compact_width = 180
        self.analysis_dock.setMinimumWidth(compact_width)
        self.analysis_dock.resize(compact_width, self.analysis_dock.height())
        self.analysis_dock.show()

    def show_shift_table_builder(self) -> None:
        self._require_analysis_capability("Shift Table Builder")
        self.analysis_controller.show_shift_table_builder()
        compact_width = max(320, min(400, self.width() // 4))
        self.analysis_dock.setMinimumWidth(compact_width)
        self.analysis_dock.resize(compact_width, self.analysis_dock.height())
        self.analysis_dock.show()

    def show_shift_table_two_way_builder(self) -> None:
        self._require_analysis_capability("Shift Table Builder")
        self.analysis_controller.show_shift_table_two_way_builder()
        compact_width = max(320, min(400, self.width() // 4))
        self.analysis_dock.setMinimumWidth(compact_width)
        self.analysis_dock.resize(compact_width, self.analysis_dock.height())
        self.analysis_dock.show()

    def show_categorical_builder(self) -> None:
        self._require_analysis_capability("Categorical Table Builder")
        self.analysis_controller.show_categorical_builder()
        compact_width = 210
        self.analysis_dock.setMinimumWidth(compact_width)
        self.analysis_dock.resize(compact_width, self.analysis_dock.height())
        self.analysis_dock.show()

    def show_rule_based_builder(self) -> None:
        self._require_analysis_capability("Rule-based Table Builder")
        self.analysis_controller.show_rule_based_builder()
        self.analysis_dock.setMinimumWidth(310)
        self.analysis_dock.show()

    def show_ae_table_builder(self) -> None:
        self._require_analysis_capability("AE Table Builder")
        self.analysis_controller.show_ae_table_builder()
        # AE Table is designed for a compact form; keep its initial dock
        # width at roughly two thirds of the standard analysis dock width.
        compact_width = 210
        self.analysis_dock.setMinimumWidth(compact_width)
        self.analysis_dock.resize(compact_width, self.analysis_dock.height())
        self.analysis_dock.show()

    def show_ae_worst_grade_builder(self) -> None:
        self._require_analysis_capability("AE Worst Grade Builder")
        self.analysis_controller.show_ae_worst_grade_builder()
        compact_width = 260
        self.analysis_dock.setMinimumWidth(compact_width)
        self.analysis_dock.resize(compact_width, self.analysis_dock.height())
        self.analysis_dock.show()

    def show_change_from_baseline_builder(self) -> None:
        self._require_analysis_capability("Change from Baseline Builder")
        self.analysis_controller.show_change_from_baseline_builder()
        self.analysis_dock.setMinimumWidth(310)
        self.analysis_dock.show()

    def show_efficacy_continuous_builder(self) -> None:
        self._require_analysis_capability("Efficacy Continuous Builder")
        self.analysis_controller.show_efficacy_continuous_builder()
        compact_width = max(320, min(400, self.width() // 4))
        self.analysis_dock.setMinimumWidth(compact_width)
        self.analysis_dock.resize(compact_width, self.analysis_dock.height())
        self.analysis_dock.show()

    def show_efficacy_categorical_builder(self) -> None:
        self._require_analysis_capability("Efficacy Categorical Builder")
        self.analysis_controller.show_efficacy_categorical_builder()
        compact_width = max(340, min(430, self.width() // 4))
        self.analysis_dock.setMinimumWidth(compact_width)
        self.analysis_dock.resize(compact_width, self.analysis_dock.height())
        self.analysis_dock.show()

    def show_listing_builder(self) -> None:
        self._require_analysis_capability("Listing Generator")
        self.analysis_controller.show_listing_builder()
        self.analysis_dock.setMinimumWidth(310)
        self.analysis_dock.show()

    def _run_proc_means(self, tab: DatasetTab, variable_name: str) -> None:
        self._require_analysis_capability("Simple PROC MEANS")
        from ..statistics import calculate_statistics

        if (
            self.tabs.indexOf(tab) < 0
            or not tab.cache_complete
            or not is_analysis_dataset(tab.handle)
        ):
            return
        variable = next(
            (
                item
                for item in tab.handle.metadata.variables
                if item.name == variable_name
            ),
            None,
        )
        if variable is None or variable.kind != "numeric":
            return
        generation = tab.generation
        compiled = tab.compiled_filter
        confidence = self.settings.proc_means_confidence
        self._last_statistics_request = (tab, variable_name)
        self.analysis_panel.show_statistics_tab()
        self.analysis_dock.show()
        self.analysis_panel.statistics_scope.setText(
            f"Calculating {variable_name} on the current filtered result…"
        )

        def completed(result) -> None:
            if (
                self.tabs.indexOf(tab) < 0
                or generation != tab.generation
                or tab is not self.current_dataset_tab()
            ):
                return
            self._statistics_owner = tab
            self.analysis_panel.show_statistics(
                result,
                self.settings.proc_means_statistics,
                self.settings.proc_means_decimal_offsets,
                tab.filter_description(),
            )

        self._submit(
            tab,
            lambda worker: calculate_statistics(
                tab.handle.database_path,
                tab.handle.metadata,
                variable_name,
                compiled,
                confidence,
                tab.display_encodings,
                self._regex_context_for_worker(worker, compiled),
            ),
            completed,
            lambda message, details: self._show_error(
                "PROC MEANS Failed", message, details
            ),
        )

    def _recalculate_statistics(self) -> None:
        self._require_analysis_capability("Simple PROC MEANS")
        if self._last_statistics_request is None:
            return
        tab, variable = self._last_statistics_request
        if self.tabs.indexOf(tab) >= 0:
            self._run_proc_means(tab, variable)

    def _compare_rows(self, tab: DatasetTab, rows: list[int]) -> None:
        if self.tabs.indexOf(tab) < 0 or not tab.cache_complete:
            return
        if len(rows) < 2 or len(rows) > 20:
            QMessageBox.information(
                self,
                "Compare Rows",
                "Select between 2 and 20 rows. Use Ctrl+click on row headers "
                "to select non-adjacent rows.",
            )
            return
        generation = tab.generation
        compiled = tab.compiled_filter
        sort = tab.model.sort_spec
        if self.capabilities.analysis:
            self.analysis_panel.show_comparison_tab()
            self.analysis_dock.show()
            self.analysis_panel.comparison_scope.setText("Comparing selected rows…")
        else:
            self.row_comparison_dock.show()
            self.row_comparison_panel.scope.setText("Comparing selected rows…")

        def completed(result) -> None:
            if (
                self.tabs.indexOf(tab) < 0
                or generation != tab.generation
                or tab is not self.current_dataset_tab()
            ):
                return
            if self._comparison_owner and self._comparison_owner is not tab:
                self._comparison_owner.clear_comparison_highlights()
            self._comparison_owner = tab
            tab.show_comparison_highlights(
                result.differing_variables,
                tuple(row.view_row for row in result.rows),
            )
            if self.capabilities.analysis:
                self.analysis_panel.show_comparison(result, tab.handle.metadata)
            else:
                self.row_comparison_panel.show_comparison(result, tab.handle.metadata)

        self._submit(
            tab,
            lambda worker: self.store.compare_view_rows(
                tab.handle.database_path,
                tab.handle.metadata,
                compiled,
                sort,
                rows,
                tab.display_encodings,
                regex_context=self._regex_context_for_worker(worker, compiled),
            ),
            completed,
            lambda message, details: self._show_error(
                "Row Comparison Failed", message, details
            ),
        )

    def _clear_row_comparison(self) -> None:
        if self._comparison_owner:
            self._comparison_owner.clear_comparison_highlights()
        self._comparison_owner = None
        if self.capabilities.analysis:
            self.analysis_panel.clear_comparison()
        else:
            self.row_comparison_panel.clear_comparison()

    def _analysis_invalidated(self, tab: DatasetTab) -> None:
        # A filter/reload can make saved view-row highlights unsafe, but the
        # comparison result remains useful until it is replaced or its source
        # dataset is closed.
        tab.clear_comparison_highlights()
        if (
            self.capabilities.analysis
            and tab is self.current_dataset_tab()
            and self._statistics_owner is tab
        ):
            self.analysis_panel.mark_statistics_stale()

    def _comparison_invalidated(self, tab: DatasetTab) -> None:
        # Sorting changes view-row positions.  Clear only the positional
        # highlights; keep the comparison table and its owning dataset.
        tab.clear_comparison_highlights()

    def reload_current(self) -> None:
        tab = self.current_dataset_tab()
        if not tab or tab.reload_in_progress or tab.handle.kind != "sas":
            return
        if self.capabilities.analysis and (
            blocker := self.analysis_controller.tab_reload_blocker(tab)
        ):
            QMessageBox.information(self, blocker.title, blocker.message)
            return
        if tab in self._compare_input_tabs:
            QMessageBox.information(
                self,
                "Dataset Compare Running",
                "This dataset is currently being compared. Wait for the comparison "
                "to finish before reloading it.",
            )
            return
        if tab in self._merge_input_tabs:
            QMessageBox.information(
                self,
                "Merge Running",
                "This dataset is currently used by a Merge. Wait for the merge "
                "to finish before reloading it.",
            )
            return
        source_path = tab.handle.source_path
        old_directory = tab.handle.temporary_path.parent
        preserved_visible = list(tab.visible_columns)
        editor_text = tab.where_editor.toPlainText()
        editor_was_dirty = tab.where_editor_is_dirty()
        applied_where = tab.applied_where
        preserved_column_filters = dict(tab.column_filters)
        self._pending_column_encoding_requests.pop(tab, None)
        tab.reload_in_progress = True
        if self.capabilities.analysis:
            self.analysis_controller.source_reload_started(tab)
        tab.setEnabled(False)
        self._sync_active_tab()
        self.task_status.setText(f"Reloading {source_path.name}…")

        def completed(handle: DatasetHandle) -> None:
            if self.tabs.indexOf(tab) < 0:
                self._remove_dataset_directory(handle.temporary_path.parent)
                return
            known = {variable.name for variable in handle.metadata.variables}
            visible = [name for name in preserved_visible if name in known]
            empty_filter = FilterEngine(handle.metadata.variables).compile("")
            tab.column_filters = {}
            tab.replace_handle(handle, visible, empty_filter)
            tab.where_editor.setPlainText(editor_text)
            tab.applied_where = ""
            tab.reload_in_progress = False
            tab.setEnabled(True)
            self._pending_removals.setdefault(tab, []).append(old_directory)
            self._cleanup_pending(tab)
            self.variables_panel.set_dataset(handle.metadata, visible)
            self._refresh_status(tab)
            self._sync_active_tab()

            def reapply(final_handle: DatasetHandle) -> None:
                try:
                    compiled = FilterEngine(final_handle.metadata.variables).compile(
                        applied_where
                    )
                except ValueError as error:
                    QMessageBox.warning(
                        self,
                        "WHERE Not Reapplied",
                        "The dataset was reloaded, but the previous WHERE condition "
                        f"is no longer valid:\n{error}",
                    )
                else:
                    tab.apply_filter(compiled, applied_where, add_history=False)
                    tab.applied_where = applied_where
                    tab.restore_column_filters(preserved_column_filters)
                    if editor_was_dirty:
                        tab.where_editor.setPlainText(editor_text)
                    self._refresh_status(tab)
                finally:
                    # Always release the Builder's reload lock, including when
                    # the old Dataset WHERE is no longer valid after Reload.
                    if self.capabilities.analysis:
                        self.analysis_controller.source_reload_completed(tab)

            if handle.cache_complete:
                reapply(handle)
            else:
                self._continue_cache(
                    tab,
                    reapply,
                    (
                        lambda: (
                            self.analysis_controller.source_reload_failed(tab)
                            if self.capabilities.analysis
                            else None
                        )
                    ),
                )

        def failed(message: str, details: str) -> None:
            tab.reload_in_progress = False
            if self.capabilities.analysis:
                self.analysis_controller.source_reload_failed(tab)
            tab.setEnabled(True)
            self._sync_active_tab()
            self._show_error("Reload Failed", message, details)

        self._submit(
            tab,
            lambda worker: self.reader.load_initial(source_path, worker.report),
            completed,
            failed,
        )

    def export_current(self) -> None:
        tab = self.current_dataset_tab()
        if not tab or not tab.cache_complete or not self._exportable_columns(tab):
            return
        initial_directory = Path(
            self.settings.last_export_directory or str(tab.handle.source_path.parent)
        )
        suggested = initial_directory / f"{tab.handle.source_path.stem}.csv"
        destination, _filter = QFileDialog.getSaveFileName(
            self, "Export Current View", str(suggested), "CSV files (*.csv)"
        )
        if not destination:
            return
        path = Path(destination)
        if path.suffix.lower() != ".csv":
            path = path.with_suffix(".csv")
        self.settings.last_export_directory = str(path.parent)
        self.settings.save()
        handle = tab.handle
        columns = tuple(tab.visible_columns)
        compiled = tab.compiled_filter
        sort = tab.model.sort_spec

        def completed(row_count: int) -> None:
            self.task_status.setText(f"Exported {row_count:,} rows to {path.name}")
            QMessageBox.information(
                self, "Export Complete", f"Exported {row_count:,} rows to:\n{path}"
            )

        def export(worker: Worker) -> int:
            context = self._regex_context_for_worker(worker, compiled)
            arguments = (
                handle,
                path,
                columns,
                compiled,
                sort,
                worker.report,
                tab.manual_highlights_for_export(),
                tab.display_encodings,
            )
            if context is None:
                return self.exporter.export(*arguments)
            return self.exporter.export(*arguments, regex_context=context)

        self._submit(
            tab,
            export,
            completed,
            lambda message, details: self._show_error(
                "CSV Export Failed", message, details
            ),
        )

    def export_excel_current(self) -> None:
        tab = self.current_dataset_tab()
        if not tab or not tab.cache_complete or not self._exportable_columns(tab):
            return
        initial_directory = Path(
            self.settings.last_export_directory or str(tab.handle.source_path.parent)
        )
        suggested = initial_directory / f"{tab.handle.source_path.stem}.xlsx"
        destination, _filter = QFileDialog.getSaveFileName(
            self, "Export Current View to Excel", str(suggested), "Excel files (*.xlsx)"
        )
        if not destination:
            return
        path = Path(destination)
        if path.suffix.lower() != ".xlsx":
            path = path.with_suffix(".xlsx")
        self.settings.last_export_directory = str(path.parent)
        self.settings.save()
        view = self._excel_export_view(tab)

        def failed(message: str, details: str) -> None:
            self._show_error("Excel Export Failed", message, details)

        def estimated(result: tuple[int, int]) -> None:
            if self.tabs.indexOf(tab) < 0:
                return
            row_count, estimated_bytes = result
            if row_count >= 1_048_576:
                self._show_error(
                    "Excel Export Failed",
                    "Excel supports at most 1,048,575 data rows in one Data sheet.",
                )
                return
            if estimated_bytes > LARGE_EXPORT_BYTES:
                answer = QMessageBox.question(
                    self,
                    "Large Excel Export",
                    f"Estimated export data is {estimated_bytes / 1_000_000:.1f} MB "
                    f"across {row_count:,} rows (estimate, not final XLSX size).\n"
                    "Continue exporting?",
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No,
                )
                if answer != QMessageBox.Yes:
                    return

            def completed(count: int) -> None:
                self.task_status.setText(f"Exported {count:,} rows to {path.name}")
                QMessageBox.information(
                    self, "Export Complete", f"Exported {count:,} rows to:\n{path}"
                )

            def export(worker: Worker) -> int:
                context = self._regex_context_for_worker(worker, view.compiled_filter)
                if context is None:
                    return self.excel_exporter.export(view, path, worker.report)
                return self.excel_exporter.export(
                    view, path, worker.report, regex_context=context
                )

            self._submit(
                tab,
                export,
                completed,
                failed,
            )

        def estimate(worker: Worker):
            context = self._regex_context_for_worker(worker, view.compiled_filter)
            if context is None:
                return self.excel_exporter.estimate_bytes(view)
            return self.excel_exporter.estimate_bytes(view, regex_context=context)

        self._submit(tab, estimate, estimated, failed)

    def export_metadata_current(self) -> None:
        tab = self.current_dataset_tab()
        if not tab or not tab.handle.metadata.variables:
            return
        initial_directory = Path(
            self.settings.last_export_directory or str(tab.handle.source_path.parent)
        )
        suggested = initial_directory / f"{tab.handle.source_path.stem}_metadata.xlsx"
        destination, _filter = QFileDialog.getSaveFileName(
            self,
            "Export Dataset Metadata",
            str(suggested),
            "Excel files (*.xlsx)",
        )
        if not destination:
            return
        path = Path(destination)
        if path.suffix.lower() != ".xlsx":
            path = path.with_suffix(".xlsx")
        self.settings.last_export_directory = str(path.parent)
        self.settings.save()
        view = self._excel_export_view(tab)

        def completed(variable_count: int) -> None:
            self.task_status.setText(
                f"Exported metadata for {variable_count:,} variables to {path.name}"
            )
            QMessageBox.information(
                self,
                "Export Complete",
                f"Exported metadata for {variable_count:,} variables to:\n{path}",
            )

        self._submit(
            tab,
            lambda _worker: self.excel_exporter.export_metadata(view, path),
            completed,
            lambda message, details: self._show_error(
                "Metadata Export Failed", message, details
            ),
        )

    @staticmethod
    def _excel_export_view(tab: DatasetTab) -> ExcelExportView:
        return ExcelExportView(
            handle=tab.handle,
            columns=tuple(tab.visible_columns),
            compiled_filter=tab.compiled_filter,
            sort=tab.model.sort_spec,
            applied_filter_text=tab.current_where_text(),
            manual_highlights=tuple(tab.manual_highlights_for_export().items()),
            comparison_rows=frozenset(tab.model.highlighted_rows),
            comparison_columns=frozenset(tab.model.highlighted_columns),
            display_encodings=dict(tab.display_encodings),
        )

    def show_history(self, tab: DatasetTab | None = None) -> None:
        owner = tab or self.current_dataset_tab()
        dialog = HistoryDialog(
            self.history, owner.handle.source_path if owner else None, self
        )
        if owner:
            dialog.condition_selected.connect(owner.where_editor.setPlainText)
        dialog.exec()

    def close_tab(self, index: int) -> None:
        if index < 0:
            return
        widget = self.tabs.widget(index)
        if widget is self._p21_result_tab:
            self._p21_result_tab = None
        if widget in self._compare_input_tabs:
            QMessageBox.information(
                self,
                "Dataset Compare Running",
                "This dataset is currently being compared. Wait for the comparison "
                "to finish before closing it.",
            )
            return
        if self.capabilities.analysis and (
            blocker := self.analysis_controller.tab_close_blocker(widget)
        ):
            QMessageBox.information(
                self,
                blocker.title,
                blocker.message,
            )
            return
        if widget in self._merge_input_tabs:
            QMessageBox.information(
                self,
                "Merge Running",
                "This dataset is currently used by a Merge. Wait for the merge "
                "to finish before closing it.",
            )
            return
        if (
            isinstance(widget, DatasetTab)
            and widget.handle.kind == "sas"
            and self._p21_host is not None
        ):
            self._p21_host.notify_dataset_status(
                widget.handle.metadata.name,
                available=False,
                message="The dataset was closed in SASDataViewer.",
            )
        self.tabs.removeTab(index)
        for worker in self._workers.get(widget, set()):
            worker.cancel()
        self._pending_column_encoding_requests.pop(widget, None)
        self._active_column_encoding_tabs.discard(widget)
        if isinstance(widget, DatasetTab):
            directories = (
                self.analysis_controller.take_result_release_paths(widget)
                if self.capabilities.analysis
                else ()
            )
            if directories:
                self._pending_directory_releases.setdefault(widget, []).extend(
                    directories
                )
            merge_context = self._merge_sources.pop(widget, None)
            if merge_context is not None:
                self._pending_directory_releases.setdefault(widget, []).extend(
                    (
                        merge_context.left.temporary_path.parent,
                        merge_context.right.temporary_path.parent,
                    )
                )
            self._compare_sources.pop(widget, None)
            if self._comparison_owner is widget:
                self._clear_row_comparison()
            if self.capabilities.analysis and self._statistics_owner is widget:
                self._statistics_owner = None
                self._last_statistics_request = None
                self.analysis_panel.clear_statistics()
            self._pending_removals.setdefault(widget, []).append(
                widget.handle.temporary_path.parent
            )
        self._cleanup_pending(widget)
        widget.deleteLater()
        self._refresh_compare_datasets()
        self._refresh_merge_datasets()
        self._refresh_categorical_sources()
        self._sync_active_tab()

    def _sync_active_tab(self, _index: int | None = None) -> None:
        tab = self.current_dataset_tab()
        if (
            self.capabilities.analysis
            and self._statistics_owner is not None
            and self._statistics_owner is not tab
        ):
            self._statistics_owner = None
            self._last_statistics_request = None
            self.analysis_panel.clear_statistics()
        if self.capabilities.analysis and (
            self._last_statistics_request
            and self._last_statistics_request[0] is not tab
        ):
            self._last_statistics_request = None
        self._sync_dataset_actions(tab)
        self.variables_panel.set_dataset(
            tab.handle.metadata, tab.visible_columns, tab.available_columns()
        ) if tab else self.variables_panel.set_dataset(None)
        if tab and tab.handle.kind == "compare":
            self.compare_panel.set_advanced_checked(tab.advanced_visible)
        self._refresh_compare_datasets()
        self._refresh_merge_datasets()
        self._refresh_categorical_sources()
        self._refresh_status(tab)

    def _sync_dataset_actions(self, tab: DatasetTab | None) -> None:
        enabled = tab is not None
        materialized_where = bool(getattr(tab, "materialized_where", False))
        self.reload_action.setEnabled(
            enabled
            and is_analysis_dataset(tab.handle)
            and not tab.reload_in_progress
            and (tab.cache_complete or tab.cache_failed)
        )
        self.export_action.setEnabled(
            enabled and tab.cache_complete and bool(self._exportable_columns(tab))
        )
        self.export_excel_action.setEnabled(self.export_action.isEnabled())
        self.export_metadata_action.setEnabled(
            enabled and bool(tab.handle.metadata.variables)
        )
        self.clear_action.setEnabled(
            enabled and tab.cache_complete and not materialized_where
        )
        committed_filter_ast = getattr(tab, "committed_filter_ast", None)
        copy_enabled = (
            enabled
            and not materialized_where
            and callable(committed_filter_ast)
            and bool(committed_filter_ast())
        )
        self.copy_sas_expression_action.setEnabled(copy_enabled)
        self.copy_sas_statement_action.setEnabled(copy_enabled)
        copy_sas_button = getattr(tab, "copy_sas_button", None)
        if copy_sas_button is not None:
            copy_sas_button.setEnabled(
                enabled
                and not materialized_where
                and bool(tab.where_editor.toPlainText().strip())
            )
        self.copy_viewer_where_action.setEnabled(
            enabled and not materialized_where and bool(tab.current_where_text())
        )
        self.close_tab_action.setEnabled(self.tabs.count() > 0)
        if self.capabilities.analysis:
            self.open_categorical_long_action.setEnabled(
                tab is not None and tab.handle.kind == "categorical"
            )
            self.open_rule_based_long_action.setEnabled(
                tab is not None and tab.handle.kind == "rule_based"
            )
            self.open_ae_table_long_action.setEnabled(
                tab is not None and tab.handle.kind == "ae_table"
            )
            self.open_change_from_baseline_long_action.setEnabled(
                tab is not None and tab.handle.kind == "change_from_baseline"
            )
            self.open_proc_means_vertical_long_action.setEnabled(
                tab is not None and tab.handle.kind == "proc_means_vertical"
            )
            self.open_baseline_characteristics_long_action.setEnabled(
                tab is not None and tab.handle.kind == "baseline_characteristics"
            )
            self.open_shift_table_long_action.setEnabled(
                tab is not None and tab.handle.kind == "shift_table"
            )

    @staticmethod
    def _exportable_columns(tab: DatasetTab | None) -> list[str]:
        if tab is None:
            return []
        excluded = set(tab.handle.metadata.export_excluded_columns)
        return [column for column in tab.visible_columns if column not in excluded]

    def _refresh_status(self, tab: DatasetTab | None) -> None:
        if not tab:
            self.rows_status.setText("Rows: —")
            self.columns_status.setText("Columns: —")
            self.filter_status.setText("")
            self.source_status.setText("Source: —")
            return
        if tab.cache_complete:
            self.rows_status.setText(
                f"Rows: {tab.model.filtered_count:,} / {tab.handle.metadata.row_count:,}"
            )
        elif not tab.handle.total_rows_known:
            self.rows_status.setText(f"Rows cached: {tab.handle.cached_row_count:,}")
        else:
            self.rows_status.setText(
                f"Rows cached: {tab.handle.cached_row_count:,} / "
                f"{tab.handle.metadata.row_count:,}"
            )
        self.columns_status.setText(f"Columns: {len(tab.visible_columns)}")
        self.filter_status.setText("Filtered" if tab.compiled_filter.sql else "")
        self.filter_status.setProperty("filtered", bool(tab.compiled_filter.sql))
        self.filter_status.style().unpolish(self.filter_status)
        self.filter_status.style().polish(self.filter_status)
        source = tab.handle.display_source or str(tab.handle.source_path)
        self.source_status.setText(f"Source:  {source}")

    def _submit(
        self, owner: QWidget, function, completed, failed, progress_data=None
    ) -> None:
        worker = Worker(function)
        self._workers.setdefault(owner, set()).add(worker)
        worker.signals.progress.connect(self.task_status.setText)
        worker.signals.result.connect(completed)
        worker.signals.error.connect(failed)
        if progress_data is not None:
            worker.signals.progress_data.connect(progress_data)

        def finished() -> None:
            self._workers.get(owner, set()).discard(worker)
            self._cleanup_pending(owner)
            if not any(self._workers.values()):
                self.task_status.clear()

        worker.signals.finished.connect(finished)
        self.pool.start(worker)

    def _cleanup_pending(self, owner: QWidget) -> None:
        if self._workers.get(owner):
            return
        for path in self._pending_removals.pop(owner, []):
            self._remove_dataset_directory(path)
        for path in self._pending_directory_releases.pop(owner, []):
            self._release_directory(path)

    def _retain_directory(self, path: Path) -> None:
        directory = path.resolve()
        self._retained_directories[directory] = (
            self._retained_directories.get(directory, 0) + 1
        )

    def _release_directory(self, path: Path) -> None:
        directory = path.resolve()
        remaining = self._retained_directories.get(directory, 0) - 1
        if remaining > 0:
            self._retained_directories[directory] = remaining
            return
        self._retained_directories.pop(directory, None)
        if directory in self._deferred_directory_removals:
            self._deferred_directory_removals.discard(directory)
            self._remove_dataset_directory(directory)

    def _remove_dataset_directory(self, path: Path) -> None:
        directory = path.resolve()
        if self._retained_directories.get(directory, 0) > 0:
            self._deferred_directory_removals.add(directory)
            return
        try:
            self.temp_manager.remove_dataset(directory)
        except OSError:
            # The session-level cleanup retries after every worker has stopped and at exit.
            pass

    def _show_error(self, title: str, message: str, details: str = "") -> None:
        box = QMessageBox(QMessageBox.Critical, title, message, parent=self)
        if details:
            box.setDetailedText(details)
        box.exec()

    def closeEvent(self, event: QCloseEvent) -> None:
        self._closing = True
        if self._p21_host is not None:
            self._p21_host.shutdown()
        self._remember_navigation_panel_widths()
        for workers in self._workers.values():
            for worker in workers:
                worker.cancel()
        self.task_status.setText(
            "Finishing background work and cleaning temporary files…"
        )
        self.pool.waitForDone(-1)
        try:
            self.temp_manager.cleanup()
        except OSError as error:
            QMessageBox.warning(
                self,
                "Temporary Cleanup",
                f"Some temporary files could not be removed:\n{error}",
            )
        self.settings.folder_panel_visible = self.folder_dock.isVisible()
        self.settings.folder_panel_width = self._folder_panel_width
        self.settings.variables_panel_width = self._variables_panel_width
        self.settings.save()
        event.accept()
