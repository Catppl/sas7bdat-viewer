from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TypeAlias

from ..categorical.drilldown import _field, _missing_sql
from ..domain import DatasetMetadata
from ..filter_engine import CompiledFilter, quote_identifier


@dataclass(frozen=True, slots=True)
class VariableRef:
    """Canonical variable identity and type semantics used by renderers."""

    name: str
    kind: str


@dataclass(frozen=True, slots=True)
class And:
    children: tuple[ConditionNode, ...]


@dataclass(frozen=True, slots=True)
class Or:
    children: tuple[ConditionNode, ...]


@dataclass(frozen=True, slots=True)
class SourceFilter:
    """Opaque bridge to the existing validated FilterEngine result."""

    original_text: str
    compiled_filter: CompiledFilter


@dataclass(frozen=True, slots=True)
class Missing:
    variable: VariableRef


@dataclass(frozen=True, slots=True)
class NotMissing:
    variable: VariableRef


@dataclass(frozen=True, slots=True)
class Equals:
    variable: VariableRef
    value: object


ConditionNode: TypeAlias = And | Or | SourceFilter | Missing | NotMissing | Equals


@dataclass(frozen=True, slots=True)
class DerivedWorstGradeSubjectScope:
    """Stable resolver semantics; never contains resolved patient identifiers."""

    scope_type: str
    rule_type: str
    rule_rank: int | None
    treatment: object | None
    soc: object | None
    pt: object | None


@dataclass(frozen=True, slots=True)
class AeDrilldownCondition:
    row_predicate: ConditionNode
    derived_subject_scope: DerivedWorstGradeSubjectScope | None = None


@dataclass(frozen=True, slots=True)
class WorstGradeScopeInput:
    """Cell semantics used only while building a condition object."""

    row_type: str
    scope_type: str
    rule_type: str | None
    rule_rank: int | None

    @classmethod
    def from_cell(cls, cell) -> WorstGradeScopeInput:
        return cls(
            row_type=cell.row_type,
            scope_type=cell.scope_type,
            rule_type=cell.rule_type,
            rule_rank=cell.rule_rank,
        )


def _and(*nodes: ConditionNode | None) -> ConditionNode:
    active = tuple(node for node in nodes if node is not None)
    if not active:
        return And(())
    if len(active) == 1:
        return active[0]
    return And(active)


def _or(*nodes: ConditionNode) -> ConditionNode:
    active = tuple(nodes)
    if len(active) == 1:
        return active[0]
    return Or(active)


def _variable(metadata: DatasetMetadata, name: str) -> VariableRef:
    field = _field(metadata, name)
    return VariableRef(field.name, field.kind)


def _literal(value: object, variable: VariableRef) -> str:
    if variable.kind == "character":
        return '"' + str(value).replace('"', '""') + '"'
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{variable.name} requires a numeric value.")
    numeric = float(value)
    if not math.isfinite(numeric):
        raise ValueError(f"{variable.name} requires a finite value.")
    return format(numeric, ".15g")


def _render_sqlite(node: ConditionNode) -> tuple[str, tuple[object, ...]]:
    if isinstance(node, And):
        rendered = [_render_sqlite(child) for child in node.children]
        active = [(sql, params) for sql, params in rendered if sql]
        return (
            " AND ".join(f"({sql})" for sql, _ in active),
            tuple(value for _sql, params in active for value in params),
        )
    if isinstance(node, Or):
        rendered = [_render_sqlite(child) for child in node.children]
        active = [(sql, params) for sql, params in rendered if sql]
        return (
            " OR ".join(f"({sql})" for sql, _ in active),
            tuple(value for _sql, params in active for value in params),
        )
    if isinstance(node, SourceFilter):
        return node.compiled_filter.sql, node.compiled_filter.parameters
    if isinstance(node, Missing):
        return _missing_sql(node.variable.name, node.variable.kind, missing=True), ()
    if isinstance(node, NotMissing):
        return _missing_sql(node.variable.name, node.variable.kind, missing=False), ()
    if isinstance(node, Equals):
        if node.value is None:
            return _missing_sql(
                node.variable.name, node.variable.kind, missing=True
            ), ()
        return f"{quote_identifier(node.variable.name)} = ?", (node.value,)
    raise TypeError(f"Unsupported AE Drill-down condition node: {type(node).__name__}")


def render_sqlite(
    condition: AeDrilldownCondition | ConditionNode,
) -> tuple[str, tuple[object, ...]]:
    """Render only the row predicate to SQLite SQL and bound parameters."""
    node = (
        condition.row_predicate
        if isinstance(condition, AeDrilldownCondition)
        else condition
    )
    return _render_sqlite(node)


