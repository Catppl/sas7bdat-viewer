"""Lazy public exports for SAS generators."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .ae_table_generator import SasAeTableGenerator
    from .ae_worst_grade_generator import SasAeWorstGradeGenerator
    from .baseline_characteristics_generator import SasBaselineCharacteristicsGenerator
    from .categorical_generator import SasCategoricalGenerator
    from .change_from_baseline_generator import SasChangeFromBaselineGenerator
    from .efficacy_categorical_generator import SasEfficacyCategoricalGenerator
    from .efficacy_continuous_generator import SasEfficacyContinuousGenerator
    from .generator import SasProcMeansGenerator
    from .listing_generator import SasListingGenerator
    from .proc_means_vertical_generator import SasProcMeansVerticalGenerator
    from .rule_based_generator import SasRuleBasedGenerator
    from .shift_table_generator import SasShiftTableGenerator

__all__ = [
    "SasAeTableGenerator",
    "SasAeWorstGradeGenerator",
    "SasBaselineCharacteristicsGenerator",
    "SasCategoricalGenerator",
    "SasChangeFromBaselineGenerator",
    "SasEfficacyCategoricalGenerator",
    "SasEfficacyContinuousGenerator",
    "SasListingGenerator",
    "SasProcMeansGenerator",
    "SasProcMeansVerticalGenerator",
    "SasRuleBasedGenerator",
    "SasShiftTableGenerator",
]

_EXPORTS = {
    "SasAeTableGenerator": (".ae_table_generator", "SasAeTableGenerator"),
    "SasAeWorstGradeGenerator": (
        ".ae_worst_grade_generator",
        "SasAeWorstGradeGenerator",
    ),
    "SasBaselineCharacteristicsGenerator": (
        ".baseline_characteristics_generator",
        "SasBaselineCharacteristicsGenerator",
    ),
    "SasCategoricalGenerator": (".categorical_generator", "SasCategoricalGenerator"),
    "SasChangeFromBaselineGenerator": (
        ".change_from_baseline_generator",
        "SasChangeFromBaselineGenerator",
    ),
    "SasEfficacyCategoricalGenerator": (
        ".efficacy_categorical_generator",
        "SasEfficacyCategoricalGenerator",
    ),
    "SasEfficacyContinuousGenerator": (
        ".efficacy_continuous_generator",
        "SasEfficacyContinuousGenerator",
    ),
    "SasListingGenerator": (".listing_generator", "SasListingGenerator"),
    "SasProcMeansGenerator": (".generator", "SasProcMeansGenerator"),
    "SasProcMeansVerticalGenerator": (
        ".proc_means_vertical_generator",
        "SasProcMeansVerticalGenerator",
    ),
    "SasRuleBasedGenerator": (".rule_based_generator", "SasRuleBasedGenerator"),
    "SasShiftTableGenerator": (".shift_table_generator", "SasShiftTableGenerator"),
}


def __getattr__(name: str):
    try:
        module_name, attribute = _EXPORTS[name]
    except KeyError as error:
        raise AttributeError(name) from error
    from importlib import import_module

    value = getattr(import_module(module_name, __name__), attribute)
    globals()[name] = value
    return value
