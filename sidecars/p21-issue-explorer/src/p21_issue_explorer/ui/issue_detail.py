from __future__ import annotations

import re
from difflib import SequenceMatcher

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QTextCursor
from PySide6.QtWidgets import (
    QFormLayout,
    QGroupBox,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
)

from ..models import (
    ComparisonResult,
    IssueChangeStatus,
    IssueComparisonEntry,
    IssueMatchResult,
    IssueOpenRequest,
    IssueStatus,
    MatchMode,
)
from .theme import (
    APPLIED_DIFF_COLOR,
    EXPECTED_DIFF_COLOR,
    NOT_FOUND_COLOR,
    REVIEW_COLOR,
)


def _difference_ranges(
    expected: str,
    applied: str,
) -> tuple[tuple[tuple[int, int], ...], tuple[tuple[int, int], ...]]:
    token_pattern = re.compile(r"'(?:''|[^'])*'|\S+")
    expected_tokens = tuple(token_pattern.finditer(expected))
    applied_tokens = tuple(token_pattern.finditer(applied))
    expected_ranges: list[tuple[int, int]] = []
    applied_ranges: list[tuple[int, int]] = []
    matcher = SequenceMatcher(
        None,
        tuple(match.group() for match in expected_tokens),
        tuple(match.group() for match in applied_tokens),
        autojunk=False,
    )
    for (
        tag,
        expected_start,
        expected_end,
        applied_start,
        applied_end,
    ) in matcher.get_opcodes():
        if tag == "equal":
            continue
        if expected_start < expected_end:
            expected_ranges.append(
                (
                    expected_tokens[expected_start].start(),
                    expected_tokens[expected_end - 1].end(),
                )
            )
        if applied_start < applied_end:
            applied_ranges.append(
                (
                    applied_tokens[applied_start].start(),
                    applied_tokens[applied_end - 1].end(),
                )
            )
    return tuple(expected_ranges), tuple(applied_ranges)


