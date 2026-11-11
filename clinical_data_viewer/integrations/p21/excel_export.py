from __future__ import annotations

import os
import re
import sqlite3
import tempfile
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import xlsxwriter

from ...domain import DatasetHandle
from ...excel_exporter import EXCEL_MAX_ROWS, _temporal
from ...filter_engine import quote_identifier
from ...sas_value_formatter import temporal_kind_for_metadata
from .dm_enrichment import (
    attached_dm_database,
    build_dm_plan,
    dm_join_clause,
    dm_select_columns,
)

_INVALID_SHEET_CHARACTERS = re.compile(r"[\\/?*\[\]:]")
_METADATA_COLUMNS = (
    "_P21_RECORD",
    "_P21_RULE_ID",
    "_P21_MATCH_STATUS",
    "_P21_ISSUE_ID",
    "_P21_SHEET_ROW",
    "_P21_MESSAGE",
)
_CHANGE_STATUS_COLUMN = "_P21_CHANGE_STATUS"
_CHANGE_STATUSES = {"NEW", "EXISTING", "REMOVED"}


@dataclass(frozen=True, slots=True)
class P21ExportRow:
    source_row: int
    status: str
    issue_id: str
    issue_sheet_row: int
    message: str = ""
    change_status: str = ""


@dataclass(frozen=True, slots=True)
class P21ComparisonRow:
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
class P21RuleExport:
    rule_id: str
    p21_issue_count: int
    rows: tuple[P21ExportRow, ...]


@dataclass(frozen=True, slots=True)
class P21DomainExportSpec:
    domain: str
    report_name: str
    source_fingerprint: str
    rules: tuple[P21RuleExport, ...]
    match_mode: str = "Value Match"
    dm_domain: str = ""
    dm_variables: tuple[str, ...] = ()
    comparison_active: bool = False
    previous_report_name: str = ""
    previous_report_fingerprint: str = ""
    only_new: bool = False
    comparison_rows: tuple[P21ComparisonRow, ...] = ()

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> P21DomainExportSpec:
        domain = payload.get("domain")
        report_name = payload.get("report_name", "")
        source_fingerprint = payload.get("source_fingerprint")
        match_mode = payload.get("match_mode", "Value Match")
        dm_domain = payload.get("dm_domain", "")
        raw_dm_variables = payload.get("dm_variables", [])
        comparison_active = payload.get("comparison_active", False)
        previous_report_name = payload.get("previous_report_name", "")
        previous_report_fingerprint = payload.get("previous_report_fingerprint", "")
        only_new = payload.get("only_new", False)
        raw_comparison_rows = payload.get("comparison_rows", [])
        raw_rules = payload.get("rules")
        if not isinstance(domain, str) or not domain.strip():
            raise ValueError("P21 export requires a domain.")
        if (
            not isinstance(report_name, str)
            or not isinstance(source_fingerprint, str)
            or not source_fingerprint
            or match_mode not in {"Value Match", "Record Match"}
            or not isinstance(raw_rules, list)
            or not isinstance(dm_domain, str)
            or not isinstance(raw_dm_variables, list)
            or not all(isinstance(item, str) for item in raw_dm_variables)
            or not isinstance(comparison_active, bool)
            or not isinstance(previous_report_name, str)
            or not isinstance(previous_report_fingerprint, str)
            or not isinstance(only_new, bool)
            or not isinstance(raw_comparison_rows, list)
        ):
            raise TypeError("P21 export report name or rules are invalid.")
        if comparison_active and (
            not previous_report_name.strip() or not previous_report_fingerprint.strip()
        ):
            raise ValueError("P21 comparison export requires previous report metadata.")
        comparison_rows = tuple(
            _comparison_row_from_payload(row) for row in raw_comparison_rows
        )
        if not comparison_active and comparison_rows:
            raise ValueError("P21 comparison rows require an active comparison export.")
        rules: list[P21RuleExport] = []
        for raw_rule in raw_rules:
            if not isinstance(raw_rule, dict):
                raise TypeError("P21 export rules must be objects.")
            rule_id = raw_rule.get("rule_id")
            issue_count = raw_rule.get("p21_issue_count")
            raw_rows = raw_rule.get("rows")
            if (
                not isinstance(rule_id, str)
                or not rule_id.strip()
                or not isinstance(issue_count, int)
                or issue_count < 0
                or not isinstance(raw_rows, list)
            ):
                raise ValueError("P21 export rule metadata is invalid.")
            rows: list[P21ExportRow] = []
            for raw_row in raw_rows:
                if not isinstance(raw_row, dict):
                    raise TypeError("P21 export rows must be objects.")
                try:
                    source_row = int(raw_row["source_row"])
                    issue_sheet_row = int(raw_row["issue_sheet_row"])
                except (KeyError, TypeError, ValueError) as error:
                    raise ValueError(
                        "P21 export row identifiers are invalid."
                    ) from error
                status = raw_row.get("status")
                issue_id = raw_row.get("issue_id")
                message = raw_row.get("message", "")
                change_status = raw_row.get("change_status", "")
                if (
                    source_row < 1
                    or issue_sheet_row < 1
                    or not isinstance(status, str)
                    or not isinstance(issue_id, str)
                    or not isinstance(message, str)
                    or not isinstance(change_status, str)
                    or (comparison_active and change_status not in _CHANGE_STATUSES)
                ):
                    raise ValueError("P21 export row metadata is invalid.")
                rows.append(
                    P21ExportRow(
                        source_row,
                        status,
                        issue_id,
                        issue_sheet_row,
                        message,
                        change_status,
                    )
                )
            rules.append(P21RuleExport(rule_id, issue_count, tuple(rows)))
        return cls(
            domain.strip(),
            report_name,
            source_fingerprint,
            tuple(rules),
            match_mode,
            dm_domain.strip(),
            tuple(item.strip() for item in raw_dm_variables if item.strip()),
            comparison_active,
            previous_report_name,
            previous_report_fingerprint,
            only_new,
            comparison_rows,
        )


