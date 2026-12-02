from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

from PySide6.QtCore import QObject, Signal, Slot
from PySide6.QtNetwork import QLocalSocket

from .protocol import (
    PROTOCOL_VERSION,
    FrameDecoder,
    ProtocolError,
    ProtocolMessage,
    encode_message,
)


class CdiscIpcClient(QObject):
    connected_to_viewer = Signal()
    disconnected_from_viewer = Signal(str)
    shutdown_requested = Signal()
    location_succeeded = Signal(str)
    location_failed = Signal(str)

    def __init__(
        self,
        server_name: str,
        session_token: str,
        protocol_version: int = PROTOCOL_VERSION,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.server_name = server_name
        self.session_token = session_token
        self.protocol_version = protocol_version
        self.socket = QLocalSocket(self)
        self.decoder = FrameDecoder()
        self._authenticated = False
        self._pending_locations: set[str] = set()
        self.socket.connected.connect(self._send_hello)
        self.socket.readyRead.connect(self._read_messages)
        self.socket.disconnected.connect(
            lambda: self.disconnected_from_viewer.emit("Viewer connection closed.")
        )
        self.socket.errorOccurred.connect(
            lambda _error: self.disconnected_from_viewer.emit(self.socket.errorString())
        )

    def connect_to_viewer(self) -> None:
        self.socket.connectToServer(self.server_name)

    @Slot(str, str, int, str, str, str)
    def locate_record(
        self,
        dataset: str,
        source_path: str,
        row: int,
        source_sha256: str,
        define_xml: str,
        variable: str,
    ) -> None:
        if not self._authenticated:
            self.location_failed.emit("Viewer connection is not ready.")
            return
        resolved_source = Path(source_path).expanduser().resolve()
        request_id = uuid.uuid4().hex
        self._pending_locations.add(request_id)
        self._send(
            "locate_record",
            {
                "dataset": dataset,
                "source_directory": str(resolved_source.parent),
                "source_path": str(resolved_source),
                "row": row,
                "source_sha256": source_sha256,
                "define_xml": define_xml,
                "variable": variable,
            },
            request_id=request_id,
        )

    def _send_hello(self) -> None:
        self._send("hello", {"client": "CDISC Rules Checker"})

    def _read_messages(self) -> None:
        try:
            for message in self.decoder.feed(bytes(self.socket.readAll())):
                self._handle_message(message)
        except ProtocolError as error:
            self.location_failed.emit(str(error))
            self.socket.abort()

    def _handle_message(self, message: ProtocolMessage) -> None:
        if (
            message.protocol_version != self.protocol_version
            or message.session_token != self.session_token
        ):
            self.socket.abort()
            return
        if message.message_type == "hello_ack":
            self._authenticated = True
            self.connected_to_viewer.emit()
            return
        if message.message_type == "shutdown":
            self._send("shutdown_ack", {}, request_id=message.request_id)
            self.shutdown_requested.emit()
            return
        if message.request_id not in self._pending_locations:
            return
        self._pending_locations.discard(message.request_id)
        if message.message_type == "location_result":
            self.location_succeeded.emit(
                str(message.payload.get("message", "Source record located."))
            )
        elif message.message_type == "error":
            self.location_failed.emit(
                str(message.payload.get("message", "Record location failed."))
            )

    def _send(
        self,
        message_type: str,
        payload: dict[str, Any],
        *,
        request_id: str | None = None,
    ) -> None:
        message = ProtocolMessage(
            self.protocol_version,
            request_id or uuid.uuid4().hex,
            message_type,
            self.session_token,
            payload,
        )
        self.socket.write(encode_message(message))
        self.socket.flush()
