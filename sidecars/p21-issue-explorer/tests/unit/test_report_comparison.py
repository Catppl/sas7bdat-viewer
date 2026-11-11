from __future__ import annotations

import unittest
from dataclasses import replace
from pathlib import Path

from p21_issue_explorer.comparison import compare_reports, issue_identity_key
from p21_issue_explorer.models import (
    IssueChangeStatus,
    P21ImportDiagnostics,
    P21Issue,
    P21Report,
)


def _issue(
    report: str,
    row: int,
    *,
    record: str | None = None,
    values: str | None = None,
    message: str = "Message",
) -> P21Issue:
    return P21Issue(
        issue_id=f"{report}:{row}",
        sheet_row=row,
        dataset=" AE " if row % 2 else "ae",
        record=record or str(row),
        count="",
        variables="USUBJID, AETERM",
        values=values or f"SUBJ-{row}, Term {row}",
        rule_id=" CT2002 ",
        message=message,
        impact="Medium",
        issue_type="Error",
    )


def _report(name: str, fingerprint: str, issues: tuple[P21Issue, ...]) -> P21Report:
    return P21Report(
        Path(name),
        fingerprint,
        "Issue Details",
        issues,
        P21ImportDiagnostics(6, len(issues), 0, len(issues), 0, 0),
        ("AE",),
    )


class ReportComparisonTests(unittest.TestCase):
    def test_identity_ignores_record_message_case_and_boundary_spaces(self) -> None:
        left = _issue("latest", 7, record="7", message="Latest wording")
        right = replace(
            left,
            issue_id="previous:20",
            sheet_row=20,
            dataset="ae",
            record="999",
            rule_id="ct2002",
            variables=" usubjid , aeterm ",
            message="Previous wording",
        )
        self.assertEqual(issue_identity_key(left), issue_identity_key(right))

    def test_values_remain_case_and_internal_text_sensitive(self) -> None:
        left = _issue("latest", 7, values="SUBJ-7, Severe Event")
        right = _issue("previous", 8, values="SUBJ-7, severe event")
        self.assertNotEqual(issue_identity_key(left), issue_identity_key(right))

    def test_multiset_pairing_preserves_new_existing_and_removed(self) -> None:
        shared_latest = _issue("latest", 7, record="70")
        duplicate_latest = replace(shared_latest, issue_id="latest:8", sheet_row=8)
        new = _issue("latest", 9)
        shared_previous = replace(
            shared_latest,
            issue_id="previous:20",
            sheet_row=20,
            record="700",
            message="Old wording",
        )
        removed = _issue("previous", 21)
        comparison = compare_reports(
            _report(
                "latest.xlsx",
                "latest-fingerprint",
                (shared_latest, duplicate_latest, new),
            ),
            _report(
                "previous.xlsx", "previous-fingerprint", (shared_previous, removed)
            ),
        )

        self.assertEqual(
            [entry.change_status for entry in comparison.entries],
            [
                IssueChangeStatus.EXISTING,
                IssueChangeStatus.NEW,
                IssueChangeStatus.NEW,
                IssueChangeStatus.REMOVED,
            ],
        )
        self.assertEqual(comparison.new_count, 2)
        self.assertEqual(comparison.existing_count, 1)
        self.assertEqual(comparison.removed_count, 1)
        self.assertEqual(
            comparison.entries[-1].effective_issue.issue_id,
            removed.issue_id,
        )
        self.assertEqual(
            comparison.entries_for_scope(only_new=True),
            comparison.entries[1:3],
        )

    def test_comparison_is_deterministic(self) -> None:
        latest = _report("latest.xlsx", "latest", (_issue("latest", 7),))
        previous = _report("previous.xlsx", "previous", (_issue("previous", 7),))
        self.assertEqual(
            compare_reports(latest, previous), compare_reports(latest, previous)
        )

    def test_previous_duplicate_pairs_by_sheet_row_and_preserves_removed(self) -> None:
        latest_issue = _issue("latest", 30, values="SUBJ-1, Headache")
        previous_later = replace(
            latest_issue, issue_id="previous:40", sheet_row=40, record="40"
        )
        previous_earlier = replace(
            latest_issue, issue_id="previous:20", sheet_row=20, record="20"
        )
        comparison = compare_reports(
            _report("latest.xlsx", "latest", (latest_issue,)),
            _report(
                "previous.xlsx",
                "previous",
                (previous_later, previous_earlier),
            ),
        )

        self.assertIs(comparison.entries[0].change_status, IssueChangeStatus.EXISTING)
        self.assertEqual(
            comparison.entries[0].previous_issue.issue_id, previous_earlier.issue_id
        )
        self.assertIs(comparison.entries[1].change_status, IssueChangeStatus.REMOVED)
        self.assertEqual(
            comparison.entries[1].previous_issue.issue_id, previous_later.issue_id
        )

    def test_changed_values_become_new_and_removed(self) -> None:
        latest = _issue("latest", 7, values="SUBJ-7, Headache")
        previous = replace(
            latest,
            issue_id="previous:7",
            values="SUBJ-7, Nausea",
        )
        comparison = compare_reports(
            _report("latest.xlsx", "latest", (latest,)),
            _report("previous.xlsx", "previous", (previous,)),
        )
        self.assertEqual(
            tuple(entry.change_status for entry in comparison.entries),
            (IssueChangeStatus.NEW, IssueChangeStatus.REMOVED),
        )


if __name__ == "__main__":
    unittest.main()
