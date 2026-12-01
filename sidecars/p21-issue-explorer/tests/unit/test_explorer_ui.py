from __future__ import annotations

import os
import tempfile
import threading
import time
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from p21_issue_explorer.integration import MappingSnapshotProvider
from p21_issue_explorer.models import (
    DomainExportRequest,
    IssueChangeStatus,
    IssueOpenRequest,
    IssueStatus,
    MatchMode,
    RuleOpenRequest,
)
from p21_issue_explorer.report import P21ReportReader
from p21_issue_explorer.ui import ExplorerPage
from p21_issue_explorer.ui.issue_detail import _difference_ranges
from p21_issue_explorer.ui.issue_table import STATUS_COLORS
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from snapshot_factory import create_fixture_snapshot

FIXTURES = Path(__file__).parents[1] / "fixtures"


class _DelayedProvider:
    def __init__(self, delegate: MappingSnapshotProvider, delayed_domain: str) -> None:
        self.delegate = delegate
        self.delayed_domain = delayed_domain
        self.gate = threading.Event()

    def open_snapshot(self, domain: str, variables: tuple[str, ...] = ()):
        if domain.casefold() == self.delayed_domain.casefold():
            self.gate.wait(timeout=3)
        return self.delegate.open_snapshot(domain, variables)


class ExplorerUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.application = QApplication.instance() or QApplication([])
        cls.report = P21ReportReader().read(FIXTURES / "p21_synthetic_report.xlsx")

    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        root = Path(self.temporary.name)
        self.snapshot_paths = {
            domain: create_fixture_snapshot(root / domain, domain, FIXTURES)
            for domain in ("AE", "LB")
        }
        self.provider = MappingSnapshotProvider(self.snapshot_paths)

    def tearDown(self) -> None:
        self.application.processEvents()
        self.temporary.cleanup()

    def test_report_domain_and_rule_drive_summary_and_colored_issue_row(self) -> None:
        page = ExplorerPage(snapshot_provider=self.provider)
        try:
            page.apply_report(self.report)
            self._select_rule(page, "SYNTH-MULTIPLE")
            summary = page.current_summary
            self.assertIsNotNone(summary)
            self.assertEqual(summary.p21_issue_count, 1)
            self.assertEqual(summary.matched_issue_count, 1)
            self.assertEqual(summary.current_exact_record_count, 2)
            self.assertEqual(summary.current_candidate_record_count, 2)
            self.assertEqual(
                page.rule_summary.value_labels["currentMatchCount"].text(), "2"
            )
            self._wait_until(
                lambda: page.candidate_table.candidate_model.rowCount() == 2
            )
            self.assertEqual(
                page.candidate_table.candidate_model.headerData(
                    0, Qt.Orientation.Horizontal
                ),
                "Record",
            )
            self.assertEqual(
                page.candidate_table.candidate_model.headerData(
                    1, Qt.Orientation.Horizontal
                ),
                "Message",
            )
            self.assertEqual(
                page.candidate_table.candidate_model.headerData(
                    2, Qt.Orientation.Horizontal
                ),
                "Change Status",
            )
            self.assertEqual(
                page.candidate_table.candidate_model.headerData(
                    3, Qt.Orientation.Horizontal
                ),
                "STUDYID",
            )
            self.assertEqual(
                page.candidate_table.candidate_model.data(
                    page.candidate_table.candidate_model.index(0, 0)
                ),
                "7",
            )
            index = page.candidate_table.candidate_model.index(0, 0)
            brush = page.candidate_table.candidate_model.data(
                index, Qt.ItemDataRole.BackgroundRole
            )
            self.assertEqual(
                brush.color().name(),
                STATUS_COLORS[IssueStatus.MATCHED_EXACT].name(),
            )
            self.assertIn("STUDYID", page.issue_detail.expected_where.text())
            self.assertNotIn("AESEQ", page.issue_detail.expected_where.text())
        finally:
            page.close()

    def test_issue_and_rule_checks_use_separate_top_tabs(self) -> None:
        page = ExplorerPage(snapshot_provider=self.provider)
        try:
            self.assertEqual(page.mode_tabs.count(), 2)
            self.assertEqual(page.mode_tabs.tabText(0), "Rule ID Check")
            self.assertEqual(page.mode_tabs.tabText(1), "Issue Check")
            self.assertIs(page.mode_tabs.currentWidget(), page.rule_check_tab)
            self.assertEqual(page.run_match_button.text(), "Refresh Match")
            self.assertEqual(page.export_domain_button.text(), "Export Domain Excel…")
            self.assertEqual(page.match_mode_combo.currentData(), MatchMode.VALUE)
            self.assertTrue(page.record_match_warning.isHidden())

            page.apply_report(self.report)
            self._select_rule(page, "SYNTH-MULTIPLE")
            self.assertEqual(page.rule_issue_table.issue_model.rowCount(), 1)
            for column in (1, 3, 4, 7):
                self.assertTrue(page.rule_issue_table.isColumnHidden(column))

            index = page.rule_issue_table.issue_model.index(0, 0)
            page.rule_issue_table.clicked.emit(index)
            self.application.processEvents()
            self.assertIs(page.mode_tabs.currentWidget(), page.issue_check_tab)
            self.assertEqual(
                page.issue_detail.result.issue.issue_id,
                page.current_results[0].issue.issue_id,
            )
            self.assertTrue(page.cancel_match_button.isHidden())
        finally:
            page.close()

    def test_record_match_mode_uses_dataset_variables_and_values(self) -> None:
        source_issue = next(
            issue
            for issue in self.report.issues
            if issue.dataset == "AE" and issue.rule_id == "SYNTH-MULTIPLE"
        )
        issue = replace(
            source_issue,
            issue_id="record-mode-issue",
            record="1.0",
            rule_id="RECORD-MODE",
        )
        report = replace(self.report, issues=(issue,), domains=("AE",))
        page = ExplorerPage(snapshot_provider=self.provider)
        requests: list[IssueOpenRequest] = []
        export_requests: list[DomainExportRequest] = []
        page.open_issue_requested.connect(requests.append)
        page.export_domain_requested.connect(export_requests.append)
        try:
            page.apply_report(report)
            record_index = page.match_mode_combo.findData(MatchMode.RECORD)
            page.match_mode_combo.setCurrentIndex(record_index)
            self._wait_until(
                lambda: (
                    bool(page.current_results)
                    and page.current_results[0].match_mode is MatchMode.RECORD
                )
            )

            result = page.current_results[0]
            self.assertIs(result.status, IssueStatus.MATCHED_EXACT)
            self.assertEqual(
                [candidate.source_row for candidate in result.candidates], [7, 8]
            )
            self.assertEqual(result.review_count, 0)
            self.assertFalse(page.record_match_warning.isHidden())
            self.assertEqual(
                page.issue_detail.expected_where_label.text(),
                "Expected WHERE",
            )
            self.assertIn(
                "AETERM = 'Dizziness'", page.issue_detail.applied_where.text()
            )
            self.assertNotIn("not used", page.issue_detail.where_diff_hint.text())

            index = page.rule_issue_table.issue_model.index(0, 0)
            page.rule_issue_table.clicked.emit(index)
            self.application.processEvents()
            self.assertEqual(requests[-1].source_rows, (7, 8))
            self.assertIs(requests[-1].match_mode, MatchMode.RECORD)
            self.assertTrue(requests[-1].where_text)

            page.export_domain_button.click()
            self._wait_until(lambda: bool(export_requests))
            self.assertIs(export_requests[0].match_mode, MatchMode.RECORD)
            self.assertEqual(
                [row.source_row for row in export_requests[0].rules[0].rows], [7, 8]
            )
        finally:
            page.close()

    def test_each_status_and_count_is_traceable_from_frozen_fixture(self) -> None:
        cases = (
            ("SYNTH-LENIENT", IssueStatus.REVIEW, 0, 1),
            ("SYNTH-NOT-FOUND", IssueStatus.NOT_FOUND, 0, 0),
            ("SYNTH-MISSING-VAR", IssueStatus.CANNOT_EVALUATE, 0, 0),
            ("SYNTH-COMMA", IssueStatus.MATCHED_EXACT, 1, 0),
        )
        page = ExplorerPage(snapshot_provider=self.provider)
        try:
            page.apply_report(self.report)
            for rule_id, status, exact_count, review_count in cases:
                with self.subTest(rule_id=rule_id):
                    self._select_rule(page, rule_id)
                    result = page.current_results[0]
                    self.assertIs(result.status, status)
                    self.assertEqual(result.exact_count, exact_count)
                    self.assertEqual(result.review_count, review_count)
                    index = page.rule_issue_table.issue_model.index(0, 0)
                    brush = page.rule_issue_table.issue_model.data(
                        index, Qt.ItemDataRole.BackgroundRole
                    )
                    self.assertEqual(brush.color().name(), STATUS_COLORS[status].name())
        finally:
            page.close()

    def test_click_issue_and_filter_all_emit_p4_boundary_requests(self) -> None:
        page = ExplorerPage(snapshot_provider=self.provider)
        issue_requests: list[IssueOpenRequest] = []
        rule_requests: list[RuleOpenRequest] = []
        page.open_issue_requested.connect(issue_requests.append)
        page.filter_all_requested.connect(rule_requests.append)
        try:
            page.apply_report(self.report)
            self._select_rule(page, "SYNTH-MULTIPLE")
            index = page.rule_issue_table.issue_model.index(0, 0)
            page.rule_issue_table.clicked.emit(index)
            self.application.processEvents()
            self.assertEqual(len(issue_requests), 1)
            self.assertEqual(issue_requests[0].source_rows, (7, 8))
            self.assertEqual(
                issue_requests[0].where_text,
                page.current_results[0].applied_where,
            )

            page.rule_summary.filter_all_button.click()
            self.application.processEvents()
            self.assertEqual(len(rule_requests), 1)
            self.assertEqual(rule_requests[0].source_rows, (7, 8))
            self.assertEqual(
                rule_requests[0].selection_description,
                "Materialized P21 candidate selection",
            )
        finally:
            page.close()

    def test_review_detail_shows_expected_actual_reason_and_applied_where(self) -> None:
        page = ExplorerPage(snapshot_provider=self.provider)
        try:
            page.apply_report(self.report)
            self._select_rule(page, "SYNTH-LENIENT")
            detail = page.issue_detail
            self.assertEqual(detail.candidate_table.rowCount(), 2)
            results = {
                detail.candidate_table.item(row, 3).text()
                for row in range(detail.candidate_table.rowCount())
            }
            self.assertEqual(results, {"lenient"})
            reasons = " ".join(
                detail.candidate_table.item(row, 6).text()
                for row in range(detail.candidate_table.rowCount())
            )
            self.assertIn("case", reasons)
            self.assertIn("SUBJ-003", detail.applied_where.text())
            self.assertIn("subj-003", detail.expected_where.text())
            self.assertTrue(detail.expected_where.extraSelections())
            self.assertTrue(detail.applied_where.extraSelections())
            self.assertIn("2 differing or lenient", detail.difference_hint.text())
            detail.show()
            self.application.processEvents()
            self.assertLess(
                detail.candidate_table.geometry().bottom(),
                detail.expected_where.geometry().top(),
            )
        finally:
            page.close()

    def test_exact_issue_hides_identical_variable_comparisons(self) -> None:
        page = ExplorerPage(snapshot_provider=self.provider)
        try:
            page.apply_report(self.report)
            self._select_rule(page, "SYNTH-MULTIPLE")
            detail = page.issue_detail
            self.assertEqual(detail.candidate_table.rowCount(), 0)
            self.assertIn("match exactly", detail.difference_hint.text())
            self.assertFalse(detail.expected_where.extraSelections())
            self.assertFalse(detail.applied_where.extraSelections())
        finally:
            page.close()

    def test_where_difference_ranges_highlight_only_changed_text(self) -> None:
        expected = "A = '1' AND B = '2'"
        applied = "A = '1'"
        expected_ranges, applied_ranges = _difference_ranges(expected, applied)
        self.assertEqual(
            "".join(expected[start:end] for start, end in expected_ranges),
            "AND B = '2'",
        )
        self.assertEqual(applied_ranges, ())

    def test_missing_snapshot_is_cannot_evaluate_not_not_found(self) -> None:
        page = ExplorerPage(snapshot_provider=None)
        try:
            page.apply_report(self.report)
            self.assertTrue(page.current_results)
            self.assertTrue(
                all(
                    result.status is IssueStatus.CANNOT_EVALUATE
                    for result in page.current_results
                )
            )
            self.assertEqual(
                page.current_summary.cannot_evaluate_issue_count,
                page.current_summary.p21_issue_count,
            )
            self.assertIn("snapshot is unavailable", page.match_status.text())
        finally:
            page.close()

    def test_domain_switch_discards_late_result_from_previous_generation(self) -> None:
        provider = _DelayedProvider(self.provider, "AE")
        page = ExplorerPage(snapshot_provider=provider)
        try:
            page.apply_report(self.report)
            self._wait_until(lambda: page.cancel_match_button.isEnabled())
            page.domain_combo.setCurrentText("LB")
            self._wait_until(
                lambda: (
                    page.current_summary is not None
                    and page.domain_combo.currentText() == "LB"
                    and page.current_summary.rule_id == "SYNTH-LB-NULL"
                )
            )
            provider.gate.set()
            self._wait_until(lambda: not page._active_match_tasks)
            self.assertEqual(page.domain_combo.currentText(), "LB")
            self.assertEqual(page.current_summary.rule_id, "SYNTH-LB-NULL")
            self.assertEqual(page.current_results[0].issue.dataset, "LB")
        finally:
            provider.gate.set()
            page.close()

    def test_cancel_stops_visible_match_and_run_button_can_restart(self) -> None:
        provider = _DelayedProvider(self.provider, "AE")
        page = ExplorerPage(snapshot_provider=provider)
        try:
            page.apply_report(self.report)
            self._wait_until(lambda: page.cancel_match_button.isEnabled())
            page.cancel_match_button.click()
            self.assertIn("cancelled", page.match_status.text())
            self.assertFalse(page.cancel_match_button.isEnabled())
            self.assertTrue(page.run_match_button.isEnabled())
            provider.gate.set()
            self._wait_until(lambda: not page._active_match_tasks)
            page.run_match_button.click()
            self._wait_until(lambda: page.current_summary is not None)
        finally:
            provider.gate.set()
            page.close()

    def test_repeated_rule_selection_reuses_fingerprint_cache(self) -> None:
        page = ExplorerPage(snapshot_provider=self.provider)
        try:
            page.apply_report(self.report)
            self._select_rule(page, "SYNTH-MULTIPLE")
            first_results = page.current_results
            page.run_match_button.click()
            self._wait_until(lambda: "Cached result reused" in page.match_status.text())
            self.assertIs(page.current_results, first_results)
        finally:
            page.close()

    def test_candidate_soft_limit_warns_without_omitting_records(self) -> None:
        page = ExplorerPage(snapshot_provider=self.provider)
        try:
            with patch("p21_issue_explorer.ui.explorer_page.CANDIDATE_SOFT_LIMIT", 1):
                page.apply_report(self.report)
                self._select_rule(page, "SYNTH-MULTIPLE")
            self.assertIn("soft limit", page.match_status.text())
            self.assertIn("no records were omitted", page.match_status.text())
            self.assertEqual(len(page.current_results[0].candidates), 2)
        finally:
            page.close()

    def test_export_domain_matches_all_rules_and_emits_export_request(self) -> None:
        page = ExplorerPage(snapshot_provider=self.provider)
        requests: list[DomainExportRequest] = []
        page.export_domain_requested.connect(requests.append)
        try:
            page.apply_report(self.report)
            self._wait_until(lambda: page.export_domain_button.isEnabled())
            page.export_domain_button.click()
            self._wait_until(lambda: bool(requests))

            request = requests[0]
            self.assertEqual(request.domain, "AE")
            self.assertFalse(request.comparison_active)
            self.assertEqual(page.rule_issue_table.issue_model.columnCount(), 11)
            expected_rule_ids = {
                issue.rule_id for issue in self.report.issues if issue.dataset == "AE"
            }
            self.assertEqual(
                {rule.rule_id for rule in request.rules}, expected_rule_ids
            )
            multiple = next(
                rule for rule in request.rules if rule.rule_id == "SYNTH-MULTIPLE"
            )
            self.assertEqual(len(multiple.rows), 2)
            not_found = next(
                rule for rule in request.rules if rule.rule_id == "SYNTH-NOT-FOUND"
            )
            self.assertEqual(not_found.rows, ())
        finally:
            page.close()

    def test_previous_report_adds_new_existing_removed_and_only_new_scope(self) -> None:
        new_issue = next(
            issue for issue in self.report.issues if issue.rule_id == "SYNTH-MULTIPLE"
        )
        previous_only = replace(
            new_issue,
            issue_id="previous-only-issue",
            sheet_row=999,
            rule_id="PREVIOUS-ONLY",
            values="PREVIOUS-ONLY-VALUE",
            record="999",
            message="Issue present only in the previous report",
        )
        previous = replace(
            self.report,
            source_path=Path("previous-report.xlsx"),
            fingerprint="previous-report-fingerprint",
            issues=tuple(
                issue
                for issue in self.report.issues
                if issue.issue_id != new_issue.issue_id
            )
            + (previous_only,),
        )
        page = ExplorerPage(snapshot_provider=self.provider)
        try:
            page.apply_report(self.report)
            page.apply_previous_report(previous)
            self._wait_until(lambda: page.comparison is not None)

            self.assertEqual(page.comparison.new_count, 1)
            self.assertEqual(
                page.comparison.existing_count, len(self.report.issues) - 1
            )
            self.assertEqual(page.comparison.removed_count, 1)
            self.assertTrue(page.only_new_checkbox.isEnabled())
            self.assertFalse(page.only_new_checkbox.isChecked())
            self.assertEqual(page.rule_issue_table.issue_model.columnCount(), 12)

            self._select_rule(page, new_issue.rule_id)
            self._wait_until(
                lambda: page.candidate_table.candidate_model.rowCount() == 2
            )
            self.assertEqual(
                page.candidate_table.candidate_model.data(
                    page.candidate_table.candidate_model.index(0, 2)
                ),
                "NEW",
            )

            self._select_rule(page, "PREVIOUS-ONLY")
            result = page.current_results[0]
            entry = page.comparison.entry_for_issue_id(result.issue.issue_id)
            self.assertIs(entry.change_status, IssueChangeStatus.REMOVED)
            self.assertIn(
                "possibly resolved", page.issue_detail.comparison_notice.text()
            )
            record_index = page.match_mode_combo.findData(MatchMode.RECORD)
            page.match_mode_combo.setCurrentIndex(record_index)
            self._wait_until(
                lambda: (
                    bool(page.current_results)
                    and page.current_results[0].match_mode is MatchMode.RECORD
                )
            )
            self.assertIn("Previous Report", page.record_match_warning.text())
            self.assertIn(
                "P21 Record remains reference information only",
                page.issue_detail.comparison_notice.text(),
            )

            page.only_new_checkbox.setChecked(True)
            self._wait_until(lambda: page.rule_combo.findData(new_issue.rule_id) >= 0)
            self.assertEqual(page.domain_combo.count(), 1)
            self.assertEqual(
                sum(
                    page.rule_combo.itemData(index) == new_issue.rule_id
                    for index in range(page.rule_combo.count())
                ),
                1,
            )
            self.assertEqual(
                {entry.change_status for entry in page._active_entries()},
                {IssueChangeStatus.NEW},
            )

            page.only_new_checkbox.setChecked(False)
            self._wait_until(lambda: page.rule_combo.findData("PREVIOUS-ONLY") >= 0)
            self.assertEqual(len(page._active_entries()), len(self.report.issues) + 1)
        finally:
            page.close()

    def test_only_new_export_keeps_all_comparison_rows(self) -> None:
        new_issue = next(
            issue for issue in self.report.issues if issue.rule_id == "SYNTH-MULTIPLE"
        )
        previous_only = replace(
            new_issue,
            issue_id="previous-export-only",
            rule_id="PREVIOUS-EXPORT-ONLY",
            values="PREVIOUS-EXPORT-ONLY-VALUE",
        )
        previous = replace(
            self.report,
            source_path=Path("previous-export.xlsx"),
            fingerprint="previous-export-fingerprint",
            issues=tuple(
                issue
                for issue in self.report.issues
                if issue.issue_id != new_issue.issue_id
            )
            + (previous_only,),
        )
        page = ExplorerPage(snapshot_provider=self.provider)
        requests: list[DomainExportRequest] = []
        page.export_domain_requested.connect(requests.append)
        try:
            page.apply_report(self.report)
            page.apply_previous_report(previous)
            page.only_new_checkbox.setChecked(True)
            self._wait_until(lambda: page.export_domain_button.isEnabled())
            page.export_domain_button.click()
            self._wait_until(lambda: bool(requests))

            request = requests[0]
            self.assertTrue(request.comparison_active)
            self.assertTrue(request.only_new)
            self.assertEqual(
                {rule.rule_id for rule in request.rules}, {new_issue.rule_id}
            )
            ae_comparison_entries = tuple(
                entry
                for entry in page.comparison.entries
                if entry.effective_issue.dataset == "AE"
            )
            self.assertEqual(len(request.comparison_rows), len(ae_comparison_entries))
            self.assertIn(
                IssueChangeStatus.REMOVED.value,
                {row.change_status for row in request.comparison_rows},
            )
        finally:
            page.close()

    def _select_rule(self, page: ExplorerPage, rule_id: str) -> None:
        index = page.rule_combo.findData(rule_id)
        self.assertGreaterEqual(index, 0)
        page.rule_combo.setCurrentIndex(index)
        self._wait_until(
            lambda: (
                page.current_summary is not None
                and page.current_summary.rule_id == rule_id
                and not page.cancel_match_button.isEnabled()
            )
        )

    def _wait_until(self, predicate, timeout: float = 4.0) -> None:
        deadline = time.monotonic() + timeout
        while not predicate():
            if time.monotonic() >= deadline:
                self.fail("Timed out waiting for Explorer UI operation")
            self.application.processEvents()
            time.sleep(0.01)


if __name__ == "__main__":
    unittest.main()
