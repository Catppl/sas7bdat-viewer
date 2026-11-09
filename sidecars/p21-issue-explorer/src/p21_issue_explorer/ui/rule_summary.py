from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QGridLayout, QGroupBox, QLabel, QPushButton, QVBoxLayout

from ..models import RuleMatchSummary
from .theme import PANEL_TITLE_COLOR


class RuleSummaryWidget(QGroupBox):
    filter_all_requested = Signal()

    METRICS = (
        ("p21IssueCount", "P21 Issue Count", "p21_issue_count"),
        ("currentMatchCount", "Current Match Count", "current_candidate_record_count"),
        ("matchedIssueCount", "Matched Issue Count", "matched_issue_count"),
        (
            "partialReviewIssueCount",
            "Partial Review Issue Count",
            "partial_review_issue_count",
        ),
        ("notFoundIssueCount", "Not Found Issue Count", "not_found_issue_count"),
        (
            "cannotEvaluateIssueCount",
            "Cannot Evaluate Issue Count",
            "cannot_evaluate_issue_count",
        ),
        (
            "currentExactRecordCount",
            "Current Exact Candidate Rows",
            "current_exact_record_count",
        ),
        (
            "currentReviewRecordCount",
            "Current Review Candidate Rows",
            "current_review_record_count",
        ),
    )

    def __init__(self, parent=None) -> None:
        super().__init__("Rule ID Summary", parent)
        self.setObjectName("ruleSummary")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(8, 8, 8, 8)
        outer.setSpacing(6)
        grid = QGridLayout()
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(4)
        self.value_labels: dict[str, QLabel] = {}
        for index, (object_name, title, _field) in enumerate(self.METRICS):
            row, column = divmod(index, 4)
            card = QGroupBox(title)
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(8, 4, 8, 4)
            value = QLabel("—")
            value.setObjectName(object_name)
            value.setStyleSheet(
                f"font-size: 13pt; font-weight: 600; color: {PANEL_TITLE_COLOR};"
            )
            card_layout.addWidget(value)
            grid.addWidget(card, row, column)
            self.value_labels[object_name] = value
        outer.addLayout(grid)
        self.filter_all_button = QPushButton("Open All Matched Records in SAS Viewer")
        self.filter_all_button.setObjectName("filterAllMatchedRecordsButton")
        self.filter_all_button.setEnabled(False)
        self.filter_all_button.clicked.connect(self.filter_all_requested)
        outer.addWidget(self.filter_all_button)
        self.summary: RuleMatchSummary | None = None

    def clear(self) -> None:
        self.summary = None
        for label in self.value_labels.values():
            label.setText("—")
        self.filter_all_button.setEnabled(False)

    def set_summary(self, summary: RuleMatchSummary) -> None:
        self.summary = summary
        for object_name, _title, field in self.METRICS:
            self.value_labels[object_name].setText(str(getattr(summary, field)))
        self.filter_all_button.setEnabled(summary.current_candidate_record_count > 0)
