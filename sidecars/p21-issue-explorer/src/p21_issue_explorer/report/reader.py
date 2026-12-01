from __future__ import annotations

import hashlib
from datetime import date, datetime
from pathlib import Path
from typing import Any
from zipfile import BadZipFile

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter
from openpyxl.utils.exceptions import InvalidFileException

from ..models import P21ImportDiagnostics, P21Issue, P21Report
from .header_detection import REQUIRED_COLUMNS, HeaderMatch, normalize_header

ISSUE_DETAILS_SHEET = "Issue Details"
COUNT_EXCEPTION_RULE_IDS = frozenset({"SD1344"})
ISSUE_DETAILS_HEADER_ROW = 6
ISSUE_DETAILS_FIRST_COLUMN = 2
ISSUE_DETAILS_COLUMN_INDEXES = {
    name: index for index, name in enumerate(REQUIRED_COLUMNS, start=1)
}


class P21ReportError(RuntimeError):
    """Base class for user-facing report import errors."""


class MissingWorksheetError(P21ReportError):
    pass


class WorkbookReadError(P21ReportError):
    pass


class FixedLayoutError(P21ReportError):
    pass


class P21ReportReader:
    def read(self, source_path: str | Path) -> P21Report:
        path = Path(source_path).expanduser().resolve()
        if not path.is_file():
            raise WorkbookReadError(f"P21 report does not exist: {path.name}")

        fingerprint = _sha256(path)
        workbook = None
        try:
            workbook = load_workbook(
                filename=path,
                read_only=True,
                data_only=True,
                keep_links=False,
            )
            worksheet = _find_issue_details_worksheet(workbook)
            # Some P21 workbooks declare a used range that ends at the header
            # even though issue rows exist later in the worksheet XML. In
            # read-only mode openpyxl trusts that metadata and would otherwise
            # stop before the first issue row.
            worksheet.reset_dimensions()
            header = _fixed_issue_details_header(worksheet)
            return self._read_issues(
                path, fingerprint, worksheet, header, worksheet.title
            )
        except (MissingWorksheetError, FixedLayoutError):
            raise
        except (BadZipFile, InvalidFileException, OSError, ValueError) as exc:
            raise WorkbookReadError(f"Unable to read P21 report: {exc}") from exc
        finally:
            if workbook is not None:
                workbook.close()

    def _read_issues(
        self, path, fingerprint, worksheet, header, worksheet_name: str
    ) -> P21Report:
        issues: list[P21Issue] = []
        scanned_data_rows = 0
        blank_rows = 0
        ignored_count_present_rows = 0
        ignored_record_blank_rows = 0

        for row_number, row in enumerate(
            worksheet.iter_rows(
                min_row=header.row_number + 1,
                max_col=ISSUE_DETAILS_FIRST_COLUMN + len(REQUIRED_COLUMNS) - 1,
                values_only=True,
            ),
            start=header.row_number + 1,
        ):
            if _row_is_blank(row):
                blank_rows += 1
                continue
            scanned_data_rows += 1
            values = {
                name: _value_at(row, index)
                for name, index in header.column_indexes.items()
            }
            rule_id = _text(values["Rule ID"]).strip()
            count_exception = rule_id.casefold() in {
                item.casefold() for item in COUNT_EXCEPTION_RULE_IDS
            }
            if not _is_blank(values["Count"]) and not count_exception:
                ignored_count_present_rows += 1
                continue
            if _is_blank(values["Record"]):
                ignored_record_blank_rows += 1
                continue

            issues.append(
                P21Issue(
                    issue_id=f"{fingerprint}:{row_number}",
                    sheet_row=row_number,
                    dataset=_text(values["Dataset"]).strip(),
                    record=_text(values["Record"]).strip(),
                    count=_text(values["Count"]).strip(),
                    variables=_text(values["Variables"]).strip(),
                    values=_text(values["Values"]),
                    rule_id=rule_id,
                    message=_text(values["Message"]).strip(),
                    impact=_text(values["Impact"]).strip(),
                    issue_type=_text(values["Type"]).strip(),
                )
            )

        domains = tuple(
            sorted(
                {issue.dataset for issue in issues if issue.dataset},
                key=str.casefold,
            )
        )
        diagnostics = P21ImportDiagnostics(
            header_row=header.row_number,
            scanned_data_rows=scanned_data_rows,
            blank_rows=blank_rows,
            eligible_issue_rows=len(issues),
            ignored_count_present_rows=ignored_count_present_rows,
            ignored_record_blank_rows=ignored_record_blank_rows,
        )
        return P21Report(
            source_path=path,
            fingerprint=fingerprint,
            worksheet_name=worksheet_name,
            issues=tuple(issues),
            diagnostics=diagnostics,
            domains=domains,
        )


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _find_issue_details_worksheet(workbook):
    """Resolve the logical Issue Details sheet without relying on tab order."""

    expected = _normalize_worksheet_name(ISSUE_DETAILS_SHEET)
    matches = [
        worksheet
        for worksheet in workbook.worksheets
        if _normalize_worksheet_name(worksheet.title) == expected
    ]
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        names = ", ".join(worksheet.title for worksheet in matches)
        raise MissingWorksheetError(
            f'Multiple worksheets match "{ISSUE_DETAILS_SHEET}": {names}.'
        )
    available = ", ".join(workbook.sheetnames) or "none"
    raise MissingWorksheetError(
        f'Worksheet "{ISSUE_DETAILS_SHEET}" was not found. '
        f"Available worksheets: {available}."
    )


def _fixed_issue_details_header(worksheet) -> HeaderMatch:
    expected = tuple(REQUIRED_COLUMNS)
    actual = next(
        worksheet.iter_rows(
            min_row=ISSUE_DETAILS_HEADER_ROW,
            max_row=ISSUE_DETAILS_HEADER_ROW,
            min_col=ISSUE_DETAILS_FIRST_COLUMN,
            max_col=ISSUE_DETAILS_FIRST_COLUMN + len(expected) - 1,
            values_only=True,
        ),
        (),
    )
    normalized_expected = tuple(normalize_header(value) for value in expected)
    normalized_actual = tuple(normalize_header(value) for value in actual)
    if normalized_actual != normalized_expected:
        mismatches = []
        for offset, expected_name in enumerate(expected):
            column = ISSUE_DETAILS_FIRST_COLUMN + offset
            actual_value = actual[offset] if offset < len(actual) else None
            if normalize_header(actual_value) != normalize_header(expected_name):
                cell = f"{get_column_letter(column)}{ISSUE_DETAILS_HEADER_ROW}"
                mismatches.append(
                    f"{cell} expected {expected_name!r}, found {actual_value!r}"
                )
        raise FixedLayoutError(
            'Worksheet "Issue Details" does not match the fixed P21 layout: '
            + "; ".join(mismatches)
        )
    return HeaderMatch(
        ISSUE_DETAILS_HEADER_ROW,
        dict(ISSUE_DETAILS_COLUMN_INDEXES),
    )


def _normalize_worksheet_name(value: Any) -> str:
    return str(value).replace("\xa0", " ").strip().casefold()


def _row_is_blank(row: tuple[Any, ...]) -> bool:
    return all(_is_blank(value) for value in row)


def _is_blank(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _value_at(row: tuple[Any, ...], index: int) -> Any:
    return row[index] if index < len(row) else None


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)
