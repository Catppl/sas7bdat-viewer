from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


def _text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, (list, tuple, set)):
        return ", ".join(item for item in (_text(part) for part in value) if item)
    if isinstance(value, Mapping):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    return str(value).strip()


def _key(value: object) -> str:
    return "".join(
        character.casefold() for character in str(value) if character.isalnum()
    )


def _lookup(mapping: Mapping[str, Any] | None, *names: str) -> object:
    if not isinstance(mapping, Mapping):
        return ""
    wanted = {_key(name) for name in names}
    for name, value in mapping.items():
        if _key(name) in wanted:
            return value
    return ""


def _version_matches(value: object, expected: str) -> bool:
    normalized = _text(value).replace(".", "-").casefold()
    return not normalized or normalized == expected.replace(".", "-").casefold()


def _references(
    rule: Mapping[str, Any], *, standard: str, standard_version: str
) -> list[dict[str, Any]]:
    authorities = rule.get("authorities") or rule.get("Authorities") or []
    found: list[dict[str, Any]] = []
    if isinstance(authorities, list):
        for authority in authorities:
            if not isinstance(authority, Mapping):
                continue
            standards = _lookup(authority, "Standards", "standards")
            if not isinstance(standards, list):
                continue
            for standard_record in standards:
                if not isinstance(standard_record, Mapping):
                    continue
                standard_name = _lookup(standard_record, "Name", "name")
                standard_version_value = _lookup(standard_record, "Version", "version")
                if (
                    standard_name
                    and _text(standard_name).casefold() != standard.casefold()
                ):
                    continue
                if not _version_matches(standard_version_value, standard_version):
                    continue
                references = _lookup(standard_record, "References", "references")
                if isinstance(references, list):
                    found.extend(
                        reference
                        for reference in references
                        if isinstance(reference, Mapping)
                    )
    if found:
        return found
    raw = rule.get("reference") or rule.get("References") or []
    if isinstance(raw, list):
        for item in raw:
            if isinstance(item, list):
                found.extend(
                    reference for reference in item if isinstance(reference, Mapping)
                )
            elif isinstance(item, Mapping):
                found.append(dict(item))
    return found


@dataclass(frozen=True, slots=True)
class RuleCatalogEntry:
    core_id: str
    standard: str
    standard_version: str
    rules_revision: str
    rules_sha256: str
    description: str = ""
    authorities: object = ""
    document: str = ""
    section: str = ""
    item: str = ""
    cited_guidance: str = ""
    rule_identifier: str = ""
    domains: object = ""
    conditions: object = ""
    actions: object = ""
    reference: object = ""
    mapping_status: str = "MAPPED"

    @classmethod
    def from_rule(
        cls,
        rule: Mapping[str, Any],
        *,
        standard: str,
        standard_version: str,
        rules_revision: str,
        rules_sha256: str,
        reference: Mapping[str, Any] | None = None,
    ) -> RuleCatalogEntry:
        reference = reference or {}
        rule_identifier = _lookup(reference, "Rule_Identifier", "Rule Identifier")
        rule_identifier = _lookup(rule_identifier, "Id", "id") or rule_identifier
        document = _lookup(reference, "Document", "document") or _lookup(
            rule, "Document", "document"
        )
        section = _lookup(reference, "Section", "section") or _lookup(
            rule, "Section", "section"
        )
        item = _lookup(reference, "Item", "item") or _lookup(rule, "Item", "item")
        cited_guidance = _lookup(
            reference,
            "Cited_Guidance",
            "Cited Guidance",
            "Guidance",
        ) or _lookup(rule, "Cited_Guidance", "Cited Guidance", "Guidance")
        mapped = bool(document or section or item or cited_guidance)
        core = rule.get("Core")
        core_id = rule.get("core_id")
        if not core_id and isinstance(core, Mapping):
            core_id = core.get("Id") or core.get("id")
        return cls(
            core_id=_text(core_id),
            standard=_text(standard),
            standard_version=_text(standard_version),
            rules_revision=_text(rules_revision),
            rules_sha256=_text(rules_sha256),
            description=_text(rule.get("description") or rule.get("Description")),
            authorities=rule.get("authorities") or rule.get("Authorities") or "",
            document=_text(document),
            section=_text(section),
            item=_text(item),
            cited_guidance=_text(cited_guidance),
            rule_identifier=_text(rule_identifier),
            domains=rule.get("domains") or rule.get("Domains") or "",
            conditions=rule.get("conditions") or rule.get("Check") or "",
            actions=rule.get("actions") or rule.get("Outcome") or "",
            reference=dict(reference),
            mapping_status="MAPPED" if mapped else "NOT MAPPED",
        )

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> RuleCatalogEntry:
        fields = {field for field in cls.__dataclass_fields__}
        return cls(**{field: value.get(field, "") for field in fields})


