from __future__ import annotations

import json
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from cdisc_rules_checker.engines import (
    CancellationToken,
    CoreEngineError,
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
                CoreSqlEngineConfig(
                    Path(sys.executable),
                    core_script,
                    rules_revision="test-rules-r1",
                    rules_sha256="a" * 64,
                ),
                poll_interval=0.01,
            )
            output_base = job.output_dir / "core-report"
            (job.request.source_path / "notes.xlsx").write_bytes(b"not an SDTM dataset")
            (job.request.source_path / "run.log").write_text("ignore me", encoding="utf-8")

            command = adapter.build_command(job, output_base)
            self.assertIsInstance(command, list)
            self.assertIn(str(job.request.dataset_paths[0].resolve()), command)
            self.assertIn("-dp", command)
            self.assertNotIn(str(job.request.source_path / "notes.xlsx"), command)
            self.assertNotIn(str(job.request.source_path / "run.log"), command)
            self.assertEqual(command[command.index("-p") + 1], "percents")
            self.assertEqual(command[command.index("-l") + 1], "info")
            self.assertNotIn("-d", command)
            self.assertNotIn(" ".join(command), command)

            result = adapter.validate(
                job,
                CancellationToken(),
                lambda _percent, _message: None,
            )

            self.assertEqual(result.engine_id, "verisian-core-sql")
            self.assertEqual(result.engine_version, "1.0.0")
            self.assertEqual(result.issue_count, 1)
            self.assertEqual(result.rules_revision, "test-rules-r1")
            self.assertEqual(result.rules_sha256, "a" * 64)
            self.assertTrue(result.result_store_path.is_file())
            self.assertEqual(len(result.native_report_paths), 2)
            engine_run = json.loads(
                (job.run_dir / "engine-run.json").read_text(encoding="utf-8")
            )
            self.assertFalse(engine_run["shell"])
            self.assertEqual(engine_run["command_argv"], command)
            self.assertEqual(engine_run["rules_revision"], "test-rules-r1")
            run_manifest = json.loads(job.manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(
                run_manifest["engine"]["rules_revision"],
                "test-rules-r1",
            )

    def test_probe_reports_capability_and_rules_traceability(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            adapter = CoreSqlEngineAdapter(
                CoreSqlEngineConfig(
                    Path(sys.executable),
                    self._fake_core(root, sleep_seconds=0),
                    rules_revision="approved-r1",
                    rules_sha256="b" * 64,
                )
            )

            payload = adapter.probe()

            self.assertTrue(payload["validation_available"])
            self.assertEqual(payload["supported_standard"], "SDTMIG")
            self.assertEqual(payload["rules_revision"], "approved-r1")
            self.assertTrue(payload["rules_traceability_complete"])

    def test_log_trimming_keeps_tail_and_adds_marker(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            adapter = CoreSqlEngineAdapter(
                CoreSqlEngineConfig(
                    Path(sys.executable),
                    self._fake_core(root, sleep_seconds=0),
                )
            )
            log_path = root / "core.log"
            log_path.write_bytes(b"first line\nsecond line\nlast line\n")

            with patch("cdisc_rules_checker.engines.core_sql.MAX_LOG_BYTES", 20):
                adapter._trim_log(log_path)

            content = log_path.read_text(encoding="utf-8")
            self.assertTrue(content.startswith("[Earlier log output was trimmed"))
            self.assertTrue(content.endswith("last line\n"))
            self.assertNotIn("first line", content)

    def test_invalid_rules_hash_is_rejected_before_engine_start(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = CoreSqlEngineConfig(
                Path(sys.executable),
                self._fake_core(root, sleep_seconds=0),
                rules_sha256="not-a-sha256",
            )
            with self.assertRaisesRegex(CoreEngineError, "64 hexadecimal"):
                config.validate()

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
        source = root / "SDTM"
        source.mkdir()
        (source / source_name).write_bytes(b"fixture")
        return DatasetStager(root / "runs").prepare(
            ValidationRequest(source, "3.4"),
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
