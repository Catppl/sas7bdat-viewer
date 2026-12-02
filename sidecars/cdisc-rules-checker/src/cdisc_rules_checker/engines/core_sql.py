from __future__ import annotations

import json
import os
import queue
import re
import signal
import subprocess
import threading
import time
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from pathlib import Path

from ..models import StagedValidationJob, ValidationResult
from ..results import CoreJsonResultParser, SqliteResultStore
from ..staging import source_digest
from .base import (
    CancellationToken,
    EngineAdapter,
    ProgressCallback,
    ValidationCancelled,
)

DICTIONARY_FLAGS = {
    "loinc": "--loinc",
    "meddra": "--meddra",
    "medrt": "--medrt",
    "snomed": "--snomed",
    "unii": "--unii",
    "whodrug": "--whodrug",
}
MAX_LOG_BYTES = 2 * 1024 * 1024
SHA256_PATTERN = re.compile(r"[0-9a-fA-F]{64}\Z")
DATASET_LOADING_PATTERN = re.compile(r"Loading dataset (?P<name>.+?) into table ")
DATASET_LOADED_PATTERN = re.compile(r"Successfully loaded (?P<name>.+?)\s*$")
PERCENT_LINE_PATTERN = re.compile(r"^\s*(?P<percent>\d{1,3})\s*$")


class CoreEngineError(RuntimeError):
    """Raised when CORE cannot be started or does not produce a valid report."""


@dataclass(frozen=True)
class CoreSqlEngineConfig:
    python_executable: Path
    core_script: Path
    rules_source: str = "core-contributor bundled cache"
    rules_revision: str = "unverified-development-cache"
    rules_sha256: str = ""

    def validate(self) -> None:
        if not self.python_executable.is_file():
            raise CoreEngineError(
                f"CORE Python executable does not exist: {self.python_executable}"
            )
        if not self.core_script.is_file():
            raise CoreEngineError(f"CORE script does not exist: {self.core_script}")
        if not self.rules_revision.strip():
            raise CoreEngineError("Rules revision must not be empty.")
        if self.rules_sha256 and not SHA256_PATTERN.fullmatch(self.rules_sha256):
            raise CoreEngineError("Rules SHA-256 must contain 64 hexadecimal digits.")


