from __future__ import annotations

import hashlib
import secrets
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, QProcess, QThreadPool, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket

from ...domain import DatasetHandle
from ...workers import Worker
from .manifest import CdiscSidecarManifest, ManifestError
from .protocol import (
    PROTOCOL_VERSION,
    FrameDecoder,
    ProtocolError,
    ProtocolMessage,
    encode_message,
)

SUPPORTED_DATASET_SUFFIXES = frozenset({".xpt", ".sas7bdat"})
HASH_CHUNK_SIZE = 4 * 1024 * 1024


class CdiscHostController(QObject):
    """Own only the optional CDISC process and its narrow Viewer contract."""

    status_changed = Signal(str)
    launch_failed = Signal(str)

    def __init__(
        self,
        manifest: CdiscSidecarManifest,
        dataset_provider: Callable[[], DatasetHandle | None],
        locate_handler: Callable[[dict[str, Any]], dict[str, Any]],
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.manifest = manifest
        self.dataset_provider = dataset_provider
        self.locate_handler = locate_handler
        self.server = QLocalServer(self)
        self.process = QProcess(self)
        self.pool = QThreadPool.globalInstance()
        self.socket: QLocalSocket | None = None
        self.decoder = FrameDecoder()
        self.server_name = ""
        self.session_token = ""
        self._authenticated = False
        self._shutting_down = False
        self._process_error_reported = False
        self._launched_source: Path | None = None
        self._launched_domain = ""
        self._workers: set[Worker] = set()
        self.server.newConnection.connect(self._accept_connection)
        self.process.started.connect(
            lambda: self.status_changed.emit("CDISC Rules Checker started.")
        )
        self.process.errorOccurred.connect(self._process_error)
        self.process.finished.connect(self._process_finished)

    @property
    def running(self) -> bool:
        return self.process.state() != QProcess.ProcessState.NotRunning

    def launch(self) -> None:
        if self.running:
            self.status_changed.emit("CDISC Rules Checker is already running.")
            return
        try:
            self.manifest.verify_integrity()
        except ManifestError as error:
            self.launch_failed.emit(str(error))
            return
        self._shutting_down = False
        self._process_error_reported = False
        self._reset_transport()
        # Keep the Unix test/development socket name short because Qt prepends
        # the platform temporary directory before creating the local socket.
        self.server_name = f"cd-{uuid.uuid4().hex[:16]}"
        self.session_token = secrets.token_hex(32)
        if not self.server.listen(self.server_name):
            self.launch_failed.emit(self.server.errorString())
            self._reset_transport()
            return
        self._launched_source = None
        self._launched_domain = ""
        arguments = [
            *self.manifest.arguments,
            "--rules-revision",
            self.manifest.rules_revision,
            "--rules-sha256",
            self.manifest.rules_sha256,
            "--server-name",
            self.server_name,
            "--session-token",
            self.session_token,
            "--protocol-version",
            str(PROTOCOL_VERSION),
        ]
        self.process.setWorkingDirectory(str(self.manifest.path.parent))
        self.process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.process.start(str(self.manifest.executable), arguments)

    def shutdown(self) -> None:
        self._shutting_down = True
        for worker in tuple(self._workers):
            worker.cancel()
        if self.socket is not None and self._authenticated:
            socket = self.socket
            self._send("shutdown", {})
            socket.flush()
        if self.running:
            self.process.terminate()
            if not self.process.waitForFinished(1_500):
                self.process.kill()
                self.process.waitForFinished(1_000)
        self._reset_transport()

    def _accept_connection(self) -> None:
        pending = self.server.nextPendingConnection()
        if pending is None:
            return
        if self.socket is not None:
            pending.abort()
            pending.deleteLater()
            return
        self.socket = pending
        self.socket.readyRead.connect(self._read_messages)
        self.socket.disconnected.connect(self._socket_disconnected)

    def _read_messages(self) -> None:
        if self.socket is None:
            return
        try:
            for message in self.decoder.feed(bytes(self.socket.readAll())):
                self._handle_message(message)
        except ProtocolError:
            self.socket.abort()

    def _handle_message(self, message: ProtocolMessage) -> None:
        if message.protocol_version != PROTOCOL_VERSION or not secrets.compare_digest(
            message.session_token, self.session_token
        ):
            if self.socket is not None:
                self.socket.abort()
            return
        if not self._authenticated:
            if message.message_type != "hello":
                if self.socket is not None:
                    self.socket.abort()
                return
            self._authenticated = True
            self._send("hello_ack", {"host": "SASDataViewer"}, message.request_id)
            return
        if message.message_type == "locate_record":
            try:
                self._locate_requested(message)
            except Exception as error:  # noqa: BLE001 - IPC boundary
                self._send_error(message.request_id, str(error))
        elif message.message_type in {"shutdown_ack", "error"}:
            return
        else:
            self._send_error(message.request_id, "Unsupported message type.")

    def _locate_requested(self, message: ProtocolMessage) -> None:
        payload = message.payload
        dataset = payload.get("dataset")
        source_directory = payload.get("source_directory")
        source_path = payload.get("source_path")
        row = payload.get("row")
        source_sha256 = payload.get("source_sha256")
        define_xml = payload.get("define_xml")
        if not isinstance(dataset, str) or not dataset.strip():
            raise ValueError("The locate request dataset is missing.")
        if not isinstance(source_directory, str) or not source_directory.strip():
            raise ValueError("The locate request source directory is missing.")
        if not isinstance(source_path, str) or not source_path.strip():
            raise ValueError("The locate request source file is missing.")
        if not isinstance(row, int) or row < 1:
            raise ValueError("The locate request row must be a positive integer.")
        if not isinstance(source_sha256, str) or len(source_sha256) != 64:
            raise ValueError("The locate request source SHA-256 is invalid.")
        if define_xml is not None and not isinstance(define_xml, str):
            raise ValueError("The locate request Define-XML path is invalid.")
        directory = Path(source_directory).expanduser().resolve()
        source = Path(source_path).expanduser().resolve()
        if not directory.is_dir():
            raise ValueError("The validated SDTM source directory is unavailable.")
        if (
            source.parent != directory
            or not source.is_file()
            or source.suffix.casefold() not in SUPPORTED_DATASET_SUFFIXES
        ):
            raise ValueError("The validated source dataset is unavailable.")
        if define_xml:
            define = Path(define_xml).expanduser().resolve()
            if not define.is_file():
                raise ValueError("The validated Define-XML is unavailable.")
        else:
            define = None
        worker = Worker(lambda owner: _sha256_study_directory(directory, define, owner))
        self._workers.add(worker)

        def completed(current_sha256: str) -> None:
            if not secrets.compare_digest(current_sha256, source_sha256.casefold()):
                self._send_error(
                    message.request_id,
                    "The SDTM source changed after validation; record location was blocked.",
                )
                return
            try:
                result = self.locate_handler(
                    {
                        **payload,
                        "verified_source_path": str(source),
                        "verified_source_directory": str(directory),
                    }
                )
            except Exception as error:  # noqa: BLE001 - IPC boundary
                self._send_error(message.request_id, str(error))
                return
            self._send("location_result", result, message.request_id)

        worker.signals.result.connect(completed)
        worker.signals.error.connect(
            lambda error, _details: self._send_error(
                message.request_id, f"Source verification failed: {error}"
            )
        )
        worker.signals.finished.connect(lambda: self._workers.discard(worker))
        self.pool.start(worker)

    def _send(
        self,
        message_type: str,
        payload: dict[str, Any],
        request_id: str | None = None,
    ) -> None:
        if self.socket is None:
            return
        message = ProtocolMessage(
            PROTOCOL_VERSION,
            request_id or uuid.uuid4().hex,
            message_type,
            self.session_token,
            payload,
        )
        self.socket.write(encode_message(message))
        self.socket.flush()

    def _send_error(self, request_id: str, message: str) -> None:
        self._send("error", {"message": message}, request_id)

    def _socket_disconnected(self) -> None:
        if self.socket is not None:
            self.socket.deleteLater()
        self.socket = None
        self._authenticated = False

    def _process_error(self, error: QProcess.ProcessError) -> None:
        if error == QProcess.ProcessError.FailedToStart:
            self._process_error_reported = True
            self.launch_failed.emit(
                f"{self.process.errorString()} "
                f"(working directory: {self.manifest.path.parent})"
            )

    def _process_finished(
        self,
        exit_code: int = 0,
        exit_status: QProcess.ExitStatus = QProcess.ExitStatus.NormalExit,
    ) -> None:
        if (
            not self._shutting_down
            and exit_status == QProcess.ExitStatus.CrashExit
            and not self._process_error_reported
        ):
            self._process_error_reported = True
            output = (
                bytes(self.process.readAllStandardOutput())
                .decode("utf-8", errors="replace")
                .strip()
            )
            detail = f" Output: {output[-1000:]}" if output else ""
            self.launch_failed.emit(
                f"CDISC side-car crashed with exit code {exit_code}.{detail}"
            )
        self._reset_transport()
        if not self._shutting_down:
            self.status_changed.emit(
                "CDISC Rules Checker stopped. Use Tools to start it again."
            )

    def _reset_transport(self) -> None:
        if self.socket is not None:
            self.socket.abort()
            self.socket.deleteLater()
        self.socket = None
        self._authenticated = False
        self.decoder = FrameDecoder()
        if self.server.isListening():
            self.server.close()
        self.server_name = ""
        self.session_token = ""
        self._launched_source = None
        self._launched_domain = ""


def _sha256_study_directory(
    directory: Path,
    define_xml: Path | None,
    worker: Worker,
) -> str:
    digest = hashlib.sha256()
    paths = [
        path
        for path in directory.iterdir()
        if path.is_file()
        and not path.name.startswith("._")
        and path.suffix.casefold() in SUPPORTED_DATASET_SUFFIXES
    ]
    framed_paths = [(path.name, path) for path in paths]
    if define_xml is not None:
        framed_paths.append(("__define__.xml", define_xml))
    for name, path in sorted(framed_paths, key=lambda item: item[0].casefold()):
        encoded_name = name.encode("utf-8")
        digest.update(len(encoded_name).to_bytes(8, "big"))
        digest.update(encoded_name)
        with path.open("rb") as stream:
            while chunk := stream.read(HASH_CHUNK_SIZE):
                worker.report_data(None)
                digest.update(chunk)
    return digest.hexdigest()
