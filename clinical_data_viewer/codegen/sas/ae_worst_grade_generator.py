from __future__ import annotations

import re
from collections.abc import Mapping
from copy import deepcopy
from pathlib import Path

from jinja2 import TemplateError

from .ae_table_generator import SasAeTableGenerator, _mapping, _variable
from .filter_renderer import sas_string


def _sas_literal(value: object, kind: str) -> str:
    if kind == "character":
        return sas_string(str(value))
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(  # noqa: TRY004 - generator validation is a value contract
            "Numeric Grade and Fatal values must be numbers."
        )
    return str(value)


class SasAeWorstGradeGenerator(SasAeTableGenerator):
    """Generate the SOC/PT/Worst Grade AE program from its JSON contract."""

    def __init__(self, template_directory: Path | None = None) -> None:
        super().__init__(template_directory)

    def _prepare(self, configuration: Mapping[str, object]) -> dict[str, object]:
        if configuration.get("type") != "ae_soc_pt_worst_grade_table":
            raise ValueError(
                "The configuration is not an AE SOC/PT/Worst Grade configuration."
            )
        if configuration.get("version") != 1:
            raise ValueError("AE Worst Grade SAS generation requires version 1.")
        base = deepcopy(dict(configuration))
        base["type"] = "ae_soc_pt_table"
        hierarchy = dict(_mapping(base.get("hierarchy"), "hierarchy"))
        hierarchy["type"] = "soc_pt"
        base["hierarchy"] = hierarchy
        base["calculation"] = {
            "reference_engine": "python_ae_soc_pt_v1",
            "numerator": "distinct_subjects",
            "soc_count": "recompute_distinct_subjects",
            "pt_count": "recompute_distinct_subjects",
            "subject_missing": "exclude",
            "treatment_missing": "error",
            "percent_method": "freq_divided_by_denom_times_100",
            "total_method": "recompute_distinct_subjects",
        }
        total = dict(_mapping(base.get("total"), "total"))
        total["method"] = "recompute_distinct_subjects"
        base["total"] = total
        ctx = super()._prepare(base)

        variables = _mapping(configuration.get("variables"), "variables")
        grade_block = _mapping(configuration.get("grade"), "grade")
        grade = _variable(grade_block.get("variable"), "Grade variable", variables)
        grade_kind = ctx["types"][grade.casefold()]
        levels = grade_block.get("levels")
        if not isinstance(levels, list) or not levels:
            raise ValueError("grade.levels must contain at least one configured level.")
        prepared_levels = []
        seen_ranks = set()
        for level in levels:
            item = _mapping(level, "grade.levels[]")
            rank = item.get("rank")
            order = item.get("order")
            if (
                isinstance(rank, bool)
                or not isinstance(rank, int)
                or rank < 1
                or rank in seen_ranks
            ):
                raise ValueError("Grade ranks must be unique positive integers.")
            if isinstance(order, bool) or not isinstance(order, int) or order < 1:
                raise ValueError("Grade orders must be positive integers.")
            seen_ranks.add(rank)
            prepared_levels.append(
                {
                    "literal": _sas_literal(item.get("raw"), grade_kind),
                    "label": str(item.get("label") or ""),
                    "rank": rank,
                    "order": order,
                }
            )

        fatal_block = _mapping(grade_block.get("fatal"), "grade.fatal")
        fatal = _variable(
            fatal_block.get("variable"), "Fatal variable", variables
        )
        fatal_kind = ctx["types"][fatal.casefold()]
        fatal_rank = fatal_block.get("rank")
        if isinstance(fatal_rank, bool) or not isinstance(fatal_rank, int):
            raise ValueError(  # noqa: TRY004 - generator validation is a value contract
                "grade.fatal.rank must be an integer."
            )
        thresholds = grade_block.get("thresholds")
        if not isinstance(thresholds, list):
            raise ValueError(  # noqa: TRY004 - generator validation is a value contract
                "grade.thresholds must be a list."
            )
        prepared_thresholds = []
        for threshold in thresholds:
            item = _mapping(threshold, "grade.thresholds[]")
            rank = item.get("rank")
            order = item.get("order")
            if rank not in seen_ranks:
                raise ValueError("Threshold ranks must reference configured Grades.")
            if isinstance(order, bool) or not isinstance(order, int) or order < 1:
                raise ValueError("Threshold orders must be positive integers.")
            prepared_thresholds.append(
                {
                    "rank": rank,
                    "label": str(item.get("label") or ""),
                    "order": order,
                }
            )
        missing_block = _mapping(grade_block.get("missing"), "grade.missing")
        targets = _mapping(configuration.get("targets"), "targets")
        sas_target = _mapping(targets.get("sas"), "targets.sas")
        long_output = str(sas_target.get("long_output_dataset") or "")
        if not re.fullmatch(
            r"[A-Za-z_][A-Za-z0-9_]*\.[A-Za-z_][A-Za-z0-9_]*", long_output
        ):
            raise ValueError(
                "targets.sas.long_output_dataset must be a SAS library.member reference."
            )
        ctx.update(
            {
                "grade": grade,
                "fatal": fatal,
                "grade_levels": sorted(
                    prepared_levels, key=lambda item: item["order"]
                ),
                "fatal_literal": _sas_literal(fatal_block.get("value"), fatal_kind),
                "fatal_label": str(fatal_block.get("label") or "Fatal"),
                "fatal_rank": fatal_rank,
                "thresholds": sorted(
                    prepared_thresholds, key=lambda item: item["order"]
                ),
                "missing_label": str(missing_block.get("label") or "Missing"),
                "rule_count": len(prepared_levels) + len(prepared_thresholds) + 2,
                "long_output": long_output,
            }
        )
        return ctx

    def generate(self, configuration: Mapping[str, object]) -> str:
        ctx = self._prepare(configuration)
        try:
            return self.environment.get_template("ae_worst_grade.sas.j2").render(
                **ctx
            )
        except (OSError, TemplateError) as error:
            raise ValueError(
                f"Unable to render the AE Worst Grade SAS template: {error}"
            ) from error


__all__ = ["SasAeWorstGradeGenerator"]
