from __future__ import annotations

import copy
import json
import uuid
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from .models import TableArtifactBundle


class ArtifactContractError(ValueError):
    """Raised when a Table Builder artifact bundle is invalid or incomplete."""


_BUILDERS: dict[str, str] = {
    "ae_soc_pt_table": "ae_table",
    "ae_soc_pt_worst_grade_table": "ae_worst_grade",
    "rule_based_table": "rule_based",
    "categorical_table": "categorical",
}
_CONTRACT_IDS = {
    builder: f"{builder}/business-v1" for builder in set(_BUILDERS.values())
}
_SNAPSHOT_REQUIRED = frozenset(_BUILDERS.values())


def _builder_for_configuration(configuration: Mapping[str, Any]) -> str:
    value = configuration.get("type")
    try:
        return _BUILDERS[value]
    except (KeyError, TypeError) as error:
        raise ArtifactContractError(
            f"Unsupported Table Builder configuration type: {value!r}."
        ) from error


def _prefix_for_builder(builder: str) -> str:
    if builder not in _CONTRACT_IDS:
        raise ArtifactContractError(f"Unsupported Table Builder: {builder!r}.")
    return builder


def _copy_json(value: Any) -> Any:
    return copy.deepcopy(value)


def _envelope(
    artifact_type: str,
    builder: str,
    contract_id: str,
    run_id: str,
    payload: Mapping[str, Any],
) -> dict[str, Any]:
    return {
        "artifact_type": artifact_type,
        "artifact_version": 1,
        "builder": builder,
        "contract_id": contract_id,
        "run_id": run_id,
        "payload": _copy_json(dict(payload)),
    }