class DiffWhereEdit(QPlainTextEdit):
    """Compact read-only WHERE field with non-destructive difference highlights."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setReadOnly(True)
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFixedHeight(32)

    def text(self) -> str:
        return self.toPlainText()

    def set_diff_text(
        self,
        text: str,
        ranges: tuple[tuple[int, int], ...],
        color: str,
    ) -> None:
        self.setPlainText(text)
        selections: list[QTextEdit.ExtraSelection] = []
        for start, end in ranges:
            selection = QTextEdit.ExtraSelection()
            cursor = self.textCursor()
            cursor.setPosition(start)
            cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
            selection.cursor = cursor
            selection.format.setBackground(QColor(color))
            selections.append(selection)
        self.setExtraSelections(selections)
        self.setToolTip(text)


class IssueDetailWidget(QGroupBox):
    open_issue_requested = Signal(object)

    def __init__(self, parent=None) -> None:
        super().__init__("Selected Issue", parent)
        self.setObjectName("issueDetail")
        self.result: IssueMatchResult | None = None
        self.comparison_entry: IssueComparisonEntry | None = None
        layout = QVBoxLayout(self)
        layout.setSpacing(5)

        form = QFormLayout()
        form.setVerticalSpacing(2)
        self.status_label = QLabel("Select an issue to inspect candidates.")
        self.status_label.setObjectName("selectedIssueStatus")
        form.addRow("Status", self.status_label)
        self.change_status_title = QLabel("Change Status")
        self.change_status_label = QLabel("—")
        self.change_status_label.setObjectName("selectedIssueChangeStatus")
        form.addRow(self.change_status_title, self.change_status_label)
        self.diagnostics_title = QLabel("Diagnostics")
        self.diagnostics_label = QLabel("—")
        self.diagnostics_label.setObjectName("selectedIssueDiagnostics")
        self.diagnostics_label.setWordWrap(True)
        form.addRow(self.diagnostics_title, self.diagnostics_label)
        layout.addLayout(form)

        self.comparison_notice = QLabel()
        self.comparison_notice.setObjectName("selectedIssueComparisonNotice")
        self.comparison_notice.setWordWrap(True)
        self.comparison_notice.setStyleSheet(
            "background: #ece7f5; color: #493b63; border: 1px solid #cfc3df; "
            "border-radius: 3px; padding: 4px 7px;"
        )
        self.comparison_notice.hide()
        layout.addWidget(self.comparison_notice)

        self.issue_text = QPlainTextEdit()
        self.issue_text.setObjectName("selectedIssueText")
        self.issue_text.setReadOnly(True)
        self.issue_text.setFixedHeight(62)
        self.issue_text.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        layout.addWidget(self.issue_text)

        self.difference_hint = QLabel(
            "Only variables requiring review are shown below."
        )
        self.difference_hint.setObjectName("candidateDifferenceHint")
        layout.addWidget(self.difference_hint)

        self.candidate_table = QTableWidget(0, 7)
        self.candidate_table.setObjectName("candidateDetailTable")
        self.candidate_table.setHorizontalHeaderLabels(
            (
                "Source Row",
                "Mapping",
                "Variable",
                "Result",
                "Expected",
                "Actual",
                "Reason",
            )
        )
        self.candidate_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.candidate_table.setSelectionBehavior(
            QTableWidget.SelectionBehavior.SelectRows
        )
        self.candidate_table.verticalHeader().setVisible(False)
        self.candidate_table.verticalHeader().setDefaultSectionSize(24)
        self.candidate_table.horizontalHeader().setFixedHeight(28)
        self.candidate_table.setFixedHeight(58)
        self.candidate_table.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        layout.addWidget(self.candidate_table)

        self.where_diff_hint = QLabel(
            "WHERE differences: Expected only/different = orange; "
            "Applied only/different = green."
        )
        self.where_diff_hint.setObjectName("whereDifferenceHint")
        layout.addWidget(self.where_diff_hint)

        where_form = QFormLayout()
        where_form.setVerticalSpacing(4)
        self.expected_where_label = QLabel("Expected WHERE")
        self.expected_where = DiffWhereEdit()
        self.expected_where.setObjectName("expectedWhere")
        where_form.addRow(self.expected_where_label, self.expected_where)
        self.applied_where_label = QLabel("Applied WHERE")
        self.applied_where = DiffWhereEdit()
        self.applied_where.setObjectName("appliedWhere")
        where_form.addRow(self.applied_where_label, self.applied_where)
        layout.addLayout(where_form)

        self.open_button = QPushButton("Open Matched Records in SAS Viewer")
        self.open_button.setObjectName("openIssueInViewerButton")
        self.open_button.setEnabled(False)
        self.open_button.clicked.connect(self._emit_request)
        layout.addWidget(self.open_button)

    def clear(self) -> None:
        self.result = None
        self.comparison_entry = None
        self.status_label.setText("Select an issue to inspect candidates.")
        self.diagnostics_label.setText("—")
        self.change_status_label.setText("—")
        self.change_status_title.hide()
        self.change_status_label.hide()
        self.comparison_notice.hide()
        self.diagnostics_title.show()
        self.diagnostics_label.show()
        self.issue_text.clear()
        self.difference_hint.setText("Only variables requiring review are shown below.")
        self.candidate_table.setRowCount(0)
        self._resize_candidate_table(0)
        self.where_diff_hint.setText(
            "WHERE differences: Expected only/different = orange; "
            "Applied only/different = green."
        )
        self.expected_where_label.setText("Expected WHERE")
        self.applied_where_label.setText("Applied WHERE")
        self.expected_where.set_diff_text("", (), EXPECTED_DIFF_COLOR)
        self.applied_where.set_diff_text("", (), APPLIED_DIFF_COLOR)
        self.open_button.setEnabled(False)

    def set_result(
        self,
        result: IssueMatchResult,
        comparison_entry: IssueComparisonEntry | None = None,
    ) -> None:
        self.result = result
        self.comparison_entry = comparison_entry
        self.status_label.setText(
            f"{result.status.value} · {result.current_match_count} current candidate(s)"
        )
        diagnostics = "; ".join(result.diagnostics)
        self.diagnostics_label.setText(diagnostics)
        self.diagnostics_title.setVisible(bool(diagnostics))
        self.diagnostics_label.setVisible(bool(diagnostics))
        issue = result.issue
        self.change_status_title.setVisible(comparison_entry is not None)
        self.change_status_label.setVisible(comparison_entry is not None)
        if comparison_entry is not None:
            self.change_status_label.setText(comparison_entry.change_status.value)
            latest_row = (
                str(comparison_entry.latest_issue.sheet_row)
                if comparison_entry.latest_issue is not None
                else "—"
            )
            previous_row = (
                str(comparison_entry.previous_issue.sheet_row)
                if comparison_entry.previous_issue is not None
                else "—"
            )
            self.comparison_notice.setText(
                f"Issue Source: {comparison_entry.issue_source} · "
                f"Latest Report Row: {latest_row} · Previous Report Row: {previous_row}"
            )
            if comparison_entry.change_status is IssueChangeStatus.REMOVED:
                self.comparison_notice.setText(
                    self.comparison_notice.text()
                    + "\nRemoved from latest report — possibly resolved; rerun the "
                    "validation rule to confirm."
                    + (
                        " Previous Record may not match the current SDTM version."
                        if result.match_mode is MatchMode.RECORD
                        else ""
                    )
                )
            self.comparison_notice.show()
        else:
            self.comparison_notice.hide()
        record_mode = result.match_mode is MatchMode.RECORD
        record_label = (
            f"Record Match locator: P21 Record {issue.record}"
            if record_mode
            else f"Record (P21 reference only): {issue.record}"
        )
        self.issue_text.setPlainText(
            f"Rule ID: {issue.rule_id} · {record_label}\n"
            f"Message: {issue.message}"
            f"\nP21 Variables / Values: {issue.variables} / {issue.values}"
        )
        rows = [
            (candidate, path, comparison)
            for candidate in result.candidates
            for path in candidate.paths
            for comparison in path.comparisons
            if comparison.result is not ComparisonResult.STRICT
        ]
        if record_mode:
            self.difference_hint.setText(
                "Record Match uses P21 Record directly; Variables/Values are "
                "reference only and were not compared."
            )
        elif rows:
            self.difference_hint.setText(
                f"{len(rows)} differing or lenient variable comparison(s) shown."
            )
        elif result.candidates:
            self.difference_hint.setText(
                "All compared variables match exactly; no differences to display."
            )
        else:
            self.difference_hint.setText("No current candidate variables to display.")
        self.candidate_table.setRowCount(len(rows))
        for row, (candidate, path, comparison) in enumerate(rows):
            values = (
                candidate.source_row,
                path.mapping_index + 1,
                comparison.variable,
                comparison.result.value,
                comparison.expected,
                "<missing>" if comparison.actual is None else comparison.actual,
                comparison.reason,
            )
            background = None
            if comparison.result is ComparisonResult.LENIENT:
                background = QColor(REVIEW_COLOR)
            elif comparison.result is ComparisonResult.MISMATCH:
                background = QColor(NOT_FOUND_COLOR)
            for column, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                item.setToolTip(str(value))
                if background is not None:
                    item.setBackground(background)
                self.candidate_table.setItem(row, column, item)
        self.candidate_table.resizeColumnsToContents()
        self._resize_candidate_table(len(rows))
        if record_mode:
            self.where_diff_hint.setText(
                "Reference WHERE is generated from P21 Variables/Values and was "
                "not used for Record Match."
            )
            self.expected_where_label.setText("Reference WHERE (not used)")
            self.applied_where_label.setText("Record Locator")
            if result.candidates:
                locator = (
                    f"P21 Record {issue.record} → Current Source Row "
                    f"{result.candidates[0].source_row}"
                )
            elif result.status is IssueStatus.NOT_FOUND:
                locator = f"P21 Record {issue.record} → no current source row"
            else:
                locator = f"P21 Record {issue.record} → cannot evaluate"
            self.expected_where.set_diff_text(
                result.expected_where, (), EXPECTED_DIFF_COLOR
            )
            self.applied_where.set_diff_text(locator, (), APPLIED_DIFF_COLOR)
        else:
            self.where_diff_hint.setText(
                "WHERE differences: Expected only/different = orange; "
                "Applied only/different = green."
            )
            self.expected_where_label.setText("Expected WHERE")
            self.applied_where_label.setText("Applied WHERE")
            expected_ranges, applied_ranges = _difference_ranges(
                result.expected_where, result.applied_where
            )
            self.expected_where.set_diff_text(
                result.expected_where, expected_ranges, EXPECTED_DIFF_COLOR
            )
            self.applied_where.set_diff_text(
                result.applied_where, applied_ranges, APPLIED_DIFF_COLOR
            )
        request = IssueOpenRequest.from_result(result)
        self.open_button.setEnabled(
            bool(request.source_rows)
            if record_mode
            else bool(request.where_text or request.source_rows)
        )

    def _resize_candidate_table(self, row_count: int) -> None:
        visible_rows = min(max(row_count, 1), 4)
        self.candidate_table.setFixedHeight(30 + visible_rows * 24)

    def _emit_request(self) -> None:
        if self.result is not None:
            self.open_issue_requested.emit(
                IssueOpenRequest.from_result(
                    self.result,
                    change_status=(
                        self.comparison_entry.change_status.value
                        if self.comparison_entry is not None
                        else ""
                    ),
                )
            )
