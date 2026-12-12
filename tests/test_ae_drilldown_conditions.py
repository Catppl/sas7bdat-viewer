from __future__ import annotations

import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from clinical_data_viewer.ae_table import AeTableConfig, AeTableDenominator
from clinical_data_viewer.ae_table.conditions import (
    AeDrilldownCondition,
    And,
    DerivedWorstGradeSubjectScope,
    Equals,
    Missing,
    SourceFilter,
    VariableRef,
    WorstGradeScopeInput,
    build_ae_drilldown_condition,
    render_display,
    render_sqlite,
)
from clinical_data_viewer.ae_table.drilldown import AeTableCell
from clinical_data_viewer.domain import DatasetMetadata, VariableMetadata
from clinical_data_viewer.filter_engine import FilterEngine
from tests.test_ae_table import handle


class AeDrilldownConditionTests(unittest.TestCase):
    def _metadata(self, *names: str) -> DatasetMetadata:
        return DatasetMetadata(
            "ADAE",
            0,
            tuple(VariableMetadata(name) for name in names),
        )

    def test_source_filter_is_opaque_and_reused_by_both_renderers(self) -> None:
        variables = tuple(
            VariableMetadata(name) for name in ("USUBJID", "TRT", "SOC", "PT")
        )
        compiled = FilterEngine(variables).compile('TRT = "A"')
        config = AeTableConfig(
            "SOC",
            "PT",
            "TRT",
            dataset_filter=compiled,
            dataset_filter_text='TRT = "A"',
        )
        condition = build_ae_drilldown_condition(
            DatasetMetadata("ADAE", 0, variables),
            config,
            AeTableCell("pt", "GI", "Nausea", "A"),
        )

        self.assertIsInstance(condition, AeDrilldownCondition)
        self.assertIsInstance(condition.row_predicate, And)
        source_filter = condition.row_predicate.children[0]
        self.assertIsInstance(source_filter, SourceFilter)
        self.assertIs(source_filter.compiled_filter, compiled)
        self.assertEqual(source_filter.original_text, 'TRT = "A"')
        self.assertIn('(TRT = "A")', render_display(condition))
        self.assertIn('"TRT" = ?', render_sqlite(condition.row_predicate)[0])

    def test_uncoded_condition_has_missing_or_literal_semantics(self) -> None:
        metadata = self._metadata("USUBJID", "TRT", "SOC", "PT")
        config = AeTableConfig(
            "SOC",
            "PT",
            "TRT",
            soc_missing_policy="uncoded",
            pt_missing_policy="exclude",
        )
        condition = build_ae_drilldown_condition(
            metadata,
            config,
            AeTableCell("pt", "Uncoded", "Headache", "A"),
        )
        sql, parameters = render_sqlite(condition.row_predicate)
        self.assertIn('"SOC" IS NULL', sql)
        self.assertIn('"SOC" = ?', sql)
        self.assertEqual(parameters, ("A", "Uncoded", "Headache"))
        self.assertIn('(missing(SOC) or SOC = "Uncoded")', render_display(condition))

    def test_empty_filter_numeric_treatment_unicode_and_quoted_values(self) -> None:
        variables = (
            VariableMetadata("USUBJID"),
            VariableMetadata("TRT", kind="numeric"),
            VariableMetadata("SOC"),
            VariableMetadata("PT"),
        )
        metadata = DatasetMetadata("ADAE", 0, variables)
        config = AeTableConfig("SOC", "PT", "TRT")
        cell = AeTableCell("pt", '心臓 "関連"', "頭痛", 2)

        condition = build_ae_drilldown_condition(metadata, config, cell)
        sql, parameters = render_sqlite(condition.row_predicate)
        display = render_display(condition)

        self.assertIn('NOT ("USUBJID" IS NULL OR "USUBJID" = \'\')', sql)
        self.assertNotIn('"SOC" IS NULL', sql)
        self.assertEqual(parameters, (2, '心臓 "関連"', "頭痛"))
        self.assertIn("TRT = 2", display)
        self.assertIn('SOC = "心臓 ""関連"""', display)
        self.assertIn('PT = "頭痛"', display)

    def test_numeric_missing_and_equals_are_type_aware(self) -> None:
        condition = AeDrilldownCondition(
            And(
                (
                    # Explicit nodes verify renderer semantics without metadata lookup.
                    Missing(VariableRef("GRADE", "numeric")),
                    Equals(VariableRef("GRADE", "numeric"), 3),
                )
            )
        )
        sql, parameters = render_sqlite(condition.row_predicate)
        self.assertIn('"GRADE" IS NULL', sql)
        self.assertEqual(parameters, (3,))
        self.assertIn("missing(GRADE)", render_display(condition))
        self.assertIn("GRADE = 3", render_display(condition))

    def test_population_denominator_never_requires_soc_or_pt(self) -> None:
        metadata = self._metadata("USUBJID", "TRT01A", "SAFFL")
        population_filter = FilterEngine(metadata.variables).compile('SAFFL = "Y"')
        config = AeTableConfig(
            "SOC",
            "PT",
            "TRT",
            denominator=AeTableDenominator(
                "population", population_filter, 'SAFFL = "Y"', "TRT01A"
            ),
        )
        condition = build_ae_drilldown_condition(
            metadata,
            config,
            AeTableCell("pt", "GI", "Nausea", "A"),
            denominator=True,
        )
        sql, parameters = render_sqlite(condition.row_predicate)
        self.assertNotIn("SOC", sql)
        self.assertNotIn("PT", sql)
        self.assertIn('"TRT01A" = ?', sql)
        self.assertEqual(parameters, ("Y", "A"))

    def test_sqlite_renderer_matches_independent_expected_subjects(self) -> None:
        variables = tuple(
            VariableMetadata(name) for name in ("USUBJID", "TRT", "SOC", "PT")
        )
        rows = (
            ("S1", "A", "GI", "Nausea"),
            ("S2", "A", "GI", "Nausea"),
            ("S3", "A", "Neuro", "Nausea"),
            ("S4", "B", "GI", "Nausea"),
        )
        with tempfile.TemporaryDirectory() as directory:
            source = handle(Path(directory), "adae", variables, rows)
            config = AeTableConfig("SOC", "PT", "TRT")
            condition = build_ae_drilldown_condition(
                source.metadata,
                config,
                AeTableCell("pt", "GI", "Nausea", "A"),
            )
            sql, parameters = render_sqlite(condition.row_predicate)
            with closing(sqlite3.connect(source.database_path)) as connection:
                found = {
                    row[0]
                    for row in connection.execute(
                        f'SELECT "USUBJID" FROM dataset WHERE {sql}', parameters
                    )
                }
        self.assertEqual(found, {"S1", "S2"})

    def test_worst_grade_scope_is_parallel_and_contains_no_subject_ids(self) -> None:
        metadata = self._metadata("USUBJID", "TRT", "SOC", "PT")
        config = AeTableConfig("SOC", "PT", "TRT")
        condition = build_ae_drilldown_condition(
            metadata,
            config,
            AeTableCell("overall_grade", "GI", "Nausea", "A"),
            worst_grade_context=WorstGradeScopeInput(
                "overall_grade", "overall", "threshold", 3
            ),
        )
        scope = condition.derived_subject_scope
        self.assertIsInstance(scope, DerivedWorstGradeSubjectScope)
        self.assertEqual(
            (scope.scope_type, scope.rule_type, scope.rule_rank),
            ("overall", "threshold", 3),
        )
        self.assertNotIn("S1", repr(scope))
        sql, _ = render_sqlite(condition.row_predicate)
        self.assertIn('"SOC" IS NULL', sql)
        self.assertIn('"PT" IS NULL', sql)
        self.assertIn("Derived Worst Grade subject scope", render_display(condition))


if __name__ == "__main__":
    unittest.main()
