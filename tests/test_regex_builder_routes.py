from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from clinical_data_viewer.ae_table import (
    AeTableConfig,
    AeTableDenominator,
    AeTableEngine,
    AeWorstGradeConfig,
    AeWorstGradeEngine,
    WorstGradeLevel,
    WorstGradeThreshold,
)
from clinical_data_viewer.baseline_characteristics import (
    BaselineCategoricalItem,
    BaselineCharacteristicsConfig,
    BaselineCharacteristicsEngine,
)
from clinical_data_viewer.change_from_baseline import (
    ChangeFromBaselineConfig,
    ChangeFromBaselineEngine,
)
from clinical_data_viewer.domain import DatasetHandle, DatasetMetadata, VariableMetadata
from clinical_data_viewer.efficacy_categorical import (
    CHI_SQUARE,
    EfficacyCategoricalBlock,
    EfficacyCategoricalConfig,
    EfficacyCategoricalEngine,
)
from clinical_data_viewer.efficacy_continuous import (
    EfficacyContinuousConfig,
    EfficacyContinuousEngine,
)
from clinical_data_viewer.filter_engine import FilterEngine
from clinical_data_viewer.shift_table import (
    OrderedLevel,
    ShiftTableConfig,
    ShiftTableEngine,
)
from clinical_data_viewer.temp_manager import TempManager


def make_handle(
    root: Path,
    name: str,
    variables: tuple[VariableMetadata, ...],
    rows: tuple[tuple[object, ...], ...],
) -> DatasetHandle:
    directory = root / name.casefold()
    directory.mkdir()
    database = directory / "dataset.sqlite"
    definitions = ", ".join(
        f'"{variable.name}" {"REAL" if variable.kind == "numeric" else "TEXT"}'
        for variable in variables
    )
    columns = ", ".join(f'"{variable.name}"' for variable in variables)
    placeholders = ", ".join("?" for _ in variables)
    with closing(sqlite3.connect(database)) as connection:
        connection.execute(
            f"CREATE TABLE dataset (_source_row INTEGER PRIMARY KEY, {definitions})"
        )
        connection.executemany(
            f"INSERT INTO dataset ({columns}) VALUES ({placeholders})", rows
        )
        connection.commit()
    source = root / f"{name.casefold()}.sas7bdat"
    source.touch()
    return DatasetHandle(
        source,
        directory / source.name,
        database,
        DatasetMetadata(name.upper(), len(rows), variables),
        len(rows),
        True,
    )


