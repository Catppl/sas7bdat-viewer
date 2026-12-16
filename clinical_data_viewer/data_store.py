from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from pathlib import Path

from .domain import (
    ComparedRow,
    DatasetMetadata,
    DistinctValuesResult,
    FindResult,
    PageResult,
    RowComparisonResult,
    SortSpec,
)
from .filter_engine import CompiledFilter, quote_identifier
from .prx_compat import (
    RegexQueryContext,
    regex_error_boundary,
    register_sqlite_prxmatch,
)
from .sqlite_access import connect_read_only


def _validated_columns(
    columns: list[str] | tuple[str, ...], metadata: DatasetMetadata
) -> list[str]:
    allowed = {variable.name for variable in metadata.variables}
    requested = list(columns)
    if not requested or any(column not in allowed for column in requested):
        raise ValueError("At least one valid visible variable is required.")
    return requested


def _display_expression_sql(
    column: str,
    display_encodings: dict[str, str],
    table_reference: str = "dataset",
) -> str:
    quoted = quote_identifier(column)
    if not display_encodings or column not in display_encodings:
        return f"{table_reference}.{quoted}" if table_reference else quoted
    variable_literal = "'" + column.replace("'", "''") + "'"
    row_reference = (
        f"{table_reference}._source_row" if table_reference else "_source_row"
    )
    value_reference = f"{table_reference}.{quoted}" if table_reference else quoted
    return (
        "COALESCE((SELECT value FROM display_encoding_overrides "
        f"AS override WHERE override._source_row = {row_reference} "
        f"AND override.variable = {variable_literal}), {value_reference})"
    )


def order_clause(
    sort: SortSpec | None,
    metadata: DatasetMetadata,
    display_encodings: dict[str, str] | None = None,
) -> str:
    return f" ORDER BY {order_expression(sort, metadata, display_encodings)}"


def order_expression(
    sort: SortSpec | None,
    metadata: DatasetMetadata,
    display_encodings: dict[str, str] | None = None,
) -> str:
    display_encodings = display_encodings or {}
    if metadata.pair_id_column and metadata.side_order_column:
        pair = quote_identifier(metadata.pair_id_column)
        side = quote_identifier(metadata.side_order_column)
        if sort is None:
            return f"{pair} ASC, {side} ASC"
        allowed = {variable.name for variable in metadata.variables}
        if sort.variable not in allowed:
            raise ValueError(f"Unknown sort variable: {sort.variable}")
        column = _display_expression_sql(sort.variable, display_encodings, "paired")
        direction = "ASC" if sort.ascending else "DESC"
        # Sort pairs by their Main value while preserving Main -> QC adjacency.
        pair_value = (
            f"(SELECT {column} FROM dataset AS paired "
            f"WHERE paired.{pair} = dataset.{pair} "
            f"ORDER BY paired.{side} ASC LIMIT 1)"
        )
        return f"{pair_value} {direction}, {pair} ASC, {side} ASC"
    if sort is None:
        return "_source_row ASC"
    allowed = {variable.name for variable in metadata.variables}
    if sort.variable not in allowed:
        raise ValueError(f"Unknown sort variable: {sort.variable}")
    direction = "ASC" if sort.ascending else "DESC"
    column = _display_expression_sql(sort.variable, display_encodings)
    return f"{column} {direction}, _source_row ASC"


