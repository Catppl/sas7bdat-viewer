"""Reject retired CDISC side-car artifacts from SASDataViewer packages.

This module is intentionally a packaging-hygiene check.  It does not load a
manifest, inspect an external Checker version, or execute any side-car code.
It only scans the relative paths present in a bundle directory or ZIP archive
and fails when a retired artifact is accidentally left in build output.
"""

from __future__ import annotations

import argparse
import tempfile
import zipfile
from collections.abc import Iterable, Sequence
from pathlib import Path

RETIRED_MANIFEST = "cdisc-rules-checker-manifest.json"
RETIRED_EXECUTABLE = "cdiscruleschecker.exe"
RETIRED_DIRECTORY_NAMES = frozenset(
    {
        "cdisc-sidecar",
        "cdisc-rules-checker",
        "cdisc_rules_checker",
        "cdiscruleschecker",
    }
)

# Keep this list deliberately explicit.  The Core build may retain the shared
# SAS filter renderer, but must not collect any table/analysis implementation.
CORE_DENIED_MODULES = (
    "clinical_data_viewer.controllers.analysis_controller",
    "clinical_data_viewer.controllers.analysis",
    "clinical_data_viewer.ui.analysis_panel",
    "clinical_data_viewer.statistics",
    "clinical_data_viewer.ui.settings_dialog",
    "clinical_data_viewer.integrations.p21",
    "clinical_data_viewer.ae_table",
    "clinical_data_viewer.baseline_characteristics",
    "clinical_data_viewer.categorical",
    "clinical_data_viewer.change_from_baseline",
    "clinical_data_viewer.efficacy_categorical",
    "clinical_data_viewer.efficacy_continuous",
    "clinical_data_viewer.listing",
    "clinical_data_viewer.proc_means",
    "clinical_data_viewer.proc_means_vertical",
    "clinical_data_viewer.rule_based",
    "clinical_data_viewer.shift_table",
    "clinical_data_viewer.codegen.configuration",
    "clinical_data_viewer.codegen.r",
    "clinical_data_viewer.codegen.sas.generator",
    "clinical_data_viewer.codegen.sas.ae_table_generator",
    "clinical_data_viewer.codegen.sas.ae_worst_grade_generator",
    "clinical_data_viewer.codegen.sas.baseline_characteristics_generator",
    "clinical_data_viewer.codegen.sas.categorical_generator",
    "clinical_data_viewer.codegen.sas.change_from_baseline_generator",
    "clinical_data_viewer.codegen.sas.efficacy_categorical_generator",
    "clinical_data_viewer.codegen.sas.efficacy_continuous_generator",
    "clinical_data_viewer.codegen.sas.listing_generator",
    "clinical_data_viewer.codegen.sas.proc_means_generator",
    "clinical_data_viewer.codegen.sas.proc_means_vertical_generator",
    "clinical_data_viewer.codegen.sas.rule_based_generator",
    "clinical_data_viewer.codegen.sas.shift_table_generator",
    "clinical_data_viewer.ui.ae_table_builder",
    "clinical_data_viewer.ui.baseline_characteristics_builder",
    "clinical_data_viewer.ui.categorical_builder",
    "clinical_data_viewer.ui.change_from_baseline_builder",
    "clinical_data_viewer.ui.efficacy_categorical_builder",
    "clinical_data_viewer.ui.efficacy_continuous_builder",
    "clinical_data_viewer.ui.listing_builder",
    "clinical_data_viewer.ui.proc_means_builder",
    "clinical_data_viewer.ui.proc_means_vertical_builder",
    "clinical_data_viewer.ui.rule_based_builder",
    "clinical_data_viewer.ui.shift_table_builder",
    "clinical_data_viewer.ui.table_shell_gallery",
    "clinical_data_viewer.table_artifacts",
)
CORE_DENIED_RESOURCE_MARKERS = (
    "clinical_data_viewer/codegen/sas/templates",
    "clinical_data_viewer/codegen/r/templates",
    "clinical_data_viewer/assets/shells",
    "p21-sidecar",
    "p21_issue_explorer",
    "integrations/p21",
)


def _normalise(relative_path: str) -> tuple[str, ...]:
    """Return path components in a case-insensitive, archive-safe form."""

    cleaned = relative_path.replace("\\", "/").strip("/")
    return tuple(component.casefold() for component in cleaned.split("/") if component)


def _retired_reason(relative_path: str) -> str | None:
    components = _normalise(relative_path)
    if not components:
        return None
    if components[-1] == RETIRED_MANIFEST:
        return "retired CDISC side-car manifest"
    if components[-1] == RETIRED_EXECUTABLE:
        return "retired CDISC side-car executable"
    for component in components:
        if component in RETIRED_DIRECTORY_NAMES:
            return "retired CDISC side-car directory or resource"
    return None


def _iter_directory_paths(bundle: Path) -> Iterable[str]:
    root = bundle.resolve()
    for item in root.rglob("*"):
        if item.is_file():
            yield item.relative_to(root).as_posix()


def _iter_zip_paths(archive: Path) -> Iterable[str]:
    with zipfile.ZipFile(archive) as source:
        yield from (item.filename for item in source.infolist())


