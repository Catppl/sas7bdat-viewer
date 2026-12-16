from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Callable
from contextlib import closing
from decimal import ROUND_HALF_UP, Decimal

import pandas as pd
from scipy.stats import chi2_contingency, fisher_exact

from ..domain import DatasetHandle, VariableMetadata
from ..filter_engine import quote_identifier
from ..sqlite_access import connect_read_only
from ..temp_manager import TempManager
from .configuration import write_efficacy_categorical_configuration
from .model_fitting import LogisticResult, fit_logistic_model
from .models import CHI_SQUARE, EfficacyCategoricalBlock, EfficacyCategoricalConfig
from .result_store import EfficacyCategoricalResultWriter, ResultRow

ProgressCallback = Callable[[str], None]


def _missing(value: object, variable: VariableMetadata) -> bool:
    return value is None or (variable.kind == "character" and value == "")


def _sort_value(value: object) -> tuple[int, object]:
    return (
        (1, "")
        if value is None
        else (0, value if isinstance(value, (int, float)) else str(value).casefold())
    )


def _round_text(value: float | None, decimals: int, *, missing: str = "NE") -> str:
    if value is None or not math.isfinite(value):
        return missing
    quantum = Decimal(1).scaleb(-decimals)
    rounded = Decimal(str(value)).quantize(quantum, rounding=ROUND_HALF_UP)
    return f"{rounded:.{decimals}f}"


def _p_text(value: float | None, decimals: int) -> str:
    if value is None or not math.isfinite(value):
        return "NE"
    threshold = Decimal(1).scaleb(-decimals)
    if Decimal(str(value)) < threshold:
        return f"<{threshold:.{decimals}f}"
    return _round_text(value, decimals)


def _pair_text(value: tuple[float, float] | None, decimals: int) -> str:
    if value is None:
        return "NE"
    return f"({_round_text(value[0], decimals)}, {_round_text(value[1], decimals)})"


def _count_percent(count: int, denominator: int, decimals: int) -> str:
    percent = 100.0 * count / denominator if denominator else 0.0
    return f"{count} ({_round_text(percent, decimals, missing='0')})"


def _model_rows(
    block: EfficacyCategoricalBlock,
    result: LogisticResult,
    control_n: int,
    treatment_n: int,
    decimals: int,
    p_decimals: int,
) -> list[tuple[str, str, str, str, str]]:
    rows = [
        (
            "Odds",
            _round_text(result.control_odds, decimals),
            _round_text(result.treatment_odds, decimals),
            _round_text(result.odds_ratio, decimals),
            "model",
        ),
        ("n", str(control_n), str(treatment_n), "", "model_universe"),
    ]
    if block.show_ci80:
        rows.append(
            (
                "80% CI",
                _pair_text(result.control_ci80, decimals),
                _pair_text(result.treatment_ci80, decimals),
                _pair_text(result.odds_ratio_ci80, decimals),
                "model",
            )
        )
    if block.show_ci95:
        rows.append(
            (
                "95% CI",
                _pair_text(result.control_ci95, decimals),
                _pair_text(result.treatment_ci95, decimals),
                _pair_text(result.odds_ratio_ci95, decimals),
                "model",
            )
        )
    rows.append(
        ("p-value", "", "", _p_text(result.treatment_p_value, p_decimals), "model")
    )
    return rows


