"""Thin host integration for the optional CDISC Rules Checker side-car."""

from .host import CdiscHostController
from .manifest import CdiscSidecarManifest, discover_sidecar_manifest

__all__ = [
    "CdiscHostController",
    "CdiscSidecarManifest",
    "discover_sidecar_manifest",
]
