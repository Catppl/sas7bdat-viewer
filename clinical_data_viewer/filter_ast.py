from __future__ import annotations

from .column_filters import ColumnFilterSpec
from .domain import VariableMetadata
from .prx_compat import PrxPattern
from .sas_value_formatter import SasTemporalLiteral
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
    Operand,
    UnaryNot,
    VariableOperand,
    parse_where,
)


class FilterAstSerializer:
    """Serialize the Python WHERE parser tree into language-neutral JSON data."""

    def __init__(self, variables: tuple[VariableMetadata, ...]) -> None:
        self._metadata = variables
        self.variables = {
            variable.name.casefold(): variable.name for variable in variables
        }

    def serialize_text(self, text: str) -> dict[str, object] | None:
        if not text.strip():
            return None
        return self.serialize(parse_where(text))

    def serialize_column_filters(
        self,
        manual_expression: Expression | None,
        column_filters: dict[str, ColumnFilterSpec],
    ) -> dict[str, object] | None:
        expression = manual_expression
        metadata = {variable.name.casefold(): variable for variable in self._metadata}
        for name, spec in column_filters.items():
            variable = metadata.get(name.casefold())
            if variable is None:
                continue
            item = _column_filter_expression(spec, variable)
            expression = (
                item
                if expression is None
                else BooleanExpression(expression, "AND", item)
            )
        return None if expression is None else self.serialize(expression)

    def _variable(self, name: str) -> str:
        return self.variables.get(name.casefold(), name)

    def _operand(self, operand: Operand) -> dict[str, object]:
        if isinstance(operand, VariableOperand):
            return {
                "type": "variable",
                "name": self._variable(operand.name),
            }
        if isinstance(operand, FunctionOperand):
            return {
                "type": "function",
                "name": operand.name.casefold(),
                "arguments": [
                    self._operand(argument) for argument in operand.arguments
                ],
            }
        if isinstance(operand, OmittedArgumentOperand):
            return {"type": "omitted_argument"}
        value = operand.value
        if isinstance(value, SasTemporalLiteral):
            return {
                "type": "literal",
                "value_type": f"sas_{value.kind}",
                "value": value.text,
            }
        if isinstance(value, PrxPattern):
            return {
                "type": "literal",
                "value_type": "sas_prx_pattern",
                "value": {
                    "body": value.body,
                    "modifiers": list(value.modifiers),
                    "delimiter": value.delimiter,
                    "profile_version": value.profile_version,
                },
            }
        return {
            "type": "literal",
            "value_type": "character" if isinstance(value, str) else "numeric",
            "value": value,
        }

    def serialize(self, expression: Expression) -> dict[str, object]:
        if isinstance(expression, BooleanExpression):
            return {
                "type": "boolean",
                "operator": expression.operator.casefold(),
                "left": self.serialize(expression.left),
                "right": self.serialize(expression.right),
            }
        if isinstance(expression, UnaryNot):
            return {
                "type": "not",
                "expression": self.serialize(expression.expression),
            }
        if isinstance(expression, MissingPredicate):
            return {
                "type": "missing",
                "variable": self._variable(expression.variable),
            }
        if isinstance(expression, Comparison):
            output: dict[str, object] = {
                "type": "comparison",
                "operator": expression.operator,
                "operand": self._operand(expression.operand),
                "prefix": expression.prefix,
            }
            self._write_left(output, expression.left)
            return output
        if isinstance(expression, ContainsPredicate):
            output = {
                "type": "contains",
                "operand": self._operand(expression.operand),
                "negated": expression.negated,
            }
            self._write_left(output, expression.left)
            return output
        if isinstance(expression, BetweenPredicate):
            output = {
                "type": "between",
                "lower": self._operand(expression.lower),
                "upper": self._operand(expression.upper),
                "negated": expression.negated,
            }
            self._write_left(output, expression.left)
            return output
        if isinstance(expression, LikePredicate):
            output = {
                "type": "like",
                "pattern": self._operand(expression.pattern),
                "escape": expression.escape,
                "negated": expression.negated,
            }
            self._write_left(output, expression.left)
            return output
        if isinstance(expression, InPredicate):
            output = {
                "type": "in",
                "values": [self._operand(value) for value in expression.values],
                "negated": expression.negated,
            }
            self._write_left(output, expression.left)
            return output
        raise TypeError(
            f"Unsupported WHERE expression for JSON: {type(expression).__name__}"
        )

    def _write_left(
        self, output: dict[str, object], left: VariableOperand | FunctionOperand
    ) -> None:
        """Keep v1 variable predicates stable; functions use an explicit node."""
        if isinstance(left, VariableOperand):
            output["variable"] = self._variable(left.name)
        else:
            output["left"] = self._operand(left)


def serialize_filter_ast(
    text: str, variables: tuple[VariableMetadata, ...]
) -> dict[str, object] | None:
    return FilterAstSerializer(variables).serialize_text(text)


def _column_filter_expression(
    spec: ColumnFilterSpec, variable: VariableMetadata
) -> Expression:
    left = VariableOperand(variable.name)
    if spec.mode in {"include", "exclude"}:
        values = tuple(LiteralOperand(value) for value in spec.values)
        if spec.values:
            value_expression: Expression = InPredicate(
                left, values, negated=spec.mode == "exclude"
            )
        else:
            value_expression = Comparison(left, "!=", left)
        if spec.include_missing:
            return BooleanExpression(
                value_expression, "OR", MissingPredicate(variable.name)
            )
        if spec.mode == "exclude":
            return BooleanExpression(
                value_expression, "AND", UnaryNot(MissingPredicate(variable.name))
            )
        return value_expression
    if spec.mode == "between":
        return BetweenPredicate(
            left, LiteralOperand(spec.lower), LiteralOperand(spec.upper)
        )
    if spec.mode == "condition":
        return Comparison(left, spec.operator, LiteralOperand(spec.lower))
    if spec.mode == "contains":
        return ContainsPredicate(left, LiteralOperand(spec.lower))
    raise ValueError(f"Unsupported column filter mode: {spec.mode}")
