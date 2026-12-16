from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from scipy.stats import f, shapiro, t

from ..domain import DatasetHandle, VariableMetadata
from ..filter_engine import quote_identifier
from ..sqlite_access import connect_read_only
from ..statistics import qntldef5
from ..temp_manager import TempManager
from .configuration import write_efficacy_continuous_configuration
from .models import (
    ANALYSIS_STATISTICS,
    POOLED,
    SUMMARY_STATISTICS,
    EfficacyContinuousConfig,
)
from .result_store import EfficacyContinuousResultWriter, ResultRow

ProgressCallback = Callable[[str], None]


@dataclass(frozen=True, slots=True)
class GroupStatistics:
    n: int
    mean: float | None
    sd: float | None
    se: float | None
    median: float | None
    q1: float | None
    q3: float | None
    minimum: float | None
    maximum: float | None
    ci80: tuple[float, float] | None
    ci95: tuple[float, float] | None
    shapiro_p: float | None


@dataclass(frozen=True, slots=True)
class DifferenceStatistics:
    estimate: float | None
    se: float | None
    df: float | None
    ci80: tuple[float, float] | None
    ci95: tuple[float, float] | None
    p_value: float | None


def _missing(value: object, variable: VariableMetadata) -> bool:
    return value is None or (variable.kind == "character" and value == "")


def _sort_key(values: tuple[object, ...]) -> tuple[tuple[int, object], ...]:
    return tuple(
        (1, "")
        if value is None
        else (0, value if isinstance(value, (int, float)) else str(value).casefold())
        for value in values
    )


def _round_text(value: float | None, decimals: int) -> str:
    if value is None or not math.isfinite(value):
        return "—"
    quantum = Decimal(1).scaleb(-decimals)
    rounded = Decimal(str(value)).quantize(quantum, rounding=ROUND_HALF_UP)
    return f"{rounded:.{decimals}f}"


def _pair_text(values: tuple[float, float] | None, decimals: int) -> str:
    if values is None:
        return "—"
    return f"{_round_text(values[0], decimals)}, {_round_text(values[1], decimals)}"


def _group_statistics(values: list[float]) -> GroupStatistics:
    n = len(values)
    if not values:
        return GroupStatistics(
            0, None, None, None, None, None, None, None, None, None, None, None
        )
    mean = math.fsum(values) / n
    median = qntldef5(values, 0.5)
    q1 = qntldef5(values, 0.25)
    q3 = qntldef5(values, 0.75)
    sd = se = None
    ci80 = ci95 = None
    if n > 1:
        variance = math.fsum((value - mean) ** 2 for value in values) / (n - 1)
        sd = math.sqrt(variance)
        se = sd / math.sqrt(n)
        ci80 = (
            mean - float(t.ppf(0.9, n - 1)) * se,
            mean + float(t.ppf(0.9, n - 1)) * se,
        )
        ci95 = (
            mean - float(t.ppf(0.975, n - 1)) * se,
            mean + float(t.ppf(0.975, n - 1)) * se,
        )
    shapiro_p = None
    if 3 <= n <= 5000 and len(set(values)) > 1:
        shapiro_p = float(shapiro(values).pvalue)
    return GroupStatistics(
        n,
        mean,
        sd,
        se,
        median,
        q1,
        q3,
        min(values),
        max(values),
        ci80,
        ci95,
        shapiro_p,
    )


def _variance_p(control: GroupStatistics, treatment: GroupStatistics) -> float | None:
    if control.n < 2 or treatment.n < 2 or not control.sd or not treatment.sd:
        return None
    ratio = (treatment.sd**2) / (control.sd**2)
    cdf = float(f.cdf(ratio, treatment.n - 1, control.n - 1))
    return min(1.0, 2 * min(cdf, 1 - cdf))


