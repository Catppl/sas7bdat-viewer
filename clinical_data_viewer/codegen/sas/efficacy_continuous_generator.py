from __future__ import annotations

import math
import re
from collections.abc import Mapping
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined, TemplateError

from ...resources import resource_path
from .filter_renderer import sas_filter_expression, sas_name, sas_string

_SAS_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_REQUIRED = {
    "input",
    "variable_metadata",
    "dataset_filter",
    "variables",
    "treatments",
    "population",
    "calculation",
    "display",
    "targets",
}
_SUMMARY_STATISTICS = (
    "n",
    "mean",
    "sd",
    "se",
    "ci80_mean",
    "ci95_mean",
    "median",
    "q1_q3",
    "min_max",
)
_ANALYSIS_STATISTICS = ("n", "estimate", "se", "ci80", "ci95", "p_value")


def _mapping(value: object, label: str) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        raise TypeError(f"Efficacy Continuous {label} must be an object.")
    return value


def _sas_reference(library: object, member: object, label: str) -> str:
    library_text = str(library or "")
    member_text = str(member or "")
    if (
        not _SAS_NAME.fullmatch(library_text)
        or len(library_text) > 8
        or not _SAS_NAME.fullmatch(member_text)
    ):
        raise ValueError(f"{label} must be a valid SAS library.member reference.")
    return f"{library_text}.{member_text}"


def _input(value: object, label: str) -> Mapping[str, object]:
    block = _mapping(value, label)
    if block.get("kind") == "merge":
        raise ValueError(
            "SAS code generation for merged Efficacy Continuous sources is not available."
        )
    if (
        block.get("kind") != "sas"
        or str(block.get("format", "")).casefold() != "sas7bdat"
    ):
        raise ValueError(
            "Efficacy Continuous SAS generation requires SAS7BDAT sources."
        )
    return block


def _filter(value: object, label: str) -> str:
    block = _mapping(value, label)
    if block.get("language") != "sas_like" or "ast" not in block:
        raise ValueError(f"{label} must contain language 'sas_like' and ast.")
    try:
        return sas_filter_expression(block.get("ast"), compact_and=True)
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError(f"Unsupported {label} AST: {error}") from error


def _variable(
    name: object,
    role: str,
    metadata: Mapping[str, object],
) -> tuple[str, str]:
    requested = str(name or "")
    names = {str(value).casefold(): str(value) for value in metadata}
    resolved = names.get(requested.casefold())
    if resolved is None:
        raise ValueError(f'{role} "{requested}" does not exist in metadata.')
    block = _mapping(metadata[resolved], f"variable_metadata.{resolved}")
    kind = str(block.get("type", block.get("kind", "")))
    if kind not in {"character", "numeric"}:
        raise ValueError(f"Unsupported type for {resolved!r}.")
    return resolved, kind


def _literal(value: object, kind: str, label: str) -> str:
    if kind == "character":
        if not isinstance(value, str) or value == "":
            raise ValueError(f"{label} must be a nonempty character value.")
        return sas_string(value)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{label} must be numeric.")
    numeric = float(value)
    if not math.isfinite(numeric):
        raise ValueError(f"{label} must be finite.")
    return format(numeric, ".15g")


