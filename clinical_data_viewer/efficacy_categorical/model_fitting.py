from __future__ import annotations

import math
import warnings
from dataclasses import dataclass

import numpy as np
import pandas as pd
import statsmodels.api as sm
from statsmodels.tools.sm_exceptions import (
    PerfectSeparationError,
    PerfectSeparationWarning,
)


@dataclass(frozen=True, slots=True)
class LogisticResult:
    control_odds: float | None
    treatment_odds: float | None
    odds_ratio: float | None
    control_ci80: tuple[float, float] | None
    treatment_ci80: tuple[float, float] | None
    odds_ratio_ci80: tuple[float, float] | None
    control_ci95: tuple[float, float] | None
    treatment_ci95: tuple[float, float] | None
    odds_ratio_ci95: tuple[float, float] | None
    treatment_p_value: float | None
    interaction_p_value: float | None
    converged: bool
    diagnostic: str


def _interval(
    estimate: float,
    variance: float,
    z_value: float,
) -> tuple[float, float] | None:
    if variance < 0 or not math.isfinite(estimate) or not math.isfinite(variance):
        return None
    se = math.sqrt(variance)
    return (math.exp(estimate - z_value * se), math.exp(estimate + z_value * se))


def _dummy_columns(
    frame: pd.DataFrame,
    variable: str,
    reference_value: object,
) -> pd.DataFrame:
    values = [
        value
        for value in frame[variable].drop_duplicates().tolist()
        if value != reference_value
    ]
    values.sort(key=lambda value: (str(type(value)), str(value).casefold()))
    return pd.DataFrame(
        {
            f"{variable}_{index + 1}": (frame[variable] == value).astype(float)
            for index, value in enumerate(values)
        },
        index=frame.index,
    )


def fit_logistic_model(
    frame: pd.DataFrame,
    *,
    strata: tuple[str, ...] = (),
    strata_reference_values: tuple[object, ...] = (),
    interaction: str = "",
    interaction_reference_value: object | None = None,
) -> LogisticResult:
    empty = LogisticResult(
        None, None, None, None, None, None, None, None, None, None, None, False, "NE"
    )
    if (
        frame.empty
        or set(frame["event"].unique()) != {0, 1}
        or set(frame["trt"].unique()) != {0, 1}
    ):
        return empty

    design = pd.DataFrame(
        {"const": 1.0, "trt": frame["trt"].astype(float)}, index=frame.index
    )
    for variable, reference in zip(strata, strata_reference_values):
        if reference not in set(frame[variable].dropna().tolist()):
            return LogisticResult(
                None,
                None,
                None,
                None,
                None,
                None,
                None,
                None,
                None,
                None,
                None,
                False,
                f'Stratum reference value "{reference}" is absent.',
            )
        design = pd.concat([design, _dummy_columns(frame, variable, reference)], axis=1)

    interaction_columns: list[str] = []
    if interaction:
        if interaction_reference_value not in set(frame[interaction].dropna().tolist()):
            return LogisticResult(
                None,
                None,
                None,
                None,
                None,
                None,
                None,
                None,
                None,
                None,
                None,
                False,
                f'Interaction reference value "{interaction_reference_value}" is absent.',
            )
        interaction_dummies = _dummy_columns(
            frame, interaction, interaction_reference_value
        )
        design = pd.concat([design, interaction_dummies], axis=1)
        for column in interaction_dummies.columns:
            interaction_name = f"trt_x_{column}"
            design[interaction_name] = design["trt"] * design[column]
            interaction_columns.append(interaction_name)

    matrix = design.to_numpy(dtype=float)
    if np.linalg.matrix_rank(matrix) < matrix.shape[1]:
        return LogisticResult(
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            False,
            "Design matrix is rank deficient.",
        )
    try:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            result = sm.GLM(
                frame["event"].astype(float),
                design,
                family=sm.families.Binomial(),
            ).fit()
        if any(issubclass(item.category, PerfectSeparationWarning) for item in caught):
            return LogisticResult(
                None,
                None,
                None,
                None,
                None,
                None,
                None,
                None,
                None,
                None,
                None,
                False,
                "Perfect separation detected.",
            )
        if not bool(result.converged):
            return LogisticResult(
                None,
                None,
                None,
                None,
                None,
                None,
                None,
                None,
                None,
                None,
                None,
                False,
                "Model did not converge.",
            )
        covariance = result.cov_params()
        parameters = result.params
        intercept = float(parameters["const"])
        treatment_effect = float(parameters["trt"])
        control_variance = float(covariance.loc["const", "const"])
        treatment_variance = float(
            covariance.loc["const", "const"]
            + covariance.loc["trt", "trt"]
            + 2 * covariance.loc["const", "trt"]
        )
        or_variance = float(covariance.loc["trt", "trt"])
        interaction_p = None
        if interaction_columns:
            restriction = np.zeros((len(interaction_columns), len(design.columns)))
            for row, column in enumerate(interaction_columns):
                restriction[row, design.columns.get_loc(column)] = 1.0
            interaction_p = float(result.wald_test(restriction, scalar=True).pvalue)
        return LogisticResult(
            math.exp(intercept),
            math.exp(intercept + treatment_effect),
            math.exp(treatment_effect),
            _interval(intercept, control_variance, 1.2815515655446004),
            _interval(
                intercept + treatment_effect, treatment_variance, 1.2815515655446004
            ),
            _interval(treatment_effect, or_variance, 1.2815515655446004),
            _interval(intercept, control_variance, 1.959963984540054),
            _interval(
                intercept + treatment_effect, treatment_variance, 1.959963984540054
            ),
            _interval(treatment_effect, or_variance, 1.959963984540054),
            float(result.pvalues["trt"]),
            interaction_p,
            True,
            "",
        )
    except (
        PerfectSeparationError,
        np.linalg.LinAlgError,
        ValueError,
        ZeroDivisionError,
    ) as error:
        return LogisticResult(
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            None,
            False,
            str(error) or error.__class__.__name__,
        )


__all__ = ["LogisticResult", "fit_logistic_model"]
