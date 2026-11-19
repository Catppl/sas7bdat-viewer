from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from dataclasses import replace
from pathlib import Path

from clinical_data_viewer.domain import DatasetHandle, DatasetMetadata, VariableMetadata
from clinical_data_viewer.efficacy_continuous import (
    POOLED,
    WELCH,
    EfficacyContinuousConfig,
    EfficacyContinuousEngine,
    build_efficacy_continuous_configuration,
)
from clinical_data_viewer.efficacy_continuous.drilldown import (
    build_cell_filter,
    lookup_cell,
)
from clinical_data_viewer.filter_engine import FilterEngine
from clinical_data_viewer.temp_manager import TempManager

ANALYSIS_VARIABLES = (
    VariableMetadata("USUBJID"),
    VariableMetadata("SAFFL"),
    VariableMetadata("PARAMCD"),
    VariableMetadata("AVISIT"),
    VariableMetadata("TRTA"),
    VariableMetadata("CHG", kind="numeric"),
)

POPULATION_VARIABLES = (
    VariableMetadata("USUBJID"),
    VariableMetadata("SAFFL"),
    VariableMetadata("TRT01A"),
)


def make_handle(
    root: Path,
    name: str,
    rows: tuple[tuple[object, ...], ...],
    variables: tuple[VariableMetadata, ...],
    definition: str,
) -> DatasetHandle:
    directory = root / name.casefold()
    directory.mkdir()
    database = directory / "dataset.sqlite"
    columns = [variable.name for variable in variables]
    with closing(sqlite3.connect(database)) as connection:
        connection.execute(
            f"CREATE TABLE dataset (_source_row INTEGER PRIMARY KEY, {definition})"
        )
        connection.executemany(
            "INSERT INTO dataset ("
            + ", ".join(columns)
            + ") VALUES ("
            + ", ".join("?" for _ in columns)
            + ")",
            rows,
        )
        connection.commit()
    source = root / f"{name.casefold()}.sas7bdat"
    source.touch()
    return DatasetHandle(
        source,
        directory / source.name,
        database,
        DatasetMetadata(name, len(rows), variables),
        len(rows),
        True,
    )


def make_analysis(root: Path, rows: tuple[tuple[object, ...], ...]) -> DatasetHandle:
    return make_handle(
        root,
        "ADLB",
        rows,
        ANALYSIS_VARIABLES,
        "USUBJID TEXT, SAFFL TEXT, PARAMCD TEXT, AVISIT TEXT, TRTA TEXT, CHG REAL",
    )


def make_population(root: Path, rows: tuple[tuple[object, ...], ...]) -> DatasetHandle:
    return make_handle(
        root,
        "ADSL",
        rows,
        POPULATION_VARIABLES,
        "USUBJID TEXT, SAFFL TEXT, TRT01A TEXT",
    )


def make_config(
    source: DatasetHandle,
    population: DatasetHandle,
    method: str = WELCH,
) -> EfficacyContinuousConfig:
    analysis_filter = 'SAFFL = "Y"'
    population_filter = 'SAFFL = "Y"'
    return EfficacyContinuousConfig(
        subject_variable="USUBJID",
        outcome_variable="CHG",
        treatment_variable="TRTA",
        control_value="Placebo",
        treatment_value="Drug A",
        control_label="Placebo",
        treatment_label="Drug A",
        context_variables=("PARAMCD", "AVISIT"),
        compiled_filter=FilterEngine(source.metadata.variables).compile(
            analysis_filter
        ),
        filter_text=analysis_filter,
        method=method,
        item_label="Change from Baseline",
        unit="mg/dL",
        value_decimals=1,
        p_value_decimals=3,
        population_subject_variable="USUBJID",
        population_treatment_variable="TRT01A",
        population_filter=FilterEngine(population.metadata.variables).compile(
            population_filter
        ),
        population_filter_text=population_filter,
    )


