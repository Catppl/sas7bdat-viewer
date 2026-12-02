from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable
from threading import Event

from ..models import StagedValidationJob, ValidationResult

ProgressCallback = Callable[[int, str], None]


class ValidationCancelled(RuntimeError):
    """Raised when a validation worker receives a cancellation request."""


class CancellationToken:
    def __init__(self) -> None:
        self._event = Event()

    def cancel(self) -> None:
        self._event.set()

    def raise_if_cancelled(self) -> None:
        if self._event.is_set():
            raise ValidationCancelled("Validation was cancelled.")


class EngineAdapter(ABC):
    def supports(self, standard: str, version: str, file_format: str) -> bool:
        return (
            standard.casefold() == "sdtmig"
            and version in {"3.2", "3.3", "3.4"}
            and file_format.casefold() in {"study", "xpt", "sas7bdat"}
        )

    @abstractmethod
    def probe(self) -> dict[str, object]:
        raise NotImplementedError

    @abstractmethod
    def validate(
        self,
        job: StagedValidationJob,
        cancellation: CancellationToken,
        progress: ProgressCallback,
    ) -> ValidationResult:
        raise NotImplementedError
