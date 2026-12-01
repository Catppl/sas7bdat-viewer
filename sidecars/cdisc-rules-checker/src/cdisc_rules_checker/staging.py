from __future__ import annotations

import hashlib
import json
import os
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
    """Create an isolated, traceable input workspace for one dataset."""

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

        extension = request.source_path.suffix.casefold()
        staged_dataset_path = (
            input_dir / f"{request.normalized_domain.casefold()}{extension}"
        )
        staged_define_path: Path | None = None
        try:
            source_sha256 = self._copy_with_hash(
                request.source_path,
                staged_dataset_path,
                cancellation,
            )
            if request.define_xml_path is not None:
                staged_define_path = supplemental_dir / "define.xml"
                self._copy_with_hash(
                    request.define_xml_path,
                    staged_define_path,
                    cancellation,
                )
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

    def _copy_with_hash(
        self,
        source: Path,
        destination: Path,
        cancellation: CancellationToken,
    ) -> str:
        partial = destination.with_name(f"{destination.name}.partial")
        digest = hashlib.sha256()
        try:
            with source.open("rb") as reader, partial.open("xb") as writer:
                while chunk := reader.read(COPY_CHUNK_SIZE):
                    cancellation.raise_if_cancelled()
                    digest.update(chunk)
                    writer.write(chunk)
                writer.flush()
                os.fsync(writer.fileno())
            shutil.copystat(source, partial, follow_symlinks=True)
            os.replace(partial, destination)
            return digest.hexdigest()
        finally:
            partial.unlink(missing_ok=True)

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
        stat = request.source_path.stat()
        return {
            "schema_version": 1,
            "run_id": run_id,
            "created_at": datetime.now(UTC).isoformat(),
            "component_version": __version__,
            "scope": "single-dataset-partial-validation",
            "standard": "SDTMIG",
            "standard_version": request.standard_version,
            "domain": request.normalized_domain,
            "source": {
                "path": str(request.source_path.resolve()),
                "size": stat.st_size,
                "modified_ns": stat.st_mtime_ns,
                "sha256": source_sha256,
            },
            "staging": {
                "run_dir": str(run_dir),
                "dataset_path": str(staged_dataset_path),
                "define_xml_path": (
                    str(staged_define_path) if staged_define_path else None
                ),
                "copy_mode": "isolated-stream-copy",
            },
            "controlled_terminology": list(request.controlled_terminology),
            "dictionaries": {
                name: str(path.resolve())
                for name, path in sorted(request.dictionary_paths.items())
            },
        }
