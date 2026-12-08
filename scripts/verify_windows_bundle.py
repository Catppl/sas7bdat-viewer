"""Reject retired CDISC side-car artifacts from SASDataViewer packages.

This module is intentionally a packaging-hygiene check.  It does not load a
manifest, inspect an external Checker version, or execute any side-car code.
It only scans the relative paths present in a bundle directory or ZIP archive
and fails when a retired artifact is accidentally left in build output.
"""

from __future__ import annotations

import argparse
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


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Verify that a SASDataViewer bundle has no retired CDISC artifacts"
    )
    parser.add_argument("bundle", type=Path, help="Bundle directory or ZIP archive")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    arguments = build_parser().parse_args(argv)
    verify_bundle(arguments.bundle)
    print(f"Verified no retired CDISC artifacts: {arguments.bundle}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
