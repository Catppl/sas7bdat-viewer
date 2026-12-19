from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from clinical_data_viewer.windows_association import (
    _command_executable,
    _same_executable,
    application_command,
    is_default_sas_application,
)


class WindowsAssociationTests(unittest.TestCase):
    def test_frozen_command_quotes_executable_and_file_argument(self) -> None:
        with (
            patch.object(sys, "frozen", True, create=True),
            patch.object(
                sys, "executable", r"C:\Program Files\SASDataViewer\SASDataViewer.exe"
            ),
        ):
            self.assertEqual(
                application_command(),
                r'"C:\Program Files\SASDataViewer\SASDataViewer.exe" "%1"',
            )

    def test_source_command_includes_run_script(self) -> None:
        with (
            patch.object(sys, "frozen", False, create=True),
            patch.object(sys, "executable", r"C:\Python\python.exe"),
            patch.object(sys, "argv", [r"C:\viewer\run.py"]),
        ):
            self.assertEqual(
                application_command(),
                r'"C:\Python\python.exe" '
                r'"C:\viewer\run.py" "%1"',
            )

    def test_command_matching_ignores_case_and_slash_style(self) -> None:
        command = r'"C:\Program Files\SASDataViewer\SASDataViewer.exe" "%1"'
        self.assertEqual(
            _command_executable(command),
            r"C:\Program Files\SASDataViewer\SASDataViewer.exe",
        )
        self.assertTrue(
            _same_executable(
                _command_executable(command),
                str(Path("C:/Program Files/SASDataViewer/SASDataViewer.exe")),
            )
        )

    def test_non_windows_never_prompts_as_not_default(self) -> None:
        with patch.object(sys, "platform", "darwin"):
            self.assertTrue(is_default_sas_application())


if __name__ == "__main__":
    unittest.main()
