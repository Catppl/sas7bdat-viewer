from __future__ import annotations

import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from clinical_data_viewer.categorical.drilldown import CategoricalQueryBuilder
from clinical_data_viewer.domain import DatasetHandle, DatasetMetadata, VariableMetadata
from clinical_data_viewer.filter_engine import FilterEngine
from clinical_data_viewer.rule_based import (
    MissingTreatmentError,
    RuleBasedConfig,
    RuleBasedDenominator,
    RuleBasedEngine,
    RuleBasedLongResultBuilder,
    RuleBasedRow,
)
from clinical_data_viewer.rule_based.drilldown import (
    build_cell_filter,
    build_cell_scope,
    build_population_cell_filter,
    lookup_cell,
)
from clinical_data_viewer.rule_based.execution import freeze_execution_snapshot
from clinical_data_viewer.rule_based.scope import (
    build_missing_treatment_scope,
    build_treatment_resolution_scope,
    render_scope,
    render_scope_display,
)
from clinical_data_viewer.temp_manager import TempManager

SOURCE_VARIABLES = (
    VariableMetadata("USUBJID"),
    VariableMetadata("TRT"),
    VariableMetadata("ITEM"),
    VariableMetadata("AVAL", kind="numeric"),
)
ADSL_VARIABLES = (
    VariableMetadata("USUBJID"),
    VariableMetadata("TRT"),
    VariableMetadata("SAFFL"),
)


def make_handle(
    root: Path,
    name: str,
    variables: tuple[VariableMetadata, ...],
    rows: tuple[tuple[object, ...], ...],
) -> DatasetHandle:
    directory = root / name
    directory.mkdir()
    database = directory / "dataset.sqlite"
    definitions = ", ".join(
        f'"{variable.name}" {"REAL" if variable.kind == "numeric" else "TEXT"}'
        for variable in variables
    )
    columns = ", ".join(f'"{variable.name}"' for variable in variables)
    with closing(sqlite3.connect(database)) as connection:
        connection.execute(
            f"CREATE TABLE dataset (_source_row INTEGER PRIMARY KEY, {definitions})"
        )
        connection.executemany(
            f"INSERT INTO dataset ({columns}) VALUES ({', '.join('?' for _ in variables)})",
            rows,
        )
        connection.execute(
            "CREATE TABLE cache_info (cached_rows INTEGER, total_rows INTEGER, complete INTEGER)"
        )
        connection.execute(
            "INSERT INTO cache_info VALUES (?, ?, 1)", (len(rows), len(rows))
        )
        connection.commit()
    source_path = root / f"{name}.sas7bdat"
    source_path.touch()
    return DatasetHandle(
        source_path,
        directory / source_path.name,
        database,
        DatasetMetadata(name.upper(), len(rows), variables),
        len(rows),
        True,
    )


def add_display_overrides(
    handle: DatasetHandle, rows: tuple[tuple[int, str, str, str], ...]
) -> None:
    with closing(sqlite3.connect(handle.database_path)) as connection:
        connection.execute(
            "CREATE TABLE display_encoding_overrides ("
            "_source_row INTEGER NOT NULL, variable TEXT NOT NULL, "
            "value TEXT, encoding TEXT NOT NULL, "
            "PRIMARY KEY (_source_row, variable))"
        )
        connection.executemany(
            "INSERT INTO display_encoding_overrides "
            "(_source_row, variable, value, encoding) VALUES (?, ?, ?, ?)",
            rows,
        )
        connection.commit()