def _comparison_row_from_payload(raw_row: Any) -> P21ComparisonRow:
    if not isinstance(raw_row, dict):
        raise TypeError("P21 comparison rows must be objects.")
    text_fields = (
        "change_status",
        "dataset",
        "rule_id",
        "variables",
        "values",
        "latest_record",
        "previous_record",
        "latest_message",
        "previous_message",
        "impact",
        "issue_type",
        "current_match_status",
    )
    values = {name: raw_row.get(name, "") for name in text_fields}
    match_count = raw_row.get("current_match_count", 0)
    if (
        not all(isinstance(value, str) for value in values.values())
        or values["change_status"] not in _CHANGE_STATUSES
        or not values["dataset"].strip()
        or not values["rule_id"].strip()
        or not isinstance(match_count, int)
        or match_count < 0
    ):
        raise ValueError("P21 comparison row metadata is invalid.")
    return P21ComparisonRow(**values, current_match_count=match_count)


class P21DomainExcelExporter:
    def export(
        self,
        source: DatasetHandle,
        spec: P21DomainExportSpec,
        destination: Path,
        *,
        dm_source: DatasetHandle | None = None,
        progress: Callable[[str], None] | None = None,
        cancelled: Callable[[], bool] | None = None,
    ) -> int:
        variables = source.metadata.variables
        dm_plan = build_dm_plan(source, dm_source, spec.dm_variables)
        output_variables = variables + tuple(
            variable.metadata for variable in dm_plan.variables
        )
        metadata_columns = _metadata_columns(spec)
        if len(output_variables) + len(metadata_columns) > 16_384:
            raise ValueError("P21 Excel export exceeds Excel's column limit.")
        notify = progress or (lambda _message: None)
        descriptor, temporary_name = tempfile.mkstemp(
            prefix=f".{destination.stem}-",
            suffix=".part.xlsx",
            dir=destination.parent,
        )
        os.close(descriptor)
        temporary = Path(temporary_name)
        exported = 0
        try:
            with (
                closing(
                    sqlite3.connect(
                        source.database_path.resolve().as_uri() + "?mode=ro", uri=True
                    )
                ) as connection,
                attached_dm_database(connection, dm_source, dm_plan),
            ):
                connection.execute(
                    "CREATE TEMP TABLE p21_export_selection ("
                    "ordinal INTEGER PRIMARY KEY, source_row INTEGER NOT NULL, "
                    "status TEXT NOT NULL, issue_id TEXT NOT NULL, "
                    "issue_sheet_row INTEGER NOT NULL, message TEXT NOT NULL, "
                    "change_status TEXT NOT NULL)"
                )
                with xlsxwriter.Workbook(
                    str(temporary),
                    {
                        "constant_memory": True,
                        "strings_to_formulas": False,
                        "strings_to_urls": False,
                    },
                ) as book:
                    formats = _formats(book)
                    plans = _sheet_plans(spec.rules, spec.comparison_active)
                    if spec.comparison_active:
                        _write_comparison_sheet(
                            book, spec.comparison_rows, formats["title"]
                        )
                    _write_summary(book, spec, plans, formats["title"])
                    _write_export_info(
                        book,
                        source,
                        spec,
                        formats["title"],
                        sum(len(r.rows) for r in spec.rules),
                    )
                    select_columns = [
                        f"source.{quote_identifier(variable.name)}"
                        for variable in variables
                    ]
                    select_columns.extend(dm_select_columns(dm_plan))
                    select = ", ".join(select_columns)
                    for rule, chunks in plans:
                        for sheet_name, rows in chunks:
                            if cancelled is not None and cancelled():
                                raise RuntimeError("P21 Excel export cancelled.")
                            connection.execute("DELETE FROM p21_export_selection")
                            connection.executemany(
                                "INSERT INTO p21_export_selection "
                                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                                (
                                    (
                                        ordinal,
                                        row.source_row,
                                        row.status,
                                        row.issue_id,
                                        row.issue_sheet_row,
                                        row.message,
                                        row.change_status,
                                    )
                                    for ordinal, row in enumerate(rows, start=1)
                                ),
                            )
                            cursor = connection.execute(
                                f"SELECT {select}, selection.source_row, "
                                "selection.status, selection.issue_id, "
                                "selection.issue_sheet_row, selection.message, "
                                "selection.change_status "
                                "FROM p21_export_selection AS selection "
                                "INNER JOIN dataset AS source "
                                "ON source._source_row = selection.source_row "
                                f"{dm_join_clause(dm_plan)} "
                                "ORDER BY selection.ordinal"
                            )
                            written = _write_rule_sheet(
                                book,
                                sheet_name,
                                rule.rule_id,
                                output_variables,
                                cursor,
                                formats,
                                cancelled,
                                comparison_active=spec.comparison_active,
                            )
                            cursor.close()
                            if written != len(rows):
                                raise RuntimeError(
                                    f"Current {spec.domain} data changed during export; "
                                    f"expected {len(rows):,} rows for {rule.rule_id} but "
                                    f"found {written:,}."
                                )
                            exported += written
                            notify(
                                f"Exporting P21 Excel… {exported:,} rows "
                                f"({rule.rule_id})"
                            )
            os.replace(temporary, destination)
            return exported
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise


