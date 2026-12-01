from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace

from p21_issue_explorer.integration import DatasetSnapshot
from p21_issue_explorer.models import IssueMatchResult, MatchMode, P21Issue

from .matcher import IssueMatcher, MatchCancelled


class RecordMatcher:
    """Run the shared value matcher while preserving the Record mode label.

    Record Match is a user-facing comparison mode, not a row-number locator.
    Both modes therefore use Dataset + Variables + Values to identify current
    records. The P21 Record remains reference metadata only.
    """

    def __init__(self) -> None:
        self._matcher = IssueMatcher()

    def match(
        self,
        issue: P21Issue,
        snapshot: DatasetSnapshot,
        *,
        cancelled: Callable[[], bool] | None = None,
    ) -> IssueMatchResult:
        if cancelled is not None and cancelled():
            raise MatchCancelled()
        result = self._matcher.match(issue, snapshot, cancelled=cancelled)
        return replace(result, match_mode=MatchMode.RECORD)
