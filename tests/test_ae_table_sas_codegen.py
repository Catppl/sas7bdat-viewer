from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from clinical_data_viewer.codegen.sas import SasAeTableGenerator
from clinical_data_viewer.table_artifacts import (
    load_runtime_configuration,
    write_artifact_bundle,
)


def configuration(
    *,
    denominator="same_universe",
    include_any=True,
    include_total=True,
    treatment_type="character",
    digits=1,
):
    variables = {
        "USUBJID": {
            "type": "character",
            "label": "Subject",
            "length": 20,
            "format": "",
        },
        "TRT01A": {
            "type": treatment_type,
            "label": "Treatment",
            "length": 20,
            "format": "",
        },
        "AEBODSYS": {"type": "character", "label": "SOC", "length": 100, "format": ""},
        "AEDECOD": {"type": "character", "label": "PT", "length": 100, "format": ""},
    }
    value = {
        "type": "ae_soc_pt_table",
        "version": 1,
        "input": {
            "kind": "sas",
            "format": "sas7bdat",
            "dataset": "ADAE",
            "source_path": r"C:\data\adae.sas7bdat",
            "source_directory": r"C:\data",
        },
        "variables": variables,
        "dataset_filter": {
            "language": "sas_like",
            "text": 'TRTEMFL = "Y"',
            "ast": {
                "type": "comparison",
                "variable": "TRTEMFL",
                "operator": "=",
                "operand": {"type": "literal", "value": "Y"},
                "prefix": False,
            },
        },
        "hierarchy": {
            "type": "soc_pt",
            "soc_variable": "AEBODSYS",
            "pt_variable": "AEDECOD",
            "missing": {"policy": "exclude", "label": "Uncoded"},
        },
        "count": {"type": "distinct", "variable": "USUBJID"},
        "treatment": {
            "variable": "TRT01A",
            "missing_policy": "error",
            "level_order": "resolved",
            "resolved_levels": [
                {"value": "Placebo", "label": "Placebo"},
                {"value": "Drug A", "label": "Drug A"},
            ],
        },
        "denominator": {"type": denominator},
        "rows": {"include_any_ae": include_any, "any_ae_label": "Any AE"},
        "sort": {
            "soc": {
                "by": "total_frequency",
                "direction": "desc",
                "tie_breaker": "alphabetical",
            },
            "pt": {
                "by": "total_frequency",
                "direction": "desc",
                "tie_breaker": "alphabetical",
            },
        },
        "resolved_hierarchy": [
            {"row_type": "soc", "soc": "OLD", "pt": None, "item": "OLD", "indent": 0}
        ],
        "total": {"enabled": include_total, "method": "recompute_distinct_subjects"},
        "calculation": {
            "reference_engine": "python_ae_soc_pt_v1",
            "numerator": "distinct_subjects",
            "soc_count": "recompute_distinct_subjects",
            "pt_count": "recompute_distinct_subjects",
            "subject_missing": "exclude",
            "treatment_missing": "error",
            "percent_method": "freq_divided_by_denom_times_100",
            "total_method": "recompute_distinct_subjects",
        },
        "display": {
            "percent_digits": digits,
            "rounding": "half_up",
            "zero_denominator_display": "0 (—)",
        },
        "targets": {
            "sas": {
                "source_library": "analysis",
                "source_member": "adae",
                "output_dataset": "work.ae_soc_pt",
            }
        },
    }
    if denominator == "population":
        value["denominator"]["population"] = {
            "input": {
                "kind": "sas",
                "format": "sas7bdat",
                "dataset": "ADSL",
                "source_path": r"C:\data\adsl.sas7bdat",
                "source_directory": r"C:\data",
            },
            "variables": {
                "USUBJID": variables["USUBJID"],
                "TRT01A": variables["TRT01A"],
            },
            "filter": {
                "language": "sas_like",
                "text": 'SAFFL = "Y"',
                "ast": {
                    "type": "comparison",
                    "variable": "SAFFL",
                    "operator": "=",
                    "operand": {"type": "literal", "value": "Y"},
                    "prefix": False,
                },
            },
        }
    return value


