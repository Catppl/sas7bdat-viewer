from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from . import __version__
from .engines import (
    CoreSqlEngineAdapter,
    CoreSqlEngineConfig,
    EngineAdapter,
    FakeEngineAdapter,
)
from .integration import CdiscIpcClient
from .manifest import probe_payload
from .rule_catalog import RuleCatalog
from .runtime import (
    DEFAULT_TRUSTED_HOSTS,
    ManagedRuntimeConfig,
    ManagedRuntimeManager,
    RuntimeSetupError,
)
from .ui import CdiscRulesCheckerWindow
from .ui.runtime_setup import ensure_managed_runtime
from .ui.theme import STYLE


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="CDISC Rules Checker side-car")
    parser.add_argument(
        "--source",
        type=Path,
        help="Preselect an SDTM dataset folder",
    )
    parser.add_argument(
        "--domain",
        help="Deprecated single-dataset option; ignored for study validation",
    )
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
    parser.add_argument(
        "--runtime-mode",
        choices=("bundled", "managed-pip"),
        default="bundled",
        help="Use a bundled Python runtime or install a managed runtime once",
    )
    parser.add_argument(
        "--runtime-requirements",
        type=Path,
        help="Fixed CORE requirements used by managed-pip mode",
    )
    parser.add_argument("--runtime-id", help="Versioned managed runtime identifier")
    parser.add_argument(
        "--trusted-host",
        action="append",
        default=[],
        help="Host trusted by pip while installing the managed runtime",
    )
    parser.add_argument(
        "--rules-revision",
        default="unverified-development-cache",
        help="Traceability label for the bundled CORE rules/cache",
    )
    parser.add_argument(
        "--rules-sha256",
        default="",
        help="Build-time SHA-256 for the approved bundled rules/cache",
    )
    parser.add_argument(
        "--rule-catalog",
        type=Path,
        help="Optional local CORE-to-SDTMIG metadata catalog",
    )
    parser.add_argument("--server-name", help=argparse.SUPPRESS)
    parser.add_argument("--session-token", help=argparse.SUPPRESS)
    parser.add_argument(
        "--protocol-version",
        type=int,
        default=1,
        help=argparse.SUPPRESS,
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


def rule_catalog_from_arguments(arguments: argparse.Namespace) -> RuleCatalog:
    catalog_path = arguments.rule_catalog
    if catalog_path is None:
        bundle_root = getattr(sys, "_MEIPASS", None)
        if bundle_root:
            catalog_path = Path(bundle_root) / "resources" / "core-rule-catalog.json"
        else:
            catalog_path = (
                Path(__file__).resolve().parents[2]
                / "resources"
                / "core-rule-catalog.json"
            )
    return RuleCatalog.load(catalog_path)


def engine_from_arguments(arguments: argparse.Namespace) -> EngineAdapter:
    core_root = arguments.core_root.resolve() if arguments.core_root else None
    core_python = arguments.core_python.resolve() if arguments.core_python else None
    if bool(core_root) != bool(core_python):
        raise SystemExit("--core-root and --core-python must be used together")
    if core_root is not None and core_python is not None:
        return CoreSqlEngineAdapter(
            CoreSqlEngineConfig(
                python_executable=core_python,
                core_script=core_root / "core.py",
                rules_revision=arguments.rules_revision,
                rules_sha256=arguments.rules_sha256,
            )
        )
    return FakeEngineAdapter()


def managed_runtime_from_arguments(
    arguments: argparse.Namespace,
) -> ManagedRuntimeManager | None:
    if arguments.runtime_mode != "managed-pip":
        return None
    if (
        arguments.core_root is None
        or arguments.runtime_requirements is None
        or not arguments.runtime_id
    ):
        raise RuntimeSetupError(
            "managed-pip mode requires --core-root, --runtime-requirements, "
            "and --runtime-id"
        )
    if arguments.core_python is not None:
        raise RuntimeSetupError(
            "managed-pip mode cannot be combined with --core-python"
        )
    core_root = arguments.core_root.resolve()
    requirements_path = arguments.runtime_requirements.resolve()
    return ManagedRuntimeManager(
        ManagedRuntimeConfig(
            core_root=core_root,
            requirements_path=requirements_path,
            runtime_id=arguments.runtime_id,
            trusted_hosts=tuple(arguments.trusted_host) or DEFAULT_TRUSTED_HOSTS,
        )
    )


def main(argv: Sequence[str] | None = None) -> int:
    arguments = build_parser().parse_args(argv)
    if arguments.smoke_test:
        return 0
    try:
        runtime_manager = managed_runtime_from_arguments(arguments)
    except RuntimeSetupError as error:
        raise SystemExit(str(error)) from error
    if arguments.probe_json:
        if runtime_manager is not None and not runtime_manager.is_ready():
            payload = probe_payload()
            payload.update(
                {
                    "engine_mode": "managed-pip",
                    "managed_runtime_ready": False,
                }
            )
            print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
            return 0
        if runtime_manager is not None:
            arguments.core_python = runtime_manager.config.python_executable
        engine = engine_from_arguments(arguments)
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
    if runtime_manager is not None:
        runtime_python = ensure_managed_runtime(runtime_manager)
        if runtime_python is None:
            return 2
        arguments.core_python = runtime_python
    engine = engine_from_arguments(arguments)
    if bool(arguments.server_name) != bool(arguments.session_token):
        raise SystemExit("--server-name and --session-token must be used together")
    ipc_client = None
    if arguments.server_name and arguments.session_token:
        ipc_client = CdiscIpcClient(
            arguments.server_name,
            arguments.session_token,
            arguments.protocol_version,
        )
    window = CdiscRulesCheckerWindow(
        engine=engine,
        rule_catalog=rule_catalog_from_arguments(arguments),
        initial_source=arguments.source,
        initial_domain=arguments.domain or "",
        ipc_client=ipc_client,
    )
    if ipc_client is not None:
        ipc_client.shutdown_requested.connect(window.close)
    window.show()
    if ipc_client is not None:
        ipc_client.connect_to_viewer()
    return application.exec()
