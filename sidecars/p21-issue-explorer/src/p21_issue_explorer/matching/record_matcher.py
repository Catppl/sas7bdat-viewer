from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal, InvalidOperation

from p21_issue_explorer.integration import DatasetSnapshot
from p21_issue_explorer.models import (
    CandidateMatch,
    IssueMatchResult,
    IssueStatus,
    MatchMode,
    P21Issue,
)

from .matcher import MatchCancelled
from .value_alignment import (
    AlignmentError,
    VariableKind,
    align_values,
    classify_variables,
)
from .where_builder import combine_and, combine_or, where_condition


class RecordMatcher:
    """Match a P21 issue directly to the snapshot's one-based source row."""

    def match(
        self,
        issue: P21Issue,
        snapshot: DatasetSnapshot,
        *,
        cancelled: Callable[[], bool] | None = None,
    ) -> IssueMatchResult:
        if cancelled is not None and cancelled():
            raise MatchCancelled()
        if issue.dataset.casefold() != snapshot.manifest.domain.casefold():
            return self._cannot_evaluate(
                issue,
                f"Issue domain {issue.dataset!r} does not match snapshot domain "
                f"{snapshot.manifest.domain!r}.",
            )

        reference_where, reference_diagnostics = self._reference_where(issue, snapshot)
        try:
            source_row = self._parse_record(issue.record)
        except ValueError as error:
            return IssueMatchResult(
                issue=issue,
                status=IssueStatus.CANNOT_EVALUATE,
                expected_where=reference_where,
                diagnostics=(str(error), *reference_diagnostics),
                match_mode=MatchMode.RECORD,
            )

        if cancelled is not None and cancelled():
            raise MatchCancelled()
        if not snapshot.has_source_row(source_row):
            return IssueMatchResult(
                issue=issue,
                status=IssueStatus.NOT_FOUND,
                expected_where=reference_where,
                diagnostics=(
                    (
                        f"P21 Record {source_row} does not exist in the current "
                        f"{snapshot.manifest.domain} data."
                    ),
                    *reference_diagnostics,
                ),
                match_mode=MatchMode.RECORD,
            )

        return IssueMatchResult(
            issue=issue,
            status=IssueStatus.MATCHED_EXACT,
            candidates=(
                CandidateMatch(
                    source_row=source_row,
                    status=IssueStatus.MATCHED_EXACT,
                    paths=(),
                    applied_where="",
                ),
            ),
            expected_where=reference_where,
            diagnostics=reference_diagnostics,
            match_mode=MatchMode.RECORD,
        )

    @staticmethod
    def _parse_record(value: str) -> int:
        text = str(value).strip()
        if not text:
            raise ValueError("P21 Record is blank and cannot be used for Record Match.")
        try:
            number = Decimal(text)
        except InvalidOperation as error:
            raise ValueError(
                f"P21 Record {text!r} is not a positive integer."
            ) from error
        if (
            not number.is_finite()
            or number <= 0
            or number != number.to_integral_value()
        ):
            raise ValueError(f"P21 Record {text!r} is not a positive integer.")
        return int(number)

    @staticmethod
    def _reference_where(
        issue: P21Issue, snapshot: DatasetSnapshot
    ) -> tuple[str, tuple[str, ...]]:
        try:
            classified = classify_variables(issue.variables, snapshot)
            if classified.missing_local_variables:
                names = ", ".join(classified.missing_local_variables)
                return "", (
                    f"Reference WHERE unavailable: {names} is absent from current metadata.",
                )
            mappings = align_values(issue.values, classified.variables, snapshot)
            where = combine_or(
                combine_and(
                    where_condition(variable.name, expected, variable.sas_type)
                    for variable, expected in zip(
                        classified.variables, mapping.values, strict=True
                    )
                    if variable.kind is VariableKind.LOCAL
                    and variable.sas_type is not None
                )
                for mapping in mappings
            )
            if not where:
                return "", (
                    "Reference WHERE unavailable: the issue has no eligible local variables.",
                )
            return where, ()
        except AlignmentError as error:
            return "", (f"Reference WHERE unavailable: {error}",)

    @staticmethod
    def _cannot_evaluate(issue: P21Issue, reason: str) -> IssueMatchResult:
        return IssueMatchResult(
            issue=issue,
            status=IssueStatus.CANNOT_EVALUATE,
            diagnostics=(reason,),
            match_mode=MatchMode.RECORD,
        )
