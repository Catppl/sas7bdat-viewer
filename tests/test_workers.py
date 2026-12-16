from __future__ import annotations

import unittest

from clinical_data_viewer.prx_compat import (
    RegexQueryContext,
    current_regex_query_context,
)
from clinical_data_viewer.workers import Worker


class WorkerRegexContextTests(unittest.TestCase):
    def test_worker_binds_regex_context_for_sqlite_callables(self) -> None:
        observed: list[RegexQueryContext] = []
        worker = Worker(lambda _worker: current_regex_query_context())
        worker.signals.result.connect(observed.append)

        worker.run()

        self.assertEqual(len(observed), 1)
        self.assertIsInstance(observed[0], RegexQueryContext)


if __name__ == "__main__":
    unittest.main()
