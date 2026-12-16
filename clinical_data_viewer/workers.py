from __future__ import annotations

import threading
import traceback
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, QRunnable, Signal, Slot

from .prx_compat import (
    DEFAULT_QUERY_TIMEOUT_SECONDS,
    RegexQueryContext,
    bind_regex_query_context,
    regex_error_boundary,
)


class WorkerSignals(QObject):
    result = Signal(object)
    error = Signal(str, str)
    progress = Signal(str)
    progress_data = Signal(object)
    finished = Signal()


class WorkerCancelled(RuntimeError):
    pass


class Worker(QRunnable):
    """Run a callable on QThreadPool; the callable receives this worker."""

    def __init__(self, function: Callable[[Worker], Any]) -> None:
        super().__init__()
        self.function = function
        self.signals = WorkerSignals()
        self._cancelled = threading.Event()
        self.setAutoDelete(True)

    def cancel(self) -> None:
        self._cancelled.set()

    @property
    def cancelled(self) -> bool:
        return self._cancelled.is_set()

    def report(self, message: str) -> None:
        if self.cancelled:
            raise WorkerCancelled()
        self.signals.progress.emit(message)

    def report_data(self, value: object) -> None:
        if self.cancelled:
            raise WorkerCancelled()
        self.signals.progress_data.emit(value)

    @Slot()
    def run(self) -> None:
        regex_context = RegexQueryContext.with_timeout(
            DEFAULT_QUERY_TIMEOUT_SECONDS,
            cancellation=lambda: self.cancelled,
        )
        try:
            with (
                bind_regex_query_context(regex_context),
                regex_error_boundary(regex_context),
            ):
                result = self.function(self)
            if not self.cancelled:
                self.signals.result.emit(result)
        except Exception as error:  # noqa: BLE001 - worker boundary reports arbitrary task failures
            if not self.cancelled:
                self.signals.error.emit(
                    str(error) or type(error).__name__, traceback.format_exc()
                )
        finally:
            self.signals.finished.emit()
