from __future__ import annotations

from dataclasses import dataclass, field
from math import isfinite

from ..domain import DatasetMetadata, VariableMetadata
from ..filter_engine import CompiledFilter

WELCH = "welch"
POOLED = "pooled"
SUMMARY_STATISTICS = (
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
ANALYSIS_STATISTICS = ("n", "estimate", "se", "ci80", "ci95", "p_value")


def _typed_value(value: object, variable: VariableMetadata, label: str) -> object:
    if value is None or (variable.kind == "character" and value == ""):
        raise ValueError(f"{label} cannot be missing.")
    if variable.kind == "numeric":
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise TypeError(f"{label} must be numeric.")
        numeric = float(value)
        if not isfinite(numeric):
            raise ValueError(f"{label} must be finite.")
        return numeric
    if not isinstance(value, str):
        raise TypeError(f"{label} must be character.")
    return value.casefold()


@dataclass(frozen=True, slots=True)
class EfficacyContinuousConfig:
    subject_variable: str
    outcome_variable: str
    treatment_variable: str
    control_value: object
    treatment_value: object
    control_label: str
    treatment_label: str
    context_variables: tuple[str, ...] = ()
    compiled_filter: CompiledFilter = field(
        default_factory=lambda: CompiledFilter("", ())
    )
    filter_text: str = ""
    method: str = WELCH
    item_label: str = "Analysis Variable"
    unit: str = ""
    value_decimals: int = 1
    p_value_decimals: int = 3
    population_subject_variable: str = "USUBJID"
    population_treatment_variable: str = ""
    population_filter: CompiledFilter = field(
        default_factory=lambda: CompiledFilter("", ())
    )
    population_filter_text: str = ""
    include_summary: bool = True
    summary_statistics: tuple[str, ...] = SUMMARY_STATISTICS
    include_analysis: bool = True
    analysis_statistics: tuple[str, ...] = ANALYSIS_STATISTICS

    def validate(
        self,
        metadata: DatasetMetadata,
        population_metadata: DatasetMetadata | None = None,
    ) -> None:
        fields = {variable.name.casefold(): variable for variable in metadata.variables}

        def require(name: str, role: str) -> VariableMetadata:
            variable = fields.get(name.strip().casefold())
            if variable is None:
                raise ValueError(f'{role} "{name}" does not exist.')
            return variable

        subject = require(self.subject_variable, "Subject Variable")
        outcome = require(self.outcome_variable, "Outcome Variable")
        treatment = require(self.treatment_variable, "Treatment Variable")
        if outcome.kind != "numeric":
            raise ValueError("Outcome Variable must be numeric.")
        contexts = tuple(
            require(name, "Context Variable") for name in self.context_variables
        )
        names = [
            subject.name.casefold(),
            outcome.name.casefold(),
            treatment.name.casefold(),
            *(variable.name.casefold() for variable in contexts),
        ]
        if len(names) != len(set(names)):
            raise ValueError("Efficacy Continuous variable roles must be different.")
        if len({name.casefold() for name in self.context_variables}) != len(
            self.context_variables
        ):
            raise ValueError("Context Variables contain duplicates.")
        control_key = _typed_value(self.control_value, treatment, "Control value")
        treatment_key = _typed_value(self.treatment_value, treatment, "Treatment value")
        if control_key == treatment_key:
            raise ValueError("Control and Treatment values must be different.")
        if not self.control_label.strip() or not self.treatment_label.strip():
            raise ValueError("Control and Treatment labels cannot be empty.")
        if self.method not in {WELCH, POOLED}:
            raise ValueError("Method must be Welch or Pooled Student t-test.")
        if not isinstance(self.include_summary, bool) or not isinstance(
            self.include_analysis, bool
        ):
            raise TypeError("Section selections must be boolean values.")
        if not self.include_summary and not self.include_analysis:
            raise ValueError(
                "Select Summary Statistics, Unadjusted Analysis, or both."
            )

        def validate_statistics(
            selected: tuple[str, ...],
            allowed: tuple[str, ...],
            enabled: bool,
            label: str,
        ) -> None:
            if len(selected) != len(set(selected)):
                raise ValueError(f"{label} contains duplicate display items.")
            unsupported = [value for value in selected if value not in allowed]
            if unsupported:
                raise ValueError(
                    f"Unsupported {label} display item: {unsupported[0]}."
                )
            if enabled and not selected:
                raise ValueError(f"Select at least one {label} display item.")

        validate_statistics(
            self.summary_statistics,
            SUMMARY_STATISTICS,
            self.include_summary,
            "Summary Statistics",
        )
        validate_statistics(
            self.analysis_statistics,
            ANALYSIS_STATISTICS,
            self.include_analysis,
            "Unadjusted Analysis",
        )
        for value, label in (
            (self.value_decimals, "Value decimals"),
            (self.p_value_decimals, "P-value decimals"),
        ):
            if (
                isinstance(value, bool)
                or not isinstance(value, int)
                or not 0 <= value <= 4
            ):
                raise ValueError(f"{label} must be between 0 and 4.")

        population = population_metadata or metadata
        population_fields = {
            variable.name.casefold(): variable for variable in population.variables
        }
        population_subject = population_fields.get(
            self.population_subject_variable.casefold()
        )
        population_treatment_name = (
            self.population_treatment_variable or self.treatment_variable
        )
        population_treatment = population_fields.get(
            population_treatment_name.casefold()
        )
        if population_subject is None:
            raise ValueError(
                f'Population Subject Variable "{self.population_subject_variable}" does not exist.'
            )
        if population_treatment is None:
            raise ValueError(
                f'Population Treatment Variable "{population_treatment_name}" does not exist.'
            )
        if population_treatment.kind != treatment.kind:
            raise ValueError(
                "Analysis and Population Treatment variables must have matching storage types."
            )
        _typed_value(self.control_value, population_treatment, "Control value")
        _typed_value(self.treatment_value, population_treatment, "Treatment value")


__all__ = [
    "ANALYSIS_STATISTICS",
    "POOLED",
    "SUMMARY_STATISTICS",
    "WELCH",
    "EfficacyContinuousConfig",
]
