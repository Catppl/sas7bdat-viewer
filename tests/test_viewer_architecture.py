from __future__ import annotations

import unittest
from pathlib import Path


class ViewerArchitectureTests(unittest.TestCase):
    """Guard the post-retirement boundary without testing a compatibility layer."""

    def setUp(self) -> None:
        self.root = Path(__file__).resolve().parents[1]

    def test_current_viewer_surface_has_no_checker_dependency(self) -> None:
        paths: list[Path] = []
        for directory in ("clinical_data_viewer", "scripts"):
            paths.extend((self.root / directory).rglob("*.py"))
        paths.extend(
            self.root / relative
            for relative in (
                ".github/workflows/windows-build.yml",
                "README.md",
                "README.en.md",
                "AGENTS.md",
                "docs/windows-acceptance.md",
            )
        )

        forbidden = (
            "cdisc_rules_checker",
            "cdisc-rules-checker",
            "cdisc-sidecar",
            "cdisc rules checker",
            "cdiscruleschecker",
            "build_windows_cdisc.ps1",
            "SASDataViewer-CDISC",
        )
        for path in paths:
            if path == self.root / "scripts/verify_windows_bundle.py":
                continue
            text = path.read_text(encoding="utf-8").casefold()
            for marker in forbidden:
                self.assertNotIn(marker.casefold(), text, path)

    def test_retired_source_trees_are_not_present(self) -> None:
        for relative in (
            "clinical_data_viewer/integrations/cdisc/host.py",
            "clinical_data_viewer/integrations/cdisc/manifest.py",
            "clinical_data_viewer/integrations/cdisc/protocol.py",
            "scripts/build_windows_cdisc.ps1",
            "scripts/cdisc_rules_bundle.py",
            "sidecars/cdisc-rules-checker/run_cdisc.py",
            "sidecars/cdisc-rules-checker/src/cdisc_rules_checker/app.py",
            "sidecars/cdisc-rules-checker/vendor/core/scripts/run_validation.py",
        ):
            self.assertFalse((self.root / relative).exists(), relative)


if __name__ == "__main__":
    unittest.main()
