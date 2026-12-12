"""Semantic row scopes shared by Rule-Based calculation and Drill-down."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from ..domain import DatasetMetadata, VariableMetadata
from ..filter_engine import CompiledFilter, quote_identifier
from .models import RuleBasedConfig, RuleBasedRow

ScopeTarget = Literal["source", "population"]


@dataclass(frozen=True, slots=True)
class VariableRef:
    """A Rule-Based variable with its missing-value semantics."""

    name: str
    kind: str


@dataclass(frozen=True, slots=True)
class SourceFilter:
    """An existing compiled FilterEngine result kept as an opaque leaf."""

    original_text: str
    compiled_filter: CompiledFilter


@dataclass(frozen=True, slots=True)
class Equals:
    variable: VariableRef
    value: object


@dataclass(frozen=True, slots=True)
class Missing:
    variable: VariableRef


@dataclass(frozen=True, slots=True)
class NotMissing:
    variable: VariableRef


TreatmentPredicate = Equals | Missing


@dataclass(frozen=True, slots=True)
class RuleBasedScope:
    """The Rule-Based business universe before output projection."""

    target: ScopeTarget
    target_filter: SourceFilter
    row_filter: SourceFilter | None = None
    treatment_predicate: TreatmentPredicate | None = None
    analysis_nonmissing: NotMissing | None = None


def _fields(metadata: DatasetMetadata) -> dict[str, VariableMetadata]:
    return {variable.name.casefold(): variable for variable in metadata.variables}


def _variable_ref(metadata: DatasetMetadata, name: str) -> VariableRef:
    try:
        variable = _fields(metadata)[name.casefold()]
    except KeyError as error:
        raise ValueError(f"Unknown Rule-Based variable: {name}") from error
    return VariableRef(variable.name, variable.kind)


def _missing_sql(variable: VariableRef) -> str:
    column = quote_identifier(variable.name)
    if variable.kind == "character":
        return f"({column} IS NULL OR {column} = '')"
    return f"({column} IS NULL)"


def _not_missing_sql(variable: VariableRef) -> str:
    return f"NOT ({_missing_sql(variable)})"


def _and(*clauses: tuple[str, tuple[object, ...]]) -> CompiledFilter:
    active = [(sql, parameters) for sql, parameters in clauses if sql]
    if not active:
        return CompiledFilter("", ())
    return CompiledFilter(
        " AND ".join(f"({sql})" for sql, _parameters in active),
        tuple(value for _sql, parameters in active for value in parameters),
    )


def render_scope(scope: RuleBasedScope) -> CompiledFilter:
    """Render one Rule-Based scope using raw cached-column semantics."""

    clauses: list[tuple[str, tuple[object, ...]]] = [
        (
            scope.target_filter.compiled_filter.sql,
            scope.target_filter.compiled_filter.parameters,
        )
    ]
    if scope.row_filter is not None:
        clauses.append(
            (
                scope.row_filter.compiled_filter.sql,
                scope.row_filter.compiled_filter.parameters,
            )
        )
    predicate = scope.treatment_predicate
    if isinstance(predicate, Equals):
        if predicate.value is None:
            raise ValueError("Rule-Based Equals cannot use None; use Missing.")
        clauses.append(
            (f"{quote_identifier(predicate.variable.name)} = ?", (predicate.value,))
        )
    elif isinstance(predicate, Missing):
        clauses.append((_missing_sql(predicate.variable), ()))
    if scope.analysis_nonmissing is not None:
        clauses.append((_not_missing_sql(scope.analysis_nonmissing.variable), ()))
    return _and(*clauses)


def _display_value(variable: VariableRef, value: object) -> str:
    if value is None:
        raise ValueError("Rule-Based Equals cannot use None; use Missing.")
    if variable.kind == "character":
        return '"' + str(value).replace('"', '""') + '"'
    return str(value)


def render_scope_display(scope: RuleBasedScope) -> str:
    """Render the same scope as human-readable, read-only provenance text."""

    clauses: list[str] = []
    for source_filter in (scope.target_filter, scope.row_filter):
        if source_filter is not None and source_filter.original_text.strip():
            clauses.append(f"({source_filter.original_text.strip()})")
    predicate = scope.treatment_predicate
    if isinstance(predicate, Equals):
        clauses.append(
            f"{predicate.variable.name} = "
            f"{_display_value(predicate.variable, predicate.value)}"
        )
    elif isinstance(predicate, Missing):
        clauses.append(f"{predicate.variable.name} is missing")
    if scope.analysis_nonmissing is not None:
        clauses.append(f"{scope.analysis_nonmissing.variable.name} is not missing")
    return " AND ".join(clauses)


def _source_filter(config: RuleBasedConfig) -> SourceFilter:
    return SourceFilter(config.dataset_filter_text, config.dataset_filter)


def _population_filter(config: RuleBasedConfig) -> SourceFilter:
    return SourceFilter(
        config.denominator.population_filter_text,
        config.denominator.population_filter,
    )


def build_numerator_scope(
    metadata: DatasetMetadata,
    config: RuleBasedConfig,
    row: RuleBasedRow,
    treatment_value: object | None,
) -> RuleBasedScope:
    treatment = (
        Equals(_variable_ref(metadata, config.treatment_variable), treatment_value)
        if treatment_value is not None
        else None
    )
    return RuleBasedScope(
        target="source",
        target_filter=_source_filter(config),
        row_filter=SourceFilter(row.row_filter_text, row.row_filter),
        treatment_predicate=treatment,
    )


def build_denominator_scope(
    metadata: DatasetMetadata,
    config: RuleBasedConfig,
    treatment_value: object | None,
    *,
    population: bool = False,
) -> RuleBasedScope:
    if population:
        treatment_name = (
            config.denominator.population_treatment_variable
            or config.treatment_variable
        )
        target = "population"
        target_filter = _population_filter(config)
        analysis_nonmissing = None
    else:
        treatment_name = config.treatment_variable
        target = "source"
        target_filter = _source_filter(config)
        analysis_nonmissing = (
            NotMissing(
                _variable_ref(metadata, config.denominator.analysis_value_variable)
            )
            if config.denominator.type == "nonmissing"
            else None
        )
    treatment = (
        Equals(_variable_ref(metadata, treatment_name), treatment_value)
        if treatment_value is not None
        else None
    )
    return RuleBasedScope(
        target=target,
        target_filter=target_filter,
        treatment_predicate=treatment,
        analysis_nonmissing=analysis_nonmissing,
    )


def build_treatment_resolution_scope(
    metadata: DatasetMetadata,
    config: RuleBasedConfig,
    row: RuleBasedRow | None = None,
    *,
    population: bool = False,
) -> RuleBasedScope:
    return RuleBasedScope(
        target="population" if population else "source",
        target_filter=_population_filter(config)
        if population
        else _source_filter(config),
        row_filter=(
            None
            if population or row is None
            else SourceFilter(row.row_filter_text, row.row_filter)
        ),
        treatment_predicate=None,
    )


def build_missing_treatment_scope(
    metadata: DatasetMetadata,
    config: RuleBasedConfig,
    *,
    row: RuleBasedRow | None = None,
    population: bool = False,
) -> RuleBasedScope:
    treatment_name = (
        config.denominator.population_treatment_variable or config.treatment_variable
        if population
        else config.treatment_variable
    )
    return RuleBasedScope(
        target="population" if population else "source",
        target_filter=_population_filter(config)
        if population
        else _source_filter(config),
        row_filter=(
            None
            if population or row is None
            else SourceFilter(row.row_filter_text, row.row_filter)
        ),
        treatment_predicate=Missing(_variable_ref(metadata, treatment_name)),
    )


__all__ = [
    "Equals",
    "Missing",
    "NotMissing",
    "RuleBasedScope",
    "SourceFilter",
    "VariableRef",
    "build_denominator_scope",
    "build_missing_treatment_scope",
    "build_numerator_scope",
    "build_treatment_resolution_scope",
    "render_scope",
    "render_scope_display",
]
