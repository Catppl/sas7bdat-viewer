from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class TableArtifactBundle:
    """The three persisted payloads for one Table Builder result."""

    builder: str
    contract_id: str
    run_id: str
    config: dict[str, Any]
    input: dict[str, Any]
    snapshot: dict[str, Any] | None
    snapshot_required: bool
    snapshot_present: bool