def _difference(
    control: GroupStatistics,
    treatment: GroupStatistics,
    method: str,
) -> DifferenceStatistics:
    if (
        control.mean is None
        or treatment.mean is None
        or control.n < 2
        or treatment.n < 2
        or control.sd is None
        or treatment.sd is None
    ):
        return DifferenceStatistics(None, None, None, None, None, None)
    estimate = treatment.mean - control.mean
    var_c = control.sd**2
    var_t = treatment.sd**2
    if method == POOLED:
        df = float(control.n + treatment.n - 2)
        pooled = ((control.n - 1) * var_c + (treatment.n - 1) * var_t) / df
        se = math.sqrt(pooled * (1 / control.n + 1 / treatment.n))
    else:
        term_c = var_c / control.n
        term_t = var_t / treatment.n
        se = math.sqrt(term_c + term_t)
        denominator = (term_c**2) / (control.n - 1) + (term_t**2) / (treatment.n - 1)
        df = ((term_c + term_t) ** 2) / denominator if denominator else math.inf
    if not se:
        return DifferenceStatistics(estimate, 0.0, df, None, None, None)
    ci80 = (
        estimate - float(t.ppf(0.9, df)) * se,
        estimate + float(t.ppf(0.9, df)) * se,
    )
    ci95 = (
        estimate - float(t.ppf(0.975, df)) * se,
        estimate + float(t.ppf(0.975, df)) * se,
    )
    p_value = float(2 * t.sf(abs(estimate / se), df))
    return DifferenceStatistics(estimate, se, df, ci80, ci95, p_value)


