from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from p21_issue_explorer.integration import SnapshotReader
from p21_issue_explorer.matching import RecordMatcher
from p21_issue_explorer.models import IssueStatus, MatchMode, P21Issue, summarize_rule
from snapshot_factory import create_snapshot


def _issue(record: str, *, issue_id: str = "record-issue") -> P21Issue:
    return P21Issue(
        issue_id=issue_id,
        sheet_row=2,
        dataset="AE",
        record=record,
        count="",
        variables="USUBJID, AETERM",
        values="OLD-SUBJECT, Old term",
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

    def test_record_is_direct_one_based_match_without_value_check(self) -> None:
        with SnapshotReader().open(self.root) as snapshot:
            result = RecordMatcher().match(_issue("1"), snapshot)

        self.assertIs(result.match_mode, MatchMode.RECORD)
        self.assertIs(result.status, IssueStatus.MATCHED_EXACT)
        self.assertEqual([item.source_row for item in result.candidates], [1])
        self.assertEqual(result.review_count, 0)
        self.assertIn("USUBJID = 'OLD-SUBJECT'", result.expected_where)
        self.assertEqual(result.applied_where, "")

    def test_integer_equivalent_decimal_is_accepted(self) -> None:
        with SnapshotReader().open(self.root) as snapshot:
            result = RecordMatcher().match(_issue("2.0"), snapshot)

        self.assertIs(result.status, IssueStatus.MATCHED_EXACT)
        self.assertEqual(result.candidates[0].source_row, 2)

    def test_out_of_range_record_is_not_found(self) -> None:
        with SnapshotReader().open(self.root) as snapshot:
            result = RecordMatcher().match(_issue("99"), snapshot)

        self.assertIs(result.status, IssueStatus.NOT_FOUND)
        self.assertEqual(result.candidates, ())
        self.assertIn("does not exist", " ".join(result.diagnostics))

    def test_invalid_records_cannot_be_evaluated(self) -> None:
        for record in ("", "0", "-1", "1.5", "not-a-row"):
            with (
                self.subTest(record=record),
                SnapshotReader().open(self.root) as snapshot,
            ):
                result = RecordMatcher().match(_issue(record), snapshot)
            self.assertIs(result.status, IssueStatus.CANNOT_EVALUATE)
            self.assertEqual(result.candidates, ())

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
