from __future__ import annotations

from importlib.resources import files

_CHANGE_FROM_BASELINE_PREVIEW = "change_from_baseline_horizontal.png"
_BASELINE_CHARACTERISTICS_PREVIEW = "baseline_characteristics.png"
_SHIFT_TABLE_PREVIEW = "shift_table.png"
_SHIFT_TABLE_TWO_WAY_PREVIEW = "shift_table_two_way_overall.png"
_EFFICACY_CONTINUOUS_PREVIEW = "efficacy_continuous.png"
_EFFICACY_CATEGORICAL_PREVIEW = "efficacy_categorical.png"


def load_change_from_baseline_shell_preview() -> bytes:
    """Return the packaged PNG used by the Change from Baseline preview."""

    resource = files("clinical_data_viewer.assets.shells").joinpath(
        _CHANGE_FROM_BASELINE_PREVIEW
    )
    return resource.read_bytes()


def load_baseline_characteristics_shell_preview() -> bytes:
    """Return the packaged PNG used by the Baseline Characteristics preview."""

    resource = files("clinical_data_viewer.assets.shells").joinpath(
        _BASELINE_CHARACTERISTICS_PREVIEW
    )
    payload = resource.read_bytes()
    if not payload.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("The packaged Baseline Characteristics preview is not a PNG.")
    return payload


def load_shift_table_shell_preview() -> bytes:
    """Return the packaged PNG used by the Shift Table preview."""

    resource = files("clinical_data_viewer.assets.shells").joinpath(
        _SHIFT_TABLE_PREVIEW
    )
    payload = resource.read_bytes()
    if not payload.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("The packaged Shift Table preview is not a PNG.")
    return payload


def load_shift_table_two_way_shell_preview() -> bytes:
    """Return the packaged PNG used by the Two-Way Overall Shift preview."""

    resource = files("clinical_data_viewer.assets.shells").joinpath(
        _SHIFT_TABLE_TWO_WAY_PREVIEW
    )
    payload = resource.read_bytes()
    if not payload.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("The packaged Two-Way Shift preview is not a PNG.")
    return payload


def load_efficacy_continuous_shell_preview() -> bytes:
    """Return the packaged PNG used by the Efficacy Continuous preview."""

    resource = files("clinical_data_viewer.assets.shells").joinpath(
        _EFFICACY_CONTINUOUS_PREVIEW
    )
    payload = resource.read_bytes()
    if not payload.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("The packaged Efficacy Continuous preview is not a PNG.")
    return payload


def load_efficacy_categorical_shell_preview() -> bytes:
    """Return the packaged PNG used by the Efficacy Categorical preview."""

    resource = files("clinical_data_viewer.assets.shells").joinpath(
        _EFFICACY_CATEGORICAL_PREVIEW
    )
    payload = resource.read_bytes()
    if not payload.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("The packaged Efficacy Categorical preview is not a PNG.")
    return payload


__all__ = [
    "load_baseline_characteristics_shell_preview",
    "load_change_from_baseline_shell_preview",
    "load_efficacy_categorical_shell_preview",
    "load_efficacy_continuous_shell_preview",
    "load_shift_table_shell_preview",
    "load_shift_table_two_way_shell_preview",
]
