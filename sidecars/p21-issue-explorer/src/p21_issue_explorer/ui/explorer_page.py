from __future__ import annotations

import threading
from dataclasses import dataclass

from PySide6.QtCore import QObject, QRunnable, QSignalBlocker, Qt, Signal, Slot
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ..comparison import compare_reports
from ..diagnostics import log_rule_match
from ..integration import SnapshotProvider
from ..matching import (
    CachedRuleMatch,
    IssueMatcher,
    MatchCacheKey,
    RecordMatcher,
    RuleMatchCache,
)
from ..models import (
    DomainExportRequest,
    IssueChangeStatus,
    IssueComparisonEntry,
    IssueMatchResult,
    IssueOpenRequest,
    IssueStatus,
    MatchMode,
    P21Issue,
    P21Report,
    P21ReportComparison,
    RuleMatchSummary,
    RuleOpenRequest,
    summarize_rule,
)
from ..report import parse_dm_variables, parse_issue_dm_variables
from .candidate_table import CandidateDatasetRow, CandidateDatasetTableView
from .import_page import ImportPage
from .issue_detail import IssueDetailWidget
from .issue_table import IssueTableView
from .rule_summary import RuleSummaryWidget


@dataclass(frozen=True, slots=True)
class _MatchPayload:
    domain: str
    rule_id: str
    results: tuple[IssueMatchResult, ...]
    summary: RuleMatchSummary
    match_mode: MatchMode
    cache_hit: bool = False


CANDIDATE_SOFT_LIMIT = 10_000


class _MatchSignals(QObject):
    progress = Signal(int, int)
    succeeded = Signal(object)
    failed = Signal(str)
    finished = Signal()


class _RuleMatchTask(QRunnable):
    def __init__(
        self,
        provider: SnapshotProvider,
        domain: str,
        rule_id: str,
        issues: tuple[P21Issue, ...],
        report_fingerprint: str,
        cache: RuleMatchCache,
        match_mode: MatchMode,
    ) -> None:
        super().__init__()
        self.provider = provider
        self.domain = domain
        self.rule_id = rule_id
        self.issues = issues
        self.report_fingerprint = report_fingerprint
        self.cache = cache
        self.match_mode = match_mode
        self.signals = _MatchSignals()
        self._cancelled = threading.Event()

    def cancel(self) -> None:
        self._cancelled.set()

    @Slot()
    def run(self) -> None:
        try:
            results: list[IssueMatchResult] = []
            requested_variables = _requested_snapshot_variables(self.issues)
            with self.provider.open_snapshot(
                self.domain, requested_variables
            ) as snapshot:
                cache_key = MatchCacheKey(
                    self.report_fingerprint,
                    self.domain.upper(),
                    self.rule_id,
                    snapshot.manifest.source_fingerprint,
                    match_mode=self.match_mode,
                )
                cached = self.cache.get(cache_key)
                if cached is not None:
                    self.signals.progress.emit(len(self.issues), len(self.issues))
                    self.signals.succeeded.emit(
                        _MatchPayload(
                            self.domain,
                            self.rule_id,
                            cached.results,
                            cached.summary,
                            self.match_mode,
                            True,
                        )
                    )
                    return
                total = len(self.issues)
                for index, issue in enumerate(self.issues, start=1):
                    if self._cancelled.is_set():
                        return
                    matcher = (
                        RecordMatcher()
                        if self.match_mode is MatchMode.RECORD
                        else IssueMatcher()
                    )
                    results.append(
                        matcher.match(
                            issue,
                            snapshot,
                            cancelled=self._cancelled.is_set,
                        )
                    )
                    self.signals.progress.emit(index, total)
            if self._cancelled.is_set():
                return
            frozen_results = tuple(results)
            summary = summarize_rule(frozen_results)
            self.cache.put(cache_key, CachedRuleMatch(frozen_results, summary))
            self.signals.succeeded.emit(
                _MatchPayload(
                    self.domain,
                    self.rule_id,
                    frozen_results,
                    summary,
                    self.match_mode,
                )
            )
        # The background boundary converts snapshot and matcher failures into a
        # visible Cannot Evaluate state instead of terminating the GUI thread.
        except Exception as exc:  # noqa: BLE001
            if not self._cancelled.is_set():
                self.signals.failed.emit(str(exc))
        finally:
            self.signals.finished.emit()


@dataclass(frozen=True, slots=True)
class _CandidateDataPayload:
    issue_id: str
    variable_names: tuple[str, ...]
    rows: tuple[CandidateDatasetRow, ...]


class _CandidateDataTask(QRunnable):
    def __init__(
        self,
        provider: SnapshotProvider,
        result: IssueMatchResult,
    ) -> None:
        super().__init__()
        self.provider = provider
        self.result = result
        self.signals = _MatchSignals()
        self._cancelled = threading.Event()

    def cancel(self) -> None:
        self._cancelled.set()

    @Slot()
    def run(self) -> None:
        try:
            needed = {
                _source_row_key(candidate.source_row)
                for candidate in self.result.candidates
            }
            if not needed:
                self.signals.succeeded.emit(
                    _CandidateDataPayload(self.result.issue.issue_id, (), ())
                )
                return
            with self.provider.open_snapshot(
                self.result.issue.dataset, ("*",)
            ) as snapshot:
                variable_names = tuple(
                    variable.name for variable in snapshot.manifest.variables
                )
                values_by_row: dict[object, tuple[object, ...]] = {}
                for index, record in enumerate(snapshot.records(), start=1):
                    if index % 512 == 0 and self._cancelled.is_set():
                        return
                    source_row = record[snapshot.manifest.source_row_field]
                    key = _source_row_key(source_row)
                    if key in needed:
                        values_by_row[key] = tuple(
                            record[name] for name in variable_names
                        )
                        if len(values_by_row) == len(needed):
                            break
            rows = tuple(
                CandidateDatasetRow(
                    candidate.source_row,
                    candidate.status,
                    values_by_row.get(
                        _source_row_key(candidate.source_row),
                        (None,) * len(variable_names),
                    ),
                )
                for candidate in self.result.candidates
            )
            if not self._cancelled.is_set():
                self.signals.succeeded.emit(
                    _CandidateDataPayload(
                        self.result.issue.issue_id, variable_names, rows
                    )
                )
        except Exception as exc:  # noqa: BLE001 - worker boundary reports failures
            if not self._cancelled.is_set():
                self.signals.failed.emit(str(exc))
        finally:
            self.signals.finished.emit()


