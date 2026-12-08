from __future__ import annotations

import importlib.util
import json
import shutil
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "scripts" / "cdisc_rules_bundle.py"
SPEC = importlib.util.spec_from_file_location("cdisc_rules_bundle", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
cdisc_bundle = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(cdisc_bundle)
P21_SCRIPT = Path(__file__).parents[1] / "scripts" / "p21_bundle.py"
P21_SPEC = importlib.util.spec_from_file_location("p21_bundle_for_cdisc", P21_SCRIPT)
assert P21_SPEC is not None and P21_SPEC.loader is not None
p21_bundle = importlib.util.module_from_spec(P21_SPEC)
P21_SPEC.loader.exec_module(p21_bundle)
RESIDUE_SCRIPT = Path(__file__).parents[1] / "scripts" / "verify_windows_bundle.py"
RESIDUE_SPEC = importlib.util.spec_from_file_location(
    "verify_windows_bundle_for_cdisc", RESIDUE_SCRIPT
)
assert RESIDUE_SPEC is not None and RESIDUE_SPEC.loader is not None
residue_bundle = importlib.util.module_from_spec(RESIDUE_SPEC)
RESIDUE_SPEC.loader.exec_module(residue_bundle)


class CdiscPackagingTests(unittest.TestCase):
    def _bundles(self, root: Path) -> tuple[Path, Path, Path, Path, Path]:
        viewer = root / "SASDataViewer"
        (viewer / "_internal").mkdir(parents=True)
        (viewer / "SASDataViewer.exe").write_bytes(b"viewer")
        sidecar = root / "CdiscRulesChecker"
        (sidecar / "_internal" / "resources").mkdir(parents=True)
        (sidecar / "CdiscRulesChecker.exe").write_bytes(b"sidecar-v1")
        (sidecar / "_internal" / "runtime.dll").write_bytes(b"runtime")
        (sidecar / "_internal" / "resources" / "core-rule-catalog.json").write_text(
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
        runtime = root / "core-python"
        runtime.mkdir()
        (runtime / "python.exe").write_bytes(b"portable-python")
        return viewer, sidecar, core, runtime, rules

    def test_base_bundle_has_no_cdisc_sidecar(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            viewer, *_rest = self._bundles(Path(temporary))
            residue_bundle.verify_bundle(viewer)

    def test_stage_creates_traceable_hash_verified_bundle(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            viewer, sidecar, core, runtime, rules = self._bundles(Path(temporary))
            manifest = cdisc_bundle.stage_cdisc_sidecar(
                viewer, sidecar, core, runtime, rules, "core-v1.0.0-approved"
            )
            cdisc_bundle.verify_bundle(viewer)
            value = json.loads(manifest.read_text(encoding="utf-8"))
            self.assertTrue(value["validation_available"])
            self.assertEqual(value["protocol_version"], 1)
            self.assertEqual(len(value["executable_sha256"]), 64)
            self.assertEqual(len(value["rules_sha256"]), 64)
            self.assertIn("--core-root", value["arguments"])
            self.assertIn("--core-python", value["arguments"])
            self.assertIn("--rule-catalog", value["arguments"])
            self.assertTrue(
                (
                    viewer
                    / "_internal/cdisc-sidecar/_internal/resources/core-rule-catalog.json"
                ).is_file()
            )

    def test_stage_rejects_sidecar_without_permanent_rule_catalog(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            viewer, sidecar, core, runtime, rules = self._bundles(Path(temporary))
            (sidecar / "_internal" / "resources" / "core-rule-catalog.json").unlink()
            with self.assertRaisesRegex(ValueError, "permanent CORE rule catalog"):
                cdisc_bundle.stage_cdisc_sidecar(
                    viewer, sidecar, core, runtime, rules, "approved-r1"
                )

    def test_modified_executable_or_rules_fails_verification(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            viewer, sidecar, core, runtime, rules = self._bundles(Path(temporary))
            cdisc_bundle.stage_cdisc_sidecar(
                viewer, sidecar, core, runtime, rules, "approved-r1"
            )
            packaged = viewer / "_internal" / "cdisc-sidecar"
            (packaged / "CdiscRulesChecker.exe").write_bytes(b"damaged")
            with self.assertRaisesRegex(ValueError, "executable.*SHA-256"):
                cdisc_bundle.verify_bundle(viewer)
            (packaged / "CdiscRulesChecker.exe").write_bytes(b"sidecar-v1")
            (packaged / "_internal/core/resources/cache/rules.json").write_text(
                '{"rules": ["changed"]}\n', encoding="utf-8"
            )
            with self.assertRaisesRegex(ValueError, "rules.*SHA-256"):
                cdisc_bundle.verify_bundle(viewer)

    def test_managed_pip_bundle_excludes_python_and_pins_install_contract(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            viewer, sidecar, core, _runtime, rules = self._bundles(Path(temporary))
            manifest = cdisc_bundle.stage_cdisc_sidecar(
                viewer,
                sidecar,
                core,
                None,
                rules,
                "approved-r1",
                runtime_mode="managed-pip",
            )
            cdisc_bundle.verify_bundle(viewer)
            value = json.loads(manifest.read_text(encoding="utf-8"))
            self.assertEqual(value["runtime_mode"], "managed-pip")
            self.assertEqual(len(value["runtime_requirements_sha256"]), 64)
            self.assertTrue(
                value["runtime_requirements_path"].endswith("requirements.txt")
            )
            self.assertIn("--trusted-host", value["arguments"])
            self.assertIn("pypi.org", value["arguments"])
            self.assertFalse(
                (viewer / "_internal/cdisc-sidecar/_internal/core-python").exists()
            )

    def test_stage_rejects_rules_outside_core_and_incomplete_runtime(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            viewer, sidecar, core, runtime, _rules = self._bundles(root)
            outside = root / "outside-rules"
            outside.mkdir()
            (outside / "rules.json").write_text("{}", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Rules path"):
                cdisc_bundle.stage_cdisc_sidecar(
                    viewer, sidecar, core, runtime, outside, "approved-r1"
                )
            (runtime / "python.exe").unlink()
            with self.assertRaisesRegex(ValueError, "python.exe"):
                cdisc_bundle.stage_cdisc_sidecar(
                    viewer,
                    sidecar,
                    core,
                    runtime,
                    core / "resources/cache",
                    "approved-r1",
                )

    def test_base_p21_cdisc_and_combined_editions_stay_independent(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            viewer, sidecar, core, runtime, rules = self._bundles(root)
            p21 = root / "P21IssueExplorer"
            (p21 / "_internal").mkdir(parents=True)
            (p21 / "P21IssueExplorer.exe").write_bytes(b"p21")
            (p21 / "_internal/runtime.dll").write_bytes(b"runtime")

            p21_bundle.verify_bundle(viewer, "base")
            residue_bundle.verify_bundle(viewer)

            p21_bundle.stage_p21_sidecar(viewer, p21)
            p21_bundle.verify_bundle(viewer, "p21")
            residue_bundle.verify_bundle(viewer)

            cdisc_bundle.stage_cdisc_sidecar(
                viewer, sidecar, core, runtime, rules, "approved-r1"
            )
            p21_bundle.verify_bundle(viewer, "p21")
            cdisc_bundle.verify_bundle(viewer)

            (viewer / "_internal/p21-sidecar-manifest.json").unlink()
            shutil.rmtree(viewer / "_internal/p21-sidecar")
            p21_bundle.verify_bundle(viewer, "base")
            cdisc_bundle.verify_bundle(viewer)


if __name__ == "__main__":
    unittest.main()
