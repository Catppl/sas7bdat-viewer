from __future__ import annotations

import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from p21_issue_explorer.integration.protocol import PROTOCOL_VERSION, ProtocolMessage
from p21_issue_explorer.ipc_client import P21IpcClient
from p21_issue_explorer.models import (
    DomainExportRequest,
    ExportCandidateRow,
    ExportComparisonRow,
    ExportRuleGroup,
    IssueStatus,
    MatchMode,
)
from PySide6.QtWidgets import QApplication


class IpcClientTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.application = QApplication.instance() or QApplication([])

    def test_domain_export_is_chunked_without_deduplicating_rows(self) -> None:
        repeated = ExportCandidateRow(8, IssueStatus.MATCHED_EXACT, "issue-1", 10)
        request = DomainExportRequest(
            "AE",
            "report.xlsx",
            "source-fingerprint",
            (
                ExportRuleGroup(
                    "CT2002",
                    1,
                    tuple(repeated for _index in range(5_001)),
                ),
                ExportRuleGroup("CT2003", 1, ()),
            ),
            MatchMode.RECORD,
        )
        client = P21IpcClient("test-server", "test-token")
        calls: list[tuple[str, dict, str | None]] = []

        def capture(message_type, payload, *, request_id=None):
            calls.append((message_type, payload, request_id))
            return request_id or "generated"

        with patch.object(client, "_send", side_effect=capture):
            client.send_domain_export_request(request)

        self.assertEqual(
            [message_type for message_type, _payload, _request_id in calls],
            [
                "begin_domain_export",
                "append_domain_export_rows",
                "append_domain_export_rows",
                "finish_domain_export",
            ],
        )
        request_ids = {request_id for _type, _payload, request_id in calls}
        self.assertEqual(len(request_ids), 1)
        self.assertIsNotNone(next(iter(request_ids)))
        begin_rules = calls[0][1]["rules"]
        self.assertEqual(calls[0][1]["match_mode"], "Record Match")
        self.assertNotIn("comparison_active", calls[0][1])
        self.assertNotIn("previous_report_name", calls[0][1])
        self.assertEqual(
            begin_rules,
            [
                {"rule_id": "CT2002", "p21_issue_count": 1},
                {"rule_id": "CT2003", "p21_issue_count": 1},
            ],
        )
        chunk_rows = calls[1][1]["rows"] + calls[2][1]["rows"]
        self.assertEqual(len(chunk_rows), 5_001)
        self.assertTrue(all(row["source_row"] == 8 for row in chunk_rows))

    def test_dataset_status_updates_when_viewer_closes_dataset(self) -> None:
        client = P21IpcClient("test-server", "test-token")
        changes: list[tuple[str, bool, str]] = []
        client.dataset_status_changed.connect(
            lambda domain, available, detail: changes.append(
                (domain, available, detail)
            )
        )

        client._handle_message(
            ProtocolMessage(
                PROTOCOL_VERSION,
                "status-1",
                "dataset_status",
                "test-token",
                {
                    "domain": "AE",
                    "available": False,
                    "message": "The dataset was closed in SASDataViewer.",
                },
            )
        )

        self.assertEqual(
            changes,
            [("AE", False, "The dataset was closed in SASDataViewer.")],
        )

    def test_workspace_context_is_forwarded_and_dm_export_fields_are_sent(self) -> None:
        client = P21IpcClient("test-server", "test-token")
        contexts: list[object] = []
        client.workspace_context_changed.connect(contexts.append)
        client._handle_message(
            ProtocolMessage(
                PROTOCOL_VERSION,
                "workspace-1",
                "workspace_context",
                "test-token",
                {"datasets": [{"domain": "DM", "cache_complete": True}]},
            )
        )
        self.assertEqual(
            contexts,
            [{"datasets": [{"domain": "DM", "cache_complete": True}]}],
        )

        request = DomainExportRequest(
            "AE",
            "report.xlsx",
            "source-fingerprint",
            (ExportRuleGroup("CT2002", 1, ()),),
            MatchMode.VALUE,
            "DM",
            ("RFICDTC",),
        )
        calls: list[tuple[str, dict]] = []
        with patch.object(
            client,
            "_send",
            side_effect=lambda message_type, payload, **_kwargs: calls.append(
                (message_type, payload)
            ),
        ):
            client.send_domain_export_request(request)
        self.assertEqual(calls[0][1]["dm_domain"], "DM")
        self.assertEqual(calls[0][1]["dm_variables"], ["RFICDTC"])

    def test_comparison_export_sends_metadata_and_issue_rows_before_records(
        self,
    ) -> None:
        comparison_row = ExportComparisonRow(
            "REMOVED",
            "AE",
            "CT2002",
            "USUBJID, AETERM",
            "STUDY-01, Headache",
            "",
            "14",
            "",
            "Previous message",
            "High",
            "Error",
            "Not Found in Current Data",
            0,
        )
        request = DomainExportRequest(
            "AE",
            "latest.xlsx",
            "source-fingerprint",
            (ExportRuleGroup("CT2002", 1, ()),),
            comparison_active=True,
            previous_report_name="previous.xlsx",
            previous_report_fingerprint="previous-fingerprint",
            only_new=True,
            comparison_rows=tuple(comparison_row for _index in range(5_001)),
        )
        client = P21IpcClient("test-server", "test-token")
        calls: list[tuple[str, dict]] = []
        with patch.object(
            client,
            "_send",
            side_effect=lambda message_type, payload, **_kwargs: calls.append(
                (message_type, payload)
            ),
        ):
            client.send_domain_export_request(request)

        self.assertEqual(
            [message_type for message_type, _payload in calls],
            [
                "begin_domain_export",
                "append_domain_export_comparison_rows",
                "append_domain_export_comparison_rows",
                "finish_domain_export",
            ],
        )
        self.assertTrue(calls[0][1]["comparison_active"])
        self.assertEqual(calls[0][1]["previous_report_name"], "previous.xlsx")
        self.assertTrue(calls[0][1]["only_new"])
        comparison_rows = calls[1][1]["rows"] + calls[2][1]["rows"]
        self.assertEqual(len(comparison_rows), 5_001)
        self.assertTrue(
            all(row["change_status"] == "REMOVED" for row in comparison_rows)
        )


if __name__ == "__main__":
    unittest.main()