def _decimals(value: object, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 4:
        raise ValueError(f"{label} must be between 0 and 4.")
    return value


def _format(decimals: int, *, width: int = 12) -> str:
    return f"{width}.{decimals}"


def _section(
    value: object,
    label: str,
    allowed: tuple[str, ...],
) -> tuple[bool, tuple[str, ...]]:
    block = _mapping(value, f"display.sections.{label}")
    enabled = block.get("enabled")
    if not isinstance(enabled, bool):
        raise TypeError(f"display.sections.{label}.enabled must be boolean.")
    selected = block.get("statistics")
    if not isinstance(selected, list) or not all(
        isinstance(item, str) for item in selected
    ):
        raise TypeError(f"display.sections.{label}.statistics must be an array.")
    if len(selected) != len(set(selected)):
        raise ValueError(f"display.sections.{label}.statistics contains duplicates.")
    unsupported = [item for item in selected if item not in allowed]
    if unsupported:
        raise ValueError(
            f"Unsupported display.sections.{label} statistic: {unsupported[0]}."
        )
    if enabled and not selected:
        raise ValueError(
            f"display.sections.{label} requires at least one statistic."
        )
    selected_set = set(selected)
    return enabled, tuple(item for item in allowed if item in selected_set)


def _normalize_sas_spacing(code: str) -> str:
    code = re.sub(r"\n[ \t]*\n(?=[ \t]*(?:run;|keep ))", "\n", code)
    return re.sub(r"(?:[ \t]*\n){3,}", "\n\n", code)


class SasEfficacyContinuousGenerator:
    """Render readable phase-one Efficacy Continuous SAS from JSON v1."""

    def __init__(self, template_directory: Path | None = None) -> None:
        directory = template_directory or resource_path(
            "clinical_data_viewer/codegen/sas/templates"
        )
        self.environment = Environment(
            loader=FileSystemLoader(str(directory)),
            undefined=StrictUndefined,
            autoescape=False,
            keep_trailing_newline=True,
            trim_blocks=False,
            lstrip_blocks=False,
        )
        self.environment.filters["sas_name"] = sas_name
        self.environment.filters["sas_string"] = sas_string

    def _prepare(self, configuration: Mapping[str, object]) -> dict[str, object]:
        if not isinstance(configuration, Mapping):
            raise TypeError("Efficacy Continuous SAS generator requires a JSON object.")
        if configuration.get("type") != "efficacy_continuous":
            raise ValueError("The configuration is not Efficacy Continuous.")
        if configuration.get("version") != 1:
            raise ValueError("SAS generation requires Efficacy Continuous JSON v1.")
        if configuration.get("scope") != "two_group_unadjusted":
            raise ValueError("Only the two-group unadjusted scope is supported.")
        missing = sorted(_REQUIRED - set(configuration))
        if missing:
            raise ValueError(
                "Efficacy Continuous configuration is missing: " + ", ".join(missing)
            )

        source = _input(configuration["input"], "input")
        metadata = _mapping(configuration["variable_metadata"], "variable_metadata")
        variables = _mapping(configuration["variables"], "variables")
        subject, _subject_kind = _variable(
            variables.get("subject"), "Subject", metadata
        )
        outcome, outcome_kind = _variable(variables.get("outcome"), "Outcome", metadata)
        treatment, treatment_kind = _variable(
            variables.get("treatment"), "Treatment", metadata
        )
        if outcome_kind != "numeric":
            raise ValueError("Outcome must be numeric.")
        raw_contexts = variables.get("contexts", [])
        if not isinstance(raw_contexts, list):
            raise TypeError("variables.contexts must be an array.")
        contexts = [_variable(value, "Context", metadata)[0] for value in raw_contexts]
        if len({value.casefold() for value in contexts}) != len(contexts):
            raise ValueError("Context variables contain duplicates.")

        treatments = _mapping(configuration["treatments"], "treatments")
        if treatments.get("difference") != "treatment_minus_control":
            raise ValueError("Difference must be Treatment minus Control.")
        if treatments.get("total") is not False:
            raise ValueError("Phase one does not support a Total treatment column.")
        control = _mapping(treatments.get("control"), "treatments.control")
        active = _mapping(treatments.get("treatment"), "treatments.treatment")
        control_label = str(control.get("label") or "").strip()
        treatment_label = str(active.get("label") or "").strip()
        if not control_label or not treatment_label:
            raise ValueError("Control and Treatment labels cannot be empty.")
        control_literal = _literal(control.get("raw"), treatment_kind, "Control value")
        treatment_literal = _literal(
            active.get("raw"), treatment_kind, "Treatment value"
        )
        if control_literal == treatment_literal:
            raise ValueError("Control and Treatment values must be different.")

        calculation = _mapping(configuration["calculation"], "calculation")
        required_calculation = {
            "reference_engine": "python_efficacy_continuous_unadjusted_v1",
            "count": "distinct_subjects_with_nonmissing_outcome",
            "record_uniqueness": "subject_context_treatment",
            "duplicate_policy": "error",
            "missing_outcome": "exclude",
            "missing_context": "exclude_with_summary",
            "missing_subject": "error",
            "alternative": "two_sided",
            "automatic_method_selection": False,
            "adjusted_analysis": False,
            "repeated_measures": False,
        }
        for key, expected in required_calculation.items():
            if calculation.get(key) != expected:
                raise ValueError(f"Unsupported Efficacy Continuous contract: {key}.")
        method = str(calculation.get("method", ""))
        if method not in {"welch", "pooled"}:
            raise ValueError("Method must be Welch or Pooled.")

        display = _mapping(configuration["display"], "display")
        if (
            display.get("rounding") != "half_up"
            or display.get("median_ci") is not False
        ):
            raise ValueError("Unsupported Efficacy Continuous display contract.")
        value_decimals = _decimals(display.get("value_decimals"), "Value decimals")
        p_value_decimals = _decimals(
            display.get("p_value_decimals"), "P-value decimals"
        )
        raw_sections = display.get("sections")
        if raw_sections is None:
            include_summary = include_analysis = True
            summary_statistics = _SUMMARY_STATISTICS
            analysis_statistics = _ANALYSIS_STATISTICS
        else:
            sections = _mapping(raw_sections, "display.sections")
            include_summary, summary_statistics = _section(
                sections.get("summary"), "summary", _SUMMARY_STATISTICS
            )
            include_analysis, analysis_statistics = _section(
                sections.get("unadjusted_analysis"),
                "unadjusted_analysis",
                _ANALYSIS_STATISTICS,
            )
            if not include_summary and not include_analysis:
                raise ValueError(
                    "Enable Summary Statistics, Unadjusted Analysis, or both."
                )

        population = _mapping(configuration["population"], "population")
        population_input = _input(population.get("input"), "population.input")
        population_metadata = _mapping(
            population.get("variable_metadata"), "population.variable_metadata"
        )
        population_subject, _ = _variable(
            population.get("subject_variable"),
            "Population Subject",
            population_metadata,
        )
        population_treatment, population_treatment_kind = _variable(
            population.get("treatment_variable"),
            "Population Treatment",
            population_metadata,
        )
        if population_treatment_kind != treatment_kind:
            raise ValueError(
                "Analysis and Population Treatment variables must have matching types."
            )
        population_filter = _filter(population.get("filter"), "population.filter")
        source_filter = _filter(configuration["dataset_filter"], "dataset_filter")

        targets = _mapping(configuration["targets"], "targets")
        sas_targets = _mapping(targets.get("sas"), "targets.sas")
        source_reference = _sas_reference(
            sas_targets.get("source_library"),
            sas_targets.get("source_member", source.get("dataset")),
            "Source target",
        )
        population_reference = _sas_reference(
            sas_targets.get("population_library"),
            sas_targets.get("population_member", population_input.get("dataset")),
            "Population target",
        )
        output_reference = str(sas_targets.get("output_dataset") or "")
        long_reference = str(sas_targets.get("long_output_dataset") or "")
        diagnostics_reference = str(sas_targets.get("diagnostics_dataset") or "")
        for value, label in (
            (output_reference, "output_dataset"),
            (long_reference, "long_output_dataset"),
            (diagnostics_reference, "diagnostics_dataset"),
        ):
            parts = value.split(".")
            if len(parts) != 2 or not all(_SAS_NAME.fullmatch(part) for part in parts):
                raise ValueError(
                    f"targets.sas.{label} must be a library.member reference."
                )

        source_member = source_reference.split(".", 1)[1].casefold()
        population_member = population_reference.split(".", 1)[1].casefold()
        item_label = str(display.get("item_label") or outcome)
        unit = str(display.get("unit") or "").strip()
        item_display = f"{item_label} ({unit})" if unit else item_label

        return {
            "source_reference": source_reference,
            "population_reference": population_reference,
            "source_dataset": source_member,
            "population_dataset": f"{population_member}_pop",
            "source_filter": source_filter,
            "population_filter": population_filter,
            "subject": subject,
            "outcome": outcome,
            "treatment": treatment,
            "population_subject": population_subject,
            "population_treatment": population_treatment,
            "contexts": contexts,
            "has_contexts": bool(contexts),
            "context_list": " ".join(sas_name(value) for value in contexts),
            "context_select": ", ".join(sas_name(value) for value in contexts),
            "context_missing": " or ".join(
                f"missing({sas_name(value)})" for value in contexts
            ),
            "control_literal": control_literal,
            "treatment_literal": treatment_literal,
            "control_label": control_label,
            "treatment_label": treatment_label,
            "method": method,
            "sas_method": "Satterthwaite" if method == "welch" else "Pooled",
            "item_display": item_display,
            "value_decimals": value_decimals,
            "p_value_decimals": p_value_decimals,
            "value_format": _format(value_decimals),
            "p_value_format": _format(p_value_decimals),
            "include_summary": include_summary,
            "summary_statistics": summary_statistics,
            "include_analysis": include_analysis,
            "analysis_statistics": analysis_statistics,
            "output_reference": output_reference,
            "long_reference": long_reference,
            "diagnostics_reference": diagnostics_reference,
        }

    def generate(self, configuration: Mapping[str, object]) -> str:
        try:
            template = self.environment.get_template("efficacy_continuous.sas.j2")
            return _normalize_sas_spacing(
                template.render(**self._prepare(configuration))
            )
        except TemplateError as error:
            raise RuntimeError(
                f"Unable to render Efficacy Continuous SAS: {error}"
            ) from error


__all__ = ["SasEfficacyContinuousGenerator"]
