from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from clinical_data_viewer.codegen.sas import SasShiftTableGenerator
from clinical_data_viewer.shift_table import build_shift_table_configuration
from clinical_data_viewer.table_artifacts import (
    load_runtime_configuration,
    write_artifact_bundle,
)
from tests.test_shift_table import (
    make_analysis,
    make_config,
    make_population,
    make_two_way_analysis,
    make_two_way_config,
)


class ShiftTableSasCodegenTests(unittest.TestCase):
    def test_split_artifacts_preserve_shift_generator_input(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = make_analysis(
                root,
                (("S1", "Y", "ALT", "Week 4", "A", 0, 1, "Y"),),
            )
            population = make_population(root, (("S1", "Y", "A"),))
            legacy = build_shift_table_configuration(
                source, make_config(source, population), population=population
            )
            path = root / "shift_table_config.json"
            write_artifact_bundle(legacy, path, run_id="shift-codegen")
            assembled = load_runtime_configuration(path)
            generator = SasShiftTableGenerator()
            self.assertEqual(assembled, legacy)
            self.assertEqual(generator.generate(assembled), generator.generate(legacy))

    def test_two_way_overall_generator_uses_direction_flags_and_row_denominators(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = make_two_way_analysis(
                root,
                (("S1", "Y", "ALT", "Week 4", 0, 1, None, "Y", "Y"),),
            )
            population = make_population(root, (("S1", "Y", "A"),))
            configuration = build_shift_table_configuration(
                source,
                make_two_way_config(source, population),
                population=population,
            )

            code = SasShiftTableGenerator().generate(configuration)
            folded = code.casefold()

            self.assertEqual(configuration["version"], 2)
            self.assertIn("shift table builder - two-way overall", folded)
            self.assertIn("count(distinct usubjid) into :n trimmed", folded)
            self.assertIn("if incfl ne 'y' then delete;", folded)
            self.assertIn("if decfl ne 'y' then delete;", folded)
            self.assertIn("if missing(bgrd) then base_ord = 1;", folded)
            self.assertIn("if missing(igrd) then post_ord = 1;", folded)
            self.assertIn("if missing(dgrd) then post_ord = 1;", folded)
            self.assertIn("data row_den;", folded)
            self.assertIn("left join row_den as d", folded)
            self.assertIn("inc_blank", folded)
            self.assertIn("dec_blank", folded)
            self.assertNotIn("trta", folded)
            self.assertNotIn("libname ", folded)

    def test_review_fixture_is_generated_from_json_contract(self) -> None:
        fixture_dir = Path(__file__).parent / "fixtures" / "sas_codegen" / "shift_table"
        configuration = json.loads(
            (fixture_dir / "shift_table_config.json").read_text()
        )
        expected = (fixture_dir / "shift_table_generated.sas").read_text()

        self.assertEqual(SasShiftTableGenerator().generate(configuration), expected)

    def test_two_way_review_fixture_is_generated_from_json_contract(self) -> None:
        fixture_dir = (
            Path(__file__).parent / "fixtures" / "sas_codegen" / "shift_table_two_way"
        )
        configuration = json.loads(
            (fixture_dir / "shift_table_two_way_config.json").read_text()
        )
        expected = (fixture_dir / "shift_table_two_way_generated.sas").read_text()

        self.assertEqual(SasShiftTableGenerator().generate(configuration), expected)

    def test_generator_uses_one_source_and_distinct_subject_counts(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = make_analysis(
                root,
                (("S1", "Y", "AST", "Week 4", "A", 0, 1, "Y"),),
            )
            population = make_population(root, (("S1", "Y", "A"),))
            configuration = build_shift_table_configuration(
                source, make_config(source, population), population=population
            )
            code = SasShiftTableGenerator().generate(configuration)
            folded = code.casefold()
            self.assertIn("data adlb;", folded)
            self.assertNotIn("data parm_ord;", folded)
            self.assertNotIn("data visit_ord;", folded)
            self.assertNotIn("data trt_ord;", folded)
            self.assertNotIn("data grade_ord;", folded)
            self.assertNotIn("data raw;", folded)
            self.assertNotIn("create table src as", folded)
            self.assertNotRegex(code, r"\n[ \t]*\n[ \t]*\n")
            self.assertLess(
                code.index("/* 1. Calculate Population N */"),
                code.index("data adlb;"),
            )
            self.assertIn("create table cell_n as", folded)
            self.assertIn("count(distinct usubjid) as subject_n", folded)
            self.assertIn("count(distinct usubjid) as denominator_n", folded)
            self.assertNotIn("count(*) as subject_n", folded)
            self.assertNotIn("count(*) as denominator_n", folded)
            self.assertIn("data shift_cnt;", folded)
            self.assertIn("data shift_shell;", folded)
            self.assertEqual(folded.count("create table work.shift_table_long as"), 1)
            self.assertNotIn("create table detail as", folded)
            self.assertNotIn("create table total_detail as", folded)
            self.assertIn("if denominator_n > 0 then do;", folded)
            self.assertIn("work.shift_table_long", folded)
            self.assertIn("work.shift_table", folded)
            self.assertIn("proc transpose", folded)
            self.assertIn(
                "select count(distinct usubjid) into :n1 trimmed from adam.adsl where",
                folded,
            )
            self.assertNotIn("%let n1=&n1;", folded)
            self.assertIn(
                "strip(put(subject_n, best.)) || ' (' || strip(put(percent_value, 5.1)) || ')'",
                folded,
            )
            self.assertNotIn("libname ", folded)
            self.assertNotIn("delete shift_table", folded)

    def test_generator_preserves_configured_order_labels_and_optional_total(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = make_analysis(
                root,
                (("S1", "Y", "AST", "Week 4", "A", 0, 1, "Y"),),
            )
            population = make_population(root, (("S1", "Y", "A"),))
            configuration = build_shift_table_configuration(
                source, make_config(source, population), population=population
            )
            code = SasShiftTableGenerator().generate(configuration)
            self.assertLess(
                code.index("PARAMCD = 'AST'"), code.index("PARAMCD = 'ALT'")
            )
            self.assertLess(
                code.index("AVISIT = 'Week 4'"), code.index("AVISIT = 'Week 8'")
            )
            self.assertIn("Total (N=&nt)", code)
            self.assertIn("do trt_ord = 1 to 3;", code)
            self.assertIn("do base_ord = 1 to 4;", code)
            self.assertNotIn("total_detail", code)

    def test_generator_omits_overall_total_tables_and_columns_when_disabled(
        self,
    ) -> None:
        fixture_dir = Path(__file__).parent / "fixtures" / "sas_codegen" / "shift_table"
        configuration = json.loads(
            (fixture_dir / "shift_table_config.json").read_text()
        )
        configuration["calculation"]["include_overall_total"] = False

        code = SasShiftTableGenerator().generate(configuration)
        folded = code.casefold()

        self.assertIn("do trt_ord = 1 to 2;", folded)
        self.assertNotIn("create table den_all as", folded)
        self.assertNotIn("total_all", folded)
        self.assertNotIn("into :nt", folded)

    def test_generator_uses_safe_source_work_name_for_work_library(self) -> None:
        fixture_dir = Path(__file__).parent / "fixtures" / "sas_codegen" / "shift_table"
        configuration = json.loads(
            (fixture_dir / "shift_table_config.json").read_text()
        )
        configuration["targets"]["sas"]["source_library"] = "work"

        code = SasShiftTableGenerator().generate(configuration)

        self.assertIn("data adlb_src;", code)
        self.assertIn("set work.adlb;", code)

    def test_generator_rejects_wrong_contract_and_merge_source(self) -> None:
        generator = SasShiftTableGenerator()
        with self.assertRaisesRegex(ValueError, "not a Shift Table"):
            generator.generate({"type": "other", "version": 1})
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = make_analysis(
                root,
                (("S1", "Y", "AST", "Week 4", "A", 0, 1, "Y"),),
            )
            population = make_population(root, (("S1", "Y", "A"),))
            configuration = build_shift_table_configuration(
                source, make_config(source, population), population=population
            )
            configuration["input"]["kind"] = "merge"
            with self.assertRaisesRegex(ValueError, "merged"):
                generator.generate(configuration)


if __name__ == "__main__":
    unittest.main()
