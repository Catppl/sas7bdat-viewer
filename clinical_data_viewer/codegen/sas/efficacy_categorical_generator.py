from __future__ import annotations

import math
import re
from collections.abc import Mapping
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined, TemplateError

from ...resources import resource_path
from .filter_renderer import sas_filter_expression, sas_name, sas_string

_SAS_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _mapping(value: object, label: str) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        raise TypeError(f"Efficacy Categorical {label} must be an object.")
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
    if (
        block.get("kind") != "sas"
        or str(block.get("format", "")).casefold() != "sas7bdat"
    ):
        raise ValueError(
            "Efficacy Categorical SAS generation requires SAS7BDAT sources."
        )
    return block


def _filter(value: object, label: str) -> str:
    block = _mapping(value, label)
    if block.get("language") != "sas_like" or "ast" not in block:
        raise ValueError(f"{label} must contain language 'sas_like' and ast.")
    return sas_filter_expression(block.get("ast"), compact_and=True)


def _variable(
    name: object, role: str, metadata: Mapping[str, object]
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


def _target(value: object, label: str) -> str:
    text = str(value or "")
    parts = text.split(".")
    if len(parts) != 2 or not all(_SAS_NAME.fullmatch(part) for part in parts):
        raise ValueError(f"targets.sas.{label} must be a library.member reference.")
    return text


class SasEfficacyCategoricalGenerator:
    """Render readable Efficacy Categorical SAS from the shared JSON v1 contract."""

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
        if (
            configuration.get("type") != "efficacy_categorical_analysis"
            or configuration.get("version") != 1
        ):
            raise ValueError("SAS generation requires Efficacy Categorical JSON v1.")
        source = _input(configuration.get("input"), "input")
        metadata = _mapping(configuration.get("variable_metadata"), "variable_metadata")
        variables = _mapping(configuration.get("variables"), "variables")
        subject, _ = _variable(variables.get("subject"), "Subject", metadata)
        treatment, treatment_kind = _variable(
            variables.get("treatment"), "Treatment", metadata
        )
        treatments = _mapping(configuration.get("treatments"), "treatments")
        if (
            treatments.get("difference") != "treatment_minus_control"
            or treatments.get("odds_ratio") != "treatment_divided_by_control"
            or treatments.get("total") is not False
        ):
            raise ValueError(
                "Unsupported treatment direction or Total column contract."
            )
        control = _mapping(treatments.get("control"), "treatments.control")
        active = _mapping(treatments.get("treatment"), "treatments.treatment")
        control_literal = _literal(control.get("raw"), treatment_kind, "Control value")
        treatment_literal = _literal(
            active.get("raw"), treatment_kind, "Treatment value"
        )

        population = _mapping(configuration.get("population"), "population")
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

        calculation = _mapping(configuration.get("calculation"), "calculation")
        if (
            calculation.get("reference_engine") != "python_efficacy_categorical_v1"
            or calculation.get("automatic_test_selection") is not False
        ):
            raise ValueError("Unsupported Efficacy Categorical calculation contract.")
        method = str(calculation.get("categorical_test"))
        if method not in {"chi_square", "fisher_exact"}:
            raise ValueError("Categorical test must be Chi-square or Fisher Exact.")

        raw_blocks = configuration.get("analysis_blocks")
        if not isinstance(raw_blocks, list) or not raw_blocks:
            raise ValueError("At least one Analysis Block is required.")
        blocks = []
        for index, raw in enumerate(raw_blocks, 1):
            block = _mapping(raw, f"analysis_blocks[{index - 1}]")
            outcome, outcome_kind = _variable(block.get("outcome"), "Outcome", metadata)
            raw_events = block.get("event_values")
            if not isinstance(raw_events, list) or not raw_events:
                raise ValueError(f"Analysis Block {index} requires Event Levels.")
            event_literals = [
                _literal(value, outcome_kind, "Event Level") for value in raw_events
            ]
            raw_contexts = block.get("contexts", [])
            if not isinstance(raw_contexts, list):
                raise TypeError("Analysis Block contexts must be an array.")
            contexts = [
                _variable(value, "Context", metadata)[0] for value in raw_contexts
            ]
            stratified = _mapping(block.get("stratified"), "analysis block stratified")
            raw_strata = stratified.get("variables", [])
            raw_references = stratified.get("reference_values", [])
            if not isinstance(raw_strata, list) or not isinstance(raw_references, list):
                raise TypeError("Strata variables and references must be arrays.")
            strata = []
            for name, reference in zip(raw_strata, raw_references):
                resolved, kind = _variable(name, "Stratification Variable", metadata)
                strata.append(
                    {
                        "name": resolved,
                        "reference": _literal(reference, kind, "Stratum reference"),
                    }
                )
            interaction = _mapping(
                block.get("interaction"), "analysis block interaction"
            )
            interaction_name = ""
            interaction_reference = ""
            if interaction.get("enabled"):
                interaction_name, interaction_kind = _variable(
                    interaction.get("variable"), "Interaction Variable", metadata
                )
                interaction_reference = _literal(
                    interaction.get("reference_value"),
                    interaction_kind,
                    "Interaction reference",
                )
            ci = _mapping(
                block.get("confidence_intervals"), "analysis block confidence intervals"
            )
            blocks.append(
                {
                    "number": index,
                    "id": str(block.get("id") or f"analysis_{index}"),
                    "label": str(block.get("label") or outcome),
                    "dataset": f"eff_cat_b{index}",
                    "outcome": outcome,
                    "event_condition": f"{sas_name(outcome)} in ({', '.join(event_literals)})",
                    "contexts": contexts,
                    "context_list": " ".join(sas_name(value) for value in contexts),
                    "context_select": ", ".join(sas_name(value) for value in contexts),
                    "context_display": ", ".join(
                        f"vvalue({sas_name(value)})" for value in contexts
                    ),
                    "has_contexts": bool(contexts),
                    "context_missing": " or ".join(
                        f"missing({sas_name(value)})" for value in contexts
                    ),
                    "strata": strata,
                    "strata_list": " ".join(
                        sas_name(value["name"]) for value in strata
                    ),
                    "unstratified": block.get("unstratified") is True,
                    "stratified": stratified.get("enabled") is True,
                    "interaction": interaction.get("enabled") is True,
                    "interaction_name": interaction_name,
                    "interaction_reference": interaction_reference,
                    "ci80": ci.get("ci80") is True,
                    "ci95": ci.get("ci95") is True,
                }
            )

        targets = _mapping(configuration.get("targets"), "targets")
        sas_targets = _mapping(targets.get("sas"), "targets.sas")
        display = _mapping(configuration.get("display"), "display")
        percent_decimals = int(display.get("percent_decimals", 1))
        effect_decimals = int(display.get("effect_decimals", 1))
        p_value_decimals = int(display.get("p_value_decimals", 4))
        return {
            "source_reference": _sas_reference(
                sas_targets.get("source_library"),
                sas_targets.get("source_member", source.get("dataset")),
                "Source target",
            ),
            "population_reference": _sas_reference(
                sas_targets.get("population_library"),
                sas_targets.get("population_member", population_input.get("dataset")),
                "Population target",
            ),
            "source_filter": _filter(
                configuration.get("dataset_filter"), "dataset_filter"
            ),
            "population_filter": _filter(population.get("filter"), "population.filter"),
            "subject": subject,
            "treatment": treatment,
            "population_subject": population_subject,
            "population_treatment": population_treatment,
            "control_literal": control_literal,
            "treatment_literal": treatment_literal,
            "control_label": str(control.get("label") or "Control"),
            "treatment_label": str(active.get("label") or "Treatment"),
            "test_method": method,
            "percent_format": f"8.{percent_decimals}",
            "effect_format": f"8.{effect_decimals}",
            "p_value_format": f"8.{p_value_decimals}",
            "p_value_threshold": f"{10 ** (-p_value_decimals):.{p_value_decimals}f}",
            "blocks": blocks,
            "output_reference": _target(
                sas_targets.get("output_dataset"), "output_dataset"
            ),
            "long_reference": _target(
                sas_targets.get("long_output_dataset"), "long_output_dataset"
            ),
            "diagnostics_reference": _target(
                sas_targets.get("diagnostics_dataset"), "diagnostics_dataset"
            ),
        }

    def generate(self, configuration: Mapping[str, object]) -> str:
        try:
            template = self.environment.get_template("efficacy_categorical.sas.j2")
            code = template.render(**self._prepare(configuration))
            return re.sub(r"(?:[ \t]*\n){3,}", "\n\n", code)
        except TemplateError as error:
            raise RuntimeError(
                f"Unable to render Efficacy Categorical SAS: {error}"
            ) from error


__all__ = ["SasEfficacyCategoricalGenerator"]
