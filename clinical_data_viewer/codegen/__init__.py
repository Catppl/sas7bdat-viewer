"""Lazy public exports for optional Table Builder code generation.

The names remain import-compatible for the full Viewer, while Core can use
the shared SAS filter renderer without importing every Builder package.
"""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..baseline_characteristics.configuration import (
        build_baseline_characteristics_configuration,
        write_baseline_characteristics_configuration,
    )
    from ..proc_means_vertical.configuration import (
        build_proc_means_vertical_configuration,
        write_proc_means_vertical_configuration,
    )
    from ..shift_table.configuration import (
        build_shift_table_configuration,
        write_shift_table_configuration,
    )
    from .configuration import (
        build_proc_means_configuration,
        proc_means_configuration_json,
        write_proc_means_configuration,
    )

__all__ = [
    "build_baseline_characteristics_configuration",
    "build_proc_means_configuration",
    "build_proc_means_vertical_configuration",
    "build_shift_table_configuration",
    "proc_means_configuration_json",
    "write_baseline_characteristics_configuration",
    "write_proc_means_configuration",
    "write_proc_means_vertical_configuration",
    "write_shift_table_configuration",
]

_EXPORTS = {
    "build_baseline_characteristics_configuration": (
        "clinical_data_viewer.baseline_characteristics.configuration",
        "build_baseline_characteristics_configuration",
    ),
    "write_baseline_characteristics_configuration": (
        "clinical_data_viewer.baseline_characteristics.configuration",
        "write_baseline_characteristics_configuration",
    ),
    "build_proc_means_configuration": (
        "clinical_data_viewer.codegen.configuration",
        "build_proc_means_configuration",
    ),
    "build_proc_means_vertical_configuration": (
        "clinical_data_viewer.proc_means_vertical.configuration",
        "build_proc_means_vertical_configuration",
    ),
    "build_shift_table_configuration": (
        "clinical_data_viewer.shift_table.configuration",
        "build_shift_table_configuration",
    ),
    "proc_means_configuration_json": (
        "clinical_data_viewer.codegen.configuration",
        "proc_means_configuration_json",
    ),
    "write_proc_means_configuration": (
        "clinical_data_viewer.codegen.configuration",
        "write_proc_means_configuration",
    ),
    "write_proc_means_vertical_configuration": (
        "clinical_data_viewer.proc_means_vertical.configuration",
        "write_proc_means_vertical_configuration",
    ),
    "write_shift_table_configuration": (
        "clinical_data_viewer.shift_table.configuration",
        "write_shift_table_configuration",
    ),
}


def __getattr__(name: str):
    try:
        module_name, attribute = _EXPORTS[name]
    except KeyError as error:
        raise AttributeError(name) from error
    from importlib import import_module

    value = getattr(import_module(module_name), attribute)
    globals()[name] = value
    return value
