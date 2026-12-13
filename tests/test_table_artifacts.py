from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from clinical_data_viewer.codegen.sas import SasRuleBasedGenerator
from clinical_data_viewer.table_artifacts import (
    ArtifactContractError,
    assemble_runtime_configuration,
    load_artifact_bundle,
    load_runtime_configuration,
    write_artifact_bundle,
)
from clinical_data_viewer.table_artifacts import assembly as artifact_assembly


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
            self.assertEqual(input_envelope["payload"]["source"]["role"], "source")
            self.assertEqual(
                input_envelope["payload"]["population"]["role"], "population"
            )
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

    def test_stale_proc_means_snapshot_is_removed_after_successful_write(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / "proc_means_config.json"
            stale = root / "proc_means_snapshot.json"
            stale.write_text("stale", encoding="utf-8")
            unrelated = root / "keep.txt"
            unrelated.write_text("keep", encoding="utf-8")

            write_artifact_bundle(_minimal_configuration("proc_means"), path)

            self.assertFalse(stale.exists())
            self.assertEqual(unrelated.read_text(encoding="utf-8"), "keep")
            self.assertFalse(load_artifact_bundle(path).snapshot_present)

    def test_stale_shift_snapshot_is_removed_after_successful_write(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / "shift_table_config.json"
            stale = root / "shift_table_snapshot.json"
            stale.write_text("stale", encoding="utf-8")
            unrelated = root / "keep.txt"
            unrelated.write_text("keep", encoding="utf-8")
            configuration = _minimal_configuration("shift_table")
            configuration["variable_metadata"] = configuration.pop("variables")

            write_artifact_bundle(configuration, path)

            self.assertFalse(stale.exists())
            self.assertEqual(unrelated.read_text(encoding="utf-8"), "keep")
            self.assertFalse(load_artifact_bundle(path).snapshot_present)

    def test_required_snapshot_is_not_removed_by_non_applicable_cleanup(self) -> None:
        original = _configuration(levels=[], hierarchy=[])
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / "ae_table_config.json"
            stale = root / "ae_table_snapshot.json"
            stale.write_text("unrelated stale content", encoding="utf-8")

            write_artifact_bundle(original, path)

            self.assertTrue(stale.exists())
            self.assertNotEqual(
                stale.read_text(encoding="utf-8"), "unrelated stale content"
            )
            self.assertTrue(load_artifact_bundle(path).snapshot_present)

    def test_stale_snapshot_is_restored_when_replacement_fails(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / "proc_means_config.json"
            write_artifact_bundle(_minimal_configuration("proc_means"), path)
            stale = root / "proc_means_snapshot.json"
            stale.write_text("stale", encoding="utf-8")
            real_replace = Path.replace

            def fail_input_commit(source, target):
                if (
                    source.name.endswith(".stage")
                    and target.name == "proc_means_input.json"
                ):
                    raise OSError("injected input commit failure")
                return real_replace(source, target)

            with (
                patch.object(
                    Path, "replace", autospec=True, side_effect=fail_input_commit
                ),
                self.assertRaisesRegex(OSError, "input commit failure"),
            ):
                write_artifact_bundle(_minimal_configuration("proc_means"), path)

            self.assertEqual(stale.read_text(encoding="utf-8"), "stale")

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

    def test_source_population_manifest_swap_fails(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "ae_table_config.json"
            write_artifact_bundle(_configuration(), path, run_id="run-roles")
            input_path = path.parent / "ae_table_input.json"
            input_envelope = json.loads(input_path.read_text(encoding="utf-8"))
            source = input_envelope["payload"]["source"]
            input_envelope["payload"]["source"] = input_envelope["payload"][
                "population"
            ]
            input_envelope["payload"]["population"] = source
            input_path.write_text(
                json.dumps(input_envelope, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ArtifactContractError, "source"):
                load_artifact_bundle(path)

    def test_source_only_bundle_does_not_require_population_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "rule_based_config.json"
            write_artifact_bundle(
                _minimal_configuration("rule_based_table"), path, run_id="run-source"
            )
            input_envelope = json.loads(
                (path.parent / "rule_based_input.json").read_text(encoding="utf-8")
            )
            self.assertNotIn("population", input_envelope["payload"])
            self.assertEqual(
                load_runtime_configuration(path)["denominator"]["type"], "same_universe"
            )

    def test_input_manifest_role_mismatch_fails(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "ae_table_config.json"
            write_artifact_bundle(_configuration(), path)
            input_path = path.parent / "ae_table_input.json"
            input_envelope = json.loads(input_path.read_text(encoding="utf-8"))
            input_envelope["payload"]["population"]["role"] = "source"
            input_path.write_text(
                json.dumps(input_envelope, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ArtifactContractError, "population"):
                load_artifact_bundle(path)

    def test_bundle_write_failure_during_input_write_rolls_back(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / "ae_table_config.json"
            unrelated = root / "keep.txt"
            unrelated.write_text("keep", encoding="utf-8")
            real_writer = artifact_assembly._write_json_atomic

            def fail_input(stage_path, value):
                if "ae_table_input.json" in stage_path.name:
                    raise OSError("injected input write failure")
                return real_writer(stage_path, value)

            with (
                patch.object(
                    artifact_assembly, "_write_json_atomic", side_effect=fail_input
                ),
                self.assertRaisesRegex(OSError, "input write"),
            ):
                write_artifact_bundle(_configuration(), path)
            self.assertFalse(path.exists())
            self.assertFalse((root / "ae_table_input.json").exists())
            self.assertFalse((root / "ae_table_snapshot.json").exists())
            self.assertEqual(unrelated.read_text(encoding="utf-8"), "keep")

    def test_bundle_write_failure_during_snapshot_write_rolls_back(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / "ae_table_config.json"
            real_writer = artifact_assembly._write_json_atomic

            def fail_snapshot(stage_path, value):
                if "ae_table_snapshot.json" in stage_path.name:
                    raise OSError("injected snapshot write failure")
                return real_writer(stage_path, value)

            with (
                patch.object(
                    artifact_assembly, "_write_json_atomic", side_effect=fail_snapshot
                ),
                self.assertRaisesRegex(OSError, "snapshot write"),
            ):
                write_artifact_bundle(_configuration(), path)
            self.assertFalse(path.exists())
            self.assertFalse((root / "ae_table_input.json").exists())
            self.assertFalse((root / "ae_table_snapshot.json").exists())

    def test_failed_replacement_preserves_previous_valid_bundle(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / "ae_table_config.json"
            write_artifact_bundle(_configuration(levels=[{"value": "A"}]), path)
            previous = {
                name: (root / name).read_text(encoding="utf-8")
                for name in (
                    "ae_table_config.json",
                    "ae_table_input.json",
                    "ae_table_snapshot.json",
                )
            }
            real_writer = artifact_assembly._write_json_atomic

            def fail_snapshot(stage_path, value):
                if "ae_table_snapshot.json" in stage_path.name:
                    raise OSError("injected replacement failure")
                return real_writer(stage_path, value)

            with (
                patch.object(
                    artifact_assembly, "_write_json_atomic", side_effect=fail_snapshot
                ),
                self.assertRaisesRegex(OSError, "replacement failure"),
            ):
                write_artifact_bundle(_configuration(levels=[{"value": "B"}]), path)
            self.assertEqual(
                {name: (root / name).read_text(encoding="utf-8") for name in previous},
                previous,
            )

    def test_commit_failure_restores_previous_valid_bundle(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / "ae_table_config.json"
            write_artifact_bundle(_configuration(levels=[{"value": "A"}]), path)
            previous = {
                name: (root / name).read_text(encoding="utf-8")
                for name in (
                    "ae_table_config.json",
                    "ae_table_input.json",
                    "ae_table_snapshot.json",
                )
            }
            real_replace = Path.replace

            def fail_input_commit(source, target):
                if (
                    source.name.endswith(".stage")
                    and target.name == "ae_table_input.json"
                ):
                    raise OSError("injected commit failure")
                return real_replace(source, target)

            with (
                patch.object(
                    Path, "replace", autospec=True, side_effect=fail_input_commit
                ),
                self.assertRaisesRegex(OSError, "commit failure"),
            ):
                write_artifact_bundle(_configuration(levels=[{"value": "B"}]), path)
            self.assertEqual(
                {name: (root / name).read_text(encoding="utf-8") for name in previous},
                previous,
            )

    def test_commit_failure_with_restore_failure_preserves_backup(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / "ae_table_config.json"
            unrelated = root / "keep.txt"
            unrelated.write_text("keep", encoding="utf-8")
            write_artifact_bundle(_configuration(levels=[{"value": "A"}]), path)
            real_replace = Path.replace
            commit_failed = False

            def fail_commit_and_restore(source, target):
                nonlocal commit_failed
                if (
                    source.name.endswith(".stage")
                    and target.name == "ae_table_input.json"
                ):
                    commit_failed = True
                    raise OSError("injected commit failure")
                if (
                    commit_failed
                    and source.name.endswith(".bak")
                    and target.name == "ae_table_config.json"
                ):
                    raise OSError("injected restore failure")
                return real_replace(source, target)

            with (
                patch.object(
                    Path,
                    "replace",
                    autospec=True,
                    side_effect=fail_commit_and_restore,
                ),
                self.assertRaisesRegex(
                    ArtifactContractError, "rollback restoration failed"
                ) as caught,
            ):
                write_artifact_bundle(_configuration(levels=[{"value": "B"}]), path)

            backups = list(root.glob(".ae_table_config.json.*.bak"))
            self.assertEqual(len(backups), 1)
            self.assertIn("backup retained", str(caught.exception))
            self.assertIn("ae_table_config.json", str(caught.exception))
            self.assertEqual(unrelated.read_text(encoding="utf-8"), "keep")
            self.assertFalse(path.exists())
            self.assertTrue((root / "ae_table_input.json").exists())
            self.assertTrue((root / "ae_table_snapshot.json").exists())
            self.assertEqual(list(root.glob(".ae_table_input.json.*.bak")), [])

    def test_duplicate_json_key_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "ae_table_config.json"
            path.write_text('{"run_id": "a", "run_id": "b"}\n', encoding="utf-8")
            with self.assertRaisesRegex(ArtifactContractError, "Unable to read"):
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

    def test_shared_mechanics_names_for_builder_type_mapping_only(self) -> None:
        """This covers shared filenames, not each Builder schema."""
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