def _formats(book: xlsxwriter.Workbook) -> dict[str, Any]:
    fills = {"exact": "#DFF3E5", "review": "#FFF2B2"}
    result: dict[str, Any] = {
        "title": book.add_format({"bold": True, "bg_color": "#DCEAF6"}),
        "exact": book.add_format({"bg_color": fills["exact"]}),
        "review": book.add_format({"bg_color": fills["review"]}),
    }
    for status, fill in fills.items():
        for kind, number_format in {
            "date": "yyyy-mm-dd",
            "datetime": "yyyy-mm-dd hh:mm:ss",
            "time": "hh:mm:ss",
        }.items():
            result[f"{status}_{kind}"] = book.add_format(
                {"bg_color": fill, "num_format": number_format}
            )
    return result


def _sheet_plans(
    rules: tuple[P21RuleExport, ...],
    comparison_active: bool = False,
) -> list[tuple[P21RuleExport, list[tuple[str, tuple[P21ExportRow, ...]]]]]:
    used = {"export summary", "export info"}
    if comparison_active:
        used.add("issue comparison")
    plans = []
    limit = EXCEL_MAX_ROWS - 1
    for rule in rules:
        chunks = []
        for offset in range(0, len(rule.rows), limit):
            rows = rule.rows[offset : offset + limit]
            part = offset // limit + 1 if len(rule.rows) > limit else None
            chunks.append((_sheet_name(rule.rule_id, len(rows), used, part=part), rows))
        plans.append((rule, chunks))
    return plans


def _metadata_columns(spec: P21DomainExportSpec) -> tuple[str, ...]:
    if spec.comparison_active:
        return (*_METADATA_COLUMNS, _CHANGE_STATUS_COLUMN)
    return _METADATA_COLUMNS