class AeSasGeneratorTests(unittest.TestCase):
    def test_uses_ae_table_jinja_template(self):
        generator = SasAeTableGenerator()
        self.assertIn("ae_table.sas.j2", generator.environment.list_templates())

        with tempfile.TemporaryDirectory() as directory:
            template = Path(directory) / "ae_table.sas.j2"
            template.write_text("/* custom AE template */\n", encoding="utf-8")
            rendered = SasAeTableGenerator(Path(directory)).generate(configuration())
            self.assertEqual(rendered, "/* custom AE template */\n")

    def test_runtime_sort_and_transpose_columns(self):
        code = SasAeTableGenerator().generate(configuration())
        self.assertIn("proc sort data=soc_total out=soc_order", code)
        self.assertIn("descending freq soc_key soc", code)
        self.assertIn("descending p.freq, p.pt_key, p.pt", code)
        self.assertIn("proc transpose data=long_sorted out=wide prefix=col;", code)
        self.assertIn("id trt_order;", code)
        self.assertIn("idlabel trt_label;", code)
        self.assertIn("by row_order item trt_order;", code)
        self.assertIn("keep item col:;", code)
        self.assertNotIn("%macro ae_columns", code)
        self.assertNotIn("resolved_hierarchy", code)
        self.assertIn("count(distinct a._subjid)", code)
        self.assertNotIn("vvalue(", code)

    def test_generated_program_uses_clinical_style_boundaries(self):
        code = SasAeTableGenerator().generate(configuration())
        self.assertIn("AE Summary by System Organ Class and Preferred Term", code)
        self.assertIn("/* Prepare analysis data */", code)
        self.assertIn("/* Denominators */", code)
        self.assertIn("/* AE counts */", code)
        self.assertIn("/* SOC/PT order */", code)
        self.assertIn("/* Final table */", code)
        self.assertNotIn("Reference engine: python_ae_soc_pt_v1", code)
        self.assertNotIn("dictionary.tables", code)

    def test_split_artifacts_preserve_generator_contract(self):
        legacy = configuration(denominator="population")
        generator = SasAeTableGenerator()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "ae_table_config.json"
            write_artifact_bundle(legacy, path, run_id="ae-generator-run")
            assembled = load_runtime_configuration(path)
        self.assertEqual(generator.generate(assembled), generator.generate(legacy))

    def test_population_filter_is_independent(self):
        code = SasAeTableGenerator().generate(configuration(denominator="population"))
        self.assertIn("set analysis.adae", code)
        self.assertIn("libname pop ", code)
        self.assertNotIn("libname population ", code)
        self.assertIn("set pop.ADSL", code)
        self.assertIn("if SAFFL = 'Y';", code)
        self.assertNotIn("if not (SAFFL = 'Y') then delete;", code)
        self.assertIn("if TRTEMFL = 'Y';", code)
        self.assertIn("from pop0", code)
        self.assertIn("from ae0", code)

        ae_length = code.index(
            "length _trt _trt_key _soc _soc_key _pt _pt_key _subjid $200;"
        )
        ae_set = code.index("set analysis.adae;")
        pop_length = code.index("length _trt _trt_key _subjid $200;")
        pop_set = code.index("set pop.ADSL;")
        self.assertLess(ae_length, ae_set)
        self.assertLess(pop_length, pop_set)

    def test_combined_filters_stay_in_one_if_expression(self):
        cfg = configuration(denominator="population")
        cfg["dataset_filter"]["text"] = 'TRTEMFL = "Y" and AOCC01FL = "Y"'
        cfg["dataset_filter"]["ast"] = {
            "type": "boolean",
            "operator": "and",
            "left": {
                "type": "comparison",
                "variable": "TRTEMFL",
                "operator": "=",
                "operand": {
                    "type": "literal",
                    "value_type": "character",
                    "value": "Y",
                },
                "prefix": False,
            },
            "right": {
                "type": "comparison",
                "variable": "AOCC01FL",
                "operator": "=",
                "operand": {
                    "type": "literal",
                    "value_type": "character",
                    "value": "Y",
                },
                "prefix": False,
            },
        }
        code = SasAeTableGenerator().generate(cfg)
        self.assertIn("if TRTEMFL = 'Y' and AOCC01FL = 'Y';", code)
        self.assertNotIn("if (TRTEMFL = 'Y' and AOCC01FL = 'Y');", code)

    def test_population_can_use_a_different_treatment_variable(self):
        cfg = configuration(denominator="population")
        source_treatment = cfg["variables"].pop("TRT01A")
        cfg["variables"]["TRTA"] = source_treatment
        cfg["treatment"]["variable"] = "TRTA"
        cfg["denominator"]["population"]["treatment_variable"] = "TRT01A"
        code = SasAeTableGenerator().generate(cfg)
        self.assertIn("if missing(TRTA) then do;", code)
        self.assertIn("_trt = strip(TRTA);", code)
        self.assertIn("if missing(TRT01A) then do;", code)
        self.assertIn("_trt = strip(TRT01A);", code)
        self.assertIn("from pop0", code)
        self.assertIn("from ae0", code)

    def test_options_and_final_columns(self):
        code = SasAeTableGenerator().generate(
            configuration(include_any=False, include_total=False, digits=2)
        )
        self.assertNotIn("'Any AE'", code)
        self.assertNotIn("long_total", code)
        self.assertIn("12.2", code)
        self.assertIn("as item", code)

    def test_uncoded_and_xpt(self):
        cfg = configuration()
        cfg["input"]["format"] = "xpt"
        cfg["hierarchy"]["missing"]["policy"] = "uncoded"
        code = SasAeTableGenerator().generate(cfg)
        self.assertIn("libname analysis xport", code)
        self.assertIn("_soc = 'Uncoded'", code)

    def test_soc_and_pt_missing_policies_are_rendered_independently(self):
        cfg = configuration()
        cfg["hierarchy"]["missing"] = {
            "policy": "per_variable",
            "label": "Uncoded",
            "soc_policy": "uncoded",
            "pt_policy": "exclude",
        }
        code = SasAeTableGenerator().generate(cfg)
        self.assertIn("if missing(AEBODSYS) then _soc = 'Uncoded';", code)
        self.assertIn("if missing(AEDECOD) then _pt = '';", code)

    def test_numeric_treatment_uses_raw_best_format_and_case_keys(self):
        cfg = configuration(treatment_type="numeric")
        code = SasAeTableGenerator().generate(cfg)
        self.assertIn("_trt = strip(put(TRT01A, best32.));", code)
        self.assertIn("if missing(TRT01A) then do;", code)
        self.assertIn("_trt_key = lowcase(_trt);", code)
        self.assertNotIn("vvalue(TRT01A)", code)

    def test_runtime_labels_and_total_column(self):
        code = SasAeTableGenerator().generate(configuration())
        self.assertIn("trt_label = catx(' ', _trt, 'n (%)');", code)
        self.assertIn("idlabel trt_label;", code)
        self.assertIn("'Total n (%)' as trt_label", code)
        self.assertIn("keep item col:;", code)

    def test_final_output_does_not_leak_transpose_helpers(self):
        code = SasAeTableGenerator().generate(configuration())
        final = code.split("data work.ae_soc_pt;", 1)[1]
        self.assertIn("keep item col:;", final)
        for helper in ("row_order", "trt_order", "row_type", "soc", "pt", "indent"):
            self.assertNotIn(helper, final)

    def test_codegen_path_does_not_resolve_python_treatment_levels(self):
        controller = (
            Path(__file__).parents[1]
            / "clinical_data_viewer"
            / "controllers"
            / "analysis_controller.py"
        )
        source = controller.read_text(encoding="utf-8")
        section = source.split("def generate_ae_table_sas_code", 1)[1].split(
            "def drilldown_ae_table", 1
        )[0]
        self.assertNotIn("resolve_treatment_levels", section)

    def test_rejects_merge_and_invalid_numerator(self):
        cfg = configuration()
        cfg["input"]["kind"] = "merge"
        with self.assertRaisesRegex(ValueError, "merged AE"):
            SasAeTableGenerator().generate(cfg)
        cfg = configuration()
        cfg["calculation"]["numerator"] = "records"
        with self.assertRaisesRegex(ValueError, "calculation contract: numerator"):
            SasAeTableGenerator().generate(cfg)

    def test_rejects_malformed_contract(self):
        for key in ("sort", "hierarchy", "display", "calculation"):
            cfg = configuration()
            del cfg[key]
            with self.assertRaises(ValueError):
                SasAeTableGenerator().generate(cfg)


if __name__ == "__main__":
    unittest.main()
