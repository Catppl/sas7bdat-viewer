from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .protocol import PROTOCOL_VERSION


class ManifestError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class CdiscSidecarManifest:
    path: Path
    executable: Path
    arguments: tuple[str, ...]
    protocol_version: int
    sha256: str
    rules_revision: str
    rules_path: Path
    rules_sha256: str
    runtime_mode: str = "bundled"
    runtime_requirements_path: Path | None = None
    runtime_requirements_sha256: str = ""

    def verify_integrity(self) -> None:
        if not self.executable.is_file() or not self.rules_path.exists():
            raise ManifestError("CDISC side-car or rules files are missing.")
        if _sha256_file(self.executable).casefold() != self.sha256.casefold():
            raise ManifestError(
                "CDISC side-car executable failed integrity validation."
            )
        if _sha256_tree(self.rules_path).casefold() != self.rules_sha256.casefold():
            raise ManifestError("CDISC rules failed integrity validation.")
        if self.runtime_mode == "managed-pip" and (
            self.runtime_requirements_path is None
            or not self.runtime_requirements_path.is_file()
            or _sha256_file(self.runtime_requirements_path).casefold()
            != self.runtime_requirements_sha256.casefold()
        ):
            raise ManifestError(
                "CDISC managed runtime requirements failed integrity validation."
            )

    @classmethod
    def read(cls, path: Path | str) -> CdiscSidecarManifest:
        manifest_path = Path(path).resolve()
        try:
            value: Any = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise ManifestError(
                f"Cannot read CDISC side-car manifest: {error}"
            ) from error
        if not isinstance(value, dict):
            raise ManifestError("CDISC side-car manifest root must be an object.")
        if value.get("protocol_version") != PROTOCOL_VERSION:
            raise ManifestError("CDISC side-car protocol version is incompatible.")
        if value.get("validation_available") is not True:
            raise ManifestError("CDISC validation is not enabled by this build.")
        raw_executable = value.get("executable")
        raw_hash = value.get("executable_sha256")
        raw_arguments = value.get("arguments", [])
        rules_revision = value.get("rules_revision")
        raw_rules_path = value.get("rules_path")
        rules_sha256 = value.get("rules_sha256")
        runtime_mode = value.get("runtime_mode", "bundled")
        raw_runtime_requirements = value.get("runtime_requirements_path", "")
        runtime_requirements_sha256 = value.get("runtime_requirements_sha256", "")
        if not isinstance(raw_executable, str) or not raw_executable.strip():
            raise ManifestError("CDISC side-car executable is missing.")
        if not _is_sha256(raw_hash):
            raise ManifestError("CDISC side-car executable SHA-256 is invalid.")
        if not isinstance(raw_arguments, list) or not all(
            isinstance(item, str) for item in raw_arguments
        ):
            raise ManifestError("CDISC side-car arguments must be an array of strings.")
        if not isinstance(rules_revision, str) or not rules_revision.strip():
            raise ManifestError("CDISC rules revision is missing.")
        if not isinstance(raw_rules_path, str) or not raw_rules_path.strip():
            raise ManifestError("CDISC rules path is missing.")
        if not _is_sha256(rules_sha256):
            raise ManifestError("CDISC rules SHA-256 is invalid.")
        if runtime_mode not in {"bundled", "managed-pip"}:
            raise ManifestError("CDISC runtime mode is invalid.")
        executable = (manifest_path.parent / raw_executable).resolve()
        try:
            executable.relative_to(manifest_path.parent)
        except ValueError as error:
            raise ManifestError(
                "CDISC side-car executable must stay beside the manifest."
            ) from error
        if not executable.is_file():
            raise ManifestError("CDISC side-car executable does not exist.")
        rules_path = (manifest_path.parent / raw_rules_path).resolve()
        try:
            rules_path.relative_to(manifest_path.parent)
        except ValueError as error:
            raise ManifestError(
                "CDISC rules path must stay beside the manifest."
            ) from error
        if not rules_path.exists():
            raise ManifestError("CDISC rules path does not exist.")
        runtime_requirements_path = None
        if runtime_mode == "managed-pip":
            if (
                not isinstance(raw_runtime_requirements, str)
                or not raw_runtime_requirements.strip()
                or not _is_sha256(runtime_requirements_sha256)
            ):
                raise ManifestError(
                    "CDISC managed runtime requirements metadata is invalid."
                )
            runtime_requirements_path = (
                manifest_path.parent / raw_runtime_requirements
            ).resolve()
            try:
                runtime_requirements_path.relative_to(manifest_path.parent)
            except ValueError as error:
                raise ManifestError(
                    "CDISC managed runtime requirements must stay beside the manifest."
                ) from error
        manifest = cls(
            manifest_path,
            executable,
            tuple(raw_arguments),
            PROTOCOL_VERSION,
            raw_hash.casefold(),
            rules_revision.strip(),
            rules_path,
            rules_sha256.casefold(),
            runtime_mode,
            runtime_requirements_path,
            runtime_requirements_sha256.casefold(),
        )
        manifest.verify_integrity()
        return manifest


def discover_sidecar_manifest(root: Path) -> CdiscSidecarManifest | None:
    path = root / "cdisc-rules-checker-manifest.json"
    try:
        return CdiscSidecarManifest.read(path)
    except ManifestError:
        return None


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(4 * 1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def _sha256_tree(path: Path) -> str:
    if path.is_file():
        return _sha256_file(path)
    files = sorted(item for item in path.rglob("*") if item.is_file())
    if not files:
        raise ManifestError("CDISC rules path contains no files.")
    digest = hashlib.sha256()
    for item in files:
        relative = item.relative_to(path).as_posix().encode("utf-8")
        digest.update(len(relative).to_bytes(8, "big"))
        digest.update(relative)
        digest.update(bytes.fromhex(_sha256_file(item)))
    return digest.hexdigest()


def _is_sha256(value: object) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(character in "0123456789abcdefABCDEF" for character in value)
    )
