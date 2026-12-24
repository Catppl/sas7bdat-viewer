from __future__ import annotations

import json
import unittest
from pathlib import Path

from clinical_data_viewer.codegen.sas import SasEfficacyCategoricalGenerator


class EfficacyCategoricalSasCodegenTests(unittest.TestCase):
    @staticmethod
    def fixture() -> tuple[Path, dict[str, object]]:
        directory = (
            Path(__file__).parent / "fixtures" / "sas_codegen" / "efficacy_categorical"
        )
        configuration = json.loads(
            (directory / "efficacy_categorical_config.json").read_text(encoding="utf-8")
        )
        return directory, configuration

    def test_review_fixture_is_generated_from_json_contract(self) -> None:
        directory, configuration = self.fixture()
        expected = (directory / "efficacy_categorical_generated.sas").read_text(
            encoding="utf-8"
        )
        self.assertEqual(
            SasEfficacyCategoricalGenerator().generate(configuration), expected
        )

    def test_direction_population_test_and_models_are_explicit(self) -> None:
        _directory, configuration = self.fixture()
        code = SasEfficacyCategoricalGenerator().generate(configuration)
        self.assertIn("Efficacy Categorical Analysis", code)
        self.assertNotIn("Efficacy Categorical Analysis, JSON v1", code)
        self.assertIn("/* Calculate population N for the two table headers. */", code)
        self.assertIn(
            "risk_difference = 100 * (treatment_event_n / treatment_n - control_event_n / control_n);",
            code,
        )
        self.assertIn("select count(distinct USUBJID) into :n1 trimmed", code)
        self.assertIn("tables trt*event / chisq expected;", code)
        self.assertIn("expected 2x2 cell count below 5", code)
        self.assertIn("proc logistic", code.casefold())
        self.assertIn("model event(event='1') = trt REGION;", code)
        self.assertIn("if TRTA = 'Placebo' then trt = 0;", code)
        self.assertIn("/* Combine only standardized display datasets. */", code)
        self.assertNotIn("_unstrat_pe", code)
        self.assertNotIn("_unstrat_or", code)
        self.assertNotIn("libname ", code.casefold())
        self.assertNotIn("yates", code.casefold())

    def test_fisher_is_manual_and_does_not_emit_chi_square_warning(self) -> None:
        _directory, configuration = self.fixture()
        configuration["calculation"]["categorical_test"] = "fisher_exact"  # type: ignore[index]
        code = SasEfficacyCategoricalGenerator().generate(configuration)
        self.assertIn("exact fisher;", code)
        self.assertNotIn("tables trt*event / chisq expected;", code)
        self.assertNotIn("expected 2x2 cell count below 5", code)


if __name__ == "__main__":
    unittest.main()
