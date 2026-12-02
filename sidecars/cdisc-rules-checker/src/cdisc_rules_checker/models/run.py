from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from types import MappingProxyType

from ..manifest import SUPPORTED_FORMATS, SUPPORTED_STANDARD_VERSIONS

DOMAIN_PATTERN = re.compile(r"(?:[A-Z][A-Z]|SUPP[A-Z][A-Z]|RELREC)\Z")


class RuleStatus(StrEnum):
    SUCCESS = "SUCCESS"
    SKIPPED = "SKIPPED"
    ISSUE_REPORTED = "ISSUE REPORTED"
    EXECUTION_ERROR = "EXECUTION ERROR"


class RunStatus(StrEnum):
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"
    FAILED = "FAILED"


@dataclass(frozen=True)
class ValidationRequest:
    source_path: Path
    standard_version: str
    domain: str
    define_xml_path: Path | None = None
    controlled_terminology: tuple[str, ...] = ()
    dictionary_paths: Mapping[str, Path] = field(
        default_factory=lambda: MappingProxyType({})
    )

    def validate(self) -> None:
        if self.standard_version not in SUPPORTED_STANDARD_VERSIONS:
            raise ValueError(f"Unsupported SDTMIG version: {self.standard_version}.")
        if not self.source_path.is_file():
            raise ValueError(f"Source dataset does not exist: {self.source_path}")
        extension = self.source_path.suffix.lstrip(".").casefold()
        if extension not in SUPPORTED_FORMATS:
            raise ValueError("Source dataset must be an XPT or SAS7BDAT file.")
        normalized_domain = self.domain.strip().upper()
        if not DOMAIN_PATTERN.fullmatch(normalized_domain):
            raise ValueError(
                "Domain must be two letters, SUPP plus two letters, or RELREC."
            )
        if self.define_xml_path is not None and not self.define_xml_path.is_file():
            raise ValueError(f"Define-XML does not exist: {self.define_xml_path}")
        for dictionary, path in self.dictionary_paths.items():
            if not path.exists():
                raise ValueError(f"{dictionary} dictionary path does not exist: {path}")

    @property
    def normalized_domain(self) -> str:
        return self.domain.strip().upper()


@dataclass(frozen=True)
class StagedValidationJob:
    run_id: str
    request: ValidationRequest
    run_dir: Path
    input_dir: Path
    output_dir: Path
    logs_dir: Path
    supplemental_dir: Path
    staged_dataset_path: Path
    staged_define_path: Path | None
    manifest_path: Path
    source_sha256: str


@dataclass(frozen=True)
class ValidationFailure:
    message: str
    run_dir: Path | None = None


@dataclass(frozen=True)
class ValidationIssue:
    dataset: str
    row: int
    usubjid: str
    variables: tuple[str, ...]
    values: tuple[str, ...]


@dataclass(frozen=True)
class RuleOutcome:
    core_id: str
    status: RuleStatus
    message: str
    skip_reason: str = ""
    issues: tuple[ValidationIssue, ...] = ()


@dataclass(frozen=True)
class ValidationResult:
    run_id: str
    request: ValidationRequest
    status: RunStatus
    outcomes: tuple[RuleOutcome, ...]
    started_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    finished_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    engine_id: str = "development-fake-engine"
    engine_version: str = "development"
    rules_source: str = "development-fake-rules"
    rules_revision: str = "development"
    rules_sha256: str = ""
    source_sha256: str = ""
    run_dir: Path | None = None
    native_report_paths: tuple[Path, ...] = ()
    result_store_path: Path | None = None

    @property
    def issue_count(self) -> int:
        return sum(len(outcome.issues) for outcome in self.outcomes)