def iter_bundle_paths(bundle: Path) -> Iterable[str]:
    """Yield relative file paths from a bundle directory or ZIP archive."""

    if bundle.is_dir():
        yield from _iter_directory_paths(bundle)
        return
    if bundle.is_file() and bundle.suffix.casefold() == ".zip":
        yield from _iter_zip_paths(bundle)
        return
    raise ValueError(f"Bundle must be a directory or .zip file: {bundle}")


def retired_paths(bundle: Path) -> list[tuple[str, str]]:
    """Return all retired artifact paths and their human-readable reasons."""

    matches: list[tuple[str, str]] = []
    for relative_path in iter_bundle_paths(bundle):
        reason = _retired_reason(relative_path)
        if reason is not None:
            matches.append((relative_path, reason))
    return sorted(matches)


def verify_bundle(bundle: Path) -> None:
    """Raise ``ValueError`` if a bundle contains retired CDISC artifacts."""

    matches = retired_paths(bundle)
    if matches:
        details = "; ".join(f"{path} ({reason})" for path, reason in matches)
        raise ValueError(f"Retired CDISC artifacts found in {bundle}: {details}")


def _module_matches(name: str, denied: str) -> bool:
    return name == denied or name.startswith(denied + ".")


def _core_resource_reason(relative_path: str) -> str | None:
    normalised = relative_path.replace("\\", "/").casefold().strip("/")
    for marker in CORE_DENIED_RESOURCE_MARKERS:
        if marker.casefold() in normalised:
            return f"Core-denied resource marker: {marker}"
    return None


def _pyz_module_names(bundle_directory: Path) -> set[str]:
    """Read module names from onedir PYZ archives when PyInstaller is present."""

    try:
        from PyInstaller.archive.readers import CArchiveReader, ZlibArchiveReader
    except ImportError:
        return set()
    names: set[str] = set()
    archives: list[Path] = list(bundle_directory.rglob("*.pyz"))
    # In a normal onedir build the PYZ is embedded in the executable's CArchive
    # rather than emitted as a sibling file.  Inspect both layouts.
    for candidate in bundle_directory.rglob("*"):
        if not candidate.is_file() or candidate.suffix.casefold() == ".pyz":
            continue
        try:
            archive = CArchiveReader(str(candidate))
            payload = archive.extract("PYZ.pyz")
        except Exception:  # noqa: BLE001,S112 - non-PyInstaller files are normal here
            continue
        # Windows does not allow a second reader to open a still-open
        # NamedTemporaryFile.  Write the extracted archive into a temporary
        # directory so the file is closed before PyInstaller reads it.
        with tempfile.TemporaryDirectory(prefix="sasdataviewer-pyz-") as tmp:
            extracted = Path(tmp) / "embedded.pyz"
            extracted.write_bytes(payload)
            reader = ZlibArchiveReader(str(extracted))
            names.update(str(name) for name in reader.toc)
    for archive in archives:
        reader = ZlibArchiveReader(str(archive))
        names.update(str(name) for name in reader.toc)
    return names


def _core_bundle_directory(bundle: Path):
    if bundle.is_dir():
        yield bundle
        return
    if bundle.is_file() and bundle.suffix.casefold() == ".zip":
        with tempfile.TemporaryDirectory(prefix="sasdataviewer-core-verify-") as tmp:
            with zipfile.ZipFile(bundle) as source:
                source.extractall(tmp)
            yield Path(tmp)
        return
    raise ValueError(f"Bundle must be a directory or .zip file: {bundle}")


def core_denied_paths(bundle: Path) -> list[tuple[str, str]]:
    """Return Core-denied resources and frozen Python modules in a bundle."""

    matches: list[tuple[str, str]] = []
    for relative_path in iter_bundle_paths(bundle):
        reason = _core_resource_reason(relative_path)
        if reason is not None:
            matches.append((relative_path, reason))
    for directory in _core_bundle_directory(bundle):
        for module_name in sorted(_pyz_module_names(directory)):
            for denied in CORE_DENIED_MODULES:
                if _module_matches(module_name, denied):
                    matches.append(
                        (module_name, f"Core-denied frozen module: {denied}")
                    )
                    break
    return sorted(set(matches))


def verify_core_bundle(bundle: Path) -> None:
    """Reject removed implementation or resources from a Core bundle."""

    matches = core_denied_paths(bundle)
    if matches:
        details = "; ".join(f"{path} ({reason})" for path, reason in matches)
        raise ValueError(f"Core-denied artifacts found in {bundle}: {details}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Verify that a SASDataViewer bundle has no retired CDISC artifacts"
    )
    parser.add_argument("bundle", type=Path, help="Bundle directory or ZIP archive")
    parser.add_argument(
        "--edition",
        choices=("base", "core"),
        default="base",
        help="Additional edition-specific checks (default: retired sidecar check only)",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    arguments = build_parser().parse_args(argv)
    verify_bundle(arguments.bundle)
    if arguments.edition == "core":
        verify_core_bundle(arguments.bundle)
        print(f"Verified Core module/resource isolation: {arguments.bundle}")
    else:
        print(f"Verified no retired CDISC artifacts: {arguments.bundle}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
