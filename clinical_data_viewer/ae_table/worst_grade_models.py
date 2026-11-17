from __future__ import annotations

from dataclasses import dataclass

from ..domain import DatasetMetadata, VariableMetadata
from .models import AeTableConfig


def _field(metadata: DatasetMetadata, name: str, label: str) -> VariableMetadata:
    fields = {variable.name.casefold(): variable for variable in metadata.variables}
    variable = fields.get(name.casefold())
    if variable is None:
        raise ValueError(f'{label} "{name}" does not exist in the source dataset.')
    return variable


def _value_matches_type(value: object, variable: VariableMetadata) -> bool:
    if variable.kind == "character":
        return isinstance(value, str)
    return not isinstance(value, bool) and isinstance(value, (int, float))


@dataclass(frozen=True, slots=True)
class WorstGradeLevel:
    raw: object
    label: str
    rank: int
    order: int


@dataclass(frozen=True, slots=True)
class WorstGradeThreshold:
    rank: int
    label: str
    order: int


@dataclass(frozen=True, slots=True)
class AeWorstGradeConfig:
    base: AeTableConfig
    grade_variable: str
    fatal_variable: str
    fatal_value: object
    grade_levels: tuple[WorstGradeLevel, ...]
    thresholds: tuple[WorstGradeThreshold, ...]
    fatal_label: str = "Fatal"
    missing_label: str = "Missing"

    @property
    def fatal_rank(self) -> int:
        return max(level.rank for level in self.grade_levels) + 1

    def validate(
        self, source: DatasetMetadata, population: DatasetMetadata | None = None
    ) -> None:
        self.base.validate(source, population)
        grade = _field(source, self.grade_variable, "Grade variable")
        fatal = _field(source, self.fatal_variable, "Fatal variable")
        if not self.grade_levels:
            raise ValueError("Select at least one Grade level.")
        if not self.fatal_label.strip():
            raise ValueError("Fatal label cannot be empty.")
        if not self.missing_label.strip():
            raise ValueError("Missing Grade label cannot be empty.")
        raw_keys: list[tuple[type[object], object]] = []
        ranks: list[int] = []
        orders: list[int] = []
        for level in self.grade_levels:
            if not _value_matches_type(level.raw, grade):
                raise ValueError(
                    f"Grade value {level.raw!r} does not match {grade.name} storage type."
                )
            if not level.label.strip():
                raise ValueError("Grade labels cannot be empty.")
            if isinstance(level.rank, bool) or level.rank < 1:
                raise ValueError("Grade ranks must be positive integers.")
            if isinstance(level.order, bool) or level.order < 1:
                raise ValueError("Grade orders must be positive integers.")
            raw_keys.append((type(level.raw), level.raw))
            ranks.append(level.rank)
            orders.append(level.order)
        if len(raw_keys) != len(set(raw_keys)):
            raise ValueError("Grade raw values must be unique.")
        if len(ranks) != len(set(ranks)):
            raise ValueError("Grade ranks must be unique.")
        if len(orders) != len(set(orders)):
            raise ValueError("Grade orders must be unique.")
        if not _value_matches_type(self.fatal_value, fatal):
            raise ValueError(
                f"Fatal value {self.fatal_value!r} does not match {fatal.name} storage type."
            )
        threshold_orders: list[int] = []
        threshold_ranks: list[int] = []
        valid_ranks = set(ranks)
        for threshold in self.thresholds:
            if threshold.rank not in valid_ranks:
                raise ValueError(
                    f"Threshold rank {threshold.rank} must reference a configured Grade rank."
                )
            if not threshold.label.strip():
                raise ValueError("Threshold labels cannot be empty.")
            if isinstance(threshold.order, bool) or threshold.order < 1:
                raise ValueError("Threshold orders must be positive integers.")
            threshold_ranks.append(threshold.rank)
            threshold_orders.append(threshold.order)
        if len(threshold_ranks) != len(set(threshold_ranks)):
            raise ValueError("Threshold ranks must be unique.")
        if len(threshold_orders) != len(set(threshold_orders)):
            raise ValueError("Threshold orders must be unique.")


__all__ = [
    "AeWorstGradeConfig",
    "WorstGradeLevel",
    "WorstGradeThreshold",
]
