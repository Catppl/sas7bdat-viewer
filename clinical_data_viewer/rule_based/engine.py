from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable
from contextlib import closing
from dataclasses import replace

from ..domain import DatasetHandle, DatasetMetadata, VariableMetadata
from ..filter_engine import CompiledFilter, quote_identifier
from ..temp_manager import TempManager
from .configuration import write_rule_based_configuration
from .execution import (
    RuleBasedExecutionSnapshot,
    apply_execution_snapshot,
    effective_expression,
)
from .models import RuleBasedConfig, RuleBasedRow
from .result_store import RuleBasedResultWriter
from .scope import (
    build_denominator_scope,
    build_missing_treatment_scope,
    build_numerator_scope,
    build_treatment_resolution_scope,
    render_scope,
)

TOTAL_KEY = "__rule_based_total__"

ProgressCallback = Callable[[str], None]


class MissingTreatmentError(ValueError):
    """Calculation is blocked until missing treatment values are removed."""


def _missing(value: object, variable: VariableMetadata) -> bool:
    return value is None or (variable.kind == "character" and value == "")


def _canonical(value: object) -> object:
    if value is None:
        return None
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def _json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str)


def _display(value: object) -> str:
    return "(Missing)" if value is None else str(value)


def _missing_sql(variable: VariableMetadata) -> str:
    column = quote_identifier(variable.name)
    return (
        f"({column} IS NULL OR {column} = '')"
        if variable.kind == "character"
        else f"{column} IS NULL"
    )


def _not_missing_sql(variable: VariableMetadata) -> str:
    return f"NOT ({_missing_sql(variable)})"


def _missing_expression_sql(expression: str, kind: str) -> str:
    return (
        f"({expression} IS NULL OR {expression} = '')"
        if kind == "character"
        else f"({expression} IS NULL)"
    )


def _not_missing_expression_sql(expression: str, kind: str) -> str:
    return f"NOT ({_missing_expression_sql(expression, kind)})"


