from __future__ import annotations

import json
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

from cdisc_rules_checker.engines import (
    CancellationToken,
    CoreSqlEngineAdapter,
    CoreSqlEngineConfig,
    ValidationCancelled,
)
from cdisc_rules_checker.models import ValidationRequest
from cdisc_rules_checker.staging import DatasetStager

FIXTURE = Path(__file__).parents[1] / "fixtures" / "core_report.json"


class CoreSqlEngineTests(unittest.TestCase):
    def test_command_is_an_argument_list_and_real_subprocess_is_parsed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            core_script = self._fake_core(root, sleep_seconds=0)
            job = self._job(root, source_name="DM data; harmless.xpt")
            adapter = CoreSqlEngineAdapter(
                CoreSqlEngineConfig(Path(sys.executable), core_script),
                poll_interval=0.01,
            )
            output_base = job.output_dir / "core-report"

            command = adapter.build_command(job, output_base)
            self.assertIsInstance(command, list)
            self.assertIn(str(job.staged_dataset_path), command)
            self.assertNotIn(" ".join(command), command)

            result = adapter.validate(
                job,
                CancellationToken(),
                lambda _percent, _message: None,
            )

            self.assertEqual(result.engine_id, "verisian-core-sql")
            self.assertEqual(result.engine_version, "1.0.0")
            self.assertEqual(result.issue_count, 1)
            self.assertTrue(result.result_store_path.is_file())
            self.assertEqual(len(result.native_report_paths), 2)
            engine_run = json.loads(
                (job.run_dir / "engine-run.json").read_text(encoding="utf-8")
            )
            self.assertFalse(engine_run["shell"])
            self.assertEqual(engine_run["command_argv"], command)

    def test_cancellation_terminates_running_engine(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            core_script = self._fake_core(root, sleep_seconds=5)
            job = self._job(root)
            adapter = CoreSqlEngineAdapter(
                CoreSqlEngineConfig(Path(sys.executable), core_script),
                poll_interval=0.01,
            )
            cancellation = CancellationToken()
            timer = threading.Timer(0.1, cancellation.cancel)
            timer.start()
            started = time.monotonic()
            try:
                with self.assertRaises(ValidationCancelled):
                    adapter.validate(
                        job,
                        cancellation,
                        lambda _percent, _message: None,
                    )
            finally:
                timer.cancel()

            self.assertLess(time.monotonic() - started, 3)
            self.assertFalse((job.output_dir / "core-report.json").exists())

    def _job(self, root: Path, source_name: str = "dm.xpt"):
        source = root / source_name
        source.write_bytes(b"fixture")
        return DatasetStager(root / "runs").prepare(
            ValidationRequest(source, "3.4", "DM"),
            CancellationToken(),
        )

    def _fake_core(self, root: Path, *, sleep_seconds: int) -> Path:
        fixture_json = FIXTURE.read_text(encoding="utf-8")
        script = root / "core.py"
        script.write_text(
            "from pathlib import Path\n"
            "import sys\n"
            "import time\n"
            "if sys.argv[1] == 'version':\n"
            "    print('1.0.0')\n"
            "    raise SystemExit(0)\n"
            f"time.sleep({sleep_seconds})\n"
            "output = Path(sys.argv[sys.argv.index('-o') + 1])\n"
            f"output.with_suffix('.json').write_text({fixture_json!r}, "
            "encoding='utf-8')\n"
            "output.with_suffix('.xlsx').write_bytes(b'fake xlsx')\n",
            encoding="utf-8",
        )
        return script


if __name__ == "__main__":
    unittest.main()
