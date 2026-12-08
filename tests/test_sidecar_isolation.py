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
from clinical_data_viewer.integrations.cdisc.manifest import (
    CdiscSidecarManifest,
)
from clinical_data_viewer.integrations.cdisc.protocol import (
    PROTOCOL_VERSION as CDISC_PROTOCOL_VERSION,
)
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
cdisc_bundle = _load_script_module(
    "cdisc_bundle_isolation", ROOT / "scripts/cdisc_rules_bundle.py"
)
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
    def _digest_tree(root: Path) -> str:
        digest = hashlib.sha256()
        for path in sorted(item for item in root.rglob("*") if item.is_file()):
            relative = path.relative_to(root).as_posix().encode("utf-8")
            digest.update(len(relative).to_bytes(8, "big"))
            digest.update(relative)
            digest.update(hashlib.sha256(path.read_bytes()).digest())
        return digest.hexdigest()

    def _inputs(self, root: Path) -> tuple[Path, Path, Path, Path]:
        p21 = root / "P21IssueExplorer"
        (p21 / "_internal").mkdir(parents=True)
        (p21 / "P21IssueExplorer.exe").write_bytes(b"p21-sidecar")
        (p21 / "_internal" / "runtime.dll").write_bytes(b"runtime")

        cdisc = root / "CdiscRulesChecker"
        (cdisc / "_internal" / "resources").mkdir(parents=True)
        (cdisc / "CdiscRulesChecker.exe").write_bytes(b"cdisc-sidecar")
        (cdisc / "_internal" / "runtime.dll").write_bytes(b"runtime")
        (cdisc / "_internal" / "resources" / "core-rule-catalog.json").write_text(
            '{"catalog_version": 1, "entries": []}\n', encoding="utf-8"
        )

        core = root / "core"
        rules = core / "resources" / "cache"
        rules.mkdir(parents=True)
        (core / "core.py").write_text("print('1.0.0')\n", encoding="utf-8")
        (core / "requirements.txt").write_text(
            "pgserver==0.1.4\npyreadstat==1.2.7\n", encoding="utf-8"
        )
        (rules / "rules.json").write_text('{"rules": []}\n', encoding="utf-8")
        return p21, cdisc, core, rules

    @staticmethod
    def _viewer(root: Path) -> Path:
        viewer = root / "SASDataViewer"
        (viewer / "_internal").mkdir(parents=True)
        (viewer / "SASDataViewer.exe").write_bytes(b"viewer")
        return viewer

    def test_release_matrix_keeps_sidecars_exclusive(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            p21, cdisc, core, rules = self._inputs(root / "inputs")

            base = self._viewer(root / "base")
            p21_bundle.verify_bundle(base, "base")
            residue_bundle.verify_bundle(base)

            p21_only = self._viewer(root / "p21")
            p21_bundle.stage_p21_sidecar(p21_only, p21)
            p21_bundle.verify_bundle(p21_only, "p21")
            residue_bundle.verify_bundle(p21_only)

            cdisc_only = self._viewer(root / "cdisc")
            cdisc_bundle.stage_cdisc_sidecar(
                cdisc_only,
                cdisc,
                core,
                None,
                rules,
                "approved-r1",
                runtime_mode="managed-pip",
            )
            p21_bundle.verify_bundle(cdisc_only, "base")
            cdisc_bundle.verify_bundle(cdisc_only)

            combined = self._viewer(root / "combined")
            p21_bundle.stage_p21_sidecar(combined, p21)
            cdisc_bundle.stage_cdisc_sidecar(
                combined,
                cdisc,
                core,
                None,
                rules,
                "approved-r1",
                runtime_mode="managed-pip",
            )
            p21_bundle.verify_bundle(combined, "p21")
            cdisc_bundle.verify_bundle(combined)

    def test_base_startup_has_no_sidecar_action_or_process(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            manager = TempManager(root / "temp")
            history = FilterHistory(root / "history.sqlite")
            with (
                patch(
                    "clinical_data_viewer.ui.main_window.discover_sidecar_manifest",
                    return_value=None,
                ),
                patch(
                    "clinical_data_viewer.ui.main_window.discover_cdisc_sidecar_manifest",
                    return_value=None,
                ),
            ):
                window = MainWindow(TestSettings(), manager, history)
            try:
                self.assertIsNone(window.p21_issue_explorer_action)
                self.assertIsNone(window.cdisc_rules_checker_action)
                self.assertIsNone(window._p21_host)
                self.assertIsNone(window._cdisc_host)
            finally:
                window.close()
                self.application.processEvents()

    def test_each_sidecar_action_launches_only_its_own_host(self) -> None:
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

            cdisc_executable = root / "cdisc-sidecar" / "CdiscRulesChecker.exe"
            cdisc_executable.parent.mkdir(parents=True)
            cdisc_executable.write_bytes(b"cdisc")
            rules = root / "cdisc-sidecar" / "rules"
            rules.mkdir()
            (rules / "rules.json").write_text("{}\n", encoding="utf-8")
            cdisc_manifest = CdiscSidecarManifest(
                root / "cdisc-rules-checker-manifest.json",
                cdisc_executable,
                ("--core-root", "_internal/core"),
                CDISC_PROTOCOL_VERSION,
                hashlib.sha256(b"cdisc").hexdigest(),
                "approved-r1",
                rules,
                self._digest_tree(rules),
            )

            manager = TempManager(root / "temp")
            history = FilterHistory(root / "history.sqlite")
            window = MainWindow(
                TestSettings(),
                manager,
                history,
                p21_manifest=p21_manifest,
                cdisc_manifest=cdisc_manifest,
            )
            try:
                self.assertIsNotNone(window.p21_issue_explorer_action)
                self.assertIsNotNone(window.cdisc_rules_checker_action)
                self.assertIsNotNone(window._p21_host)
                self.assertIsNotNone(window._cdisc_host)
                self.assertFalse(window._p21_host.running)
                self.assertFalse(window._cdisc_host.running)

                assert window.p21_issue_explorer_action is not None
                assert window.cdisc_rules_checker_action is not None
                assert window._p21_host is not None
                assert window._cdisc_host is not None
                with (
                    patch.object(window._p21_host, "launch") as launch_p21,
                    patch.object(window._cdisc_host, "launch") as launch_cdisc,
                ):
                    window.p21_issue_explorer_action.trigger()
                    launch_p21.assert_called_once_with()
                    launch_cdisc.assert_not_called()

                    window.cdisc_rules_checker_action.trigger()
                    launch_p21.assert_called_once_with()
                    launch_cdisc.assert_called_once_with()
            finally:
                window.close()
                self.application.processEvents()


if __name__ == "__main__":
    unittest.main()
