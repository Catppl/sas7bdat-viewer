from __future__ import annotations

import unittest
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.verify_windows_bundle import verify_core_bundle


class PackagingConfigurationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(__file__).resolve().parents[1]

    def test_pyinstaller_uses_onedir_collection(self) -> None:
        spec = (self.root / "SASDataViewer.spec").read_text(encoding="utf-8")
        self.assertIn("exclude_binaries=True", spec)
        self.assertIn("bundle = COLLECT(", spec)
        self.assertIn('name="SASDataViewer"', spec)
        self.assertIn("clinical_data_viewer/codegen/sas/templates", spec)
        self.assertIn("clinical_data_viewer/codegen/r/templates", spec)
        self.assertIn('collect_all("pandas")', spec)
        self.assertIn('collect_all("regex")', spec)

    def test_windows_build_script_is_standard_p21_only(self) -> None:
        script = (self.root / "scripts" / "build_windows.ps1").read_text(
            encoding="utf-8"
        )
        self.assertIn("dist\\SASDataViewer\\SASDataViewer.exe", script)
        self.assertIn("SASDataViewer-Standard-Windows-x64.zip", script)
        self.assertIn("SASDataViewer-P21-Windows-x64.zip", script)
        self.assertNotIn("IncludeCdisc", script)
        self.assertNotIn("build_windows_cdisc.ps1", script)
        self.assertNotIn("cdisc_rules_bundle.py", script)
        self.assertIn("verify_windows_bundle.py", script)
        self.assertIn("Compress-Archive", script)
        self.assertIn("ZIP SHA256", script)

    def test_all_editions_wrapper_builds_standard_p21_and_optional_etfl(self) -> None:
        script = (self.root / "scripts" / "build_windows_all.ps1").read_text(
            encoding="utf-8"
        )
        self.assertIn('"build_windows.ps1"', script)
        self.assertIn("IncludeP21 = $true", script)
        for archive_name in (
            "SASDataViewer-Standard-Windows-x64.zip",
            "SASDataViewer-P21-Windows-x64.zip",
            "SASDataViewer-ETFL-ValidationData.zip",
        ):
            self.assertIn(archive_name, script)
        for retired_name in (
            "SASDataViewer-CDISC-Windows-x64.zip",
            "SASDataViewer-P21-CDISC-Windows-x64.zip",
            "build_windows_cdisc.ps1",
            "cdisc_rules_bundle.py",
        ):
            self.assertNotIn(retired_name, script)
        for required_name in (
            "adam",
            "metadata",
            "reference",
            "SOURCE.md",
            "LICENSE.siera",
        ):
            self.assertIn(required_name, script)
        self.assertIn("verify_windows_bundle.py", script)

    def test_generic_bundle_residue_verifier_is_present(self) -> None:
        verifier = self.root / "scripts" / "verify_windows_bundle.py"
        self.assertTrue(verifier.is_file())
        script = verifier.read_text(encoding="utf-8")
        self.assertIn("cdisc-rules-checker-manifest.json", script)
        self.assertIn("CdiscRulesChecker.exe".casefold(), script.casefold())
        self.assertIn("zipfile.ZipFile", script)

    def test_windows_workflow_publishes_only_viewer_packages(self) -> None:
        workflow = (self.root / ".github/workflows/windows-build.yml").read_text(
            encoding="utf-8"
        )
        self.assertIn("Build Standard and P21 Windows packages", workflow)
        self.assertIn("scripts\\verify_windows_bundle.py", workflow)
        self.assertIn("dist\\SASDataViewer-Standard-Windows-x64.zip", workflow)
        self.assertIn("dist\\SASDataViewer-P21-Windows-x64.zip", workflow)
        self.assertIn("Upload ETFL validation artifact", workflow)
        self.assertNotIn("SASDataViewer-CDISC-Windows-x64.zip", workflow)
        self.assertNotIn("SASDataViewer-P21-CDISC-Windows-x64.zip", workflow)

    def test_retired_cdisc_build_sources_are_removed(self) -> None:
        self.assertFalse((self.root / "scripts/build_windows_cdisc.ps1").exists())
        self.assertFalse((self.root / "scripts/cdisc_rules_bundle.py").exists())
        retired_tree = self.root / "sidecars/cdisc-rules-checker"
        # An ignored __pycache__ or tool cache may remain after a local checkout
        # cleanup; the source/build/runtime entries must be gone.
        self.assertFalse((retired_tree / "run_cdisc.py").exists())
        self.assertFalse((retired_tree / "src/cdisc_rules_checker/app.py").exists())
        self.assertFalse(
            (retired_tree / "vendor/core/scripts/run_validation.py").exists()
        )
        self.assertFalse(
            (self.root / "clinical_data_viewer/integrations/cdisc/host.py").exists()
        )

    def test_build_requirements_include_runtime_dependencies(self) -> None:
        requirements = (self.root / "requirements-build.txt").read_text(
            encoding="utf-8"
        )
        self.assertIn("-r requirements.txt", requirements)
        runtime_requirements = (self.root / "requirements.txt").read_text(
            encoding="utf-8"
        )
        self.assertIn("regex>=2024.11.6,<2027", runtime_requirements)

    def test_core_packaging_contract_is_explicit(self) -> None:
        spec = (self.root / "SASDataViewerCore.spec").read_text(encoding="utf-8")
        requirements = (self.root / "requirements-core.txt").read_text(encoding="utf-8")
        build_script = (self.root / "scripts/build_windows_core.ps1").read_text(
            encoding="utf-8"
        )
        self.assertIn('["run_core.py"]', spec)
        self.assertIn('name="SASDataViewer-Base"', spec)
        self.assertIn('("docs/viewer-user-guide.md", "docs")', spec)
        self.assertTrue((self.root / "docs/viewer-user-guide.md").is_file())
        self.assertIn("clinical_data_viewer.codegen.sas.generator", spec)
        self.assertIn('"jinja2"', spec)
        self.assertIn('"statsmodels"', spec)
        self.assertNotIn("Jinja2", requirements)
        self.assertNotIn("statsmodels", requirements)
        self.assertIn(".venv-core", build_script)
        self.assertIn("SASDataViewer-Base-Windows-x64.zip", build_script)
        self.assertIn("--edition core", build_script)

    def test_core_workflow_is_manual_and_main_release_builds_base(
        self,
    ) -> None:
        workflow = (self.root / ".github/workflows/core-build.yml").read_text(
            encoding="utf-8"
        )
        self.assertNotIn("  push:\n    branches:\n      - main", workflow)
        self.assertIn("  workflow_dispatch:", workflow)
        self.assertIn("name: Windows Base Package", workflow)
        release_workflow = (
            self.root / ".github/workflows/windows-build.yml"
        ).read_text(encoding="utf-8")
        self.assertIn("build-core:", release_workflow)
        self.assertIn("needs: [build-windows, build-core]", release_workflow)
        self.assertIn("base-release-assets-${{ github.run_id }}", release_workflow)
        self.assertIn("SASDataViewer-Base-Windows-x64.zip", release_workflow)

    def test_core_verifier_rejects_denied_directory_and_zip_resources(self) -> None:
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            bundle = root / "bundle"
            denied = bundle / "_internal" / "clinical_data_viewer" / "assets" / "shells"
            denied.mkdir(parents=True)
            (denied / "shell.json").write_text("{}", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Core-denied"):
                verify_core_bundle(bundle)

            archive = root / "bundle.zip"
            with zipfile.ZipFile(archive, "w") as output:
                output.writestr(
                    "SASDataViewer-Base/_internal/clinical_data_viewer/assets/shells/x",
                    "x",
                )
            with self.assertRaisesRegex(ValueError, "Core-denied"):
                verify_core_bundle(archive)


if __name__ == "__main__":
    unittest.main()
