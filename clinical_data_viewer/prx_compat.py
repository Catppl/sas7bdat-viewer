"""Small, versioned compatibility layer for SAS PRXMATCH patterns.

The public pattern language is deliberately narrower than the underlying
``regex`` package.  Keeping validation here gives the parser, SQLite UDF and
SAS renderer one source of truth.
"""

from __future__ import annotations

import re
import sqlite3
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from functools import lru_cache
from typing import Final

try:  # pragma: no cover - exercised when the optional runtime dependency is absent
    import regex as _regex
except ImportError:  # pragma: no cover
    _regex = None


class PrxCompatibilityError(ValueError):
    """Pattern syntax is outside the supported SAS PRX profile."""


class PrxMatchTimeoutError(TimeoutError):
    """A PRXMATCH operation exceeded its bounded execution time."""


class PrxMatchCancelledError(RuntimeError):
    """The owning query was cancelled while PRXMATCH was executing."""


@dataclass(frozen=True, slots=True)
class PrxPattern:
    body: str
    modifiers: tuple[str, ...] = ()
    delimiter: str = "/"
    profile_version: str = "V1"


SUPPORTED_MODIFIERS: Final[tuple[str, ...]] = ("i", "m", "s")
PROFILE_VERSION: Final[str] = "V1"
DEFAULT_TIMEOUT_SECONDS: Final[float] = 0.25
DEFAULT_QUERY_TIMEOUT_SECONDS: Final[float] = 30.0
_MODIFIER_ORDER = {value: index for index, value in enumerate(SUPPORTED_MODIFIERS)}
_INLINE_MODIFIERS = re.compile(r"^\(\?([ims]+)\)")


@dataclass(slots=True)
class RegexQueryContext:
    """Connection-local deadline/cancellation state without patient values."""

    deadline_monotonic: float | None = None
    cancellation: Callable[[], bool] | None = None
    matches: int = 0
    timeouts: int = 0
    cancellations: int = 0
    _failure: BaseException | None = None

    @classmethod
    def with_timeout(
        cls,
        seconds: float = DEFAULT_QUERY_TIMEOUT_SECONDS,
        *,
        cancellation: Callable[[], bool] | None = None,
    ) -> RegexQueryContext:
        if seconds <= 0:
            raise ValueError("Regex query timeout must be positive.")
        return cls(time.monotonic() + seconds, cancellation)

    def check(self) -> None:
        if self.cancellation is not None and self.cancellation():
            self.cancellations += 1
            self._failure = PrxMatchCancelledError(
                "Regular expression matching was cancelled."
            )
            raise self._failure
        if (
            self.deadline_monotonic is not None
            and time.monotonic() >= self.deadline_monotonic
        ):
            self.timeouts += 1
            self._failure = PrxMatchTimeoutError("Regular expression query timed out.")
            raise self._failure

    def match_timeout(self, configured: float) -> float:
        self.check()
        timeout = configured
        if self.deadline_monotonic is not None:
            timeout = min(timeout, self.deadline_monotonic - time.monotonic())
            if timeout <= 0:
                self.timeouts += 1
                self._failure = PrxMatchTimeoutError(
                    "Regular expression query timed out."
                )
                raise self._failure
        self.matches += 1
        return timeout

    def progress(self) -> int:
        """SQLite progress-handler callback; nonzero interrupts the VM."""

        try:
            self.check()
        except (PrxMatchCancelledError, PrxMatchTimeoutError):
            return 1
        return 0

    def raise_if_failed(self) -> None:
        if self._failure is not None:
            raise self._failure
        self.check()


_CURRENT_QUERY_CONTEXT: ContextVar[RegexQueryContext | None] = ContextVar(
    "current_regex_query_context", default=None
)


@contextmanager
def bind_regex_query_context(
    context: RegexQueryContext | None,
) -> Iterator[None]:
    """Bind a worker-owned context for connections opened in this call stack."""

    token = _CURRENT_QUERY_CONTEXT.set(context)
    try:
        yield
    finally:
        _CURRENT_QUERY_CONTEXT.reset(token)


def current_regex_query_context() -> RegexQueryContext | None:
    """Return the context inherited by a newly opened SQLite connection."""

    return _CURRENT_QUERY_CONTEXT.get()


@contextmanager
def regex_error_boundary(
    context: RegexQueryContext | None,
) -> Iterator[None]:
    """Map SQLite's generic UDF/progress error back to a typed query error."""

    try:
        yield
    except sqlite3.Error:
        if context is not None:
            context.raise_if_failed()
        raise


def _canonical_modifiers(modifiers: str | tuple[str, ...]) -> tuple[str, ...]:
    values = tuple(modifiers)
    if len(set(values)) != len(values) or any(
        value not in SUPPORTED_MODIFIERS for value in values
    ):
        raise PrxCompatibilityError("Unsupported or duplicate PRX modifier")
    return tuple(sorted(values, key=_MODIFIER_ORDER.__getitem__))


def parse_prx_literal(raw_payload: str) -> PrxPattern:
    """Parse the contents of a quoted SAS PRX literal.

    ``raw_payload`` excludes the surrounding SAS quotes, so backslashes have
    not been interpreted by the ordinary WHERE string lexer.
    """

    if not raw_payload or raw_payload[0] != "/":
        raise PrxCompatibilityError("PRXMATCH requires a slash-delimited literal")
    escaped = False
    closing = None
    for index, char in enumerate(raw_payload[1:], start=1):
        if escaped:
            escaped = False
        elif char == "\\":
            escaped = True
        elif char == "/":
            closing = index
            break
    if closing is None:
        raise PrxCompatibilityError("Unterminated PRX pattern literal")
    body = raw_payload[1:closing]
    modifiers = raw_payload[closing + 1 :]
    if "/" in modifiers:
        raise PrxCompatibilityError("Unexpected text after PRX pattern literal")
    return validate_pattern(
        PrxPattern(body, _canonical_modifiers(modifiers), "/", PROFILE_VERSION)
    )


