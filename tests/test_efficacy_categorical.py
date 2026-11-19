from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from clinical_data_viewer.domain import DatasetHandle, DatasetMetadata, VariableMetadata
from clinical_data_viewer.efficacy_categorical import (
    CHI_SQUARE,
    EfficacyCategoricalBlock,
    EfficacyCategoricalConfig,
    EfficacyCategoricalEngine,
)
from clinical_data_viewer.efficacy_categorical.drilldown import (
    build_cell_filter,
    build_header_filter,
    lookup_cell,
    lookup_header,
)
from clinical_data_viewer.filter_engine import FilterEngine
from clinical_data_viewer.temp_manager import TempManager

ANALYSIS_VARIABLES = (
    VariableMetadata("USUBJID"),
    VariableMetadata("EFFFL"),
    VariableMetadata("AVISIT"),
    VariableMetadata("TRTA"),
    VariableMetadata("STATUS"),
    VariableMetadata("REGION"),
)
POPULATION_VARIABLES = (
    VariableMetadata("USUBJID"),
    VariableMetadata("EFFFL"),
    VariableMetadata("TRT01A"),
)


def _handle(
    root: Path,
    name: str,
    variables: tuple[VariableMetadata, ...],
    definition: str,
    rows: tuple[tuple[object, ...], ...],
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
            f"INSERT INTO dataset ({', '.join(columns)}) VALUES ({', '.join('?' for _ in columns)})",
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


def _config(
    source: DatasetHandle, population: DatasetHandle
) -> EfficacyCategoricalConfig:
    analysis_filter = 'EFFFL = "Y"'
    population_filter = 'EFFFL = "Y"'
    return EfficacyCategoricalConfig(
        subject_variable="USUBJID",
        treatment_variable="TRTA",
        control_value="Placebo",
        treatment_value="Drug A",
        control_label="Placebo",
        treatment_label="Drug A",
        blocks=(
            EfficacyCategoricalBlock(
                block_id="response",
                label="Participant status",
                outcome_variable="STATUS",
                event_values=("Responder",),
                context_variables=("AVISIT",),
                level_order=("Responder", "Non-responder"),
                strata_variables=("REGION",),
                strata_reference_values=("North",),
                include_unstratified=True,
                include_stratified=True,
            ),
        ),
        compiled_filter=FilterEngine(source.metadata.variables).compile(
            analysis_filter
        ),
        filter_text=analysis_filter,
        population_subject_variable="USUBJID",
        population_treatment_variable="TRT01A",
        population_filter=FilterEngine(population.metadata.variables).compile(
            population_filter
        ),
        population_filter_text=population_filter,
        test_method=CHI_SQUARE,
    )


class EfficacyCategoricalTests(unittest.TestCase):
    def test_engine_builds_counts_effects_models_and_population_headers(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = _handle(
                root,
                "ADEFF",
                ANALYSIS_VARIABLES,
                "USUBJID TEXT, EFFFL TEXT, AVISIT TEXT, TRTA TEXT, STATUS TEXT, REGION TEXT",
                (
                    ("C1", "Y", "Week 4", "Placebo", "Responder", "North"),
                    ("C2", "Y", "Week 4", "Placebo", "Non-responder", "South"),
                    ("C3", "Y", "Week 4", "Placebo", "Non-responder", "North"),
                    ("C4", "Y", "Week 4", "Placebo", "Responder", "South"),
                    ("T1", "Y", "Week 4", "Drug A", "Responder", "North"),
                    ("T2", "Y", "Week 4", "Drug A", "Responder", "South"),
                    ("T3", "Y", "Week 4", "Drug A", "Non-responder", "North"),
                    ("T4", "Y", "Week 4", "Drug A", "Responder", "South"),
                ),
            )
            population = _handle(
                root,
                "ADSL",
                POPULATION_VARIABLES,
                "USUBJID TEXT, EFFFL TEXT, TRT01A TEXT",
                tuple(
                    [(f"C{i}", "Y", "Placebo") for i in range(1, 6)]
                    + [(f"T{i}", "Y", "Drug A") for i in range(1, 7)]
                ),
            )
            config = _config(source, population)
            result = EfficacyCategoricalEngine(TempManager(root / "temp")).run(
                source, population, config
            )
            with closing(sqlite3.connect(result.database_path)) as connection:
                rows = connection.execute(
                    "SELECT STATISTIC, CONTROL, TREATMENT, DIFFERENCE FROM dataset ORDER BY _source_row"
                ).fetchall()
                diagnostics = connection.execute(
                    "SELECT diagnostic_type, status FROM efficacy_categorical_diagnostics ORDER BY rowid"
                ).fetchall()
            self.assertIn(("Responder", "2 (50.0)", "3 (75.0)", ""), rows)
            self.assertIn(("Risk difference", "", "", "25.0"), rows)
            self.assertIn("Categorical p-value", [row[0] for row in rows])
            self.assertIn("Unstratified odds", [row[0] for row in rows])
            self.assertIn("Stratified odds", [row[0] for row in rows])
            self.assertTrue(
                any(kind == "categorical_test" for kind, _status in diagnostics)
            )
            labels = {
                variable.name: variable.label for variable in result.metadata.variables
            }
            self.assertEqual(labels["CONTROL"], "Placebo (N=5)")
            self.assertEqual(labels["TREATMENT"], "Drug A (N=6)")
            self.assertEqual(result.kind, "efficacy_categorical")
            assert result.configuration_path is not None
            configuration = json.loads(
                result.configuration_path.read_text(encoding="utf-8")
            )
            self.assertEqual(
                configuration["calculation"]["model"], "binomial_glm_logit"
            )
            self.assertFalse(configuration["calculation"]["automatic_test_selection"])

            level_row = next(
                index for index, row in enumerate(rows, 1) if row[0] == "Responder"
            )
            cell = lookup_cell(result, level_row, "TREATMENT")
            self.assertIsNotNone(cell)
            assert cell is not None
            where_sql, parameters = build_cell_filter(source, config, cell)
            with closing(sqlite3.connect(source.database_path)) as connection:
                count = connection.execute(
                    f"SELECT count(*) FROM dataset WHERE {where_sql}", parameters
                ).fetchone()[0]
            self.assertEqual(count, 3)

            treatment_role = lookup_header(result, "CONTROL")
            self.assertEqual(treatment_role, "control")
            assert treatment_role is not None
            header_sql, header_parameters = build_header_filter(
                population, config, treatment_role
            )
            with closing(sqlite3.connect(population.database_path)) as connection:
                population_count = connection.execute(
                    f"SELECT count(DISTINCT USUBJID) FROM dataset WHERE {header_sql}",
                    header_parameters,
                ).fetchone()[0]
            self.assertEqual(population_count, 5)

    def test_same_value_duplicates_collapse_but_conflicts_fail(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            duplicate = ("C1", "Y", "Week 4", "Placebo", "Responder", "North")
            source = _handle(
                root,
                "ADEFF",
                ANALYSIS_VARIABLES,
                "USUBJID TEXT, EFFFL TEXT, AVISIT TEXT, TRTA TEXT, STATUS TEXT, REGION TEXT",
                (
                    duplicate,
                    duplicate,
                    ("T1", "Y", "Week 4", "Drug A", "Responder", "North"),
                ),
            )
            population = _handle(
                root,
                "ADSL",
                POPULATION_VARIABLES,
                "USUBJID TEXT, EFFFL TEXT, TRT01A TEXT",
                (("C1", "Y", "Placebo"), ("T1", "Y", "Drug A")),
            )
            result = EfficacyCategoricalEngine(TempManager(root / "temp")).run(
                source, population, _config(source, population)
            )
            with closing(sqlite3.connect(result.database_path)) as connection:
                observed = connection.execute(
                    "SELECT CONTROL FROM dataset WHERE STATISTIC = 'Number of participants'"
                ).fetchone()[0]
            self.assertEqual(observed, "1")


if __name__ == "__main__":
    unittest.main()
