"""Immutable composition inputs for the supported Viewer editions.

The edition is selected before the UI module graph is imported.  Keeping the
capabilities as a frozen value makes it safe to construct more than one
edition in a test process without relying on mutable module-level state.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ViewerCapabilities:
    """Feature composition for one Viewer process/window."""

    edition: str
    compare: bool = True
    merge: bool = True
    row_comparison: bool = True
    analysis: bool = False
    simple_statistics: bool = False
    table_builders: bool = False
    listing: bool = False
    table_codegen: bool = False
    table_artifacts: bool = False
    p21: bool = False


BASE_CAPABILITIES = ViewerCapabilities(
    edition="base",
    analysis=True,
    simple_statistics=True,
    table_builders=True,
    listing=True,
    table_codegen=True,
    table_artifacts=True,
    p21=True,
)

CORE_CAPABILITIES = ViewerCapabilities(edition="core")


def capabilities_for(edition: str) -> ViewerCapabilities:
    """Return the immutable composition input for a named edition."""

    normalized = edition.strip().casefold()
    if normalized == BASE_CAPABILITIES.edition:
        return BASE_CAPABILITIES
    if normalized == CORE_CAPABILITIES.edition:
        return CORE_CAPABILITIES
    raise ValueError(f"Unknown Viewer edition: {edition!r}")
