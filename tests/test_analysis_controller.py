from __future__ import annotations

import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

PYSIDE_AVAILABLE = importlib.util.find_spec("PySide6") is not None


@unittest.skipUnless(PYSIDE_AVAILABLE, "PySide6 is not installed")
class AnalysisControllerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication

        cls.application = QApplication.instance() or QApplication([])

    def test_analysis_controller_exposes_separate_module_boundaries(self) -> None:
        from clinical_data_viewer.controllers.analysis import (
            AeTableController,
            CategoricalController,
            EfficacyCategoricalController,
            EfficacyContinuousController,
            ListingController,
            ProcMeansController,
            RuleBasedController,
            ShiftTableController,
        )

        self.assertTrue(
            all(
                cls.name
                for cls in (
                    ListingController,
                    RuleBasedController,
                    AeTableController,
                    ProcMeansController,
                    CategoricalController,
                    ShiftTableController,
                    EfficacyContinuousController,
                    EfficacyCategoricalController,
                )
            )
        )

    def test_rule_based_population_snapshot_requires_population_denominator(
        self,
    ) -> None:
        from clinical_data_viewer.controllers.analysis.rule_based import (
            RuleBasedController,
        )

        def run_generation(denominator_type: str):
            controller = RuleBasedController.__new__(RuleBasedController)
            source_handle = SimpleNamespace(
                temporary_path=Path("/tmp/rule-based-source.sas7bdat")
            )
            population_handle = SimpleNamespace(
                temporary_path=Path("/tmp/rule-based-population.sas7bdat")
            )
            source_tab = Mock()
            source_tab.handle = source_handle
            source_tab.display_encodings = {"TRT": "UTF-8"}
            population_tab = Mock()
            population_tab.handle = population_handle
            population_tab.display_encodings = {"SAFFL": "UTF-8"}
            config = SimpleNamespace(denominator=SimpleNamespace(type=denominator_type))
            builder = Mock()
            host = Mock()
            controller._host = host
            controller._panel = SimpleNamespace(rule_based_builder=builder)
            controller._temp_manager = Mock()
            controller._temp_manager.create_dataset_directory.side_effect = [
                Path("/tmp/rule-based-source-snapshot"),
                Path("/tmp/rule-based-population-snapshot"),
            ]
            controller._rule_based_engine = Mock()
            controller._rule_based_engine.run.return_value = object()
            controller._rule_based_results = {}
            controller._rule_based_context = Mock(
                return_value=(source_tab, population_tab, config)
            )

            with patch(
                "clinical_data_viewer.controllers.analysis.rule_based.freeze_execution_snapshot",
                side_effect=["source-snapshot", "population-snapshot"],
            ) as freeze:
                controller.run_rule_based(object())
                generate = host.submit_analysis_task.call_args.args[1]
                generate(Mock())
            return freeze

        with self.subTest(denominator="same_universe"):
            freeze = run_generation("same_universe")
            self.assertEqual(freeze.call_count, 1)
            self.assertEqual(
                freeze.call_args.args[0].temporary_path.name,
                "rule-based-source.sas7bdat",
            )
        with self.subTest(denominator="nonmissing"):
            freeze = run_generation("nonmissing")
            self.assertEqual(freeze.call_count, 1)
        with self.subTest(denominator="population"):
            freeze = run_generation("population")
            self.assertEqual(freeze.call_count, 2)

    def test_ae_filter_error_names_the_builder_field(self) -> None:
        from clinical_data_viewer.controllers.analysis.ae_table import (
            AeTableController,
        )
        from clinical_data_viewer.domain import VariableMetadata
        from clinical_data_viewer.filter_engine import FilterEngine

        engine = FilterEngine((VariableMetadata("TRTEMFL", kind="character"),))
        with self.assertRaisesRegex(
            ValueError,
            r"^Dataset Filter has an error: Unterminated string literal \(line 1, column 13\)$",
        ):
            AeTableController._compile_filter(engine, 'TRTEMFL = "Y', "Dataset Filter")

        with self.assertRaisesRegex(
            ValueError,
            r"^Population WHERE has an error: Unterminated string literal \(line 1, column 13\)$",
        ):
            AeTableController._compile_filter(
                engine, 'TRTEMFL = "Y', "Population WHERE"
            )

    def test_ae_drilldown_result_preserves_where_display(self) -> None:
        from clinical_data_viewer.controllers.analysis.ae_table import (
            AeTableController,
        )

        controller = AeTableController.__new__(AeTableController)
        controller._host = Mock()
        query_tab = Mock()
        controller._host.create_analysis_result_tab.return_value = query_tab

        controller._show_ae_drilldown_result(
            Mock(),
            "Query: Numerator Records",
            '(SAFFL = "Y") and not missing(USUBJID) and TRT = "A"',
        )

        query_tab.set_where_display.assert_called_once_with(
            '(SAFFL = "Y") and not missing(USUBJID) and TRT = "A"'
        )
        controller._host.show_analysis_result_tab.assert_called_once_with(
            query_tab, "Query: Numerator Records"
        )

    def test_ae_drilldown_builds_one_condition_for_sql_and_display(self) -> None:
        from types import SimpleNamespace
        from unittest.mock import patch

        from clinical_data_viewer.ae_table import AeTableConfig
        from clinical_data_viewer.ae_table.drilldown import AeTableCell
        from clinical_data_viewer.controllers.analysis.ae_table import (
            AeTableController,
            AeTableResultContext,
        )
        from clinical_data_viewer.domain import DatasetMetadata, VariableMetadata

        controller = AeTableController.__new__(AeTableController)
        records = object()
        subjects = object()
        denominator = object()
        dialog = SimpleNamespace(
            exec=Mock(), setWindowTitle=Mock(), selected_button=records
        )
        tab = Mock()
        tab.model.source_row_id.return_value = 4
        source = Mock()
        source.metadata = DatasetMetadata(
            "ADAE",
            0,
            tuple(VariableMetadata(name) for name in ("USUBJID", "TRT", "SOC", "PT")),
        )
        config = AeTableConfig("SOC", "PT", "TRT")
        controller._ae_table_results = {tab: AeTableResultContext(source, None, config)}
        controller._drilldown_dialog = Mock(
            return_value=(dialog, records, subjects, denominator)
        )
        controller._parent_widget = Mock(return_value=None)
        controller._host = Mock()
        controller._host.unique_analysis_tab_title.return_value = "Query"
        condition = SimpleNamespace(row_predicate=object(), derived_subject_scope=None)
        cell = AeTableCell("pt", "GI", "Nausea", "A")

        with (
            patch(
                "clinical_data_viewer.controllers.analysis.ae_table.lookup_ae_cell",
                return_value=cell,
            ),
            patch(
                "clinical_data_viewer.controllers.analysis.ae_table.build_ae_drilldown_condition",
                return_value=condition,
            ) as build_condition,
            patch(
                "clinical_data_viewer.controllers.analysis.ae_table.render_sqlite",
                return_value=("where_sql", ("A",)),
            ) as render_sqlite,
            patch(
                "clinical_data_viewer.controllers.analysis.ae_table.render_display",
                return_value="WHERE text",
            ) as render_display,
        ):
            controller.drilldown_ae_table(tab, 0, "TRT_1", "1 (100.0)")

        build_condition.assert_called_once()
        render_sqlite.assert_called_once_with(condition.row_predicate)
        render_display.assert_called_once_with(condition)
        controller._host.submit_analysis_task.assert_called_once()

    def test_rule_based_drilldown_uses_one_scope_for_query_and_provenance(self) -> None:
        from clinical_data_viewer.controllers.analysis.rule_based import (
            RuleBasedController,
            RuleBasedResultContext,
        )
        from clinical_data_viewer.domain import DatasetMetadata, VariableMetadata
        from clinical_data_viewer.filter_engine import CompiledFilter
        from clinical_data_viewer.rule_based import (
            RuleBasedConfig,
            RuleBasedDenominator,
            RuleBasedRow,
        )

        controller = RuleBasedController.__new__(RuleBasedController)
        source = SimpleNamespace(
            metadata=DatasetMetadata(
                "ADAE",
                1,
                (
                    VariableMetadata("USUBJID"),
                    VariableMetadata("TRT"),
                    VariableMetadata("ITEM"),
                ),
            )
        )
        config = RuleBasedConfig(
            (
                RuleBasedRow(
                    "row_001",
                    "Item X",
                    CompiledFilter('"ITEM" = ?', ("X",)),
                    'ITEM = "X"',
                ),
            ),
            "TRT",
            dataset_filter=CompiledFilter('"SAFFL" = ?', ("Y",)),
            dataset_filter_text='SAFFL = "Y"',
            denominator=RuleBasedDenominator(type="same_universe"),
        )
        result_tab = Mock()
        result_tab.model.source_row_id.return_value = 1
        controller._rule_based_results = {
            result_tab: RuleBasedResultContext(source, None, config)
        }
        controller._host = Mock()
        controller._host.is_open_dataset_tab.return_value = True
        controller._host.unique_analysis_tab_title.return_value = (
            "Query: Numerator Records"
        )
        query_tab = Mock()
        controller._host.create_analysis_result_tab.return_value = query_tab
        query_handle = object()
        controller._rule_based_query_builder = Mock()
        controller._rule_based_query_builder.run.return_value = query_handle

        records = object()
        subjects = object()
        denominator = object()
        dialog = SimpleNamespace(
            exec=Mock(), setWindowTitle=Mock(), selected_button=records
        )
        controller._drilldown_dialog = Mock(
            return_value=(dialog, records, subjects, denominator)
        )

        def submit(_owner, task, completed, _failed):
            task(Mock())
            completed(query_handle)

        controller._host.submit_analysis_task.side_effect = submit

        scope = object()
        with (
            patch(
                "clinical_data_viewer.controllers.analysis.rule_based.lookup_rule_cell",
                return_value=SimpleNamespace(row_id="row_001", treatment="Placebo"),
            ),
            patch(
                "clinical_data_viewer.controllers.analysis.rule_based.build_cell_scope",
                return_value=scope,
            ) as build_scope,
            patch(
                "clinical_data_viewer.controllers.analysis.rule_based.render_scope",
                return_value=CompiledFilter('"SAFFL" = ?', ("Y",)),
            ) as render_sql,
            patch(
                "clinical_data_viewer.controllers.analysis.rule_based.render_scope_display",
                return_value='SAFFL = "Y" AND ITEM = "X" AND TRT = "Placebo"',
            ) as render_display,
        ):
            controller.drilldown_rule_based(result_tab, 0, "TRT_1", "1 (100.0)")
            dialog.selected_button = subjects
            controller._host.unique_analysis_tab_title.return_value = (
                "Query: Numerator Subjects"
            )
            controller.drilldown_rule_based(result_tab, 0, "TRT_1", "1 (100.0)")

        self.assertEqual(build_scope.call_count, 2)
        self.assertEqual(
            [call.args[0] for call in render_sql.call_args_list], [scope, scope]
        )
        self.assertEqual(
            [call.args[0] for call in render_display.call_args_list], [scope, scope]
        )
        query_tab.set_materialized_where_description.assert_any_call(
            'SAFFL = "Y" AND ITEM = "X" AND TRT = "Placebo"'
        )
        query_tab.apply_filter.assert_not_called()
        self.assertEqual(
            controller._host.show_analysis_result_tab.call_args_list,
            [
                call(query_tab, "Query: Numerator Records"),
                call(query_tab, "Query: Numerator Subjects"),
            ],
        )
        self.assertIsNone(
            controller._rule_based_query_builder.run.call_args_list[0].kwargs[
                "subject_id_variable"
            ]
        )
        self.assertEqual(
            controller._rule_based_query_builder.run.call_args_list[1].kwargs[
                "subject_id_variable"
            ],
            "USUBJID",
        )

    def test_proc_means_drilldown_builds_one_condition_for_sql_and_display(
        self,
    ) -> None:
        from types import SimpleNamespace

        from clinical_data_viewer.controllers.analysis.proc_means import (
            ProcMeansController,
            ProcMeansResultContext,
        )
        from clinical_data_viewer.domain import (
            DatasetHandle,
            DatasetMetadata,
            VariableMetadata,
        )
        from clinical_data_viewer.filter_engine import CompiledFilter
        from clinical_data_viewer.proc_means import ProcMeansConfig

        source_metadata = DatasetMetadata(
            "ADLB",
            0,
            (
                VariableMetadata("PARAMCD"),
                VariableMetadata("AVAL", kind="numeric"),
            ),
        )
        source = DatasetHandle(
            Path("/tmp/ADLB.sas7bdat"),
            Path("/tmp/adlb.tmp"),
            Path("/tmp/adlb.sqlite"),
            source_metadata,
        )
        result_metadata = DatasetMetadata(
            "PROC MEANS Result",
            1,
            (
                VariableMetadata("PARAMCD"),
                VariableMetadata("ANALYSIS_VARIABLE"),
                VariableMetadata("MEAN", kind="numeric"),
            ),
            proc_means_analysis_column="ANALYSIS_VARIABLE",
            proc_means_statistic_keys=(("MEAN", "mean"),),
        )
        result = DatasetHandle(
            Path("/tmp/result.query"),
            Path("/tmp/result.tmp"),
            Path("/tmp/result.sqlite"),
            result_metadata,
        )
        controller = ProcMeansController.__new__(ProcMeansController)
        controller._proc_means_results = {
            Mock(): ProcMeansResultContext(
                source, ProcMeansConfig(("AVAL",), ("PARAMCD",))
            )
        }
        tab = next(iter(controller._proc_means_results))
        tab.handle = result
        tab.generation = 0
        tab.compiled_filter = CompiledFilter("", ())
        tab.model = SimpleNamespace(sort_spec=None)
        controller._store = Mock()
        controller._store.view_row_values.return_value = ("ALB", "AVAL")
        controller._proc_means_query_builder = Mock()
        controller._proc_means_query_builder.run.return_value = Mock()
        controller._host = Mock()
        controller._host.set_analysis_task_status = Mock()
        controller._parent_widget = Mock(return_value=None)
        controller._host.submit_analysis_task.side_effect = (
            lambda _owner, build, _completed, _failed: build(
                SimpleNamespace(report=lambda _message: None)
            )
        )
        condition = SimpleNamespace(row_predicate=object())
        with (
            patch(
                "clinical_data_viewer.controllers.analysis.proc_means.build_proc_means_drilldown_condition",
                return_value=condition,
            ) as build_condition,
            patch(
                "clinical_data_viewer.controllers.analysis.proc_means.render_proc_means_drilldown_sqlite",
                return_value=CompiledFilter("where_sql", ("ALB",)),
            ) as render_sqlite,
            patch(
                "clinical_data_viewer.controllers.analysis.proc_means.render_proc_means_drilldown_display",
                return_value="WHERE text",
            ) as render_display,
        ):
            controller.drilldown_proc_means(tab, 0, "MEAN", "1.0")

        build_condition.assert_called_once()
        render_sqlite.assert_called_once_with(condition)
        render_display.assert_called_once_with(condition)
        controller._host.submit_analysis_task.assert_called_once()

    def test_vertical_proc_means_drilldown_builds_one_condition_for_sql_and_display(
        self,
    ) -> None:
        from types import SimpleNamespace

        from clinical_data_viewer.controllers.analysis.proc_means_vertical import (
            ProcMeansVerticalController,
            ProcMeansVerticalResultContext,
        )
        from clinical_data_viewer.domain import (
            DatasetHandle,
            DatasetMetadata,
            VariableMetadata,
        )
        from clinical_data_viewer.filter_engine import CompiledFilter
        from clinical_data_viewer.proc_means_vertical import ProcMeansVerticalConfig
        from clinical_data_viewer.proc_means_vertical.drilldown import (
            ProcMeansVerticalCell,
        )

        source_metadata = DatasetMetadata(
            "ADLB",
            0,
            (
                VariableMetadata("PARAMCD"),
                VariableMetadata("AVAL", kind="numeric"),
            ),
        )
        source = DatasetHandle(
            Path("/tmp/ADLB.sas7bdat"),
            Path("/tmp/adlb.tmp"),
            Path("/tmp/adlb.sqlite"),
            source_metadata,
        )
        result = DatasetHandle(
            Path("/tmp/result.query"),
            Path("/tmp/result.tmp"),
            Path("/tmp/result.sqlite"),
            DatasetMetadata("PROC MEANS Vertical Result", 1, ()),
        )
        tab = Mock()
        tab.handle = result
        tab.generation = 0
        tab.model.source_row_id.return_value = 7
        config = ProcMeansVerticalConfig(
            analysis_variables=("AVAL",), group_variables=("PARAMCD",)
        )
        controller = ProcMeansVerticalController.__new__(ProcMeansVerticalController)
        controller._results = {
            tab: ProcMeansVerticalResultContext(source, None, config)
        }
        controller._query_builder = Mock()
        controller._query_builder.run.return_value = Mock()
        controller._host = Mock()
        controller._host.is_open_dataset_tab.return_value = True
        controller._host.unique_analysis_tab_title.return_value = "Query"
        controller._parent_widget = Mock(return_value=None)
        controller._host.submit_analysis_task.side_effect = (
            lambda _owner, build, completed, _failed: completed(
                build(SimpleNamespace(report=lambda _message: None))
            )
        )
        condition = SimpleNamespace(row_predicate=object())
        cell = ProcMeansVerticalCell("AVAL", "mean", "Mean", ("ALB",))
        with (
            patch(
                "clinical_data_viewer.controllers.analysis.proc_means_vertical.lookup_cell",
                return_value=cell,
            ),
            patch(
                "clinical_data_viewer.controllers.analysis.proc_means_vertical.build_cell_condition",
                return_value=condition,
            ) as build_condition,
            patch(
                "clinical_data_viewer.controllers.analysis.proc_means_vertical.render_proc_means_drilldown_sqlite",
                return_value=CompiledFilter("where_sql", ("ALB",)),
            ) as render_sqlite,
            patch(
                "clinical_data_viewer.controllers.analysis.proc_means_vertical.render_proc_means_drilldown_display",
                return_value="WHERE text",
            ) as render_display,
        ):
            controller.drilldown(tab, 0, "COL1", "1.0")

        build_condition.assert_called_once()
        render_sqlite.assert_called_once_with(condition)
        render_display.assert_called_once_with(condition)
        controller._host.submit_analysis_task.assert_called_once()

    def test_table_shell_gallery_routes_through_main_window_builder_entries(
        self,
    ) -> None:
        from clinical_data_viewer.controllers.analysis_controller import (
            AnalysisController,
        )

        host_routes = {
            name: Mock()
            for name in (
                "show_proc_means_vertical_builder",
                "show_baseline_characteristics_builder",
                "show_change_from_baseline_builder",
                "show_categorical_builder",
                "show_rule_based_builder",
                "show_ae_table_builder",
                "show_ae_worst_grade_builder",
                "show_shift_table_builder",
                "show_shift_table_two_way_builder",
                "show_efficacy_continuous_builder",
                "show_efficacy_categorical_builder",
            )
        }
        controller = AnalysisController.__new__(AnalysisController)
        controller._parent_widget = Mock(return_value=SimpleNamespace(**host_routes))
        controller._table_shell_gallery = Mock()
        controller.proc_means_vertical = Mock()
        controller.baseline_characteristics = Mock()
        controller.change_from_baseline = Mock()
        controller.categorical = Mock()
        controller.rule_based = Mock()
        controller.ae_table = Mock()
        controller.shift_table = Mock()
        controller.efficacy_continuous = Mock()
        controller.efficacy_categorical = Mock()

        routes = {
            "proc_means_vertical": "show_proc_means_vertical_builder",
            "baseline_characteristics": "show_baseline_characteristics_builder",
            "change_from_baseline": "show_change_from_baseline_builder",
            "categorical": "show_categorical_builder",
            "rule_based": "show_rule_based_builder",
            "ae_table": "show_ae_table_builder",
            "ae_table_worst_grade": "show_ae_worst_grade_builder",
            "shift_table": "show_shift_table_builder",
            "shift_table_two_way_overall": "show_shift_table_two_way_builder",
            "efficacy_continuous": "show_efficacy_continuous_builder",
            "efficacy_categorical": "show_efficacy_categorical_builder",
        }
        for key, method_name in routes.items():
            controller._open_table_shell_builder(key)
            host_routes[method_name].assert_called_once_with()
            host_routes[method_name].reset_mock()

        controller._table_shell_gallery.close.assert_called()
        controller.categorical.show_categorical_builder.assert_not_called()

    def test_categorical_propcase_collision_warns_without_blocking_result(self) -> None:
        from clinical_data_viewer.controllers.analysis.categorical import (
            CategoricalController,
        )

        controller = object.__new__(CategoricalController)
        controller._parent_widget = Mock(return_value=None)
        with patch(
            "clinical_data_viewer.controllers.analysis.categorical.QMessageBox.warning"
        ) as warning:
            controller._show_propcase_warnings(
                ('RACE: raw levels HEADACHE, Headache all display as "Headache".',)
            )
        warning.assert_called_once()
        self.assertIn("Calculation continued", warning.call_args.args[2])
        self.assertIn("remain separate", warning.call_args.args[2])

    def test_source_reload_lifecycle_is_forwarded_to_proc_means_module(self) -> None:
        from clinical_data_viewer.controllers.analysis_controller import (
            AnalysisController,
        )

        facade = SimpleNamespace(proc_means=Mock())
        source = object()

        AnalysisController.source_reload_started(facade, source)
        AnalysisController.source_reload_completed(facade, source)
        AnalysisController.source_reload_failed(facade, source)

        facade.proc_means.source_reload_started.assert_called_once_with(source)
        facade.proc_means.source_reload_completed.assert_called_once_with(source)
        facade.proc_means.source_reload_failed.assert_called_once_with(source)

    def test_source_reload_lifecycle_is_forwarded_to_categorical_module(self) -> None:
        from clinical_data_viewer.controllers.analysis_controller import (
            AnalysisController,
        )

        facade = SimpleNamespace(proc_means=Mock(), categorical=Mock())
        source = object()

        AnalysisController.source_reload_started(facade, source)
        AnalysisController.source_reload_completed(facade, source)
        AnalysisController.source_reload_failed(facade, source)

        facade.categorical.source_reload_started.assert_called_once_with(source)
        facade.categorical.source_reload_completed.assert_called_once_with(source)
        facade.categorical.source_reload_failed.assert_called_once_with(source)

    def test_listing_binding_close_blocker_and_result_release_paths(self) -> None:
        """Listing lifecycle state stays in AnalysisController, not MainWindow."""
        from clinical_data_viewer.controllers.analysis import ListingResultContext
        from clinical_data_viewer.controllers.analysis_controller import (
            AnalysisController,
        )
        from clinical_data_viewer.domain import (
            DatasetHandle,
            DatasetMetadata,
            VariableMetadata,
        )
        from clinical_data_viewer.listing import (
            ListingColumn,
            ListingConfig,
            ListingMergeAdsl,
        )
        from clinical_data_viewer.settings import AppSettings
        from clinical_data_viewer.temp_manager import TempManager
        from clinical_data_viewer.ui.analysis_panel import AnalysisPanel
        from clinical_data_viewer.ui.dataset_tab import DatasetTab
        from clinical_data_viewer.ui.listing_builder import ListingBuilderSelection

        class Host:
            def __init__(self, active: DatasetTab, open_tabs: set[DatasetTab]) -> None:
                self.active = active
                self.open_tabs = open_tabs

            def current_dataset_tab(self):
                return self.active

            def is_open_dataset_tab(self, tab):
                return tab in self.open_tabs

            def available_sas_dataset_tabs(self):
                return [(tab, tab.handle.metadata.name) for tab in self.open_tabs]

            def create_analysis_result_tab(self, handle):
                return DatasetTab(handle, 100)

            def show_analysis_result_tab(self, tab, title):
                return None

            def submit_analysis_task(self, owner, function, completed, failed):
                return None

            def retain_analysis_directory(self, path):
                return None

            def show_analysis_error(self, title, message, details=""):
                return None

            def browse_listing_adsl_dataset(self):
                return None

            def browse_rule_based_adsl_dataset(self):
                return None

            def browse_ae_table_adsl_dataset(self):
                return None

            def browse_categorical_adsl_dataset(self):
                return None

            def unique_analysis_tab_title(self, base):
                return base

            def discard_analysis_result(self, handle):
                return None

            def set_analysis_task_status(self, text):
                return None

        def make_tab(root: Path, name: str) -> DatasetTab:
            temporary = root / name
            temporary.mkdir()
            handle = DatasetHandle(
                root / f"{name}.sas7bdat",
                temporary / f"{name}.sas7bdat",
                temporary / "dataset.sqlite",
                DatasetMetadata(
                    name.upper(),
                    1,
                    (
                        VariableMetadata("USUBJID"),
                        VariableMetadata("TRT01A"),
                        VariableMetadata("AETERM"),
                    ),
                ),
                1,
                True,
            )
            return DatasetTab(handle, 100)

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, other, adsl, result = (
                make_tab(root, "adae"),
                make_tab(root, "adlb"),
                make_tab(root, "adsl"),
                make_tab(root, "listing-result"),
            )
            host = Host(source, {source, other, adsl, result})
            panel = AnalysisPanel()
            controller = AnalysisController(
                host, panel, TempManager(root / "temp"), AppSettings()
            )

            controller.show_listing_builder()
            self.assertIsNone(controller.listing_source)
            panel.listing_builder.source_selector.combo.setCurrentIndex(
                panel.listing_builder.source_selector.combo.findData(source)
            )
            host.active = other
            controller.show_listing_builder()
            self.assertIs(controller.listing_source, source)
            self.assertEqual(
                panel.listing_builder.source_label.text(),
                "Source: " + str(source.handle.source_path),
            )
            context = controller.listing._listing_context(
                ListingBuilderSelection(
                    "",
                    (ListingColumn("USUBJID", "USUBJID"),),
                    ListingMergeAdsl(),
                    None,
                )
            )
            self.assertIsNotNone(context)
            self.assertIs(context[0], source)

            controller.listing._listing_input_tabs.add(source)
            blocker = controller.tab_close_blocker(source)
            self.assertIsNotNone(blocker)
            self.assertEqual(blocker.title, "Listing Running")
            controller.listing._listing_input_tabs.clear()

            controller.listing._listing_results[result] = ListingResultContext(
                source.handle, adsl.handle, ListingConfig(())
            )
            self.assertEqual(
                set(controller.take_result_release_paths(result)),
                {
                    source.handle.temporary_path.parent,
                    adsl.handle.temporary_path.parent,
                },
            )
            self.assertEqual(controller.take_result_release_paths(result), ())

            panel.listing_builder.clear()
            self.assertIsNone(controller.listing_source)
            panel.deleteLater()

    def test_rule_based_binding_close_blocker_and_result_release_paths(self) -> None:
        """Rule-based lifecycle state is owned by AnalysisController."""
        from clinical_data_viewer.controllers.analysis import RuleBasedResultContext
        from clinical_data_viewer.controllers.analysis_controller import (
            AnalysisController,
        )
        from clinical_data_viewer.domain import (
            DatasetHandle,
            DatasetMetadata,
            VariableMetadata,
        )
        from clinical_data_viewer.rule_based import RuleBasedConfig, RuleBasedRow
        from clinical_data_viewer.rule_based.execution import RuleBasedExecutionSnapshot
        from clinical_data_viewer.settings import AppSettings
        from clinical_data_viewer.temp_manager import TempManager
        from clinical_data_viewer.ui.analysis_panel import AnalysisPanel
        from clinical_data_viewer.ui.dataset_tab import DatasetTab

        class Host:
            def __init__(self, active, open_tabs):
                self.active = active
                self.open_tabs = open_tabs

            def current_dataset_tab(self):
                return self.active

            def is_open_dataset_tab(self, tab):
                return tab in self.open_tabs

            def available_sas_dataset_tabs(self):
                return [(tab, tab.handle.metadata.name) for tab in self.open_tabs]

            def create_analysis_result_tab(self, handle):
                return DatasetTab(handle, 100)

            def show_analysis_result_tab(self, tab, title):
                return None

            def submit_analysis_task(self, owner, function, completed, failed):
                return None

            def retain_analysis_directory(self, path):
                return None

            def show_analysis_error(self, title, message, details=""):
                return None

            def browse_listing_adsl_dataset(self):
                return None

            def browse_rule_based_adsl_dataset(self):
                return None

            def browse_ae_table_adsl_dataset(self):
                return None

            def browse_categorical_adsl_dataset(self):
                return None

            def unique_analysis_tab_title(self, base):
                return base

            def discard_analysis_result(self, handle):
                return None

            def set_analysis_task_status(self, text):
                return None

        def make_tab(root: Path, name: str) -> DatasetTab:
            temporary = root / name
            temporary.mkdir()
            handle = DatasetHandle(
                root / f"{name}.sas7bdat",
                temporary / f"{name}.sas7bdat",
                temporary / "dataset.sqlite",
                DatasetMetadata(
                    name.upper(),
                    1,
                    (
                        VariableMetadata("USUBJID"),
                        VariableMetadata("TRT01A"),
                    ),
                ),
                1,
                True,
            )
            return DatasetTab(handle, 100)

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, other, adsl, result = (
                make_tab(root, "adae"),
                make_tab(root, "adlb"),
                make_tab(root, "adsl"),
                make_tab(root, "rule-result"),
            )
            host = Host(source, {source, other, adsl, result})
            panel = AnalysisPanel()
            controller = AnalysisController(
                host, panel, TempManager(root / "temp"), AppSettings()
            )

            controller.show_rule_based_builder()
            self.assertIsNone(controller.rule_based_source)
            panel.rule_based_builder.source_selector.combo.setCurrentIndex(
                panel.rule_based_builder.source_selector.combo.findData(source)
            )
            host.active = other
            controller.show_rule_based_builder()
            self.assertIs(controller.rule_based_source, source)
            self.assertEqual(
                panel.rule_based_builder.source_label.text(),
                "Source: " + str(source.handle.source_path),
            )

            controller.rule_based._rule_based_input_tabs.add(source)
            blocker = controller.tab_close_blocker(source)
            self.assertIsNotNone(blocker)
            self.assertEqual(blocker.title, "Rule-based Table Running")
            controller.rule_based._rule_based_input_tabs.clear()

            controller.rule_based._rule_based_results[result] = RuleBasedResultContext(
                source.handle,
                adsl.handle,
                RuleBasedConfig((RuleBasedRow("row_001", "Any AE"),), "TRT01A"),
            )
            self.assertEqual(
                set(controller.take_result_release_paths(result)),
                {
                    source.handle.temporary_path.parent,
                    adsl.handle.temporary_path.parent,
                },
            )
            self.assertEqual(controller.take_result_release_paths(result), ())

            snapshot_directory = root / "rule-based-snapshot"
            snapshot_directory.mkdir()
            snapshot = RuleBasedExecutionSnapshot(
                source.handle.database_path,
                source.handle.temporary_path,
                snapshot_directory / "rule_based_execution_snapshot.sqlite",
                (("TRT01A", "UTF-8"),),
            )
            controller.rule_based._rule_based_results[result] = RuleBasedResultContext(
                source.handle,
                adsl.handle,
                RuleBasedConfig((RuleBasedRow("row_001", "Any AE"),), "TRT01A"),
                snapshot,
                None,
            )
            self.assertEqual(
                set(controller.take_result_release_paths(result)),
                {
                    source.handle.temporary_path.parent,
                    adsl.handle.temporary_path.parent,
                    snapshot_directory,
                },
            )

            panel.rule_based_builder.clear()
            self.assertIsNone(controller.rule_based_source)
            panel.deleteLater()

    def test_categorical_binding_close_blocker_and_result_release_paths(self) -> None:
        """Categorical lifecycle state is owned by its module controller."""
        from clinical_data_viewer.categorical import CategoricalConfig, CategoricalItem
        from clinical_data_viewer.controllers.analysis import CategoricalResultContext
        from clinical_data_viewer.controllers.analysis_controller import (
            AnalysisController,
        )
        from clinical_data_viewer.domain import (
            DatasetHandle,
            DatasetMetadata,
            VariableMetadata,
        )
        from clinical_data_viewer.settings import AppSettings
        from clinical_data_viewer.temp_manager import TempManager
        from clinical_data_viewer.ui.analysis_panel import AnalysisPanel
        from clinical_data_viewer.ui.dataset_tab import DatasetTab

        class Host:
            def __init__(self, active, open_tabs):
                self.active = active
                self.open_tabs = open_tabs

            def current_dataset_tab(self):
                return self.active

            def is_open_dataset_tab(self, tab):
                return tab in self.open_tabs

            def available_sas_dataset_tabs(self):
                return [(tab, tab.handle.metadata.name) for tab in self.open_tabs]

            def create_analysis_result_tab(self, handle):
                return DatasetTab(handle, 100)

            def show_analysis_result_tab(self, tab, title):
                return None

            def submit_analysis_task(self, owner, function, completed, failed):
                return None

            def retain_analysis_directory(self, path):
                return None

            def show_analysis_error(self, title, message, details=""):
                return None

            def browse_listing_adsl_dataset(self):
                return None

            def browse_rule_based_adsl_dataset(self):
                return None

            def browse_ae_table_adsl_dataset(self):
                return None

            def browse_categorical_adsl_dataset(self):
                return None

            def unique_analysis_tab_title(self, base):
                return base

            def discard_analysis_result(self, handle):
                return None

            def set_analysis_task_status(self, text):
                return None

        def make_tab(root: Path, name: str) -> DatasetTab:
            temporary = root / name
            temporary.mkdir()
            return DatasetTab(
                DatasetHandle(
                    root / f"{name}.sas7bdat",
                    temporary / f"{name}.sas7bdat",
                    temporary / "dataset.sqlite",
                    DatasetMetadata(
                        name.upper(),
                        1,
                        (
                            VariableMetadata("USUBJID"),
                            VariableMetadata("TRT01A"),
                            VariableMetadata("RACE"),
                        ),
                    ),
                    1,
                    True,
                ),
                100,
            )

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, other, adsl, result = (
                make_tab(root, "adae"),
                make_tab(root, "adlb"),
                make_tab(root, "adsl"),
                make_tab(root, "categorical-result"),
            )
            host = Host(source, {source, other, adsl, result})
            panel = AnalysisPanel()
            controller = AnalysisController(
                host, panel, TempManager(root / "temp"), AppSettings()
            )

            controller.show_categorical_builder()
            self.assertIsNone(controller.categorical_source)
            panel.categorical_builder.source_selector.combo.setCurrentIndex(
                panel.categorical_builder.source_selector.combo.findData(source)
            )
            host.active = other
            controller.show_categorical_builder()
            self.assertIs(controller.categorical_source, source)
            self.assertEqual(
                panel.categorical_builder.source_label.text(),
                "Source: " + str(source.handle.source_path),
            )

            controller.categorical._categorical_input_tabs.add(source)
            blocker = controller.tab_close_blocker(source)
            self.assertIsNotNone(blocker)
            self.assertEqual(blocker.title, "Categorical Table Running")
            controller.categorical._categorical_input_tabs.clear()

            controller.categorical._categorical_results[result] = (
                CategoricalResultContext(
                    source.handle,
                    adsl.handle,
                    CategoricalConfig((CategoricalItem("RACE"),), "TRT01A", "USUBJID"),
                )
            )
            self.assertEqual(
                set(controller.take_result_release_paths(result)),
                {
                    source.handle.temporary_path.parent,
                    adsl.handle.temporary_path.parent,
                },
            )
            self.assertEqual(controller.take_result_release_paths(result), ())

            panel.categorical_builder.clear()
            self.assertIsNone(controller.categorical_source)
            panel.deleteLater()

    def test_ae_table_binding_close_blocker_and_result_release_paths(self) -> None:
        """AE Table lifecycle state is owned by AnalysisController."""
        from clinical_data_viewer.ae_table import AeTableConfig
        from clinical_data_viewer.controllers.analysis import AeTableResultContext
        from clinical_data_viewer.controllers.analysis_controller import (
            AnalysisController,
        )
        from clinical_data_viewer.domain import (
            DatasetHandle,
            DatasetMetadata,
            VariableMetadata,
        )
        from clinical_data_viewer.settings import AppSettings
        from clinical_data_viewer.temp_manager import TempManager
        from clinical_data_viewer.ui.analysis_panel import AnalysisPanel
        from clinical_data_viewer.ui.dataset_tab import DatasetTab

        class Host:
            def __init__(self, active, open_tabs):
                self.active = active
                self.open_tabs = open_tabs

            def current_dataset_tab(self):
                return self.active

            def is_open_dataset_tab(self, tab):
                return tab in self.open_tabs

            def available_sas_dataset_tabs(self):
                return [(tab, tab.handle.metadata.name) for tab in self.open_tabs]

            def create_analysis_result_tab(self, handle):
                return DatasetTab(handle, 100)

            def show_analysis_result_tab(self, tab, title):
                return None

            def submit_analysis_task(self, owner, function, completed, failed):
                return None

            def retain_analysis_directory(self, path):
                return None

            def show_analysis_error(self, title, message, details=""):
                return None

            def browse_listing_adsl_dataset(self):
                return None

            def browse_rule_based_adsl_dataset(self):
                return None

            def browse_ae_table_adsl_dataset(self):
                return None

            def browse_categorical_adsl_dataset(self):
                return None

            def unique_analysis_tab_title(self, base):
                return base

            def discard_analysis_result(self, handle):
                return None

            def set_analysis_task_status(self, text):
                return None

        def make_tab(root: Path, name: str) -> DatasetTab:
            temporary = root / name
            temporary.mkdir()
            handle = DatasetHandle(
                root / f"{name}.sas7bdat",
                temporary / f"{name}.sas7bdat",
                temporary / "dataset.sqlite",
                DatasetMetadata(
                    name.upper(),
                    1,
                    (
                        VariableMetadata("USUBJID"),
                        VariableMetadata("TRT01A"),
                        VariableMetadata("AEBODSYS"),
                        VariableMetadata("AEDECOD"),
                    ),
                ),
                1,
                True,
            )
            return DatasetTab(handle, 100)

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, other, adsl, result = (
                make_tab(root, "adae"),
                make_tab(root, "adlb"),
                make_tab(root, "adsl"),
                make_tab(root, "ae-result"),
            )
            host = Host(source, {source, other, adsl, result})
            panel = AnalysisPanel()
            controller = AnalysisController(
                host, panel, TempManager(root / "temp"), AppSettings()
            )

            controller.show_ae_table_builder()
            self.assertIsNone(controller.ae_table_source)
            panel.ae_table_builder.source_selector.combo.setCurrentIndex(
                panel.ae_table_builder.source_selector.combo.findData(source)
            )
            host.active = other
            controller.show_ae_table_builder()
            self.assertIs(controller.ae_table_source, source)
            self.assertEqual(
                panel.ae_table_builder.source_label.text(),
                "Source: " + str(source.handle.source_path),
            )

            controller.ae_table._ae_table_input_tabs.add(source)
            blocker = controller.tab_close_blocker(source)
            self.assertIsNotNone(blocker)
            self.assertEqual(blocker.title, "AE Table Running")
            controller.ae_table._ae_table_input_tabs.clear()

            controller.ae_table._ae_table_results[result] = AeTableResultContext(
                source.handle,
                adsl.handle,
                AeTableConfig("AEBODSYS", "AEDECOD", "TRT01A"),
            )
            self.assertEqual(
                set(controller.take_result_release_paths(result)),
                {
                    source.handle.temporary_path.parent,
                    adsl.handle.temporary_path.parent,
                },
            )
            self.assertEqual(controller.take_result_release_paths(result), ())

            panel.ae_table_builder.clear()
            self.assertIsNone(controller.ae_table_source)
            panel.deleteLater()

    def test_proc_means_binding_close_blocker_and_result_release_paths(self) -> None:
        """PROC MEANS Builder lifecycle state is owned by its module controller."""
        from clinical_data_viewer.controllers.analysis import ProcMeansResultContext
        from clinical_data_viewer.controllers.analysis_controller import (
            AnalysisController,
        )
        from clinical_data_viewer.domain import (
            DatasetHandle,
            DatasetMetadata,
            VariableMetadata,
        )
        from clinical_data_viewer.proc_means import ProcMeansConfig
        from clinical_data_viewer.settings import AppSettings
        from clinical_data_viewer.temp_manager import TempManager
        from clinical_data_viewer.ui.analysis_panel import AnalysisPanel
        from clinical_data_viewer.ui.dataset_tab import DatasetTab

        class Host:
            def __init__(self, active, open_tabs):
                self.active = active
                self.open_tabs = open_tabs

            def current_dataset_tab(self):
                return self.active

            def is_open_dataset_tab(self, tab):
                return tab in self.open_tabs

            def available_sas_dataset_tabs(self):
                return [(tab, tab.handle.metadata.name) for tab in self.open_tabs]

            def create_analysis_result_tab(self, handle):
                return DatasetTab(handle, 100)

            def show_analysis_result_tab(self, tab, title):
                return None

            def submit_analysis_task(self, owner, function, completed, failed):
                return None

            def retain_analysis_directory(self, path):
                return None

            def show_analysis_error(self, title, message, details=""):
                return None

            def browse_listing_adsl_dataset(self):
                return None

            def browse_rule_based_adsl_dataset(self):
                return None

            def browse_ae_table_adsl_dataset(self):
                return None

            def browse_categorical_adsl_dataset(self):
                return None

            def unique_analysis_tab_title(self, base):
                return base

            def discard_analysis_result(self, handle):
                return None

            def set_analysis_task_status(self, text):
                return None

            def show_proc_means_query_result(self, *args):
                return None

        def make_tab(root: Path, name: str) -> DatasetTab:
            temporary = root / name
            temporary.mkdir()
            handle = DatasetHandle(
                root / f"{name}.sas7bdat",
                temporary / f"{name}.sas7bdat",
                temporary / "dataset.sqlite",
                DatasetMetadata(
                    name.upper(),
                    1,
                    (
                        VariableMetadata("USUBJID"),
                        VariableMetadata("AVAL", kind="numeric"),
                    ),
                ),
                1,
                True,
            )
            return DatasetTab(handle, 100)

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, other, result = (
                make_tab(root, "adlb"),
                make_tab(root, "adae"),
                make_tab(root, "proc-result"),
            )
            host = Host(source, {source, other, result})
            panel = AnalysisPanel()
            controller = AnalysisController(
                host, panel, TempManager(root / "temp"), AppSettings()
            )

            controller.show_proc_means_builder()
            self.assertIsNone(controller.proc_means_source)
            panel.builder.source_selector.combo.setCurrentIndex(
                panel.builder.source_selector.combo.findData(source)
            )
            host.active = other
            controller.show_proc_means_builder()
            self.assertIs(controller.proc_means_source, source)
            self.assertEqual(
                panel.builder.source_label.text(),
                "Source: " + str(source.handle.source_path),
            )

            controller.proc_means._proc_means_input_tabs.add(source)
            blocker = controller.tab_close_blocker(source)
            self.assertIsNotNone(blocker)
            self.assertEqual(blocker.title, "PROC MEANS Running")
            reload_blocker = controller.tab_reload_blocker(source)
            self.assertIsNotNone(reload_blocker)
            self.assertIn("before reloading it", reload_blocker.message)
            self.assertNotIn("before closing it", reload_blocker.message)
            controller.proc_means._proc_means_input_tabs.clear()

            controller.proc_means._proc_means_results[result] = ProcMeansResultContext(
                source.handle, ProcMeansConfig(("AVAL",))
            )
            self.assertEqual(
                controller.take_result_release_paths(result),
                (source.handle.temporary_path.parent,),
            )
            self.assertEqual(controller.take_result_release_paths(result), ())

            panel.builder.clear()
            self.assertIsNone(controller.proc_means_source)
            panel.deleteLater()

    def test_proc_means_drilldown_without_context_reports_unavailable(self) -> None:
        """A stale result tab explains why its PROC MEANS drill-down cannot run."""
        from clinical_data_viewer.controllers.analysis_controller import (
            AnalysisController,
        )
        from clinical_data_viewer.domain import (
            DatasetHandle,
            DatasetMetadata,
            VariableMetadata,
        )
        from clinical_data_viewer.settings import AppSettings
        from clinical_data_viewer.temp_manager import TempManager
        from clinical_data_viewer.ui.analysis_panel import AnalysisPanel
        from clinical_data_viewer.ui.dataset_tab import DatasetTab

        class Host:
            browse_listing_adsl_dataset = staticmethod(lambda: None)
            browse_rule_based_adsl_dataset = staticmethod(lambda: None)
            browse_ae_table_adsl_dataset = staticmethod(lambda: None)
            browse_categorical_adsl_dataset = staticmethod(lambda: None)

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            handle = DatasetHandle(
                root / "result.query",
                root / "result.tmp",
                root / "dataset.sqlite",
                DatasetMetadata(
                    "PROC MEANS Result",
                    1,
                    (
                        VariableMetadata("ANALYSIS_VARIABLE"),
                        VariableMetadata("MEAN", kind="numeric"),
                    ),
                    proc_means_analysis_column="ANALYSIS_VARIABLE",
                    proc_means_statistic_keys=(("MEAN", "mean"),),
                ),
                1,
                True,
                kind="proc_means",
            )
            panel = AnalysisPanel()
            controller = AnalysisController(
                Host(), panel, TempManager(root / "temp"), AppSettings()
            )
            tab = DatasetTab(handle, 100)
            with patch(
                "clinical_data_viewer.controllers.analysis.proc_means.QMessageBox.information"
            ) as information:
                controller.proc_means.drilldown_proc_means(tab, 0, "MEAN", "1.0")

            information.assert_called_once()
            self.assertIn("unavailable", information.call_args.args[2].lower())
            tab.deleteLater()
            panel.deleteLater()


if __name__ == "__main__":
    unittest.main()