def _render_display_node(node: ConditionNode) -> str:
    if isinstance(node, And):
        return " and ".join(
            rendered
            for child in node.children
            if (rendered := _render_display_node(child))
        )
    if isinstance(node, Or):
        rendered = " or ".join(_render_display_node(child) for child in node.children)
        return f"({rendered})"
    if isinstance(node, SourceFilter):
        text = node.original_text.strip()
        return f"({text})" if text else ""
    if isinstance(node, Missing):
        return f"missing({node.variable.name})"
    if isinstance(node, NotMissing):
        return f"not missing({node.variable.name})"
    if isinstance(node, Equals):
        return f"{node.variable.name} = {_literal(node.value, node.variable)}"
    raise TypeError(f"Unsupported AE Drill-down condition node: {type(node).__name__}")


def _scope_text(scope: DerivedWorstGradeSubjectScope) -> str:
    parts = [f"scope={scope.scope_type}", f"rule={scope.rule_type}"]
    if scope.rule_rank is not None:
        parts.append(f"rank={scope.rule_rank}")
    if scope.treatment is not None:
        parts.append(f"treatment={scope.treatment}")
    if scope.soc is not None:
        parts.append(f"SOC={scope.soc}")
    if scope.pt is not None:
        parts.append(f"PT={scope.pt}")
    return "; ".join(parts)


def render_display(condition: AeDrilldownCondition) -> str:
    """Render provenance text from the same condition used for execution."""
    text = _render_display_node(condition.row_predicate)
    if condition.derived_subject_scope is not None:
        description = (
            "[Derived Worst Grade subject scope: "
            f"{_scope_text(condition.derived_subject_scope)}]"
        )
        text = f"{text}; {description}" if text else description
    return text


def _hierarchy_node(
    metadata, variable_name: str, value: object, config
) -> ConditionNode:
    variable = _variable(metadata, variable_name)
    level = (
        "soc" if variable_name.casefold() == config.soc_variable.casefold() else "pt"
    )
    if config.missing_policy_for(level) == "uncoded" and value == "Uncoded":
        return _or(Missing(variable), Equals(variable, "Uncoded"))
    return Equals(variable, value)


def _eligible_hierarchy_nodes(metadata, config, scope: WorstGradeScopeInput):
    include_pt = False
    if scope.rule_type is not None:
        include_pt = scope.scope_type in {"overall", "soc"}
    elif scope.row_type in {"any_pt", "soc_any_pt"}:
        include_pt = True
    include_soc = scope.rule_type is not None or scope.row_type in {
        "any_soc",
        "any_pt",
        "soc_any_pt",
    }
    nodes: list[ConditionNode] = []
    if include_soc and config.missing_policy_for("soc") == "exclude":
        nodes.append(NotMissing(_variable(metadata, config.soc_variable)))
    if include_pt and config.missing_policy_for("pt") == "exclude":
        nodes.append(NotMissing(_variable(metadata, config.pt_variable)))
    return nodes


def build_ae_drilldown_condition(
    metadata,
    config,
    cell,
    *,
    denominator: bool = False,
    worst_grade_context: WorstGradeScopeInput | None = None,
) -> AeDrilldownCondition:
    """Build the single semantic source for AE Drill-down execution and display."""
    if denominator and config.denominator.type == "population":
        source_filter = SourceFilter(
            config.denominator.population_filter_text,
            config.denominator.population_filter,
        )
    else:
        source_filter = SourceFilter(
            config.dataset_filter_text,
            config.dataset_filter,
        )

    nodes: list[ConditionNode] = [
        source_filter,
        NotMissing(_variable(metadata, config.subject_id_variable)),
    ]
    if cell.treatment is not None:
        treatment_name = (
            config.denominator.population_treatment_variable
            or config.treatment_variable
            if denominator and config.denominator.type == "population"
            else config.treatment_variable
        )
        nodes.append(Equals(_variable(metadata, treatment_name), cell.treatment))

    if not denominator:
        if cell.soc is not None:
            nodes.append(
                _hierarchy_node(metadata, config.soc_variable, cell.soc, config)
            )
        if cell.pt is not None:
            nodes.append(_hierarchy_node(metadata, config.pt_variable, cell.pt, config))
        if worst_grade_context is not None:
            nodes.extend(
                _eligible_hierarchy_nodes(metadata, config, worst_grade_context)
            )

    scope = None
    if (
        not denominator
        and worst_grade_context is not None
        and worst_grade_context.rule_type is not None
    ):
        scope = DerivedWorstGradeSubjectScope(
            scope_type=worst_grade_context.scope_type,
            rule_type=worst_grade_context.rule_type,
            rule_rank=worst_grade_context.rule_rank,
            treatment=cell.treatment,
            soc=cell.soc,
            pt=cell.pt,
        )
    return AeDrilldownCondition(_and(*nodes), scope)


def variable_ref(metadata, name: str) -> VariableRef:
    """Expose metadata-to-semantic conversion for focused unit tests."""
    return _variable(metadata, name)


__all__ = [
    "AeDrilldownCondition",
    "And",
    "ConditionNode",
    "DerivedWorstGradeSubjectScope",
    "Equals",
    "Missing",
    "NotMissing",
    "Or",
    "SourceFilter",
    "VariableRef",
    "WorstGradeScopeInput",
    "build_ae_drilldown_condition",
    "render_display",
    "render_sqlite",
    "variable_ref",
]
