from __future__ import annotations

import math
import sqlite3
from collections.abc import Callable
from contextlib import closing

from ..domain import DatasetHandle, DatasetMetadata
from ..filter_engine import CompiledFilter, quote_identifier
from ..temp_manager import TempManager
from .conditions import (
    And,
    ConditionNode,
    Equals,
    Missing,
    NotMissing,
    Or,
    ProcMeansDrilldownCondition,
    SourceFilter,
    VariableRef,
)
from .execution import (
    ProcMeansExecutionSnapshot,
    apply_execution_snapshot,
    attach_execution_snapshot,
    effective_expression,
)
from .models import ProcMeansConfig

ProgressCallback = Callable[[str], None]


def _missing_sql(name: str, kind: str, *, missing: bool) -> str:
    column = quote_identifier(name)
    if kind == "character":
        expression = f"({column} IS NULL OR {column} = '')"
    else:
        expression = f"{column} IS NULL"
    return expression if missing else f"NOT ({expression})"


def _where_literal(value: object, kind: str) -> str:
    if kind == "character":
        return '"' + str(value).replace('"', '""') + '"'
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError("A numeric drill-down group value must be numeric.")
    numeric = float(value)
    if not math.isfinite(numeric):
        raise ValueError("A numeric drill-down group value must be finite.")
    return format(numeric, ".15g")


def _and(terms: list[ConditionNode]) -> ConditionNode:
    if not terms:
        raise ValueError("A PROC MEANS Drill-down condition cannot be empty.")
    if len(terms) == 1:
        return terms[0]
    return And(tuple(terms))


def _render_sqlite(node: ConditionNode) -> CompiledFilter:
    if isinstance(node, SourceFilter):
        return node.compiled_filter
    if isinstance(node, Missing):
        return CompiledFilter(
            _missing_sql(node.variable.name, node.variable.kind, missing=True), ()
        )
    if isinstance(node, NotMissing):
        return CompiledFilter(
            _missing_sql(node.variable.name, node.variable.kind, missing=False), ()
        )
    if isinstance(node, Equals):
        return CompiledFilter(
            f"{quote_identifier(node.variable.name)} = ?", (node.value,)
        )
    if isinstance(node, And):
        rendered = [_render_sqlite(term) for term in node.terms]
        return CompiledFilter(
            " AND ".join(f"({item.sql})" for item in rendered),
            tuple(parameter for item in rendered for parameter in item.parameters),
        )
    if isinstance(node, Or):
        rendered = [_render_sqlite(term) for term in node.terms]
        return CompiledFilter(
            " OR ".join(f"({item.sql})" for item in rendered),
            tuple(parameter for item in rendered for parameter in item.parameters),
        )
    raise TypeError(f"Unsupported PROC MEANS condition node: {type(node).__name__}")


def _render_display(node: ConditionNode) -> str:
    if isinstance(node, SourceFilter):
        text = node.original_text.strip()
        return f"({text})" if text else ""
    if isinstance(node, Missing):
        return f"missing({node.variable.name})"
    if isinstance(node, NotMissing):
        return f"not missing({node.variable.name})"
    if isinstance(node, Equals):
        return (
            f"{node.variable.name} = {_where_literal(node.value, node.variable.kind)}"
        )
    if isinstance(node, And):
        return " and ".join(_render_display(term) for term in node.terms)
    if isinstance(node, Or):
        return " or ".join(f"({_render_display(term)})" for term in node.terms)
    raise TypeError(f"Unsupported PROC MEANS condition node: {type(node).__name__}")


def build_proc_means_drilldown_condition(
    metadata: DatasetMetadata,
    config: ProcMeansConfig,
    group_values: dict[str, object],
    analysis_variable: str,
    statistic_key: str,
) -> ProcMeansDrilldownCondition:
    """Build the single semantic row condition for one result cell."""
    by_fold = {variable.name.casefold(): variable for variable in metadata.variables}
    try:
        analysis = by_fold[analysis_variable.casefold()]
    except KeyError as error:
        raise ValueError(f"Unknown analysis variable: {analysis_variable}") from error
    terms: list[ConditionNode] = []
    if config.compiled_filter.sql:
        terms.append(SourceFilter(config.filter_text.strip(), config.compiled_filter))
    for requested in config.group_variables:
        try:
            variable = by_fold[requested.casefold()]
        except KeyError as error:
            raise ValueError(f"Unknown group variable: {requested}") from error
        value = group_values[variable.name]
        reference = VariableRef(variable.name, variable.kind)
        if value is None or (variable.kind == "character" and value == ""):
            terms.append(Missing(reference))
        else:
            _where_literal(value, variable.kind)
            terms.append(Equals(reference, value))
    analysis_ref = VariableRef(analysis.name, analysis.kind)
    terms.append(
        Missing(analysis_ref) if statistic_key == "nmiss" else NotMissing(analysis_ref)
    )
    if statistic_key == "subjects":
        subject = by_fold.get("usubjid")
        if subject is not None:
            terms.append(NotMissing(VariableRef(subject.name, subject.kind)))
    return ProcMeansDrilldownCondition(_and(terms))