class EfficacyContinuousTests(unittest.TestCase):
    def test_welch_result_uses_treatment_minus_control_and_population_headers(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = make_analysis(
                root,
                (
                    ("C1", "Y", "ALT", "Week 4", "Placebo", 1.0),
                    ("C2", "Y", "ALT", "Week 4", "Placebo", 2.0),
                    ("C3", "Y", "ALT", "Week 4", "Placebo", 3.0),
                    ("C4", "Y", "ALT", "Week 4", "Placebo", 4.0),
                    ("T1", "Y", "ALT", "Week 4", "Drug A", 3.0),
                    ("T2", "Y", "ALT", "Week 4", "Drug A", 4.0),
                    ("T3", "Y", "ALT", "Week 4", "Drug A", 5.0),
                    ("T4", "Y", "ALT", "Week 4", "Drug A", 6.0),
                ),
            )
            population = make_population(
                root,
                tuple(
                    [(f"C{i}", "Y", "Placebo") for i in range(1, 6)]
                    + [(f"T{i}", "Y", "Drug A") for i in range(1, 7)]
                ),
            )
            config = make_config(source, population)
            result = EfficacyContinuousEngine(TempManager(root / "temp")).run(
                source, config, population=population
            )

            with closing(sqlite3.connect(result.database_path)) as connection:
                estimate = connection.execute(
                    "SELECT CONTROL, TREATMENT, DIFFERENCE FROM dataset "
                    "WHERE STATISTIC = 'Estimate'"
                ).fetchone()
                p_value = connection.execute(
                    "SELECT DIFFERENCE FROM dataset WHERE STATISTIC = 'p-value'"
                ).fetchone()[0]
                diagnostics = connection.execute(
                    "SELECT group_role, subject_n, method "
                    "FROM efficacy_continuous_diagnostics ORDER BY group_role"
                ).fetchall()
                exclusions = connection.execute(
                    "SELECT reason, excluded_rows FROM efficacy_continuous_exclusions"
                ).fetchall()
            self.assertEqual(estimate, ("2.5", "4.5", "2.0"))
            self.assertNotEqual(p_value, "—")
            self.assertEqual(
                diagnostics,
                [("control", 4, "welch"), ("treatment", 4, "welch")],
            )
            self.assertEqual(exclusions, [("missing_context", 0)])
            labels = {
                variable.name: variable.label for variable in result.metadata.variables
            }
            self.assertEqual(labels["CONTROL"], "Placebo (N=5)")
            self.assertEqual(labels["TREATMENT"], "Drug A (N=6)")
            self.assertEqual(result.kind, "efficacy_continuous")
            assert result.configuration_path is not None
            saved = json.loads(result.configuration_path.read_text())
            self.assertEqual(
                saved["treatments"]["difference"], "treatment_minus_control"
            )
            self.assertFalse(saved["calculation"]["automatic_method_selection"])
            self.assertTrue(saved["display"]["sections"]["summary"]["enabled"])
            self.assertTrue(
                saved["display"]["sections"]["unadjusted_analysis"]["enabled"]
            )

            difference_cell = lookup_cell(result, 13, "DIFFERENCE")
            self.assertIsNotNone(difference_cell)
            assert difference_cell is not None
            where_sql, parameters = build_cell_filter(source, config, difference_cell)
            with closing(sqlite3.connect(source.database_path)) as connection:
                contributing = connection.execute(
                    f"SELECT count(*) FROM dataset WHERE {where_sql}", parameters
                ).fetchone()[0]
            self.assertEqual(contributing, 8)
            self.assertIsNone(lookup_cell(result, 1, "DIFFERENCE"))

    def test_selected_sections_and_rows_control_the_python_result(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = make_analysis(
                root,
                (
                    ("C1", "Y", "ALT", "Week 4", "Placebo", 1.0),
                    ("C2", "Y", "ALT", "Week 4", "Placebo", 2.0),
                    ("T1", "Y", "ALT", "Week 4", "Drug A", 3.0),
                    ("T2", "Y", "ALT", "Week 4", "Drug A", 4.0),
                ),
            )
            population = make_population(
                root,
                (("C1", "Y", "Placebo"), ("T1", "Y", "Drug A")),
            )
            config = replace(
                make_config(source, population),
                include_summary=True,
                summary_statistics=("mean", "min_max"),
                include_analysis=False,
                analysis_statistics=(),
            )
            result = EfficacyContinuousEngine(TempManager(root / "temp")).run(
                source, config, population=population
            )
            with closing(sqlite3.connect(result.database_path)) as connection:
                statistics = [
                    row[0]
                    for row in connection.execute(
                        "SELECT STATISTIC FROM dataset ORDER BY _source_row"
                    )
                ]
                diagnostics = connection.execute(
                    "SELECT count(*) FROM efficacy_continuous_diagnostics"
                ).fetchone()[0]
            self.assertEqual(statistics, ["Summary statistics", "Mean", "Min, Max"])
            self.assertEqual(diagnostics, 0)

            analysis_config = replace(
                make_config(source, population),
                include_summary=False,
                summary_statistics=(),
                include_analysis=True,
                analysis_statistics=("estimate", "p_value"),
            )
            analysis_result = EfficacyContinuousEngine(
                TempManager(root / "analysis_temp")
            ).run(source, analysis_config, population=population)
            with closing(sqlite3.connect(analysis_result.database_path)) as connection:
                analysis_statistics = [
                    row[0]
                    for row in connection.execute(
                        "SELECT STATISTIC FROM dataset ORDER BY _source_row"
                    )
                ]
                analysis_diagnostics = connection.execute(
                    "SELECT count(*) FROM efficacy_continuous_diagnostics"
                ).fetchone()[0]
            self.assertEqual(
                analysis_statistics,
                ["Unadjusted analysis", "Estimate", "p-value"],
            )
            self.assertEqual(analysis_diagnostics, 2)

    def test_at_least_one_output_section_is_required(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = make_analysis(
                root, (("C1", "Y", "ALT", "Week 4", "Placebo", 1.0),)
            )
            population = make_population(root, (("C1", "Y", "Placebo"),))
            config = replace(
                make_config(source, population),
                include_summary=False,
                summary_statistics=(),
                include_analysis=False,
                analysis_statistics=(),
            )
            with self.assertRaisesRegex(ValueError, "Select Summary Statistics"):
                config.validate(source.metadata, population.metadata)

    def test_pooled_method_is_explicit_in_json(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = make_analysis(
                root,
                (
                    ("C1", "Y", "ALT", "Week 4", "Placebo", 1.0),
                    ("T1", "Y", "ALT", "Week 4", "Drug A", 2.0),
                ),
            )
            population = make_population(
                root, (("C1", "Y", "Placebo"), ("T1", "Y", "Drug A"))
            )
            configuration = build_efficacy_continuous_configuration(
                source, make_config(source, population, POOLED), population=population
            )
            self.assertEqual(configuration["calculation"]["method"], "pooled")

    def test_duplicate_subject_context_treatment_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = make_analysis(
                root,
                (
                    ("C1", "Y", "ALT", "Week 4", "Placebo", 1.0),
                    ("C1", "Y", "ALT", "Week 4", "Placebo", 2.0),
                    ("T1", "Y", "ALT", "Week 4", "Drug A", 3.0),
                ),
            )
            population = make_population(
                root, (("C1", "Y", "Placebo"), ("T1", "Y", "Drug A"))
            )
            with self.assertRaisesRegex(ValueError, "More than one"):
                EfficacyContinuousEngine(TempManager(root / "temp")).run(
                    source,
                    make_config(source, population),
                    population=population,
                )

    def test_missing_treatment_in_filtered_universe_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = make_analysis(
                root,
                (
                    ("C1", "Y", "ALT", "Week 4", "Placebo", 1.0),
                    ("M1", "Y", "ALT", "Week 4", None, 2.0),
                ),
            )
            population = make_population(root, (("C1", "Y", "Placebo"),))
            with self.assertRaisesRegex(ValueError, "missing Treatment"):
                EfficacyContinuousEngine(TempManager(root / "temp")).run(
                    source,
                    make_config(source, population),
                    population=population,
                )


if __name__ == "__main__":
    unittest.main()
