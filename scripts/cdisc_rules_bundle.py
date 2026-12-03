from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from collections.abc import Sequence
from pathlib import Path

PROTOCOL_VERSION = 1
VIEWER_EXECUTABLE = "SASDataViewer.exe"
SIDECAR_EXECUTABLE = "CdiscRulesChecker.exe"
MANIFEST_NAME = "cdisc-rules-checker-manifest.json"
SIDECAR_DIRECTORY = "cdisc-sidecar"
CORE_DIRECTORY = "_internal/core"
CORE_PYTHON_DIRECTORY = "_internal/core-python"
RULE_CATALOG_RELATIVE = (
    f"{SIDECAR_DIRECTORY}/_internal/resources/core-rule-catalog.json"
)
MANAGED_TRUSTED_HOSTS = ("pypi.org", "files.pythonhosted.org")


def digest_file(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as source:
        while chunk := source.read(1024 * 1024):
            hasher.update(chunk)
    return hasher.hexdigest()


def digest_tree(path: Path) -> str:
    root = path.resolve()
    if root.is_file():
        return digest_file(root)
    if not root.is_dir():
        raise ValueError(f"Hash target does not exist: {path}")
    hasher = hashlib.sha256()
    files = sorted(item for item in root.rglob("*") if item.is_file())
    if not files:
        raise ValueError("Rules path must contain at least one file.")
    for item in files:
        relative = item.relative_to(root).as_posix().encode("utf-8")
        hasher.update(len(relative).to_bytes(8, "big"))
        hasher.update(relative)
        hasher.update(bytes.fromhex(digest_file(item)))
    return hasher.hexdigest()


def _viewer_internal(bundle: Path) -> Path:
    root = bundle.resolve()
    executable = root / VIEWER_EXECUTABLE
    internal = root / "_internal"
    if not executable.is_file() or not internal.is_dir():
        raise ValueError(
            "Viewer bundle must contain SASDataViewer.exe and an _internal directory."
        )
    return internal


def _relative_child(path: Path, root: Path, description: str) -> Path:
    try:
        return path.resolve().relative_to(root.resolve())
    except ValueError as error:
        raise ValueError(f"{description} must stay inside {root}.") from error


def stage_cdisc_sidecar(
    viewer_bundle: Path,
    sidecar_bundle: Path,
    core_root: Path,
    core_python_runtime: Path | None,
    rules_path: Path,
    rules_revision: str,
    *,
    runtime_mode: str = "bundled",
) -> Path:
    internal = _viewer_internal(viewer_bundle)
    source = sidecar_bundle.resolve()
    if (
        not (source / SIDECAR_EXECUTABLE).is_file()
        or not (source / "_internal").is_dir()
    ):
        raise ValueError(
            "Side-car bundle must contain CdiscRulesChecker.exe and an _internal "
            "directory."
        )
    catalog_source = source / "_internal" / "resources" / "core-rule-catalog.json"
    if not catalog_source.is_file():
        raise ValueError(
            "CDISC side-car bundle is missing the permanent CORE rule catalog."
        )
    core_source = core_root.resolve()
    if not (core_source / "core.py").is_file():
        raise ValueError("CORE root must contain core.py.")
    if runtime_mode not in {"bundled", "managed-pip"}:
        raise ValueError("Runtime mode must be bundled or managed-pip.")
    runtime_source = None
    if runtime_mode == "bundled":
        if core_python_runtime is None:
            raise ValueError("Bundled mode requires a portable CORE Python runtime.")
        runtime_source = core_python_runtime.resolve()
        if not (runtime_source / "python.exe").is_file():
            raise ValueError("Portable CORE Python runtime must contain python.exe.")
    requirements_source = core_source / "requirements.txt"
    if runtime_mode == "managed-pip" and not requirements_source.is_file():
        raise ValueError("Managed-pip mode requires CORE requirements.txt.")
    rules_source = rules_path.resolve()
    rules_relative = _relative_child(rules_source, core_source, "Rules path")
    if not rules_revision.strip():
        raise ValueError("Rules revision must not be empty.")

    target = internal / SIDECAR_DIRECTORY
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(source, target)
    packaged_core = target / CORE_DIRECTORY
    shutil.copytree(core_source, packaged_core)
    if runtime_source is not None:
        packaged_runtime = target / CORE_PYTHON_DIRECTORY
        shutil.copytree(runtime_source, packaged_runtime)

    executable = target / SIDECAR_EXECUTABLE
    packaged_rules = packaged_core / rules_relative
    rules_sha256 = digest_tree(packaged_rules)
    executable_relative = f"{SIDECAR_DIRECTORY}/{SIDECAR_EXECUTABLE}"
    core_relative = f"{SIDECAR_DIRECTORY}/{CORE_DIRECTORY}"
    python_relative = f"{SIDECAR_DIRECTORY}/{CORE_PYTHON_DIRECTORY}/python.exe"
    rules_manifest_path = f"{core_relative}/{rules_relative.as_posix()}"
    requirements_relative = f"{core_relative}/requirements.txt"
    requirements_sha256 = (
        digest_file(packaged_core / "requirements.txt")
        if runtime_mode == "managed-pip"
        else ""
    )
    runtime_id = (
        f"core-1.0.0-{requirements_sha256[:12]}"
        if runtime_mode == "managed-pip"
        else ""
    )
    if runtime_mode == "managed-pip":
        runtime_arguments = [
            "--runtime-mode",
            "managed-pip",
            "--runtime-requirements",
            requirements_relative,
            "--runtime-id",
            runtime_id,
            *(
                argument
                for host in MANAGED_TRUSTED_HOSTS
                for argument in ("--trusted-host", host)
            ),
        ]
    else:
        runtime_arguments = ["--core-python", python_relative]
    manifest = internal / MANIFEST_NAME
    manifest.write_text(
        json.dumps(
            {
                "component": "cdisc-rules-checker",
                "component_version": "0.1.0",
                "development_phase": "P6-windows-bundle",
                "engine_mode": "verisian-core-sql",
                "engine_version": "1.0.0",
                "runtime_mode": runtime_mode,
                "runtime_id": runtime_id,
                "runtime_requirements_path": (
                    requirements_relative if runtime_mode == "managed-pip" else ""
                ),
                "runtime_requirements_sha256": requirements_sha256,
                "executable": executable_relative,
                "executable_sha256": digest_file(executable),
                "arguments": [
                    "--core-root",
                    core_relative,
                    "--rule-catalog",
                    RULE_CATALOG_RELATIVE,
                    *runtime_arguments,
                    "--rules-revision",
                    rules_revision.strip(),
                    "--rules-sha256",
                    rules_sha256,
                ],
                "rules_revision": rules_revision.strip(),
                "rules_path": rules_manifest_path,
                "rules_sha256": rules_sha256,
                "protocol_version": PROTOCOL_VERSION,
                "target_platform": "windows-11-x64",
                "supported_standard": "SDTMIG",
                "supported_standard_versions": ["3.2", "3.3", "3.4"],
                "supported_formats": ["xpt", "sas7bdat"],
                "validation_available": True,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return manifest


def verify_bundle(viewer_bundle: Path, *, expect_cdisc: bool) -> None:
    internal = _viewer_internal(viewer_bundle)
    manifest = internal / MANIFEST_NAME
    sidecar = internal / SIDECAR_DIRECTORY
    if not expect_cdisc:
        if manifest.exists() or sidecar.exists():
            raise ValueError("Bundle unexpectedly contains the CDISC side-car.")
        return
    if not manifest.is_file():
        raise ValueError("CDISC bundle is missing its side-car manifest.")
    try:
        value = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"CDISC side-car manifest is invalid: {error}") from error
    if value.get("protocol_version") != PROTOCOL_VERSION:
        raise ValueError("CDISC side-car protocol version is incompatible.")
    if value.get("validation_available") is not True:
        raise ValueError("CDISC validation is not enabled by this bundle.")
    executable = _manifest_file(internal, value.get("executable"), "executable")
    rules = _manifest_path(internal, value.get("rules_path"), "rules")
    _manifest_file(internal, RULE_CATALOG_RELATIVE, "CORE rule catalog")
    if value.get("executable_sha256") != digest_file(executable):
        raise ValueError("CDISC side-car executable failed SHA-256 verification.")
    if value.get("rules_sha256") != digest_tree(rules):
        raise ValueError("CDISC rules failed SHA-256 verification.")
    arguments = value.get("arguments")
    if not isinstance(arguments, list) or not all(
        isinstance(item, str) for item in arguments
    ):
        raise ValueError("CDISC side-car arguments are invalid.")
    expected_core = f"{SIDECAR_DIRECTORY}/{CORE_DIRECTORY}"
    expected_python = f"{SIDECAR_DIRECTORY}/{CORE_PYTHON_DIRECTORY}/python.exe"
    expected_arguments = [
        "--core-root",
        expected_core,
        "--rule-catalog",
        RULE_CATALOG_RELATIVE,
    ]
    runtime_mode = value.get("runtime_mode")
    if runtime_mode == "bundled":
        expected_arguments.extend(["--core-python", expected_python])
    elif runtime_mode == "managed-pip":
        requirements = _manifest_file(
            internal, f"{expected_core}/requirements.txt", "CORE requirements"
        )
        requirements_sha256 = digest_file(requirements)
        runtime_id = f"core-1.0.0-{requirements_sha256[:12]}"
        if (
            value.get("runtime_id") != runtime_id
            or value.get("runtime_requirements_path")
            != f"{expected_core}/requirements.txt"
            or value.get("runtime_requirements_sha256") != requirements_sha256
        ):
            raise ValueError("CDISC managed runtime metadata is invalid.")
        expected_arguments.extend(
            [
                "--runtime-mode",
                "managed-pip",
                "--runtime-requirements",
                f"{expected_core}/requirements.txt",
                "--runtime-id",
                runtime_id,
                *(
                    argument
                    for host in MANAGED_TRUSTED_HOSTS
                    for argument in ("--trusted-host", host)
                ),
            ]
        )
    else:
        raise ValueError("CDISC runtime mode is invalid.")
    expected_arguments.extend(
        [
            "--rules-revision",
            value.get("rules_revision"),
            "--rules-sha256",
            value.get("rules_sha256"),
        ]
    )
    if arguments != expected_arguments:
        raise ValueError("CDISC side-car arguments do not match the bundle contract.")
    core = _manifest_path(internal, expected_core, "CORE root")
    if not (core / "core.py").is_file():
        raise ValueError("CDISC Engine bundle is incomplete.")
    if runtime_mode == "bundled":
        runtime = _manifest_path(
            internal, f"{SIDECAR_DIRECTORY}/{CORE_PYTHON_DIRECTORY}", "CORE runtime"
        )
        if not (runtime / "python.exe").is_file():
            raise ValueError("CDISC Engine bundle is incomplete.")


def _manifest_path(root: Path, value: object, description: str) -> Path:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"CDISC {description} path is invalid.")
    path = (root / value).resolve()
    _relative_child(path, root, f"CDISC {description} path")
    if not path.exists():
        raise ValueError(f"CDISC {description} path does not exist.")
    return path


def _manifest_file(root: Path, value: object, description: str) -> Path:
    path = _manifest_path(root, value, description)
    if not path.is_file():
        raise ValueError(f"CDISC {description} must be a file.")
    return path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Stage and verify CDISC Rules Checker Windows bundles"
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    stage = subparsers.add_parser("stage")
    stage.add_argument("--viewer-bundle", required=True, type=Path)
    stage.add_argument("--sidecar-bundle", required=True, type=Path)
    stage.add_argument("--core-root", required=True, type=Path)
    stage.add_argument("--core-python-runtime", type=Path)
    stage.add_argument(
        "--runtime-mode",
        choices=("bundled", "managed-pip"),
        default="bundled",
    )
    stage.add_argument("--rules-path", required=True, type=Path)
    stage.add_argument("--rules-revision", required=True)
    verify = subparsers.add_parser("verify")
    verify.add_argument("--viewer-bundle", required=True, type=Path)
    verify.add_argument("--edition", choices=("base", "cdisc"), required=True)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    arguments = build_parser().parse_args(argv)
    if arguments.command == "stage":
        manifest = stage_cdisc_sidecar(
            arguments.viewer_bundle,
            arguments.sidecar_bundle,
            arguments.core_root,
            arguments.core_python_runtime,
            arguments.rules_path,
            arguments.rules_revision,
            runtime_mode=arguments.runtime_mode,
        )
        print(f"CDISC manifest: {manifest}")
    else:
        verify_bundle(
            arguments.viewer_bundle, expect_cdisc=arguments.edition == "cdisc"
        )
        print(f"Verified {arguments.edition} CDISC bundle: {arguments.viewer_bundle}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
