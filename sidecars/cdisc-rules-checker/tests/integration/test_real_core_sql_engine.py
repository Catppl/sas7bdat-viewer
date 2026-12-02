from __future__ import annotations

import os
import tempfile
import unittest
from collections import Counter
from pathlib import Path

from cdisc_rules_checker.engines import (
    CancellationToken,
    CoreSqlEngineAdapter,
    CoreSqlEngineConfig,
)
from cdisc_rules_checker.models import RuleStatus, ValidationRequest
from cdisc_rules_checker.staging import DatasetStager


class RealCoreSqlEngineTests(unittest.TestCase):
    @unittest.skipUnless(
        os.environ.get("CORE_ROOT")
        and os.environ.get("CORE_PYTHON")
        and os.environ.get("CORE_DM_FIXTURE"),
        "Set CORE_ROOT, CORE_PYTHON and CORE_DM_FIXTURE to run real CORE.",
    )
    def test_single_dm_dataset_end_to_end(self) -> None:
        core_root = Path(os.environ["CORE_ROOT"])
        source = Path(os.environ["CORE_DM_FIXTURE"])
        with tempfile.TemporaryDirectory() as directory:
            stager = DatasetStager(Path(directory) / "runs")
            job = stager.prepare(
                ValidationRequest(source.parent, "3.4"),
                CancellationToken(),
            )
            try:
                result = CoreSqlEngineAdapter(
                    CoreSqlEngineConfig(
                        Path(os.environ["CORE_PYTHON"]),
                        core_root / "core.py",
                    )
                ).validate(
                    job,
                    CancellationToken(),
                    lambda _percent, _message: None,
                )

                statuses = [outcome.status for outcome in result.outcomes]
                self.assertEqual(result.engine_version, "1.0.0")
                self.assertEqual(
                    Counter(statuses),
                    {
                        RuleStatus.SUCCESS: 155,
                        RuleStatus.SKIPPED: 395,
                        RuleStatus.ISSUE_REPORTED: 12,
                    },
                )
                self.assertEqual(result.issue_count, 385)
                self.assertTrue(result.result_store_path.is_file())
                self.assertEqual(
                    {path.suffix for path in result.native_report_paths},
                    {".json", ".xlsx"},
                )
            finally:
                stager.release(job)


if __name__ == "__main__":
    unittest.main()
