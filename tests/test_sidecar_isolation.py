from __future__ import annotations

import hashlib
import importlib.util
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from clinical_data_viewer.filter_history import FilterHistory
from clinical_data_viewer.integrations.p21.manifest import P21SidecarManifest
from clinical_data_viewer.integrations.p21.protocol import (
    PROTOCOL_VERSION as P21_PROTOCOL_VERSION,
)
from clinical_data_viewer.settings import AppSettings
from clinical_data_viewer.temp_manager import TempManager
from clinical_data_viewer.ui.main_window import MainWindow

ROOT = Path(__file__).parents[1]


def _load_script_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


p21_bundle = _load_script_module("p21_bundle_isolation", ROOT / "scripts/p21_bundle.py")
residue_bundle = _load_script_module(
    "residue_bundle_isolation", ROOT / "scripts/verify_windows_bundle.py"
)


class TestSettings(AppSettings):
    def save(self, path=None):
        return None


class SidecarIsolationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.application = QApplication.instance() or QApplication([])

    @staticmethod
    def _viewer(root: Path) -> Path:
        viewer = root / "SASDataViewer"
        (viewer / "_internal").mkdir(parents=True)
        (viewer / "SASDataViewer.exe").write_bytes(b"viewer")
        return viewer

    def _p21_input(self, root: Path) -> Path:
        p21 = root / "P21IssueExplorer"
        (p21 / "_internal").mkdir(parents=True)
        (p21 / "P21IssueExplorer.exe").write_bytes(b"p21-sidecar")
        (p21 / "_internal" / "runtime.dll").write_bytes(b"runtime")
        return p21

    def test_base_and_p21_packages_are_clean_and_isolated(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            p21 = self._p21_input(root / "inputs")

            base = self._viewer(root / "base")
            p21_bundle.verify_bundle(base, "base")
            residue_bundle.verify_bundle(base)

            p21_only = self._viewer(root / "p21")
            p21_bundle.stage_p21_sidecar(p21_only, p21)
            p21_bundle.verify_bundle(p21_only, "p21")
            residue_bundle.verify_bundle(p21_only)

    def test_old_cdisc_files_do_not_affect_base_startup(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "cdisc-rules-checker-manifest.json").write_text(
                '{"component": "retired"}\n', encoding="utf-8"
            )
            (root / "cdisc-sidecar").mkdir()
            (root / "cdisc-sidecar" / "CdiscRulesChecker.exe").write_bytes(b"old")
            manager = TempManager(root / "temp")
            history = FilterHistory(root / "history.sqlite")
            with patch(
                "clinical_data_viewer.ui.main_window.resource_path", return_value=root
            ):
                window = MainWindow(TestSettings(), manager, history)
            try:
                self.assertIsNone(window.p21_issue_explorer_action)
                self.assertFalse(hasattr(window, "cdisc_rules_checker_action"))
                self.assertFalse(hasattr(window, "_cdisc_host"))
            finally:
                window.close()
                self.application.processEvents()

    def test_p21_action_launches_only_p21_host(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            p21_executable = root / "p21-sidecar" / "P21IssueExplorer.exe"
            p21_executable.parent.mkdir(parents=True)
            p21_executable.write_bytes(b"p21")
            p21_manifest = P21SidecarManifest(
                root / "p21-sidecar-manifest.json",
                p21_executable,
                (),
                P21_PROTOCOL_VERSION,
                hashlib.sha256(b"p21").hexdigest(),
            )

            manager = TempManager(root / "temp")
            history = FilterHistory(root / "history.sqlite")
            window = MainWindow(
                TestSettings(),
                manager,
                history,
                p21_manifest=p21_manifest,
            )
            try:
                self.assertIsNotNone(window.p21_issue_explorer_action)
                self.assertIsNotNone(window._p21_host)
                self.assertFalse(hasattr(window, "cdisc_rules_checker_action"))
                self.assertFalse(hasattr(window, "_cdisc_host"))

                assert window.p21_issue_explorer_action is not None
                assert window._p21_host is not None
                with patch.object(window._p21_host, "launch") as launch_p21:
                    window.p21_issue_explorer_action.trigger()
                    launch_p21.assert_called_once_with()
            finally:
                window.close()
                self.application.processEvents()


if __name__ == "__main__":
    unittest.main()
