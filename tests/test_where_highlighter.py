from __future__ import annotations

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6.QtGui import QTextDocument
    from PySide6.QtWidgets import QApplication

    from clinical_data_viewer.ui.dataset_tab import WhereHighlighter
except (
    ImportError
):  # pragma: no cover - exercised only without the optional UI dependency
    QApplication = None
    QTextDocument = None
    WhereHighlighter = None


@unittest.skipUnless(QApplication is not None, "PySide6 is not installed")
class WhereHighlighterTests(unittest.TestCase):
    def test_all_registered_sas_where_functions_are_highlighted(self) -> None:
        application = QApplication.instance() or QApplication([])
        document = QTextDocument()
        highlighter = WhereHighlighter(document)
        expression = (
            "STRIP(TEXT) = 'a' AND COMPRESS(VALUE,,'kd') = '1' AND "
            "SCAN(TEXT, 1, '-') = 'a' AND SUBSTR(TEXT, 1, 1) = 'a' AND "
            "COUNTW(TEXT, '-') = 1"
        )
        document.setPlainText(expression)
        highlighter.rehighlight()
        application.processEvents()

        block_formats = document.firstBlock().layout().formats()
        keyword_color = "#0067b8"
        for keyword in ("STRIP", "COMPRESS", "SCAN", "SUBSTR", "COUNTW"):
            start = expression.index(keyword)
            self.assertTrue(
                any(
                    format_range.start <= start
                    and start + len(keyword) <= format_range.start + format_range.length
                    and format_range.format.foreground().color().name() == keyword_color
                    for format_range in block_formats
                ),
                keyword,
            )


if __name__ == "__main__":
    unittest.main()