def _source_row_key(value: object) -> object:
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return str(value)


class _DomainExportTask(QRunnable):
    def __init__(
        self,
        provider: SnapshotProvider,
        domain: str,
        issues: tuple[P21Issue, ...],
        report_fingerprint: str,
        report_name: str,
        cache: RuleMatchCache,
        match_mode: MatchMode,
        dm_domain: str,
        change_statuses: dict[str, str] | None = None,
        comparison_entries: tuple[IssueComparisonEntry, ...] = (),
        previous_report_name: str = "",
        previous_report_fingerprint: str = "",
        only_new: bool = False,
    ) -> None:
        super().__init__()
        self.provider = provider
        self.domain = domain
        self.issues = issues
        self.report_fingerprint = report_fingerprint
        self.report_name = report_name
        self.cache = cache
        self.match_mode = match_mode
        self.dm_domain = dm_domain
        self.change_statuses = change_statuses
        self.comparison_entries = comparison_entries
        self.previous_report_name = previous_report_name
        self.previous_report_fingerprint = previous_report_fingerprint
        self.only_new = only_new
        self.signals = _MatchSignals()
        self._cancelled = threading.Event()

    def cancel(self) -> None:
        self._cancelled.set()

    @Slot()
    def run(self) -> None:
        try:
            by_rule: dict[str, list[P21Issue]] = {}
            for issue in self.issues:
                by_rule.setdefault(issue.rule_id, []).append(issue)
            grouped_results: list[tuple[str, tuple[IssueMatchResult, ...]]] = []
            completed = 0
            total = len(self.issues)
            with self.provider.open_snapshot(
                self.domain, _requested_snapshot_variables(self.issues)
            ) as snapshot:
                for rule_id in sorted(by_rule, key=str.casefold):
                    if self._cancelled.is_set():
                        return
                    rule_issues = tuple(by_rule[rule_id])
                    key = MatchCacheKey(
                        self.report_fingerprint,
                        self.domain.upper(),
                        rule_id,
                        snapshot.manifest.source_fingerprint,
                        match_mode=self.match_mode,
                    )
                    cached = self.cache.get(key)
                    if cached is not None:
                        results = cached.results
                        completed += len(rule_issues)
                        self.signals.progress.emit(completed, total)
                    else:
                        matched: list[IssueMatchResult] = []
                        for issue in rule_issues:
                            if self._cancelled.is_set():
                                return
                            matcher = (
                                RecordMatcher()
                                if self.match_mode is MatchMode.RECORD
                                else IssueMatcher()
                            )
                            matched.append(
                                matcher.match(
                                    issue,
                                    snapshot,
                                    cancelled=self._cancelled.is_set,
                                )
                            )
                            completed += 1
                            self.signals.progress.emit(completed, total)
                        results = tuple(matched)
                        self.cache.put(
                            key,
                            CachedRuleMatch(results, summarize_rule(results)),
                        )
                    grouped_results.append((rule_id, results))
            if not self._cancelled.is_set():
                self.signals.succeeded.emit(
                    DomainExportRequest.from_results(
                        self.domain,
                        self.report_name,
                        snapshot.manifest.source_fingerprint,
                        tuple(grouped_results),
                        self.match_mode,
                        dm_domain=self.dm_domain,
                        dm_variables=tuple(
                            reference.source_name
                            for reference in parse_dm_variables(
                                issue.variables for issue in self.issues
                            )
                        ),
                        change_statuses=self.change_statuses,
                        comparison_entries=self.comparison_entries,
                        previous_report_name=self.previous_report_name,
                        previous_report_fingerprint=self.previous_report_fingerprint,
                        only_new=self.only_new,
                    )
                )
        except Exception as exc:  # noqa: BLE001 - worker boundary reports failures
            if not self._cancelled.is_set():
                self.signals.failed.emit(str(exc))
        finally:
            self.signals.finished.emit()


def _requested_snapshot_variables(
    issues: tuple[P21Issue, ...],
) -> tuple[str, ...]:
    """Return local P21 variables without applying any matching semantics."""

    names: list[str] = []
    seen: set[str] = set()
    for issue in issues:
        for raw_name in issue.variables.split(","):
            name = raw_name.strip()
            if not name or ":" in name or name.casefold().endswith("seq"):
                continue
            folded = name.casefold()
            if folded not in seen:
                seen.add(folded)
                names.append(name)
    return tuple(names)


