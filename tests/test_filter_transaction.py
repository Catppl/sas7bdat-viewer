from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from clinical_data_viewer.column_filters import ColumnFilterSpec, combine_filters
from clinical_data_viewer.domain import (
    DatasetHandle,
    DatasetMetadata,
    PageResult,
    VariableMetadata,
)
from clinical_data_viewer.filter_engine import FilterEngine
from clinical_data_viewer.ui.dataset_tab import DatasetTab


class FilterTransactionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.application = QApplication.instance() or QApplication([])

    def test_committing_column_candidate_keeps_manual_and_column_state_separate(
        self,
    ) -> None:
        metadata = DatasetMetadata(
            "ADAE",
            1,
            (
                VariableMetadata("TRT01A"),
                VariableMetadata("PARAMCD"),
            ),
        )
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tab = DatasetTab(
                DatasetHandle(
                    root / "adae.sas7bdat",
                    root / "adae.tmp",
                    root / "adae.sqlite",
                    metadata,
                    1,
                    True,
                ),
                100,
            )
            manual = FilterEngine(metadata.variables).compile('TRT01A = "A"')
            column_filters = {
                "PARAMCD": ColumnFilterSpec("PARAMCD", "include", ("ALT",), False)
            }
            candidate = combine_filters(manual, column_filters, metadata.variables)
            tab.commit_filter_page(
                candidate,
                'TRT01A = "A" and PARAMCD in ("ALT")',
                PageResult((("A", "ALT"),), 1, source_rows=(1,)),
                add_history=False,
                column_filters=column_filters,
                manual_where_text='TRT01A = "A"',
                manual_filter=manual,
            )
            self.assertEqual(
                tab.current_where_text(), '(TRT01A = "A") and PARAMCD in ("ALT")'
            )
            self.assertEqual(tab.compiled_filter.sql.count('"PARAMCD" IN'), 1)
            self.assertEqual(tab.where_compiled_filter.sql.count('"PARAMCD"'), 0)
            tab.deleteLater()
            self.application.processEvents()


if __name__ == "__main__":
    unittest.main()
