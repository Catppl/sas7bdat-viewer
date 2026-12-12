"""Rule-based clinical n (%) tables."""

from .configuration import (
    build_rule_based_configuration,
    rule_based_configuration_json,
    write_rule_based_configuration,
)
from .engine import MissingTreatmentError, RuleBasedEngine
from .execution import RuleBasedExecutionSnapshot
from .models import (
    RuleBasedConfig,
    RuleBasedDenominator,
    RuleBasedRow,
)
from .result_store import RuleBasedLongResultBuilder
from .scope import (
    Equals,
    Missing,
    NotMissing,
    RuleBasedScope,
    SourceFilter,
    VariableRef,
    build_denominator_scope,
    build_missing_treatment_scope,
    build_numerator_scope,
    build_treatment_resolution_scope,
    render_scope,
)

__all__ = [
    "Equals",
    "Missing",
    "MissingTreatmentError",
    "NotMissing",
    "RuleBasedConfig",
    "RuleBasedDenominator",
    "RuleBasedEngine",
    "RuleBasedExecutionSnapshot",
    "RuleBasedLongResultBuilder",
    "RuleBasedRow",
    "RuleBasedScope",
    "SourceFilter",
    "VariableRef",
    "build_denominator_scope",
    "build_missing_treatment_scope",
    "build_numerator_scope",
    "build_rule_based_configuration",
    "build_treatment_resolution_scope",
    "render_scope",
    "rule_based_configuration_json",
    "write_rule_based_configuration",
]
