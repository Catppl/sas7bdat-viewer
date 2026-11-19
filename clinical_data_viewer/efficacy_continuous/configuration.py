from __future__ import annotations

import json
from pathlib import Path

from ..domain import DatasetHandle
from ..filter_ast import serialize_filter_ast
from ..filter_engine import FilterEngine
from .models import EfficacyContinuousConfig


def _input(source: DatasetHandle) -> dict[str, object]:
    return {
        "kind": source.kind,
        "format": (
            "merge"
            if source.kind == "merge"
            else source.source_path.suffix.lower().lstrip(".")
        ),
        "dataset": source.metadata.name,
        "source_path": None if source.kind == "merge" else str(source.source_path),
        "source_directory": (
            None if source.kind == "merge" else str(source.source_path.parent)
        ),
    }


def _variables(source: DatasetHandle) -> dict[str, dict[str, object]]:
    return {
        variable.name: {
            "type": variable.kind,
            "label": variable.label,
            "length": variable.length,
            "format": variable.format,
        }
        for variable in source.metadata.variables
    }


def _filter(source: DatasetHandle, text: str) -> dict[str, object]:
    FilterEngine(source.metadata.variables).compile(text)
    return {
        "language": "sas_like",
        "text": text,
        "ast": serialize_filter_ast(text, source.metadata.variables),
    }


def build_efficacy_continuous_configuration(
    source: DatasetHandle,
    config: EfficacyContinuousConfig,
    *,
    population: DatasetHandle | None = None,
) -> dict[str, object]:
    config.validate(source.metadata, population.metadata if population else None)
    population_source = population or source
    return {
        "type": "efficacy_continuous",
        "version": 1,
        "scope": "two_group_unadjusted",
        "input": _input(source),
        "variable_metadata": _variables(source),
        "dataset_filter": _filter(source, config.filter_text),
        "variables": {
            "subject": config.subject_variable,
            "outcome": config.outcome_variable,
            "treatment": config.treatment_variable,
            "contexts": list(config.context_variables),
        },
        "treatments": {
            "control": {
                "raw": config.control_value,
                "label": config.control_label,
            },
            "treatment": {
                "raw": config.treatment_value,
                "label": config.treatment_label,
            },
            "difference": "treatment_minus_control",
            "total": False,
        },
        "population": {
            "input": _input(population_source),
            "variable_metadata": _variables(population_source),
            "subject_variable": config.population_subject_variable,
            "treatment_variable": (
                config.population_treatment_variable or config.treatment_variable
            ),
            "filter": _filter(population_source, config.population_filter_text),
        },
        "calculation": {
            "reference_engine": "python_efficacy_continuous_unadjusted_v1",
            "count": "distinct_subjects_with_nonmissing_outcome",
            "record_uniqueness": "subject_context_treatment",
            "duplicate_policy": "error",
            "missing_outcome": "exclude",
            "missing_context": "exclude_with_summary",
            "missing_subject": "error",
            "method": config.method,
            "alternative": "two_sided",
            "normality_diagnostic": "shapiro_wilk_informational",
            "variance_diagnostic": "two_sided_f_informational",
            "automatic_method_selection": False,
            "adjusted_analysis": False,
            "repeated_measures": False,
        },
        "display": {
            "item_label": config.item_label,
            "unit": config.unit,
            "context_sort": "typed_raw_ascending",
            "value_decimals": config.value_decimals,
            "p_value_decimals": config.p_value_decimals,
            "rounding": "half_up",
            "median_ci": False,
            "sections": {
                "summary": {
                    "enabled": config.include_summary,
                    "statistics": list(config.summary_statistics),
                },
                "unadjusted_analysis": {
                    "enabled": config.include_analysis,
                    "statistics": list(config.analysis_statistics),
                },
            },
        },
        "drilldown": {
            "enabled": True,
            "group_cells": True,
            "difference_cells": True,
            "population_headers": True,
        },
        "targets": {
            "sas": {
                "source_library": "analysis",
                "source_member": (
                    None if source.kind == "merge" else source.metadata.name.casefold()
                ),
                "population_library": "analysis",
                "population_member": (
                    None
                    if population_source.kind == "merge"
                    else population_source.metadata.name.casefold()
                ),
                "output_dataset": "work.eff_cont_result",
                "long_output_dataset": "work.eff_cont_long",
                "diagnostics_dataset": "work.eff_cont_diagnostics",
            }
        },
    }


def write_efficacy_continuous_configuration(
    path: Path,
    source: DatasetHandle,
    config: EfficacyContinuousConfig,
    *,
    population: DatasetHandle | None = None,
) -> dict[str, object]:
    configuration = build_efficacy_continuous_configuration(
        source, config, population=population
    )
    path.write_text(
        json.dumps(configuration, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return configuration


__all__ = [
    "build_efficacy_continuous_configuration",
    "write_efficacy_continuous_configuration",
]
