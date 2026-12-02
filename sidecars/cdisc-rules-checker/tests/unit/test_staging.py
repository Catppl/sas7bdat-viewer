from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from cdisc_rules_checker.engines import CancellationToken, ValidationCancelled
from cdisc_rules_checker.models import ValidationRequest
from cdisc_rules_checker.staging import DatasetStager, infer_domain_from_path


class StagingTests(unittest.TestCase):
    def test_direct_read_study_manifest_and_optional_define(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "SDTM"
            source.mkdir()
            dataset = source / "DM final (approved).xpt"
            dataset.write_bytes(b"immutable source bytes")
            (source / "AE.sas7bdat").write_bytes(b"ae bytes")
            define = root / "define 2.1.xml"
            define.write_text("<ODM />", encoding="utf-8")
            stager = DatasetStager(root / "runs")
            request = ValidationRequest(
                source,
                "3.4",
                define_xml_path=define,
                controlled_terminology=("sdtmct-2024-09-27",),
            )

            job = stager.prepare(request, CancellationToken())

            self.assertEqual(job.staged_dataset_path, source.resolve())
            self.assertEqual(job.staged_define_path, define.resolve())
            self.assertEqual(
                tuple(path.name for path in request.dataset_paths),
                ("AE.sas7bdat", "DM final (approved).xpt"),
            )
            payload = json.loads(job.manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(payload["scope"], "full-sdtm-study-validation")
            self.assertEqual(payload["staging"]["copy_mode"], "direct-read-only")
            self.assertEqual(
                payload["source"]["datasets"],
                ["AE.sas7bdat", "DM final (approved).xpt"],
            )
            self.assertEqual(
                payload["controlled_terminology"],
                ["sdtmct-2024-09-27"],
            )

            self.assertEqual(dataset.read_bytes(), b"immutable source bytes")

    def test_define_is_optional(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "SDTM"
            source.mkdir()
            (source / "dm.xpt").write_bytes(b"fixture")

            request = ValidationRequest(source, "3.4")
            request.validate()
            self.assertIsNone(request.define_xml_path)

    def test_cancel_before_staging_leaves_no_run_directory(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "SDTM"
            source.mkdir()
            (source / "dm.xpt").write_bytes(b"fixture")
            stager = DatasetStager(root / "runs")
            cancellation = CancellationToken()
            cancellation.cancel()

            with self.assertRaises(ValidationCancelled):
                stager.prepare(
                    ValidationRequest(source, "3.4", "DM"),
                    cancellation,
                )

            self.assertFalse(stager.root.exists())

    def test_release_rejects_paths_outside_staging_root(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            stager = DatasetStager(root / "runs")
            with self.assertRaisesRegex(ValueError, "outside the staging root"):
                stager.release_path(root / "not-a-run")

    def test_domain_is_only_inferred_from_exact_supported_stem(self) -> None:
        self.assertEqual(infer_domain_from_path(Path("dm.xpt")), "DM")
        self.assertEqual(infer_domain_from_path(Path("suppae.sas7bdat")), "SUPPAE")
        self.assertEqual(infer_domain_from_path(Path("DM final.xpt")), "")

    def test_request_rejects_invalid_domain(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "SDTM"
            source.mkdir()
            (source / "dm.xpt").write_bytes(b"fixture")
            with self.assertRaisesRegex(ValueError, "Domain must"):
                ValidationRequest(source, "3.4", "DM; delete").validate()


if __name__ == "__main__":
    unittest.main()