class DataStore:
    @staticmethod
    def _regex_context(
        compiled_filter: CompiledFilter,
        context: RegexQueryContext | None,
    ) -> RegexQueryContext | None:
        """Give each regex-bearing DataStore operation its own deadline."""

        if context is not None:
            return context
        if "sas_prxmatch(" not in compiled_filter.sql.casefold():
            return None
        return RegexQueryContext.with_timeout()

    @staticmethod
    def _display_expression(
        column: str,
        display_encodings: dict[str, str],
        table_reference: str = "dataset",
    ) -> tuple[str, tuple[str, ...]]:
        return _display_expression_sql(column, display_encodings, table_reference), ()

    @classmethod
    def _filter_with_display_encodings(
        cls,
        metadata: DatasetMetadata,
        compiled_filter: CompiledFilter,
        display_encodings: dict[str, str],
    ) -> CompiledFilter:
        sql = compiled_filter.sql
        overlay_parameters: list[str] = []
        for variable in metadata.variables:
            if variable.name not in display_encodings:
                continue
            quoted = quote_identifier(variable.name)
            if quoted not in sql:
                continue
            expression, parameters = cls._display_expression(
                variable.name, display_encodings
            )
            occurrences = sql.count(quoted)
            sql = sql.replace(quoted, expression)
            overlay_parameters.extend(parameters * occurrences)
        return CompiledFilter(
            sql, tuple(overlay_parameters) + compiled_filter.parameters
        )

    @staticmethod
    def _where_clause(
        metadata: DatasetMetadata, compiled_filter: CompiledFilter
    ) -> str:
        if not compiled_filter.sql:
            return ""
        if metadata.pair_id_column:
            pair = quote_identifier(metadata.pair_id_column)
            return (
                f" WHERE {pair} IN (SELECT DISTINCT {pair} FROM dataset "
                f"WHERE {compiled_filter.sql})"
            )
        return f" WHERE {compiled_filter.sql}"

    def query_page(
        self,
        database_path: Path,
        metadata: DatasetMetadata,
        columns: list[str] | tuple[str, ...],
        compiled_filter: CompiledFilter,
        sort: SortSpec | None,
        offset: int,
        limit: int,
        known_count: int | None = None,
        display_encodings: dict[str, str] | None = None,
        regex_context: RegexQueryContext | None = None,
    ) -> PageResult:
        selected = _validated_columns(columns, metadata)
        display_encodings = display_encodings or {}
        effective_filter = self._filter_with_display_encodings(
            metadata, compiled_filter, display_encodings
        )
        regex_context = self._regex_context(effective_filter, regex_context)
        where = self._where_clause(metadata, effective_filter)
        with (
            closing(connect_read_only(database_path)) as connection,
            regex_error_boundary(regex_context),
        ):
            if regex_context is not None:
                register_sqlite_prxmatch(connection, context=regex_context)
            connection.execute("PRAGMA case_sensitive_like=ON")
            filtered_count = known_count
            if filtered_count is None:
                filtered_count = int(
                    connection.execute(
                        f"SELECT count(*) FROM dataset{where}",
                        effective_filter.parameters,
                    ).fetchone()[0]
                )
            display_parameters: list[str] = []
            selected_expressions: list[str] = []
            for column in selected:
                expression, parameters = self._display_expression(
                    column, display_encodings
                )
                selected_expressions.append(
                    f"{expression} AS {quote_identifier(column)}"
                    if column in display_encodings
                    else expression
                )
                display_parameters.extend(parameters)
            select = "_source_row, " + ", ".join(selected_expressions)
            include_highlights = bool(metadata.diff_columns_column)
            if include_highlights:
                select += ", " + quote_identifier(metadata.diff_columns_column or "")
            include_row_warnings = bool(metadata.row_warning_column)
            if include_row_warnings:
                select += ", " + quote_identifier(metadata.row_warning_column or "")
            include_decimal_bases = bool(metadata.decimal_base_column)
            if include_decimal_bases:
                select += ", " + quote_identifier(metadata.decimal_base_column or "")
            sql = (
                f"SELECT {select} FROM dataset"
                f"{where}{order_clause(sort, metadata, display_encodings)} LIMIT ? OFFSET ?"
            )
            raw_rows = connection.execute(
                sql,
                (
                    *display_parameters,
                    *effective_filter.parameters,
                    int(limit),
                    int(offset),
                ),
            ).fetchall()
        highlights: tuple[frozenset[str], ...] = ()
        source_rows = tuple(int(row[0]) for row in raw_rows)
        data_rows = tuple(tuple(row[1:]) for row in raw_rows)
        hidden_count = (
            int(include_highlights)
            + int(include_row_warnings)
            + int(include_decimal_bases)
        )
        if hidden_count:
            rows = tuple(tuple(row[:-hidden_count]) for row in data_rows)
        else:
            rows = data_rows
        if include_highlights:
            highlight_index = -(
                1 + int(include_row_warnings) + int(include_decimal_bases)
            )
            highlights = tuple(
                frozenset(json.loads(row[highlight_index] or "[]")) for row in raw_rows
            )
        row_warnings = (
            tuple(bool(row[-(1 + int(include_decimal_bases))]) for row in raw_rows)
            if include_row_warnings
            else ()
        )
        row_decimal_bases = (
            tuple(int(row[-1] or 0) for row in raw_rows)
            if include_decimal_bases
            else ()
        )
        return PageResult(
            rows,
            filtered_count,
            highlights,
            row_warnings,
            row_decimal_bases,
            source_rows,
        )

    def source_row_view_index(
        self,
        database_path: Path,
        metadata: DatasetMetadata,
        compiled_filter: CompiledFilter,
        sort: SortSpec | None,
        source_row: int,
        display_encodings: dict[str, str] | None = None,
        regex_context: RegexQueryContext | None = None,
    ) -> int | None:
        display_encodings = display_encodings or {}
        effective_filter = self._filter_with_display_encodings(
            metadata, compiled_filter, display_encodings
        )
        regex_context = self._regex_context(effective_filter, regex_context)
        where = self._where_clause(metadata, effective_filter)
        sql = (
            "WITH current_view AS ("
            f"SELECT _source_row, ROW_NUMBER() OVER (ORDER BY "
            f"{order_expression(sort, metadata, display_encodings)}) - 1 AS _view_row "
            f"FROM dataset{where}) "
            "SELECT _view_row FROM current_view WHERE _source_row = ?"
        )
        with (
            closing(connect_read_only(database_path)) as connection,
            regex_error_boundary(regex_context),
        ):
            if regex_context is not None:
                register_sqlite_prxmatch(connection, context=regex_context)
            row = connection.execute(
                sql, (*effective_filter.parameters, int(source_row))
            ).fetchone()
        return None if row is None else int(row[0])

    def compare_navigation_target(
        self,
        database_path: Path,
        metadata: DatasetMetadata,
        compiled_filter: CompiledFilter,
        sort: SortSpec | None,
        view_row: int,
        display_encodings: dict[str, str] | None = None,
        regex_context: RegexQueryContext | None = None,
    ) -> tuple[str, int] | None:
        side = metadata.compare_side_column
        source_obs = metadata.source_obs_column
        if side is None or source_obs is None:
            return None
        display_encodings = display_encodings or {}
        effective_filter = self._filter_with_display_encodings(
            metadata, compiled_filter, display_encodings
        )
        regex_context = self._regex_context(effective_filter, regex_context)
        where = self._where_clause(metadata, effective_filter)
        side_expression = self._display_expression(side, display_encodings)[0]
        source_obs_expression = self._display_expression(source_obs, display_encodings)[
            0
        ]
        sql = (
            "WITH current_view AS ("
            f"SELECT ROW_NUMBER() OVER (ORDER BY "
            f"{order_expression(sort, metadata, display_encodings)}) - 1 "
            f"AS _view_row, {side_expression}, {source_obs_expression} "
            f"FROM dataset{where}) "
            "SELECT * FROM current_view WHERE _view_row = ?"
        )
        with (
            closing(connect_read_only(database_path)) as connection,
            regex_error_boundary(regex_context),
        ):
            if regex_context is not None:
                register_sqlite_prxmatch(connection, context=regex_context)
            row = connection.execute(
                sql, (*effective_filter.parameters, int(view_row))
            ).fetchone()
        if row is None or row[2] is None:
            return None
        return str(row[1]), int(row[2])

    def view_row_values(
        self,
        database_path: Path,
        metadata: DatasetMetadata,
        compiled_filter: CompiledFilter,
        sort: SortSpec | None,
        view_row: int,
        columns: list[str] | tuple[str, ...],
        display_encodings: dict[str, str] | None = None,
        regex_context: RegexQueryContext | None = None,
    ) -> tuple[object, ...] | None:
        selected = _validated_columns(columns, metadata)
        display_encodings = display_encodings or {}
        effective_filter = self._filter_with_display_encodings(
            metadata, compiled_filter, display_encodings
        )
        regex_context = self._regex_context(effective_filter, regex_context)
        where = self._where_clause(metadata, effective_filter)
        select = ", ".join(
            self._display_expression(column, display_encodings)[0]
            for column in selected
        )
        sql = (
            f"SELECT {select} FROM dataset{where}"
            f"{order_clause(sort, metadata, display_encodings)} "
            "LIMIT 1 OFFSET ?"
        )
        with (
            closing(connect_read_only(database_path)) as connection,
            regex_error_boundary(regex_context),
        ):
            if regex_context is not None:
                register_sqlite_prxmatch(connection, context=regex_context)
            row = connection.execute(
                sql, (*effective_filter.parameters, int(view_row))
            ).fetchone()
        return None if row is None else tuple(row)

    def find_text(
        self,
        database_path: Path,
        metadata: DatasetMetadata,
        columns: list[str] | tuple[str, ...],
        compiled_filter: CompiledFilter,
        sort: SortSpec | None,
        text: str,
        start_row: int,
        *,
        forward: bool = True,
        display_encodings: dict[str, str] | None = None,
        regex_context: RegexQueryContext | None = None,
    ) -> FindResult | None:
        selected = _validated_columns(columns, metadata)
        if not text:
            return None
        display_encodings = display_encodings or {}
        effective_filter = self._filter_with_display_encodings(
            metadata, compiled_filter, display_encodings
        )
        regex_context = self._regex_context(effective_filter, regex_context)
        where = self._where_clause(metadata, effective_filter)
        select = ", ".join(
            f"{self._display_expression(column, display_encodings)[0]} AS "
            f"{quote_identifier(column)}"
            for column in selected
        )
        matches = " OR ".join(
            f"instr(lower(CAST(COALESCE({quote_identifier(column)}, '') AS TEXT)), "
            "lower(?)) > 0"
            for column in selected
        )
        comparison = ">" if forward else "<"
        direction = "ASC" if forward else "DESC"
        sql = (
            "WITH current_view AS ("
            f"SELECT ROW_NUMBER() OVER (ORDER BY "
            f"{order_expression(sort, metadata, display_encodings)}) - 1 "
            f"AS _view_row, {select} FROM dataset{where}"
            ") "
            f"SELECT * FROM current_view WHERE _view_row {comparison} ? "
            f"AND ({matches}) ORDER BY _view_row {direction} LIMIT 1"
        )

        def query(connection: sqlite3.Connection, boundary: int):
            parameters = (
                *effective_filter.parameters,
                boundary,
                *(text for _column in selected),
            )
            return connection.execute(sql, parameters).fetchone()

        with (
            closing(connect_read_only(database_path)) as connection,
            regex_error_boundary(regex_context),
        ):
            if regex_context is not None:
                register_sqlite_prxmatch(connection, context=regex_context)
            row = query(connection, start_row)
            if row is None:
                wrap_boundary = -1 if forward else metadata.row_count
                row = query(connection, wrap_boundary)
        if row is None:
            return None
        needle = text.casefold()
        matched_column = selected[0]
        for column, value in zip(selected, row[1:], strict=True):
            if needle in ("" if value is None else str(value)).casefold():
                matched_column = column
                break
        return FindResult(int(row[0]), matched_column)

    def distinct_values(
        self,
        database_path: Path,
        metadata: DatasetMetadata,
        variable_name: str,
        compiled_filter: CompiledFilter,
        *,
        limit: int = 2_000,
        display_encodings: dict[str, str] | None = None,
        regex_context: RegexQueryContext | None = None,
    ) -> DistinctValuesResult:
        display_encodings = display_encodings or {}
        effective_filter = self._filter_with_display_encodings(
            metadata, compiled_filter, display_encodings
        )
        regex_context = self._regex_context(effective_filter, regex_context)
        variable_by_name = {
            variable.name.upper(): variable for variable in metadata.variables
        }
        try:
            variable = variable_by_name[variable_name.upper()]
        except KeyError as error:
            raise ValueError(f"Unknown variable: {variable_name}") from error
        column, column_parameters = self._display_expression(
            variable.name, display_encodings
        )
        where = self._where_clause(metadata, effective_filter)
        missing_column, missing_parameters = self._display_expression(
            variable.name, display_encodings
        )
        missing = (
            f"({missing_column} IS NULL OR {missing_column} = '')"
            if variable.kind == "character"
            else f"{missing_column} IS NULL"
        )
        missing_parameter_values = missing_parameters * (
            2 if variable.kind == "character" else 1
        )
        if compiled_filter.sql and metadata.pair_id_column:
            pair = quote_identifier(metadata.pair_id_column)
            nonmissing_where = (
                f" WHERE {pair} IN (SELECT DISTINCT {pair} FROM dataset WHERE "
                f"{effective_filter.sql}) AND NOT ({missing})"
            )
        elif effective_filter.sql:
            nonmissing_where = f" WHERE ({effective_filter.sql}) AND NOT ({missing})"
        else:
            nonmissing_where = f" WHERE NOT ({missing})"
        with (
            closing(connect_read_only(database_path)) as connection,
            regex_error_boundary(regex_context),
        ):
            if regex_context is not None:
                register_sqlite_prxmatch(connection, context=regex_context)
            total_distinct = int(
                connection.execute(
                    "SELECT count(*) FROM ("
                    f"SELECT DISTINCT {column} FROM dataset{nonmissing_where})",
                    (
                        *column_parameters,
                        *effective_filter.parameters,
                        *missing_parameter_values,
                    ),
                ).fetchone()[0]
            )
            has_missing = bool(
                connection.execute(
                    f"SELECT EXISTS(SELECT 1 FROM dataset{where} "
                    f"{'AND' if where else 'WHERE'} {missing} LIMIT 1)",
                    (*effective_filter.parameters, *missing_parameter_values),
                ).fetchone()[0]
            )
            rows = connection.execute(
                f"SELECT DISTINCT {column} FROM dataset{nonmissing_where} "
                "ORDER BY 1 LIMIT ?",
                (
                    *column_parameters,
                    *effective_filter.parameters,
                    *missing_parameter_values,
                    limit,
                ),
            ).fetchall()
        return DistinctValuesResult(
            tuple(row[0] for row in rows),
            has_missing,
            total_distinct,
            total_distinct > limit,
        )

    def compare_view_rows(
        self,
        database_path: Path,
        metadata: DatasetMetadata,
        compiled_filter: CompiledFilter,
        sort: SortSpec | None,
        view_rows: list[int] | tuple[int, ...],
        display_encodings: dict[str, str] | None = None,
        regex_context: RegexQueryContext | None = None,
    ) -> RowComparisonResult:
        requested = sorted({int(row) for row in view_rows})
        if len(requested) < 2:
            raise ValueError("Select at least two rows to compare.")
        if len(requested) > 20:
            raise ValueError("Row comparison supports at most 20 rows at a time.")
        columns = [variable.name for variable in metadata.variables]
        display_encodings = display_encodings or {}
        effective_filter = self._filter_with_display_encodings(
            metadata, compiled_filter, display_encodings
        )
        regex_context = self._regex_context(effective_filter, regex_context)
        select = ", ".join(
            self._display_expression(column, display_encodings)[0] for column in columns
        )
        where = self._where_clause(metadata, effective_filter)
        placeholders = ", ".join("?" for _row in requested)
        sql = (
            "WITH current_view AS ("
            f"SELECT ROW_NUMBER() OVER (ORDER BY "
            f"{order_expression(sort, metadata, display_encodings)}) - 1 "
            f"AS _view_row, {select} FROM dataset{where}"
            ") SELECT * FROM current_view WHERE _view_row IN ("
            f"{placeholders}) ORDER BY _view_row"
        )
        with (
            closing(connect_read_only(database_path)) as connection,
            regex_error_boundary(regex_context),
        ):
            if regex_context is not None:
                register_sqlite_prxmatch(connection, context=regex_context)
            rows = connection.execute(
                sql, (*effective_filter.parameters, *requested)
            ).fetchall()
        compared = tuple(ComparedRow(int(row[0]), tuple(row[1:])) for row in rows)
        differing: list[str] = []
        if compared:
            metadata_by_name = {
                variable.name: variable for variable in metadata.variables
            }
            for index, variable_name in enumerate(columns):
                variable = metadata_by_name[variable_name]
                values = [
                    None
                    if row.values[index] is None
                    or (variable.kind == "character" and row.values[index] == "")
                    else row.values[index]
                    for row in compared
                ]
                first = values[0]
                if any(value != first for value in values[1:]):
                    differing.append(variable_name)
        return RowComparisonResult(compared, tuple(differing))
