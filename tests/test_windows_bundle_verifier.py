from __future__ import annotations

import importlib.util
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).parents[1]
SCRIPT = ROOT / "scripts" / "verify_windows_bundle.py"
SPEC = importlib.util.spec_from_file_location("verify_windows_bundle", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
verifier = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(verifier)


class WindowsBundleVerifierTests(unittest.TestCase):
    def test_clean_directory_passes(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            bundle = Path(temporary) / "SASDataViewer"
            (bundle / "_internal" / "p21-sidecar").mkdir(parents=True)
            (bundle / "SASDataViewer.exe").write_bytes(b"viewer")
            (bundle / "_internal" / "p21-sidecar" / "P21IssueExplorer.exe").write_bytes(
                b"p21"
            )

            verifier.verify_bundle(bundle)

    def test_each_retired_path_is_rejected_from_directory(self) -> None:
        retired_paths = (
            "_internal/cdisc-rules-checker-manifest.json",
            "_internal/cdisc-sidecar/CdiscRulesChecker.exe",
            "_internal/cdisc-sidecar/_internal/core/core.py",
            "_internal/cdisc-rules-checker/resources/catalog.json",
        )
        for relative in retired_paths:
            with (
                self.subTest(relative=relative),
                tempfile.TemporaryDirectory() as temporary,
            ):
                bundle = Path(temporary) / "SASDataViewer"
                target = bundle / relative
                target.parent.mkdir(parents=True)
                target.write_bytes(b"retired")

                with self.assertRaisesRegex(ValueError, "Retired CDISC artifacts"):
                    verifier.verify_bundle(bundle)

    def test_directory_and_zip_are_checked_with_the_same_contract(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            bundle = root / "SASDataViewer"
            (bundle / "_internal").mkdir(parents=True)
            (bundle / "SASDataViewer.exe").write_bytes(b"viewer")
            archive = root / "SASDataViewer-Windows-x64.zip"
            with zipfile.ZipFile(archive, "w") as output:
                output.write(
                    bundle / "SASDataViewer.exe", "SASDataViewer/SASDataViewer.exe"
                )
                output.writestr(
                    "SASDataViewer/_internal/cdisc-sidecar/CdiscRulesChecker.exe",
                    b"retired",
                )

            with self.assertRaisesRegex(ValueError, "Retired CDISC artifacts"):
                verifier.verify_bundle(archive)


if __name__ == "__main__":
    unittest.main()
