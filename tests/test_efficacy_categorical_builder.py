from __future__ import annotations

import importlib.util
import os
import unittest

from clinical_data_viewer.domain import DatasetMetadata, VariableMetadata

PYSIDE_AVAILABLE = importlib.util.find_spec("PySide6") is not None


@unittest.skipUnless(PYSIDE_AVAILABLE, "PySide6 is not installed")
class EfficacyCategoricalBuilderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication

        cls.application = QApplication.instance() or QApplication([])

    @staticmethod
    def analysis_metadata() -> DatasetMetadata:
        return DatasetMetadata(
            "ADEFF",
            4,
            (
                VariableMetadata("USUBJID"),
                VariableMetadata("TRTA"),
                VariableMetadata("AVISIT"),
                VariableMetadata("PARAMCD"),
                VariableMetadata("AVALC"),
                VariableMetadata("REGION"),
            ),
        )

    @staticmethod
    def population_metadata() -> DatasetMetadata:
        return DatasetMetadata(
            "ADSL",
            4,
            (
                VariableMetadata("USUBJID"),
                VariableMetadata("TRT01A"),
            ),
        )

    def test_builder_collects_multiple_ordered_analysis_blocks(self) -> None:
        from clinical_data_viewer.ui.efficacy_categorical_builder import (
            AnalysisBlockEditor,
            EfficacyCategoricalBuilder,
        )

        builder = EfficacyCategoricalBuilder()
        builder.set_dataset(self.analysis_metadata(), "/data/adeff.sas7bdat")
        builder.set_population_dataset(
            self.population_metadata(), "/data/adsl.sas7bdat"
        )
        builder.subject_variable.setCurrentIndex(
            builder.subject_variable.findData("USUBJID")
        )
        builder.treatment_variable.setCurrentIndex(
            builder.treatment_variable.findData("TRTA")
        )
        builder.population_subject_variable.setCurrentIndex(
            builder.population_subject_variable.findData("USUBJID")
        )
        builder.population_treatment_variable.setCurrentIndex(
            builder.population_treatment_variable.findData("TRT01A")
        )
        builder.control_value.setText("Placebo")
        builder.treatment_value.setText("Drug A")

        first = builder.blocks.widget(0)
        self.assertIsInstance(first, AnalysisBlockEditor)
        first.outcome_variable.setCurrentIndex(first.outcome_variable.findData("AVALC"))
        first.event_values.setText("Responder")
        first.context_variables.set_variables((("PARAMCD", True), ("AVISIT", True)))
        first.strata_variables.set_variables((("REGION", True),))
        first.strata_reference_values.setText("North America")
        first.include_stratified.setChecked(True)

        builder.add_block()
        second = builder.blocks.widget(1)
        self.assertIsInstance(second, AnalysisBlockEditor)
        second.outcome_variable.setCurrentIndex(
            second.outcome_variable.findData("AVALC")
        )
        second.event_values.setText("Improved|Stable")

        selection = builder.selection()
        self.assertEqual(len(selection.blocks), 2)
        self.assertEqual(selection.blocks[0].context_variables, ("PARAMCD", "AVISIT"))
        self.assertEqual(selection.blocks[0].strata_variables, ("REGION",))
        self.assertEqual(selection.blocks[1].event_values_text, "Improved|Stable")
        self.assertFalse(hasattr(builder, "include_total"))
        builder.close()

    def test_source_refresh_preserves_block_variable_selections(self) -> None:
        from clinical_data_viewer.ui.efficacy_categorical_builder import (
            AnalysisBlockEditor,
            EfficacyCategoricalBuilder,
        )

        builder = EfficacyCategoricalBuilder()
        metadata = self.analysis_metadata()
        builder.set_dataset(metadata, "/data/adeff.sas7bdat")
        block = builder.blocks.widget(0)
        self.assertIsInstance(block, AnalysisBlockEditor)
        block.outcome_variable.setCurrentIndex(block.outcome_variable.findData("AVALC"))
        block.context_variables.set_variables((("PARAMCD", True), ("AVISIT", True)))
        block.strata_variables.set_variables((("REGION", True),))

        builder.set_dataset(metadata, "/data/adeff.sas7bdat")

        selection = block.selection()
        self.assertEqual(selection.outcome_variable, "AVALC")
        self.assertEqual(selection.context_variables, ("PARAMCD", "AVISIT"))
        self.assertEqual(selection.strata_variables, ("REGION",))
        builder.close()

    def test_run_requires_both_analysis_and_population_sources(self) -> None:
        from clinical_data_viewer.ui.efficacy_categorical_builder import (
            EfficacyCategoricalBuilder,
        )

        builder = EfficacyCategoricalBuilder()
        self.assertFalse(builder.run_button.isEnabled())
        builder.set_dataset(self.analysis_metadata(), "/data/adeff.sas7bdat")
        self.assertFalse(builder.run_button.isEnabled())
        builder.set_population_dataset(
            self.population_metadata(), "/data/adsl.sas7bdat"
        )
        self.assertTrue(builder.run_button.isEnabled())
        builder.close()


if __name__ == "__main__":
    unittest.main()