def parse_viewer_pattern(body: str) -> PrxPattern:
    """Normalize a Viewer ``RE`` body into the same canonical pattern model."""

    inline = _INLINE_MODIFIERS.match(body)
    modifiers: tuple[str, ...] = ()
    if inline is not None:
        modifiers = _canonical_modifiers(inline.group(1))
        body = body[inline.end() :]
    elif body.startswith("(?"):
        raise PrxCompatibilityError("Unsupported or malformed inline PRX modifier")
    return validate_pattern(PrxPattern(body, modifiers, "/", PROFILE_VERSION))


def validate_pattern(pattern: PrxPattern) -> PrxPattern:
    if pattern.profile_version != PROFILE_VERSION:
        raise PrxCompatibilityError(
            f"Unsupported SAS PRX compatibility profile: {pattern.profile_version}"
        )
    if pattern.delimiter != "/":
        raise PrxCompatibilityError("Only '/' is supported as a PRX delimiter")
    modifiers = _canonical_modifiers(pattern.modifiers)
    # These constructs are deliberately outside the V1 whitelist even if the
    # execution library happens to understand them.
    unsupported = (
        r"\p",
        r"\P",
        r"\X",
        r"\G",
        "(?{",
        "(?P<",
        "(?<",
        "(?:",
        "(?=",
        "(?!",
        "(?<=",
        "(?<!",
    )
    for marker in unsupported:
        if marker in pattern.body:
            raise PrxCompatibilityError(f"Unsupported PRX construct: {marker}")
    if re.search(r"\\[1-9]", pattern.body):
        raise PrxCompatibilityError("Unsupported PRX construct: backreference")
    if _regex is None:
        raise PrxCompatibilityError(
            "The regex package is required for SAS PRX compatibility execution"
        )
    try:
        _compile_pattern(pattern)
    except (ValueError, _regex.error) as error:
        raise PrxCompatibilityError(f"Invalid PRX pattern: {error}") from error
    return PrxPattern(pattern.body, modifiers, pattern.delimiter, PROFILE_VERSION)


def sas_prx_literal(pattern: PrxPattern) -> str:
    pattern = validate_pattern(pattern)
    return (
        pattern.delimiter
        + pattern.body
        + pattern.delimiter
        + "".join(pattern.modifiers)
    )


def _regex_flags(pattern: PrxPattern) -> int:
    assert _regex is not None
    flags = 0
    if "i" in pattern.modifiers:
        flags |= _regex.IGNORECASE
    if "m" in pattern.modifiers:
        flags |= _regex.MULTILINE
    if "s" in pattern.modifiers:
        flags |= _regex.DOTALL
    return flags


@lru_cache(maxsize=128)
def _compile_pattern(pattern: PrxPattern):
    if _regex is None:  # pragma: no cover
        raise PrxCompatibilityError("The regex package is not installed")
    return _regex.compile(pattern.body, _regex_flags(pattern))


def prxmatch_position(
    pattern: PrxPattern,
    value: object,
    *,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    context: RegexQueryContext | None = None,
) -> int:
    """Return a SAS-style 1-based character position, or zero."""

    pattern = validate_pattern(pattern)
    if value is None:
        return 0
    if not isinstance(value, str):
        raise PrxCompatibilityError("PRXMATCH source must be a character value")
    try:
        effective_timeout = (
            context.match_timeout(timeout) if context is not None else timeout
        )
        match = _compile_pattern(pattern).search(value, timeout=effective_timeout)
        if context is not None:
            context.check()
    except PrxMatchTimeoutError:
        raise
    except TimeoutError as error:
        if context is not None:
            context.timeouts += 1
            context._failure = PrxMatchTimeoutError("PRXMATCH timed out")
        raise PrxMatchTimeoutError("PRXMATCH timed out") from error
    return 0 if match is None else match.start() + 1


def register_sqlite_prxmatch(
    connection: sqlite3.Connection,
    *,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    context: RegexQueryContext | None = None,
    install_progress: bool = True,
) -> None:
    """Register the single bounded PRXMATCH UDF on an SQLite connection."""

    def _udf(pattern_literal: object, value: object) -> int:
        if not isinstance(pattern_literal, str):
            raise PrxCompatibilityError("PRXMATCH pattern must be text")
        pattern = parse_prx_literal(pattern_literal)
        return prxmatch_position(pattern, value, timeout=timeout, context=context)

    connection.create_function("sas_prxmatch", 2, _udf)
    if context is not None and install_progress:
        connection.set_progress_handler(context.progress, 1_000)


__all__ = [
    "DEFAULT_QUERY_TIMEOUT_SECONDS",
    "DEFAULT_TIMEOUT_SECONDS",
    "PROFILE_VERSION",
    "PrxCompatibilityError",
    "PrxMatchCancelledError",
    "PrxMatchTimeoutError",
    "PrxPattern",
    "RegexQueryContext",
    "bind_regex_query_context",
    "current_regex_query_context",
    "parse_prx_literal",
    "parse_viewer_pattern",
    "prxmatch_position",
    "regex_error_boundary",
    "register_sqlite_prxmatch",
    "sas_prx_literal",
    "validate_pattern",
]
