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
    AeWorstGradeConfig,
    AeWorstGradeEngine,
    WorstGradeLevel,
    WorstGradeThreshold,
)
from clinical_data_viewer.ae_table.worst_grade_drilldown import (
    AeWorstGradeQueryBuilder,
    build_source_filter,
    build_worst_grade_condition,
    contributing_subjects,
    lookup_cell,
)
from clinical_data_viewer.codegen.sas import SasAeWorstGradeGenerator
from clinical_data_viewer.domain import VariableMetadata
from clinical_data_viewer.table_artifacts import (
    load_runtime_configuration,
    write_artifact_bundle,
)
from clinical_data_viewer.temp_manager import TempManager
from tests.test_ae_table import handle


class AeWorstGradeTests(unittest.TestCase):
    def _config(self) -> AeWorstGradeConfig:
        return AeWorstGradeConfig(
            base=AeTableConfig(
                "SOC",
                "PT",
                "TRT",
                denominator=AeTableDenominator(
                    "population", population_treatment_variable="TRT"
                ),
            ),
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

    def test_worst_grade_rows_are_complete_and_fatal_is_a_separate_level(self):
        source_variables = tuple(
            VariableMetadata(name)
            for name in ("USUBJID", "TRT", "SOC", "PT", "GRADE", "AEOUT")
        )
        source_rows = (
            ("S1", "A", "GI", "Nausea", "1", "RECOVERED"),
            ("S1", "A", "GI", "Nausea", "3", "RECOVERED"),
            ("S2", "A", "GI", "Nausea", "4", "FATAL"),
            ("S3", "A", "GI", "Nausea", None, "RECOVERED"),
            ("S4", "B", "GI", "Nausea", "2", "RECOVERED"),
        )
        population_variables = tuple(
            VariableMetadata(name) for name in ("USUBJID", "TRT")
        )
        population_rows = (
            ("S1", "A"),
            ("S2", "A"),
            ("S3", "A"),
            ("S9", "A"),
            ("S4", "B"),
            ("S10", "B"),
        )
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = handle(root, "adae", source_variables, source_rows)
            population = handle(root, "adsl", population_variables, population_rows)
            result = AeWorstGradeEngine(TempManager(root / "temp")).run(
                source, self._config(), population
            )
            with closing(sqlite3.connect(result.database_path)) as connection:
                overall = connection.execute(
                    "SELECT grade_rule_type,grade_rank,trt_json,freq,denom "
                    "FROM ae_worst_grade_long "
                    "WHERE row_type='overall_grade' ORDER BY row_order,trt_order"
                ).fetchall()
                pt_grade_rows = connection.execute(
                    "SELECT COUNT(*) FROM ae_worst_grade_long "
                    "WHERE row_type='pt_grade' AND trt_order=1"
                ).fetchone()[0]
                threshold_row = connection.execute(
                    "SELECT result_row FROM ae_worst_grade_cell_map "
                    "WHERE row_type='overall_grade' AND grade_rule_type='threshold' "
                    "AND grade_rank=3 AND column_name='TRT_1'"
                ).fetchone()[0]

            values = {
                (rule_type, rank, treatment): (frequency, denominator)
                for rule_type, rank, treatment, frequency, denominator in overall
            }
            self.assertEqual(values[("exact", 3, '"A"')], (1, 4))
            self.assertEqual(values[("exact", 4, '"A"')], (0, 4))
            self.assertEqual(values[("fatal", 5, '"A"')], (1, 4))
            self.assertEqual(values[("threshold", 2, '"A"')], (2, 4))
            self.assertEqual(values[("threshold", 3, '"A"')], (2, 4))
            self.assertEqual(values[("threshold", 4, '"A"')], (1, 4))
            self.assertEqual(values[("missing", None, '"A"')], (1, 4))
            self.assertEqual(values[("exact", 2, '"B"')], (1, 2))
            self.assertEqual(values[("threshold", 3, '"B"')], (0, 2))
            self.assertEqual(values[("fatal", 5, None)], (1, 6))
            self.assertEqual(pt_grade_rows, 9)

            cell = lookup_cell(result, threshold_row, "TRT_1")
            self.assertIsNotNone(cell)
            condition = build_worst_grade_condition(
                source.metadata, self._config(), cell
            )
            self.assertIsNotNone(condition.derived_subject_scope)
            eligible = contributing_subjects(result, condition.derived_subject_scope)
            self.assertEqual({json.loads(value) for value in eligible}, {"S1", "S2"})
            where_sql, parameters = build_source_filter(
                source.metadata, self._config(), cell
            )
            drilldown = AeWorstGradeQueryBuilder(TempManager(root / "query-temp")).run(
                source,
                where_sql,
                parameters,
                "Worst Grade Records",
                eligible_subjects=eligible,
            )
            self.assertEqual(drilldown.metadata.row_count, 3)

            configuration = load_runtime_configuration(result.configuration_path)
            self.assertTrue(
                (
                    result.configuration_path.parent / "ae_worst_grade_input.json"
                ).is_file()
            )
            self.assertTrue(
                (
                    result.configuration_path.parent / "ae_worst_grade_snapshot.json"
                ).is_file()
            )
            self.assertEqual(configuration["type"], "ae_soc_pt_worst_grade_table")
            self.assertEqual(configuration["grade"]["fatal"]["value"], "FATAL")
            self.assertEqual(
                configuration["total"]["method"],
                "rederive_worst_then_distinct_subjects",
            )
            code = SasAeWorstGradeGenerator().generate(configuration)
            self.assertIn(
                "AE Summary by System Organ Class, Preferred Term, and Worst Grade",
                code,
            )
            self.assertNotIn("Reference engine: python_ae_soc_pt_worst_grade_v1", code)
            self.assertIn("if AEOUT = 'FATAL' then _grade_rank = 5;", code)
            self.assertIn("create table overall_worst", code)
            self.assertIn("from overall_worst as w, grade_rules as r", code)
            self.assertIn("proc transpose", code)
            self.assertIn("work.ae_soc_pt_worst_grade_long", code)

    def test_unconfigured_nonfatal_grade_is_rejected(self):
        variables = tuple(
            VariableMetadata(name)
            for name in ("USUBJID", "TRT", "SOC", "PT", "GRADE", "AEOUT")
        )
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = handle(
                root,
                "adae",
                variables,
                (("S1", "A", "GI", "Nausea", "5", "RECOVERED"),),
            )
            config = self._config()
            config = AeWorstGradeConfig(
                base=AeTableConfig("SOC", "PT", "TRT"),
                grade_variable=config.grade_variable,
                fatal_variable=config.fatal_variable,
                fatal_value=config.fatal_value,
                grade_levels=config.grade_levels,
                thresholds=config.thresholds,
            )
            with self.assertRaisesRegex(ValueError, "Unconfigured Grade value"):
                AeWorstGradeEngine(TempManager(root / "temp")).run(source, config)

    def test_review_fixture_matches_the_production_generator(self):
        fixture = Path("tests/fixtures/sas_codegen/ae_worst_grade")
        configuration = json.loads(
            (fixture / "ae_worst_grade_config.json").read_text(encoding="utf-8")
        )
        expected = (fixture / "ae_worst_grade_generated.sas").read_text(
            encoding="utf-8"
        )
        self.assertEqual(SasAeWorstGradeGenerator().generate(configuration), expected)

    def test_split_artifacts_preserve_generator_contract(self):
        fixture = Path("tests/fixtures/sas_codegen/ae_worst_grade")
        legacy = json.loads(
            (fixture / "ae_worst_grade_config.json").read_text(encoding="utf-8")
        )
        generator = SasAeWorstGradeGenerator()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "ae_worst_grade_config.json"
            write_artifact_bundle(legacy, path, run_id="ae-worst-generator-run")
            assembled = load_runtime_configuration(path)
        self.assertEqual(generator.generate(assembled), generator.generate(legacy))


if __name__ == "__main__":
    unittest.main()
