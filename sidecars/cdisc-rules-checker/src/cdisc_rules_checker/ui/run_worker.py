from __future__ import annotations

from PySide6.QtCore import QObject, Signal, Slot

from ..engines import (
    CancellationToken,
    EngineAdapter,
    ValidationCancelled,
)
from ..models import ValidationFailure, ValidationRequest
from ..staging import DatasetStager


class ValidationWorker(QObject):
    progress_changed = Signal(int, str)
    completed = Signal(object)
    cancelled = Signal()
    failed = Signal(object)
    finished = Signal()

    def __init__(
        self,
        engine: EngineAdapter,
        stager: DatasetStager,
        request: ValidationRequest,
        cancellation: CancellationToken,
    ) -> None:
        super().__init__()
        self.engine = engine
        self.stager = stager
        self.request = request
        self.cancellation = cancellation

    @Slot()
    def run(self) -> None:
        job = None
        try:
            source_format = self.request.source_path.suffix.lstrip(".")
            if not self.engine.supports(
                "sdtmig",
                self.request.standard_version,
                source_format,
            ):
                raise ValueError(
                    "The selected Engine does not support this standard, "
                    "version, and file format combination."
                )
            self.progress_changed.emit(5, "Preparing isolated dataset copy")
            job = self.stager.prepare(self.request, self.cancellation)
            result = self.engine.validate(
                job,
                self.cancellation,
                self.progress_changed.emit,
            )
        except ValidationCancelled:
            if job is not None:
                self.stager.release(job)
            self.cancelled.emit()
        except Exception as error:  # noqa: BLE001 - worker boundary isolates engines
            if job is not None:
                self.failed.emit(ValidationFailure(str(error), job.run_dir))
            else:
                self.failed.emit(ValidationFailure(str(error)))
        else:
            self.completed.emit(result)
        finally:
            self.finished.emit()

    @Slot()
    def cancel(self) -> None:
        self.cancellation.cancel()
