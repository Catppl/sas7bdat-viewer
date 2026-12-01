from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QProcess
from PySide6.QtWidgets import QApplication

from clinical_data_viewer.domain import DatasetHandle, DatasetMetadata, VariableMetadata
from clinical_data_viewer.filter_history import FilterHistory
from clinical_data_viewer.integrations.cdisc.host import CdiscHostController
from clinical_data_viewer.integrations.cdisc.manifest import (
    CdiscSidecarManifest,
    ManifestError,
    discover_sidecar_manifest,
)
from clinical_data_viewer.integrations.cdisc.protocol import (
    PROTOCOL_VERSION,
    FrameDecoder,
    ProtocolMessage,
    encode_message,
)
from clinical_data_viewer.settings import AppSettings
from clinical_data_viewer.temp_manager import TempManager
from clinical_data_viewer.ui.main_window import MainWindow


class TestSettings(AppSettings):
    def save(self, path=None):
        return None


class FakeProcess:
    def __init__(self) -> None:
        self.program = ""
        self.arguments: list[str] = []
        self.working_directory = ""

    def state(self):
        return QProcess.ProcessState.NotRunning

    def setWorkingDirectory(self, path: str) -> None:
        self.working_directory = path

    def start(self, program: str, arguments: list[str]) -> None:
        self.program = program
        self.arguments = arguments


class FakeServer:
    def __init__(self) -> None:
        self.name = ""

    def isListening(self) -> bool:
        return bool(self.name)

    def listen(self, name: str) -> bool:
        self.name = name
        return True

    def close(self) -> None:
        self.name = ""


class CdiscIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.application = QApplication.instance() or QApplication([])

    def test_protocol_decodes_partial_and_coalesced_frames(self) -> None:
        message = ProtocolMessage(
            PROTOCOL_VERSION,
            "request-1",
            "hello",
            "token",
            {"client": "CDISC Rules Checker"},
        )
        frame = encode_message(message)
        decoder = FrameDecoder()
        self.assertEqual(decoder.feed(frame[:3]), ())
        self.assertEqual(decoder.feed(frame[3:] + frame), (message, message))

    def test_manifest_requires_enabled_validation_and_both_hashes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            executable = root / "CdiscRulesChecker.exe"
            executable.write_bytes(b"sidecar")
            rules = root / "rules"
            rules.mkdir()
            (rules / "rules.json").write_text("{}\n", encoding="utf-8")
            rules_sha256 = self._tree_digest(rules)
            manifest_path = root / "cdisc-rules-checker-manifest.json"
            value = {
                "protocol_version": PROTOCOL_VERSION,
                "validation_available": True,
                "executable": executable.name,
                "executable_sha256": hashlib.sha256(b"sidecar").hexdigest(),
                "arguments": ["--core-root", "_internal/core"],
                "rules_revision": "approved-r1",
                "rules_path": "rules",
                "rules_sha256": rules_sha256,
            }
            manifest_path.write_text(json.dumps(value), encoding="utf-8")

            manifest = CdiscSidecarManifest.read(manifest_path)

            self.assertEqual(manifest.executable, executable.resolve())
            self.assertEqual(manifest.rules_revision, "approved-r1")
            self.assertEqual(manifest.rules_path, rules.resolve())
            (rules / "rules.json").write_text('{"changed": true}\n', encoding="utf-8")
            with self.assertRaisesRegex(ManifestError, "rules failed"):
                CdiscSidecarManifest.read(manifest_path)
            self.assertIsNone(discover_sidecar_manifest(root))
            (rules / "rules.json").write_text("{}\n", encoding="utf-8")
            value["validation_available"] = False
            manifest_path.write_text(json.dumps(value), encoding="utf-8")
            with self.assertRaisesRegex(ManifestError, "not enabled"):
                CdiscSidecarManifest.read(manifest_path)
            self.assertIsNone(discover_sidecar_manifest(root))

    def test_managed_manifest_rejects_modified_requirements(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            executable = root / "CdiscRulesChecker.exe"
            executable.write_bytes(b"sidecar")
            rules = root / "rules"
            rules.mkdir()
            (rules / "rules.json").write_text("{}\n", encoding="utf-8")
            requirements = root / "requirements.txt"
            requirements.write_text("pgserver==0.1.4\n", encoding="utf-8")
            value = {
                "protocol_version": PROTOCOL_VERSION,
                "validation_available": True,
                "executable": executable.name,
                "executable_sha256": hashlib.sha256(b"sidecar").hexdigest(),
                "arguments": [],
                "rules_revision": "approved-r1",
                "rules_path": "rules",
                "rules_sha256": self._tree_digest(rules),
                "runtime_mode": "managed-pip",
                "runtime_requirements_path": requirements.name,
                "runtime_requirements_sha256": hashlib.sha256(
                    requirements.read_bytes()
                ).hexdigest(),
            }
            manifest_path = root / "cdisc-rules-checker-manifest.json"
            manifest_path.write_text(json.dumps(value), encoding="utf-8")
            CdiscSidecarManifest.read(manifest_path)

            requirements.write_text("pgserver==9.9.9\n", encoding="utf-8")
            with self.assertRaisesRegex(ManifestError, "requirements failed"):
                CdiscSidecarManifest.read(manifest_path)

    def test_launch_passes_only_current_source_and_authenticated_ipc(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = self._source(root)
            manifest = self._manifest(root)
            host = CdiscHostController(manifest, lambda: source, lambda _payload: {})
            fake_process = FakeProcess()
            host.process = fake_process
            host.server = FakeServer()
            failures: list[str] = []
            host.launch_failed.connect(failures.append)
            try:
                host.launch()

                self.assertEqual(
                    fake_process.program,
                    str(manifest.executable),
                    failures,
                )
                self.assertIn(
                    str(source.source_path.resolve()),
                    fake_process.arguments,
                )
                self.assertEqual(
                    fake_process.arguments[
                        fake_process.arguments.index("--domain") + 1
                    ],
                    "DM",
                )
                self.assertIn("--session-token", fake_process.arguments)
                self.assertNotIn(
                    str(source.database_path.resolve()),
                    fake_process.arguments,
                )
                self.assertEqual(
                    fake_process.working_directory,
                    str(manifest.path.parent),
                )
            finally:
                host.shutdown()

    def test_launch_rechecks_manifest_integrity_after_startup(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = self._source(root)
            manifest = self._manifest(root)
            host = CdiscHostController(manifest, lambda: source, lambda _payload: {})
            host.process = FakeProcess()
            host.server = FakeServer()
            failures: list[str] = []
            host.launch_failed.connect(failures.append)
            (manifest.rules_path / "rules.json").write_text(
                '{"changed": true}\n', encoding="utf-8"
            )

            host.launch()

            self.assertTrue(failures)
            self.assertIn("rules failed", failures[0])
            self.assertEqual(host.process.program, "")

    def test_record_location_requires_unchanged_source_hash(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = self._source(root)
            located: list[dict[str, object]] = []
            sent: list[tuple[str, dict[str, object], str | None]] = []
            host = CdiscHostController(
                self._manifest(root),
                lambda: source,
                lambda payload: located.append(payload) or {"located": True},
            )
            host._launched_source = source.source_path
            host._launched_domain = "DM"
            host._send = lambda kind, payload, request_id=None: sent.append(
                (kind, payload, request_id)
            )
            digest = hashlib.sha256(source.source_path.read_bytes()).hexdigest()
            message = ProtocolMessage(
                PROTOCOL_VERSION,
                "locate-1",
                "locate_record",
                "token",
                {
                    "domain": "DM",
                    "row": 1,
                    "source_sha256": digest,
                    "variable": "USUBJID",
                },
            )

            host._locate_requested(message)
            self._spin_until(lambda: bool(sent))

            self.assertEqual(sent[0][0], "location_result")
            self.assertEqual(
                located[0]["verified_source_path"], str(source.source_path)
            )

            source.source_path.write_bytes(b"changed")
            sent.clear()
            host._locate_requested(message)
            self._spin_until(lambda: bool(sent))
            self.assertEqual(sent[0][0], "error")
            self.assertIn("changed after validation", sent[0][1]["message"])

    def test_cdisc_integration_does_not_import_p21(self) -> None:
        root = (
            Path(__file__).parents[1]
            / "clinical_data_viewer"
            / "integrations"
            / "cdisc"
        )
        for path in root.glob("*.py"):
            with self.subTest(path=path.name):
                self.assertNotIn("integrations.p21", path.read_text(encoding="utf-8"))

    @unittest.skipUnless(
        os.environ.get("CDISC_LOCAL_IPC_TEST") == "1",
        "Set CDISC_LOCAL_IPC_TEST=1 where local sockets are permitted.",
    )
    def test_real_local_socket_handshake_and_location_round_trip(self) -> None:
        sidecar_source = (
            Path(__file__).parents[1] / "sidecars" / "cdisc-rules-checker" / "src"
        )
        sys.path.insert(0, str(sidecar_source))
        try:
            from cdisc_rules_checker.integration import CdiscIpcClient

            with tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                source = self._source(root)
                located: list[dict[str, object]] = []
                host = CdiscHostController(
                    self._manifest(root),
                    lambda: source,
                    lambda payload: (
                        located.append(payload) or {"message": "Located by test host."}
                    ),
                )
                host.process = FakeProcess()
                host.launch()
                self.assertTrue(host.server.isListening(), host.server.errorString())
                client = CdiscIpcClient(host.server_name, host.session_token)
                messages: list[str] = []
                failures: list[str] = []
                client.location_succeeded.connect(messages.append)
                client.location_failed.connect(failures.append)
                try:
                    client.connect_to_viewer()
                    self._spin_until(
                        lambda: host._authenticated and client._authenticated
                    )
                    client.locate_record(
                        "DM",
                        1,
                        hashlib.sha256(source.source_path.read_bytes()).hexdigest(),
                        "USUBJID",
                    )
                    self._spin_until(lambda: bool(messages) or bool(failures))
                    self.assertFalse(failures)
                    self.assertEqual(messages, ["Located by test host."])
                    self.assertEqual(located[0]["row"], 1)
                finally:
                    client.socket.abort()
                    host.shutdown()
        finally:
            sys.path.remove(str(sidecar_source))

    def test_main_window_registers_action_only_with_valid_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manager = TempManager(root / "temp")
            history = FilterHistory(root / "history.sqlite")
            without_sidecar = MainWindow(TestSettings(), manager, history)
            try:
                self.assertIsNone(without_sidecar.cdisc_rules_checker_action)
            finally:
                without_sidecar.close()
                self.application.processEvents()

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manager = TempManager(root / "temp")
            history = FilterHistory(root / "history.sqlite")
            with_sidecar = MainWindow(
                TestSettings(),
                manager,
                history,
                cdisc_manifest=self._manifest(root),
            )
            try:
                self.assertIsNotNone(with_sidecar.cdisc_rules_checker_action)
                self.assertIsNotNone(with_sidecar._cdisc_host)
                self.assertIsNone(with_sidecar.p21_issue_explorer_action)
            finally:
                with_sidecar.close()
                self.application.processEvents()

    def test_main_window_location_uses_verified_source_row(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manager = TempManager(root / "temp")
            window = MainWindow(
                TestSettings(),
                manager,
                FilterHistory(root / "history.sqlite"),
                cdisc_manifest=self._manifest(root),
            )
            source = self._source(root)
            tab = window._make_dataset_tab(source)
            window.tabs.addTab(tab, "DM")
            try:
                with patch.object(window, "_locate_source_observation") as locate:
                    result = window._handle_cdisc_locate_request(
                        {
                            "domain": "DM",
                            "row": 1,
                            "variable": "USUBJID",
                            "verified_source_path": str(source.source_path.resolve()),
                        }
                    )
                locate.assert_called_once_with(
                    tab,
                    1,
                    "USUBJID",
                    allow_clear_prompt=True,
                )
                self.assertTrue(result["located"])
            finally:
                window.close()
                self.application.processEvents()

    def _manifest(self, root: Path) -> CdiscSidecarManifest:
        executable = root / "CdiscRulesChecker.exe"
        executable.write_bytes(b"sidecar")
        rules = root / "rules"
        rules.mkdir(exist_ok=True)
        rules_file = rules / "rules.json"
        rules_file.write_text("{}\n", encoding="utf-8")
        return CdiscSidecarManifest(
            root / "cdisc-rules-checker-manifest.json",
            executable,
            ("--core-root", "_internal/core"),
            PROTOCOL_VERSION,
            hashlib.sha256(b"sidecar").hexdigest(),
            "approved-r1",
            rules,
            self._tree_digest(rules),
        )

    @staticmethod
    def _tree_digest(root: Path) -> str:
        digest = hashlib.sha256()
        for path in sorted(item for item in root.rglob("*") if item.is_file()):
            relative = path.relative_to(root).as_posix().encode("utf-8")
            digest.update(len(relative).to_bytes(8, "big"))
            digest.update(relative)
            digest.update(hashlib.sha256(path.read_bytes()).digest())
        return digest.hexdigest()

    def _source(self, root: Path) -> DatasetHandle:
        source = root / "dm.xpt"
        source.write_bytes(b"source fixture")
        database = root / "dataset.sqlite"
        database.touch()
        return DatasetHandle(
            source,
            source,
            database,
            DatasetMetadata(
                "DM",
                1,
                (VariableMetadata("USUBJID"),),
            ),
            cached_row_count=1,
            cache_complete=True,
        )

    def _spin_until(self, predicate, timeout: float = 3.0) -> None:
        deadline = time.monotonic() + timeout
        while not predicate() and time.monotonic() < deadline:
            self.application.processEvents()
            time.sleep(0.001)
        self.assertTrue(predicate())


if __name__ == "__main__":
    unittest.main()
