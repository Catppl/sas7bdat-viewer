from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from clinical_data_viewer.codegen.sas import SasEfficacyContinuousGenerator


class EfficacyContinuousSasCodegenTests(unittest.TestCase):
    @staticmethod
    def fixture() -> tuple[Path, dict[str, object]]:
        directory = (
            Path(__file__).parent / "fixtures" / "sas_codegen" / "efficacy_continuous"
        )
        configuration = json.loads(
            (directory / "efficacy_continuous_config.json").read_text(encoding="utf-8")
        )
        return directory, configuration

    def test_review_fixture_is_generated_from_json_contract(self) -> None:
        directory, configuration = self.fixture()
        expected = (directory / "efficacy_continuous_generated.sas").read_text(
            encoding="utf-8"
        )
        self.assertEqual(
            SasEfficacyContinuousGenerator().generate(configuration), expected
        )

    def test_direction_method_and_scope_are_explicit(self) -> None:
        _directory, configuration = self.fixture()
        code = SasEfficacyContinuousGenerator().generate(configuration)
        self.assertIn("Efficacy Continuous Analysis", code)
        self.assertNotIn("Efficacy Continuous Table, JSON v1", code)
        self.assertIn("/* Calculate population N for the two table headers. */", code)
        folded = code.casefold()
        self.assertIn("difference = treatment_mean - control_mean;", code)
        self.assertIn("where Method = 'Satterthwaite';", code)
        self.assertIn("'No' as automatic_selection", code)
        self.assertIn("proc ttest", folded)
        self.assertIn("proc univariate", folded)
        self.assertLess(folded.index("proc univariate"), folded.index("proc ttest"))
        self.assertIn("non-normal distribution detected by Shapiro-Wilk", code)
        self.assertIn("unequal variances detected by the Folded F test", code)
        self.assertIn("if pValue <= 0.05 then put", code)
        self.assertIn("if Probf <= 0.05 then put", code)
        self.assertNotIn("proc npar1way", folded)
        self.assertNotIn("statistic = 'adjusted analysis'", folded)
        self.assertNotIn("total (n=", folded)

    def test_population_n_precedes_analysis_and_no_libname_is_generated(self) -> None:
        _directory, configuration = self.fixture()
        code = SasEfficacyContinuousGenerator().generate(configuration)
        self.assertLess(code.index("data adsl_pop;"), code.index("data adlb;"))
        self.assertIn(
            "select count(distinct USUBJID) into :n1 trimmed from adsl_pop",
            code,
        )
        self.assertIn('control="Placebo (N=&n1)"', code)
        self.assertIn('treatment="Drug A (N=&n2)"', code)
        self.assertNotIn("libname ", code.casefold())
        self.assertNotRegex(code, r"\n[ \t]*\n[ \t]*\n")
        self.assertIn("excluded &missing_context_n records", code)

    def test_pooled_method_is_rendered_without_automatic_selection(self) -> None:
        _directory, configuration = self.fixture()
        configuration["calculation"]["method"] = "pooled"  # type: ignore[index]
        code = SasEfficacyContinuousGenerator().generate(configuration)
        self.assertIn("where Method = 'Pooled';", code)
        self.assertIn("pooled_variance =", code)
        self.assertNotIn("if variance_p", code.casefold())

    def test_summary_only_selection_omits_analysis_code_and_unselected_rows(
        self,
    ) -> None:
        _directory, configuration = self.fixture()
        sections = configuration["display"]["sections"]  # type: ignore[index]
        sections["summary"] = {  # type: ignore[index]
            "enabled": True,
            "statistics": ["mean", "min_max"],
        }
        sections["unadjusted_analysis"] = {  # type: ignore[index]
            "enabled": False,
            "statistics": [],
        }
        code = SasEfficacyContinuousGenerator().generate(configuration)
        self.assertIn("statistic = 'Summary statistics'", code)
        self.assertIn("statistic = 'Mean'", code)
        self.assertIn("statistic = 'Min, Max'", code)
        self.assertNotIn("statistic = 'Median'", code)
        self.assertNotIn("statistic = 'Unadjusted analysis'", code)
        self.assertNotIn("proc ttest", code.casefold())
        self.assertNotIn("proc univariate", code.casefold())

    def test_analysis_only_selection_uses_only_requested_rows(self) -> None:
        _directory, configuration = self.fixture()
        sections = configuration["display"]["sections"]  # type: ignore[index]
        sections["summary"] = {"enabled": False, "statistics": []}  # type: ignore[index]
        sections["unadjusted_analysis"] = {  # type: ignore[index]
            "enabled": True,
            "statistics": ["estimate", "p_value"],
        }
        code = SasEfficacyContinuousGenerator().generate(configuration)
        self.assertNotIn("statistic = 'Summary statistics'", code)
        self.assertIn("statistic = 'Unadjusted analysis'", code)
        self.assertIn("statistic = 'Estimate'", code)
        self.assertIn("statistic = 'p-value'", code)
        self.assertNotIn("statistic = '80% CI'", code)
        self.assertIn("proc ttest", code.casefold())

    def test_legacy_json_without_sections_keeps_all_rows(self) -> None:
        _directory, configuration = self.fixture()
        del configuration["display"]["sections"]  # type: ignore[index]
        code = SasEfficacyContinuousGenerator().generate(configuration)
        self.assertIn("statistic = 'Summary statistics'", code)
        self.assertIn("statistic = 'Unadjusted analysis'", code)
        self.assertIn("statistic = 'Median'", code)
        self.assertIn("statistic = 'p-value'", code)

    def test_custom_template_is_supported(self) -> None:
        _directory, configuration = self.fixture()
        with tempfile.TemporaryDirectory() as temporary:
            Path(temporary, "efficacy_continuous.sas.j2").write_text(
                "/* custom efficacy continuous */\n", encoding="utf-8"
            )
            code = SasEfficacyContinuousGenerator(Path(temporary)).generate(
                configuration
            )
        self.assertEqual(code, "/* custom efficacy continuous */\n")


if __name__ == "__main__":
    unittest.main()
