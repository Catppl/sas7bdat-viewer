from __future__ import annotations

import importlib.util
import sys
import tempfile
import types
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).parents[1]
SCRIPT = ROOT / "scripts" / "verify_windows_bundle.py"
SPEC = importlib.util.spec_from_file_location("verify_windows_bundle", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
verifier = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(verifier)


class WindowsBundleVerifierTests(unittest.TestCase):
    def test_embedded_pyz_is_closed_before_windows_reader_opens_it(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            bundle = Path(temporary) / "SASDataViewer"
            bundle.mkdir()
            (bundle / "SASDataViewer.exe").write_bytes(b"viewer")

            class FakeCArchiveReader:
                def __init__(self, path: str) -> None:
                    self.path = path

                def extract(self, name: str) -> bytes:
                    self.assert_name = name
                    return b"embedded-pyz"

            class FakeZlibArchiveReader:
                def __init__(self, path: str) -> None:
                    self.path = Path(path)
                    self.payload = self.path.read_bytes()
                    self.toc = {"clinical_data_viewer.safe_module"}

            pyinstaller = types.ModuleType("PyInstaller")
            archive = types.ModuleType("PyInstaller.archive")
            readers = types.ModuleType("PyInstaller.archive.readers")
            readers.CArchiveReader = FakeCArchiveReader
            readers.ZlibArchiveReader = FakeZlibArchiveReader

            with patch.dict(
                sys.modules,
                {
                    "PyInstaller": pyinstaller,
                    "PyInstaller.archive": archive,
                    "PyInstaller.archive.readers": readers,
                },
            ):
                self.assertEqual(
                    verifier._pyz_module_names(bundle),
                    {"clinical_data_viewer.safe_module"},
                )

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
