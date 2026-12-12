from __future__ import annotations

from dataclasses import dataclass
from typing import TypeAlias

from ..filter_engine import CompiledFilter


@dataclass(frozen=True, slots=True)
class VariableRef:
    """A PROC MEANS variable reference with its already-known SAS kind."""

    name: str
    kind: str


@dataclass(frozen=True, slots=True)
class SourceFilter:
    """Opaque leaf that reuses the existing global FilterEngine result."""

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


@dataclass(frozen=True, slots=True)
class And:
    terms: tuple[ConditionNode, ...]


@dataclass(frozen=True, slots=True)
class Or:
    terms: tuple[ConditionNode, ...]


ConditionNode: TypeAlias = SourceFilter | Missing | NotMissing | Equals | And | Or


@dataclass(frozen=True, slots=True)
class ProcMeansDrilldownCondition:
    """The semantic row condition for one PROC MEANS Drill-down cell.

    Execution snapshots belong to the completed result context, not this object.
    """

    row_predicate: ConditionNode


__all__ = [
    "And",
    "ConditionNode",
    "Equals",
    "Missing",
    "NotMissing",
    "Or",
    "ProcMeansDrilldownCondition",
    "SourceFilter",
    "VariableRef",
]
