from __future__ import annotations

import os
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from cdisc_rules_checker.engines import FakeEngineAdapter
from cdisc_rules_checker.models import ValidationFailure
from cdisc_rules_checker.staging import DatasetStager
from cdisc_rules_checker.ui import CdiscRulesCheckerWindow


class UiSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from PySide6.QtWidgets import QApplication

        cls.application = QApplication.instance() or QApplication([])

    def test_standalone_window_identifies_fake_engine(self) -> None:
        window = CdiscRulesCheckerWindow()
        try:
            window.show()
            self.application.processEvents()
            self.assertEqual(window.windowTitle(), "CDISC Rules Checker")
            self.assertIn("Fake", window.run_button.text())
            self.assertFalse(window.cancel_button.isEnabled())
            self.assertEqual(window.history_table.rowCount(), 0)
        finally:
            window.close()
            self.application.processEvents()

    def test_fake_run_adds_traceable_history_row(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            dataset = Path(directory) / "SDTM"
            dataset.mkdir()
            (dataset / "dm.xpt").write_bytes(b"development fixture only")
            window = CdiscRulesCheckerWindow(
                engine=FakeEngineAdapter(step_delay=0),
                stager=DatasetStager(Path(directory) / "runs"),
                initial_source=dataset,
            )
            try:
                window.start_validation()
                self._wait_until(lambda: window._thread is None)
                self.assertEqual(window.history_table.rowCount(), 1)
                self.assertEqual(window.history_table.item(0, 1).text(), "SDTM")
                self.assertEqual(window.history_table.item(0, 3).text(), "COMPLETED")
                self.assertEqual(window.history_table.item(0, 4).text(), "1")
                self.assertIn("run_completed", window.diagnostics_edit.toPlainText())
                self.assertIn("no CDISC rules", window.statusBar().currentMessage())
            finally:
                window.close()
                self.application.processEvents()

    def test_invalid_source_names_the_source_dataset_problem(self) -> None:
        window = CdiscRulesCheckerWindow()
        try:
            window.source_edit.setText("missing-sdtm")
            window.start_validation()
            self.assertIn(
                "SDTM dataset folder does not exist",
                window.statusBar().currentMessage(),
            )
            self.assertEqual(window.history_table.rowCount(), 0)
        finally:
            window.close()
            self.application.processEvents()

    def test_failed_run_keeps_and_displays_core_logs(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            run_dir = Path(directory) / "runs" / "failed"
            logs_dir = run_dir / "logs"
            logs_dir.mkdir(parents=True)
            (logs_dir / "core-stdout.log").write_text(
                "usage output\n", encoding="utf-8"
            )
            (logs_dir / "core-stderr.log").write_text(
                "invalid option --example\n", encoding="utf-8"
            )
            window = CdiscRulesCheckerWindow(
                stager=DatasetStager(Path(directory) / "runs")
            )
            try:
                window._validation_failed(
                    ValidationFailure("CORE exited with code 2.", run_dir)
                )
                diagnostics = window.diagnostics_edit.toPlainText()
                self.assertIn("core-stdout.log", diagnostics)
                self.assertIn("usage output", diagnostics)
                self.assertIn("core-stderr.log", diagnostics)
                self.assertIn("invalid option", diagnostics)
                self.assertIn(run_dir, window._retained_run_dirs)
            finally:
                window.close()
                self.application.processEvents()

    def test_core_phase_uses_busy_progress_and_elapsed_status(self) -> None:
        window = CdiscRulesCheckerWindow()
        try:
            window._run_started_at = datetime.now().astimezone()
            window._progress_changed(45, "CORE is validating the SDTM study folder")
            self.assertEqual(window.progress_bar.minimum(), 0)
            self.assertEqual(window.progress_bar.maximum(), 0)
            self.assertIn("Elapsed 00:00:", window.statusBar().currentMessage())

            window._progress_changed(90, "Normalizing CORE JSON results")
            self.assertEqual(window.progress_bar.maximum(), 100)
        finally:
            window.close()
            self.application.processEvents()

    def test_cancel_reaches_running_worker_without_waiting_for_thread_queue(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as directory:
            dataset = Path(directory) / "SDTM"
            dataset.mkdir()
            (dataset / "dm.xpt").write_bytes(b"development fixture only")
            window = CdiscRulesCheckerWindow(
                engine=FakeEngineAdapter(step_delay=0.1),
                stager=DatasetStager(Path(directory) / "runs"),
                initial_source=dataset,
            )
            try:
                window.start_validation()
                window.cancel_validation()
                self._wait_until(lambda: window._thread is None)
                self.assertEqual(window.history_table.rowCount(), 0)
                self.assertIn("run_cancelled", window.diagnostics_edit.toPlainText())
                self.assertIn("cancelled", window.statusBar().currentMessage())
            finally:
                window.close()
                self.application.processEvents()

    def _wait_until(self, predicate, timeout: float = 3.0) -> None:
        deadline = time.monotonic() + timeout
        while not predicate():
            if time.monotonic() >= deadline:
                self.fail("Timed out waiting for background fake validation")
            self.application.processEvents()
            time.sleep(0.01)


if __name__ == "__main__":
    unittest.main()