def _write_comparison_sheet(
    book: xlsxwriter.Workbook,
    rows: tuple[P21ComparisonRow, ...],
    title,
) -> None:
    sheet = book.add_worksheet("Issue Comparison")
    headers = (
        _CHANGE_STATUS_COLUMN,
        "Dataset",
        "Rule ID",
        "Variables",
        "Values",
        "Latest Record",
        "Previous Record",
        "Latest Message",
        "Previous Message",
        "Impact",
        "Type",
        "Current Match Status",
        "Current Match Count",
    )
    for column, header in enumerate(headers):
        sheet.write_string(0, column, header, title)
    for row_index, row in enumerate(rows, start=1):
        values = (
            row.change_status,
            row.dataset,
            row.rule_id,
            row.variables,
            row.values,
            row.latest_record,
            row.previous_record,
            row.latest_message,
            row.previous_message,
            row.impact,
            row.issue_type,
            row.current_match_status,
            row.current_match_count,
        )
        for column, value in enumerate(values):
            sheet.write(row_index, column, value)
    sheet.freeze_panes(1, 0)
    sheet.autofilter(0, 0, len(rows), len(headers) - 1)
    for column, width in enumerate(
        (18, 12, 20, 34, 44, 16, 18, 48, 48, 12, 14, 28, 20)
    ):
        sheet.set_column(column, column, width)


def _sheet_name(
    rule_id: str,
    row_count: int,
    used: set[str],
    *,
    part: int | None = None,
) -> str:
    cleaned = _INVALID_SHEET_CHARACTERS.sub("_", rule_id).strip(" '") or "Rule"
    part_suffix = f"-{part}" if part is not None else ""
    count_suffix = f" ({row_count})"
    collision = 1
    while True:
        collision_suffix = "" if collision == 1 else f"~{collision}"
        available = 31 - len(part_suffix + collision_suffix + count_suffix)
        candidate = (
            cleaned[: max(1, available)] + part_suffix + collision_suffix + count_suffix
        )
        key = candidate.casefold()
        if key not in used:
            used.add(key)
            return candidate
        collision += 1


def _write_summary(
    book: xlsxwriter.Workbook,
    spec: P21DomainExportSpec,
    plans: list[tuple[P21RuleExport, list[tuple[str, tuple[P21ExportRow, ...]]]]],
    title,
) -> None:
    sheet = book.add_worksheet("Export Summary")
    headers = (
        (
            "Rule ID",
            "P21 Issue Count",
            "New Issue Count",
            "Existing Issue Count",
            "Removed Issue Count",
            "Exact Export Rows",
            "Review Export Rows",
            "Total Export Rows",
            "Worksheets",
        )
        if spec.comparison_active
        else (
            "Rule ID",
            "P21 Issue Count",
            "Exact Export Rows",
            "Review Export Rows",
            "Total Export Rows",
            "Worksheets",
        )
    )
    for column, header in enumerate(headers):
        sheet.write_string(0, column, header, title)
    planned = {rule.rule_id: (rule, chunks) for rule, chunks in plans}
    rule_ids = (
        sorted(
            {
                *planned,
                *(row.rule_id for row in spec.comparison_rows),
            },
            key=str.casefold,
        )
        if spec.comparison_active
        else [rule.rule_id for rule, _chunks in plans]
    )
    for row_index, rule_id in enumerate(rule_ids, start=1):
        rule, chunks = planned.get(rule_id, (P21RuleExport(rule_id, 0, ()), []))
        exact = sum("Exact" in row.status for row in rule.rows)
        review = len(rule.rows) - exact
        status_counts = {
            status: sum(
                row.rule_id == rule_id and row.change_status == status
                for row in spec.comparison_rows
            )
            for status in _CHANGE_STATUSES
        }
        values = (
            (
                rule.rule_id,
                rule.p21_issue_count,
                status_counts["NEW"],
                status_counts["EXISTING"],
                status_counts["REMOVED"],
                exact,
                review,
                len(rule.rows),
                ", ".join(name for name, _rows in chunks),
            )
            if spec.comparison_active
            else (
                rule.rule_id,
                rule.p21_issue_count,
                exact,
                review,
                len(rule.rows),
                ", ".join(name for name, _rows in chunks),
            )
        )
        for column, value in enumerate(values):
            sheet.write(row_index, column, value)
    sheet.freeze_panes(1, 0)
    sheet.autofilter(0, 0, len(rule_ids), len(headers) - 1)
    widths = (
        (28, 18, 18, 22, 21, 18, 20, 18, 48)
        if spec.comparison_active
        else (28, 18, 18, 20, 18, 48)
    )
    for column, width in enumerate(widths):
        sheet.set_column(column, column, width)


