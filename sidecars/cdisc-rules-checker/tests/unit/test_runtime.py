from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cdisc_rules_checker.runtime import (
    ManagedRuntimeConfig,
    ManagedRuntimeManager,
    RuntimeSetupError,
)


class ManagedRuntimeTests(unittest.TestCase):
    def _manager(self, root: Path) -> ManagedRuntimeManager:
        core = root / "core"
        core.mkdir()
        (core / "core.py").write_text("print('1.0.0')\n", encoding="utf-8")
        requirements = core / "requirements.txt"
        requirements.write_text("pgserver==0.1.4\n", encoding="utf-8")
        return ManagedRuntimeManager(
            ManagedRuntimeConfig(
                core_root=core,
                requirements_path=requirements,
                runtime_id="core-1.0.0-test",
                component_root=root / "components",
            )
        )

    def test_install_commands_use_python312_and_both_trusted_hosts(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            manager = self._manager(Path(temporary))
            with patch(
                "cdisc_rules_checker.runtime.shutil.which",
                side_effect=lambda name: r"C:\Windows\py.exe" if name == "py" else None,
            ):
                steps = manager.installation_steps()

            self.assertEqual(steps[0].command[:2], (r"C:\Windows\py.exe", "-3.12"))
            pip_command = steps[2].command
            self.assertIn("--trusted-host", pip_command)
            self.assertIn("pypi.org", pip_command)
            self.assertIn("files.pythonhosted.org", pip_command)
            self.assertEqual(steps[-1].command[-1], "version")

    def test_ready_marker_is_bound_to_requirements_hash(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            manager = self._manager(Path(temporary))
            manager.config.python_executable.parent.mkdir(parents=True)
            manager.config.python_executable.write_bytes(b"python")
            manager.finalize("1.0.0\n")
            self.assertTrue(manager.is_ready())

            manager.config.requirements_path.write_text(
                "pgserver==0.1.5\n", encoding="utf-8"
            )
            self.assertFalse(manager.is_ready())

    def test_invalid_probe_does_not_create_ready_marker(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            manager = self._manager(Path(temporary))
            manager.config.root.mkdir(parents=True)
            with self.assertRaisesRegex(RuntimeSetupError, "version 1.0.0"):
                manager.finalize("2.0.0")
            self.assertFalse(manager.config.manifest_path.exists())

    def test_manifest_contains_no_credentials_or_patient_data(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            manager = self._manager(Path(temporary))
            manager.config.python_executable.parent.mkdir(parents=True)
            manager.config.python_executable.write_bytes(b"python")
            manager.finalize("1.0.0")
            payload = json.loads(
                manager.config.manifest_path.read_text(encoding="utf-8")
            )
            self.assertEqual(payload["python_version"], "3.12")
            self.assertEqual(payload["engine_version"], "1.0.0")
            self.assertNotIn("password", payload)
            self.assertNotIn("source", payload)


if __name__ == "__main__":
    unittest.main()
