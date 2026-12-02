from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from cdisc_rules_checker.engines import (
    CancellationToken,
    FakeEngineAdapter,
    ValidationCancelled,
)
from cdisc_rules_checker.models import (
    RuleStatus,
    ValidationRequest,
)
from cdisc_rules_checker.staging import DatasetStager


class FakeEngineTests(unittest.TestCase):
    def _dataset(self, directory: str, name: str = "dm.xpt") -> Path:
        path = Path(directory) / "SDTM" / name
        path.parent.mkdir()
        path.write_bytes(b"development fixture only")
        return path.parent

    def test_fake_engine_exercises_success_issue_and_skipped_states(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            request = ValidationRequest(self._dataset(directory), "3.4")
            stager = DatasetStager(Path(directory) / "runs")
            job = stager.prepare(request, CancellationToken())
            progress: list[tuple[int, str]] = []
            result = FakeEngineAdapter(step_delay=0).validate(
                job,
                CancellationToken(),
                lambda percent, message: progress.append((percent, message)),
            )

        self.assertEqual(result.issue_count, 1)
        self.assertEqual(
            {outcome.status for outcome in result.outcomes},
            {
                RuleStatus.SUCCESS,
                RuleStatus.ISSUE_REPORTED,
                RuleStatus.SKIPPED,
            },
        )
        self.assertEqual(progress[-1][0], 100)
        self.assertEqual(result.engine_id, "development-fake-engine")

    def test_cancelled_token_stops_before_fake_results_are_built(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            request = ValidationRequest(self._dataset(directory), "3.4")
            stager = DatasetStager(Path(directory) / "runs")
            job = stager.prepare(request, CancellationToken())
            cancellation = CancellationToken()
            cancellation.cancel()
            with self.assertRaises(ValidationCancelled):
                FakeEngineAdapter(step_delay=0).validate(
                    job,
                    cancellation,
                    lambda _percent, _message: None,
                )

    def test_request_rejects_unsupported_input_without_running_engine(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            request = ValidationRequest(
                self._dataset(directory, "dm.csv"),
                "3.4",
            )
            with self.assertRaisesRegex(ValueError, "no XPT or SAS7BDAT"):
                request.validate()

    def test_request_rejects_unsupported_standard_version(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            request = ValidationRequest(self._dataset(directory), "4.0")
            with self.assertRaisesRegex(ValueError, "Unsupported SDTMIG"):
                request.validate()


if __name__ == "__main__":
    unittest.main()
