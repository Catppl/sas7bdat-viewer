from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from . import __version__
from .engines.base import CancellationToken
from .models import StagedValidationJob, ValidationRequest
from .models.run import DOMAIN_PATTERN

COPY_CHUNK_SIZE = 4 * 1024 * 1024


def infer_domain_from_path(path: Path) -> str:
    candidate = path.stem.strip().upper()
    return candidate if DOMAIN_PATTERN.fullmatch(candidate) else ""


class DatasetStager:
    """Create traceable run metadata without copying the source SDTM study."""

    def __init__(self, root: Path | None = None) -> None:
        default_root = (
            Path(tempfile.gettempdir()) / "sasdataviewer" / "cdisc-rules-checker"
        )
        self.root = (root or default_root).resolve()

    def prepare(
        self,
        request: ValidationRequest,
        cancellation: CancellationToken,
    ) -> StagedValidationJob:
        request.validate()
        cancellation.raise_if_cancelled()
        run_id = uuid4().hex
        run_dir = self.root / run_id
        input_dir = run_dir / "input"
        output_dir = run_dir / "output"
        logs_dir = run_dir / "logs"
        supplemental_dir = run_dir / "supplemental"
        for directory in (input_dir, output_dir, logs_dir, supplemental_dir):
            directory.mkdir(parents=True, exist_ok=False)

        staged_dataset_path = request.source_path.resolve()
        staged_define_path = (
            request.define_xml_path.resolve()
            if request.define_xml_path is not None
            else None
        )
        try:
            source_sha256 = source_digest(request, cancellation)
            manifest_path = run_dir / "run-manifest.json"
            manifest = self._manifest(
                request=request,
                run_id=run_id,
                run_dir=run_dir,
                staged_dataset_path=staged_dataset_path,
                staged_define_path=staged_define_path,
                source_sha256=source_sha256,
            )
            manifest_path.write_text(
                json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            cancellation.raise_if_cancelled()
            return StagedValidationJob(
                run_id=run_id,
                request=request,
                run_dir=run_dir,
                input_dir=input_dir,
                output_dir=output_dir,
                logs_dir=logs_dir,
                supplemental_dir=supplemental_dir,
                staged_dataset_path=staged_dataset_path,
                staged_define_path=staged_define_path,
                manifest_path=manifest_path,
                source_sha256=source_sha256,
            )
        except Exception:
            shutil.rmtree(run_dir, ignore_errors=True)
            raise

    def release(self, job: StagedValidationJob) -> None:
        self.release_path(job.run_dir)

    def release_path(self, run_dir: Path) -> None:
        resolved = run_dir.resolve()
        try:
            resolved.relative_to(self.root)
        except ValueError as error:
            raise ValueError(
                "Refusing to remove a run outside the staging root."
            ) from error
        if resolved == self.root:
            raise ValueError("Refusing to remove the staging root itself.")
        shutil.rmtree(resolved, ignore_errors=True)

    def _manifest(
        self,
        *,
        request: ValidationRequest,
        run_id: str,
        run_dir: Path,
        staged_dataset_path: Path,
        staged_define_path: Path | None,
        source_sha256: str,
    ) -> dict[str, object]:
        stats = [path.stat() for path in request.dataset_paths]
        return {
            "schema_version": 1,
            "run_id": run_id,
            "created_at": datetime.now(UTC).isoformat(),
            "component_version": __version__,
            "scope": "full-sdtm-study-validation",
            "standard": "SDTMIG",
            "standard_version": request.standard_version,
            "domain": request.normalized_domain,
            "source": {
                "path": str(request.source_path.resolve()),
                "size": sum(stat.st_size for stat in stats),
                "modified_ns": max(stat.st_mtime_ns for stat in stats),
                "sha256": source_sha256,
                "datasets": [path.name for path in request.dataset_paths],
            },
            "staging": {
                "run_dir": str(run_dir),
                "dataset_directory": str(staged_dataset_path),
                "define_xml_path": (
                    str(staged_define_path) if staged_define_path else None
                ),
                "copy_mode": "direct-read-only",
            },
            "controlled_terminology": list(request.controlled_terminology),
            "dictionaries": {
                name: str(path.resolve())
                for name, path in sorted(request.dictionary_paths.items())
            },
        }


def source_digest(
    request: ValidationRequest,
    cancellation: CancellationToken | None = None,
) -> str:
    """Hash all source datasets and optional Define-XML without copying them."""

    digest = hashlib.sha256()
    paths = [(path.name, path) for path in request.dataset_paths]
    if request.define_xml_path is not None:
        paths.append(("__define__.xml", request.define_xml_path))
    for name, path in sorted(paths, key=lambda item: item[0].casefold()):
        encoded_name = name.encode("utf-8")
        digest.update(len(encoded_name).to_bytes(8, "big"))
        digest.update(encoded_name)
        with path.open("rb") as stream:
            while chunk := stream.read(COPY_CHUNK_SIZE):
                if cancellation is not None:
                    cancellation.raise_if_cancelled()
                digest.update(chunk)
    return digest.hexdigest()
