"""Read the bundled Viewer user guide with chapter navigation."""

from __future__ import annotations

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QListWidget,
    QTextBrowser,
)

from ..resources import resource_path

_SECTION_PREFIXES = tuple(f"{number}. " for number in range(1, 17)) + ("附录 ",)


class UserGuideDialog(QDialog):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("SASDataViewer User Guide")
        self.resize(1050, 750)
        layout = QHBoxLayout(self)
        self.contents = QListWidget(self)
        self.contents.setObjectName("userGuideContents")
        self.contents.setFixedWidth(235)
        self.reader = QTextBrowser(self)
        self.reader.setObjectName("userGuideReader")
        self.reader.setOpenLinks(False)
        self.reader.anchorClicked.connect(self._follow_link)
        layout.addWidget(self.contents)
        layout.addWidget(self.reader, 1)

        guide_path = resource_path("docs/viewer-user-guide.md")
        try:
            markdown = guide_path.read_text(encoding="utf-8")
        except OSError as error:
            self.contents.hide()
            self.reader.setPlainText(f"无法读取用户指南：{guide_path}\n{error}")
            return

        self.reader.setMarkdown(markdown)
        document = self.reader.document()
        block = document.firstBlock()
        while block.isValid():
            heading = block.text()
            if heading.startswith(_SECTION_PREFIXES):
                self.contents.addItem(heading)
                self.contents.item(self.contents.count() - 1).setData(
                    Qt.ItemDataRole.UserRole, block.position()
                )
            block = block.next()
        self.contents.currentRowChanged.connect(self._go_to_chapter)

    def _go_to_chapter(self, row: int) -> None:
        if row < 0:
            return
        position = self.contents.item(row).data(Qt.ItemDataRole.UserRole)
        cursor = QTextCursor(self.reader.document())
        cursor.setPosition(position)
        self.reader.setTextCursor(cursor)
        self.reader.ensureCursorVisible()

    def _follow_link(self, url: QUrl) -> None:
        fragment = url.fragment()
        if fragment.startswith("chapter-"):
            number = fragment.removeprefix("chapter-")
            row = int(number) - 1 if number.isdigit() else -1
        elif fragment.startswith("appendix-"):
            letter = fragment.removeprefix("appendix-")
            row = 16 + ord(letter) - ord("a") if len(letter) == 1 else -1
        else:
            return
        if 0 <= row < self.contents.count():
            self.contents.setCurrentRow(row)
