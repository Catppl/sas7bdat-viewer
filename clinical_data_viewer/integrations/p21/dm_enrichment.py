from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass

from ...domain import DatasetHandle, VariableMetadata
from ...filter_engine import quote_identifier

_DM_ALIAS = "p21_dm"


class DMEnrichmentError(ValueError):
    """The selected DM domain cannot be joined unambiguously."""


@dataclass(frozen=True, slots=True)
class DMVariablePlan:
    source_name: str | None
    output_name: str
    metadata: VariableMetadata
    available: bool = True


@dataclass(frozen=True, slots=True)
class DMEnrichmentPlan:
    variables: tuple[DMVariablePlan, ...]
    source_usubjid: str | None
    dm_usubjid: str | None
    diagnostics: tuple[str, ...] = ()
    same_database: bool = False

    @property
    def enabled(self) -> bool:
        return bool(self.variables)

    @property
    def can_join(self) -> bool:
        return self.enabled and bool(self.source_usubjid and self.dm_usubjid)

    @property
    def database_alias(self) -> str:
        return "main" if self.same_database else _DM_ALIAS


def build_dm_plan(
    source: DatasetHandle,
    dm_source: DatasetHandle | None,
    requested_variables: tuple[str, ...],
) -> DMEnrichmentPlan:
    if not requested_variables:
        return DMEnrichmentPlan((), "", "")
    source_usubjid_metadata = _find_variable(source, "USUBJID")
    dm_usubjid_metadata = (
        _find_variable(dm_source, "USUBJID") if dm_source is not None else None
    )
    same_database = (
        dm_source is not None
        and dm_source.database_path.resolve() == source.database_path.resolve()
    )
    diagnostics: list[str] = []
    if dm_source is None:
        diagnostics.append("DM domain is unavailable; DM columns are blank.")
    if source_usubjid_metadata is None:
        diagnostics.append("Current domain has no USUBJID; DM columns are blank.")
    if dm_source is not None and dm_usubjid_metadata is None:
        diagnostics.append("DM domain has no USUBJID; DM columns are blank.")
    variables: list[DMVariablePlan] = []
    seen: set[str] = set()
    for requested in requested_variables:
        name = requested.strip()
        if not name or name.casefold() in seen:
            continue
        seen.add(name.casefold())
        metadata = _find_variable(dm_source, name) if dm_source is not None else None
        if metadata is None:
            diagnostics.append(
                f"DM variable {name!r} was not found; the DM column is blank."
            )
            variables.append(
                DMVariablePlan(
                    None,
                    f"DM_{name}",
                    VariableMetadata(
                        name=f"DM_{name}",
                        label=f"DM: {name} (unavailable)",
                    ),
                    False,
                )
            )
            continue
        variables.append(
            DMVariablePlan(
                metadata.name,
                f"DM_{metadata.name}",
                VariableMetadata(
                    name=f"DM_{metadata.name}",
                    label=f"DM: {metadata.label or metadata.name}",
                    kind=metadata.kind,
                    length=metadata.length,
                    format=metadata.format,
                ),
            )
        )
    return DMEnrichmentPlan(
        tuple(variables),
        source_usubjid_metadata.name if source_usubjid_metadata else None,
        dm_usubjid_metadata.name if dm_usubjid_metadata else None,
        tuple(dict.fromkeys(diagnostics)),
        same_database,
    )


def _find_variable(
    dataset: DatasetHandle, name: str
) -> VariableMetadata | None:
    folded = name.casefold()
    return next(
        (
            variable
            for variable in dataset.metadata.variables
            if variable.name.casefold() == folded
        ),
        None,
    )


@contextmanager
def attached_dm_database(
    connection: sqlite3.Connection,
    dm_source: DatasetHandle | None,
    plan: DMEnrichmentPlan,
) -> Iterator[str]:
    if not plan.can_join or dm_source is None:
        yield ""
        return
    if plan.same_database:
        validate_dm_usubjid(connection, plan)
        yield "main"
        return
    uri = dm_source.database_path.resolve().as_uri() + "?mode=ro"
    connection.execute(f'ATTACH DATABASE ? AS "{_DM_ALIAS}"', (uri,))
    # The calling operation owns this short-lived read connection. Leaving the
    # attachment in place avoids SQLite's "database is locked" error when a
    # prepared SELECT cursor has just been consumed; closing the connection
    # releases the attachment atomically.
    validate_dm_usubjid(connection, plan)
    yield _DM_ALIAS


def validate_dm_usubjid(
    connection: sqlite3.Connection, plan: DMEnrichmentPlan
) -> None:
    if not plan.can_join:
        return
    column = quote_identifier(plan.dm_usubjid)
    duplicate = connection.execute(
        f'SELECT 1 FROM "{plan.database_alias}"."dataset" '
        f"WHERE {column} IS NOT NULL "
        f"GROUP BY {column} HAVING COUNT(*) > 1 LIMIT 1"
    ).fetchone()
    if duplicate is not None:
        raise DMEnrichmentError(
            "DM domain contains duplicate USUBJID values; DM variables cannot be "
            "joined unambiguously."
        )


def dm_select_columns(
    plan: DMEnrichmentPlan, alias: str = "dm"
) -> tuple[str, ...]:
    return tuple(
        (
            f'{alias}.{quote_identifier(variable.source_name)}'
            if variable.available and plan.can_join and variable.source_name
            else f"NULL AS {quote_identifier(variable.output_name)}"
        )
        for variable in plan.variables
    )


def dm_join_clause(
    plan: DMEnrichmentPlan,
    *,
    source_alias: str = "source",
    dm_alias: str = "dm",
) -> str:
    if not plan.can_join:
        return ""
    return (
        f'LEFT JOIN "{plan.database_alias}"."dataset" AS {dm_alias} '
        f"ON {dm_alias}.{quote_identifier(plan.dm_usubjid)} = "
        f"{source_alias}.{quote_identifier(plan.source_usubjid)}"
    )
