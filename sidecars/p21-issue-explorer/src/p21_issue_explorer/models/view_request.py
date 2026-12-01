from __future__ import annotations

from dataclasses import dataclass

from .comparison import IssueComparisonEntry
from .match import IssueMatchResult, IssueStatus, MatchMode, RuleMatchSummary


@dataclass(frozen=True, slots=True)
class CandidateRowStyle:
    source_row: object
    status: IssueStatus


@dataclass(frozen=True, slots=True)
class IssueOpenRequest:
    domain: str
    rule_id: str
    issue_id: str
    status: IssueStatus
    source_rows: tuple[object, ...]
    row_styles: tuple[CandidateRowStyle, ...]
    expected_where: str
    applied_where: str
    where_text: str
    match_mode: MatchMode = MatchMode.VALUE
    dm_domain: str = ""
    dm_variables: tuple[str, ...] = ()
    change_status: str = ""

    @classmethod
    def from_result(
        cls,
        result: IssueMatchResult,
        *,
        dm_domain: str = "",
        dm_variables: tuple[str, ...] = (),
        change_status: str = "",
    ) -> IssueOpenRequest:
        rows = tuple(candidate.source_row for candidate in result.candidates)
        return cls(
            domain=result.issue.dataset,
            rule_id=result.issue.rule_id,
            issue_id=result.issue.issue_id,
            status=result.status,
            source_rows=rows,
            row_styles=tuple(
                CandidateRowStyle(candidate.source_row, candidate.status)
                for candidate in result.candidates
            ),
            expected_where=result.expected_where,
            applied_where=result.applied_where,
            where_text=result.applied_where or result.expected_where,
            match_mode=result.match_mode,
            dm_domain=dm_domain,
            dm_variables=dm_variables,
            change_status=change_status,
        )


@dataclass(frozen=True, slots=True)
class RuleOpenRequest:
    domain: str
    rule_id: str
    source_rows: tuple[object, ...]
    row_styles: tuple[CandidateRowStyle, ...]
    p21_issue_count: int = 0
    exact_record_count: int = 0
    review_record_count: int = 0
    selection_description: str = "Materialized P21 candidate selection"
    match_mode: MatchMode = MatchMode.VALUE
    dm_domain: str = ""
    dm_variables: tuple[str, ...] = ()
    change_status_summary: str = ""

    @classmethod
    def from_results(
        cls,
        domain: str,
        summary: RuleMatchSummary,
        results: tuple[IssueMatchResult, ...],
        *,
        dm_domain: str = "",
        dm_variables: tuple[str, ...] = (),
        change_status_summary: str = "",
    ) -> RuleOpenRequest:
        rows = tuple(
            candidate.source_row
            for result in results
            for candidate in result.candidates
        )
        styles = tuple(
            CandidateRowStyle(candidate.source_row, candidate.status)
            for result in results
            for candidate in result.candidates
        )
        return cls(
            domain=domain,
            rule_id=summary.rule_id,
            source_rows=rows,
            row_styles=styles,
            p21_issue_count=summary.p21_issue_count,
            exact_record_count=summary.current_exact_record_count,
            review_record_count=summary.current_review_record_count,
            selection_description=(
                "Materialized P21 candidate selection from Dataset + Variables + Values"
                if results and results[0].match_mode is MatchMode.RECORD
                else "Materialized P21 candidate selection"
            ),
            match_mode=(results[0].match_mode if results else MatchMode.VALUE),
            dm_domain=dm_domain,
            dm_variables=dm_variables,
            change_status_summary=change_status_summary,
        )


@dataclass(frozen=True, slots=True)
class ExportCandidateRow:
    source_row: object
    status: IssueStatus
    issue_id: str
    issue_sheet_row: int
    message: str = ""
    change_status: str = ""


@dataclass(frozen=True, slots=True)
class ExportRuleGroup:
    rule_id: str
    p21_issue_count: int
    rows: tuple[ExportCandidateRow, ...]


@dataclass(frozen=True, slots=True)
class ExportComparisonRow:
    change_status: str
    dataset: str
    rule_id: str
    variables: str
    values: str
    latest_record: str
    previous_record: str
    latest_message: str
    previous_message: str
    impact: str
    issue_type: str
    current_match_status: str = ""
    current_match_count: int = 0


@dataclass(frozen=True, slots=True)
class DomainExportRequest:
    domain: str
    report_name: str
    source_fingerprint: str
    rules: tuple[ExportRuleGroup, ...]
    match_mode: MatchMode = MatchMode.VALUE
    dm_domain: str = ""
    dm_variables: tuple[str, ...] = ()
    comparison_active: bool = False
    previous_report_name: str = ""
    previous_report_fingerprint: str = ""
    only_new: bool = False
    comparison_rows: tuple[ExportComparisonRow, ...] = ()

    @classmethod
    def from_results(
        cls,
        domain: str,
        report_name: str,
        source_fingerprint: str,
        grouped_results: tuple[tuple[str, tuple[IssueMatchResult, ...]], ...],
        match_mode: MatchMode = MatchMode.VALUE,
        *,
        dm_domain: str = "",
        dm_variables: tuple[str, ...] = (),
        change_statuses: dict[str, str] | None = None,
        comparison_entries: tuple[IssueComparisonEntry, ...] = (),
        previous_report_name: str = "",
        previous_report_fingerprint: str = "",
        only_new: bool = False,
    ) -> DomainExportRequest:
        rules = []
        for rule_id, results in grouped_results:
            rows = tuple(
                ExportCandidateRow(
                    source_row=candidate.source_row,
                    status=candidate.status,
                    issue_id=result.issue.issue_id,
                    issue_sheet_row=result.issue.sheet_row,
                    message=result.issue.message,
                    change_status=(change_statuses or {}).get(
                        result.issue.issue_id, ""
                    ),
                )
                for result in results
                for candidate in result.candidates
            )
            rules.append(ExportRuleGroup(rule_id, len(results), rows))
        results_by_issue = {
            result.issue.issue_id: result
            for _rule_id, results in grouped_results
            for result in results
        }
        comparison_rows = tuple(
            _comparison_export_row(entry, results_by_issue)
            for entry in comparison_entries
        )
        return cls(
            domain,
            report_name,
            source_fingerprint,
            tuple(rules),
            match_mode,
            dm_domain,
            dm_variables,
            bool(comparison_entries),
            previous_report_name,
            previous_report_fingerprint,
            only_new,
            comparison_rows,
        )


def _comparison_export_row(
    entry: IssueComparisonEntry,
    results_by_issue: dict[str, IssueMatchResult],
) -> ExportComparisonRow:
    issue = entry.effective_issue
    result = results_by_issue.get(issue.issue_id)
    return ExportComparisonRow(
        change_status=entry.change_status.value,
        dataset=issue.dataset,
        rule_id=issue.rule_id,
        variables=issue.variables,
        values=issue.values,
        latest_record=entry.latest_issue.record if entry.latest_issue else "",
        previous_record=entry.previous_issue.record if entry.previous_issue else "",
        latest_message=entry.latest_issue.message if entry.latest_issue else "",
        previous_message=(entry.previous_issue.message if entry.previous_issue else ""),
        impact=issue.impact,
        issue_type=issue.issue_type,
        current_match_status=result.status.value if result else "",
        current_match_count=result.current_match_count if result else 0,
    )