def _write_json_atomic(path: Path, value: Mapping[str, Any]) -> None:
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        temporary.write_text(
            json.dumps(value, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        temporary.replace(path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def _remove_file(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass


def _commit_staged_files(
    staged_files: list[tuple[Path, Path]],
) -> None:
    """Commit a sibling bundle while preserving any previous bundle."""

    backups: dict[Path, Path] = {}
    committed: list[Path] = []
    try:
        for staged, final in staged_files:
            if final.exists():
                backup = final.with_name(f".{final.name}.{uuid.uuid4().hex}.bak")
                final.replace(backup)
                backups[final] = backup
            staged.replace(final)
            committed.append(final)
    except BaseException as commit_error:
        for final in committed:
            _remove_file(final)
        restore_errors: list[tuple[Path, Path, BaseException]] = []
        for final, backup in backups.items():
            if backup.exists():
                try:
                    backup.replace(final)
                except OSError as error:
                    restore_errors.append((final, backup, error))
        for staged, _final in staged_files:
            _remove_file(staged)
        retained_backups = {backup for _final, backup, _error in restore_errors}
        for backup in backups.values():
            if backup not in retained_backups:
                _remove_file(backup)
        if restore_errors:
            details = ", ".join(
                f"{final.name} (backup retained at {backup.name}; restore error: {error})"
                for final, backup, error in restore_errors
            )
            raise ArtifactContractError(
                "Bundle commit failed and rollback restoration failed for: "
                f"{details}. Original commit error: {commit_error}. "
                "Recovery backups were preserved."
            ) from commit_error
        raise
    else:
        for backup in backups.values():
            _remove_file(backup)


def _manifest_role(manifest: Any, expected_role: str) -> Mapping[str, Any]:
    if not isinstance(manifest, Mapping):
        raise ArtifactContractError(
            f"The {expected_role} input manifest must be an object."
        )
    if manifest.get("role") != expected_role:
        raise ArtifactContractError(f"Input manifest role must be {expected_role!r}.")
    if "input" not in manifest or "variables" not in manifest:
        raise ArtifactContractError(
            f"The {expected_role} input metadata is incomplete."
        )
    return manifest


def _validate_input_payload(input_payload: Any) -> None:
    if not isinstance(input_payload, Mapping):
        raise ArtifactContractError("Input artifact payload must be an object.")
    _manifest_role(input_payload.get("source"), "source")
    population = input_payload.get("population")
    if population is not None:
        _manifest_role(population, "population")


def _validate_envelope(
    value: Any,
    *,
    artifact_type: str,
    builder: str | None = None,
    contract_id: str | None = None,
    run_id: str | None = None,
) -> tuple[str, str, str, dict[str, Any]]:
    if not isinstance(value, Mapping):
        raise ArtifactContractError("Artifact envelope must be a JSON object.")
    expected = {
        "artifact_type",
        "artifact_version",
        "builder",
        "contract_id",
        "run_id",
        "payload",
    }
    missing = expected.difference(value)
    if missing:
        raise ArtifactContractError(
            f"Artifact envelope is missing fields: {', '.join(sorted(missing))}."
        )
    if value["artifact_type"] != artifact_type:
        raise ArtifactContractError(
            f"Expected {artifact_type!r}, got {value['artifact_type']!r}."
        )
    if value["artifact_version"] != 1:
        raise ArtifactContractError(
            f"Unsupported artifact version: {value['artifact_version']!r}."
        )
    actual_builder = value["builder"]
    actual_contract = value["contract_id"]
    actual_run = value["run_id"]
    payload = value["payload"]
    if not all(
        isinstance(item, str) and item
        for item in (actual_builder, actual_contract, actual_run)
    ):
        raise ArtifactContractError(
            "Artifact identity fields must be non-empty strings."
        )
    if not isinstance(payload, Mapping):
        raise ArtifactContractError("Artifact payload must be a JSON object.")
    if builder is not None and actual_builder != builder:
        raise ArtifactContractError("Artifact builders do not match.")
    if contract_id is not None and actual_contract != contract_id:
        raise ArtifactContractError("Artifact contract IDs do not match.")
    if run_id is not None and actual_run != run_id:
        raise ArtifactContractError("Artifact run IDs do not match.")
    if _CONTRACT_IDS.get(actual_builder) != actual_contract:
        raise ArtifactContractError(
            "Artifact contract ID is not valid for its builder."
        )
    return actual_builder, actual_contract, actual_run, _copy_json(dict(payload))


def split_legacy_configuration(
    configuration: Mapping[str, Any],
    *,
    builder: str | None = None,
    run_id: str = "legacy-v1",
) -> TableArtifactBundle:
    """Split one existing mixed v1 mapping without changing its semantics."""

    legacy = _copy_json(dict(configuration))
    resolved_builder = builder or _builder_for_configuration(legacy)
    if resolved_builder not in _CONTRACT_IDS:
        raise ArtifactContractError(f"Unsupported Table Builder: {resolved_builder!r}.")
    config = _copy_json(legacy)
    input_payload: dict[str, Any] = {}
    snapshot: dict[str, Any] = {"treatment": {"resolved_levels": []}}

    source_input = config.pop("input", None)
    source_variables = config.pop("variables", None)
    if source_input is None or source_variables is None:
        raise ArtifactContractError(
            "Legacy configuration is missing source input metadata."
        )
    source_manifest: dict[str, Any] = {
        "role": "source",
        "input": source_input,
        "variables": source_variables,
    }
    targets = config.get("targets")
    sas_targets = targets.get("sas") if isinstance(targets, Mapping) else None
    if isinstance(sas_targets, dict) and "source_member" in sas_targets:
        source_manifest["source_member"] = sas_targets.pop("source_member")
    input_payload["source"] = source_manifest

    denominator = config.get("denominator")
    population = (
        denominator.get("population") if isinstance(denominator, Mapping) else None
    )
    if isinstance(population, dict):
        population_input = population.pop("input", None)
        population_variables = population.pop("variables", None)
        if population_input is None or population_variables is None:
            raise ArtifactContractError("Population input metadata is incomplete.")
        population_manifest: dict[str, Any] = {
            "role": "population",
            "input": population_input,
            "variables": population_variables,
        }
        if isinstance(sas_targets, dict) and "population_member" in sas_targets:
            population_manifest["source_member"] = sas_targets.pop("population_member")
        input_payload["population"] = population_manifest

    treatment = config.get("treatment")
    if isinstance(treatment, dict):
        snapshot["treatment"]["resolved_levels"] = treatment.pop("resolved_levels", [])
    if "resolved_hierarchy" in config:
        snapshot["resolved_hierarchy"] = config.pop("resolved_hierarchy")

    return TableArtifactBundle(
        builder=resolved_builder,
        contract_id=_CONTRACT_IDS[resolved_builder],
        run_id=run_id,
        config=config,
        input=input_payload,
        snapshot=snapshot,
        snapshot_required=resolved_builder in _SNAPSHOT_REQUIRED,
        snapshot_present=True,
    )


def assemble_runtime_configuration(bundle: TableArtifactBundle) -> dict[str, Any]:
    """Reconstruct the complete legacy v1 runtime mapping in memory."""

    if bundle.builder not in _CONTRACT_IDS:
        raise ArtifactContractError(f"Unsupported Table Builder: {bundle.builder!r}.")
    if bundle.contract_id != _CONTRACT_IDS[bundle.builder]:
        raise ArtifactContractError("Bundle contract ID is not valid for its builder.")
    if bundle.snapshot_required and not bundle.snapshot_present:
        raise ArtifactContractError("Required runtime snapshot artifact is missing.")
    _validate_input_payload(bundle.input)
    configuration = _copy_json(bundle.config)
    source = _manifest_role(bundle.input.get("source"), "source")
    configuration["input"] = _copy_json(source["input"])
    configuration["variables"] = _copy_json(source["variables"])
    targets = configuration.setdefault("targets", {})
    sas_targets = targets.setdefault("sas", {})
    if "source_member" in source:
        sas_targets["source_member"] = _copy_json(source["source_member"])

    population = bundle.input.get("population")
    denominator = configuration.get("denominator")
    denominator_type = (
        denominator.get("type") if isinstance(denominator, Mapping) else None
    )
    if population is not None and denominator_type != "population":
        raise ArtifactContractError(
            "Population input metadata is only valid for a population denominator."
        )
    if denominator_type == "population" and population is None:
        raise ArtifactContractError(
            "Population denominator requires population input metadata."
        )
    if population is not None:
        population = _manifest_role(population, "population")
        if not isinstance(denominator, dict):
            raise ArtifactContractError("Population metadata has no denominator block.")
        population_block = denominator.setdefault("population", {})
        population_block["input"] = _copy_json(population["input"])
        population_block["variables"] = _copy_json(population["variables"])
        if "source_member" in population:
            sas_targets["population_member"] = _copy_json(population["source_member"])

    snapshot = bundle.snapshot or {}
    treatment_snapshot = snapshot.get("treatment")
    if not isinstance(treatment_snapshot, Mapping):
        treatment_snapshot = {}
    treatment = configuration.get("treatment")
    if isinstance(treatment, dict):
        treatment["resolved_levels"] = _copy_json(
            treatment_snapshot.get("resolved_levels", [])
        )
    if "resolved_hierarchy" in snapshot:
        configuration["resolved_hierarchy"] = _copy_json(snapshot["resolved_hierarchy"])
    return configuration


def write_artifact_bundle(
    configuration: Mapping[str, Any],
    configuration_path: Path,
    *,
    run_id: str | None = None,
) -> TableArtifactBundle:
    """Write split artifacts from an existing complete v1 configuration mapping."""

    builder = _builder_for_configuration(configuration)
    bundle = split_legacy_configuration(
        configuration,
        builder=builder,
        run_id=run_id or uuid.uuid4().hex,
    )
    prefix = _prefix_for_builder(builder)
    expected_config = configuration_path.parent / f"{prefix}_config.json"
    if configuration_path != expected_config:
        raise ArtifactContractError(
            f"Configuration path must be {expected_config.name!r} for {builder}."
        )
    input_path = configuration_path.parent / f"{prefix}_input.json"
    snapshot_path = configuration_path.parent / f"{prefix}_snapshot.json"
    envelopes: list[tuple[Path, Mapping[str, Any]]] = [
        (
            configuration_path,
            _envelope(
                "table_builder_config",
                bundle.builder,
                bundle.contract_id,
                bundle.run_id,
                bundle.config,
            ),
        ),
        (
            input_path,
            _envelope(
                "table_builder_input",
                bundle.builder,
                bundle.contract_id,
                bundle.run_id,
                bundle.input,
            ),
        ),
    ]
    if bundle.snapshot_required:
        envelopes.append(
            (
                snapshot_path,
                _envelope(
                    "table_builder_snapshot",
                    bundle.builder,
                    bundle.contract_id,
                    bundle.run_id,
                    bundle.snapshot or {},
                ),
            )
        )
    staged_files: list[tuple[Path, Path]] = []
    try:
        for final, envelope in envelopes:
            staged = final.with_name(f".{final.name}.{uuid.uuid4().hex}.stage")
            _write_json_atomic(staged, envelope)
            staged_files.append((staged, final))
        _commit_staged_files(staged_files)
    except BaseException:
        for staged, _final in staged_files:
            _remove_file(staged)
        raise
    return bundle


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise ValueError(f"Duplicate JSON object key: {key!r}.")
        value[key] = item
    return value


def _read_json(path: Path) -> Any:
    try:
        return json.loads(
            path.read_text(encoding="utf-8"), object_pairs_hook=_reject_duplicate_keys
        )
    except (OSError, json.JSONDecodeError, ValueError) as error:
        raise ArtifactContractError(
            f"Unable to read artifact {path.name!r}."
        ) from error


def load_artifact_bundle(configuration_path: Path) -> TableArtifactBundle:
    """Load a new bundle or adapt a legacy mixed v1 configuration."""

    value = _read_json(configuration_path)
    if (
        not isinstance(value, Mapping)
        or value.get("artifact_type") != "table_builder_config"
    ):
        return split_legacy_configuration(value)
    builder, contract_id, run_id, config = _validate_envelope(
        value, artifact_type="table_builder_config"
    )
    prefix = _prefix_for_builder(builder)
    input_path = configuration_path.parent / f"{prefix}_input.json"
    if not input_path.is_file():
        raise ArtifactContractError("Required input artifact is missing.")
    input_builder, input_contract, input_run, input_payload = _validate_envelope(
        _read_json(input_path),
        artifact_type="table_builder_input",
        builder=builder,
        contract_id=contract_id,
        run_id=run_id,
    )
    del input_builder, input_contract, input_run
    _validate_input_payload(input_payload)
    snapshot_path = configuration_path.parent / f"{prefix}_snapshot.json"
    snapshot_required = builder in _SNAPSHOT_REQUIRED
    if snapshot_path.is_file():
        snapshot_builder, snapshot_contract, snapshot_run, snapshot_payload = (
            _validate_envelope(
                _read_json(snapshot_path),
                artifact_type="table_builder_snapshot",
                builder=builder,
                contract_id=contract_id,
                run_id=run_id,
            )
        )
        del snapshot_builder, snapshot_contract, snapshot_run
        snapshot_present = True
    elif snapshot_required:
        raise ArtifactContractError("Required runtime snapshot artifact is missing.")
    else:
        snapshot_payload = None
        snapshot_present = False
    return TableArtifactBundle(
        builder=builder,
        contract_id=contract_id,
        run_id=run_id,
        config=config,
        input=input_payload,
        snapshot=snapshot_payload,
        snapshot_required=snapshot_required,
        snapshot_present=snapshot_present,
    )


def load_runtime_configuration(configuration_path: Path) -> dict[str, Any]:
    return assemble_runtime_configuration(load_artifact_bundle(configuration_path))
