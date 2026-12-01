from __future__ import annotations

import json
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ..models import (
    RuleOutcome,
    RuleStatus,
    RunStatus,
    StagedValidationJob,
    ValidationIssue,
    ValidationResult,
)


class CoreJsonResultParser:
    def parse(
        self,
        report_path: Path,
        job: StagedValidationJob,
        *,
        native_report_paths: tuple[Path, ...] = (),
        rules_source: str = "core-contributor bundled cache",
        rules_revision: str = "unverified-development-cache",
        rules_sha256: str = "",
    ) -> ValidationResult:
        payload = json.loads(report_path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise TypeError("CORE JSON report must contain an object.")
        rules = payload.get("Rules_Report")
        details = payload.get("Issue_Details")
        conformance = payload.get("Conformance_Details")
        if not isinstance(rules, list):
            raise TypeError("CORE JSON report is missing Rules_Report.")
        if not isinstance(details, list):
            raise TypeError("CORE JSON report is missing Issue_Details.")
        if not isinstance(conformance, dict):
            raise TypeError("CORE JSON report is missing Conformance_Details.")

        issues_by_rule: dict[str, list[ValidationIssue]] = defaultdict(list)
        for detail in details:
            if not isinstance(detail, dict):
                continue
            core_id = str(detail.get("core_id", "")).strip()
            if not core_id:
                continue
            issues_by_rule[core_id].append(self._issue(detail))

        outcomes = tuple(
            self._outcome(rule, issues_by_rule)
            for rule in rules
            if isinstance(rule, dict)
        )
        engine_version = str(conformance.get("CORE_Engine_Version", "")).strip()
        return ValidationResult(
            run_id=job.run_id,
            request=job.request,
            status=RunStatus.COMPLETED,
            outcomes=outcomes,
            started_at=self._report_time(conformance),
            finished_at=datetime.now(UTC),
            engine_id="verisian-core-sql",
            engine_version=engine_version or "unknown",
            rules_source=rules_source,
            rules_revision=rules_revision,
            rules_sha256=rules_sha256,
            source_sha256=job.source_sha256,
            run_dir=job.run_dir,
            native_report_paths=native_report_paths,
        )

    def _outcome(
        self,
        rule: dict[str, Any],
        issues_by_rule: dict[str, list[ValidationIssue]],
    ) -> RuleOutcome:
        core_id = str(rule.get("core_id", "")).strip()
        raw_status = str(rule.get("status", "")).strip().upper()
        try:
            status = RuleStatus(raw_status)
        except ValueError:
            status = RuleStatus.EXECUTION_ERROR
        return RuleOutcome(
            core_id=core_id or "UNKNOWN",
            status=status,
            message=str(rule.get("message", "")).strip(),
            skip_reason=str(rule.get("skip_reason", "")).strip(),
            issues=tuple(issues_by_rule.get(core_id, ())),
        )

    def _issue(self, detail: dict[str, Any]) -> ValidationIssue:
        variables = detail.get("variables", [])
        values = detail.get("values", [])
        return ValidationIssue(
            dataset=str(detail.get("dataset", "")).strip(),
            row=self._positive_int(detail.get("row")),
            usubjid=str(detail.get("USUBJID", "")).strip(),
            variables=self._strings(variables),
            values=self._strings(values),
        )

    def _report_time(self, conformance: dict[str, Any]) -> datetime:
        raw = str(conformance.get("Report_Generation", "")).strip()
        if raw:
            try:
                parsed = datetime.fromisoformat(raw)
                return parsed.replace(tzinfo=parsed.tzinfo or UTC)
            except ValueError:
                pass
        return datetime.now(UTC)

    def _positive_int(self, value: object) -> int:
        try:
            parsed = int(value)
        except (TypeError, ValueError):
            return 0
        return max(0, parsed)

    def _strings(self, value: object) -> tuple[str, ...]:
        if isinstance(value, list):
            return tuple(str(item) for item in value)
        if value is None:
            return ()
        return (str(value),)