class RegexBuilderRouteTests(unittest.TestCase):
    def test_ae_table_engine_executes_regex_dataset_filter(self) -> None:
        variables = tuple(
            VariableMetadata(name) for name in ("USUBJID", "TRT", "SOC", "PT")
        )
        rows = (("S1", "A", "GI", "Headache"), ("S2", "A", "GI", "Nausea"))
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = make_handle(root, "ADAE", variables, rows)
            text = "PT RE '^Head'"
            config = AeTableConfig(
                "SOC",
                "PT",
                "TRT",
                dataset_filter=FilterEngine(variables).compile(text),
                dataset_filter_text=text,
            )
            result = AeTableEngine(TempManager(root / "temp")).run(source, config)
            with closing(sqlite3.connect(result.database_path)) as connection:
                items = [
                    row[0]
                    for row in connection.execute(
                        'SELECT "ITEM" FROM dataset ORDER BY _source_row'
                    )
                ]
            self.assertIn("Headache", [item.replace("\u00a0", "") for item in items])
            self.assertNotIn("Nausea", items)

    def test_ae_worst_grade_engine_executes_regex_dataset_filter(self) -> None:
        source_variables = tuple(
            VariableMetadata(name)
            for name in ("USUBJID", "TRT", "SOC", "PT", "GRADE", "AEOUT")
        )
        population_variables = tuple(
            VariableMetadata(name) for name in ("USUBJID", "TRT")
        )
        text = "PT RE '^Head'"
        base = AeTableConfig(
            "SOC",
            "PT",
            "TRT",
            denominator=AeTableDenominator(
                "population", population_treatment_variable="TRT"
            ),
            dataset_filter=FilterEngine(source_variables).compile(text),
            dataset_filter_text=text,
        )
        config = AeWorstGradeConfig(
            base=base,
            grade_variable="GRADE",
            fatal_variable="AEOUT",
            fatal_value="FATAL",
            grade_levels=tuple(
                WorstGradeLevel(str(rank), f"Grade = {rank}", rank, rank)
                for rank in range(1, 5)
            ),
            thresholds=(
                WorstGradeThreshold(2, "Grade ≥ 2", 6),
                WorstGradeThreshold(3, "Grade ≥ 3", 7),
                WorstGradeThreshold(4, "Grade ≥ 4", 8),
            ),
        )
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = make_handle(
                root,
                "ADAE",
                source_variables,
                (
                    ("S1", "A", "GI", "Headache", "2", "RECOVERED"),
                    ("S2", "A", "GI", "Nausea", "3", "RECOVERED"),
                ),
            )
            population = make_handle(
                root,
                "ADSL",
                population_variables,
                (("S1", "A"), ("S2", "A")),
            )
            result = AeWorstGradeEngine(TempManager(root / "temp")).run(
                source, config, population
            )
            with closing(sqlite3.connect(result.database_path)) as connection:
                pts = [
                    json.loads(row[0])
                    for row in connection.execute(
                        "SELECT pt_json FROM ae_worst_grade_long "
                        "WHERE row_type = 'pt_grade'"
                    )
                ]
            self.assertIn("Headache", pts)
            self.assertNotIn("Nausea", pts)

    def test_baseline_engine_executes_regex_dataset_filter(self) -> None:
        variables = (
            VariableMetadata("USUBJID"),
            VariableMetadata("SAFFL"),
            VariableMetadata("SEX"),
            VariableMetadata("AGE", kind="numeric"),
        )
        text = "SEX RE '^F$'"
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = make_handle(
                root,
                "ADSL",
                variables,
                (("S1", "Y", "F", 34), ("S2", "Y", "M", 36)),
            )
            config = BaselineCharacteristicsConfig(
                (BaselineCategoricalItem("SEX", "Sex"),),
                FilterEngine(variables).compile(text),
                text,
                "Overall",
            )
            result = BaselineCharacteristicsEngine(TempManager(root / "temp")).run(
                source, config
            )
            self.assertEqual(result.metadata.variables[1].label, "Overall\n(N=1)")

    def test_shift_engine_executes_regex_analysis_filter(self) -> None:
        variables = (
            VariableMetadata("USUBJID"),
            VariableMetadata("SAFFL"),
            VariableMetadata("PARAMCD"),
            VariableMetadata("AVISIT"),
            VariableMetadata("TRTA"),
            VariableMetadata("BGRD", kind="numeric"),
            VariableMetadata("PGRD", kind="numeric"),
            VariableMetadata("ANL01FL"),
        )
        population_variables = (
            VariableMetadata("USUBJID"),
            VariableMetadata("SAFFL"),
            VariableMetadata("TRT01A"),
        )
        text = "PARAMCD RE '^ALT$'"
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = make_handle(
                root,
                "ADLB",
                variables,
                (
                    ("S1", "Y", "ALT", "Week 4", "A", 0, 1, "Y"),
                    ("S2", "Y", "AST", "Week 4", "A", 0, 1, "Y"),
                ),
            )
            population = make_handle(
                root,
                "ADSL",
                population_variables,
                (("S1", "Y", "A"), ("S2", "Y", "A")),
            )
            config = ShiftTableConfig(
                "USUBJID",
                "PARAMCD",
                "AVISIT",
                "TRTA",
                "BGRD",
                "PGRD",
                "ANL01FL",
                "Y",
                (OrderedLevel("ALT", "ALT", 1), OrderedLevel("AST", "AST", 2)),
                (OrderedLevel("Week 4", "Week 4", 1),),
                (OrderedLevel("A", "A", 1),),
                (OrderedLevel(0, "0", 1), OrderedLevel(1, "1", 2)),
                FilterEngine(variables).compile(text),
                text,
                True,
                1,
                "USUBJID",
                "TRT01A",
                FilterEngine(population_variables).compile('SAFFL = "Y"'),
                'SAFFL = "Y"',
            )
            result = ShiftTableEngine(TempManager(root / "temp")).run(
                source, config, population=population
            )
            with closing(sqlite3.connect(result.database_path)) as connection:
                parameters = {
                    row[0]
                    for row in connection.execute(
                        "SELECT DISTINCT parameter_label FROM shift_table_long"
                    )
                }
            self.assertEqual(parameters, {"ALT"})

    def test_change_from_baseline_engine_executes_regex_data_filter(self) -> None:
        variables = (
            VariableMetadata("USUBJID"),
            VariableMetadata("PARAMCD"),
            VariableMetadata("AVISITN", kind="numeric"),
            VariableMetadata("TRT01A"),
            VariableMetadata("CHG", kind="numeric"),
        )
        text = "PARAMCD RE '^ALT$'"
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = make_handle(
                root,
                "ADLB",
                variables,
                (("S1", "ALT", 1, "A", 1.0), ("S2", "ALB", 1, "A", 2.0)),
            )
            config = ChangeFromBaselineConfig(
                "CHG",
                "PARAMCD",
                row_variables=("AVISITN",),
                treatment_variable="TRT01A",
                data_filter=FilterEngine(variables).compile(text),
                data_filter_text=text,
            )
            result = ChangeFromBaselineEngine(TempManager(root / "temp")).run(
                source, config
            )
            with closing(sqlite3.connect(result.database_path)) as connection:
                items = {
                    row[0]
                    for row in connection.execute('SELECT DISTINCT "ITEM" FROM dataset')
                }
            self.assertEqual(items, {"ALT"})

    def test_efficacy_engines_execute_regex_analysis_filters(self) -> None:
        continuous_variables = (
            VariableMetadata("USUBJID"),
            VariableMetadata("SAFFL"),
            VariableMetadata("PARAMCD"),
            VariableMetadata("AVISIT"),
            VariableMetadata("TRTA"),
            VariableMetadata("CHG", kind="numeric"),
        )
        population_variables = (
            VariableMetadata("USUBJID"),
            VariableMetadata("SAFFL"),
            VariableMetadata("TRT01A"),
        )
        text = "PARAMCD RE '^ALT$'"
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            continuous_source = make_handle(
                root,
                "ADEFFCONT",
                continuous_variables,
                (
                    ("C1", "Y", "ALT", "Week 4", "Placebo", 1.0),
                    ("C2", "Y", "ALT", "Week 4", "Placebo", 2.0),
                    ("T1", "Y", "ALT", "Week 4", "Drug A", 3.0),
                    ("T2", "Y", "ALT", "Week 4", "Drug A", 4.0),
                    ("C3", "Y", "AST", "Week 4", "Placebo", 9.0),
                ),
            )
            population = make_handle(
                root,
                "ADEFFPOP",
                population_variables,
                (
                    ("C1", "Y", "Placebo"),
                    ("C2", "Y", "Placebo"),
                    ("T1", "Y", "Drug A"),
                    ("T2", "Y", "Drug A"),
                    ("C3", "Y", "Placebo"),
                ),
            )
            continuous_config = EfficacyContinuousConfig(
                subject_variable="USUBJID",
                outcome_variable="CHG",
                treatment_variable="TRTA",
                control_value="Placebo",
                treatment_value="Drug A",
                control_label="Placebo",
                treatment_label="Drug A",
                context_variables=("PARAMCD", "AVISIT"),
                compiled_filter=FilterEngine(continuous_variables).compile(text),
                filter_text=text,
                population_subject_variable="USUBJID",
                population_treatment_variable="TRT01A",
                population_filter=FilterEngine(population_variables).compile(
                    'SAFFL = "Y"'
                ),
                population_filter_text='SAFFL = "Y"',
            )
            continuous_result = EfficacyContinuousEngine(
                TempManager(root / "continuous-temp")
            ).run(continuous_source, continuous_config, population=population)
            with closing(
                sqlite3.connect(continuous_result.database_path)
            ) as connection:
                contexts = {
                    row[0]
                    for row in connection.execute(
                        "SELECT DISTINCT CONTEXT FROM dataset"
                    )
                }
            self.assertTrue(contexts)
            self.assertTrue(all("ALT" in context for context in contexts))
            self.assertFalse(any("AST" in context for context in contexts))

            categorical_variables = (
                VariableMetadata("USUBJID"),
                VariableMetadata("EFFFL"),
                VariableMetadata("AVISIT"),
                VariableMetadata("TRTA"),
                VariableMetadata("STATUS"),
            )
            categorical_source = make_handle(
                root,
                "ADEFFCAT",
                categorical_variables,
                (
                    ("C1", "Y", "Week 4", "Placebo", "Responder"),
                    ("T1", "Y", "Week 4", "Drug A", "Responder"),
                    ("C2", "Y", "Week 4", "Placebo", "Responder"),
                    ("T2", "Y", "Week 4", "Drug A", "Responder"),
                ),
            )
            categorical_config = EfficacyCategoricalConfig(
                subject_variable="USUBJID",
                treatment_variable="TRTA",
                control_value="Placebo",
                treatment_value="Drug A",
                control_label="Placebo",
                treatment_label="Drug A",
                blocks=(
                    EfficacyCategoricalBlock(
                        block_id="response",
                        label="Response",
                        outcome_variable="STATUS",
                        event_values=("Responder",),
                        context_variables=("AVISIT",),
                    ),
                ),
                compiled_filter=FilterEngine(categorical_variables).compile(
                    'AVISIT RE "^Week 4$"'
                ),
                filter_text='AVISIT RE "^Week 4$"',
                population_subject_variable="USUBJID",
                population_treatment_variable="TRT01A",
                population_filter=FilterEngine(population_variables).compile(
                    'SAFFL = "Y"'
                ),
                population_filter_text='SAFFL = "Y"',
                test_method=CHI_SQUARE,
            )
            categorical_result = EfficacyCategoricalEngine(
                TempManager(root / "categorical-temp")
            ).run(categorical_source, population, categorical_config)
            self.assertGreater(categorical_result.metadata.row_count, 0)


if __name__ == "__main__":
    unittest.main()
