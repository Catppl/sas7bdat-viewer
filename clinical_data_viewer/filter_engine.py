from __future__ import annotations

import math
from dataclasses import dataclass

from .domain import VariableMetadata
from .prx_compat import PrxPattern, sas_prx_literal
from .sas_value_formatter import SasTemporalLiteral, sas_temporal_literal_value
from .sas_where_functions import (
    SasWhereFunctionSpec,
    get_function_spec,
    validate_modifiers,
)
from .where_parser import (
    BetweenPredicate,
    BooleanExpression,
    Comparison,
    ContainsPredicate,
    Expression,
    FunctionOperand,
    InPredicate,
    LikePredicate,
    LiteralOperand,
    MissingPredicate,
    OmittedArgumentOperand,
    UnaryNot,
    VariableOperand,
    parse_where,
)


class WhereValidationError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class CompiledFilter:
    sql: str
    parameters: tuple[object, ...]


def quote_identifier(value: str) -> str:
    return '"' + value.replace('"', '""') + '"'


class FilterEngine:
    _FIXED_WIDTH_FUNCTIONS = frozenset(
        {"COMPRESS", "COUNTW", "SCAN", "STRIP", "SUBSTR"}
    )

    def __init__(
        self, variables: tuple[VariableMetadata, ...] | list[VariableMetadata]
    ) -> None:
        self._variables = {variable.name.upper(): variable for variable in variables}

    def compile(self, where_text: str) -> CompiledFilter:
        if not where_text.strip():
            return CompiledFilter("", ())
        return self.compile_expression(parse_where(where_text))

    def compile_expression(self, expression: Expression) -> CompiledFilter:
        """Compile an already parsed expression without reparsing its text."""

        sql, parameters = self._compile(expression)
        return CompiledFilter(sql, tuple(parameters))

    def _variable(self, name: str) -> VariableMetadata:
        try:
            return self._variables[name.upper()]
        except KeyError as error:
            raise WhereValidationError(f"Unknown variable: {name}") from error

    def _value(
        self,
        variable: VariableMetadata | None,
        kind: str,
        value: object,
    ) -> object:
        if isinstance(value, SasTemporalLiteral):
            if variable is None:
                raise WhereValidationError(
                    "SAS date, datetime, and time literals must be compared "
                    "with a numeric variable that has a matching SAS format."
                )
            try:
                return sas_temporal_literal_value(value, variable)
            except ValueError as error:
                raise WhereValidationError(str(error)) from error
        if kind == "numeric":
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise WhereValidationError(
                    f"{variable.name if variable else 'This expression'} is numeric; "
                    "use a numeric value without quotes."
                )
            if not math.isfinite(float(value)):
                raise WhereValidationError(
                    f"{variable.name if variable else 'This expression'} requires a "
                    "finite numeric value."
                )
            return value
        if not isinstance(value, str):
            raise WhereValidationError(
                f"{variable.name if variable else 'This expression'} is character; "
                "put the value in quotes."
            )
        return value

    def _operand(
        self,
        left: VariableMetadata | None,
        kind: str,
        operand: LiteralOperand | VariableOperand | FunctionOperand,
    ) -> tuple[str, list[object], VariableMetadata | None]:
        if isinstance(operand, LiteralOperand):
            return "?", [self._value(left, kind, operand.value)], None
        right_sql, right_parameters, right, right_kind = self._expression(operand)
        if kind != right_kind:
            raise WhereValidationError(
                f"Cannot compare {left.name if left else 'this expression'} ({kind}) "
                f"with {right.name if right else 'this expression'} ({right_kind})."
            )
        return right_sql, right_parameters, right

    def _expression(
        self, expression: VariableOperand | FunctionOperand
    ) -> tuple[str, list[object], VariableMetadata | None, str]:
        if isinstance(expression, VariableOperand):
            variable = self._variable(expression.name)
            return quote_identifier(variable.name), [], variable, variable.kind
        name = expression.name.upper()
        arguments = expression.arguments
        try:
            spec = get_function_spec(name)
        except ValueError as error:
            raise WhereValidationError(str(error)) from error
        if not spec.min_args <= len(arguments) <= spec.max_args:
            if spec.min_args == spec.max_args:
                count_name = {
                    1: "one",
                    2: "two",
                    3: "three",
                    4: "four",
                }.get(spec.min_args, str(spec.min_args))
                suffix = "argument" if spec.min_args == 1 else "arguments"
                message = f"{name}() requires exactly {count_name} {suffix}."
            else:
                message = (
                    f"{name}() requires between {spec.min_args} and "
                    f"{spec.max_args} arguments."
                )
            raise WhereValidationError(message)

        if spec.strategy == "prxmatch":
            return self._compile_prxmatch(expression, spec)

        compiled: list[
            tuple[str, list[object], VariableMetadata | None, str | None]
        ] = []
        for index, argument in enumerate(arguments):
            expected_kind = (
                spec.argument_kinds[index] if index < len(spec.argument_kinds) else None
            )
            if isinstance(argument, OmittedArgumentOperand):
                if index not in spec.omitted_positions:
                    raise WhereValidationError(
                        f"{name}() does not allow an omitted argument at position "
                        f"{index + 1}."
                    )
                compiled.append(("NULL", [], None, None))
                continue
            if index in spec.literal_positions and not isinstance(
                argument, LiteralOperand
            ):
                raise WhereValidationError(
                    f"{name}() argument {index + 1} must be a literal."
                )
            if isinstance(argument, LiteralOperand):
                constraint = dict(spec.integer_constraints).get(index)
                if constraint is not None:
                    value = argument.value
                    valid_integer = (
                        isinstance(value, (int, float))
                        and not isinstance(value, bool)
                        and int(value) == value
                    )
                    valid_range = valid_integer and (
                        value > 0 if constraint == "positive" else value != 0
                    )
                    if not valid_integer or not valid_range:
                        requirement = (
                            "a positive integer"
                            if constraint == "positive"
                            else "a nonzero integer"
                        )
                        raise WhereValidationError(
                            f"{name}() argument {index + 1} must be {requirement}."
                        )
            if expected_kind is None:
                compiled.append((*self._expression(argument),))
                continue
            sql, parameters, metadata = self._operand(None, expected_kind, argument)
            if (
                index == 0
                and name in self._FIXED_WIDTH_FUNCTIONS
                and metadata is not None
                and metadata.kind == "character"
                and metadata.length is not None
            ):
                sql = f"sas_fixed_character({sql}, {int(metadata.length)})"
            compiled.append((sql, parameters, metadata, expected_kind))

            if index == spec.modifier_position and isinstance(argument, LiteralOperand):
                if not isinstance(argument.value, str):
                    raise WhereValidationError(
                        f"{name}() modifiers must be a quoted string."
                    )
                try:
                    validate_modifiers(name, argument.value, spec.supported_modifiers)
                except ValueError as error:
                    raise WhereValidationError(str(error)) from error

        sql_arguments = [item[0] for item in compiled]
        parameters = [parameter for item in compiled for parameter in item[1]]
        if spec.strategy == "upper":
            return (
                f"upper(COALESCE({sql_arguments[0]}, ''))",
                parameters,
                None,
                spec.return_kind,
            )
        if spec.strategy == "lower":
            return (
                f"lower(COALESCE({sql_arguments[0]}, ''))",
                parameters,
                None,
                spec.return_kind,
            )
        if spec.strategy == "instr":
            return (
                (
                    f"instr(COALESCE({sql_arguments[0]}, ''), "
                    f"COALESCE({sql_arguments[1]}, ''))"
                ),
                parameters,
                None,
                spec.return_kind,
            )
        if spec.sqlite_arity is None:
            raise WhereValidationError(
                f"No execution strategy is registered for {name}()."
            )
        while len(sql_arguments) < spec.sqlite_arity:
            sql_arguments.append("NULL")
        return (
            f"sas_{name.casefold()}({', '.join(sql_arguments)})",
            parameters,
            None,
            spec.return_kind,
        )

    def _compile_prxmatch(
        self,
        expression: FunctionOperand,
        spec: SasWhereFunctionSpec,
    ) -> tuple[str, list[object], VariableMetadata | None, str]:
        pattern_operand, source_operand = expression.arguments
        if not isinstance(pattern_operand, LiteralOperand) or not isinstance(
            pattern_operand.value, PrxPattern
        ):
            raise WhereValidationError(
                "PRXMATCH requires a literal slash-delimited pattern."
            )
        if not isinstance(source_operand, VariableOperand):
            raise WhereValidationError("PRXMATCH source must be a character variable.")
        source_sql, source_parameters, source_metadata, source_kind = self._expression(
            source_operand
        )
        if source_kind != "character":
            raise WhereValidationError(
                "PRXMATCH can only be used with a character variable."
            )
        return (
            f"sas_prxmatch(?, {source_sql})",
            [sas_prx_literal(pattern_operand.value), *source_parameters],
            source_metadata,
            "numeric",
        )

    def _compile(self, expression: Expression) -> tuple[str, list[object]]:
        if isinstance(expression, BooleanExpression):
            left_sql, left_parameters = self._compile(expression.left)
            right_sql, right_parameters = self._compile(expression.right)
            return f"({left_sql} {expression.operator} {right_sql})", [
                *left_parameters,
                *right_parameters,
            ]
        if isinstance(expression, UnaryNot):
            sql, parameters = self._compile(expression.expression)
            return f"(NOT ({sql}))", parameters
        if isinstance(expression, MissingPredicate):
            variable = self._variable(expression.variable)
            column = quote_identifier(variable.name)
            if variable.kind == "character":
                return f"({column} IS NULL OR {column} = '')", []
            return f"({column} IS NULL)", []
        if isinstance(expression, Comparison):
            if (
                isinstance(expression.left, FunctionOperand)
                and expression.left.name.upper() == "PRXMATCH"
                and not (
                    expression.operator in {"=", "!=", ">"}
                    and isinstance(expression.operand, LiteralOperand)
                    and expression.operand.value == 0
                )
            ):
                raise WhereValidationError(
                    "PRXMATCH position comparisons are limited to zero/nonzero "
                    "tests until the V1 non-ASCII position policy is verified."
                )
            column, left_parameters, variable, kind = self._expression(expression.left)
            operand_sql, parameters, _right = self._operand(
                variable, kind, expression.operand
            )
            if not expression.prefix:
                return f"{column} {expression.operator} {operand_sql}", [
                    *left_parameters,
                    *parameters,
                ]
            if kind != "character":
                raise WhereValidationError(
                    "The ':' prefix modifier requires a character variable or expression."
                )
            if isinstance(expression.operand, LiteralOperand):
                value = parameters[0]
                if value == "":
                    raise WhereValidationError(
                        "A prefix comparison cannot use an empty string."
                    )
                return (
                    (
                        f"substr(COALESCE({column}, ''), 1, length(?)) "
                        f"{expression.operator} ?"
                    ),
                    [*left_parameters, value, value],
                )
            right, right_parameters, _right_metadata, _right_kind = self._expression(
                expression.operand
            )
            shared_length = (
                f"min(length(COALESCE({column}, '')), length(COALESCE({right}, '')))"
            )
            return (
                (
                    f"substr(COALESCE({column}, ''), 1, {shared_length}) "
                    f"{expression.operator} "
                    f"substr(COALESCE({right}, ''), 1, {shared_length})"
                ),
                [*left_parameters, *right_parameters],
            )
        if isinstance(expression, ContainsPredicate):
            column, left_parameters, variable, kind = self._expression(expression.left)
            if kind != "character":
                raise WhereValidationError(
                    "CONTAINS can only be used with a character variable or expression."
                )
            operand_sql, parameters, _right = self._operand(
                variable, kind, expression.operand
            )
            sql = f"instr(COALESCE({column}, ''), COALESCE({operand_sql}, '')) > 0"
            return (
                f"NOT ({sql})" if expression.negated else sql,
                [*left_parameters, *parameters],
            )
        if isinstance(expression, BetweenPredicate):
            column, left_parameters, variable, kind = self._expression(expression.left)
            lower_sql, lower_parameters, _lower = self._operand(
                variable, kind, expression.lower
            )
            upper_sql, upper_parameters, _upper = self._operand(
                variable, kind, expression.upper
            )
            operator = "NOT BETWEEN" if expression.negated else "BETWEEN"
            return (
                f"{column} {operator} {lower_sql} AND {upper_sql}",
                [*left_parameters, *lower_parameters, *upper_parameters],
            )
        if isinstance(expression, LikePredicate):
            column, left_parameters, variable, kind = self._expression(expression.left)
            if kind != "character":
                raise WhereValidationError(
                    "LIKE can only be used with a character variable or expression."
                )
            pattern = self._value(variable, kind, expression.pattern.value)
            operator = "NOT LIKE" if expression.negated else "LIKE"
            sql = f"{column} {operator} ?"
            parameters = [*left_parameters, pattern]
            if expression.escape is not None:
                sql += " ESCAPE ?"
                parameters.append(expression.escape)
            return sql, parameters
        if isinstance(expression, InPredicate):
            column, left_parameters, variable, kind = self._expression(expression.left)
            values = [
                self._value(variable, kind, operand.value)
                for operand in expression.values
            ]
            placeholders = ", ".join("?" for _ in values)
            operator = "NOT IN" if expression.negated else "IN"
            return (
                f"{column} {operator} ({placeholders})",
                [*left_parameters, *values],
            )
        raise TypeError(f"Unsupported WHERE expression: {type(expression).__name__}")
