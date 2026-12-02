from __future__ import annotations

import time
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from ..models import (
    RuleOutcome,
    RuleStatus,
    RunStatus,
    StagedValidationJob,
    ValidationIssue,
    ValidationResult,
)
from .base import CancellationToken, EngineAdapter, ProgressCallback


class FakeEngineAdapter(EngineAdapter):
    """Deterministic P1 fake; it never claims to execute CDISC rules."""

    def __init__(self, *, step_delay: float = 0.01) -> None:
        self.step_delay = max(0.0, step_delay)

    def probe(self) -> dict[str, object]:
        return {
            "engine_id": "development-fake-engine",
            "validation_available": False,
            "purpose": "P1 UI and lifecycle testing only",
        }

    def validate(
        self,
        job: StagedValidationJob,
        cancellation: CancellationToken,
        progress: ProgressCallback,
    ) -> ValidationResult:
        request = job.request
        started_at = datetime.now(UTC)
        steps = (
            (10, "Validating development request"),
            (35, "Simulating SDTM study check"),
            (65, "Simulating rule execution"),
            (90, "Building fake result"),
        )
        for percent, message in steps:
            cancellation.raise_if_cancelled()
            progress(percent, message)
            if self.step_delay:
                time.sleep(self.step_delay)
        cancellation.raise_if_cancelled()
        dataset = Path(request.source_path).stem.upper()
        outcomes = (
            RuleOutcome(
                core_id="FAKE-SUCCESS",
                status=RuleStatus.SUCCESS,
                message="Development fake success outcome.",
            ),
            RuleOutcome(
                core_id="FAKE-ISSUE",
                status=RuleStatus.ISSUE_REPORTED,
                message="Development fake issue for UI testing only.",
                issues=(
                    ValidationIssue(
                        dataset=dataset,
                        row=1,
                        usubjid="FAKE-SUBJECT",
                        variables=("FAKEVAR",),
                        values=("FAKE",),
                    ),
                ),
            ),
            RuleOutcome(
                core_id="FAKE-SKIPPED",
                status=RuleStatus.SKIPPED,
                message="Development fake skipped outcome.",
                skip_reason="Fake dependency is intentionally unavailable.",
            ),
        )
        progress(100, "Development fake validation complete")
        return ValidationResult(
            run_id=uuid4().hex,
            request=request,
            status=RunStatus.COMPLETED,
            outcomes=outcomes,
            started_at=started_at,
            finished_at=datetime.now(UTC),
            source_sha256=job.source_sha256,
            run_dir=job.run_dir,
        )
