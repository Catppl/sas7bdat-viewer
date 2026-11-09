from __future__ import annotations

# Keep these colors aligned with SASDataViewer's independent theme. The side-car
# intentionally owns its copy so it can still be packaged and launched alone.
EXACT_COLOR = "#dff3e5"
REVIEW_COLOR = "#fff2b2"
NOT_FOUND_COLOR = "#ffd9d9"
CANNOT_EVALUATE_COLOR = "#edf5fc"
PANEL_TITLE_COLOR = "#174b73"
EXPECTED_DIFF_COLOR = "#ffe4c2"
APPLIED_DIFF_COLOR = EXACT_COLOR

STYLE = """
QWidget {
    font-family: "Segoe UI";
    font-size: 10pt;
    color: #1f2937;
}
QMainWindow, QWidget#explorerPage { background: #f7fbff; }
QLabel#pageTitle { color: #174b73; font-size: 16pt; font-weight: 600; }
QScrollArea { background: transparent; border: 0; }
QTabWidget::pane { background: #ffffff; border: 1px solid #bfd4e8; }
QWidget#issueCheckTab, QWidget#ruleCheckTab { background: #ffffff; }
QTabBar::tab {
    background: #edf4fb;
    border: 1px solid #c5d7e8;
    color: #334155;
    padding: 7px 18px;
}
QTabBar::tab:hover { background: #e1effd; }
QTabBar::tab:selected {
    background: #ffffff;
    color: #0f5f9f;
    border-bottom: 3px solid #1684d8;
    font-weight: 600;
}
QHeaderView::section {
    background: #eaf3fc;
    color: #243b53;
    border: 0;
    border-right: 1px solid #ceddea;
    border-bottom: 1px solid #bdd2e5;
    padding: 6px;
    font-weight: 600;
}
QGroupBox {
    background: #f8fbfe;
    border: 1px solid #bfd4e8;
    border-radius: 4px;
    margin-top: 10px;
    padding: 8px;
    padding-top: 14px;
    color: #174b73;
    font-weight: 600;
}
QGroupBox::title {
    subcontrol-origin: margin;
    left: 9px;
    padding: 0 4px;
}
QFrame#ruleSummaryMetric {
    background: #ffffff;
    border: 1px solid #d5e2ee;
    border-radius: 3px;
}
QTableView, QTableWidget, QPlainTextEdit { background: #ffffff; }
QTableView {
    border: 1px solid #bfd4e8;
    alternate-background-color: #f8fbfe;
    gridline-color: #dce6ef;
    selection-background-color: #cfe8ff;
    selection-color: #102a43;
}
QTableWidget {
    border: 1px solid #bfd4e8;
    alternate-background-color: #f1f7fd;
    gridline-color: #dce6ef;
    selection-background-color: #cfe8ff;
    selection-color: #102a43;
}
QTableWidget::item:hover { background: #e1f0ff; }
QTableWidget::item:selected { background: #cfe8ff; color: #102a43; }
QLineEdit, QPlainTextEdit, QComboBox {
    border: 1px solid #b8cde0;
    border-radius: 3px;
    padding: 4px;
    background: #ffffff;
    selection-background-color: #b9ddff;
}
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus { border: 1px solid #1684d8; }
QComboBox { min-height: 24px; }
QComboBox QAbstractItemView {
    background-color: #f7fbff;
    color: #1f2937;
    border: 1px solid #bfd4e8;
    outline: 0;
    selection-background-color: #dceeff;
    selection-color: #0f5f9f;
}
QPushButton {
    background: #e7f3ff;
    border: 1px solid #1684d8;
    border-radius: 4px;
    color: #0f5f9f;
    min-width: 74px;
    padding: 5px 12px;
}
QPushButton:hover { background: #d5eaff; border-color: #0f66a6; }
QPushButton:pressed { background: #c4e2ff; }
QPushButton:disabled {
    background: #edf4fb;
    border-color: #c5d7e8;
    color: #8aa1b4;
}
QPushButton:default {
    background: #1676bd;
    border-color: #0f66a6;
    color: #ffffff;
    font-weight: 600;
}
QPushButton:default:hover { background: #0f6cab; }
QStatusBar { background: #f3f8fe; border-top: 1px solid #c5d9ec; }
QProgressBar {
    border: 1px solid #a9c6df;
    border-radius: 3px;
    background: #edf5fc;
    text-align: center;
}
QProgressBar::chunk { background: #1684d8; }
"""
