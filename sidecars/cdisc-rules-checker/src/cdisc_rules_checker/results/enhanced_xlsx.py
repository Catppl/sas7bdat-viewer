from __future__ import annotations

import shutil
import tempfile
from copy import copy
from pathlib import Path
from typing import TYPE_CHECKING

from openpyxl import load_workbook
from openpyxl.styles import Font

if TYPE_CHECKING:
    from openpyxl.workbook.workbook import Workbook
    from openpyxl.worksheet.worksheet import Worksheet

    from ..models import ValidationResult
    from ..rule_catalog import RuleCatalog, RuleCatalogEntry


SHEET_NAME = "SDTMIG Content"
TARGET_SHEETS = ("Rules Report", "Issue Summary", "Issue Details")
HEADERS = (
    "CORE ID",
    "SDTMIG Version",
    "Document",
    "Section",
    "Item",
    "Domain(s)",
    "Mapping",
    "Description",
    "Authorities",
    "Cited Guidance",
    "Rule Identifier",
    "Conditions",
    "Actions",
    "Reference",
    "Rules Revision",
    "Rules SHA-256",
)


def export_enhanced_xlsx(
    source: Path,
    destination: Path,
    *,
    result: ValidationResult,
    catalog: RuleCatalog,
) -> None:
    """Copy a native CORE workbook and add Viewer-only SDTMIG traceability."""

    source = source.resolve()
    destination = destination.resolve()
    if not source.is_file():
        raise FileNotFoundError(f"Native XLSX report was not found: {source}")
    if source == destination:
        raise ValueError(
            "Enhanced XLSX destination must differ from the native report."
        )

    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary_name: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            prefix=f".{destination.stem}-",
            suffix=destination.suffix,
            dir=destination.parent,
            delete=False,
        ) as temporary:
            temporary_name = temporary.name
        temporary_path = Path(temporary_name)
        shutil.copy2(source, temporary_path)
        workbook = load_workbook(temporary_path)
        try:
            if SHEET_NAME in workbook.sheetnames:
                del workbook[SHEET_NAME]
            content_sheet = workbook.create_sheet(SHEET_NAME)
            row_by_core_id = _write_catalog_sheet(
                content_sheet,
                result=result,
                catalog=catalog,
            )
            _add_core_links(workbook, row_by_core_id)
            workbook.save(temporary_path)
        finally:
            workbook.close()

        # Verify the saved artifact, not just the in-memory workbook. This
        # catches stale/partial output and makes the Enhanced XLSX contract
        # explicit for packaged Windows runs.
        verified = load_workbook(temporary_path, read_only=True)
        try:
            if SHEET_NAME not in verified.sheetnames:
                raise RuntimeError(
                    f"Enhanced workbook was saved without the {SHEET_NAME!r} sheet."
                )
        finally:
            verified.close()
        temporary_path.replace(destination)
    finally:
        if temporary_name is not None:
            Path(temporary_name).unlink(missing_ok=True)


def _write_catalog_sheet(
    sheet: Worksheet,
    *,
    result: ValidationResult,
    catalog: RuleCatalog,
) -> dict[str, int]:
    sheet.append(HEADERS)
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    sheet.freeze_panes = "A2"

    row_by_core_id: dict[str, int] = {}
    for outcome in result.outcomes:
        entries = catalog.lookup(
            outcome.core_id,
            standard_version=result.request.standard_version,
            rules_revision=result.rules_revision,
            rules_sha256=result.rules_sha256,
        )
        if not entries:
            row = _entry_row(
                None,
                core_id=outcome.core_id,
                standard_version=result.request.standard_version,
                rules_revision=result.rules_revision,
                rules_sha256=result.rules_sha256,
            )
            sheet.append(row)
            row_by_core_id.setdefault(outcome.core_id.casefold(), sheet.max_row)
            continue
        for entry in entries:
            sheet.append(_entry_row(entry))
            row_by_core_id.setdefault(entry.core_id.casefold(), sheet.max_row)
    sheet.auto_filter.ref = f"A1:P{sheet.max_row}"

    widths = {
        "A": 18,
        "B": 16,
        "C": 20,
        "D": 18,
        "E": 22,
        "F": 18,
        "G": 14,
        "H": 48,
        "I": 34,
        "J": 60,
        "K": 20,
        "L": 48,
        "M": 48,
        "N": 60,
        "O": 38,
        "P": 70,
    }
    for column, width in widths.items():
        sheet.column_dimensions[column].width = width
    return row_by_core_id


def _entry_row(
    entry: RuleCatalogEntry | None,
    *,
    core_id: str = "",
    standard_version: str = "",
    rules_revision: str = "",
    rules_sha256: str = "",
) -> tuple[str, ...]:
    if entry is None:
        return (
            core_id,
            standard_version,
            "",
            "",
            "",
            "",
            "NOT MAPPED",
            "",
            "",
            "",
            "",
            "",
            "",
            "",
            rules_revision,
            rules_sha256,
        )
    return (
        entry.core_id,
        entry.standard_version,
        entry.document,
        entry.section,
        entry.item,
        _display(entry.domains),
        entry.mapping_status,
        entry.description,
        _display(entry.authorities),
        entry.cited_guidance,
        entry.rule_identifier,
        _display(entry.conditions),
        _display(entry.actions),
        _display(entry.reference),
        entry.rules_revision,
        entry.rules_sha256,
    )


def _display(value: object) -> str:
    if value in (None, "", [], {}, ()):
        return ""
    if isinstance(value, (dict, list, tuple)):
        import json

        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    return str(value)


def _add_core_links(workbook: Workbook, row_by_core_id: dict[str, int]) -> None:
    for target_name in TARGET_SHEETS:
        sheet = _find_sheet(workbook, target_name)
        if sheet is None:
            continue
        header = _find_core_header(sheet)
        if header is None:
            continue
        header_row, core_column = header
        for row in range(header_row + 1, sheet.max_row + 1):
            cell = sheet.cell(row=row, column=core_column)
            core_id = str(cell.value or "").strip()
            target_row = row_by_core_id.get(core_id.casefold())
            if target_row is None:
                continue
            cell.hyperlink = f"#'{SHEET_NAME}'!A{target_row}"
            font = copy(cell.font)
            font.color = "0563C1"
            font.underline = "single"
            cell.font = font


def _find_sheet(workbook: Workbook, name: str) -> Worksheet | None:
    wanted = name.casefold()
    return next(
        (sheet for sheet in workbook.worksheets if sheet.title.casefold() == wanted),
        None,
    )


def _find_core_header(sheet: Worksheet) -> tuple[int, int] | None:
    for row in sheet.iter_rows(min_row=1, max_row=min(sheet.max_row, 30)):
        for cell in row:
            if _normalize_header(cell.value) == "coreid":
                return cell.row, cell.column
    return None


def _normalize_header(value: object) -> str:
    return "".join(
        character for character in str(value or "").casefold() if character.isalnum()
    )