class CoreSqlEngineAdapter(EngineAdapter):
    def __init__(
        self,
        config: CoreSqlEngineConfig,
        *,
        parser: CoreJsonResultParser | None = None,
        result_store: SqliteResultStore | None = None,
        poll_interval: float = 0.05,
    ) -> None:
        self.config = config
        self.parser = parser or CoreJsonResultParser()
        self.result_store = result_store or SqliteResultStore()
        self.poll_interval = max(0.01, poll_interval)

    def probe(self) -> dict[str, object]:
        self.config.validate()
        completed = subprocess.run(
            [
                str(self.config.python_executable),
                str(self.config.core_script),
                "version",
            ],
            cwd=self.config.core_script.parent,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
            shell=False,
        )
        version = completed.stdout.strip()
        return {
            "engine_id": "verisian-core-sql",
            "engine_version": version,
            "validation_available": completed.returncode == 0 and bool(version),
            "return_code": completed.returncode,
            "supported_standard": "SDTMIG",
            "supported_standard_versions": ["3.2", "3.3", "3.4"],
            "supported_formats": ["xpt", "sas7bdat"],
            "scope": "full-sdtm-study-validation",
            "rules_source": self.config.rules_source,
            "rules_revision": self.config.rules_revision,
            "rules_sha256": self.config.rules_sha256,
            "rules_traceability_complete": bool(self.config.rules_sha256),
        }

    def validate(
        self,
        job: StagedValidationJob,
        cancellation: CancellationToken,
        progress: ProgressCallback,
    ) -> ValidationResult:
        self.config.validate()
        cancellation.raise_if_cancelled()
        self._record_engine_metadata(job)
        output_base = job.output_dir / "core-report"
        stdout_path = job.logs_dir / "core-stdout.log"
        stderr_path = job.logs_dir / "core-stderr.log"
        command = self.build_command(job, output_base)
        progress(20, "Starting Verisian CORE SQL Engine")
        creation_flags = (
            getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            | getattr(subprocess, "CREATE_NO_WINDOW", 0)
            if os.name == "nt"
            else 0
        )
        with (
            stdout_path.open("w", encoding="utf-8") as stdout_file,
            stderr_path.open("w", encoding="utf-8") as stderr_file,
        ):
            del stdout_file, stderr_file
            process = subprocess.Popen(
                command,
                cwd=self.config.core_script.parent,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                shell=False,
                creationflags=creation_flags,
                start_new_session=os.name != "nt",
            )
            output_queue: queue.Queue[tuple[str, str]] = queue.Queue()
            output_threads = self._start_output_pumps(
                process,
                stdout_path,
                stderr_path,
                output_queue,
            )
            total_datasets = max(len(job.request.dataset_paths), 1)
            loaded_datasets = 0
            current_dataset = ""
            rules_started_at: float | None = None
            validation_started_at = time.monotonic()
            progress(45, "CORE is validating the SDTM study folder; ETA calculating")
            while process.poll() is None:
                try:
                    cancellation.raise_if_cancelled()
                except ValidationCancelled:
                    self._terminate_process_tree(process)
                    for output_thread in output_threads:
                        output_thread.join(timeout=2)
                    self._trim_log(stdout_path)
                    self._trim_log(stderr_path)
                    raise
                while True:
                    try:
                        _channel, line = output_queue.get_nowait()
                    except queue.Empty:
                        break
                    dataset_match = DATASET_LOADING_PATTERN.search(line)
                    if dataset_match:
                        current_dataset = dataset_match.group("name").strip()
                        progress(
                            45,
                            f"CORE loading domain {self._domain_label(current_dataset)} "
                            f"({loaded_datasets + 1}/{total_datasets}); ETA calculating",
                        )
                        continue
                    loaded_match = DATASET_LOADED_PATTERN.search(line)
                    if loaded_match:
                        loaded_datasets = min(loaded_datasets + 1, total_datasets)
                        if loaded_datasets >= total_datasets:
                            rules_started_at = time.monotonic()
                        eta = self._estimated_completion(
                            validation_started_at,
                            loaded_datasets / total_datasets * 100,
                        )
                        progress(
                            45,
                            f"CORE loaded domain "
                            f"{self._domain_label(loaded_match.group('name'))} "
                            f"({loaded_datasets}/{total_datasets})"
                            f"{f'; estimated completion {eta}' if eta else ''}",
                        )
                        continue
                    percent_match = PERCENT_LINE_PATTERN.match(line)
                    if percent_match and loaded_datasets >= total_datasets:
                        rule_percent = min(int(percent_match.group("percent")), 100)
                        if rules_started_at is None:
                            rules_started_at = time.monotonic()
                        eta = self._estimated_completion(rules_started_at, rule_percent)
                        progress(
                            45,
                            f"CORE validating rules: {rule_percent}%"
                            f"{f'; estimated completion {eta}' if eta else ''}",
                        )
                time.sleep(self.poll_interval)
            for output_thread in output_threads:
                output_thread.join(timeout=2)
            while True:
                try:
                    _channel, line = output_queue.get_nowait()
                except queue.Empty:
                    break
                loaded_match = DATASET_LOADED_PATTERN.search(line)
                if loaded_match:
                    loaded_datasets = min(loaded_datasets + 1, total_datasets)
        self._trim_log(stdout_path)
        self._trim_log(stderr_path)
        if process.returncode != 0:
            raise CoreEngineError(
                f"CORE exited with code {process.returncode}. "
                f"See {stderr_path.name} in the run diagnostics."
            )
        cancellation.raise_if_cancelled()
        if source_digest(job.request, cancellation) != job.source_sha256:
            raise CoreEngineError(
                "The SDTM source folder or Define-XML changed during validation. "
                "The result was discarded."
            )
        report_json = output_base.with_suffix(".json")
        report_xlsx = output_base.with_suffix(".xlsx")
        if not report_json.is_file():
            raise CoreEngineError("CORE completed without creating a JSON report.")
        native_reports = tuple(
            path for path in (report_json, report_xlsx) if path.is_file()
        )
        progress(90, "Normalizing CORE JSON results")
        result = self.parser.parse(
            report_json,
            job,
            native_report_paths=native_reports,
            rules_source=self.config.rules_source,
            rules_revision=self.config.rules_revision,
            rules_sha256=self.config.rules_sha256,
        )
        result_store_path = job.output_dir / "normalized-results.sqlite"
        self.result_store.write(result, result_store_path)
        result = replace(result, result_store_path=result_store_path)
        self._write_engine_run(job, command, result.engine_version)
        progress(100, "CORE validation complete")
        return result

    @staticmethod
    def _start_output_pumps(
        process: subprocess.Popen[str],
        stdout_path: Path,
        stderr_path: Path,
        output_queue: queue.Queue[tuple[str, str]],
    ) -> tuple[threading.Thread, ...]:
        threads: list[threading.Thread] = []
        for channel, stream, path in (
            ("stdout", process.stdout, stdout_path),
            ("stderr", process.stderr, stderr_path),
        ):
            if stream is None:
                continue

            def pump(
                stream=stream,
                path=path,
                channel=channel,
            ) -> None:
                with path.open("w", encoding="utf-8") as log_file:
                    for line in iter(stream.readline, ""):
                        log_file.write(line)
                        log_file.flush()
                        output_queue.put((channel, line.rstrip("\r\n")))
                stream.close()

            thread = threading.Thread(target=pump, daemon=True)
            thread.start()
            threads.append(thread)
        return tuple(threads)

    @staticmethod
    def _domain_label(dataset_name: str) -> str:
        return Path(dataset_name.strip().strip('"')).stem.upper() or dataset_name

    @staticmethod
    def _estimated_completion(started_at: float, percent: float) -> str | None:
        if percent < 5 or percent >= 100:
            return None
        elapsed = time.monotonic() - started_at
        remaining = elapsed * (100 - percent) / percent
        return (datetime.now().astimezone() + timedelta(seconds=remaining)).strftime(
            "%H:%M"
        )

    def build_command(
        self,
        job: StagedValidationJob,
        output_base: Path,
    ) -> list[str]:
        request = job.request
        command = [
            str(self.config.python_executable),
            str(self.config.core_script),
            "validate",
            "-s",
            "sdtmig",
            "-v",
            request.standard_version.replace(".", "-"),
            "-mem",
            "-of",
            "JSON",
            "-of",
            "XLSX",
            "-o",
            str(output_base),
            "-p",
            "percents",
            "-l",
            "info",
        ]
        for dataset_path in request.dataset_paths:
            command.extend(["-dp", str(dataset_path.resolve())])
        if job.staged_define_path is not None:
            command.extend(["-dxp", str(job.staged_define_path)])
        for package in request.controlled_terminology:
            command.extend(["-ct", package])
        for name, path in sorted(request.dictionary_paths.items()):
            flag = DICTIONARY_FLAGS.get(name.casefold())
            if flag is None:
                raise CoreEngineError(f"Unsupported dictionary type: {name}")
            command.extend([flag, str(path)])
        return command

    def _terminate_process_tree(self, process: subprocess.Popen[str]) -> None:
        if process.poll() is not None:
            return
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                capture_output=True,
                check=False,
                shell=False,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=3)
        else:
            try:
                os.killpg(process.pid, signal.SIGTERM)
            except ProcessLookupError:
                return
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait(timeout=3)

    def _trim_log(self, path: Path) -> None:
        if not path.is_file() or path.stat().st_size <= MAX_LOG_BYTES:
            return
        with path.open("rb") as stream:
            stream.seek(-MAX_LOG_BYTES, os.SEEK_END)
            tail = stream.read()
        newline = tail.find(b"\n")
        if newline >= 0:
            tail = tail[newline + 1 :]
        marker = b"[Earlier log output was trimmed by CDISC Rules Checker.]\n"
        path.write_bytes(marker + tail)

    def _write_engine_run(
        self,
        job: StagedValidationJob,
        command: list[str],
        engine_version: str,
    ) -> None:
        payload = {
            "engine_id": "verisian-core-sql",
            "engine_version": engine_version,
            "rules_source": self.config.rules_source,
            "rules_revision": self.config.rules_revision,
            "rules_sha256": self.config.rules_sha256,
            "command_argv": command,
            "shell": False,
        }
        (job.run_dir / "engine-run.json").write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    def _record_engine_metadata(self, job: StagedValidationJob) -> None:
        payload = json.loads(job.manifest_path.read_text(encoding="utf-8"))
        payload["engine"] = {
            "engine_id": "verisian-core-sql",
            "rules_source": self.config.rules_source,
            "rules_revision": self.config.rules_revision,
            "rules_sha256": self.config.rules_sha256,
        }
        temporary = job.manifest_path.with_suffix(".json.partial")
        temporary.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        temporary.replace(job.manifest_path)
