"""Validated SAS WHERE character-function metadata and SQLite runtime.

The registry in this module is deliberately small.  It describes the function
signatures used by :mod:`clinical_data_viewer.filter_engine`; the implementations
are registered on SQLite connections through one shared entry point.  The
functions are not intended to be a general SAS DATA step library.
"""

from __future__ import annotations

import sqlite3
import string
from dataclasses import dataclass
from typing import Literal

FunctionKind = Literal["character", "numeric"]
SAS_WHERE_FUNCTION_V1 = "SAS_WHERE_FUNCTION_V1"


@dataclass(frozen=True, slots=True)
class SasWhereFunctionSpec:
    """Static contract consumed by FilterEngine validation and compilation."""

    name: str
    min_args: int
    max_args: int
    argument_kinds: tuple[FunctionKind | None, ...]
    return_kind: FunctionKind
    strategy: str
    sqlite_arity: int | None = None
    omitted_positions: frozenset[int] = frozenset()
    literal_positions: frozenset[int] = frozenset()
    modifier_position: int | None = None
    supported_modifiers: frozenset[str] = frozenset()
    integer_constraints: tuple[tuple[int, str], ...] = ()
    compatibility_profile: str = SAS_WHERE_FUNCTION_V1


FUNCTION_SPECS: dict[str, SasWhereFunctionSpec] = {
    "UPCASE": SasWhereFunctionSpec(
        "UPCASE", 1, 1, ("character",), "character", "upper"
    ),
    "LOWCASE": SasWhereFunctionSpec(
        "LOWCASE", 1, 1, ("character",), "character", "lower"
    ),
    "INDEX": SasWhereFunctionSpec(
        "INDEX", 2, 2, ("character", "character"), "numeric", "instr"
    ),
    "FIND": SasWhereFunctionSpec(
        "FIND", 2, 2, ("character", "character"), "numeric", "instr"
    ),
    "PRXMATCH": SasWhereFunctionSpec(
        "PRXMATCH", 2, 2, (None, "character"), "numeric", "prxmatch"
    ),
    "STRIP": SasWhereFunctionSpec(
        "STRIP", 1, 1, ("character",), "character", "udf", sqlite_arity=1
    ),
    "SUBSTR": SasWhereFunctionSpec(
        "SUBSTR",
        2,
        3,
        ("character", "numeric", "numeric"),
        "character",
        "udf",
        sqlite_arity=3,
        omitted_positions=frozenset({2}),
        integer_constraints=((1, "positive"), (2, "positive")),
    ),
    "SCAN": SasWhereFunctionSpec(
        "SCAN",
        2,
        4,
        ("character", "numeric", "character", "character"),
        "character",
        "udf",
        sqlite_arity=4,
        omitted_positions=frozenset({2, 3}),
        literal_positions=frozenset({3}),
        modifier_position=3,
        supported_modifiers=frozenset("mqriks"),
        integer_constraints=((1, "nonzero"),),
    ),
    "COUNTW": SasWhereFunctionSpec(
        "COUNTW",
        1,
        3,
        ("character", "character", "character"),
        "numeric",
        "udf",
        sqlite_arity=3,
        omitted_positions=frozenset({1, 2}),
        literal_positions=frozenset({2}),
        modifier_position=2,
        supported_modifiers=frozenset("mqriks"),
    ),
    "COMPRESS": SasWhereFunctionSpec(
        "COMPRESS",
        1,
        3,
        ("character", "character", "character"),
        "character",
        "udf",
        sqlite_arity=3,
        omitted_positions=frozenset({1, 2}),
        literal_positions=frozenset({2}),
        modifier_position=2,
        supported_modifiers=frozenset("kdasi"),
    ),
}


def get_function_spec(name: str) -> SasWhereFunctionSpec:
    try:
        return FUNCTION_SPECS[name.upper()]
    except KeyError as error:
        supported = ", ".join(f"{item}()" for item in FUNCTION_SPECS)
        raise ValueError(
            f"Unsupported WHERE function: {name}. Supported functions are {supported}."
        ) from error


def validate_modifiers(
    function_name: str, modifiers: str, supported: frozenset[str]
) -> None:
    seen: set[str] = set()
    for modifier in modifiers.casefold():
        if modifier not in supported:
            raise ValueError(f"Unsupported {function_name} modifier: {modifier}")
        if modifier in seen:
            raise ValueError(f"Duplicate {function_name} modifier: {modifier}")
        seen.add(modifier)


def register_sas_where_functions(
    connection: sqlite3.Connection,
    *,
    context: object | None = None,
    install_progress: bool = False,
) -> None:
    """Register the complete V1 function runtime on one SQLite connection."""

    # Keep PRXMATCH registration in its established compatibility module while
    # exposing one connection-level entry point for all SAS WHERE functions.
    from .prx_compat import (
        current_regex_query_context,
        register_sqlite_prxmatch,
    )

    register_sqlite_prxmatch(
        connection,
        context=context if context is not None else current_regex_query_context(),
        install_progress=install_progress,
    )

    connection.create_function("sas_strip", 1, sas_strip)
    connection.create_function("sas_substr", 3, sas_substr)
    connection.create_function("sas_scan", 4, sas_scan)
    connection.create_function("sas_countw", 3, sas_countw)
    connection.create_function("sas_compress", 3, sas_compress)
    connection.create_function("sas_fixed_character", 2, sas_fixed_character)


def _character(value: object) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise TypeError("SAS WHERE character function requires a character value")
    return value


