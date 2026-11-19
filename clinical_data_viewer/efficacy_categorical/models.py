from __future__ import annotations

from dataclasses import dataclass, field
from math import isfinite

from ..domain import DatasetMetadata, VariableMetadata
from ..filter_engine import CompiledFilter

CHI_SQUARE = "chi_square"
FISHER_EXACT = "fisher_exact"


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
class EfficacyCategoricalBlock:
    block_id: str
    label: str
    outcome_variable: str
    event_values: tuple[object, ...]
    context_variables: tuple[str, ...] = ()
    level_order: tuple[object, ...] = ()
    strata_variables: tuple[str, ...] = ()
    strata_reference_values: tuple[object, ...] = ()
    interaction_variable: str = ""
    interaction_reference_value: object | None = None
    include_unstratified: bool = True
    include_stratified: bool = False
    include_interaction: bool = False
    show_ci80: bool = True
    show_ci95: bool = True


@dataclass(frozen=True, slots=True)
class EfficacyCategoricalConfig:
    subject_variable: str
    treatment_variable: str
    control_value: object
    treatment_value: object
    control_label: str
    treatment_label: str
    blocks: tuple[EfficacyCategoricalBlock, ...]
    compiled_filter: CompiledFilter = field(
        default_factory=lambda: CompiledFilter("", ())
    )
    filter_text: str = ""
    population_subject_variable: str = "USUBJID"
    population_treatment_variable: str = ""
    population_filter: CompiledFilter = field(
        default_factory=lambda: CompiledFilter("", ())
    )
    population_filter_text: str = ""
    test_method: str = CHI_SQUARE
    percent_decimals: int = 1
    effect_decimals: int = 1
    p_value_decimals: int = 4

    def validate(
        self,
        metadata: DatasetMetadata,
        population_metadata: DatasetMetadata | None,
    ) -> None:
        fields = {variable.name.casefold(): variable for variable in metadata.variables}

        def require(name: str, role: str) -> VariableMetadata:
            variable = fields.get(name.strip().casefold())
            if variable is None:
                raise ValueError(f'{role} "{name}" does not exist.')
            return variable

        subject = require(self.subject_variable, "Subject Variable")
        treatment = require(self.treatment_variable, "Treatment Variable")
        control_key = _typed_value(self.control_value, treatment, "Control value")
        treatment_key = _typed_value(self.treatment_value, treatment, "Treatment value")
        if control_key == treatment_key:
            raise ValueError("Control and Treatment values must be different.")
        if not self.control_label.strip() or not self.treatment_label.strip():
            raise ValueError("Control and Treatment labels cannot be empty.")
        if self.test_method not in {CHI_SQUARE, FISHER_EXACT}:
            raise ValueError(
                "Categorical test must be Pearson Chi-square or Fisher Exact."
            )
        if not self.blocks:
            raise ValueError("Add at least one Analysis Block.")
        block_ids = [block.block_id.casefold() for block in self.blocks]
        if any(not value for value in block_ids) or len(block_ids) != len(
            set(block_ids)
        ):
            raise ValueError("Analysis Block IDs must be nonempty and unique.")

        for block in self.blocks:
            outcome = require(block.outcome_variable, "Outcome Variable")
            if not block.label.strip():
                raise ValueError(f"Analysis Block {block.block_id} requires a label.")
            if not block.event_values:
                raise ValueError(
                    f"Analysis Block {block.block_id} requires Event Levels."
                )
            typed_events = [
                _typed_value(value, outcome, "Event Level")
                for value in block.event_values
            ]
            if len(typed_events) != len(set(typed_events)):
                raise ValueError(
                    f"Analysis Block {block.block_id} has duplicate Event Levels."
                )
            typed_order = [
                _typed_value(value, outcome, "Level Order")
                for value in block.level_order
            ]
            if len(typed_order) != len(set(typed_order)):
                raise ValueError(
                    f"Analysis Block {block.block_id} has duplicate Level Order values."
                )
            contexts = [
                require(name, "Context Variable") for name in block.context_variables
            ]
            strata = [
                require(name, "Stratification Variable")
                for name in block.strata_variables
            ]
            names = [
                subject.name.casefold(),
                treatment.name.casefold(),
                outcome.name.casefold(),
                *(variable.name.casefold() for variable in contexts),
                *(variable.name.casefold() for variable in strata),
            ]
            if len(names) != len(set(names)):
                raise ValueError(
                    f"Analysis Block {block.block_id} variable roles must be different."
                )
            if block.include_stratified:
                if not strata:
                    raise ValueError(
                        f"Analysis Block {block.block_id} requires Stratification Variables."
                    )
                if len(strata) != len(block.strata_reference_values):
                    raise ValueError(
                        f"Analysis Block {block.block_id} requires one reference value per stratum."
                    )
                for variable, value in zip(strata, block.strata_reference_values):
                    _typed_value(value, variable, "Stratum reference value")
            if block.include_interaction:
                if not block.include_stratified:
                    raise ValueError(
                        f"Analysis Block {block.block_id} Interaction requires Stratified Odds."
                    )
                if not block.interaction_variable:
                    raise ValueError(
                        f"Analysis Block {block.block_id} requires an Interaction Variable."
                    )
                interaction = require(
                    block.interaction_variable, "Interaction Variable"
                )
                if interaction.name.casefold() in names:
                    raise ValueError(
                        f"Analysis Block {block.block_id} Interaction Variable must have a unique role."
                    )
                _typed_value(
                    block.interaction_reference_value,
                    interaction,
                    "Interaction reference value",
                )
            if not block.include_unstratified and not block.include_stratified:
                raise ValueError(
                    f"Analysis Block {block.block_id} must include an odds analysis."
                )

        for value, label in (
            (self.percent_decimals, "Percent decimals"),
            (self.effect_decimals, "Effect decimals"),
            (self.p_value_decimals, "P-value decimals"),
        ):
            if (
                isinstance(value, bool)
                or not isinstance(value, int)
                or not 0 <= value <= 4
            ):
                raise ValueError(f"{label} must be between 0 and 4.")

        if population_metadata is None:
            raise ValueError("Select a Population Dataset.")
        population_fields = {
            variable.name.casefold(): variable
            for variable in population_metadata.variables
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
    "CHI_SQUARE",
    "FISHER_EXACT",
    "EfficacyCategoricalBlock",
    "EfficacyCategoricalConfig",
]
