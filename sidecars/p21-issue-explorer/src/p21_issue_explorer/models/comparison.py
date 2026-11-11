from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from .issue import P21Issue


class IssueChangeStatus(StrEnum):
    NEW = "NEW"
    EXISTING = "EXISTING"
    REMOVED = "REMOVED"


@dataclass(frozen=True, slots=True)
class IssueIdentityKey:
    dataset: str
    rule_id: str
    variables: tuple[str, ...]
    values: str


@dataclass(frozen=True, slots=True)
class IssueComparisonEntry:
    comparison_id: str
    identity_key: IssueIdentityKey
    change_status: IssueChangeStatus
    latest_issue: P21Issue | None
    previous_issue: P21Issue | None

    @property
    def effective_issue(self) -> P21Issue:
        issue = self.latest_issue or self.previous_issue
        if issue is None:  # pragma: no cover - constructor contract guard
            raise ValueError("A comparison entry requires at least one issue.")
        return issue

    @property
    def issue_source(self) -> str:
        return (
            "Previous Report"
            if self.change_status is IssueChangeStatus.REMOVED
            else "Latest Report"
        )


@dataclass(frozen=True, slots=True)
class P21ReportComparison:
    latest_report_fingerprint: str
    previous_report_fingerprint: str
    fingerprint: str
    entries: tuple[IssueComparisonEntry, ...]
    domains: tuple[str, ...]

    @property
    def new_count(self) -> int:
        return self._count(IssueChangeStatus.NEW)

    @property
    def existing_count(self) -> int:
        return self._count(IssueChangeStatus.EXISTING)

    @property
    def removed_count(self) -> int:
        return self._count(IssueChangeStatus.REMOVED)

    def entries_for_scope(
        self, *, only_new: bool = False
    ) -> tuple[IssueComparisonEntry, ...]:
        if not only_new:
            return self.entries
        return tuple(
            entry
            for entry in self.entries
            if entry.change_status is IssueChangeStatus.NEW
        )

    def entry_for_issue_id(self, issue_id: str) -> IssueComparisonEntry | None:
        return next(
            (
                entry
                for entry in self.entries
                if entry.effective_issue.issue_id == issue_id
            ),
            None,
        )

    def _count(self, status: IssueChangeStatus) -> int:
        return sum(entry.change_status is status for entry in self.entries)