class EfficacyCategoricalEngine:
    def __init__(self, temp_manager: TempManager) -> None:
        self.temp_manager = temp_manager

    @staticmethod
    def _fields(handle: DatasetHandle) -> dict[str, VariableMetadata]:
        return {
            variable.name.casefold(): variable for variable in handle.metadata.variables
        }

    def _population_counts(
        self,
        population: DatasetHandle,
        config: EfficacyCategoricalConfig,
    ) -> tuple[int, int]:
        fields = self._fields(population)
        subject = fields[config.population_subject_variable.casefold()]
        treatment = fields[
            (
                config.population_treatment_variable or config.treatment_variable
            ).casefold()
        ]
        prefix = (
            f"({config.population_filter.sql}) AND "
            if config.population_filter.sql
            else ""
        )
        query = (
            f"SELECT count(DISTINCT {quote_identifier(subject.name)}) FROM dataset "
            f"WHERE {prefix}{quote_identifier(treatment.name)} = ?"
        )
        with closing(connect_read_only(population.database_path)) as connection:
            control = int(
                connection.execute(
                    query, (*config.population_filter.parameters, config.control_value)
                ).fetchone()[0]
            )
            treatment_n = int(
                connection.execute(
                    query,
                    (*config.population_filter.parameters, config.treatment_value),
                ).fetchone()[0]
            )
        return control, treatment_n

    def _read_block(
        self,
        source: DatasetHandle,
        config: EfficacyCategoricalConfig,
        block: EfficacyCategoricalBlock,
    ) -> tuple[dict[tuple[object, ...], list[dict[str, object]]], dict[str, int]]:
        fields = self._fields(source)
        subject = fields[config.subject_variable.casefold()]
        treatment = fields[config.treatment_variable.casefold()]
        outcome = fields[block.outcome_variable.casefold()]
        contexts = tuple(fields[name.casefold()] for name in block.context_variables)
        strata = tuple(fields[name.casefold()] for name in block.strata_variables)
        interaction = (
            fields.get(block.interaction_variable.casefold())
            if block.interaction_variable
            else None
        )
        selected = (
            subject,
            treatment,
            outcome,
            *contexts,
            *strata,
            *((interaction,) if interaction else ()),
        )
        columns = ", ".join(quote_identifier(variable.name) for variable in selected)
        clauses = []
        parameters: list[object] = []
        if config.compiled_filter.sql:
            clauses.append(f"({config.compiled_filter.sql})")
            parameters.extend(config.compiled_filter.parameters)
        clauses.append(f"{quote_identifier(treatment.name)} IN (?, ?)")
        parameters.extend((config.control_value, config.treatment_value))
        where = " AND ".join(clauses)
        base_where = (
            f"({config.compiled_filter.sql})" if config.compiled_filter.sql else "1 = 1"
        )
        missing_treatment = (
            f"({quote_identifier(treatment.name)} IS NULL OR {quote_identifier(treatment.name)} = '')"
            if treatment.kind == "character"
            else f"{quote_identifier(treatment.name)} IS NULL"
        )
        by_context: dict[
            tuple[object, ...], dict[tuple[object, str], dict[str, object]]
        ] = defaultdict(dict)
        exclusions = {"missing_outcome": 0, "missing_context": 0}
        with closing(connect_read_only(source.database_path)) as connection:
            if connection.execute(
                f"SELECT 1 FROM dataset WHERE {base_where} AND {missing_treatment} LIMIT 1",
                config.compiled_filter.parameters,
            ).fetchone():
                raise ValueError(
                    "Selected analysis records contain missing Treatment values."
                )
            for row in connection.execute(
                f"SELECT {columns} FROM dataset WHERE {where}", tuple(parameters)
            ):
                raw_subject, raw_treatment, raw_outcome, *rest = row
                if _missing(raw_subject, subject):
                    raise ValueError(
                        "Selected analysis records contain missing Subject values."
                    )
                context_values = tuple(rest[: len(contexts)])
                if any(
                    _missing(value, variable)
                    for value, variable in zip(context_values, contexts)
                ):
                    exclusions["missing_context"] += 1
                    continue
                if _missing(raw_outcome, outcome):
                    exclusions["missing_outcome"] += 1
                    continue
                offset = len(contexts)
                strata_values = tuple(rest[offset : offset + len(strata)])
                offset += len(strata)
                interaction_value = rest[offset] if interaction else None
                role = (
                    "control" if raw_treatment == config.control_value else "treatment"
                )
                record = {
                    "subject": raw_subject,
                    "role": role,
                    "outcome": raw_outcome,
                    "strata": strata_values,
                    "interaction": interaction_value,
                }
                key = (raw_subject, role)
                prior = by_context[context_values].get(key)
                if prior is None:
                    by_context[context_values][key] = record
                elif prior != record:
                    raise ValueError(
                        f"Analysis Block {block.block_id} contains conflicting records for the same Subject, Context, and Treatment."
                    )
        return {
            key: list(records.values()) for key, records in by_context.items()
        }, exclusions

    def run(
        self,
        source: DatasetHandle,
        population: DatasetHandle,
        config: EfficacyCategoricalConfig,
        progress: ProgressCallback | None = None,
    ) -> DatasetHandle:
        if not source.cache_complete or not population.cache_complete:
            raise ValueError(
                "Source and Population datasets must finish loading first."
            )
        config.validate(source.metadata, population.metadata)
        notify = progress or (lambda _message: None)
        control_big_n, treatment_big_n = self._population_counts(population, config)
        directory = self.temp_manager.create_dataset_directory()
        writer = EfficacyCategoricalResultWriter(directory / "dataset.sqlite")
        try:
            for block_index, block in enumerate(config.blocks, 1):
                notify(
                    f"Calculating Analysis Block {block_index} of {len(config.blocks)}…"
                )
                grouped, exclusions = self._read_block(source, config, block)
                for reason, count in exclusions.items():
                    writer.add_exclusion(block.block_id, reason, count)
                for context_values in sorted(
                    grouped,
                    key=lambda values: tuple(_sort_value(value) for value in values),
                ):
                    records = grouped[context_values]
                    roles = {
                        "control": [
                            record for record in records if record["role"] == "control"
                        ],
                        "treatment": [
                            record
                            for record in records
                            if record["role"] == "treatment"
                        ],
                    }
                    control_n = len(roles["control"])
                    treatment_n = len(roles["treatment"])
                    discovered = {record["outcome"] for record in records}
                    custom = [
                        value for value in block.level_order if value in discovered
                    ]
                    remaining = sorted(discovered.difference(custom), key=_sort_value)
                    levels = [*custom, *remaining]
                    event_set = set(block.event_values)
                    context_label = (
                        " / ".join(str(value) for value in context_values) or "Overall"
                    )
                    writer.add_row(
                        ResultRow(
                            block.block_id,
                            block.label,
                            context_label,
                            "Participant status",
                            "",
                            "",
                            "",
                            context_values,
                            "section",
                        )
                    )
                    writer.add_row(
                        ResultRow(
                            block.block_id,
                            block.label,
                            context_label,
                            "Number of participants",
                            str(control_n),
                            str(treatment_n),
                            "",
                            context_values,
                            "observed_denominator",
                        )
                    )
                    for level in levels:
                        control_count = sum(
                            record["outcome"] == level for record in roles["control"]
                        )
                        treatment_count = sum(
                            record["outcome"] == level for record in roles["treatment"]
                        )
                        writer.add_row(
                            ResultRow(
                                block.block_id,
                                block.label,
                                context_label,
                                str(level),
                                _count_percent(
                                    control_count, control_n, config.percent_decimals
                                ),
                                _count_percent(
                                    treatment_count,
                                    treatment_n,
                                    config.percent_decimals,
                                ),
                                "",
                                context_values,
                                "level",
                                (level,),
                            )
                        )
                    control_event = sum(
                        record["outcome"] in event_set for record in roles["control"]
                    )
                    treatment_event = sum(
                        record["outcome"] in event_set for record in roles["treatment"]
                    )
                    control_risk = control_event / control_n if control_n else None
                    treatment_risk = (
                        treatment_event / treatment_n if treatment_n else None
                    )
                    risk_difference = (
                        None
                        if control_risk is None or treatment_risk is None
                        else 100.0 * (treatment_risk - control_risk)
                    )
                    writer.add_row(
                        ResultRow(
                            block.block_id,
                            block.label,
                            context_label,
                            "Risk difference",
                            "",
                            "",
                            _round_text(risk_difference, config.effect_decimals),
                            context_values,
                            "event",
                            block.event_values,
                        )
                    )
                    table = [
                        [control_event, control_n - control_event],
                        [treatment_event, treatment_n - treatment_event],
                    ]
                    test_p = None
                    if control_n and treatment_n:
                        if config.test_method == CHI_SQUARE:
                            try:
                                _statistic, test_p, _df, expected = chi2_contingency(
                                    table, correction=False
                                )
                                if (expected < 5).any():
                                    writer.add_diagnostic(
                                        block.block_id,
                                        context_values,
                                        "categorical_test",
                                        "warning",
                                        "At least one expected 2x2 cell count is below 5; consider two-sided Fisher Exact.",
                                    )
                            except ValueError as error:
                                writer.add_diagnostic(
                                    block.block_id,
                                    context_values,
                                    "categorical_test",
                                    "warning",
                                    str(error),
                                )
                        else:
                            _odds_ratio, test_p = fisher_exact(
                                table, alternative="two-sided"
                            )
                    writer.add_row(
                        ResultRow(
                            block.block_id,
                            block.label,
                            context_label,
                            "Categorical p-value",
                            "",
                            "",
                            _p_text(
                                float(test_p) if test_p is not None else None,
                                config.p_value_decimals,
                            ),
                            context_values,
                            "event",
                            block.event_values,
                        )
                    )

                    frame = pd.DataFrame(
                        [
                            {
                                "event": int(record["outcome"] in event_set),
                                "trt": int(record["role"] == "treatment"),
                                **{
                                    f"strata_{index}": value
                                    for index, value in enumerate(record["strata"])
                                },
                                **(
                                    {"interaction": record["interaction"]}
                                    if block.interaction_variable
                                    else {}
                                ),
                            }
                            for record in records
                        ]
                    )
                    if block.include_unstratified:
                        result = fit_logistic_model(frame)
                        writer.add_row(
                            ResultRow(
                                block.block_id,
                                block.label,
                                context_label,
                                "Unstratified odds",
                                "",
                                "",
                                "",
                                context_values,
                                "section",
                            )
                        )
                        for (
                            statistic,
                            control,
                            treatment,
                            difference,
                            role,
                        ) in _model_rows(
                            block,
                            result,
                            control_n,
                            treatment_n,
                            config.effect_decimals,
                            config.p_value_decimals,
                        ):
                            writer.add_row(
                                ResultRow(
                                    block.block_id,
                                    block.label,
                                    context_label,
                                    statistic,
                                    control,
                                    treatment,
                                    difference,
                                    context_values,
                                    role,
                                    block.event_values,
                                )
                            )
                        writer.add_diagnostic(
                            block.block_id,
                            context_values,
                            "unstratified_model",
                            "ok" if result.converged else "warning",
                            result.diagnostic,
                        )
                    if block.include_stratified:
                        strata_names = tuple(
                            f"strata_{index}"
                            for index in range(len(block.strata_variables))
                        )
                        required = list(strata_names)
                        if block.include_interaction:
                            required.append("interaction")
                        model_frame = frame.dropna(subset=required)
                        result = fit_logistic_model(
                            model_frame,
                            strata=strata_names,
                            strata_reference_values=block.strata_reference_values,
                            interaction="interaction"
                            if block.include_interaction
                            else "",
                            interaction_reference_value=block.interaction_reference_value,
                        )
                        model_control_n = int((model_frame["trt"] == 0).sum())
                        model_treatment_n = int((model_frame["trt"] == 1).sum())
                        writer.add_row(
                            ResultRow(
                                block.block_id,
                                block.label,
                                context_label,
                                "Stratified odds",
                                "",
                                "",
                                "",
                                context_values,
                                "section",
                            )
                        )
                        for (
                            statistic,
                            control,
                            treatment,
                            difference,
                            role,
                        ) in _model_rows(
                            block,
                            result,
                            model_control_n,
                            model_treatment_n,
                            config.effect_decimals,
                            config.p_value_decimals,
                        ):
                            writer.add_row(
                                ResultRow(
                                    block.block_id,
                                    block.label,
                                    context_label,
                                    statistic,
                                    control,
                                    treatment,
                                    difference,
                                    context_values,
                                    role,
                                    block.event_values,
                                )
                            )
                        if block.include_interaction:
                            writer.add_row(
                                ResultRow(
                                    block.block_id,
                                    block.label,
                                    context_label,
                                    "p-value interaction",
                                    "",
                                    "",
                                    _p_text(
                                        result.interaction_p_value,
                                        config.p_value_decimals,
                                    ),
                                    context_values,
                                    "model",
                                    block.event_values,
                                )
                            )
                        writer.add_diagnostic(
                            block.block_id,
                            context_values,
                            "stratified_model",
                            "ok" if result.converged else "warning",
                            result.diagnostic,
                        )

            configuration_path = directory / "efficacy_categorical_config.json"
            write_efficacy_categorical_configuration(
                configuration_path, source, population, config
            )
            return writer.finish(
                directory,
                source,
                configuration_path,
                config.control_label,
                config.treatment_label,
                control_big_n,
                treatment_big_n,
            )
        except BaseException:
            writer.abort(self.temp_manager, directory)
            raise


__all__ = ["EfficacyCategoricalEngine"]
