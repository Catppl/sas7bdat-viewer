from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from . import __version__
from .engines import CoreSqlEngineAdapter, CoreSqlEngineConfig, FakeEngineAdapter
from .manifest import probe_payload
from .ui import CdiscRulesCheckerWindow
from .ui.theme import STYLE


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="CDISC Rules Checker side-car")
    parser.add_argument("--source", type=Path, help="Preselect one source dataset")
    parser.add_argument("--domain", help="Preselect the SDTM domain")
    parser.add_argument(
        "--core-root",
        type=Path,
        help="Developer mode: path to a Verisian CORE source checkout",
    )
    parser.add_argument(
        "--core-python",
        type=Path,
        help="Developer mode: Python 3.12 executable for Verisian CORE",
    )
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--smoke-test", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--probe-json", action="store_true", help=argparse.SUPPRESS)
    return parser


def icon_path() -> Path:
    bundle_root = getattr(sys, "_MEIPASS", None)
    root = Path(bundle_root) if bundle_root else Path(__file__).resolve().parents[4]
    return root / "assets" / "SASDataViewer.ico"


def configure_application(application: QApplication) -> None:
    application.setApplicationName("CDISC Rules Checker")
    application.setWindowIcon(QIcon(str(icon_path())))


def engine_from_arguments(arguments: argparse.Namespace):
    if bool(arguments.core_root) != bool(arguments.core_python):
        raise SystemExit("--core-root and --core-python must be used together")
    if arguments.core_root is not None and arguments.core_python is not None:
        return CoreSqlEngineAdapter(
            CoreSqlEngineConfig(
                python_executable=arguments.core_python,
                core_script=arguments.core_root / "core.py",
            )
        )
    return FakeEngineAdapter()


def main(argv: Sequence[str] | None = None) -> int:
    arguments = build_parser().parse_args(argv)
    if arguments.smoke_test:
        return 0
    engine = engine_from_arguments(arguments)
    if arguments.probe_json:
        engine_probe = None
        if isinstance(engine, CoreSqlEngineAdapter):
            engine_probe = engine.probe()
        print(
            json.dumps(
                probe_payload(engine_probe),
                ensure_ascii=False,
                sort_keys=True,
            )
        )
        return 0
    application = QApplication.instance() or QApplication(sys.argv[:1])
    configure_application(application)
    application.setStyle("Fusion")
    application.setStyleSheet(STYLE)
    window = CdiscRulesCheckerWindow(
        engine=engine,
        initial_source=arguments.source,
        initial_domain=arguments.domain or "",
    )
    window.show()
    return application.exec()
