from __future__ import annotations

import unittest
from pathlib import Path

PACKAGE_ROOT = Path(__file__).parents[2] / "src" / "cdisc_rules_checker"


class ArchitectureTests(unittest.TestCase):
    def test_core_models_and_engines_do_not_import_qt_viewer_or_p21(self) -> None:
        for directory in ("models", "engines", "results"):
            for path in (PACKAGE_ROOT / directory).glob("*.py"):
                source = path.read_text(encoding="utf-8")
                with self.subTest(path=path.name):
                    self.assertNotIn("PySide6", source)
                    self.assertNotIn("clinical_data_viewer", source)
                    self.assertNotIn("p21_issue_explorer", source)

        staging_source = (PACKAGE_ROOT / "staging.py").read_text(encoding="utf-8")
        self.assertNotIn("PySide6", staging_source)
        self.assertNotIn("clinical_data_viewer", staging_source)
        self.assertNotIn("p21_issue_explorer", staging_source)

    def test_sidecar_does_not_import_viewer_or_p21_anywhere(self) -> None:
        for path in PACKAGE_ROOT.rglob("*.py"):
            source = path.read_text(encoding="utf-8")
            with self.subTest(path=path.relative_to(PACKAGE_ROOT)):
                self.assertNotIn("from clinical_data_viewer", source)
                self.assertNotIn("import clinical_data_viewer", source)
                self.assertNotIn("from p21_issue_explorer", source)
                self.assertNotIn("import p21_issue_explorer", source)


if __name__ == "__main__":
    unittest.main()
