from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cdisc_rules_checker.app import build_parser, engine_from_arguments, main


class AppArgumentTests(unittest.TestCase):
    def test_source_argument_is_a_path(self) -> None:
        arguments = build_parser().parse_args(
            ["--source", r"C:\Study Data\dm.sas7bdat"]
        )
        self.assertEqual(
            arguments.source,
            Path(r"C:\Study Data\dm.sas7bdat"),
        )

    def test_developer_core_arguments_remain_separate_paths(self) -> None:
        arguments = build_parser().parse_args(
            [
                "--core-root",
                r"C:\CORE Checkout",
                "--core-python",
                r"C:\CORE Runtime\python.exe",
                "--domain",
                "DM",
                "--rules-revision",
                "approved-r1",
                "--rules-sha256",
                "c" * 64,
            ]
        )
        self.assertEqual(arguments.core_root, Path(r"C:\CORE Checkout"))
        self.assertEqual(
            arguments.core_python,
            Path(r"C:\CORE Runtime\python.exe"),
        )
        self.assertEqual(arguments.domain, "DM")
        self.assertEqual(arguments.rules_revision, "approved-r1")
        self.assertEqual(arguments.rules_sha256, "c" * 64)

    def test_rule_catalog_argument_is_a_path(self) -> None:
        arguments = build_parser().parse_args(
            ["--rule-catalog", r"C:\Bundle\core-rule-catalog.json"]
        )
        self.assertEqual(
            arguments.rule_catalog,
            Path(r"C:\Bundle\core-rule-catalog.json"),
        )

    def test_smoke_mode_exits_without_starting_event_loop(self) -> None:
        self.assertEqual(main(["--smoke-test"]), 0)

    def test_probe_json_explicitly_disables_real_validation(self) -> None:
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(main(["--probe-json"]), 0)
        payload = json.loads(output.getvalue())
        self.assertFalse(payload["validation_available"])
        self.assertEqual(payload["engine_mode"], "fake")
        self.assertEqual(payload["target_platform"], "windows-11-x64")

    def test_relative_core_paths_are_resolved_before_engine_launch(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            internal = root / "_internal"
            core = internal / "cdisc-sidecar" / "_internal" / "core"
            core.mkdir(parents=True)
            (core / "core.py").write_text(
                "print('1.0.0')\n",
                encoding="utf-8",
            )
            previous_directory = Path.cwd()
            try:
                os.chdir(internal)
                arguments = build_parser().parse_args(
                    [
                        "--core-root",
                        "cdisc-sidecar/_internal/core",
                        "--core-python",
                        sys.executable,
                        "--rules-revision",
                        "approved-r1",
                        "--rules-sha256",
                        "a" * 64,
                    ]
                )
                engine = engine_from_arguments(arguments)
                self.assertTrue(engine.config.core_script.is_absolute())
                self.assertEqual(engine.probe()["engine_version"], "1.0.0")
            finally:
                os.chdir(previous_directory)

    def test_probe_json_reports_explicit_developer_core_capabilities(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            root.joinpath("core.py").write_text(
                "print('1.0.0')\n",
                encoding="utf-8",
            )
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                exit_code = main(
                    [
                        "--probe-json",
                        "--core-root",
                        str(root),
                        "--core-python",
                        sys.executable,
                        "--rules-revision",
                        "approved-r1",
                        "--rules-sha256",
                        "d" * 64,
                    ]
                )

        payload = json.loads(output.getvalue())
        self.assertEqual(exit_code, 0)
        self.assertTrue(payload["validation_available"])
        self.assertEqual(payload["engine_mode"], "sql")
        self.assertEqual(payload["engine"]["rules_revision"], "approved-r1")

    def test_managed_pip_probe_reports_runtime_not_ready_without_installing(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            core = root / "core"
            core.mkdir()
            (core / "core.py").write_text("print('1.0.0')\n", encoding="utf-8")
            requirements = core / "requirements.txt"
            requirements.write_text("pgserver==0.1.4\n", encoding="utf-8")
            output = io.StringIO()
            with (
                patch.dict("os.environ", {"LOCALAPPDATA": str(root / "local")}),
                contextlib.redirect_stdout(output),
            ):
                exit_code = main(
                    [
                        "--probe-json",
                        "--core-root",
                        str(core),
                        "--runtime-mode",
                        "managed-pip",
                        "--runtime-requirements",
                        str(requirements),
                        "--runtime-id",
                        "core-1.0.0-test",
                        "--trusted-host",
                        "pypi.org",
                        "--trusted-host",
                        "files.pythonhosted.org",
                    ]
                )

        payload = json.loads(output.getvalue())
        self.assertEqual(exit_code, 0)
        self.assertEqual(payload["engine_mode"], "managed-pip")
        self.assertFalse(payload["managed_runtime_ready"])
        self.assertFalse(payload["validation_available"])


if __name__ == "__main__":
    unittest.main()
