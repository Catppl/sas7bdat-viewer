from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from p21_issue_explorer.integration import SnapshotReader
from p21_issue_explorer.matching import IssueMatcher, RecordMatcher
from p21_issue_explorer.models import IssueStatus, MatchMode, P21Issue, summarize_rule
from snapshot_factory import create_snapshot


def _issue(
    record: str,
    *,
    issue_id: str = "record-issue",
    values: str = "CURRENT-1, Now",
) -> P21Issue:
    return P21Issue(
        issue_id=issue_id,
        sheet_row=2,
        dataset="AE",
        record=record,
        count="",
        variables="USUBJID, AETERM",
        values=values,
        rule_id="RECORD-RULE",
        message="Synthetic record issue",
        impact="Medium",
        issue_type="Synthetic",
    )


class RecordMatcherTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = create_snapshot(
            Path(self.temporary.name) / "snapshot",
            "AE",
            {"USUBJID": "character", "AETERM": "character"},
            [
                {"_source_row": 1, "USUBJID": "CURRENT-1", "AETERM": "Now"},
                {"_source_row": 2, "USUBJID": "CURRENT-2", "AETERM": "Now"},
            ],
        )

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_record_match_uses_dataset_variables_and_values_not_record(self) -> None:
        with SnapshotReader().open(self.root) as snapshot:
            result = RecordMatcher().match(_issue("999"), snapshot)

        self.assertIs(result.match_mode, MatchMode.RECORD)
        self.assertIs(result.status, IssueStatus.MATCHED_EXACT)
        self.assertEqual([item.source_row for item in result.candidates], [1])
        self.assertEqual(result.review_count, 0)
        self.assertIn("USUBJID = 'CURRENT-1'", result.expected_where)
        self.assertIn("USUBJID = 'CURRENT-1'", result.applied_where)

    def test_record_and_value_modes_share_candidates_and_where(self) -> None:
        with SnapshotReader().open(self.root) as snapshot:
            value_result = IssueMatcher().match(_issue("999"), snapshot)
            record_result = RecordMatcher().match(_issue("1"), snapshot)

        self.assertIs(value_result.status, record_result.status)
        self.assertEqual(
            [item.source_row for item in value_result.candidates],
            [item.source_row for item in record_result.candidates],
        )
        self.assertEqual(value_result.expected_where, record_result.expected_where)
        self.assertEqual(value_result.applied_where, record_result.applied_where)

    def test_nonmatching_values_are_not_found_even_when_record_exists(self) -> None:
        with SnapshotReader().open(self.root) as snapshot:
            result = RecordMatcher().match(
                _issue("1", values="OLD-SUBJECT, Old term"), snapshot
            )

        self.assertIs(result.status, IssueStatus.NOT_FOUND)
        self.assertEqual(result.candidates, ())

    def test_blank_or_invalid_records_are_reference_only(self) -> None:
        with SnapshotReader().open(self.root) as snapshot:
            blank_record_result = RecordMatcher().match(_issue(""), snapshot)
        self.assertIs(blank_record_result.status, IssueStatus.DATASET_ISSUE)
        self.assertEqual(blank_record_result.candidates, ())

        for record in ("0", "-1", "1.5", "not-a-row"):
            with (
                self.subTest(record=record),
                SnapshotReader().open(self.root) as snapshot,
            ):
                result = RecordMatcher().match(_issue(record), snapshot)
            self.assertIs(result.status, IssueStatus.MATCHED_EXACT)
            self.assertEqual([item.source_row for item in result.candidates], [1])

    def test_domain_mismatch_cannot_be_evaluated(self) -> None:
        issue = _issue("1")
        issue = P21Issue(
            issue.issue_id,
            issue.sheet_row,
            "LB",
            issue.record,
            issue.count,
            issue.variables,
            issue.values,
            issue.rule_id,
            issue.message,
            issue.impact,
            issue.issue_type,
        )
        with SnapshotReader().open(self.root) as snapshot:
            result = RecordMatcher().match(issue, snapshot)
        self.assertIs(result.status, IssueStatus.CANNOT_EVALUATE)

    def test_repeated_record_references_are_preserved_in_rule_summary(self) -> None:
        with SnapshotReader().open(self.root) as snapshot:
            results = (
                RecordMatcher().match(_issue("1", issue_id="one"), snapshot),
                RecordMatcher().match(_issue("1", issue_id="two"), snapshot),
            )

        summary = summarize_rule(results)
        self.assertEqual(summary.current_candidate_record_count, 2)
        self.assertEqual(summary.candidate_source_rows, (1, 1))


if __name__ == "__main__":
    unittest.main()
