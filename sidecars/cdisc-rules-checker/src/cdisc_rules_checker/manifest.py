from __future__ import annotations

from typing import Any

from . import __version__

PROTOCOL_VERSION = 1
SUPPORTED_STANDARD_VERSIONS = ("3.2", "3.3", "3.4")
SUPPORTED_FORMATS = ("xpt", "sas7bdat")
TARGET_PLATFORM = "windows-11-x64"


def probe_payload(
    engine_probe: dict[str, object] | None = None,
) -> dict[str, Any]:
    """Return capabilities without starting Qt or a validation worker."""

    return {
        "component": "cdisc-rules-checker",
        "component_version": __version__,
        "development_phase": "P3-development",
        "engine_mode": (
            "sql" if engine_probe and engine_probe.get("validation_available") else "fake"
        ),
        "protocol_version": PROTOCOL_VERSION,
        "target_platform": TARGET_PLATFORM,
        "validation_available": bool(
            engine_probe and engine_probe.get("validation_available")
        ),
        "supported_formats": list(SUPPORTED_FORMATS),
        "supported_standard": "SDTMIG",
        "supported_standard_versions": list(SUPPORTED_STANDARD_VERSIONS),
        "scope": "single-dataset-partial-validation",
        "engine": engine_probe,
    }
