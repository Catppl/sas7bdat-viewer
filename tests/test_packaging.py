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
        self.assertIn("verify_windows_bundle.py", script)
        self.assertIn("Compress-Archive", script)
        self.assertIn("ZIP SHA256", script)

    def test_all_editions_wrapper_builds_four_unique_release_archives(self) -> None:
        root = Path(__file__).resolve().parents[1]
        script = (root / "scripts" / "build_windows_all.ps1").read_text(
            encoding="utf-8"
        )
        self.assertIn("build_windows_cdisc.ps1", script)
        self.assertIn("IncludeP21 = $true", script)
        for archive_name in (
            "SASDataViewer-Windows-x64.zip",
            "SASDataViewer-P21-Windows-x64.zip",
            "SASDataViewer-CDISC-Windows-x64.zip",
            "SASDataViewer-P21-CDISC-Windows-x64.zip",
        ):
            self.assertIn(archive_name, script)
        self.assertIn("p21-sidecar-manifest.json", script)
        self.assertIn("p21_bundle.py", script)
        self.assertIn("cdisc_rules_bundle.py", script)
        self.assertIn("verify_windows_bundle.py", script)
        self.assertIn('"SASDataViewer-P21-Windows-x64.zip"', script)

    def test_generic_bundle_residue_verifier_is_present(self) -> None:
        root = Path(__file__).resolve().parents[1]
        verifier = root / "scripts" / "verify_windows_bundle.py"
        self.assertTrue(verifier.is_file())
        script = verifier.read_text(encoding="utf-8")
        self.assertIn("cdisc-rules-checker-manifest.json", script)
        self.assertIn("CdiscRulesChecker.exe".casefold(), script.casefold())
        self.assertIn("zipfile.ZipFile", script)

    def test_windows_workflow_verifies_base_and_p21_archives(self) -> None:
        root = Path(__file__).resolve().parents[1]
        workflow = (root / ".github/workflows/windows-build.yml").read_text(
            encoding="utf-8"
        )
        self.assertIn("Verify Base and P21 archives", workflow)
        self.assertIn("scripts\\verify_windows_bundle.py", workflow)
        self.assertIn("dist\\SASDataViewer-Windows-x64.zip", workflow)
        self.assertIn("dist\\SASDataViewer-P21-Windows-x64.zip", workflow)

    def test_short_cdisc_build_wrapper_uses_fixed_vendor_layout(self) -> None:
        root = Path(__file__).resolve().parents[1]
        script = (root / "scripts" / "build_windows_cdisc.ps1").read_text(
            encoding="utf-8"
        )
        self.assertIn('"sidecars\\cdisc-rules-checker\\vendor"', script)
        self.assertIn('"RULES_REVISION.txt"', script)
        self.assertIn('"resources\\cache"', script)
        self.assertIn('"build_windows.ps1"', script)
        self.assertIn("IncludeCdisc = $true", script)
        self.assertIn("CdiscManagedPip = $true", script)
        self.assertIn("py -3.12 -m venv .venv", script)
        self.assertIn(
            '$env:PIP_TRUSTED_HOST = "pypi.org files.pythonhosted.org"', script
        )
        self.assertIn("$env:PIP_TRUSTED_HOST = $PreviousPipTrustedHost", script)
        gitignore = (root / ".gitignore").read_text(encoding="utf-8")
        self.assertNotIn("/vendor/cdisc/", gitignore)

    def test_cdisc_spec_requires_the_permanent_rule_catalog(self) -> None:
        root = Path(__file__).resolve().parents[1]
        spec = (root / "sidecars/cdisc-rules-checker/CdiscRulesChecker.spec").read_text(
            encoding="utf-8"
        )
        self.assertIn('"resources" / "core-rule-catalog.json"', spec)
        self.assertIn("Missing permanent CORE rule catalog", spec)

    def test_bundled_core_contains_runtime_script_dependencies(self) -> None:
        root = Path(__file__).resolve().parents[1]
        core = root / "sidecars" / "cdisc-rules-checker" / "vendor" / "core"
        self.assertTrue((core / "core.py").is_file())
        self.assertTrue((core / "scripts" / "__init__.py").is_file())
        self.assertTrue((core / "scripts" / "script_utils.py").is_file())

    def test_build_requirements_include_runtime_dependencies(self) -> None:
        root = Path(__file__).resolve().parents[1]
        requirements = (root / "requirements-build.txt").read_text(encoding="utf-8")
        self.assertIn("-r requirements.txt", requirements)


if __name__ == "__main__":
    unittest.main()
