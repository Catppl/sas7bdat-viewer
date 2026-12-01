from __future__ import annotations

import json
import unittest
from pathlib import Path

from cdisc_rules_checker.manifest import probe_payload

SIDECAR_ROOT = Path(__file__).parents[2]


class ManifestTests(unittest.TestCase):
    def test_probe_is_truthful_about_p1_capabilities(self) -> None:
        payload = probe_payload()
        self.assertEqual(payload["development_phase"], "P5-development")
        self.assertEqual(payload["engine_mode"], "fake")
        self.assertFalse(payload["validation_available"])
        self.assertEqual(payload["supported_formats"], ["xpt", "sas7bdat"])
        self.assertEqual(
            payload["supported_standard_versions"],
            ["3.2", "3.3", "3.4"],
        )

    def test_manifest_template_requires_build_time_hash(self) -> None:
        payload = json.loads(
            (SIDECAR_ROOT / "sidecar-manifest.template.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertEqual(payload["target_platform"], "windows-11-x64")
        self.assertEqual(payload["executable_sha256"], "BUILD_TIME_REQUIRED")
        self.assertIn("BUILD_TIME", payload["rules_path"])
        self.assertFalse(payload["validation_available"])


if __name__ == "__main__":
    unittest.main()