def sas_fixed_character(value: object, width: object) -> str:
    """Restore a SAS fixed-width character value for function evaluation."""

    if isinstance(width, bool) or not isinstance(width, (int, float)):
        raise TypeError("SAS character width must be numeric")
    if int(width) < 0 or int(width) != width:
        raise ValueError("SAS character width must be a nonnegative integer")
    return _character(value).ljust(int(width))[: int(width)]


def sas_strip(value: object) -> str:
    """Return a SAS-style character value with leading/trailing blanks removed."""

    return _character(value).strip(" ")


def sas_substr(source: object, start: object, length: object | None = None) -> str:
    """Implement the validated positive-position WHERE SUBSTR subset."""

    text = _character(source)
    if isinstance(start, bool) or not isinstance(start, (int, float)):
        raise TypeError("SUBSTR() start position must be numeric")
    if int(start) != start or start < 1:
        raise ValueError("SUBSTR() start position must be a positive integer")
    position = int(start) - 1
    if length is None:
        return text[position:]
    if isinstance(length, bool) or not isinstance(length, (int, float)):
        raise TypeError("SUBSTR() length must be numeric")
    if int(length) != length or length < 1:
        raise ValueError("SUBSTR() length must be a positive integer")
    return text[position : position + int(length)]


_DEFAULT_DELIMITERS = frozenset(" !\"#%&'()*+,-./:;<^|")
_SPACE_CHARS = frozenset(" \t\n\r\f\v")


def _scanner_delimiters(
    charlist: object | None, modifiers: str, *, default: bool
) -> tuple[set[str], bool]:
    # SAS uses the platform default delimiter list only when both the
    # charlist and modifier arguments are omitted.  An omitted charlist with
    # a modifier (for example SCAN(x, 1, , 'q')) starts with no delimiters and
    # lets the modifier add any delimiter classes it defines.
    if charlist is None and not modifiers:
        delimiters = set(_DEFAULT_DELIMITERS) if default else set()
    elif charlist is None:
        delimiters = set()
    else:
        if not isinstance(charlist, str):
            raise ValueError("SCAN/COUNTW charlist must be character text")
        delimiters = set(charlist)
    if "s" in modifiers.casefold():
        delimiters.update(_SPACE_CHARS)
    if "k" in modifiers.casefold():
        return delimiters, True
    return delimiters, False


def _word_values(
    source: object,
    charlist: object | None,
    modifiers: object | None,
    *,
    function_name: str = "SCAN",
) -> list[str]:
    text = _character(source)
    modifier_text = "" if modifiers is None else str(modifiers)
    validate_modifiers(function_name, modifier_text, frozenset("mqriks"))
    delimiters, invert = _scanner_delimiters(
        charlist, modifier_text, default=charlist is None
    )
    ignore_case = "i" in modifier_text.casefold()
    multiple = "m" in modifier_text.casefold()
    quoted = "q" in modifier_text.casefold()
    strip_result = "r" in modifier_text.casefold()
    delimiter_key = {item.casefold() if ignore_case else item for item in delimiters}

    def is_delimiter(char: str) -> bool:
        key = char.casefold() if ignore_case else char
        return (key not in delimiter_key) if invert else (key in delimiter_key)

    words: list[str] = []
    current: list[str] = []
    quote: str | None = None
    for char in text:
        if quoted and char in "'\"":
            if quote is None:
                quote = char
                current.append(char)
                continue
            if quote == char:
                quote = None
                current.append(char)
                continue
        if quote is None and is_delimiter(char):
            if multiple or current:
                word = "".join(current)
                words.append(word.strip(" ") if strip_result else word)
                current = []
            continue
        current.append(char)
    if multiple or current:
        word = "".join(current)
        words.append(word.strip(" ") if strip_result else word)
    return words


def sas_scan(
    source: object,
    n: object,
    charlist: object | None = None,
    modifiers: object | None = None,
) -> str:
    if isinstance(n, bool) or not isinstance(n, (int, float)) or int(n) != n or n == 0:
        raise ValueError("SCAN() word index must be a nonzero integer")
    words = _word_values(source, charlist, modifiers)
    index = int(n) - 1 if n > 0 else int(n)
    if not words or abs(index) > len(words):
        return ""
    return words[index]


def sas_countw(
    source: object, charlist: object | None = None, modifiers: object | None = None
) -> int:
    return len(_word_values(source, charlist, modifiers, function_name="COUNTW"))


def sas_compress(
    source: object, charlist: object | None = None, modifiers: object | None = None
) -> str:
    text = _character(source)
    modifier_text = "" if modifiers is None else str(modifiers)
    validate_modifiers("COMPRESS", modifier_text, frozenset("kdasi"))
    if not modifier_text and charlist is None:
        return text.replace(" ", "")
    selected = set("" if charlist is None else _character(charlist))
    folded = "i" in modifier_text.casefold()
    if "d" in modifier_text.casefold():
        selected.update(string.digits)
    if "a" in modifier_text.casefold():
        selected.update(string.ascii_letters)
    if "s" in modifier_text.casefold():
        selected.update(_SPACE_CHARS)
    selected_keys = {item.casefold() if folded else item for item in selected}
    keep = "k" in modifier_text.casefold()
    result: list[str] = []
    for char in text:
        key = char.casefold() if folded else char
        matched = key in selected_keys
        if matched == keep:
            result.append(char)
    return "".join(result)


__all__ = [
    "FUNCTION_SPECS",
    "SAS_WHERE_FUNCTION_V1",
    "SasWhereFunctionSpec",
    "get_function_spec",
    "register_sas_where_functions",
    "sas_compress",
    "sas_countw",
    "sas_fixed_character",
    "sas_scan",
    "sas_strip",
    "sas_substr",
    "validate_modifiers",
]
