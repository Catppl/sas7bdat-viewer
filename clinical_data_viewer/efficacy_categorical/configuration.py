from __future__ import annotations

import json
from pathlib import Path

from ..domain import DatasetHandle
from ..filter_ast import serialize_filter_ast
from ..filter_engine import FilterEngine
from .models import EfficacyCategoricalConfig


def _input(source: DatasetHandle) -> dict[str, object]:
    return {
        "kind": source.kind,
        "format": "merge"
        if source.kind == "merge"
        else source.source_path.suffix.lower().lstrip("."),
        "dataset": source.metadata.name,
        "source_path": None if source.kind == "merge" else str(source.source_path),
        "source_directory": None
        if source.kind == "merge"
        else str(source.source_path.parent),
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


def build_efficacy_categorical_configuration(
    source: DatasetHandle,
    population: DatasetHandle,
    config: EfficacyCategoricalConfig,
) -> dict[str, object]:
    config.validate(source.metadata, population.metadata)
    return {
        "type": "efficacy_categorical_analysis",
        "version": 1,
        "scope": "two_group_categorical",
        "input": _input(source),
        "variable_metadata": _variables(source),
        "dataset_filter": _filter(source, config.filter_text),
        "variables": {
            "subject": config.subject_variable,
            "treatment": config.treatment_variable,
        },
        "treatments": {
            "control": {"raw": config.control_value, "label": config.control_label},
            "treatment": {
                "raw": config.treatment_value,
                "label": config.treatment_label,
            },
            "difference": "treatment_minus_control",
            "odds_ratio": "treatment_divided_by_control",
            "total": False,
        },
        "population": {
            "input": _input(population),
            "variable_metadata": _variables(population),
            "subject_variable": config.population_subject_variable,
            "treatment_variable": config.population_treatment_variable
            or config.treatment_variable,
            "filter": _filter(population, config.population_filter_text),
        },
        "analysis_blocks": [
            {
                "id": block.block_id,
                "label": block.label,
                "outcome": block.outcome_variable,
                "event_values": list(block.event_values),
                "contexts": list(block.context_variables),
                "level_order": list(block.level_order),
                "unstratified": block.include_unstratified,
                "stratified": {
                    "enabled": block.include_stratified,
                    "variables": list(block.strata_variables),
                    "reference_values": list(block.strata_reference_values),
                },
                "interaction": {
                    "enabled": block.include_interaction,
                    "variable": block.interaction_variable or None,
                    "reference_value": block.interaction_reference_value,
                    "test": "global_wald_chi_square",
                },
                "confidence_intervals": {
                    "ci80": block.show_ci80,
                    "ci95": block.show_ci95,
                    "method": "log_scale_wald",
                },
            }
            for block in config.blocks
        ],
        "calculation": {
            "reference_engine": "python_efficacy_categorical_v1",
            "record_uniqueness": "subject_context_treatment",
            "same_value_duplicate_policy": "collapse",
            "conflicting_duplicate_policy": "error",
            "categorical_test": config.test_method,
            "chi_square_correction": False,
            "fisher_alternative": "two_sided",
            "automatic_test_selection": False,
            "expected_cell_warning_threshold": 5,
            "risk_difference_scale": "percentage_points",
            "risk_difference_ci": False,
            "model": "binomial_glm_logit",
            "strata_role": "categorical_fixed_effects",
            "zero_cell_correction": False,
            "multiplicity_adjustment": False,
        },
        "display": {
            "level_sort": "typed_raw_ascending_unless_custom",
            "percent_denominator": "observed_n",
            "percent_decimals": config.percent_decimals,
            "effect_decimals": config.effect_decimals,
            "p_value_decimals": config.p_value_decimals,
            "rounding": "half_up",
            "not_estimable": "NE",
        },
        "drilldown": {
            "enabled": True,
            "population_headers": True,
            "observed_denominators": True,
            "level_numerators": True,
            "event_universe": True,
            "model_universe": True,
        },
        "targets": {
            "sas": {
                "source_library": "analysis",
                "source_member": None
                if source.kind == "merge"
                else source.metadata.name.casefold(),
                "population_library": "analysis",
                "population_member": None
                if population.kind == "merge"
                else population.metadata.name.casefold(),
                "output_dataset": "work.eff_cat_result",
                "long_output_dataset": "work.eff_cat_long",
                "diagnostics_dataset": "work.eff_cat_diagnostics",
            }
        },
    }


def write_efficacy_categorical_configuration(
    path: Path,
    source: DatasetHandle,
    population: DatasetHandle,
    config: EfficacyCategoricalConfig,
) -> dict[str, object]:
    configuration = build_efficacy_categorical_configuration(source, population, config)
    path.write_text(
        json.dumps(configuration, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return configuration


__all__ = [
    "build_efficacy_categorical_configuration",
    "write_efficacy_categorical_configuration",
]