class RuleBasedEngineTests(unittest.TestCase):
    def _config(
        self, source: DatasetHandle, denominator: RuleBasedDenominator
    ) -> RuleBasedConfig:
        dataset_filter = FilterEngine(SOURCE_VARIABLES).compile('ITEM = "X"')
        row_filter = FilterEngine(SOURCE_VARIABLES).compile("AVAL > 0")
        return RuleBasedConfig(
            (RuleBasedRow("row_001", "Item X", row_filter, "AVAL > 0", 0),),
            "TRT",
            "USUBJID",
            dataset_filter,
            'ITEM = "X"',
            denominator,
            True,
            1,
        )

    def test_same_universe_counts_distinct_subjects_and_long_result(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = make_handle(
                root,
                "adae",
                SOURCE_VARIABLES,
                (
                    ("S1", "A", "X", 1.0),
                    ("S1", "A", "X", 2.0),
                    ("S2", "A", "X", None),
                    ("S3", "B", "X", 3.0),
                    ("S4", "B", "Y", 4.0),
                ),
            )
            config = self._config(source, RuleBasedDenominator(type="same_universe"))
            result = RuleBasedEngine(TempManager(root / "temp")).run(source, config)
            with closing(sqlite3.connect(result.database_path)) as connection:
                row = connection.execute(
                    'SELECT "TRT_1", "TRT_2", "TOTAL" FROM dataset'
                ).fetchone()
                result_row = connection.execute(
                    'SELECT _source_row FROM dataset WHERE "ITEM" = ?',
                    ("Item X",),
                ).fetchone()[0]
                long_row = connection.execute(
                    "SELECT freq, denom, pct FROM rule_based_long "
                    "WHERE treatment_json = ?",
                    ('"A"',),
                ).fetchone()
            self.assertEqual(row, ("1 (50.0)", "1 (100.0)", "2 (66.7)"))
            self.assertEqual(long_row, (1, 2, 50.0))
            cell = lookup_cell(result, result_row, "TRT_1")
            self.assertIsNotNone(cell)
            assert cell is not None
            self.assertEqual((cell.row_id, cell.treatment), ("row_001", "A"))
            self.assertEqual(
                RuleBasedLongResultBuilder(TempManager(root / "long")).run(result).kind,
                "rule_based_long",
            )

    def test_population_and_nonmissing_filters_are_independent(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = make_handle(
                root,
                "adae",
                SOURCE_VARIABLES,
                (
                    ("S1", "A", "X", 1.0),
                    ("S1", "A", "X", 2.0),
                    ("S2", "A", "X", None),
                    ("S3", "B", "X", 3.0),
                ),
            )
            adsl = make_handle(
                root,
                "adsl",
                ADSL_VARIABLES,
                (
                    ("S1", "A", "Y"),
                    ("S2", "A", "Y"),
                    ("S3", "B", "Y"),
                ),
            )
            population_filter = FilterEngine(ADSL_VARIABLES).compile('SAFFL = "Y"')
            population_config = self._config(
                source,
                RuleBasedDenominator(
                    type="population",
                    population_filter=population_filter,
                    population_filter_text='SAFFL = "Y"',
                ),
            )
            population_result = RuleBasedEngine(
                TempManager(root / "population-temp")
            ).run(source, population_config, adsl)
            with closing(
                sqlite3.connect(population_result.database_path)
            ) as connection:
                self.assertEqual(
                    connection.execute(
                        'SELECT "TRT_1", "TRT_2" FROM dataset'
                    ).fetchone(),
                    ("1 (50.0)", "1 (100.0)"),
                )
            nonmissing_config = self._config(
                source,
                RuleBasedDenominator(type="nonmissing", analysis_value_variable="AVAL"),
            )
            nonmissing_result = RuleBasedEngine(
                TempManager(root / "nonmissing-temp")
            ).run(source, nonmissing_config)
            with closing(
                sqlite3.connect(nonmissing_result.database_path)
            ) as connection:
                self.assertEqual(
                    connection.execute(
                        'SELECT "TRT_1", "TRT_2" FROM dataset'
                    ).fetchone(),
                    ("1 (100.0)", "1 (100.0)"),
                )

    def test_population_denominator_can_use_a_different_treatment_variable(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source_variables = (
                VariableMetadata("USUBJID"),
                VariableMetadata("TRTAN", kind="numeric"),
                VariableMetadata("ITEM"),
                VariableMetadata("AVAL", kind="numeric"),
            )
            population_variables = (
                VariableMetadata("USUBJID"),
                VariableMetadata("TRT01AN", kind="numeric"),
                VariableMetadata("SAFFL"),
            )
            source = make_handle(
                root,
                "adae",
                source_variables,
                (("S1", 1, "X", 1.0), ("S2", 2, "X", 1.0)),
            )
            adsl = make_handle(
                root,
                "adsl",
                population_variables,
                (("S1", 1, "Y"), ("S2", 2, "Y")),
            )
            source_engine = FilterEngine(source_variables)
            population_filter = FilterEngine(population_variables).compile(
                'SAFFL = "Y"'
            )
            config = RuleBasedConfig(
                (
                    RuleBasedRow(
                        "row_001",
                        "Item X",
                        source_engine.compile('ITEM = "X"'),
                        'ITEM = "X"',
                    ),
                ),
                "TRTAN",
                "USUBJID",
                source_engine.compile(""),
                "",
                RuleBasedDenominator(
                    type="population",
                    population_filter=population_filter,
                    population_filter_text='SAFFL = "Y"',
                    population_treatment_variable="TRT01AN",
                ),
            )
            result = RuleBasedEngine(TempManager(root / "temp")).run(
                source, config, adsl
            )
            with closing(sqlite3.connect(result.database_path)) as connection:
                self.assertEqual(
                    connection.execute(
                        'SELECT "TRT_1", "TRT_2" FROM dataset'
                    ).fetchone(),
                    ("1 (100.0)", "1 (100.0)"),
                )
            _sql, parameters = build_population_cell_filter(
                adsl.metadata, config, config.rows[0], 1
            )
            self.assertIn('"TRT01AN" = ?', _sql)
            self.assertEqual(parameters[-1], 1)

    def test_missing_treatment_blocks_run(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = make_handle(
                root,
                "adae",
                SOURCE_VARIABLES,
                (("S1", None, "X", 1.0),),
            )
            config = self._config(source, RuleBasedDenominator())
            with self.assertRaisesRegex(MissingTreatmentError, "Item X"):
                RuleBasedEngine(TempManager(root / "temp")).run(source, config)

    def test_drilldown_filters_follow_rule_and_population_scopes(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = make_handle(
                root,
                "adae",
                SOURCE_VARIABLES,
                (("S1", "A", "X", 1.0), ("S2", "A", "X", None)),
            )
            adsl = make_handle(
                root,
                "adsl",
                ADSL_VARIABLES,
                (("S1", "A", "Y"), ("S2", "A", "Y")),
            )
            population_filter = FilterEngine(ADSL_VARIABLES).compile('SAFFL = "Y"')
            config = self._config(
                source,
                RuleBasedDenominator("population", population_filter, 'SAFFL = "Y"'),
            )
            row = config.rows[0]
            numerator_sql, numerator_params = build_cell_filter(
                source.metadata, config, row, "A"
            )
            denominator_sql, denominator_params = build_population_cell_filter(
                adsl.metadata, config, row, "A"
            )
            self.assertIn('"ITEM" = ?', numerator_sql)
            self.assertIn('"SAFFL" = ?', denominator_sql)
            self.assertNotIn("SAFFL", numerator_sql)
            self.assertNotIn("ITEM", denominator_sql)
            self.assertEqual(numerator_params[-1], "A")
            self.assertEqual(denominator_params[0], "Y")

    def test_scope_display_uses_same_scope_for_records_subjects_and_totals(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = make_handle(
                root,
                "adae",
                SOURCE_VARIABLES,
                (("S1", "A", "X", 1.0),),
            )
            config = self._config(source, RuleBasedDenominator(type="same_universe"))
            row = config.rows[0]

            numerator_scope = build_cell_scope(source.metadata, config, row, "A")
            total_scope = build_cell_scope(source.metadata, config, row, None)
            denominator_scope = build_cell_scope(
                source.metadata, config, row, "A", denominator=True
            )

            self.assertEqual(
                render_scope_display(numerator_scope),
                '(ITEM = "X") AND (AVAL > 0) AND TRT = "A"',
            )
            self.assertEqual(
                render_scope_display(total_scope), '(ITEM = "X") AND (AVAL > 0)'
            )
            self.assertEqual(
                render_scope_display(denominator_scope), '(ITEM = "X") AND TRT = "A"'
            )

    def test_scope_display_separates_population_and_nonmissing_denominators(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = make_handle(
                root,
                "adae",
                SOURCE_VARIABLES,
                (("S1", "A", "X", 1.0),),
            )
            population = make_handle(
                root,
                "adsl",
                ADSL_VARIABLES,
                (("S1", "A", "Y"),),
            )
            population_filter = FilterEngine(ADSL_VARIABLES).compile('SAFFL = "Y"')
            config = self._config(
                source,
                RuleBasedDenominator(
                    type="population",
                    population_filter=population_filter,
                    population_filter_text='SAFFL = "Y"',
                    population_treatment_variable="TRT",
                ),
            )
            row = config.rows[0]
            population_scope = build_cell_scope(
                population.metadata,
                config,
                row,
                "A",
                denominator=True,
                population=True,
            )
            self.assertEqual(
                render_scope_display(population_scope),
                '(SAFFL = "Y") AND TRT = "A"',
            )

            config = self._config(
                source,
                RuleBasedDenominator(type="nonmissing", analysis_value_variable="AVAL"),
            )
            nonmissing_scope = build_cell_scope(
                source.metadata, config, row, "A", denominator=True
            )
            self.assertEqual(
                render_scope_display(nonmissing_scope),
                '(ITEM = "X") AND TRT = "A" AND AVAL is not missing',
            )

    def test_scope_builder_represents_no_treatment_restriction(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            source = make_handle(
                Path(temporary),
                "adae",
                SOURCE_VARIABLES,
                (("S1", "A", "X", 1.0),),
            )
            config = self._config(source, RuleBasedDenominator(type="same_universe"))
            row = config.rows[0]

            scope = build_treatment_resolution_scope(source.metadata, config, row)
            rendered = render_scope(scope)

            self.assertEqual(scope.target, "source")
            self.assertIsNone(scope.treatment_predicate)
            self.assertIn('"ITEM" = ?', rendered.sql)
            self.assertNotIn('"TRT" = ?', rendered.sql)

    def test_scope_builder_uses_explicit_source_missing_treatment(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            source = make_handle(
                Path(temporary),
                "adae",
                SOURCE_VARIABLES,
                (("S1", None, "X", 1.0),),
            )
            config = self._config(source, RuleBasedDenominator(type="same_universe"))
            scope = build_missing_treatment_scope(
                source.metadata, config, row=config.rows[0]
            )
            rendered = render_scope(scope)

            self.assertEqual(scope.target, "source")
            self.assertIn('"TRT" IS NULL OR "TRT" = \'\'', rendered.sql)
            self.assertEqual(rendered.parameters, ("X", 0))

    def test_scope_builder_uses_numeric_population_missing_semantics(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source_variables = (
                VariableMetadata("USUBJID"),
                VariableMetadata("TRTAN", kind="numeric"),
                VariableMetadata("ITEM"),
                VariableMetadata("AVAL", kind="numeric"),
            )
            population_variables = (
                VariableMetadata("USUBJID"),
                VariableMetadata("TRT01AN", kind="numeric"),
                VariableMetadata("SAFFL"),
            )
            population = make_handle(
                root,
                "adsl",
                population_variables,
                (("S1", None, "Y"),),
            )
            source_engine = FilterEngine(source_variables)
            population_filter = FilterEngine(population_variables).compile(
                'SAFFL = "Y"'
            )
            config = RuleBasedConfig(
                (
                    RuleBasedRow(
                        "row_001",
                        "Item X",
                        source_engine.compile('ITEM = "X"'),
                        'ITEM = "X"',
                    ),
                ),
                "TRTAN",
                "USUBJID",
                source_engine.compile(""),
                "",
                RuleBasedDenominator(
                    type="population",
                    population_filter=population_filter,
                    population_filter_text='SAFFL = "Y"',
                    population_treatment_variable="TRT01AN",
                ),
            )

            scope = build_missing_treatment_scope(
                population.metadata, config, population=True
            )
            rendered = render_scope(scope)

            self.assertEqual(scope.target, "population")
            self.assertIsNone(scope.row_filter)
            self.assertIn('"TRT01AN" IS NULL', rendered.sql)
            self.assertNotIn("\"TRT01AN\" = ''", rendered.sql)
            self.assertEqual(rendered.parameters, ("Y",))

    def test_effective_snapshot_applies_dataset_filter_and_treatment(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            variables = (
                VariableMetadata("USUBJID"),
                VariableMetadata("TRT"),
                VariableMetadata("PARAMCD"),
                VariableMetadata("ITEM"),
                VariableMetadata("AVAL", kind="numeric"),
            )
            source = make_handle(
                root,
                "adae",
                variables,
                (("S1", "raw-trt", "bad", "X", 1.0),),
            )
            add_display_overrides(
                source,
                ((1, "PARAMCD", "日本語", "UTF-8"), (1, "TRT", "Placebo", "UTF-8")),
            )
            dataset_filter = FilterEngine(variables).compile('PARAMCD = "日本語"')
            row_filter = FilterEngine(variables).compile('ITEM = "X"')
            config = RuleBasedConfig(
                (RuleBasedRow("row_001", "Item X", row_filter, 'ITEM = "X"'),),
                "TRT",
                "USUBJID",
                dataset_filter,
                'PARAMCD = "日本語"',
                RuleBasedDenominator(type="same_universe"),
                True,
                1,
            )
            snapshot_dir = root / "snapshot"
            snapshot = freeze_execution_snapshot(
                source, {"PARAMCD": "UTF-8", "TRT": "UTF-8"}, snapshot_dir
            )
            result = RuleBasedEngine(TempManager(root / "temp")).run(
                source,
                config,
                source_execution_snapshot=snapshot,
            )
            with closing(sqlite3.connect(result.database_path)) as connection:
                self.assertEqual(
                    connection.execute('SELECT "TRT_1" FROM dataset').fetchone(),
                    ("1 (100.0)",),
                )

    def test_effective_snapshot_applies_row_filter_to_calculation(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            variables = (
                VariableMetadata("USUBJID"),
                VariableMetadata("TRT"),
                VariableMetadata("PARAMCD"),
                VariableMetadata("ITEM"),
                VariableMetadata("AVAL", kind="numeric"),
            )
            source = make_handle(
                root,
                "adae",
                variables,
                (("S1", "Placebo", "corrupted", "X", 1.0),),
            )
            add_display_overrides(source, ((1, "PARAMCD", "日本語", "UTF-8"),))
            row_filter = FilterEngine(variables).compile('PARAMCD = "日本語"')
            config = RuleBasedConfig(
                (
                    RuleBasedRow(
                        "row_001", "Japanese", row_filter, 'PARAMCD = "日本語"'
                    ),
                ),
                "TRT",
                "USUBJID",
                FilterEngine(variables).compile(""),
                "",
                RuleBasedDenominator(type="same_universe"),
                True,
                1,
            )
            snapshot = freeze_execution_snapshot(
                source, {"PARAMCD": "UTF-8"}, root / "snapshot"
            )
            result = RuleBasedEngine(TempManager(root / "temp")).run(
                source, config, source_execution_snapshot=snapshot
            )
            with closing(sqlite3.connect(result.database_path)) as connection:
                self.assertEqual(
                    connection.execute('SELECT "TRT_1" FROM dataset').fetchone(),
                    ("1 (100.0)",),
                )

    def test_effective_snapshot_applies_population_filter_to_denominator(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source_variables = (
                VariableMetadata("USUBJID"),
                VariableMetadata("TRT"),
                VariableMetadata("ITEM"),
                VariableMetadata("AVAL", kind="numeric"),
            )
            population_variables = (
                VariableMetadata("USUBJID"),
                VariableMetadata("TRTPOP"),
                VariableMetadata("SAFFL"),
            )
            source = make_handle(
                root,
                "adae",
                source_variables,
                (("S1", "Placebo", "X", 1.0),),
            )
            population = make_handle(
                root,
                "adsl",
                population_variables,
                (
                    (
                        "S1",
                        "Placebo",
                        "corrupted",
                    ),
                ),
            )
            add_display_overrides(population, ((1, "SAFFL", "Y", "UTF-8"),))
            config = self._config(
                source,
                RuleBasedDenominator(
                    type="population",
                    population_filter=FilterEngine(population_variables).compile(
                        'SAFFL = "Y"'
                    ),
                    population_filter_text='SAFFL = "Y"',
                    population_treatment_variable="TRTPOP",
                ),
            )
            population_snapshot = freeze_execution_snapshot(
                population, {"SAFFL": "UTF-8"}, root / "population-snapshot"
            )
            result = RuleBasedEngine(TempManager(root / "temp")).run(
                source,
                config,
                population,
                population_execution_snapshot=population_snapshot,
            )
            with closing(sqlite3.connect(result.database_path)) as connection:
                self.assertEqual(
                    connection.execute('SELECT "TRT_1" FROM dataset').fetchone(),
                    ("1 (100.0)",),
                )

    def test_effective_snapshot_rechecks_missing_treatment_after_override(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            variables = (
                VariableMetadata("USUBJID"),
                VariableMetadata("TRT"),
                VariableMetadata("ITEM"),
                VariableMetadata("AVAL", kind="numeric"),
            )
            source = make_handle(
                root,
                "adae",
                variables,
                (("S1", "", "X", 1.0),),
            )
            add_display_overrides(source, ((1, "TRT", "Placebo", "UTF-8"),))
            config = RuleBasedConfig(
                (
                    RuleBasedRow(
                        "row_001",
                        "Item X",
                        FilterEngine(variables).compile('ITEM = "X"'),
                        'ITEM = "X"',
                    ),
                ),
                "TRT",
                "USUBJID",
                FilterEngine(variables).compile(""),
                "",
                RuleBasedDenominator(type="same_universe"),
                True,
                1,
            )
            snapshot = freeze_execution_snapshot(
                source, {"TRT": "UTF-8"}, root / "snapshot"
            )
            result = RuleBasedEngine(TempManager(root / "temp")).run(
                source, config, source_execution_snapshot=snapshot
            )
            with closing(sqlite3.connect(result.database_path)) as connection:
                self.assertEqual(
                    connection.execute('SELECT "TRT_1" FROM dataset').fetchone(),
                    ("1 (100.0)",),
                )

    def test_query_materializes_frozen_effective_values(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            variables = (
                VariableMetadata("USUBJID"),
                VariableMetadata("PARAMCD"),
            )
            source = make_handle(
                root,
                "adae",
                variables,
                (
                    (
                        "S1",
                        "corrupted",
                    ),
                ),
            )
            add_display_overrides(source, ((1, "PARAMCD", "日本語", "UTF-8"),))
            snapshot = freeze_execution_snapshot(
                source, {"PARAMCD": "UTF-8"}, root / "snapshot"
            )
            with closing(sqlite3.connect(source.database_path)) as connection:
                connection.execute(
                    "UPDATE display_encoding_overrides SET value = ?",
                    ("changed",),
                )
                connection.commit()
            query = CategoricalQueryBuilder(TempManager(root / "query-temp")).run(
                source,
                '"PARAMCD" = ?',
                ("日本語",),
                "Rule-Based Query",
                execution_snapshot=snapshot,
            )
            with closing(sqlite3.connect(query.database_path)) as connection:
                self.assertEqual(
                    connection.execute('SELECT "PARAMCD" FROM dataset').fetchone(),
                    ("日本語",),
                )

    def test_completed_result_snapshot_ignores_post_run_override_mutation(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            variables = (
                VariableMetadata("USUBJID"),
                VariableMetadata("PARAMCD"),
                VariableMetadata("TRT"),
                VariableMetadata("ITEM"),
                VariableMetadata("AVAL", kind="numeric"),
            )
            source = make_handle(
                root,
                "adae",
                variables,
                (("S1", "corrupted", "Placebo", "X", 1.0),),
            )
            add_display_overrides(source, ((1, "PARAMCD", "日本語", "UTF-8"),))
            snapshot = freeze_execution_snapshot(
                source, {"PARAMCD": "UTF-8"}, root / "snapshot"
            )
            config = self._config(
                source,
                RuleBasedDenominator(type="same_universe"),
            )
            RuleBasedEngine(TempManager(root / "result-temp")).run(
                source, config, source_execution_snapshot=snapshot
            )
            with closing(sqlite3.connect(source.database_path)) as connection:
                connection.execute(
                    "UPDATE display_encoding_overrides SET value = ?",
                    ("changed",),
                )
                connection.commit()
            query = CategoricalQueryBuilder(TempManager(root / "query-temp")).run(
                source,
                '"PARAMCD" = ?',
                ("日本語",),
                "Rule-Based Query",
                execution_snapshot=snapshot,
            )
            with closing(sqlite3.connect(query.database_path)) as connection:
                self.assertEqual(
                    connection.execute('SELECT "PARAMCD" FROM dataset').fetchone(),
                    ("日本語",),
                )

    def test_snapshot_rejects_application_to_another_dataset_handle(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = make_handle(
                root,
                "adae",
                (VariableMetadata("USUBJID"), VariableMetadata("PARAMCD")),
                (("S1", "corrupted"),),
            )
            other = make_handle(
                root,
                "adsl",
                (VariableMetadata("USUBJID"), VariableMetadata("PARAMCD")),
                (("S1", "corrupted"),),
            )
            add_display_overrides(source, ((1, "PARAMCD", "日本語", "UTF-8"),))
            snapshot = freeze_execution_snapshot(
                source, {"PARAMCD": "UTF-8"}, root / "snapshot"
            )
            with self.assertRaisesRegex(ValueError, "another dataset"):
                CategoricalQueryBuilder(TempManager(root / "query-temp")).run(
                    other,
                    '"PARAMCD" = ?',
                    ("日本語",),
                    "Rule-Based Query",
                    execution_snapshot=snapshot,
                )

    def test_retained_result_uses_old_source_and_snapshot_after_reload(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            variables = (VariableMetadata("USUBJID"), VariableMetadata("PARAMCD"))
            old_source = make_handle(
                root,
                "adae-old",
                variables,
                (("S1", "corrupted"),),
            )
            reloaded_source = make_handle(
                root,
                "adae-reloaded",
                variables,
                (("S1", "corrupted"),),
            )
            add_display_overrides(
                old_source, ((1, "PARAMCD", "old-effective", "UTF-8"),)
            )
            add_display_overrides(
                reloaded_source, ((1, "PARAMCD", "new-effective", "UTF-8"),)
            )
            snapshot = freeze_execution_snapshot(
                old_source, {"PARAMCD": "UTF-8"}, root / "snapshot"
            )
            from clinical_data_viewer.controllers.analysis.rule_based import (
                RuleBasedResultContext,
            )

            context = RuleBasedResultContext(
                old_source,
                None,
                self._config(old_source, RuleBasedDenominator(type="same_universe")),
                snapshot,
                None,
            )
            self.assertIsNot(context.source, reloaded_source)
            query = CategoricalQueryBuilder(TempManager(root / "query-temp")).run(
                context.source,
                '"PARAMCD" = ?',
                ("old-effective",),
                "Rule-Based Query",
                execution_snapshot=context.source_execution_snapshot,
            )
            with closing(sqlite3.connect(query.database_path)) as connection:
                self.assertEqual(
                    connection.execute('SELECT "PARAMCD" FROM dataset').fetchone(),
                    ("old-effective",),
                )

    def test_source_and_population_snapshots_remain_independent(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source_variables = (
                VariableMetadata("USUBJID"),
                VariableMetadata("TRT"),
                VariableMetadata("ITEM"),
                VariableMetadata("AVAL", kind="numeric"),
            )
            population_variables = (
                VariableMetadata("USUBJID"),
                VariableMetadata("TRTPOP"),
                VariableMetadata("SAFFL"),
            )
            source = make_handle(
                root,
                "adae",
                source_variables,
                (("S1", "raw-source", "X", 1.0),),
            )
            population = make_handle(
                root,
                "adsl",
                population_variables,
                (("S1", "raw-population", "Y"),),
            )
            add_display_overrides(source, ((1, "TRT", "Placebo", "UTF-8"),))
            add_display_overrides(population, ((1, "TRTPOP", "Placebo", "UTF-8"),))
            source_filter = FilterEngine(source_variables).compile("")
            population_filter = FilterEngine(population_variables).compile(
                'SAFFL = "Y"'
            )
            config = RuleBasedConfig(
                (
                    RuleBasedRow(
                        "row_001",
                        "Item X",
                        FilterEngine(source_variables).compile('ITEM = "X"'),
                        'ITEM = "X"',
                    ),
                ),
                "TRT",
                "USUBJID",
                source_filter,
                "",
                RuleBasedDenominator(
                    type="population",
                    population_filter=population_filter,
                    population_filter_text='SAFFL = "Y"',
                    population_treatment_variable="TRTPOP",
                ),
                True,
                1,
            )
            source_snapshot = freeze_execution_snapshot(
                source, {"TRT": "UTF-8"}, root / "source-snapshot"
            )
            population_snapshot = freeze_execution_snapshot(
                population, {"TRTPOP": "UTF-8"}, root / "population-snapshot"
            )
            result = RuleBasedEngine(TempManager(root / "temp")).run(
                source,
                config,
                population,
                source_execution_snapshot=source_snapshot,
                population_execution_snapshot=population_snapshot,
            )
            with closing(sqlite3.connect(result.database_path)) as connection:
                self.assertEqual(
                    connection.execute('SELECT "TRT_1" FROM dataset').fetchone(),
                    ("1 (100.0)",),
                )

    def test_query_subject_projection_uses_effective_group_values(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            variables = (
                VariableMetadata("USUBJID"),
                VariableMetadata("PARAMCD"),
            )
            source = make_handle(
                root,
                "adae",
                variables,
                (("raw-1", "bad"), ("raw-1", "bad")),
            )
            add_display_overrides(
                source,
                (
                    (1, "USUBJID", "S1", "UTF-8"),
                    (2, "USUBJID", "S2", "UTF-8"),
                    (1, "PARAMCD", "日本語", "UTF-8"),
                    (2, "PARAMCD", "日本語", "UTF-8"),
                ),
            )
            snapshot = freeze_execution_snapshot(
                source, {"USUBJID": "UTF-8", "PARAMCD": "UTF-8"}, root / "snapshot"
            )
            query = CategoricalQueryBuilder(TempManager(root / "query-temp")).run(
                source,
                '"PARAMCD" = ?',
                ("日本語",),
                "Rule-Based Subjects",
                subject_id_variable="USUBJID",
                execution_snapshot=snapshot,
            )
            with closing(sqlite3.connect(query.database_path)) as connection:
                self.assertEqual(
                    connection.execute('SELECT "USUBJID" FROM dataset').fetchall(),
                    [("S1",), ("S2",)],
                )

    def test_snapshot_rejects_missing_override_table_without_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = make_handle(
                root,
                "adae",
                SOURCE_VARIABLES,
                (("S1", "A", "X", 1.0),),
            )
            snapshot_directory = root / "snapshot"
            with self.assertRaisesRegex(ValueError, "no display-encoding override"):
                freeze_execution_snapshot(source, {"TRT": "UTF-8"}, snapshot_directory)
            self.assertFalse(snapshot_directory.exists())


if __name__ == "__main__":
    unittest.main()
