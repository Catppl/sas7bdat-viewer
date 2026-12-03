from __future__ import annotations

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from clinical_data_viewer.ui.variables_panel import VariablesPanel


class VariablesPanelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.application = QApplication.instance() or QApplication([])

    def test_displayed_and_all_variables_regions_are_resizable(self) -> None:
        panel = VariablesPanel()
        panel.resize(360, 600)
        panel.show()
        self.addCleanup(panel.close)
        self.application.processEvents()

        self.assertEqual(panel.splitter.orientation(), Qt.Vertical)
        self.assertEqual(panel.splitter.count(), 2)

        panel.all_toggle.click()
        self.application.processEvents()
        panel.splitter.setSizes([100, 400])
        self.application.processEvents()
        first_sizes = panel.splitter.sizes()
        self.assertLess(first_sizes[0], first_sizes[1])

        panel.splitter.setSizes([400, 100])
        self.application.processEvents()
        second_sizes = panel.splitter.sizes()
        self.assertGreater(second_sizes[0], second_sizes[1])


if __name__ == "__main__":
    unittest.main()
