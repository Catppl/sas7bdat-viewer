from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from pathlib import Path

from ..domain import DatasetHandle
from ..table_artifacts import write_artifact_bundle
from .configuration import build_ae_table_configuration
from .worst_grade_models import AeWorstGradeConfig


def build_ae_worst_grade_configuration(
    source: DatasetHandle,
    config: AeWorstGradeConfig,
    population: DatasetHandle | None = None,
    resolved_treatment_levels=(),
    resolved_hierarchy: Iterable[Mapping[str, object]] = (),
) -> dict[str, object]:
    config.validate(source.metadata, population.metadata if population else None)
    value = build_ae_table_configuration(
        source,
        config.base,
        population,
        resolved_treatment_levels,
        resolved_hierarchy,
    )
    value["type"] = "ae_soc_pt_worst_grade_table"
    value["version"] = 1
    value["hierarchy"]["type"] = "soc_pt_worst_grade"
    value["grade"] = {
        "variable": config.grade_variable,
        "levels": [
            {
                "raw": level.raw,
                "label": level.label,
                "rank": level.rank,
                "order": level.order,
            }
            for level in sorted(config.grade_levels, key=lambda item: item.order)
        ],
        "fatal": {
            "variable": config.fatal_variable,
            "value": config.fatal_value,
            "label": config.fatal_label,
            "rank": config.fatal_rank,
            "precedence": "highest",
        },
        "thresholds": [
            {
                "rank": threshold.rank,
                "label": threshold.label,
                "order": threshold.order,
            }
            for threshold in sorted(config.thresholds, key=lambda item: item.order)
        ],
        "missing": {
            "enabled": True,
            "label": config.missing_label,
            "definition": "all_grade_values_missing_and_not_fatal",
        },
    }
    value["rows"].update(
        {
            "include_any_soc": True,
            "any_soc_label": "Any system organ class",
            "include_any_pt": True,
            "any_pt_label": "Any preferred term",
            "complete_grade_shell": True,
        }
    )
    value["resolved_hierarchy"] = [dict(row) for row in resolved_hierarchy]
    value["total"]["method"] = "rederive_worst_then_distinct_subjects"
    value["calculation"] = {
        "reference_engine": "python_ae_soc_pt_worst_grade_v1",
        "numerator": "distinct_subjects",
        "worst_scope": ["overall", "soc", "pt"],
        "exact_grade": "subject_scope_worst_grade",
        "fatal_precedence": "highest",
        "fatal_in_thresholds": True,
        "missing_grade": "all_grade_values_missing_and_not_fatal",
        "zero_rows": "complete_grade_shell",
        "subject_missing": "exclude",
        "treatment_missing": "error",
        "total_method": "rederive_worst_then_distinct_subjects",
    }
    value["drilldown"] = {
        "enabled": True,
        "method": "derived_subject_scope",
        "records": "all_eligible_records_in_scope_for_contributing_subjects",
        "subjects": "distinct_contributing_subjects",
        "denominator": "population_contract",
    }
    value["targets"]["sas"].update(
        {
            "output_dataset": "work.ae_soc_pt_worst_grade",
            "long_output_dataset": "work.ae_soc_pt_worst_grade_long",
        }
    )
    return value


def ae_worst_grade_configuration_json(configuration: dict[str, object]) -> str:
    return json.dumps(configuration, indent=2, ensure_ascii=False) + "\n"


def write_ae_worst_grade_configuration(
    path: Path,
    source: DatasetHandle,
    config: AeWorstGradeConfig,
    population: DatasetHandle | None = None,
    resolved_treatment_levels=(),
    resolved_hierarchy: Iterable[Mapping[str, object]] = (),
) -> dict[str, object]:
    value = build_ae_worst_grade_configuration(
        source,
        config,
        population,
        resolved_treatment_levels,
        resolved_hierarchy,
    )
    write_artifact_bundle(value, path)
    return value


__all__ = [
    "ae_worst_grade_configuration_json",
    "build_ae_worst_grade_configuration",
    "write_ae_worst_grade_configuration",
]
