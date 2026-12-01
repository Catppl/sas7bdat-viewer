from __future__ import annotations

import unittest
from pathlib import Path


class PackagingConfigurationTests(unittest.TestCase):
    def test_pyinstaller_uses_onedir_collection(self) -> None:
        root = Path(__file__).resolve().parents[1]
        spec = (root / "SASDataViewer.spec").read_text(encoding="utf-8")
        self.assertIn("exclude_binaries=True", spec)
        self.assertIn("bundle = COLLECT(", spec)
        self.assertIn('name="SASDataViewer"', spec)
        self.assertIn("clinical_data_viewer/codegen/sas/templates", spec)
        self.assertIn("clinical_data_viewer/codegen/r/templates", spec)
        self.assertIn('collect_all("pandas")', spec)

    def test_windows_build_script_creates_release_zip(self) -> None:
        root = Path(__file__).resolve().parents[1]
        script = (root / "scripts" / "build_windows.ps1").read_text(encoding="utf-8")
        self.assertIn("dist\\SASDataViewer\\SASDataViewer.exe", script)
        self.assertIn("SASDataViewer-Windows-x64.zip", script)
        self.assertIn("SASDataViewer-CDISC-Windows-x64.zip", script)
        self.assertIn("SASDataViewer-P21-CDISC-Windows-x64.zip", script)
        self.assertIn("-IncludeCdisc", script)
        self.assertIn("cdisc_rules_bundle.py", script)
        self.assertIn("Compress-Archive", script)
        self.assertIn("ZIP SHA256", script)

    def test_build_requirements_include_runtime_dependencies(self) -> None:
        root = Path(__file__).resolve().parents[1]
        requirements = (root / "requirements-build.txt").read_text(encoding="utf-8")
        self.assertIn("-r requirements.txt", requirements)


if __name__ == "__main__":
    unittest.main()