def _write_export_info(
    book: xlsxwriter.Workbook,
    source: DatasetHandle,
    spec: P21DomainExportSpec,
    title,
    row_count: int,
) -> None:
    sheet = book.add_worksheet("Export Info")
    values = [
        ("Domain", spec.domain),
        (
            "Latest P21 Report" if spec.comparison_active else "P21 Report",
            spec.report_name,
        ),
        ("Current Dataset", source.metadata.name),
        ("Source", source.display_source or str(source.source_path)),
        ("Exported At", datetime.now().astimezone().isoformat(timespec="seconds")),
        ("Export Rows", row_count),
        ("Match Mode", spec.match_mode),
        ("Duplicate Policy", "Preserved per P21 issue and matched current record"),
        ("DM Domain", spec.dm_domain or "Not selected"),
        ("DM Variables", ", ".join(spec.dm_variables) or "None"),
    ]
    if spec.comparison_active:
        values.extend(
            (
                ("Previous P21 Report", spec.previous_report_name),
                ("Comparison Active", "Yes"),
                ("Only New Filter", "Yes" if spec.only_new else "No"),
                (
                    "Comparison Identity",
                    "Dataset + Rule ID + Variables + Values",
                ),
                (
                    "Change Status",
                    (
                        "NEW=latest only; EXISTING=both; "
                        "REMOVED=previous only, possibly resolved"
                    ),
                ),
            )
        )
    for row_index, (label, value) in enumerate(values):
        sheet.write_string(row_index, 0, label, title)
        sheet.write(row_index, 1, value)
    sheet.set_column(0, 0, 22)
    sheet.set_column(1, 1, 80)


def _write_rule_sheet(
    book: xlsxwriter.Workbook,
    sheet_name: str,
    rule_id: str,
    variables,
    cursor,
    formats: dict[str, Any],
    cancelled: Callable[[], bool] | None,
    *,
    comparison_active: bool = False,
) -> int:
    sheet = book.add_worksheet(sheet_name)
    metadata_columns = (
        (*_METADATA_COLUMNS, _CHANGE_STATUS_COLUMN)
        if comparison_active
        else _METADATA_COLUMNS
    )
    headers = [variable.name for variable in variables] + list(metadata_columns)
    widths = [len(name) for name in headers]
    for column, header in enumerate(headers):
        sheet.write_string(0, column, header, formats["title"])
    written = 0
    while batch := cursor.fetchmany(2_000):
        if cancelled is not None and cancelled():
            raise RuntimeError("P21 Excel export cancelled.")
        for record in batch:
            written += 1
            values = record[: len(variables)]
            (
                source_row,
                status,
                issue_id,
                issue_sheet_row,
                message,
                change_status,
            ) = record[len(variables) :]
            style_name = "exact" if "Exact" in status else "review"
            base_format = formats[style_name]
            for column, (variable, value) in enumerate(
                zip(variables, values, strict=True)
            ):
                temporal = _temporal(value, variable)
                if temporal is not None:
                    kind = temporal_kind_for_metadata(variable)
                    sheet.write_datetime(
                        written,
                        column,
                        temporal,
                        formats[f"{style_name}_{kind}"],
                    )
                    display = str(temporal)
                elif isinstance(value, str):
                    if len(value) > 32_767:
                        raise ValueError(
                            f"Text in {variable.name} exceeds Excel's cell limit."
                        )
                    sheet.write_string(written, column, value, base_format)
                    display = value
                else:
                    sheet.write(written, column, value, base_format)
                    display = "" if value is None else str(value)
                widths[column] = min(70, max(widths[column], len(display)))
            if len(message) > 32_767:
                raise ValueError("P21 Message exceeds Excel's cell limit.")
            metadata = (
                source_row,
                rule_id,
                status,
                issue_id,
                issue_sheet_row,
                message,
            )
            if comparison_active:
                metadata = (*metadata, change_status)
            for offset, value in enumerate(metadata, start=len(variables)):
                sheet.write(written, offset, value, base_format)
                widths[offset] = min(70, max(widths[offset], len(str(value))))
    sheet.freeze_panes(1, 0)
    sheet.autofilter(0, 0, written, len(headers) - 1)
    for column, width in enumerate(widths):
        sheet.set_column(column, column, min(72, max(12, width + 2)))
    return written
