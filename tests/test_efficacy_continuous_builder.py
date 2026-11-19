from __future__ import annotations

import importlib.util
import os
import unittest

from clinical_data_viewer.domain import DatasetMetadata, VariableMetadata

PYSIDE_AVAILABLE = importlib.util.find_spec("PySide6") is not None


@unittest.skipUnless(PYSIDE_AVAILABLE, "PySide6 is not installed")
class EfficacyContinuousBuilderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication

        cls.application = QApplication.instance() or QApplication([])

    def test_builder_exposes_only_the_approved_phase_one_controls(self) -> None:
        from clinical_data_viewer.ui.efficacy_continuous_builder import (
            EfficacyContinuousBuilder,
        )

        analysis = DatasetMetadata(
            "ADLB",
            2,
            (
                VariableMetadata("USUBJID"),
                VariableMetadata("SAFFL"),
                VariableMetadata("PARAMCD"),
                VariableMetadata("AVISIT"),
                VariableMetadata("TRTA"),
                VariableMetadata("CHG", kind="numeric"),
            ),
        )
        population = DatasetMetadata(
            "ADSL",
            2,
            (
                VariableMetadata("USUBJID"),
                VariableMetadata("SAFFL"),
                VariableMetadata("TRT01A"),
            ),
        )
        builder = EfficacyContinuousBuilder()
        builder.set_dataset(analysis, "/data/adlb.sas7bdat", 'SAFFL = "Y"')
        builder.set_population_dataset(population, "/data/adsl.sas7bdat", 'SAFFL = "Y"')
        builder.subject_variable.setCurrentIndex(
            builder.subject_variable.findData("USUBJID")
        )
        builder.outcome_variable.setCurrentIndex(
            builder.outcome_variable.findData("CHG")
        )
        builder.treatment_variable.setCurrentIndex(
            builder.treatment_variable.findData("TRTA")
        )
        builder.context_variables.set_variables((("PARAMCD", True), ("AVISIT", True)))
        builder.control_value.setText("Placebo")
        builder.treatment_value.setText("Drug A")
        builder.population_subject_variable.setCurrentIndex(
            builder.population_subject_variable.findData("USUBJID")
        )
        builder.population_treatment_variable.setCurrentIndex(
            builder.population_treatment_variable.findData("TRT01A")
        )

        selection = builder.selection()
        self.assertEqual(selection.outcome_variable, "CHG")
        self.assertEqual(selection.context_variables, ("PARAMCD", "AVISIT"))
        self.assertEqual(selection.method, "welch")
        self.assertEqual(selection.control_value_text, "Placebo")
        self.assertEqual(selection.treatment_value_text, "Drug A")
        self.assertTrue(selection.include_summary)
        self.assertTrue(selection.include_analysis)
        self.assertEqual(
            selection.summary_statistics,
            (
                "n",
                "mean",
                "sd",
                "se",
                "ci80_mean",
                "ci95_mean",
                "median",
                "q1_q3",
                "min_max",
            ),
        )
        builder.summary_section.setChecked(False)
        builder.analysis_items["se"].setChecked(False)
        selection = builder.selection()
        self.assertFalse(selection.include_summary)
        self.assertNotIn("se", selection.analysis_statistics)
        self.assertFalse(hasattr(builder, "include_total"))
        self.assertFalse(hasattr(builder, "adjusted_model"))
        builder.close()


if __name__ == "__main__":
    unittest.main()
