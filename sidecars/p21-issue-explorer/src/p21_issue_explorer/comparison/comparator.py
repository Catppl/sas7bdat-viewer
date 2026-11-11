from __future__ import annotations

import hashlib
from collections import defaultdict, deque

from ..models import (
    IssueChangeStatus,
    IssueComparisonEntry,
    IssueIdentityKey,
    P21Issue,
    P21Report,
    P21ReportComparison,
)

_IDENTITY_VERSION = "p21-report-comparison-v1"


def issue_identity_key(issue: P21Issue) -> IssueIdentityKey:
    return IssueIdentityKey(
        dataset=_fold(issue.dataset),
        rule_id=_fold(issue.rule_id),
        variables=tuple(_fold(variable) for variable in issue.variables.split(",")),
        values=issue.values.replace("\xa0", " ").strip(),
    )


def compare_reports(
    latest: P21Report,
    previous: P21Report,
) -> P21ReportComparison:
    previous_by_key: dict[IssueIdentityKey, deque[P21Issue]] = defaultdict(deque)
    for issue in sorted(previous.issues, key=lambda item: item.sheet_row):
        previous_by_key[issue_identity_key(issue)].append(issue)

    entries: list[IssueComparisonEntry] = []
    consumed_previous: set[str] = set()
    for latest_issue in sorted(latest.issues, key=lambda item: item.sheet_row):
        key = issue_identity_key(latest_issue)
        candidates = previous_by_key[key]
        if candidates:
            previous_issue = candidates.popleft()
            consumed_previous.add(previous_issue.issue_id)
            status = IssueChangeStatus.EXISTING
        else:
            previous_issue = None
            status = IssueChangeStatus.NEW
        entries.append(
            _entry(
                len(entries),
                latest,
                previous,
                key,
                status,
                latest_issue,
                previous_issue,
            )
        )

    for previous_issue in sorted(previous.issues, key=lambda item: item.sheet_row):
        if previous_issue.issue_id in consumed_previous:
            continue
        entries.append(
            _entry(
                len(entries),
                latest,
                previous,
                issue_identity_key(previous_issue),
                IssueChangeStatus.REMOVED,
                None,
                previous_issue,
            )
        )

    domains = tuple(
        sorted(
            {
                entry.effective_issue.dataset
                for entry in entries
                if entry.effective_issue.dataset
            },
            key=str.casefold,
        )
    )
    fingerprint = hashlib.sha256(
        (f"{_IDENTITY_VERSION}\0{latest.fingerprint}\0{previous.fingerprint}").encode()
    ).hexdigest()
    return P21ReportComparison(
        latest.fingerprint,
        previous.fingerprint,
        fingerprint,
        tuple(entries),
        domains,
    )


def _entry(
    index: int,
    latest: P21Report,
    previous: P21Report,
    key: IssueIdentityKey,
    status: IssueChangeStatus,
    latest_issue: P21Issue | None,
    previous_issue: P21Issue | None,
) -> IssueComparisonEntry:
    digest = hashlib.sha256(
        (
            f"{latest.fingerprint}\0{previous.fingerprint}\0{status.value}\0"
            f"{index}\0{latest_issue.issue_id if latest_issue else ''}\0"
            f"{previous_issue.issue_id if previous_issue else ''}"
        ).encode()
    ).hexdigest()
    return IssueComparisonEntry(
        comparison_id=digest,
        identity_key=key,
        change_status=status,
        latest_issue=latest_issue,
        previous_issue=previous_issue,
    )


def _fold(value: str) -> str:
    return value.replace("\xa0", " ").strip().casefold()