class RuleCatalog:
    def __init__(
        self,
        entries: Iterable[RuleCatalogEntry] = (),
        *,
        source_path: Path | None = None,
        error: str = "",
    ) -> None:
        self.entries = tuple(entries)
        self.source_path = source_path
        self.error = error

    @classmethod
    def empty(cls, error: str = "") -> RuleCatalog:
        return cls((), error=error)

    @classmethod
    def load(cls, path: Path | None) -> RuleCatalog:
        if path is None:
            return cls.empty("No local rule catalog was configured.")
        path = path.resolve()
        if not path.is_file():
            return cls.empty(f"Rule catalog was not found: {path}")
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            return cls.empty(f"Unable to read rule catalog: {error}")
        raw_entries = (
            payload.get("entries") if isinstance(payload, Mapping) else payload
        )
        if not isinstance(raw_entries, list):
            return cls.empty("Rule catalog must contain an entries array.")
        try:
            entries = [
                RuleCatalogEntry.from_dict(item)
                for item in raw_entries
                if isinstance(item, Mapping)
            ]
        except (TypeError, ValueError) as error:
            return cls.empty(f"Invalid rule catalog entry: {error}")
        return cls(entries, source_path=path)

    @classmethod
    def from_rules(
        cls,
        rules: Iterable[Mapping[str, Any]],
        *,
        standard: str,
        standard_version: str,
        rules_revision: str,
        rules_sha256: str,
    ) -> RuleCatalog:
        entries: list[RuleCatalogEntry] = []
        for rule in rules:
            refs = _references(
                rule, standard=standard, standard_version=standard_version
            )
            if not refs:
                refs = [{}]
            expanded_refs: list[dict[str, Any]] = []
            for reference in refs:
                citations = _lookup(reference, "Citations", "citations")
                if isinstance(citations, list) and citations:
                    for citation in citations:
                        if not isinstance(citation, Mapping):
                            continue
                        expanded = dict(reference)
                        expanded.update(citation)
                        expanded_refs.append(expanded)
                    if not expanded_refs:
                        expanded_refs.append(reference)
                else:
                    expanded_refs.append(reference)
            entries.extend(
                RuleCatalogEntry.from_rule(
                    rule,
                    standard=standard,
                    standard_version=standard_version,
                    rules_revision=rules_revision,
                    rules_sha256=rules_sha256,
                    reference=reference,
                )
                for reference in expanded_refs
            )
        return cls(entries)

    def lookup(
        self,
        core_id: str,
        *,
        standard_version: str,
        rules_revision: str,
        rules_sha256: str,
    ) -> tuple[RuleCatalogEntry, ...]:
        core_id = core_id.strip().casefold()
        return tuple(
            entry
            for entry in self.entries
            if entry.core_id.casefold() == core_id
            and entry.standard_version == standard_version
            and entry.rules_revision == rules_revision
            and (not rules_sha256 or entry.rules_sha256 == rules_sha256)
        )

    def to_document(self) -> dict[str, Any]:
        return {
            "catalog_version": 1,
            "entries": [asdict(entry) for entry in self.entries],
        }
