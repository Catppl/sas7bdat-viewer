from __future__ import annotations

import json
import shutil
import zipfile
from collections import Counter
from pathlib import Path
from zipfile import BadZipFile

from openpyxl.utils.exceptions import InvalidFileException
from PySide6.QtCore import Qt, Signal, Slot
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..models import RuleOutcome, RuleStatus, ValidationIssue, ValidationResult
from ..results import export_enhanced_xlsx
from ..rule_catalog import RuleCatalog, RuleCatalogEntry

DETAIL_PAGE_SIZE = 500
MESSAGE_COLUMN_WIDTH = 420


class ResultExplorer(QWidget):
    record_location_requested = Signal(str, str, int, str, str, str)

    def __init__(
        self,
        *,
        rule_catalog: RuleCatalog | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.result: ValidationResult | None = None
        self.rule_catalog = rule_catalog or RuleCatalog.empty(
            "No local rule catalog was configured."
        )
        self._catalog_selected_core_id = ""
        self._catalog_entries: list[RuleCatalogEntry | None] = []
        self._detail_rows: list[tuple[RuleOutcome, ValidationIssue]] = []
        self._detail_page = 0

        layout = QVBoxLayout(self)
        filter_row = QHBoxLayout()
        self.status_filter = QComboBox()
        self.status_filter.addItem("All statuses", "")
        for status in RuleStatus:
            self.status_filter.addItem(status.value, status.value)
        self.domain_filter = QLineEdit()
        self.domain_filter.setPlaceholderText("Dataset / Domain")
        self.core_filter = QLineEdit()
        self.core_filter.setPlaceholderText("CORE ID")
        self.text_filter = QLineEdit()
        self.text_filter.setPlaceholderText("Message, reason, subject or value")
        clear_button = QPushButton("Clear Filters")
        clear_button.clicked.connect(self.clear_filters)
        filter_row.addWidget(self.status_filter)
        filter_row.addWidget(self.domain_filter)
        filter_row.addWidget(self.core_filter)
        filter_row.addWidget(self.text_filter, 1)
        filter_row.addWidget(clear_button)
        layout.addLayout(filter_row)

        metadata_row = QHBoxLayout()
        self.metadata_toggle = QToolButton()
        self.metadata_toggle.setText("Run Metadata")
        self.metadata_toggle.setCheckable(True)
        self.metadata_toggle.setChecked(False)
        self.metadata_toggle.toggled.connect(self._set_metadata_visible)
        metadata_row.addWidget(self.metadata_toggle)
        metadata_row.addStretch(1)
        layout.addLayout(metadata_row)

        self.metadata = QPlainTextEdit()
        self.metadata.setReadOnly(True)
        self.metadata.setMaximumHeight(112)
        self.metadata.setPlaceholderText("Run metadata will appear after validation.")
        self.metadata.setVisible(False)
        layout.addWidget(self.metadata)

        self.result_tabs = QTabWidget()
        self.rules_table = self._table(
            ["CORE ID", "Status", "Domain", "Message", "Skip reason", "Issues"]
        )
        self.rules_table.cellClicked.connect(self._rules_cell_clicked)
        self.summary_table = self._table(
            ["Dataset", "CORE ID", "Message", "Issue records"]
        )
        self.summary_table.cellClicked.connect(self._summary_cell_clicked)
        details_page = QWidget()
        details_layout = QVBoxLayout(details_page)
        self.details_table = self._table(
            [
                "CORE ID",
                "Dataset",
                "Message",
                "Row",
                "USUBJID",
                "Variables",
                "Values",
            ]
        )
        self.details_table.cellDoubleClicked.connect(self._detail_double_clicked)
        details_layout.addWidget(self.details_table)
        paging_row = QHBoxLayout()
        self.previous_button = QPushButton("Previous")
        self.previous_button.clicked.connect(self.previous_detail_page)
        self.page_label = QLabel("No issue details")
        self.next_button = QPushButton("Next")
        self.next_button.clicked.connect(self.next_detail_page)
        paging_row.addStretch(1)
        paging_row.addWidget(self.previous_button)
        paging_row.addWidget(self.page_label)
        paging_row.addWidget(self.next_button)
        paging_row.addStretch(1)
        details_layout.addLayout(paging_row)
        catalog_page = QWidget()
        catalog_layout = QVBoxLayout(catalog_page)
        self.catalog_status = QLabel("No matching local rule metadata")
        catalog_layout.addWidget(self.catalog_status)
        self.catalog_table = self._table(
            [
                "CORE ID",
                "SDTMIG",
                "Document",
                "Section",
                "Item",
                "Domain(s)",
                "Mapping",
            ]
        )
        self.catalog_table.cellClicked.connect(self._catalog_cell_clicked)
        self.catalog_details = QPlainTextEdit()
        self.catalog_details.setReadOnly(True)
        self.catalog_details.setPlaceholderText(
            "Select a CORE ID to view SDTMIG traceability metadata."
        )
        self.catalog_details.setMaximumHeight(220)
        self.catalog_splitter = QSplitter(Qt.Orientation.Vertical)
        self.catalog_splitter.addWidget(self.catalog_table)
        self.catalog_splitter.addWidget(self.catalog_details)
        self.catalog_splitter.setStretchFactor(0, 1)
        self.catalog_splitter.setStretchFactor(1, 1)
        self.catalog_splitter.setSizes([360, 220])
        catalog_layout.addWidget(self.catalog_splitter, 1)
        self.result_tabs.addTab(self.rules_table, "Rules Report")
        self.result_tabs.addTab(self.summary_table, "Issue Summary")
        self.result_tabs.addTab(details_page, "Issue Details")
        self.catalog_tab_index = self.result_tabs.addTab(catalog_page, "SDTMIG Content")
        layout.addWidget(self.result_tabs, 1)

        export_row = QHBoxLayout()
        self.export_json_button = QPushButton("Save Native JSON...")
        self.export_json_button.clicked.connect(self.save_native_json)
        self.export_xlsx_button = QPushButton("Save Native XLSX...")
        self.export_xlsx_button.clicked.connect(self.save_native_xlsx)
        self.export_enhanced_xlsx_button = QPushButton("Save Enhanced XLSX...")
        self.export_enhanced_xlsx_button.clicked.connect(self.save_enhanced_xlsx)
        self.export_diagnostics_button = QPushButton("Save Diagnostics ZIP...")
        self.export_diagnostics_button.clicked.connect(self.save_diagnostics_zip)
        export_row.addWidget(self.export_json_button)
        export_row.addWidget(self.export_xlsx_button)
        export_row.addWidget(self.export_enhanced_xlsx_button)
        export_row.addWidget(self.export_diagnostics_button)
        export_row.addStretch(1)
        layout.addLayout(export_row)

        self.status_filter.currentIndexChanged.connect(self.refresh)
        self.domain_filter.textChanged.connect(self.refresh)
        self.core_filter.textChanged.connect(self.refresh)
        self.text_filter.textChanged.connect(self.refresh)
        self._update_export_buttons()
        self._update_paging_buttons()

    def set_result(self, result: ValidationResult) -> None:
        self.result = result
        self._detail_page = 0
        self.metadata.setPlainText(self._metadata_text(result))
        self.refresh()
        self._update_export_buttons()

    @Slot(bool)
    def _set_metadata_visible(self, visible: bool) -> None:
        self.metadata.setVisible(visible)
        self.metadata_toggle.setArrowType(
            Qt.ArrowType.DownArrow if visible else Qt.ArrowType.RightArrow
        )

    @Slot()
    def clear_filters(self) -> None:
        self.status_filter.setCurrentIndex(0)
        self.domain_filter.clear()
        self.core_filter.clear()
        self.text_filter.clear()

    @Slot()
    def refresh(self) -> None:
        if self.result is None:
            self._clear_table(self.rules_table)
            self._clear_table(self.summary_table)
            self._clear_table(self.details_table)
            self._clear_table(self.catalog_table)
            self._catalog_entries = []
            self.catalog_status.setText("No validation result")
            self.catalog_status.setToolTip("")
            self.catalog_details.clear()
            return
        matching_outcomes = [
            outcome
            for outcome in self.result.outcomes
            if self._matches_outcome(outcome)
        ]
        self._fill_rules(matching_outcomes)
        self._detail_rows = [
            (outcome, issue)
            for outcome in matching_outcomes
            for issue in outcome.issues
            if self._matches_issue(outcome, issue)
        ]
        self._fill_summary(self._detail_rows)
        self._fill_catalog(matching_outcomes)
        max_page = max(0, (len(self._detail_rows) - 1) // DETAIL_PAGE_SIZE)
        self._detail_page = min(self._detail_page, max_page)
        self._fill_details_page()

    @Slot()
    def previous_detail_page(self) -> None:
        if self._detail_page > 0:
            self._detail_page -= 1
            self._fill_details_page()

    @Slot()
    def next_detail_page(self) -> None:
        if (self._detail_page + 1) * DETAIL_PAGE_SIZE < len(self._detail_rows):
            self._detail_page += 1
            self._fill_details_page()

    @Slot(int, int)
    def _rules_cell_clicked(self, row: int, column: int) -> None:
        if column != 0:
            return
        item = self.rules_table.item(row, column)
        if item is not None:
            self._navigate_to_catalog(item.text())

    @Slot(int, int)
    def _summary_cell_clicked(self, row: int, column: int) -> None:
        if column != 1:
            return
        item = self.summary_table.item(row, column)
        if item is None or not item.text().strip():
            return
        self._navigate_to_catalog(item.text().strip(), filter_results=True)

    @Slot(int, int)
    def _catalog_cell_clicked(self, row: int, column: int) -> None:
        item = self.catalog_table.item(row, 0)
        if item is None:
            return
        self._catalog_selected_core_id = item.text().strip()
        self._show_catalog_entry(row)

    @Slot()
    def save_native_json(self) -> None:
        self._save_native_report(".json", "JSON report (*.json)")

    @Slot()
    def save_native_xlsx(self) -> None:
        self._save_native_report(".xlsx", "Excel report (*.xlsx)")

    @Slot()
    def save_enhanced_xlsx(self) -> None:
        if self.result is None:
            return
        source = self._native_report_path(".xlsx")
        if source is None:
            QMessageBox.critical(
                self,
                "Enhanced XLSX Export Failed",
                "This validation did not produce a native XLSX report. "
                "Run validation again with XLSX output available; the native "
                "JSON report remains available.",
            )
            return
        destination, _ = QFileDialog.getSaveFileName(
            self,
            "Save enhanced XLSX report",
            f"{source.stem}-enhanced.xlsx",
            "Excel report (*.xlsx)",
        )
        if not destination:
            return
        try:
            export_enhanced_xlsx(
                source,
                Path(destination),
                result=self.result,
                catalog=self.rule_catalog,
            )
        except (
            BadZipFile,
            InvalidFileException,
            OSError,
            ValueError,
            RuntimeError,
        ) as error:
            QMessageBox.critical(
                self,
                "Enhanced XLSX Export Failed",
                f"The native XLSX remains available.\n{error}",
            )

    @Slot()
    def save_diagnostics_zip(self) -> None:
        if self.result is None or self.result.run_dir is None:
            return
        destination, _ = QFileDialog.getSaveFileName(
            self,
            "Save diagnostics package",
            f"cdisc-diagnostics-{self.result.run_id[:8]}.zip",
            "ZIP archive (*.zip)",
        )
        if not destination:
            return
        self.write_diagnostics_zip(Path(destination))

    def write_diagnostics_zip(self, destination: Path) -> None:
        if self.result is None or self.result.run_dir is None:
            raise ValueError("No validation result is available.")
        result = self.result
        summary = {
            "run_id": result.run_id,
            "engine_id": result.engine_id,
            "engine_version": result.engine_version,
            "rules_source": result.rules_source,
            "rules_revision": result.rules_revision,
            "rules_sha256": result.rules_sha256,
            "standard_version": result.request.standard_version,
            "scope": "full-sdtm-study-validation",
            "source_directory": str(result.request.source_path.resolve()),
            "define_xml": (
                str(result.request.define_xml_path.resolve())
                if result.request.define_xml_path is not None
                else None
            ),
            "status_counts": dict(
                Counter(outcome.status.value for outcome in result.outcomes)
            ),
            "issue_record_count": result.issue_count,
            "native_reports_included": False,
            "normalized_result_store_included": False,
            "core_logs_included": False,
            "core_logs": self._log_inventory(result.run_dir),
        }
        with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr(
                "diagnostic-summary.json",
                json.dumps(summary, indent=2, ensure_ascii=False) + "\n",
            )
            for relative in (
                Path("run-manifest.json"),
                Path("engine-run.json"),
            ):
                source = result.run_dir / relative
                if source.is_file():
                    archive.write(source, relative.as_posix())

    @Slot(int, int)
    def _detail_double_clicked(self, row: int, column: int) -> None:
        if self.result is None:
            return
        if column == 0:
            item = self.details_table.item(row, column)
            if item is not None:
                self._navigate_to_catalog(item.text())
            return
        item = self.details_table.item(row, 0)
        location = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        if not isinstance(location, tuple) or len(location) != 6:
            return
        dataset, source_path, source_row, source_sha256, define_xml, variable = location
        self.record_location_requested.emit(
            str(dataset),
            str(source_path),
            int(source_row),
            str(source_sha256),
            str(define_xml),
            str(variable),
        )

    def _navigate_to_catalog(
        self,
        core_id: str,
        *,
        filter_results: bool = False,
    ) -> None:
        core_id = core_id.strip()
        if not core_id:
            return
        self._catalog_selected_core_id = core_id
        if filter_results and self.core_filter.text().strip() != core_id:
            self.core_filter.setText(core_id)
        else:
            self._fill_catalog(
                [
                    outcome
                    for outcome in (self.result.outcomes if self.result else ())
                    if self._matches_outcome(outcome)
                ]
            )
        self.result_tabs.setCurrentIndex(self.catalog_tab_index)
        self._select_catalog_core(core_id)

    def _fill_catalog(self, outcomes: list[RuleOutcome]) -> None:
        self._clear_table(self.catalog_table)
        self._catalog_entries = []
        self.catalog_details.clear()
        if self.result is None:
            self.catalog_status.setText("No validation result")
            return
        rows: list[tuple[str, ...]] = []
        row_entries: list[RuleCatalogEntry | None] = []
        for outcome in outcomes:
            entries = self.rule_catalog.lookup(
                outcome.core_id,
                standard_version=self.result.request.standard_version,
                rules_revision=self.result.rules_revision,
                rules_sha256=self.result.rules_sha256,
            )
            if not entries:
                rows.append(
                    (
                        outcome.core_id,
                        self.result.request.standard_version,
                        "",
                        "",
                        "",
                        "",
                        "NOT MAPPED",
                    )
                )
                row_entries.append(None)
                continue
            for entry in entries:
                rows.append(
                    (
                        entry.core_id,
                        entry.standard_version,
                        entry.document,
                        entry.section,
                        entry.item,
                        self._display_value(entry.domains),
                        entry.mapping_status,
                    )
                )
                row_entries.append(entry)
        self._set_rows(self.catalog_table, rows)
        self._catalog_entries = row_entries
        if not rows:
            self.catalog_status.setText("No CORE rules in current result")
            self.catalog_status.setToolTip("")
        elif any(entry is not None for entry in row_entries):
            self.catalog_status.setText("SDTMIG references loaded; select a CORE ID")
            self.catalog_status.setToolTip(
                "Multiple SDTMIG references are shown as separate rows."
            )
        else:
            reason = self.rule_catalog.error or "catalog revision/hash mismatch"
            self.catalog_status.setText("No matching SDTMIG metadata")
            self.catalog_status.setToolTip(
                f"{reason} Validation results remain available."
            )
        if self._catalog_selected_core_id:
            self._select_catalog_core(self._catalog_selected_core_id)

    def _select_catalog_core(self, core_id: str) -> None:
        for row in range(self.catalog_table.rowCount()):
            item = self.catalog_table.item(row, 0)
            if item is not None and item.text().casefold() == core_id.casefold():
                self.catalog_table.selectRow(row)
                self._show_catalog_entry(row)
                return

    def _show_catalog_entry(self, row: int) -> None:
        entry = (
            self._catalog_entries[row]
            if 0 <= row < len(self._catalog_entries)
            else None
        )
        if entry is None:
            self.catalog_details.setPlainText(
                "No matching local rule metadata for this CORE ID.\n"
                "The rule may not have an explicit SDTMIG reference, or the "
                "catalog revision/hash does not match this run."
            )
            return
        self.catalog_details.setPlainText(self._catalog_entry_text(entry))

    def _catalog_entry_text(self, entry: RuleCatalogEntry) -> str:
        return "\n".join(
            (
                f"CORE ID: {entry.core_id}",
                f"SDTMIG: {entry.standard_version}",
                f"Rules revision: {entry.rules_revision}",
                f"Rules SHA-256: {entry.rules_sha256 or 'not recorded'}",
                f"Description: {entry.description or 'Not provided'}",
                f"Authorities: {self._display_value(entry.authorities) or 'Not provided'}",
                f"Document: {entry.document or 'Not mapped'}",
                f"Section: {entry.section or 'Not mapped'}",
                f"Item: {entry.item or 'Not mapped'}",
                f"Cited guidance: {entry.cited_guidance or 'Not provided'}",
                f"Rule identifier: {entry.rule_identifier or 'Not provided'}",
                f"Domains: {self._display_value(entry.domains) or 'Not provided'}",
                f"Conditions: {self._display_value(entry.conditions) or 'Not provided'}",
                f"Actions: {self._display_value(entry.actions) or 'Not provided'}",
                f"Reference: {self._display_value(entry.reference) or 'Not provided'}",
            )
        )

    def _display_value(self, value: object) -> str:
        if value in (None, "", [], {}, ()):
            return ""
        if isinstance(value, (dict, list, tuple)):
            return json.dumps(value, ensure_ascii=False, sort_keys=True)
        return str(value)

    def _log_inventory(self, run_dir: Path) -> list[dict[str, object]]:
        inventory: list[dict[str, object]] = []
        for name in ("core-stdout.log", "core-stderr.log"):
            path = run_dir / "logs" / name
            if path.is_file():
                inventory.append({"name": name, "size": path.stat().st_size})
        return inventory

    def _matches_outcome(self, outcome: RuleOutcome) -> bool:
        status = self.status_filter.currentData()
        if status and outcome.status.value != status:
            return False
        core = self.core_filter.text().strip().casefold()
        if core and core not in outcome.core_id.casefold():
            return False
        domain = self.domain_filter.text().strip().casefold()
        issue_domains = {issue.dataset.casefold() for issue in outcome.issues}
        if domain and domain not in issue_domains:
            return False
        text = self.text_filter.text().strip().casefold()
        return not text or text in self._outcome_search_text(outcome)

    def _matches_issue(self, outcome: RuleOutcome, issue: ValidationIssue) -> bool:
        domain = self.domain_filter.text().strip().casefold()
        if domain and domain not in issue.dataset.casefold():
            return False
        text = self.text_filter.text().strip().casefold()
        if not text:
            return True
        detail_text = " ".join(
            (
                self._outcome_search_text(outcome),
                issue.dataset,
                issue.usubjid,
                *issue.variables,
                *issue.values,
            )
        ).casefold()
        return text in detail_text

    def _outcome_search_text(self, outcome: RuleOutcome) -> str:
        issue_text = " ".join(
            part
            for issue in outcome.issues
            for part in (
                issue.dataset,
                issue.usubjid,
                *issue.variables,
                *issue.values,
            )
        )
        return (
            f"{outcome.core_id} {outcome.status.value} {outcome.message} "
            f"{outcome.skip_reason} {issue_text}"
        ).casefold()

    def _fill_rules(self, outcomes: list[RuleOutcome]) -> None:
        rows = [
            (
                outcome.core_id,
                outcome.status.value,
                ", ".join(
                    sorted(
                        {issue.dataset for issue in outcome.issues}, key=str.casefold
                    )
                ),
                outcome.message,
                outcome.skip_reason,
                str(len(outcome.issues)),
            )
            for outcome in outcomes
        ]
        self._set_rows(self.rules_table, rows)

    def _fill_summary(
        self,
        details: list[tuple[RuleOutcome, ValidationIssue]],
    ) -> None:
        counts: Counter[tuple[str, str, str]] = Counter(
            (issue.dataset, outcome.core_id, outcome.message)
            for outcome, issue in details
        )
        rows = [
            (dataset, core_id, message, str(count))
            for (dataset, core_id, message), count in sorted(counts.items())
        ]
        self._set_rows(self.summary_table, rows)

    def _fill_details_page(self) -> None:
        start = self._detail_page * DETAIL_PAGE_SIZE
        page = self._detail_rows[start : start + DETAIL_PAGE_SIZE]
        rows = [
            (
                outcome.core_id,
                issue.dataset,
                outcome.message,
                str(issue.row),
                issue.usubjid,
                ", ".join(issue.variables),
                ", ".join(issue.values),
            )
            for outcome, issue in page
        ]
        self._set_rows(self.details_table, rows)
        for row_index, (_outcome, issue) in enumerate(page):
            item = self.details_table.item(row_index, 0)
            if item is not None:
                item.setData(
                    Qt.ItemDataRole.UserRole,
                    (
                        issue.dataset,
                        self._dataset_path(issue.dataset),
                        issue.row,
                        self.result.source_sha256 if self.result else "",
                        (
                            str(self.result.request.define_xml_path.resolve())
                            if self.result
                            and self.result.request.define_xml_path is not None
                            else ""
                        ),
                        issue.variables[0] if issue.variables else "",
                    ),
                )
        if not self._detail_rows:
            self.page_label.setText("No matching issue details")
        else:
            last = min(start + DETAIL_PAGE_SIZE, len(self._detail_rows))
            self.page_label.setText(f"{start + 1}-{last} of {len(self._detail_rows)}")
        self._update_paging_buttons()

    def _dataset_path(self, dataset: str) -> str:
        if self.result is None:
            return ""
        source = self.result.request.dataset_path_for_name(dataset)
        return str(source.resolve()) if source is not None else ""

    def _update_paging_buttons(self) -> None:
        self.previous_button.setEnabled(self._detail_page > 0)
        self.next_button.setEnabled(
            (self._detail_page + 1) * DETAIL_PAGE_SIZE < len(self._detail_rows)
        )

    def _update_export_buttons(self) -> None:
        suffixes = {
            path.suffix.casefold()
            for path in (self.result.native_report_paths if self.result else ())
        }
        self.export_json_button.setEnabled(".json" in suffixes)
        has_native_xlsx = ".xlsx" in suffixes
        self.export_xlsx_button.setEnabled(has_native_xlsx)
        self.export_enhanced_xlsx_button.setEnabled(has_native_xlsx)
        self.export_diagnostics_button.setEnabled(
            bool(self.result and self.result.run_dir)
        )

    def _save_native_report(self, suffix: str, file_filter: str) -> None:
        if self.result is None:
            return
        source = self._native_report_path(suffix)
        if source is None:
            return
        destination, _ = QFileDialog.getSaveFileName(
            self,
            f"Save native {suffix.lstrip('.').upper()} report",
            source.name,
            file_filter,
        )
        if not destination:
            return
        try:
            shutil.copy2(source, Path(destination))
        except OSError as error:
            QMessageBox.critical(self, "Export Failed", str(error))

    def _native_report_path(self, suffix: str) -> Path | None:
        if self.result is None:
            return None
        return next(
            (
                path
                for path in self.result.native_report_paths
                if path.suffix.casefold() == suffix
            ),
            None,
        )

    def _metadata_text(self, result: ValidationResult) -> str:
        define = result.request.define_xml_path
        ct = ", ".join(result.request.controlled_terminology) or "None selected"
        return "\n".join(
            (
                f"Engine: {result.engine_id} {result.engine_version}",
                (
                    f"Rules: {result.rules_source} | {result.rules_revision} | "
                    f"SHA-256: {result.rules_sha256 or 'not recorded'}"
                ),
                (
                    "Scope: Full SDTM study validation | "
                    f"SDTMIG {result.request.standard_version} | "
                    f"Folder {result.request.source_path}"
                ),
                f"CT: {ct} | Define-XML: {define or 'Not provided'}",
            )
        )

    def _table(self, headers: list[str]) -> QTableWidget:
        table = QTableWidget(0, len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.setSortingEnabled(True)
        table.horizontalHeader().setStretchLastSection(True)
        if "Message" in headers:
            message_column = headers.index("Message")
            header = table.horizontalHeader()
            header.setSectionResizeMode(
                message_column, QHeaderView.ResizeMode.Interactive
            )
            table.setColumnWidth(message_column, MESSAGE_COLUMN_WIDTH)
            # Keep the full value available through the table's horizontal
            # scroll area instead of silently eliding long rule messages.
            table.setWordWrap(False)
            table.setTextElideMode(Qt.TextElideMode.ElideNone)
        return table

    def _set_rows(
        self,
        table: QTableWidget,
        rows: list[tuple[str, ...]],
    ) -> None:
        table.setSortingEnabled(False)
        table.setRowCount(len(rows))
        for row_index, row in enumerate(rows):
            for column, value in enumerate(row):
                table.setItem(row_index, column, QTableWidgetItem(value))
        table.setSortingEnabled(True)

    def _clear_table(self, table: QTableWidget) -> None:
        table.setRowCount(0)
