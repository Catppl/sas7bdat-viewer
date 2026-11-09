from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class DMVariableReference:
    source_name: str

    @property
    def output_name(self) -> str:
        return f"DM_{self.source_name}"


def parse_dm_variables(variable_texts: Iterable[str]) -> tuple[DMVariableReference, ...]:
    """Parse DM: variables while preserving first-seen order."""

    references: list[DMVariableReference] = []
    seen: set[str] = set()
    for text in variable_texts:
        for raw_name in text.split(","):
            name = raw_name.strip()
            if not name.casefold().startswith("dm:"):
                continue
            source_name = name[3:].strip()
            if not source_name:
                continue
            folded = source_name.casefold()
            if folded in seen:
                continue
            seen.add(folded)
            references.append(DMVariableReference(source_name))
    return tuple(references)


def parse_issue_dm_variables(issue_variables: str) -> tuple[DMVariableReference, ...]:
    return parse_dm_variables((issue_variables,))
