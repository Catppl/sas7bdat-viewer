from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from . import __version__
from .integration.protocol import PROTOCOL_VERSION
from .ipc_client import P21IpcClient, ViewerSnapshotProvider
from .ui import P21IssueExplorerWindow
from .ui.theme import STYLE


def _snapshot_argument(value: str) -> tuple[str, Path]:
    domain, separator, raw_path = value.partition("=")
    if not separator or not domain.strip() or not raw_path.strip():
        raise argparse.ArgumentTypeError("snapshot must use DOMAIN=/path/to/snapshot")
    return domain.strip().upper(), Path(raw_path.strip())


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="P21 Issue Explorer side-car")
    parser.add_argument("--report", type=Path, help="Import a report after startup")
    parser.add_argument(
        "--snapshot",
        action="append",
        type=_snapshot_argument,
        default=[],
        metavar="DOMAIN=PATH",
        help="Use a standalone Dataset Snapshot v1 for a domain (repeatable)",
    )
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument(
        "--smoke-test",
        action="store_true",
        help=argparse.SUPPRESS,
    )
    parser.add_argument("--server-name", help="Viewer local IPC server name")
    parser.add_argument("--session-token", help="Viewer IPC session token")
    parser.add_argument("--protocol-version", type=int, default=PROTOCOL_VERSION)
    return parser


def p21_icon_path() -> Path:
    """Resolve the side-car icon in source and PyInstaller layouts."""

    bundle_root = getattr(sys, "_MEIPASS", None)
    root = Path(bundle_root) if bundle_root else Path(__file__).resolve().parents[4]
    return root / "assets" / "p21-issue-explorer.ico"


def configure_application(application: QApplication) -> None:
    application.setApplicationName("P21 Issue Explorer")
    application.setWindowIcon(QIcon(str(p21_icon_path())))


def main(argv: Sequence[str] | None = None) -> int:
    arguments = build_parser().parse_args(argv)
    if arguments.smoke_test:
        return 0
    application = QApplication.instance() or QApplication(sys.argv[:1])
    configure_application(application)
    application.setStyle("Fusion")
    application.setStyleSheet(STYLE)
    ipc_client = None
    snapshot_provider = None
    if arguments.server_name or arguments.session_token:
        if not arguments.server_name or not arguments.session_token:
            raise SystemExit("--server-name and --session-token must be used together")
        snapshot_provider = ViewerSnapshotProvider()
        ipc_client = P21IpcClient(
            arguments.server_name,
            arguments.session_token,
            arguments.protocol_version,
        )
        ipc_client.attach_provider(snapshot_provider)
    window = P21IssueExplorerWindow(
        initial_report=arguments.report,
        snapshot_provider=snapshot_provider,
        snapshot_paths=dict(arguments.snapshot),
        ipc_client=ipc_client,
    )
    window.show()
    if ipc_client is not None:
        ipc_client.connect_to_viewer()
    return application.exec()