class RuleBasedEngine:
    """Calculate row-rule n (%) results from cached SQLite datasets."""

    def __init__(self, temp_manager: TempManager) -> None:
        self.temp_manager = temp_manager

    def run(
        self,
        source: DatasetHandle,
        config: RuleBasedConfig,
        population: DatasetHandle | None = None,
        progress: ProgressCallback | None = None,
        source_execution_snapshot: RuleBasedExecutionSnapshot | None = None,
        population_execution_snapshot: RuleBasedExecutionSnapshot | None = None,
    ) -> DatasetHandle:
        if not source.cache_complete:
            raise ValueError("The source dataset must finish loading first.")
        if population is not None and not population.cache_complete:
            raise ValueError("The denominator dataset must finish loading first.")
        config.validate(source.metadata, population.metadata if population else None)
        notify = progress or (lambda _message: None)
        fields = self._fields(source.metadata)
        treatment = fields[config.treatment_variable.casefold()]
        subject = fields[config.subject_id_variable.casefold()]
        notify("Collecting treatment levels…")
        treatments = self.resolve_treatment_levels(
            source,
            config,
            population,
            source_execution_snapshot,
            population_execution_snapshot,
        )
        directory = self.temp_manager.create_dataset_directory()
        writer = RuleBasedResultWriter(directory / "dataset.sqlite", treatments, config)
        try:
            denominator = self._denominator(
                source,
                population,
                config,
                treatment,
                subject,
                notify,
                source_execution_snapshot,
                population_execution_snapshot,
            )
            for index, row in enumerate(config.rows, start=1):
                notify(
                    f"Calculating Rule-based Table… row {index}/{len(config.rows)}: {row.item}"
                )
                numerator = self._numerator(
                    source,
                    config,
                    row,
                    treatment,
                    subject,
                    source_execution_snapshot,
                )
                writer.add_row(row, numerator, denominator, treatments)
            notify(f"Finalizing Rule-based Table… {writer.row_count:,} rows")
            configuration_path = directory / "rule_based_config.json"
            write_rule_based_configuration(
                configuration_path,
                source,
                config,
                population,
                treatments,
            )
            result = writer.finish(directory, source)
            return replace(result, configuration_path=configuration_path)
        except BaseException:
            writer.abort(self.temp_manager, directory)
            raise

    def resolve_treatment_levels(
        self,
        source: DatasetHandle,
        config: RuleBasedConfig,
        population: DatasetHandle | None = None,
        source_execution_snapshot: RuleBasedExecutionSnapshot | None = None,
        population_execution_snapshot: RuleBasedExecutionSnapshot | None = None,
    ) -> list[tuple[str, object, str]]:
        """Validate inputs and resolve the exact treatment order for codegen."""
        if not source.cache_complete:
            raise ValueError("The source dataset must finish loading first.")
        if population is not None and not population.cache_complete:
            raise ValueError("The denominator dataset must finish loading first.")
        config.validate(source.metadata, population.metadata if population else None)
        treatment = self._fields(source.metadata)[config.treatment_variable.casefold()]
        if config.denominator.type == "population" and population is not None:
            population_treatment_name = (
                config.denominator.population_treatment_variable
                or config.treatment_variable
            )
            denominator_treatment = self._fields(population.metadata)[
                population_treatment_name.casefold()
            ]
        else:
            denominator_treatment = treatment
        self._check_missing_treatments(
            source, config, treatment, source_execution_snapshot
        )
        if config.denominator.type == "population" and population is not None:
            self._check_missing_population_treatment(
                population,
                config,
                denominator_treatment,
                population_execution_snapshot,
            )
        treatments: list[tuple[str, object, str]] = []
        for row in config.rows:
            rendered = render_scope(
                build_treatment_resolution_scope(source.metadata, config, row)
            )
            treatments = self._merge_levels(
                treatments,
                self._treatment_levels(
                    source,
                    rendered.sql,
                    rendered.parameters,
                    treatment,
                    source_execution_snapshot,
                ),
            )
        if config.denominator.type == "population" and population is not None:
            rendered = render_scope(
                build_treatment_resolution_scope(
                    population.metadata, config, population=True
                )
            )
            treatments = self._merge_levels(
                treatments,
                self._treatment_levels(
                    population,
                    rendered.sql,
                    rendered.parameters,
                    denominator_treatment,
                    population_execution_snapshot,
                ),
            )
        return treatments

    @staticmethod
    def _fields(metadata: DatasetMetadata) -> dict[str, VariableMetadata]:
        return {variable.name.casefold(): variable for variable in metadata.variables}

    @staticmethod
    def _connection(handle: DatasetHandle) -> sqlite3.Connection:
        return sqlite3.connect(
            handle.database_path.resolve().as_uri() + "?mode=ro", uri=True
        )

    @staticmethod
    def _merge_levels(
        first: list[tuple[str, object, str]], second: list[tuple[str, object, str]]
    ) -> list[tuple[str, object, str]]:
        known = {key for key, _value, _label in first}
        return first + [entry for entry in second if entry[0] not in known]

    def _treatment_levels(
        self,
        handle: DatasetHandle,
        where_sql: str,
        parameters: tuple[object, ...],
        treatment: VariableMetadata,
        execution_snapshot: RuleBasedExecutionSnapshot | None = None,
    ) -> list[tuple[str, object, str]]:
        compiled = CompiledFilter(where_sql, parameters)
        if execution_snapshot is not None:
            compiled = apply_execution_snapshot(
                handle.metadata, compiled, execution_snapshot
            )
        where = f" WHERE {compiled.sql}" if compiled.sql else ""
        query = (
            f"SELECT DISTINCT "
            f"{effective_expression(treatment.name, execution_snapshot)} "
            f"FROM dataset{where}"
        )
        with closing(self._connection(handle)) as connection:
            if execution_snapshot is not None:
                execution_snapshot.validate_source(handle)
                execution_snapshot.attach(connection)
            values = [
                _canonical(row[0])
                for row in connection.execute(query, compiled.parameters)
            ]
        values.sort(key=lambda value: (value is None, str(value)))
        return [(_json(value), value, _display(value)) for value in values]

    def _check_missing_treatments(
        self,
        source: DatasetHandle,
        config: RuleBasedConfig,
        treatment: VariableMetadata,
        execution_snapshot: RuleBasedExecutionSnapshot | None = None,
    ) -> None:
        details: list[str] = []
        for row in config.rows:
            rendered = render_scope(
                build_missing_treatment_scope(source.metadata, config, row=row)
            )
            compiled = (
                apply_execution_snapshot(
                    source.metadata,
                    rendered,
                    execution_snapshot,
                )
                if execution_snapshot is not None
                else rendered
            )
            sql, params = compiled.sql, compiled.parameters
            where = f" WHERE {sql}" if sql else ""
            with closing(self._connection(source)) as connection:
                if execution_snapshot is not None:
                    execution_snapshot.validate_source(source)
                    execution_snapshot.attach(connection)
                count = int(
                    connection.execute(
                        f"SELECT count(*) FROM dataset{where}", params
                    ).fetchone()[0]
                )
            if count:
                details.append(
                    f"- {row.item}: {count:,} record(s) with missing treatment"
                )
        if details:
            raise MissingTreatmentError(
                "Missing treatment values were found. Modify the Dataset Filter or Row Filter before running:\n"
                + "\n".join(details)
            )

    def _check_missing_population_treatment(
        self,
        population: DatasetHandle,
        config: RuleBasedConfig,
        treatment: VariableMetadata,
        execution_snapshot: RuleBasedExecutionSnapshot | None = None,
    ) -> None:
        rendered = render_scope(
            build_missing_treatment_scope(population.metadata, config, population=True)
        )
        compiled = (
            apply_execution_snapshot(
                population.metadata,
                rendered,
                execution_snapshot,
            )
            if execution_snapshot is not None
            else rendered
        )
        sql = f" WHERE {compiled.sql}" if compiled.sql else ""
        with closing(self._connection(population)) as connection:
            if execution_snapshot is not None:
                execution_snapshot.validate_source(population)
                execution_snapshot.attach(connection)
            count = int(
                connection.execute(
                    f"SELECT count(*) FROM dataset{sql}", compiled.parameters
                ).fetchone()[0]
            )
        if count:
            raise MissingTreatmentError(
                "Missing treatment values were found. Modify the Population WHERE before running:\n"
                f"- Population N (ADSL): {count:,} record(s) with missing treatment"
            )

    def _numerator(
        self,
        source: DatasetHandle,
        config: RuleBasedConfig,
        row: RuleBasedRow,
        treatment: VariableMetadata,
        subject: VariableMetadata,
        execution_snapshot: RuleBasedExecutionSnapshot | None = None,
    ) -> dict[str, int]:
        rendered = render_scope(
            build_numerator_scope(source.metadata, config, row, None)
        )
        compiled = (
            apply_execution_snapshot(
                source.metadata,
                rendered,
                execution_snapshot,
            )
            if execution_snapshot is not None
            else rendered
        )
        sql, params = compiled.sql, compiled.parameters
        where = f" WHERE {sql}" if sql else ""
        treatment_expression = effective_expression(treatment.name, execution_snapshot)
        subject_expression = effective_expression(subject.name, execution_snapshot)
        subject_not_missing = _not_missing_expression_sql(
            subject_expression, subject.kind
        )
        query = (
            f"SELECT {treatment_expression}, "
            f"count(DISTINCT {subject_expression}) "
            f"FROM dataset{where} "
            f"AND {subject_not_missing} "
            f"GROUP BY {treatment_expression}"
            if where
            else f"SELECT {treatment_expression}, "
            f"count(DISTINCT {subject_expression}) FROM dataset "
            f"WHERE {subject_not_missing} "
            f"GROUP BY {treatment_expression}"
        )
        with closing(self._connection(source)) as connection:
            if execution_snapshot is not None:
                execution_snapshot.validate_source(source)
                execution_snapshot.attach(connection)
            counts = {
                _json(_canonical(value)): int(count)
                for value, count in connection.execute(query, params)
            }
            total_where = f" WHERE {sql}" if sql else ""
            total = connection.execute(
                f"SELECT count(DISTINCT {subject_expression}) "
                f"FROM dataset{total_where}"
                f"{' AND ' if total_where else ' WHERE '}"
                f"{subject_not_missing}",
                params,
            ).fetchone()[0]
            counts[TOTAL_KEY] = int(total)
            return counts

    def _denominator(
        self,
        source: DatasetHandle,
        population: DatasetHandle | None,
        config: RuleBasedConfig,
        treatment: VariableMetadata,
        subject: VariableMetadata,
        notify: ProgressCallback,
        source_execution_snapshot: RuleBasedExecutionSnapshot | None = None,
        population_execution_snapshot: RuleBasedExecutionSnapshot | None = None,
    ) -> dict[str, int]:
        if config.denominator.type == "population":
            assert population is not None
            population_treatment_name = (
                config.denominator.population_treatment_variable
                or config.treatment_variable
            )
            denominator_treatment = self._fields(population.metadata)[
                population_treatment_name.casefold()
            ]
            handle = population
            rendered = render_scope(
                build_denominator_scope(
                    population.metadata, config, None, population=True
                )
            )
            where_sql = rendered.sql
            params = rendered.parameters
            subject = self._fields(population.metadata)[
                config.subject_id_variable.casefold()
            ]
            treatment = denominator_treatment
            execution_snapshot = population_execution_snapshot
        else:
            handle = source
            rendered = render_scope(
                build_denominator_scope(source.metadata, config, None)
            )
            where_sql = rendered.sql
            params = rendered.parameters
            execution_snapshot = source_execution_snapshot
        notify("Calculating denominator…")
        compiled = (
            apply_execution_snapshot(
                handle.metadata,
                CompiledFilter(where_sql, params),
                execution_snapshot,
            )
            if execution_snapshot is not None
            else CompiledFilter(where_sql, params)
        )
        where_sql, params = compiled.sql, compiled.parameters
        where = f" WHERE {where_sql}" if where_sql else ""
        treatment_expression = effective_expression(treatment.name, execution_snapshot)
        subject_expression = effective_expression(subject.name, execution_snapshot)
        subject_not_missing = _not_missing_expression_sql(
            subject_expression, subject.kind
        )
        query = (
            f"SELECT {treatment_expression}, "
            f"count(DISTINCT {subject_expression}) FROM dataset{where}"
            f"{' AND ' if where else ' WHERE '}"
            f"{subject_not_missing} "
            f"GROUP BY {treatment_expression}"
        )
        with closing(self._connection(handle)) as connection:
            if execution_snapshot is not None:
                execution_snapshot.validate_source(handle)
                execution_snapshot.attach(connection)
            counts = {
                _json(_canonical(value)): int(count)
                for value, count in connection.execute(query, params)
            }
            total_where = f" WHERE {where_sql}" if where_sql else ""
            total = connection.execute(
                f"SELECT count(DISTINCT {subject_expression}) "
                f"FROM dataset{total_where}"
                f"{' AND ' if total_where else ' WHERE '}"
                f"{subject_not_missing}",
                params,
            ).fetchone()[0]
            counts[TOTAL_KEY] = int(total)
            return counts