class ExplorerPage(ImportPage):
    open_issue_requested = Signal(object)
    filter_all_requested = Signal(object)
    export_domain_requested = Signal(object)

    def __init__(
        self,
        *,
        snapshot_provider: SnapshotProvider | None = None,
        parent=None,
        **import_options,
    ) -> None:
        self.snapshot_provider = snapshot_provider
        self._match_generation = 0
        self._current_task: _RuleMatchTask | None = None
        self._current_candidate_task: _CandidateDataTask | None = None
        self._candidate_generation = 0
        self._current_export_task: _DomainExportTask | None = None
        self._active_match_tasks: set[_RuleMatchTask] = set()
        self._active_export_tasks: set[_DomainExportTask] = set()
        self.current_results: tuple[IssueMatchResult, ...] = ()
        self.current_summary: RuleMatchSummary | None = None
        self.comparison: P21ReportComparison | None = None
        self.match_cache = RuleMatchCache()
        super().__init__(parent=parent, **import_options)
        self._build_explorer_ui()
        provider_domains = getattr(snapshot_provider, "domains", ())
        self.set_available_dm_domains(provider_domains)
        self.import_started.connect(self._reset_for_import)
        self.report_loaded.connect(self._report_ready)
        self.previous_report_loaded.connect(self._previous_report_ready)
        self.previous_report_cleared.connect(self._comparison_cleared)
        self.domain_combo.currentTextChanged.connect(self._domain_changed)

    def _build_explorer_ui(self) -> None:
        comparison_row = QHBoxLayout()
        self.only_new_checkbox = QCheckBox("Only show new issues")
        self.only_new_checkbox.setObjectName("onlyNewIssuesCheckBox")
        self.only_new_checkbox.setEnabled(False)
        self.only_new_checkbox.setToolTip(
            "Import a previous P21 report to enable issue comparison."
        )
        self.only_new_checkbox.toggled.connect(self._comparison_filter_changed)
        comparison_row.addWidget(self.only_new_checkbox)
        self.comparison_summary_label = QLabel()
        self.comparison_summary_label.setObjectName("comparisonSummaryLabel")
        self.comparison_summary_label.setWordWrap(True)
        self.comparison_summary_label.hide()
        comparison_row.addWidget(self.comparison_summary_label, 1)
        self.main_layout.addLayout(comparison_row)

        shared_controls = QHBoxLayout()
        shared_controls.setSpacing(8)
        shared_controls.addWidget(QLabel("Match Mode"))
        self.match_mode_combo = QComboBox()
        self.match_mode_combo.setObjectName("matchModeCombo")
        self.match_mode_combo.addItem(MatchMode.VALUE.value, MatchMode.VALUE)
        self.match_mode_combo.addItem(MatchMode.RECORD.value, MatchMode.RECORD)
        self.match_mode_combo.currentIndexChanged.connect(self._match_mode_changed)
        shared_controls.addWidget(self.match_mode_combo)
        shared_controls.addWidget(QLabel("Rule ID"))
        self.rule_combo = QComboBox()
        self.rule_combo.setObjectName("ruleIdCombo")
        self.rule_combo.setEnabled(False)
        self.rule_combo.currentIndexChanged.connect(self._rule_changed)
        shared_controls.addWidget(self.rule_combo, 1)
        self.run_match_button = QPushButton("Refresh Match")
        self.run_match_button.setObjectName("runMatchButton")
        self.run_match_button.setEnabled(False)
        self.run_match_button.clicked.connect(self._start_selected_rule)
        shared_controls.addWidget(self.run_match_button)
        self.export_domain_button = QPushButton("Export Domain Excel…")
        self.export_domain_button.setObjectName("exportDomainMatchedRecordsButton")
        self.export_domain_button.setEnabled(False)
        self.export_domain_button.clicked.connect(self._start_domain_export)
        shared_controls.addWidget(self.export_domain_button)
        self.main_layout.addLayout(shared_controls)

        dm_row = QHBoxLayout()
        dm_row.addWidget(QLabel("DM Domain"))
        self.dm_domain_combo = QComboBox()
        self.dm_domain_combo.setObjectName("dmDomainCombo")
        self.dm_domain_combo.setPlaceholderText("Select DM domain…")
        self.dm_domain_combo.currentTextChanged.connect(self._dm_domain_changed)
        dm_row.addWidget(self.dm_domain_combo)
        self.dm_domain_status = QLabel(
            "Used for display/export only when the report contains DM: variables."
        )
        self.dm_domain_status.setObjectName("dmDomainStatusLabel")
        self.dm_domain_status.setWordWrap(True)
        dm_row.addWidget(self.dm_domain_status, 1)
        self.main_layout.addLayout(dm_row)

        self.record_match_warning = QLabel(
            "Record Match uses Dataset + Variables + Values to find current "
            "records. P21 Record is retained as reference information only."
        )
        self.record_match_warning.setObjectName("recordMatchWarning")
        self.record_match_warning.setWordWrap(True)
        self.record_match_warning.setStyleSheet(
            "background: #fff2b2; color: #5f4700; border: 1px solid #d6b84b; "
            "border-radius: 3px; padding: 5px 8px;"
        )
        self.record_match_warning.hide()
        self.main_layout.addWidget(self.record_match_warning)

        progress_row = QHBoxLayout()
        self.match_status = QLabel("Import a report to begin.")
        self.match_status.setObjectName("matchStatusLabel")
        self.match_status.setWordWrap(True)
        progress_row.addWidget(self.match_status, 1)
        self.match_progress = QProgressBar()
        self.match_progress.setObjectName("matchProgress")
        self.match_progress.setMinimumWidth(180)
        self.match_progress.hide()
        progress_row.addWidget(self.match_progress)
        self.cancel_match_button = QPushButton("Cancel")
        self.cancel_match_button.setObjectName("cancelMatchButton")
        self.cancel_match_button.setEnabled(False)
        self.cancel_match_button.hide()
        self.cancel_match_button.clicked.connect(self.cancel_matching)
        progress_row.addWidget(self.cancel_match_button)
        self.main_layout.addLayout(progress_row)

        self.mode_tabs = QTabWidget()
        self.mode_tabs.setObjectName("checkModeTabs")
        self.mode_tabs.setDocumentMode(True)

        self.issue_check_tab = QWidget()
        self.issue_check_tab.setObjectName("issueCheckTab")
        issue_layout = QVBoxLayout(self.issue_check_tab)
        issue_layout.setContentsMargins(0, 6, 0, 0)
        issue_layout.setSpacing(6)
        issue_legend = QLabel(
            "Select an issue to inspect current SDTM records and WHERE conditions. "
            "Green = Exact/Updated, yellow = Review, red = Not Found/Dataset Issue, "
            "gray = Cannot Evaluate."
        )
        issue_legend.setObjectName("issueCheckLegend")
        issue_legend.setWordWrap(True)
        issue_layout.addWidget(issue_legend)

        splitter = QSplitter(Qt.Orientation.Vertical)
        splitter.setObjectName("explorerSplitter")
        self.candidate_status_label = QLabel(
            "Select an issue from Rule ID Check to display current SDTM records."
        )
        self.candidate_status_label.setObjectName("candidateDatasetStatus")
        self.candidate_status_label.setWordWrap(True)
        issue_layout.addWidget(self.candidate_status_label)
        self.candidate_table = CandidateDatasetTableView()
        splitter.addWidget(self.candidate_table)
        self.issue_detail = IssueDetailWidget()
        self.issue_detail.open_issue_requested.connect(self.open_issue_requested)
        splitter.addWidget(self.issue_detail)
        splitter.setStretchFactor(0, 4)
        splitter.setStretchFactor(1, 3)
        splitter.setSizes((400, 300))
        issue_layout.addWidget(splitter, 1)
        self.mode_tabs.addTab(self.issue_check_tab, "Issue Check")

        self.rule_check_tab = QWidget()
        self.rule_check_tab.setObjectName("ruleCheckTab")
        rule_layout = QVBoxLayout(self.rule_check_tab)
        rule_layout.setContentsMargins(0, 6, 0, 0)
        rule_layout.setSpacing(6)
        self.rule_summary = RuleSummaryWidget()
        self.rule_summary.filter_all_requested.connect(self._emit_filter_all_request)
        rule_layout.addWidget(self.rule_summary)
        rule_help = QLabel(
            "Review all P21 issues for the selected Rule ID. Candidate rows preserve "
            "repeated matches and use the same counting scope as Excel export."
        )
        rule_help.setObjectName("ruleCheckHelp")
        rule_help.setWordWrap(True)
        rule_layout.addWidget(rule_help)
        self.rule_issue_table = IssueTableView()
        self.rule_issue_table.setObjectName("ruleIssueTable")
        self._configure_issue_overview_table(self.rule_issue_table)
        self.rule_issue_table.result_activated.connect(self._rule_issue_activated)
        rule_layout.addWidget(self.rule_issue_table, 1)
        self.mode_tabs.insertTab(0, self.rule_check_tab, "Rule ID Check")
        self.mode_tabs.setCurrentWidget(self.rule_check_tab)

        self.main_layout.addWidget(self.mode_tabs, 1)

    @staticmethod
    def _configure_issue_overview_table(table: IssueTableView) -> None:
        # Rule ID is already selected globally. Variables, Values, and Type remain
        # available in Selected Issue, leaving the overview focused on status,
        # message, and match counts without a wide horizontal scroll.
        for column in (1, 3, 4, 7):
            table.setColumnHidden(column, True)
        for column, width in {
            0: 210,
            2: 80,
            5: 380,
            6: 90,
            8: 150,
            9: 210,
            10: 160,
        }.items():
            table.setColumnWidth(column, width)

    @Slot(object)
    def _reset_for_import(self, _path: object) -> None:
        self._invalidate_matching()
        self.match_cache.clear()
        self.comparison = None
        with QSignalBlocker(self.only_new_checkbox):
            self.only_new_checkbox.setChecked(False)
        self.only_new_checkbox.setEnabled(False)
        self.comparison_summary_label.hide()
        self._clear_results()
        with QSignalBlocker(self.rule_combo):
            self.rule_combo.clear()
        self.rule_combo.setEnabled(False)
        self.run_match_button.setEnabled(False)
        self.export_domain_button.setEnabled(False)
        self.match_status.setText("Importing the latest P21 report…")

    @Slot(object)
    def _report_ready(self, report: P21Report) -> None:
        self._rebuild_comparison()
        self._rebuild_scope()

    @Slot(object)
    def _previous_report_ready(self, _report: P21Report) -> None:
        self._rebuild_comparison()
        self._rebuild_scope()

    @Slot()
    def _comparison_cleared(self) -> None:
        self.comparison = None
        with QSignalBlocker(self.only_new_checkbox):
            self.only_new_checkbox.setChecked(False)
        self.only_new_checkbox.setEnabled(False)
        self.only_new_checkbox.setToolTip(
            "Import a previous P21 report to enable issue comparison."
        )
        self.comparison_summary_label.hide()
        self.match_cache.clear()
        self._rebuild_scope()

    @Slot(bool)
    def _comparison_filter_changed(self, _checked: bool) -> None:
        if self.comparison is not None:
            self._rebuild_scope()

    def _rebuild_comparison(self) -> None:
        if self.report is None or self.previous_report is None:
            self.comparison = None
            self.only_new_checkbox.setEnabled(False)
            self.comparison_summary_label.hide()
            return
        self.comparison = compare_reports(self.report, self.previous_report)
        self.only_new_checkbox.setEnabled(True)
        self.only_new_checkbox.setToolTip(
            "Show only issues that are present in the latest report and absent "
            "from the previous report."
        )
        summary = (
            f"Comparison: {self.comparison.new_count} New · "
            f"{self.comparison.existing_count} Existing · "
            f"{self.comparison.removed_count} Removed"
        )
        if self.report.fingerprint == self.previous_report.fingerprint:
            summary += " · Warning: Latest and Previous are the same report."
        self.comparison_summary_label.setText(summary)
        self.comparison_summary_label.show()
        self.match_cache.clear()

    def _rebuild_scope(self) -> None:
        selected_domain = self.domain_combo.currentText()
        domains = (
            tuple(
                sorted(
                    {
                        entry.effective_issue.dataset
                        for entry in self._active_entries()
                        if entry.effective_issue.dataset
                    },
                    key=str.casefold,
                )
            )
            if self.comparison is not None
            else (self.report.domains if self.report is not None else ())
        )
        with QSignalBlocker(self.domain_combo):
            self.domain_combo.clear()
            self.domain_combo.addItems(domains)
            retained = self.domain_combo.findText(
                selected_domain, Qt.MatchFlag.MatchFixedString
            )
            if retained >= 0:
                self.domain_combo.setCurrentIndex(retained)
        self.domain_combo.setEnabled(bool(domains))
        if domains:
            self._select_domain(self.domain_combo.currentText())
        else:
            self._invalidate_matching()
            self._clear_results()
            with QSignalBlocker(self.rule_combo):
                self.rule_combo.clear()
            self.rule_combo.setEnabled(False)
            self.run_match_button.setEnabled(False)
            self.export_domain_button.setEnabled(False)
            if self.comparison is not None and self.only_new_checkbox.isChecked():
                self.match_status.setText("No new issues are available.")
            else:
                self.match_status.setText("The report has no eligible domains.")

    def _active_entries(self) -> tuple[IssueComparisonEntry, ...]:
        if self.comparison is None:
            return ()
        return self.comparison.entries_for_scope(
            only_new=self.only_new_checkbox.isChecked()
        )

    def _active_issues(self) -> tuple[P21Issue, ...]:
        if self.comparison is not None:
            return tuple(entry.effective_issue for entry in self._active_entries())
        return self.report.issues if self.report is not None else ()

    def _scope_fingerprint(self) -> str:
        if self.comparison is None:
            return self.report.fingerprint if self.report is not None else ""
        suffix = "new" if self.only_new_checkbox.isChecked() else "all"
        return f"{self.comparison.fingerprint}:{suffix}"

    def _entry_for_issue_id(self, issue_id: str) -> IssueComparisonEntry | None:
        if self.comparison is None:
            return None
        return self.comparison.entry_for_issue_id(issue_id)

    def _change_statuses_for(
        self, issues: tuple[P21Issue, ...]
    ) -> dict[str, IssueChangeStatus] | None:
        if self.comparison is None:
            return None
        issue_ids = {issue.issue_id for issue in issues}
        return {
            entry.effective_issue.issue_id: entry.change_status
            for entry in self.comparison.entries
            if entry.effective_issue.issue_id in issue_ids
        }

    def _comparison_entries_for_domain(
        self, domain: str
    ) -> tuple[IssueComparisonEntry, ...]:
        if self.comparison is None:
            return ()
        return tuple(
            entry
            for entry in self.comparison.entries
            if entry.effective_issue.dataset.casefold() == domain.casefold()
        )

    def set_available_dm_domains(self, domains) -> None:
        available = sorted(
            {str(domain).strip() for domain in domains if str(domain).strip()},
            key=str.casefold,
        )
        current = self.dm_domain_combo.currentText().strip()
        with QSignalBlocker(self.dm_domain_combo):
            self.dm_domain_combo.clear()
            self.dm_domain_combo.addItems(available)
            preferred = next(
                (
                    index
                    for index in range(self.dm_domain_combo.count())
                    if self.dm_domain_combo.itemText(index).casefold() == "dm"
                ),
                -1,
            )
            retained = self.dm_domain_combo.findText(
                current, Qt.MatchFlag.MatchFixedString
            )
            self.dm_domain_combo.setCurrentIndex(
                retained if retained >= 0 else preferred
            )
        self._dm_domain_changed(self.dm_domain_combo.currentText())

    def add_available_dm_domain(self, domain: str) -> None:
        normalized = domain.strip()
        if not normalized:
            return
        if self.dm_domain_combo.findText(normalized, Qt.MatchFlag.MatchFixedString) < 0:
            self.dm_domain_combo.addItem(normalized)
        if not self.dm_domain_combo.currentText().strip():
            self.dm_domain_combo.setCurrentText(normalized)

    def selected_dm_domain(self) -> str:
        return self.dm_domain_combo.currentText().strip()

    @Slot(str)
    def _dm_domain_changed(self, domain: str) -> None:
        if domain.strip():
            self.dm_domain_status.setText(
                f"DM display source: {domain.strip().upper()} (matching unchanged)."
            )
        else:
            self.dm_domain_status.setText(
                "No DM domain selected. DM: variables cannot be displayed/exported."
            )

    @Slot(str)
    def _domain_changed(self, domain: str) -> None:
        if self.report is not None and domain:
            self._select_domain(domain)

    def _select_domain(self, domain: str) -> None:
        self._invalidate_matching()
        self._clear_results()
        rule_counts: dict[str, int] = {}
        scoped_issues = tuple(
            issue
            for issue in self._active_issues()
            if issue.dataset.casefold() == domain.casefold()
        )
        for issue in scoped_issues:
            rule_counts[issue.rule_id] = rule_counts.get(issue.rule_id, 0) + 1
        statuses = self._change_statuses_for(scoped_issues)
        with QSignalBlocker(self.rule_combo):
            self.rule_combo.clear()
            for rule_id in sorted(rule_counts, key=str.casefold):
                count = rule_counts[rule_id]
                if statuses is None:
                    suffix = "issue" if count == 1 else "issues"
                    label = f"{rule_id} ({count} {suffix})"
                else:
                    rule_statuses = tuple(
                        statuses[issue.issue_id]
                        for issue in scoped_issues
                        if issue.rule_id == rule_id
                    )
                    label = (
                        f"{rule_id} ({count} issues · "
                        f"New {rule_statuses.count(IssueChangeStatus.NEW)} · "
                        f"Existing {rule_statuses.count(IssueChangeStatus.EXISTING)} · "
                        f"Removed {rule_statuses.count(IssueChangeStatus.REMOVED)})"
                    )
                self.rule_combo.addItem(label, rule_id)
        self.rule_combo.setEnabled(bool(rule_counts))
        self.run_match_button.setEnabled(bool(rule_counts))
        self.export_domain_button.setEnabled(
            bool(rule_counts) and self.snapshot_provider is not None
        )
        self._update_record_match_warning()
        if rule_counts:
            self._start_selected_rule()
        else:
            self.match_status.setText(f"No eligible issues are available for {domain}.")

    @Slot(int)
    def _rule_changed(self, _index: int) -> None:
        if self.rule_combo.isEnabled():
            self._start_selected_rule()

    @Slot(int)
    def _match_mode_changed(self, _index: int) -> None:
        self._update_record_match_warning()
        if self.report is not None and self.rule_combo.isEnabled():
            self._start_selected_rule()

    def _update_record_match_warning(self) -> None:
        mode = self._current_match_mode()
        text = (
            "Record Match uses Dataset + Variables + Values to find current "
            "records. P21 Record is retained as reference information only."
        )
        if mode is MatchMode.RECORD and any(
            entry.change_status is IssueChangeStatus.REMOVED
            for entry in self._active_entries()
        ):
            text += (
                " Removed issues still use the Previous Report's Dataset, "
                "Variables, and Values for current-data matching."
            )
        self.record_match_warning.setText(text)
        self.record_match_warning.setVisible(mode is MatchMode.RECORD)

    def _current_match_mode(self) -> MatchMode:
        value = self.match_mode_combo.currentData()
        if isinstance(value, MatchMode):
            return value
        try:
            return MatchMode(str(value))
        except ValueError:
            return MatchMode.VALUE

    def _start_selected_rule(self) -> None:
        domain = self.domain_combo.currentText()
        rule_id = self.rule_combo.currentData()
        if self.report is None or not domain or not rule_id:
            return
        issues = tuple(
            issue
            for issue in self._active_issues()
            if issue.dataset.casefold() == domain.casefold()
            and issue.rule_id == rule_id
        )
        match_mode = self._current_match_mode()
        generation = self._invalidate_matching()
        self._clear_results()
        self._set_matching_busy(True, len(issues))
        self.match_status.setText(
            f"{match_mode.value}: matching {len(issues)} P21 issue(s) for "
            f"{domain} / {rule_id}…"
        )
        if self.snapshot_provider is None:
            self._apply_unavailable(
                generation,
                domain,
                rule_id,
                issues,
                f"Current data snapshot is unavailable for domain {domain}.",
                match_mode,
            )
            return
        task = _RuleMatchTask(
            self.snapshot_provider,
            domain,
            rule_id,
            issues,
            self._scope_fingerprint(),
            self.match_cache,
            match_mode,
        )
        self._current_task = task
        self._active_match_tasks.add(task)
        task.signals.progress.connect(
            lambda current, total, current_generation=generation: (
                self._match_progressed(current_generation, current, total)
            )
        )
        task.signals.succeeded.connect(
            lambda payload, current_generation=generation, current_mode=match_mode: (
                self._match_succeeded(current_generation, current_mode, payload)
            )
        )
        task.signals.failed.connect(
            lambda message, current_generation=generation, current_domain=domain, current_rule=rule_id, current_issues=issues, current_mode=match_mode: (
                self._apply_unavailable(
                    current_generation,
                    current_domain,
                    current_rule,
                    current_issues,
                    message,
                    current_mode,
                )
            )
        )
        task.signals.finished.connect(
            lambda current_generation=generation, current_task=task: (
                self._match_finished(current_generation, current_task)
            )
        )
        self.thread_pool.start(task)

    def _start_domain_export(self) -> None:
        domain = self.domain_combo.currentText()
        if self.report is None or not domain:
            return
        if self.snapshot_provider is None:
            self.match_status.setText(
                f"Cannot export {domain}: current data snapshot is unavailable."
            )
            return
        issues = tuple(
            issue
            for issue in self._active_issues()
            if issue.dataset.casefold() == domain.casefold()
        )
        if not issues:
            self.match_status.setText(f"No eligible issues are available for {domain}.")
            return
        match_mode = self._current_match_mode()
        generation = self._invalidate_matching()
        self._set_matching_busy(True, len(issues))
        self.match_status.setText(
            f"{match_mode.value}: preparing Excel export for {len(issues)} "
            f"P21 issue(s) in {domain}…"
        )
        task = _DomainExportTask(
            self.snapshot_provider,
            domain,
            issues,
            self._scope_fingerprint(),
            self.report.source_path.name,
            self.match_cache,
            match_mode,
            self.selected_dm_domain(),
            change_statuses=(
                {
                    issue_id: status.value
                    for issue_id, status in (
                        self._change_statuses_for(issues) or {}
                    ).items()
                }
                if self.comparison is not None
                else None
            ),
            comparison_entries=self._comparison_entries_for_domain(domain),
            previous_report_name=(
                self.previous_report.source_path.name
                if self.previous_report is not None
                else ""
            ),
            previous_report_fingerprint=(
                self.previous_report.fingerprint
                if self.previous_report is not None
                else ""
            ),
            only_new=(
                self.comparison is not None and self.only_new_checkbox.isChecked()
            ),
        )
        self._current_export_task = task
        self._active_export_tasks.add(task)
        task.signals.progress.connect(
            lambda current, total, current_generation=generation: (
                self._match_progressed(current_generation, current, total)
            )
        )
        task.signals.succeeded.connect(
            lambda request, current_generation=generation, current_mode=match_mode: (
                self._export_succeeded(current_generation, current_mode, request)
            )
        )
        task.signals.failed.connect(
            lambda message, current_generation=generation: self._export_failed(
                current_generation, message
            )
        )
        task.signals.finished.connect(
            lambda current_generation=generation, current_task=task: (
                self._export_finished(current_generation, current_task)
            )
        )
        self.thread_pool.start(task)

    @Slot()
    def cancel_matching(self) -> None:
        if self._current_task is None and self._current_export_task is None:
            return
        self._invalidate_matching()
        self._set_matching_busy(False, 0)
        self.match_status.setText("Operation cancelled.")

    def _invalidate_matching(self) -> int:
        self._match_generation += 1
        self._candidate_generation += 1
        if self._current_task is not None:
            self._current_task.cancel()
            self._current_task = None
        if self._current_export_task is not None:
            self._current_export_task.cancel()
            self._current_export_task = None
        if self._current_candidate_task is not None:
            self._current_candidate_task.cancel()
            self._current_candidate_task = None
        return self._match_generation

    def _match_progressed(self, generation: int, current: int, total: int) -> None:
        if generation == self._match_generation:
            self.match_progress.setRange(0, max(total, 1))
            self.match_progress.setValue(current)

    def _match_succeeded(
        self, generation: int, match_mode: MatchMode, payload: _MatchPayload
    ) -> None:
        if (
            generation != self._match_generation
            or match_mode is not self._current_match_mode()
            or payload.match_mode is not match_mode
        ):
            return
        self._apply_results(payload.results, payload.summary)
        status = (
            f"{match_mode.value} · {payload.summary.p21_issue_count} issue(s) · "
            f"{payload.summary.current_candidate_record_count} candidate row(s) · "
            "repeated matches preserved."
        )
        if payload.cache_hit:
            status += " Cached result reused."
        if payload.summary.current_candidate_record_count > CANDIDATE_SOFT_LIMIT:
            status += (
                f" Review recommended: candidate count exceeds the "
                f"{CANDIDATE_SOFT_LIMIT:,} soft limit; no records were omitted."
            )
        self.match_status.setText(status)
        log_rule_match(
            domain=payload.domain,
            rule_id=payload.rule_id,
            issue_count=payload.summary.p21_issue_count,
            candidate_count=payload.summary.current_candidate_record_count,
            cache_hit=payload.cache_hit,
        )

    def _export_succeeded(
        self,
        generation: int,
        match_mode: MatchMode,
        request: DomainExportRequest,
    ) -> None:
        if (
            generation != self._match_generation
            or match_mode is not self._current_match_mode()
            or request.match_mode is not match_mode
        ):
            return
        row_count = sum(len(rule.rows) for rule in request.rules)
        matched_rules = sum(bool(rule.rows) for rule in request.rules)
        if row_count == 0 and not request.comparison_active:
            self.match_status.setText(
                f"No matched records are available to export for {request.domain}."
            )
            return
        if request.comparison_active:
            self.match_status.setText(
                f"Prepared {row_count:,} matched record row(s) across "
                f"{matched_rules} Rule ID(s), plus "
                f"{len(request.comparison_rows):,} issue comparison row(s). "
                "Choose the Excel destination in SASDataViewer."
            )
        else:
            self.match_status.setText(
                f"Prepared {row_count:,} export row(s) across {matched_rules} "
                "Rule ID(s). Choose the Excel destination in SASDataViewer."
            )
        self.export_domain_requested.emit(request)

    def _export_failed(self, generation: int, message: str) -> None:
        if generation == self._match_generation:
            self.match_status.setText(f"Excel export preparation failed: {message}")

    def _apply_unavailable(
        self,
        generation: int,
        domain: str,
        rule_id: str,
        issues: tuple[P21Issue, ...],
        message: str,
        match_mode: MatchMode,
    ) -> None:
        if generation != self._match_generation:
            return
        results = tuple(
            IssueMatchResult(
                issue=issue,
                status=IssueStatus.CANNOT_EVALUATE,
                diagnostics=(f"Current data unavailable: {message}",),
                match_mode=match_mode,
            )
            for issue in issues
        )
        if results:
            self._apply_results(results, summarize_rule(results))
        self.match_status.setText(f"Cannot evaluate {domain} / {rule_id}: {message}")
        self._set_matching_busy(False, 0)

    def _apply_results(
        self,
        results: tuple[IssueMatchResult, ...],
        summary: RuleMatchSummary,
    ) -> None:
        self.current_results = results
        self.current_summary = summary
        issues = tuple(result.issue for result in results)
        change_statuses = self._change_statuses_for(issues)
        self.rule_issue_table.set_results(results, change_statuses)
        self.rule_summary.set_summary(summary)
        self.rule_summary.set_change_counts(
            tuple(change_statuses.values()) if change_statuses is not None else None
        )
        if results:
            self.rule_issue_table.select_first()
            self._show_selected_result(results[0])

    def _match_finished(self, generation: int, task: _RuleMatchTask) -> None:
        self._active_match_tasks.discard(task)
        if generation == self._match_generation:
            if self._current_task is task:
                self._current_task = None
            self._set_matching_busy(False, 0)

    def _export_finished(self, generation: int, task: _DomainExportTask) -> None:
        self._active_export_tasks.discard(task)
        if generation == self._match_generation:
            if self._current_export_task is task:
                self._current_export_task = None
            self._set_matching_busy(False, 0)

    def _set_matching_busy(self, busy: bool, total: int) -> None:
        self.match_progress.setVisible(busy)
        self.match_progress.setRange(0, max(total, 1))
        self.match_progress.setValue(0)
        self.cancel_match_button.setEnabled(busy)
        self.cancel_match_button.setVisible(busy)
        self.domain_combo.setEnabled(self.domain_combo.count() > 0)
        self.rule_combo.setEnabled(self.rule_combo.count() > 0)
        self.run_match_button.setEnabled(not busy and self.rule_combo.count() > 0)
        self.export_domain_button.setEnabled(
            not busy
            and self.snapshot_provider is not None
            and self.report is not None
            and self.domain_combo.currentText() != ""
        )

    def _clear_results(self) -> None:
        self.current_results = ()
        self.current_summary = None
        if hasattr(self, "candidate_table"):
            self.candidate_table.clear()
        if hasattr(self, "candidate_status_label"):
            self.candidate_status_label.setText(
                "Select an issue from Rule ID Check to display current SDTM records."
            )
        if hasattr(self, "rule_issue_table"):
            self.rule_issue_table.set_results(
                (), {} if self.comparison is not None else None
            )
        if hasattr(self, "rule_summary"):
            self.rule_summary.clear()
        if hasattr(self, "issue_detail"):
            self.issue_detail.clear()

    def _issue_activated(self, result: IssueMatchResult) -> None:
        self._show_selected_result(result)
        self._emit_issue_open_request(result)

    def _emit_issue_open_request(self, result: IssueMatchResult) -> None:
        entry = self._entry_for_issue_id(result.issue.issue_id)
        request = IssueOpenRequest.from_result(
            result,
            dm_domain=self.selected_dm_domain(),
            dm_variables=tuple(
                reference.source_name
                for reference in parse_issue_dm_variables(result.issue.variables)
            ),
            change_status=(entry.change_status.value if entry is not None else ""),
        )
        if request.source_rows or request.where_text:
            self.open_issue_requested.emit(request)

    def _rule_issue_activated(self, result: IssueMatchResult) -> None:
        self.mode_tabs.setCurrentWidget(self.issue_check_tab)
        self._show_selected_result(result)
        self._emit_issue_open_request(result)

    def _show_selected_result(self, result: IssueMatchResult) -> None:
        self.issue_detail.set_result(
            result, self._entry_for_issue_id(result.issue.issue_id)
        )
        self._load_candidate_data(result)

    def _load_candidate_data(self, result: IssueMatchResult) -> None:
        self._candidate_generation += 1
        generation = self._candidate_generation
        if self._current_candidate_task is not None:
            self._current_candidate_task.cancel()
            self._current_candidate_task = None
        self.candidate_table.clear()
        if result.status in (IssueStatus.DATASET_ISSUE, IssueStatus.UPDATED):
            self.candidate_status_label.setText(
                "Dataset-level issue; record matching is not applicable."
            )
            return
        if not result.candidates:
            self.candidate_status_label.setText(
                f"No current SDTM candidate records for {result.issue.rule_id}."
            )
            return
        if self.snapshot_provider is None:
            self.candidate_status_label.setText(
                "Current data snapshot is unavailable; SDTM records cannot be displayed."
            )
            return
        self.candidate_status_label.setText(
            f"Loading {len(result.candidates):,} current SDTM candidate record(s)…"
        )
        task = _CandidateDataTask(self.snapshot_provider, result)
        self._current_candidate_task = task
        task.signals.succeeded.connect(
            lambda payload, current_generation=generation: (
                self._candidate_data_succeeded(current_generation, payload)
            )
        )
        task.signals.failed.connect(
            lambda message, current_generation=generation: self._candidate_data_failed(
                current_generation, message
            )
        )
        task.signals.finished.connect(
            lambda current_generation=generation, current_task=task: (
                self._candidate_data_finished(current_generation, current_task)
            )
        )
        self.thread_pool.start(task)

    def _candidate_data_succeeded(
        self, generation: int, payload: _CandidateDataPayload
    ) -> None:
        if generation != self._candidate_generation:
            return
        result = self.issue_detail.result
        if result is None or result.issue.issue_id != payload.issue_id:
            return
        self.candidate_table.set_result(
            payload.variable_names,
            payload.rows,
            message=result.issue.message,
            change_status=(
                self._entry_for_issue_id(payload.issue_id).change_status
                if self._entry_for_issue_id(payload.issue_id) is not None
                else None
            ),
        )
        self.candidate_status_label.setText(
            f"{len(payload.rows):,} current SDTM candidate record(s) · "
            "repeated matches preserved."
        )

    def _candidate_data_failed(self, generation: int, message: str) -> None:
        if generation == self._candidate_generation:
            self.candidate_status_label.setText(
                f"Unable to load current SDTM records: {message}"
            )

    def _candidate_data_finished(
        self, generation: int, task: _CandidateDataTask
    ) -> None:
        if (
            generation == self._candidate_generation
            and self._current_candidate_task is task
        ):
            self._current_candidate_task = None

    def _emit_filter_all_request(self) -> None:
        if self.current_summary is None:
            return
        self.filter_all_requested.emit(
            RuleOpenRequest.from_results(
                self.domain_combo.currentText(),
                self.current_summary,
                self.current_results,
                dm_domain=self.selected_dm_domain(),
                dm_variables=tuple(
                    reference.source_name
                    for reference in parse_dm_variables(
                        result.issue.variables for result in self.current_results
                    )
                ),
                change_status_summary=self._current_change_status_summary(),
            )
        )

    def _current_change_status_summary(self) -> str:
        statuses = self._change_statuses_for(
            tuple(result.issue for result in self.current_results)
        )
        if statuses is None:
            return ""
        values = tuple(statuses.values())
        return (
            f"NEW={values.count(IssueChangeStatus.NEW)}; "
            f"EXISTING={values.count(IssueChangeStatus.EXISTING)}; "
            f"REMOVED={values.count(IssueChangeStatus.REMOVED)}"
        )
