from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from cdisc_rules_checker.engines import CancellationToken, ValidationCancelled
from cdisc_rules_checker.models import ValidationRequest
from cdisc_rules_checker.staging import DatasetStager, infer_domain_from_path


class StagingTests(unittest.TestCase):
    def test_isolated_copy_uses_canonical_domain_name_and_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "DM final (approved).xpt"
            source.write_bytes(b"immutable source bytes")
            define = root / "define 2.1.xml"
            define.write_text("<ODM />", encoding="utf-8")
            stager = DatasetStager(root / "runs")
            request = ValidationRequest(
                source,
                "3.4",
                "dm",
                define_xml_path=define,
                controlled_terminology=("sdtmct-2024-09-27",),
            )

            job = stager.prepare(request, CancellationToken())

            self.assertEqual(job.staged_dataset_path.name, "dm.xpt")
            self.assertEqual(job.staged_dataset_path.read_bytes(), source.read_bytes())
            self.assertNotEqual(
                job.staged_dataset_path.stat().st_ino, source.stat().st_ino
            )
            self.assertEqual(job.staged_define_path.name, "define.xml")
            self.assertEqual(
                job.source_sha256,
                hashlib.sha256(source.read_bytes()).hexdigest(),
            )
            payload = json.loads(job.manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(payload["domain"], "DM")
            self.assertEqual(payload["staging"]["copy_mode"], "isolated-stream-copy")
            self.assertEqual(
                payload["controlled_terminology"],
                ["sdtmct-2024-09-27"],
            )

            job.staged_dataset_path.write_bytes(b"changed staged copy")
            self.assertEqual(source.read_bytes(), b"immutable source bytes")

    def test_cancel_before_staging_leaves_no_run_directory(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "dm.xpt"
            source.write_bytes(b"fixture")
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
            source = Path(directory) / "dm.xpt"
            source.write_bytes(b"fixture")
            with self.assertRaisesRegex(ValueError, "Domain must"):
                ValidationRequest(source, "3.4", "DM; delete").validate()


if __name__ == "__main__":
    unittest.main()