class EfficacyContinuousEngine:
    def __init__(self, temp_manager: TempManager) -> None:
        self.temp_manager = temp_manager

    @staticmethod
    def _fields(handle: DatasetHandle) -> dict[str, VariableMetadata]:
        return {
            variable.name.casefold(): variable for variable in handle.metadata.variables
        }

    def _population_counts(
        self,
        source: DatasetHandle,
        population: DatasetHandle | None,
        config: EfficacyContinuousConfig,
    ) -> tuple[int, int]:
        handle = population or source
        fields = self._fields(handle)
        subject = fields[config.population_subject_variable.casefold()]
        treatment = fields[
            (
                config.population_treatment_variable or config.treatment_variable
            ).casefold()
        ]
        where = (
            f"({config.population_filter.sql}) AND "
            if config.population_filter.sql
            else ""
        )
        query = (
            f"SELECT count(DISTINCT {quote_identifier(subject.name)}) FROM dataset "
            f"WHERE {where}{quote_identifier(treatment.name)} = ?"
        )
        with closing(connect_read_only(handle.database_path)) as connection:
            control_n = int(
                connection.execute(
                    query,
                    (*config.population_filter.parameters, config.control_value),
                ).fetchone()[0]
            )
            treatment_n = int(
                connection.execute(
                    query,
                    (*config.population_filter.parameters, config.treatment_value),
                ).fetchone()[0]
            )
        return control_n, treatment_n

    def run(
        self,
        source: DatasetHandle,
        config: EfficacyContinuousConfig,
        progress: ProgressCallback | None = None,
        population: DatasetHandle | None = None,
    ) -> DatasetHandle:
        if not source.cache_complete:
            raise ValueError("The source dataset must finish loading first.")
        if population is not None and not population.cache_complete:
            raise ValueError("The Population Dataset must finish loading first.")
        config.validate(source.metadata, population.metadata if population else None)
        notify = progress or (lambda _message: None)
        fields = self._fields(source)
        subject = fields[config.subject_variable.casefold()]
        outcome = fields[config.outcome_variable.casefold()]
        treatment = fields[config.treatment_variable.casefold()]
        contexts = tuple(fields[name.casefold()] for name in config.context_variables)
        selected = (subject, outcome, treatment, *contexts)
        columns = ", ".join(quote_identifier(variable.name) for variable in selected)
        clauses = []
        parameters: list[object] = []
        if config.compiled_filter.sql:
            clauses.append(f"({config.compiled_filter.sql})")
            parameters.extend(config.compiled_filter.parameters)
        clauses.append(f"{quote_identifier(treatment.name)} IN (?, ?)")
        parameters.extend((config.control_value, config.treatment_value))
        where = " AND ".join(clauses)
        groups: dict[tuple[object, ...], dict[str, list[float]]] = defaultdict(
            lambda: {"control": [], "treatment": []}
        )
        seen: set[tuple[object, ...]] = set()
        missing_context = 0
        notify("Reading the two-group analysis universe…")
        with closing(connect_read_only(source.database_path)) as connection:
            base_where = (
                f"({config.compiled_filter.sql})"
                if config.compiled_filter.sql
                else "1 = 1"
            )
            missing_treatment = (
                f"({quote_identifier(treatment.name)} IS NULL OR "
                f"{quote_identifier(treatment.name)} = '')"
                if treatment.kind == "character"
                else f"{quote_identifier(treatment.name)} IS NULL"
            )
            if connection.execute(
                f"SELECT 1 FROM dataset WHERE {base_where} AND {missing_treatment} LIMIT 1",
                config.compiled_filter.parameters,
            ).fetchone():
                raise ValueError(
                    "Selected analysis records contain missing Treatment values."
                )
            rows = connection.execute(
                f"SELECT {columns} FROM dataset WHERE {where}", tuple(parameters)
            )
            for row in rows:
                raw_subject, raw_outcome, raw_treatment, *raw_context = row
                if _missing(raw_subject, subject):
                    raise ValueError(
                        "Selected analysis records contain missing Subject values."
                    )
                if any(
                    _missing(value, variable)
                    for value, variable in zip(raw_context, contexts)
                ):
                    missing_context += 1
                    continue
                if raw_outcome is None:
                    continue
                role = (
                    "control" if raw_treatment == config.control_value else "treatment"
                )
                context_key = tuple(raw_context)
                duplicate_key = (raw_subject, context_key, role)
                if duplicate_key in seen:
                    raise ValueError(
                        "More than one nonmissing outcome record exists for the same "
                        "Subject, Context, and Treatment. Refine the Dataset Filter."
                    )
                seen.add(duplicate_key)
                groups[context_key][role].append(float(raw_outcome))

        control_n, treatment_n = self._population_counts(source, population, config)
        directory = self.temp_manager.create_dataset_directory()
        writer = EfficacyContinuousResultWriter(directory / "dataset.sqlite")
        try:
            writer.add_exclusion_summary(missing_context)
            for context_key in sorted(groups, key=_sort_key):
                control_stats = _group_statistics(groups[context_key]["control"])
                treatment_stats = _group_statistics(groups[context_key]["treatment"])
                difference = _difference(control_stats, treatment_stats, config.method)
                variance_p = _variance_p(control_stats, treatment_stats)
                context_label = (
                    " / ".join(str(value) for value in context_key) or "Overall"
                )
                item = config.item_label.strip() or outcome.label or outcome.name
                if config.unit.strip():
                    item = f"{item} ({config.unit.strip()})"
                summary_rows = {
                    "n": ("n", str(control_stats.n), str(treatment_stats.n), ""),
                    "mean": (
                        "Mean",
                        _round_text(control_stats.mean, config.value_decimals),
                        _round_text(treatment_stats.mean, config.value_decimals),
                        "",
                    ),
                    "sd": (
                        "SD",
                        _round_text(control_stats.sd, config.value_decimals),
                        _round_text(treatment_stats.sd, config.value_decimals),
                        "",
                    ),
                    "se": (
                        "SE",
                        _round_text(control_stats.se, config.value_decimals),
                        _round_text(treatment_stats.se, config.value_decimals),
                        "",
                    ),
                    "ci80_mean": (
                        "80% CI (Mean)",
                        _pair_text(control_stats.ci80, config.value_decimals),
                        _pair_text(treatment_stats.ci80, config.value_decimals),
                        "",
                    ),
                    "ci95_mean": (
                        "95% CI (Mean)",
                        _pair_text(control_stats.ci95, config.value_decimals),
                        _pair_text(treatment_stats.ci95, config.value_decimals),
                        "",
                    ),
                    "median": (
                        "Median",
                        _round_text(control_stats.median, config.value_decimals),
                        _round_text(treatment_stats.median, config.value_decimals),
                        "",
                    ),
                    "q1_q3": (
                        "Q1, Q3",
                        _pair_text(
                            (control_stats.q1, control_stats.q3)
                            if control_stats.q1 is not None
                            and control_stats.q3 is not None
                            else None,
                            config.value_decimals,
                        ),
                        _pair_text(
                            (treatment_stats.q1, treatment_stats.q3)
                            if treatment_stats.q1 is not None
                            and treatment_stats.q3 is not None
                            else None,
                            config.value_decimals,
                        ),
                        "",
                    ),
                    "min_max": (
                        "Min, Max",
                        _pair_text(
                            (control_stats.minimum, control_stats.maximum)
                            if control_stats.minimum is not None
                            and control_stats.maximum is not None
                            else None,
                            config.value_decimals,
                        ),
                        _pair_text(
                            (treatment_stats.minimum, treatment_stats.maximum)
                            if treatment_stats.minimum is not None
                            and treatment_stats.maximum is not None
                            else None,
                            config.value_decimals,
                        ),
                        "",
                    ),
                }
                analysis_rows = {
                    "n": ("n", str(control_stats.n), str(treatment_stats.n), ""),
                    "estimate": (
                        "Estimate",
                        _round_text(control_stats.mean, config.value_decimals),
                        _round_text(treatment_stats.mean, config.value_decimals),
                        _round_text(difference.estimate, config.value_decimals),
                    ),
                    "se": (
                        "SE",
                        _round_text(control_stats.se, config.value_decimals),
                        _round_text(treatment_stats.se, config.value_decimals),
                        _round_text(difference.se, config.value_decimals),
                    ),
                    "ci80": (
                        "80% CI",
                        _pair_text(control_stats.ci80, config.value_decimals),
                        _pair_text(treatment_stats.ci80, config.value_decimals),
                        _pair_text(difference.ci80, config.value_decimals),
                    ),
                    "ci95": (
                        "95% CI",
                        _pair_text(control_stats.ci95, config.value_decimals),
                        _pair_text(treatment_stats.ci95, config.value_decimals),
                        _pair_text(difference.ci95, config.value_decimals),
                    ),
                    "p_value": (
                        "p-value",
                        "",
                        "",
                        _round_text(difference.p_value, config.p_value_decimals),
                    ),
                }
                rows_to_write: list[tuple[str, str, str, str]] = []
                if config.include_summary:
                    rows_to_write.append(("Summary statistics", "", "", ""))
                    selected_summary = set(config.summary_statistics)
                    rows_to_write.extend(
                        summary_rows[key]
                        for key in SUMMARY_STATISTICS
                        if key in selected_summary
                    )
                if config.include_analysis:
                    rows_to_write.append(("Unadjusted analysis", "", "", ""))
                    selected_analysis = set(config.analysis_statistics)
                    rows_to_write.extend(
                        analysis_rows[key]
                        for key in ANALYSIS_STATISTICS
                        if key in selected_analysis
                    )
                for (
                    statistic,
                    control_value,
                    treatment_value,
                    difference_value,
                ) in rows_to_write:
                    writer.add_row(
                        ResultRow(
                            item,
                            context_label,
                            statistic,
                            control_value,
                            treatment_value,
                            difference_value,
                            context_key,
                            control_role="section" if not control_value else "group",
                            treatment_role="section"
                            if not treatment_value
                            else "group",
                            difference_role="section"
                            if not difference_value
                            else "difference",
                        )
                    )
                if config.include_analysis:
                    writer.add_diagnostic(
                        context_key,
                        "control",
                        control_stats.n,
                        control_stats.shapiro_p,
                        variance_p,
                        config.method,
                    )
                    writer.add_diagnostic(
                        context_key,
                        "treatment",
                        treatment_stats.n,
                        treatment_stats.shapiro_p,
                        variance_p,
                        config.method,
                    )
            configuration_path = directory / "efficacy_continuous_config.json"
            write_efficacy_continuous_configuration(
                configuration_path, source, config, population=population
            )
            return writer.finish(
                directory,
                source,
                configuration_path,
                config.control_label,
                config.treatment_label,
                control_n,
                treatment_n,
            )
        except BaseException:
            writer.abort(self.temp_manager, directory)
            raise


__all__ = [
    "DifferenceStatistics",
    "EfficacyContinuousEngine",
    "GroupStatistics",
]
