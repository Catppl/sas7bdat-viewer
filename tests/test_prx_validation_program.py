from __future__ import annotations

import unittest
from pathlib import Path

VALIDATION_SOURCE = (
    Path(__file__).parents[1] / "docs" / "validation" / "sas-prxmatch-v1-validation.sas"
)


class SasPrxValidationProgramTests(unittest.TestCase):
    def test_results_include_stable_profile_version(self):
        source = VALIDATION_SOURCE.read_text(encoding="utf-8")
        results_section = source.split("data work.prx_results;", 1)[1].split(
            "proc export data=work.prx_results", 1
        )[0]

        self.assertIn("%let prx_profile_version = V1;", source)
        self.assertIn("length profile_version $8", results_section)
        self.assertIn('profile_version = "&prx_profile_version";', results_section)

    def test_validation_uses_lengthc_only(self):
        source = VALIDATION_SOURCE.read_text(encoding="utf-8")

        self.assertNotIn("lengthb(", source.lower())
        self.assertGreaterEqual(source.lower().count("lengthc(source_value)"), 4)

    def test_unsupported_probe_uses_explicit_rows_for_embedded_semicolons(self):
        source = VALIDATION_SOURCE.read_text(encoding="utf-8")
        section = source.split("data work.prx_unsupported_patterns;", 1)[1].split(
            "run;", 1
        )[0]

        self.assertNotIn("datalines", section.lower())
        self.assertIn("case_id = 'multiple_statement';", section)
        self.assertIn(
            "pattern_literal = '/ABC/; data x;';",
            section,
        )
        self.assertIn("error_class = 'multiple_statement';", section)


if __name__ == "__main__":
    unittest.main()
