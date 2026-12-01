from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

RUNTIME_MANIFEST = "runtime-manifest.json"
DEFAULT_TRUSTED_HOSTS = ("pypi.org", "files.pythonhosted.org")
RUNTIME_ID_PATTERN = re.compile(r"[A-Za-z0-9._-]{1,100}\Z")


class RuntimeSetupError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class RuntimeStep:
    label: str
    command: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ManagedRuntimeConfig:
    core_root: Path
    requirements_path: Path
    runtime_id: str
    trusted_hosts: tuple[str, ...] = DEFAULT_TRUSTED_HOSTS
    component_root: Path | None = None

    def validate(self) -> None:
        if not (self.core_root / "core.py").is_file():
            raise RuntimeSetupError("The packaged CORE directory is incomplete.")
        if not self.requirements_path.is_file():
            raise RuntimeSetupError("The packaged CORE requirements file is missing.")
        if not RUNTIME_ID_PATTERN.fullmatch(self.runtime_id):
            raise RuntimeSetupError("The managed runtime ID is invalid.")
        if not self.trusted_hosts or any(
            not host.strip() or any(character.isspace() for character in host)
            for host in self.trusted_hosts
        ):
            raise RuntimeSetupError("The pip trusted-host configuration is invalid.")

    @property
    def root(self) -> Path:
        if self.component_root is not None:
            base = self.component_root
        else:
            local_app_data = os.environ.get("LOCALAPPDATA")
            if not local_app_data:
                raise RuntimeSetupError(
                    "LOCALAPPDATA is unavailable; the managed runtime cannot be installed."
                )
            base = Path(local_app_data) / "SASDataViewer" / "components"
        return base / "cdisc-runtime" / self.runtime_id

    @property
    def python_executable(self) -> Path:
        return self.root / "Scripts" / "python.exe"

    @property
    def manifest_path(self) -> Path:
        return self.root / RUNTIME_MANIFEST

    @property
    def requirements_sha256(self) -> str:
        return _sha256_file(self.requirements_path)


class ManagedRuntimeManager:
    def __init__(self, config: ManagedRuntimeConfig) -> None:
        config.validate()
        self.config = config

    def is_ready(self) -> bool:
        if not self.config.python_executable.is_file():
            return False
        try:
            value = json.loads(self.config.manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return False
        return value == self._manifest_payload()

    def installation_steps(self) -> tuple[RuntimeStep, ...]:
        launcher = shutil.which("py")
        if launcher:
            prefix = (launcher, "-3.12")
        else:
            launcher = shutil.which("python")
            if not launcher:
                raise RuntimeSetupError(
                    "Python 3.12 was not found. Install Python 3.12 x64 and try again."
                )
            prefix = (launcher,)
        self.config.root.parent.mkdir(parents=True, exist_ok=True)
        trusted = tuple(
            argument
            for host in self.config.trusted_hosts
            for argument in ("--trusted-host", host)
        )
        return (
            RuntimeStep(
                "Checking Python 3.12",
                (
                    *prefix,
                    "-c",
                    "import sys; assert sys.version_info[:2] == (3, 12)",
                ),
            ),
            RuntimeStep(
                "Creating the private CDISC runtime",
                (*prefix, "-m", "venv", str(self.config.root)),
            ),
            RuntimeStep(
                "Installing fixed CORE dependencies",
                (
                    str(self.config.python_executable),
                    "-m",
                    "pip",
                    "install",
                    "--disable-pip-version-check",
                    *trusted,
                    "-r",
                    str(self.config.requirements_path),
                ),
            ),
            RuntimeStep(
                "Verifying CORE Engine v1.0.0",
                (
                    str(self.config.python_executable),
                    str(self.config.core_root / "core.py"),
                    "version",
                ),
            ),
        )

    def finalize(self, probe_output: str) -> None:
        if probe_output.strip() != "1.0.0":
            raise RuntimeSetupError(
                "CORE runtime verification did not return Engine version 1.0.0."
            )
        self.config.manifest_path.write_text(
            json.dumps(self._manifest_payload(), indent=2) + "\n",
            encoding="utf-8",
        )

    def remove_incomplete(self) -> None:
        root = self.config.root.resolve()
        if root.name == self.config.runtime_id and root.parent.name == "cdisc-runtime":
            shutil.rmtree(root, ignore_errors=True)

    def _manifest_payload(self) -> dict[str, object]:
        return {
            "runtime_id": self.config.runtime_id,
            "python_version": "3.12",
            "engine_version": "1.0.0",
            "requirements_sha256": self.config.requirements_sha256,
            "trusted_hosts": list(self.config.trusted_hosts),
        }


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()
