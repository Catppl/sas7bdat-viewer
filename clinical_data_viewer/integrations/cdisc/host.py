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
        self._launched_source: Path | None = None
        self._launched_domain = ""
        self._workers: set[Worker] = set()
        self.server.newConnection.connect(self._accept_connection)
        self.process.started.connect(
            lambda: self.status_changed.emit("CDISC Rules Checker started.")
        )
        self.process.errorOccurred.connect(
            lambda _error: self.launch_failed.emit(self.process.errorString())
        )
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
        dataset = self.dataset_provider()
        if dataset is None or dataset.kind != "sas" or not dataset.cache_complete:
            self.launch_failed.emit(
                "Open one fully loaded XPT or SAS7BDAT dataset before starting "
                "CDISC Rules Checker."
            )
            return
        source = dataset.source_path.resolve()
        if not source.is_file() or source.suffix.casefold() not in {
            ".xpt",
            ".sas7bdat",
        }:
            self.launch_failed.emit("The current dataset has no valid source file.")
            return
        domain = dataset.metadata.name.strip().upper()
        self._shutting_down = False
        self._reset_transport()
        # Keep the Unix test/development socket name short because Qt prepends
        # the platform temporary directory before creating the local socket.
        self.server_name = f"cd-{uuid.uuid4().hex[:16]}"
        self.session_token = secrets.token_hex(32)
        if not self.server.listen(self.server_name):
            self.launch_failed.emit(self.server.errorString())
            self._reset_transport()
            return
        self._launched_source = source
        self._launched_domain = domain
        arguments = [
            *self.manifest.arguments,
            "--source",
            str(source),
            "--domain",
            domain,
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
        domain = payload.get("domain")
        row = payload.get("row")
        source_sha256 = payload.get("source_sha256")
        if (
            not isinstance(domain, str)
            or domain.strip().upper() != self._launched_domain
        ):
            raise ValueError("The locate request domain does not match this run.")
        if not isinstance(row, int) or row < 1:
            raise ValueError("The locate request row must be a positive integer.")
        if not isinstance(source_sha256, str) or len(source_sha256) != 64:
            raise ValueError("The locate request source SHA-256 is invalid.")
        if self._launched_source is None or not self._launched_source.is_file():
            raise ValueError("The source dataset is no longer available.")
        source = self._launched_source
        worker = Worker(lambda owner: _sha256_file(source, owner))
        self._workers.add(worker)

        def completed(current_sha256: str) -> None:
            if not secrets.compare_digest(current_sha256, source_sha256.casefold()):
                self._send_error(
                    message.request_id,
                    "The source dataset changed after validation; record location was blocked.",
                )
                return
            try:
                result = self.locate_handler(
                    {**payload, "verified_source_path": str(source)}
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

    def _process_finished(self) -> None:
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


def _sha256_file(path: Path, worker: Worker) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(4 * 1024 * 1024):
            if worker.cancelled:
                raise RuntimeError("Source verification was cancelled.")
            digest.update(block)
    return digest.hexdigest()
