STYLE = """
QWidget {
    font-family: "Segoe UI";
    font-size: 10pt;
    color: #1f2937;
}
QMainWindow, QWidget#centralPage { background: #f7fbff; }
QLabel#pageTitle { color: #174b73; font-size: 16pt; font-weight: 600; }
QLabel#developmentBanner {
    background: #fff2b2;
    border: 1px solid #d7aa00;
    border-radius: 4px;
    color: #694c00;
    font-weight: 600;
    padding: 8px;
}
QGroupBox {
    background: #ffffff;
    border: 1px solid #bfd4e8;
    border-radius: 4px;
    margin-top: 10px;
    padding: 10px;
    padding-top: 16px;
    color: #174b73;
    font-weight: 600;
}
QGroupBox::title { subcontrol-origin: margin; left: 9px; padding: 0 4px; }
QLineEdit, QComboBox, QPlainTextEdit, QTableWidget {
    background: #ffffff;
    border: 1px solid #b8cde0;
    border-radius: 3px;
    selection-background-color: #b9ddff;
}
QLineEdit, QComboBox { padding: 4px; min-height: 24px; }
QHeaderView::section {
    background: #eaf3fc;
    color: #243b53;
    border: 0;
    border-right: 1px solid #ceddea;
    border-bottom: 1px solid #bdd2e5;
    padding: 6px;
    font-weight: 600;
}
QPushButton {
    background: #e7f3ff;
    border: 1px solid #1684d8;
    border-radius: 4px;
    color: #0f5f9f;
    min-width: 84px;
    padding: 6px 12px;
}
QPushButton:hover { background: #d5eaff; }
QPushButton:disabled { color: #8aa1b4; border-color: #c5d7e8; }
QPushButton:default { background: #1676bd; color: #ffffff; font-weight: 600; }
QProgressBar {
    border: 1px solid #a9c6df;
    border-radius: 3px;
    background: #edf5fc;
    text-align: center;
}
QProgressBar::chunk { background: #1684d8; }
QTabWidget::pane { background: #ffffff; border: 1px solid #bfd4e8; }
QTabBar::tab { background: #edf4fb; padding: 7px 16px; }
QTabBar::tab:selected { background: #ffffff; color: #0f5f9f; }
QStatusBar { background: #f3f8fe; border-top: 1px solid #c5d9ec; }
"""
