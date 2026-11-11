from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt
from PySide6.QtGui import QBrush
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QTableView

from ..models import IssueChangeStatus, IssueStatus
from .issue_table import CHANGE_STATUS_COLORS, STATUS_COLORS, IssueStatusDelegate

INVALID_INDEX = QModelIndex()


@dataclass(frozen=True, slots=True)
class CandidateDatasetRow:
    source_row: object
    status: IssueStatus
    values: tuple[object, ...]


class CandidateDatasetTableModel(QAbstractTableModel):
    """Current SDTM candidate records for one selected P21 issue.

    Candidate rows are intentionally stored one-for-one with matcher candidates;
    no source-row deduplication is performed here.
    """

    BASE_COLUMNS = ("Record", "Message", "Change Status")

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._rows: list[CandidateDatasetRow] = []
        self._variable_names: tuple[str, ...] = ()
        self._message = ""
        self._change_status: IssueChangeStatus | None = None

    def set_result(
        self,
        variable_names: Sequence[str],
        rows: Sequence[CandidateDatasetRow],
        *,
        message: str,
        change_status: IssueChangeStatus | None,
    ) -> None:
        self.beginResetModel()
        self._variable_names = tuple(variable_names)
        self._rows = list(rows)
        self._message = message
        self._change_status = change_status
        self.endResetModel()

    def clear(self) -> None:
        self.set_result((), (), message="", change_status=None)

    def rowCount(self, parent: QModelIndex = INVALID_INDEX) -> int:
        return 0 if parent.isValid() else len(self._rows)

    def columnCount(self, parent: QModelIndex = INVALID_INDEX) -> int:
        return (
            0
            if parent.isValid()
            else len(self.BASE_COLUMNS) + len(self._variable_names)
        )

    def data(
        self,
        index: QModelIndex,
        role: int = int(Qt.ItemDataRole.DisplayRole),
    ):
        if not index.isValid() or not 0 <= index.row() < len(self._rows):
            return None
        row = self._rows[index.row()]
        column = index.column()
        if column == 0:
            value = row.source_row
        elif column == 1:
            value = self._message
        elif column == 2:
            value = self._change_status.value if self._change_status else ""
        else:
            value = row.values[column - len(self.BASE_COLUMNS)]
        if role == Qt.ItemDataRole.DisplayRole:
            return "" if value is None else str(value)
        if role == Qt.ItemDataRole.ToolTipRole:
            return "" if value is None else str(value)
        if role == Qt.ItemDataRole.BackgroundRole:
            if column == 2 and self._change_status is not None:
                return QBrush(CHANGE_STATUS_COLORS[self._change_status])
            return QBrush(STATUS_COLORS[row.status])
        if role == Qt.ItemDataRole.TextAlignmentRole and column in (0, 2):
            return Qt.AlignmentFlag.AlignCenter
        return None

    def headerData(
        self,
        section: int,
        orientation: Qt.Orientation,
        role: int = int(Qt.ItemDataRole.DisplayRole),
    ):
        if role != Qt.ItemDataRole.DisplayRole:
            return None
        if orientation == Qt.Orientation.Horizontal:
            if 0 <= section < len(self.BASE_COLUMNS):
                return self.BASE_COLUMNS[section]
            variable_index = section - len(self.BASE_COLUMNS)
            if 0 <= variable_index < len(self._variable_names):
                return self._variable_names[variable_index]
        if orientation == Qt.Orientation.Vertical:
            return section + 1
        return None


class CandidateDatasetTableView(QTableView):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("candidateDatasetTable")
        self.candidate_model = CandidateDatasetTableModel(self)
        self.setModel(self.candidate_model)
        self.setItemDelegate(IssueStatusDelegate(self))
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setAlternatingRowColors(False)
        self.setWordWrap(False)
        self.setMinimumHeight(100)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.verticalHeader().setVisible(False)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.setColumnWidth(0, 90)
        self.setColumnWidth(1, 360)
        self.setColumnWidth(2, 130)

    def set_result(
        self,
        variable_names: Sequence[str],
        rows: Sequence[CandidateDatasetRow],
        *,
        message: str,
        change_status: IssueChangeStatus | None,
    ) -> None:
        self.candidate_model.set_result(
            variable_names,
            rows,
            message=message,
            change_status=change_status,
        )
        for column in range(3, self.candidate_model.columnCount()):
            self.setColumnWidth(column, 140)

    def clear(self) -> None:
        self.candidate_model.clear()