def build_drilldown_where_text(
    metadata: DatasetMetadata,
    config: ProcMeansConfig,
    group_values: dict[str, object],
    analysis_variable: str,
    statistic_key: str,
) -> str:
    """Render the exact source-row selection as copyable SAS-like WHERE text."""
    return render_proc_means_drilldown_display(
        build_proc_means_drilldown_condition(
            metadata, config, group_values, analysis_variable, statistic_key
        )
    )


def build_drilldown_filter(
    metadata: DatasetMetadata,
    config: ProcMeansConfig,
    group_values: dict[str, object],
    analysis_variable: str,
    statistic_key: str,
) -> CompiledFilter:
    return render_proc_means_drilldown_sqlite(
        build_proc_means_drilldown_condition(
            metadata, config, group_values, analysis_variable, statistic_key
        )
    )


def render_proc_means_drilldown_sqlite(
    condition: ProcMeansDrilldownCondition,
) -> CompiledFilter:
    return _render_sqlite(condition.row_predicate)


def render_proc_means_drilldown_display(
    condition: ProcMeansDrilldownCondition,
) -> str:
    return _render_display(condition.row_predicate)


class ProcMeansQueryBuilder:
    def __init__(self, temp_manager: TempManager) -> None:
        self.temp_manager = temp_manager

    def run(
        self,
        source: DatasetHandle,
        compiled_filter: CompiledFilter,
        title: str,
        progress: ProgressCallback | None = None,
        execution_snapshot: ProcMeansExecutionSnapshot | None = None,
    ) -> DatasetHandle:
        notify = progress or (lambda _message: None)
        result_directory = self.temp_manager.create_dataset_directory()
        database_path = result_directory / "dataset.sqlite"
        marker = result_directory / "proc-means-query.tmp"
        variables = source.metadata.variables
        definitions = [
            f"{quote_identifier(variable.name)} "
            f"{'REAL' if variable.kind == 'numeric' else 'TEXT'}"
            for variable in variables
        ]
        columns = [variable.name for variable in variables]
        select = ", ".join(quote_identifier(column) for column in columns)
        placeholders = ", ".join("?" for _column in columns)
        quoted_columns = ", ".join(quote_identifier(column) for column in columns)
        source_uri = source.database_path.resolve().as_uri() + "?mode=ro"
        row_count = 0
        target: sqlite3.Connection | None = None
        try:
            target = sqlite3.connect(database_path)
            target.execute("PRAGMA journal_mode=WAL")
            target.execute("PRAGMA synchronous=NORMAL")
            target.execute(
                "CREATE TABLE dataset (_source_row INTEGER PRIMARY KEY, "
                + ", ".join(definitions)
                + ")"
            )
            insert = (
                f"INSERT INTO dataset (_source_row, {quoted_columns}) "
                f"VALUES (?, {placeholders})"
            )
            with closing(sqlite3.connect(source_uri, uri=True)) as connection:
                if execution_snapshot is not None:
                    execution_snapshot.validate_source(source)
                attach_execution_snapshot(connection, execution_snapshot)
                effective_filter = apply_execution_snapshot(
                    source.metadata, compiled_filter, execution_snapshot
                )
                select = ", ".join(
                    effective_expression(variable.name, execution_snapshot)
                    for variable in variables
                )
                connection.execute("PRAGMA case_sensitive_like=ON")
                cursor = connection.execute(
                    f"SELECT _source_row, {select} FROM dataset "
                    f"WHERE {effective_filter.sql} ORDER BY _source_row",
                    effective_filter.parameters,
                )
                while True:
                    rows = cursor.fetchmany(2_000)
                    if not rows:
                        break
                    target.executemany(insert, rows)
                    row_count += len(rows)
                    if row_count % 2_000 == 0:
                        target.commit()
                    notify(f"Building Query Tab… {row_count:,} source rows")
            target.execute(
                "CREATE TABLE cache_info (cached_rows INTEGER NOT NULL, "
                "total_rows INTEGER, complete INTEGER NOT NULL)"
            )
            target.execute(
                "INSERT INTO cache_info VALUES (?, ?, 1)",
                (row_count, row_count),
            )
            target.commit()
            target.close()
            target = None
            marker.touch()
            metadata = DatasetMetadata(title, row_count, variables)
            safe_dataset_name = (
                "".join(
                    character if character.isalnum() or character in {"-", "_"} else "_"
                    for character in source.metadata.name
                ).strip("_")
                or "Dataset"
            )
            return DatasetHandle(
                source.source_path.parent / f"Query-{safe_dataset_name}.query",
                marker,
                database_path,
                metadata,
                row_count,
                True,
                kind="query",
                display_source=f"PROC MEANS drill-down from {source.source_path}",
            )
        except BaseException:
            if target is not None:
                target.close()
            self.temp_manager.remove_dataset(result_directory)
            raise
