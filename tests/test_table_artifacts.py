from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from clinical_data_viewer.codegen.sas import SasRuleBasedGenerator
from clinical_data_viewer.table_artifacts import (
    ArtifactContractError,
    assemble_runtime_configuration,
    load_artifact_bundle,
    load_runtime_configuration,
    write_artifact_bundle,
)


def _configuration(*, levels=None, hierarchy=None) -> dict[str, object]:
    return {
        "type": "ae_soc_pt_table",
        "version": 1,
        "input": {
            "kind": "sas",
            "format": "sas7bdat",
            "dataset": "ADAE",
            "source_path": "/study/ADAE.sas7bdat",
            "source_directory": "/study",
        },
        "variables": {
            "USUBJID": {
                "type": "character",
                "label": "Subject",
                "length": 20,
                "format": "",
            }
        },
        "dataset_filter": {
            "language": "sas_like",
            "text": 'SAFFL = "Y"',
            "ast": {"type": "comparison"},
        },
        "hierarchy": {"type": "soc_pt"},
        "count": {"type": "distinct", "variable": "USUBJID"},
        "treatment": {
            "variable": "TRT01A",
            "missing_policy": "error",
            "level_order": "resolved",
            "resolved_levels": levels if levels is not None else [],
        },
        "denominator": {
            "type": "population",
            "population": {
                "input": {
                    "kind": "sas",
                    "format": "sas7bdat",
                    "dataset": "ADSL",
                    "source_path": "/study/ADSL.sas7bdat",
                    "source_directory": "/study",
                },
                "variables": {
                    "USUBJID": {
                        "type": "character",
                        "label": "Subject",
                        "length": 20,
                        "format": "",
                    }
                },
                "treatment_variable": "TRT01A",
                "filter": {"language": "sas_like", "text": "", "ast": None},
            },
        },
        "rows": {"include_any_ae": True, "any_ae_label": "Any AE"},
        "resolved_hierarchy": hierarchy if hierarchy is not None else [],
        "targets": {
            "sas": {
                "source_library": "analysis",
                "source_member": "adae",
                "population_member": "adsl",
                "output_dataset": "work.ae_soc_pt",
            }
        },
    }


def _minimal_configuration(builder_type: str) -> dict[str, object]:
    value = _configuration()
    value["type"] = builder_type
    value["denominator"] = {"type": "same_universe"}
    value.pop("resolved_hierarchy")
    return value


class TableArtifactTests(unittest.TestCase):
    def test_round_trip_keeps_business_mapping_and_separates_payloads(self) -> None:
        original = _configuration(
            levels=[{"value": "A", "label": "Drug A"}],
            hierarchy=[{"row_type": "any", "item": "Any AE"}],
        )
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "ae_table_config.json"
            bundle = write_artifact_bundle(original, path, run_id="run-001")

            config_envelope = json.loads(path.read_text(encoding="utf-8"))
            input_envelope = json.loads(
                (path.parent / "ae_table_input.json").read_text(encoding="utf-8")
            )
            snapshot_envelope = json.loads(
                (path.parent / "ae_table_snapshot.json").read_text(encoding="utf-8")
            )
            self.assertEqual(bundle.run_id, "run-001")
            self.assertNotIn("input", config_envelope["payload"])
            self.assertNotIn("variables", config_envelope["payload"])
            self.assertNotIn("resolved_hierarchy", config_envelope["payload"])
            self.assertNotIn("resolved_levels", config_envelope["payload"]["treatment"])
            self.assertIn("source", input_envelope["payload"])
            self.assertIn("population", input_envelope["payload"])
            self.assertEqual(
                snapshot_envelope["payload"]["treatment"]["resolved_levels"],
                [{"value": "A", "label": "Drug A"}],
            )
            self.assertEqual(
                load_runtime_configuration(path),
                original,
            )

    def test_required_empty_snapshot_is_persisted_and_valid(self) -> None:
        original = _configuration(levels=[], hierarchy=[])
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "ae_table_config.json"
            write_artifact_bundle(original, path, run_id="run-empty")
            snapshot_path = path.parent / "ae_table_snapshot.json"
            self.assertTrue(snapshot_path.is_file())
            bundle = load_artifact_bundle(path)
            self.assertTrue(bundle.snapshot_required)
            self.assertTrue(bundle.snapshot_present)
            self.assertEqual(
                bundle.snapshot,
                {"treatment": {"resolved_levels": []}, "resolved_hierarchy": []},
            )
            self.assertEqual(load_runtime_configuration(path), original)

    def test_missing_required_snapshot_is_not_treated_as_empty(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "ae_table_config.json"
            write_artifact_bundle(_configuration(), path)
            (path.parent / "ae_table_snapshot.json").unlink()
            with self.assertRaisesRegex(ArtifactContractError, "snapshot"):
                load_artifact_bundle(path)

    def test_mismatched_artifact_run_id_fails(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "ae_table_config.json"
            write_artifact_bundle(_configuration(), path, run_id="run-a")
            snapshot_path = path.parent / "ae_table_snapshot.json"
            snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
            snapshot["run_id"] = "run-b"
            snapshot_path.write_text(
                json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ArtifactContractError, "run IDs"):
                load_artifact_bundle(path)

    def test_legacy_mixed_v1_is_read_without_rewriting(self) -> None:
        original = _configuration(
            levels=[{"value": "P", "label": "Placebo"}],
            hierarchy=[{"row_type": "soc", "item": "GI"}],
        )
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "ae_table_config.json"
            path.write_text(
                json.dumps(original, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            loaded = load_artifact_bundle(path)
            self.assertEqual(assemble_runtime_configuration(loaded), original)
            self.assertFalse((path.parent / "ae_table_input.json").exists())
            self.assertFalse((path.parent / "ae_table_snapshot.json").exists())

    def test_all_first_batch_builders_use_their_sibling_artifact_names(self) -> None:
        cases = (
            ("ae_soc_pt_table", "ae_table"),
            ("ae_soc_pt_worst_grade_table", "ae_worst_grade"),
            ("rule_based_table", "rule_based"),
            ("categorical_table", "categorical"),
        )
        for configuration_type, prefix in cases:
            with self.subTest(configuration_type=configuration_type):
                configuration = _minimal_configuration(configuration_type)
                with tempfile.TemporaryDirectory() as temporary:
                    path = Path(temporary) / f"{prefix}_config.json"
                    write_artifact_bundle(configuration, path)
                    self.assertTrue((path.parent / f"{prefix}_input.json").is_file())
                    self.assertTrue((path.parent / f"{prefix}_snapshot.json").is_file())
                    self.assertEqual(load_runtime_configuration(path), configuration)

    def test_assembled_new_bundle_preserves_sas_generator_input(self) -> None:
        fixture_dir = Path(__file__).parent / "fixtures" / "sas_codegen" / "rule_based"
        legacy = json.loads(
            (fixture_dir / "rule_based_config.json").read_text(encoding="utf-8")
        )
        generator = SasRuleBasedGenerator()
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "rule_based_config.json"
            write_artifact_bundle(legacy, path, run_id="generator-run")
            assembled = load_runtime_configuration(path)
            self.assertEqual(assembled, legacy)
            self.assertEqual(generator.generate(assembled), generator.generate(legacy))


if __name__ == "__main__":
    unittest.main()
