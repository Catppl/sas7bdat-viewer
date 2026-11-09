from __future__ import annotations

import sqlite3
import tempfile
import unittest
import xml.etree.ElementTree as ET
from contextlib import closing
from pathlib import Path
from zipfile import ZipFile

from clinical_data_viewer.domain import DatasetHandle, DatasetMetadata, VariableMetadata
from clinical_data_viewer.integrations.p21.dm_enrichment import DMEnrichmentError
from clinical_data_viewer.integrations.p21.excel_export import (
    P21DomainExcelExporter,
    P21DomainExportSpec,
)
from clinical_data_viewer.integrations.p21.result_view import (
    P21ResultBuilder,
    P21ResultSpec,
)
from clinical_data_viewer.temp_manager import TempManager

_NS = {"x": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def _value(xml: ET.Element, cell_ref: str) -> str | None:
    cell = xml.find(f".//x:c[@r='{cell_ref}']", _NS)
    if cell is None:
        return None
    inline = cell.find("x:is/x:t", _NS)
    number = cell.find("x:v", _NS)
    return inline.text if inline is not None else number.text if number is not None else None


def _dataset(
    root: Path,
    directory_name: str,
    metadata: DatasetMetadata,
    rows: tuple[tuple[object, ...], ...],
) -> DatasetHandle:
    directory = root / directory_name
    directory.mkdir()
    database = directory / "dataset.sqlite"
    definitions = ", ".join(
        f'"{variable.name}" '
        f"{'REAL' if variable.kind == 'numeric' else 'TEXT'}"
        for variable in metadata.variables
    )
    with closing(sqlite3.connect(database)) as connection:
        connection.execute(
            f"CREATE TABLE dataset (_source_row INTEGER PRIMARY KEY, {definitions})"
        )
        connection.executemany(
            f"INSERT INTO dataset VALUES ({', '.join('?' for _ in range(len(metadata.variables) + 1))})",
            rows,
        )
        connection.commit()
    source_path = directory / f"{metadata.name}.sas7bdat"
    source_path.touch()
    return DatasetHandle(
        source_path,
        source_path,
        database,
        metadata,
        metadata.row_count,
        True,
    )


class P21DMEnrichmentTests(unittest.TestCase):
    def test_missing_dm_source_keeps_current_rows_and_blank_dm_column(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = _dataset(
                root,
                "ae",
                DatasetMetadata("AE", 1, (VariableMetadata("USUBJID"),)),
                ((1, "SUB-01"),),
            )
            result = P21ResultBuilder(TempManager(root / "temp")).build(
                source,
                P21ResultSpec("AE", "CT2002", (1,), (), dm_variables=("RFICDTC",)),
            )
            self.assertEqual(result.metadata.variables[-1].name, "DM_RFICDTC")
            with closing(sqlite3.connect(result.database_path)) as connection:
                self.assertEqual(
                    connection.execute("SELECT DM_RFICDTC FROM dataset").fetchone(),
                    (None,),
                )

    def test_result_view_left_joins_dm_without_deduplicating_source_rows(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = _dataset(
                root,
                "ae",
                DatasetMetadata(
                    "AE",
                    2,
                    (
                        VariableMetadata("USUBJID"),
                        VariableMetadata("AETERM"),
                    ),
                ),
                ((1, "SUB-01", "Headache"), (2, "SUB-02", "Nausea")),
            )
            dm_source = _dataset(
                root,
                "dm",
                DatasetMetadata(
                    "DM",
                    2,
                    (
                        VariableMetadata("USUBJID"),
                        VariableMetadata("RFICDTC"),
                        VariableMetadata("AGE", kind="numeric"),
                    ),
                ),
                ((1, "SUB-01", "2026-01-01", 31), (2, "SUB-02", "2026-01-02", 42)),
            )
            result = P21ResultBuilder(TempManager(root / "temp")).build(
                source,
                P21ResultSpec(
                    "AE",
                    "CT2002",
                    (2, 2, 1),
                    (),
                    dm_domain="DM",
                    dm_variables=("RFICDTC", "AGE"),
                ),
                dm_source=dm_source,
            )
            self.assertEqual(
                [variable.name for variable in result.metadata.variables],
                ["USUBJID", "AETERM", "DM_RFICDTC", "DM_AGE"],
            )
            with closing(sqlite3.connect(result.database_path)) as connection:
                rows = connection.execute(
                    "SELECT _source_row, USUBJID, DM_RFICDTC, DM_AGE "
                    "FROM dataset ORDER BY _source_row"
                ).fetchall()
            self.assertEqual(
                rows,
                [
                    (1, "SUB-02", "2026-01-02", 42.0),
                    (2, "SUB-02", "2026-01-02", 42.0),
                    (3, "SUB-01", "2026-01-01", 31.0),
                ],
            )

    def test_duplicate_dm_usubjid_is_rejected_instead_of_multiplying_rows(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = _dataset(
                root,
                "ae",
                DatasetMetadata("AE", 1, (VariableMetadata("USUBJID"),)),
                ((1, "SUB-01"),),
            )
            dm_source = _dataset(
                root,
                "dm",
                DatasetMetadata(
                    "DM", 2, (VariableMetadata("USUBJID"), VariableMetadata("RFICDTC"))
                ),
                ((1, "SUB-01", "2026-01-01"), (2, "SUB-01", "2026-01-02")),
            )
            with self.assertRaisesRegex(DMEnrichmentError, "duplicate USUBJID"):
                P21ResultBuilder(TempManager(root / "temp")).build(
                    source,
                    P21ResultSpec(
                        "AE", "CT2002", (1,), (), dm_variables=("RFICDTC",)
                    ),
                    dm_source=dm_source,
                )

    def test_excel_export_includes_dm_columns_on_each_rule_sheet(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = _dataset(
                root,
                "ae",
                DatasetMetadata(
                    "AE",
                    1,
                    (VariableMetadata("USUBJID"), VariableMetadata("AETERM")),
                ),
                ((1, "SUB-01", "Headache"),),
            )
            dm_source = _dataset(
                root,
                "dm",
                DatasetMetadata(
                    "DM", 1, (VariableMetadata("USUBJID"), VariableMetadata("RFICDTC"))
                ),
                ((1, "SUB-01", "2026-01-01"),),
            )
            spec = P21DomainExportSpec.from_payload(
                {
                    "domain": "AE",
                    "report_name": "report.xlsx",
                    "source_fingerprint": "source-fingerprint",
                    "dm_domain": "DM",
                    "dm_variables": ["RFICDTC"],
                    "rules": [
                        {
                            "rule_id": "CT2002",
                            "p21_issue_count": 1,
                            "rows": [
                                {
                                    "source_row": 1,
                                    "status": "Matched – Exact",
                                    "issue_id": "issue-1",
                                    "issue_sheet_row": 8,
                                }
                            ],
                        }
                    ],
                }
            )
            destination = root / "p21.xlsx"
            self.assertEqual(
                P21DomainExcelExporter().export(
                    source, spec, destination, dm_source=dm_source
                ),
                1,
            )
            with ZipFile(destination) as book:
                sheet = ET.fromstring(book.read("xl/worksheets/sheet3.xml"))
                self.assertEqual(_value(sheet, "C1"), "DM_RFICDTC")
                self.assertEqual(_value(sheet, "C2"), "2026-01-01")


if __name__ == "__main__":
    unittest.main()
