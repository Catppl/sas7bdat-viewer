from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

from ..models import IssueChangeStatus, RuleMatchSummary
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
        outer.setContentsMargins(6, 5, 6, 5)
        outer.setSpacing(3)
        grid = QGridLayout()
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(2)
        self.value_labels: dict[str, QLabel] = {}
        for index, (object_name, title, _field) in enumerate(self.METRICS):
            row, column = divmod(index, 4)
            card = QFrame()
            card.setObjectName("ruleSummaryMetric")
            card.setFrameShape(QFrame.Shape.StyledPanel)
            card_layout = QHBoxLayout(card)
            card_layout.setContentsMargins(6, 2, 6, 2)
            card_layout.setSpacing(4)
            title_label = QLabel(title)
            title_label.setObjectName(f"{object_name}Title")
            title_label.setWordWrap(False)
            title_label.setStyleSheet("font-size: 8pt; color: #52677a;")
            value = QLabel("—")
            value.setObjectName(object_name)
            value.setStyleSheet(
                f"font-size: 11pt; font-weight: 600; color: {PANEL_TITLE_COLOR};"
            )
            value.setAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
            card_layout.addWidget(title_label, 1)
            card_layout.addWidget(value)
            grid.addWidget(card, row, column)
            self.value_labels[object_name] = value
        outer.addLayout(grid)
        self.change_summary = QLabel()
        self.change_summary.setObjectName("ruleChangeSummary")
        self.change_summary.setStyleSheet(
            "font-size: 9pt; color: #365a78; padding: 1px 3px;"
        )
        self.change_summary.hide()
        outer.addWidget(self.change_summary)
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
        self.change_summary.clear()
        self.change_summary.hide()
        self.filter_all_button.setEnabled(False)

    def set_summary(self, summary: RuleMatchSummary) -> None:
        self.summary = summary
        for object_name, _title, field in self.METRICS:
            self.value_labels[object_name].setText(str(getattr(summary, field)))
        self.filter_all_button.setEnabled(summary.current_candidate_record_count > 0)

    def set_change_counts(self, statuses: tuple[IssueChangeStatus, ...] | None) -> None:
        if statuses is None:
            self.change_summary.clear()
            self.change_summary.hide()
            return
        self.change_summary.setText(
            f"Change Status · New {statuses.count(IssueChangeStatus.NEW)} · "
            f"Existing {statuses.count(IssueChangeStatus.EXISTING)} · "
            f"Removed {statuses.count(IssueChangeStatus.REMOVED)}"
        )
        self.change_summary.show()
