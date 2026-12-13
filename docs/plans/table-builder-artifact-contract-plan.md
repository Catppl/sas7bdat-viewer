# Table Builder Artifact Contract Refactor Plan

**Status:** Planning only; production implementation has not started.

**Date:** 2026-12-12

**Model/reasoning:** luna5.6 high

## 1. Goal

Separate the persisted output of the first three Table Builders into three
explicit artifacts:

```text
<builder>_config.json
    reusable business/analysis definition

<builder>_input.json
    concrete source/population identity and variable metadata

<builder>_snapshot.json
    runtime-resolved state, when the builder/run contract requires it
```

The refactor must preserve the existing Python Engine behavior, SAS Generator
behavior, persisted filter AST semantics, result layout, and user-visible
Builder behavior. It changes persistence ownership and assembly, not table
calculation semantics.

The first implementation batch covers:

1. AE Table, including AE Worst Grade;
2. Rule-Based Table;
3. Categorical Table.

PROC MEANS, Baseline Characteristics, Shift Table, and other builders are
explicitly deferred.

## 2. Current behavior

The current configuration writers create one mixed JSON object at the end of a
successful run:

```text
Builder selection
  -> typed module Config + DatasetHandle(s)
  -> Python Engine
       -> calculation and runtime resolution
       -> persistence writer
            -> <module>_config.json (currently mixed)
       ├── reusable business rules
       ├── source/population input and variable metadata
       └── runtime-resolved treatment/hierarchy values
```

The Python Engine is not a consumer of the split artifacts. It continues to
receive typed Config objects and DatasetHandle instances directly, performs
the calculation and runtime resolution, and then persists the separated
artifacts. The split-artifact loader/assembler is for persisted-artifact
consumers such as SAS generation, future R generation, replay, validation, and
artifact readers.

The current module writers are:

* `clinical_data_viewer/ae_table/configuration.py`
* `clinical_data_viewer/ae_table/worst_grade_configuration.py`
* `clinical_data_viewer/rule_based/configuration.py`
* `clinical_data_viewer/categorical/configuration.py`

The Engines call those writers after resolving treatment levels and, for AE,
the runtime hierarchy. The result `DatasetHandle.configuration_path` points to
the single JSON path. Existing SAS generators receive a complete in-memory
configuration dictionary from the Controller; they do not currently open the
persisted JSON themselves. Their validation and templates expect the current
merged v1 shape, including `input`, `variables`, and resolved treatment levels.

Existing tests also read the one file directly, assert its filename, inspect
the mixed fields, and use old v1 fixture dictionaries for SAS generation.

## 3. Scope and non-scope

### In scope

* A neutral shared artifact envelope, bundle model, writer, loader, and runtime
  assembler.
* Exact config/input/snapshot ownership for AE, AE Worst Grade, Rule-Based, and
  Categorical.
* New sibling artifact files under the existing result temporary directory.
* Backward reading of existing mixed single-file v1 artifacts.
* Assembly of the existing complete runtime dictionary before SAS/R generators,
  replay, validation, or other persisted-artifact consumers use it.
* Regression tests proving that new assembly preserves current Engine and SAS
  Generator contracts.
* Result lifecycle, partial-write cleanup, artifact linkage, and version
  validation.

### Out of scope

* Any change to numerator, denominator, Total, treatment ordering, missing
  value, sorting, rounding, percentage, Worst Grade, or drill-down semantics.
* Any change to persisted Filter AST language or compilation behavior.
* Any change to display-encoding execution behavior.
* Any change to SAS or R generated program semantics or templates.
* GUI Builder behavior or user-facing controls.
* Migration of PROC MEANS, Baseline Characteristics, Shift Table, or other
  non-target Builders.
* A universal business schema shared by unrelated table types.

## 4. Existing architecture and data flow

The relevant current calculation and persistence flow is:

```text
Builder selection
    ↓
+module Controller
    ↓
module Config dataclass + DatasetHandle(s)
    ↓
Python Engine
    ├── resolves treatment levels / AE hierarchy
    ├── writes temporary SQLite result
    └── persists config + input + snapshot artifacts
    ↓
DatasetHandle(configuration_path=<config JSON>)

Persisted-artifact consumer path (for example SAS Code Generator)
    ↓
artifact loader / module adapter assembles a complete module configuration dict
    ↓
SAS generator validates the current v1 merged dict
    ↓
Jinja2 template
```

The source DatasetHandle and optional population DatasetHandle are the source
of concrete metadata. The module Config dataclasses own reusable business
choices. Runtime resolution currently leaks into the mixed JSON through:

* AE treatment levels and resolved hierarchy;
* Rule-Based treatment levels;
* Categorical treatment levels.

The refactor must insert a persistence boundary only. It must not make Engines
or Generators independently open three files. In particular, normal Python
Engine execution does not pass through the artifact assembler.

## 5. Proposed shared artifact model

### 5.1 `TableArtifactBundle`

Add a neutral shared persistence package, preferably:

```text
clinical_data_viewer/table_artifacts/
    __init__.py
    models.py
    codec.py
    assembly.py
```

The exact module split may follow repository conventions, but ownership must
remain neutral and small. The package must provide an immutable/equivalent
bundle model conceptually equivalent to:

```python
TableArtifactBundle(
    builder_type: str,
    contract_id: str,
    run_id: str,
    config: Mapping[str, object],
    input: Mapping[str, object],
    snapshot: Mapping[str, object] | None,
)
```

Shared code owns only:

* artifact envelope validation;
* common source/population dataset manifest serialization;
* common variable metadata serialization;
* UTF-8 JSON writing and atomic/cleanup behavior;
* artifact version and `run_id`/`contract_id` linkage;
* sibling discovery and runtime assembly plumbing.

Each Builder owns its own business payload mapper. The shared package must not
contain AE, Rule-Based, or Categorical calculation fields.

### 5.2 Artifact envelope and linkage

Each file uses a small envelope around a module-owned payload:

```json
{
  "artifact_type": "table_builder_config",
  "artifact_version": 1,
  "builder": "rule_based_table",
  "contract_id": "rule_based_table/business-v1",
  "run_id": "<unique result run id>",
  "payload": {}
}
```

The three files for one result share:

* `builder`: stable module identifier;
* `contract_id`: stable business contract identifier, not a dataset identity;
* `run_id`: unique identifier for that concrete result/run.

`run_id` is useful for detecting a config/input/snapshot mix from different
result directories or stale files. No fourth manifest file is required for the
first batch: sibling filenames plus the shared envelope fields are sufficient.
The loader must reject missing, mismatched, or unsupported envelope metadata
with an actionable error.

The module business payload continues to carry its existing `type` and
business `version` (currently v1). `artifact_version` is the shared persistence
schema version and must not be confused with the module calculation version.

### 5.3 Filenames

Write sibling files in the existing temporary result directory:

| Builder | Config | Input | Optional snapshot |
| --- | --- | --- | --- |
| AE Table | `ae_table_config.json` | `ae_table_input.json` | `ae_table_snapshot.json` |
| AE Worst Grade | `ae_worst_grade_config.json` | `ae_worst_grade_input.json` | `ae_worst_grade_snapshot.json` |
| Rule-Based | `rule_based_config.json` | `rule_based_input.json` | `rule_based_snapshot.json` |
| Categorical | `categorical_config.json` | `categorical_input.json` | `categorical_snapshot.json` |

The existing config filename remains the result's `configuration_path` locator.
It no longer means that the file alone is a complete runtime contract for new
results; callers must use the shared assembler. Existing old single-file
results remain readable through compatibility loading.

Snapshot omission is governed by the persistence contract, not by whether a
resolved array happens to be non-empty. If a builder/run has no runtime-derived
persistence contract at all, its snapshot may be omitted. For this first batch,
successful AE, AE Worst Grade, Rule-Based, and Categorical runs have meaningful
runtime-derived state (resolved treatment levels and, for AE, resolved
hierarchy), so the snapshot artifact is written even when a resolved
collection is empty. A valid empty snapshot is different from a missing
required snapshot. An ephemeral consumer may keep an in-memory snapshot, but
when a persisted run requires one, the file must exist explicitly.

## 6. Exact ownership mapping

The following mapping is the implementation contract. Where a field is moved
out of the merged runtime dictionary, the assembler must put it back into the
legacy complete runtime shape before existing Engines/Generators that still
expect that shape are called.

### 6.1 Shared input manifest

For every Builder, `*_input.json` owns concrete input metadata:

```text
source:
  kind
  format
  dataset/member name
  source_path (when the current contract retains it)
  source_directory (when applicable)
  variables:
    name -> type, label, length, format

population: same structure, only when the business contract uses a population
            DatasetHandle
```

For a Merge source, preserve the current `kind=merge` and null source paths.
Source and population manifests are separate entries and must never be merged.
Concrete SAS member names currently repeated under `targets.sas` belong to the
input manifest; the reusable target library/output naming remains config.

### 6.2 AE Table and AE Worst Grade

| Current field/block | New owner | Contract decision |
| --- | --- | --- |
| `type`, business `version` | config | Identifies the reusable AE contract. |
| `input`, `variables` | input | Source DatasetHandle identity and metadata. |
| `denominator.population.input`, `variables` | input | Population DatasetHandle identity and metadata, only for Population N. |
| `dataset_filter` | config | Filter text and serialized AST remain unchanged. |
| `hierarchy.type`, SOC/PT variables, missing policies | config | Reusable hierarchy semantics. |
| `count` | config | Distinct `USUBJID` contract. |
| `treatment.variable`, missing policy, level-order policy | config | User/business semantics; configured ordering remains config. |
| `treatment.resolved_levels` | snapshot | Runtime values/labels resolved from the concrete run. |
| `denominator.type` | config | Same-universe or population business choice. |
| `denominator.population.treatment_variable`, filter | config | Population business definition; its input/metadata move to input. |
| `rows.include_any_ae`, `rows.any_ae_label` | config | Reusable standard AE shell options. These configured flags remain entirely in config. |
| `resolved_hierarchy` | snapshot | Runtime-resolved hierarchy, including row mappings used for audit. This is the only runtime-derived AE hierarchy representation; no second runtime `rows` representation is invented. |
| `sort` | config | Reusable frequency/tie-break rules, not a frozen order. |
| `total`, `calculation`, `display` | config | Calculation and presentation semantics. |
| `targets.sas.source_library`, output members | config | Reusable code-generation target semantics. |
| `targets.sas.source_member` and population member | input | Concrete source/member identity derived from DatasetHandle metadata. |

For AE Worst Grade, the `grade` block (grade variable, configured grade levels,
fatal definition, thresholds, missing-grade definition), complete grade-shell
row flags including configured Any AE flags, `drilldown` policy, and Worst
Grade calculation semantics remain config. The resolved hierarchy and resolved
treatment levels remain snapshot. No runtime-generated rows block is added to
the snapshot.
Patient-level Worst Grade subject-scope rows remain in the result SQLite
artifact; they are not copied into JSON snapshot state.

The standard AE adapter must keep configured shell flags in config and place
only `resolved_hierarchy` in snapshot. It must not turn a user-configured
label/order into a snapshot merely because the current writer placed it near
resolved state.

### 6.3 Rule-Based Table

| Current field/block | New owner | Contract decision |
| --- | --- | --- |
| `type`, business `version` | config | Reusable Rule-Based contract. |
| `input`, `variables` | input | Source DatasetHandle identity and metadata. |
| Population nested `input`, `variables` | input | Population DatasetHandle identity and metadata. |
| `dataset_filter` | config | Filter text and serialized AST remain unchanged. |
| `rows` and each row filter AST | config | User-authored row definitions and business filters. |
| `count` | config | Distinct `USUBJID` semantics. |
| `treatment.variable`, missing policy, level-order policy | config | Reusable treatment rules. |
| `treatment.resolved_levels` | snapshot | Runtime treatment values/labels resolved from source/population data. |
| `denominator.type` | config | Same-universe, nonmissing, or population choice. |
| `denominator.analysis_value_variable` | config | Nonmissing denominator business rule. |
| `denominator.population.treatment_variable`, filter | config | Population business rule; its input/metadata move to input. |
| `total`, `calculation`, `display` | config | Distinct counts, percentages, rounding, and Total semantics. |
| `targets.sas.source_library`, output member | config | Reusable target semantics. |
| `targets.sas.source_member` and population member | input | Concrete dataset/member identity. |

No Rule-Based runtime snapshot is allowed to contain row counts, subject IDs,
or aggregation output; those remain in SQLite result tables. The only currently
persisted run-derived JSON state is resolved treatment levels.

### 6.4 Categorical Table

| Current field/block | New owner | Contract decision |
| --- | --- | --- |
| `type`, business `version` | config | Reusable Categorical contract. |
| `input`, `variables` | input | Source DatasetHandle identity and metadata. |
| Population nested `input`, `variables` | input | Population DatasetHandle identity and metadata. |
| `numerator.filter` | config | Filter text and serialized AST remain unchanged. |
| `items` | config | Item variables, labels, contexts, missing-level policy, display case, and configured per-item level ordering. |
| `count` | config | Records versus distinct-subject semantics and subject missing policy. |
| `treatment.source_variable`, missing policy, level-order policy | config | Reusable treatment semantics. |
| `treatment.resolved_levels` | snapshot | Runtime treatment values/labels merged and ordered from concrete data. |
| `denominator` and all filters/analysis variables | config | Population, nonmissing, or baseline/postbaseline business semantics; population input/metadata move to input. |
| `total`, `sort`, `calculation`, `display`, `output` | config | Reusable result and presentation semantics. |
| `targets.sas` libraries/output members | config | Reusable code-generation target semantics. |
| `targets.sas.source_member` and population member | input | Concrete dataset/member identity. |

The current Categorical JSON does not persist resolved item/context level lists;
the result SQLite long/cell tables are authoritative for the displayed run.
The first batch must not invent a second level snapshot contract. If
implementation proves that a future consumer needs those resolved lists, add a
separate approved decision before expanding the snapshot schema.

## 7. Runtime assembly contract

The persistence split is not a computation split. Normal calculation and
persistence use the first flow below; assembly is only for persisted-artifact
consumers:

```text
Builder selection
    ↓
typed module Config + DatasetHandle(s)
    ↓
Python Engine
    ↓
calculation / runtime resolution
    ↓
persist config + input + snapshot artifacts
```

```text
config + input + optional snapshot
          ↓
module-aware TableArtifactBundle loader
          ↓
module adapter assembles complete legacy v1 runtime contract
          ↓
SAS Generator / future R Generator / replay / validation / artifact reader
```

The shared assembler must:

1. validate common envelope fields and matching `run_id`/`contract_id`;
2. validate required source/population input presence for the module's
   denominator contract;
3. merge input manifests back into the legacy `input`/`variables` blocks;
4. merge snapshot payload back into legacy `resolved_levels`/
   `resolved_hierarchy` locations;
5. preserve the module's existing `type`/business `version` and field names;
6. return one complete in-memory mapping to existing consumers.

Generators must continue to receive this complete mapping. Python Engines must
continue to consume typed Config and DatasetHandle objects directly; they do
not load the three persisted files during normal calculation. Generators must
not open `*_config.json`, `*_input.json`, and `*_snapshot.json` independently,
and they must not develop three-file business logic.

The module adapters remain responsible for fields such as AE Worst Grade
`grade`, Rule-Based denominators, and Categorical item policies. Shared code
must not interpret those fields.

## 8. Compatibility and migration strategy

### 8.1 New artifacts

New successful runs write the config and input files and, for builders whose
run contract includes runtime-derived state, the sibling snapshot file into
the result directory. A required snapshot is written even when its resolved
collections are empty. Only a builder/run contract with no runtime-derived
persistence state may omit the snapshot. Writes must be atomic or staged in
the same temporary result directory; a failed or cancelled run must remove
partial artifact files with the existing result cleanup.

### 8.2 Existing mixed v1 files

The loader must detect the current mixed v1 shape when `artifact_type` is absent
and provide a compatibility assembler that:

* extracts `input`/`variables` and population manifests into the in-memory input
  portion;
* extracts `resolved_levels` and `resolved_hierarchy` into an in-memory
  snapshot portion;
* keeps configured AE `rows.include_any_ae` and `rows.any_ae_label` in the
  in-memory config portion rather than treating them as runtime rows;
* treats all remaining fields as module config;
* returns the same complete runtime mapping expected by current generators.

The old file is read-only and is not rewritten in place. This keeps existing
generated results and archived config files readable without creating two new
authorities.

### 8.3 `configuration_path`

`DatasetHandle.configuration_path` continues to point to the module's
`*_config.json`, preserving result and UI path assumptions. New code that needs
the complete contract must call `TableArtifactBundle.load_from_configuration_path`
or an equivalent module adapter; it must not assume that reading the path alone
returns the merged runtime dict. Old single-file paths continue to work through
the compatibility branch.

### 8.4 Generator compatibility

Existing SAS generators and their fixture dictionaries continue to accept the
current merged v1 mapping. During migration, Controllers may either:

* assemble a new bundle before calling the unchanged generator; or
* keep their current in-memory builder path and pass the same complete mapping.

No generator should be taught to read sibling files in this refactor. The
assembler is the only persisted-artifact-to-runtime boundary; it is not part
of normal Python Engine calculation.

### 8.5 Versioning and unsupported artifacts

`artifact_version` is incremented only for persistence-envelope changes.
Module business `version` remains unchanged unless a calculation contract
changes in a separately approved plan. Unsupported artifact versions, mixed
run IDs, missing required input, or a snapshot for another builder must fail
clearly rather than silently falling back to a partial config.

## 9. UI behavior

No Builder UI behavior changes are planned. Users continue to configure and run
the same AE, AE Worst Grade, Rule-Based, and Categorical screens. The files are
result artifacts and are not a new user-facing configuration workflow.

The existing result tab, drill-down, export, and code-generation entry points
must remain unchanged. If an artifact load error is encountered, the existing
analysis error path should identify the missing/mismatched artifact and retain
the prior valid result where applicable.

## 10. Data/state changes

### New shared state

* `TableArtifactBundle` (or a narrowly equivalent model) in a neutral package.
* Common `DatasetInputManifest` serialization for source and optional
  population inputs.
* `artifact_version`, `builder`, `contract_id`, and `run_id` envelope fields.
* Snapshot applicability and explicit distinction between omitted, required
  empty, and present non-empty snapshot payloads.

### Existing state preserved

* `DatasetHandle.configuration_path` remains the config locator.
* Current module Config dataclasses remain the business input to Engines.
* Current complete v1 runtime mapping remains the generator input after assembly.
* Raw source files and SQLite caches remain unchanged and read-only.

### Snapshot ownership rules

Snapshot JSON may contain only runtime-derived values needed for the completed
run contract. For the first batch, a successful run has a required snapshot
artifact even when its resolved collection is empty. It must not contain:

* source paths or variable metadata (input owns those);
* user business policy (config owns that);
* patient-level rows, subject IDs, counts, or full result tables;
* mutable UI state unrelated to the run.

## 11. Error and edge cases

The shared loader/assembler must define deterministic behavior for:

* config exists but input is missing;
* snapshot is optional by contract and omitted;
* snapshot is required by the run contract but missing;
* snapshot is required and present but empty (valid);
* snapshot is present but malformed or has a mismatched `run_id`;
* source and population manifests are accidentally swapped;
* old mixed v1 file has no resolved values;
* malformed JSON, unknown artifact version, unknown builder, or duplicate keys;
* population metadata is present for a non-population denominator;
* Merge inputs with null physical paths;
* Unicode paths, labels, values, and filter ASTs;
* partial artifact writes after cancellation or Engine failure;
* an artifact directory contains files from two runs.

Missing optional snapshot state must be distinguishable from a valid empty
required snapshot, a missing required snapshot, and a corrupt or mismatched
snapshot. No error path may silently discard input metadata or runtime state
and continue with a different dataset.

## 12. Files and modules affected

### Shared persistence

* `clinical_data_viewer/table_artifacts/` — new neutral bundle model, envelope
  codec, input manifest helpers, and runtime assembly API.

### AE

* `clinical_data_viewer/ae_table/configuration.py` — split reusable config,
  input manifest, and snapshot payload; retain legacy adapter.
* `clinical_data_viewer/ae_table/worst_grade_configuration.py` — compose the
  Worst Grade config and runtime snapshot without moving grade definitions.
* `clinical_data_viewer/ae_table/engine.py` and `worst_grade_engine.py` — keep
  consuming typed Config/DatasetHandle objects directly, then pass a run ID
  and write the bundle after calculation; calculations remain unchanged.
* `clinical_data_viewer/controllers/analysis/ae_table.py` — use the assembler
  for persisted-result/codegen paths only.

### Rule-Based

* `clinical_data_viewer/rule_based/configuration.py` — split config/input/
  snapshot and preserve the complete v1 assembly adapter.
* `clinical_data_viewer/rule_based/engine.py` — keep consuming typed
  Config/DatasetHandle objects directly and write the bundle after existing
  treatment resolution; no statistic or scope changes.
* `clinical_data_viewer/controllers/analysis/rule_based.py` — use assembled
  contracts for persisted-result/codegen paths only.

### Categorical

* `clinical_data_viewer/categorical/configuration.py` — split config/input/
  snapshot and preserve the complete v1 assembly adapter.
* `clinical_data_viewer/categorical/engine.py` — keep consuming typed
  Config/DatasetHandle objects directly and write runtime treatment levels to
  the required first-batch snapshot contract without changing result
  calculation.
* `clinical_data_viewer/controllers/analysis/categorical.py` — use assembled
  contracts for persisted-result/codegen paths only.

### Consumers and result lifecycle

* `clinical_data_viewer/domain.py` — change only if a minimal bundle locator is
  required; do not replace `configuration_path` in the first batch.
* `clinical_data_viewer/codegen/sas/*` — preferably no generator logic changes;
  add only a boundary-level assembler call if an existing entry point needs it.
* `clinical_data_viewer/*/result_store.py` — only where artifact cleanup or
  result metadata retention requires a narrow hook.

### Tests and documentation

* New `tests/test_table_artifacts.py` for shared envelope, input manifest,
  linkage, snapshot applicability/empty-state semantics, atomic cleanup, and
  backward loading.
* Existing `test_ae_table.py`, `test_ae_worst_grade.py`,
  `test_rule_based_configuration.py`, and `test_categorical_configuration.py`
  for exact ownership assertions.
* Existing AE/Rule-Based/Categorical SAS codegen tests and fixtures for
  assembled-contract byte/semantic equivalence.
* Existing controller/lifecycle tests for `configuration_path` and result
  cleanup.
* This plan, `docs/decisions.md`, and `docs/updates.md`.

## 13. Testing strategy

Tests must use independent expected structures and must not use the assembler
under test as its own oracle.

### Shared artifact tests

* Config/input/snapshot envelopes contain the same builder, contract ID, and
  run ID.
* Mismatched IDs, builders, versions, or missing required population input fail
  explicitly.
* A snapshot may be omitted only when the builder/run contract has no
  runtime-derived persistence state; a required empty snapshot is valid, and a
  malformed or missing required snapshot is not treated as absent.
* UTF-8 JSON preserves Unicode paths, labels, filters, and values.
* Failed/cancelled writes remove partial sibling files.
* Old mixed v1 JSON loads successfully without rewriting it.

### Ownership tests

For each target Builder, assert independently that:

* config contains no dataset paths or variable metadata;
* input contains no calculation policy, filters, denominator semantics, or
  runtime-resolved levels;
* snapshot contains only run-derived state;
* persisted filter text and serialized AST are byte/structure equivalent;
* source and population manifests remain isolated.

### AE tests

* Standard AE treatment levels and `resolved_hierarchy` appear only in
  snapshot; configured `rows.include_any_ae` and `rows.any_ae_label` remain in
  config.
* Standard configured rows flags and runtime-resolved hierarchy remain
  distinct; no second runtime rows representation is created.
* Worst Grade grade definitions, fatal/threshold rules, missing definition,
  complete shell flags, and drill-down contract remain config.
* Worst Grade resolved hierarchy is snapshot state.
* Assembled runtime mapping matches the old mixed v1 mapping for both ordinary
  and Worst Grade fixtures.

### Rule-Based tests

* Configured row definitions, filters, denominator policy, and Total remain
  config; resolved treatment levels move to snapshot.
* Population input metadata remains isolated from source input metadata.
* Assembled runtime mapping preserves current Engine and SAS generator inputs.

### Categorical tests

* Item configuration, level-order policy, numerator/denominator filters,
  count type, Total, sorting, display, and output contracts remain config.
* Resolved treatment levels move to snapshot.
* Existing authoritative long/cell result behavior remains unchanged; no
  invented item-level snapshot is required in this batch.

### Generator and compatibility regressions

* Feed old fixture dictionaries directly to all affected SAS generators and
  require byte-identical generated SAS.
* Load new three-artifact fixtures, assemble them, and require the same SAS
  output and normalized runtime mapping as the old fixtures.
* Load archived old single-file config fixtures and assemble them successfully.
* Verify `configuration_path` remains stable and points to the new config file
  for new results.

### Integration/lifecycle tests

* Run each Engine with a synthetic source and, where applicable, population;
  reopen all produced JSON artifacts and validate their envelopes.
* Confirm result cleanup removes config/input/snapshot files on failure,
  cancellation, stale result discard, and result close according to existing
  TempManager lifecycle.
* Confirm source and population metadata cannot be swapped without a clear
  error.

## 14. Validation strategy

Implementation validation must proceed in this order:

1. Shared artifact unit tests.
2. AE, Rule-Based, and Categorical configuration/assembly tests.
3. Affected Engine and result lifecycle tests.
4. AE Worst Grade tests.
5. SAS codegen regression fixtures and assembled-contract tests.
6. Controller tests for code generation and `configuration_path`.
7. `ruff check clinical_data_viewer tests run.py`.
8. `ruff format --check clinical_data_viewer tests run.py` (record unrelated
   pre-existing drift separately if present).
9. `python -m compileall -q clinical_data_viewer tests run.py`.
10. `python -m unittest discover -s tests -v`.
11. Inspect a real synthetic result directory and reopen every JSON artifact;
    compare the assembled runtime mapping with the legacy fixture.
12. Perform representative Windows packaging/acceptance only after the
    source implementation is complete; this plan does not claim Windows
    validation now.

## 15. Performance and observability

* Artifact writes are small metadata JSON operations and must not copy source
  datasets or load full SQLite tables into Python.
* Use the existing result temporary directory and cleanup lifecycle; do not
  create a second long-lived artifact store.
* Generate one `run_id` at run start and include it in progress/error details
  when an artifact boundary fails, without exposing patient values or secrets.
* Report the artifact stage (`config`, `input`, `snapshot`, `assembly`) in
  errors so a malformed or missing file is diagnosable.
* Preserve background Worker execution and UI responsiveness.

## 16. Risks and mitigations

| Risk | Mitigation |
| --- | --- |
| Config-only readers break when input/snapshot move out | Central loader supports new bundles and old mixed v1 files; update all in-repo readers before switching writers. |
| Generators receive incomplete mappings | Require assembly before generator calls and retain old merged runtime contract tests. |
| Source/population metadata are swapped | Separate manifest slots plus builder-specific validation and run-ID checks. |
| Runtime values become reusable business policy | Ownership tables and snapshot-only tests reject resolved fields in config. |
| Configured order is incorrectly moved to snapshot | Treat explicit user ordering and sort policy as config; only observed resolved values move. |
| AE Worst Grade semantics regress | Migrate ordinary AE and Worst Grade with separate adapters and fixtures; keep grade definitions config. |
| Partial/cross-run artifacts are consumed | Atomic writes, shared run ID, sibling validation, and cleanup on failure/cancel. |
| Legacy archives cannot be reopened | Compatibility loader detects the old v1 mixed shape without rewriting it. |
| Unnecessary universal schema grows | Shared layer owns only mechanics and common input metadata; business payloads remain module-owned. |

## 17. Implementation order

### Phase 1 — Shared artifact contract and compatibility layer

1. Freeze the envelope, filenames, `artifact_version`, `contract_id`, and
   `run_id` rules in tests and this plan.
2. Add the neutral bundle model, common dataset/variable manifest helpers,
   writer, loader, and assembler interfaces.
3. Implement old mixed v1 detection and in-memory compatibility assembly.
4. Add shared tests before changing any Engine writer.

### Phase 2 — AE and AE Worst Grade

1. Split ordinary AE ownership and write sibling artifacts.
2. Split AE Worst Grade while keeping grade definitions and shell semantics in
   config and hierarchy/treatment resolution in snapshot.
3. Update AE controllers/codegen boundary to assemble the complete runtime
   contract.
4. Run AE ordinary, Worst Grade, lifecycle, and SAS fixture regressions.

AE is first because it has both ordinary and derived Worst Grade configuration
and the clearest hierarchy snapshot boundary. Worst Grade remains a separate
adapter even though it reuses common AE input mechanics.

### Phase 3 — Rule-Based

1. Split Rule-Based config/input/treatment snapshot.
2. Preserve source/population denominator contracts and assembled v1 runtime
   mapping.
3. Update Controller/codegen boundary and Rule-Based configuration/lifecycle
   tests.

### Phase 4 — Categorical

1. Split Categorical config/input/treatment snapshot.
2. Preserve population, nonmissing, and baseline/postbaseline contracts and
   authoritative long/cell result storage.
3. Update Controller/codegen boundary and Categorical configuration tests.

### Phase 5 — Cross-builder regression and cleanup

1. Run all first-batch assembly, compatibility, generator, and lifecycle tests.
2. Remove obsolete mixed-writer paths only after all consumers use the shared
   assembler.
3. Update concise README/configuration documentation only if users need to
   locate or interpret the new artifacts.
4. Record any deviation from this plan before expanding scope.

Each phase should be independently reviewable and revertible. No phase may
change table statistics or GUI behavior.

## 18. Acceptance criteria

- [ ] A neutral `TableArtifactBundle`-equivalent contract exists for shared
      persistence mechanics without a universal business schema.
- [ ] New config/input/snapshot artifacts share validated builder, contract ID,
      and run ID metadata.
- [ ] Snapshot files are omitted only when the builder/run contract has no
      runtime-derived persistence state; required empty snapshots are written
      explicitly and distinguishable from missing snapshots.
- [ ] Config artifacts contain reusable business definitions only; no concrete
      dataset paths, variable metadata, or resolved runtime values.
- [ ] Input artifacts contain isolated source/population identity and variable
      metadata only; no table calculation policy.
- [ ] Snapshot artifacts contain only runtime-resolved state.
- [ ] AE resolved treatment levels and hierarchy are snapshot state.
- [ ] Standard AE `rows.include_any_ae` and `rows.any_ae_label` remain config
      state and are not duplicated as runtime snapshot rows.
- [ ] AE Worst Grade grade definitions and thresholds remain config.
- [ ] Rule-Based resolved treatment levels are snapshot state.
- [ ] Categorical resolved treatment levels are snapshot state.
- [ ] Explicit configured level ordering remains config in every Builder.
- [ ] Source and population input metadata remain isolated.
- [ ] The assembler reconstructs the complete existing v1 runtime contract.
- [ ] Normal Python Engines continue to consume typed Config and DatasetHandle
      objects directly and persist artifacts after calculation; they do not
      load the three files through the assembler.
- [ ] Python Engine behavior and result SQLite output are unchanged.
- [ ] SAS Generator inputs and generated output remain byte/semantic equivalent
      where existing fixtures define equivalence.
- [ ] Existing mixed single-file v1 artifacts remain readable.
- [ ] `DatasetHandle.configuration_path` remains a valid config locator.
- [ ] No Engine or Generator independently opens three persistence files.
- [ ] Filter text and serialized Filter ASTs remain unchanged.
- [ ] Artifact failure, mismatch, cancellation, and cleanup behavior is tested.
- [ ] New source/population and snapshot ownership tests pass for all three
      Builders and AE Worst Grade.
- [ ] No PROC MEANS, Baseline, Shift Table, or unrelated Builder is migrated in
      the first implementation batch.
- [ ] Full Viewer regression, static checks, and artifact reopen validation pass
      before implementation is declared complete.

## 19. Open questions and blockers

1. During Phase 1, confirm whether any external workflow reads
   `configuration_path` as raw JSON rather than using an in-repo generator or
   Controller. If such a consumer exists, define a documented export of the
   assembled legacy mapping rather than silently breaking it.
2. Confirm that current standard AE `rows` contain only configured shell flags
   (`include_any_ae` and `any_ae_label`) across all fixtures; those flags remain
   config, while `resolved_hierarchy` is the sole runtime hierarchy snapshot.
3. Confirm the minimum Categorical runtime snapshot beyond treatment levels.
   Current persisted JSON has no resolved item-level list; do not add one
   without a demonstrated consumer requirement.
4. Confirm whether `DatasetHandle` needs a new bundle locator field. The default
   plan keeps `configuration_path` and resolves siblings by filename, avoiding
   a domain-model change.

## Plan confidence

**High for the ownership boundary and migration direction.** The current
configuration writers, Engines, Controllers, result paths, tests, and SAS
generators were inspected directly. The exact mixed fields and existing v1
generator requirements are reflected in the mapping tables above.

**Assumptions to verify during implementation:** no external raw-JSON reader
outside the repository; standard AE `rows` contains only configured shell
flags while `resolved_hierarchy` is the runtime snapshot; and no unrecorded
Categorical consumer requires persisted resolved item levels.

This task is documentation-only. Production code and tests are **not modified**
and implementation/Windows acceptance have **not started**.

### Implementation record — 2026-12-12 luna5.6 high

The first implementation batch is complete for AE Table (including AE Worst
Grade), Rule-Based Table, and Categorical Table. A shared
`TableArtifactBundle` model and assembly layer now write sibling
`*_config.json`, `*_input.json`, and required `*_snapshot.json` artifacts with
validated artifact type, version, builder, contract ID, and run ID envelopes.

Normal Python Engines still consume typed Config objects and DatasetHandles
directly. They calculate and resolve runtime state first, then persist the
split artifacts. Persisted-artifact loading reconstructs the complete legacy
v1 in-memory mapping for generator/replay/validation consumers; no Engine or
Generator independently opens three files.

Standard AE configured `rows.include_any_ae` / `rows.any_ae_label` remain in
config, while `resolved_hierarchy` and resolved treatment levels are snapshot
state. The same ownership applies to AE Worst Grade configured shell/grade
definitions versus runtime-resolved hierarchy. Rule-Based and Categorical
resolved treatment levels are snapshot state, and source/population metadata
remain isolated in the input artifact.

Required snapshots are written even when their resolved collections are empty.
The loader distinguishes valid empty snapshots, optional omitted snapshots,
missing required snapshots, and malformed or mismatched artifacts. Existing
mixed single-file v1 configuration files remain readable through the
compatibility assembler without being rewritten.

The implementation intentionally leaves calculation semantics, persisted v1
business fields, Filter ASTs, GUI behavior, SAS/R generation, and non-first-
batch Builders unchanged. `DatasetHandle.configuration_path` remains the
config artifact locator and sibling files are resolved by the shared loader.

### Implementation validation — 2026-12-12 luna5.6 high

* Shared artifact, ownership, empty-snapshot, missing-snapshot, run-mismatch,
  legacy-compatibility, and SAS-generator round-trip tests pass.
* Focused first-batch configuration/engine tests: **41 passed**.
* Full Viewer unittest suite: **591 passed, 6 skipped**. The test runner
  reported `OK`; the surrounding zsh capture command returned non-zero only
  because it attempted to assign the read-only shell variable `status` after
  the successful test process.
* `ruff check clinical_data_viewer tests run.py`: **passed**.
* `python -m compileall -q clinical_data_viewer tests run.py`: **passed**.
* `git diff --check`: **passed**.
* `ruff format --check` for changed files passes except for the existing
  formatting drift in `ae_table/worst_grade_engine.py`, which is unchanged
  relative to the pre-implementation baseline; the repository-wide check also
  reports the same pre-existing drift in unrelated files.

Windows packaging, Windows 11 acceptance, real clinical-data validation, and
large-dataset performance validation were not run in this environment.

### Persistence correctness follow-up — 2026-12-13 luna5.6 high

The shared writer now stages the complete sibling bundle before committing
final paths. If serialization, staging, or final replacement fails, staged
files are removed and any previous config/input/snapshot bundle is restored;
unrelated directory files are untouched. Individual JSON writes remain atomic.

Input manifests now carry explicit `role` values (`source` and `population`).
The loader and assembler validate these roles and reject source/population
swaps or population metadata attached to a non-population denominator. Legacy
mixed-v1 files continue to load through the compatibility splitter, which adds
the new role metadata only in memory.

Generator round-trip coverage now proves deterministic equivalence for AE Table,
AE Worst Grade, Rule-Based, and Categorical SAS generators. The shared
builder-name test is explicitly limited to filename/mechanics coverage rather
than being treated as proof of each Builder schema. The artifact reader also
rejects duplicate JSON object keys instead of accepting the last value.

### Persistence correctness validation — 2026-12-13 luna5.6 high

* Shared artifact and affected Builder/configuration/SAS codegen tests:
  **95 passed**.
* Full Viewer unittest suite: **602 passed, 6 skipped**.
* Failure-injection coverage includes input staging, snapshot staging, commit
  replacement rollback, unrelated-file preservation, and previous-bundle
  restoration.
* Source/population role validation, swap rejection, legacy compatibility,
  required empty snapshot, missing snapshot, run-ID mismatch, and duplicate
  JSON-key tests pass.
* `ruff check clinical_data_viewer tests run.py`: **passed**.
* Changed-file `ruff format --check`: **passed**.
* `python -m compileall -q clinical_data_viewer tests run.py`: **passed**.
* `git diff --check`: **passed**.

No calculation, generator template, persisted business contract, GUI, or
deferred Builder migration was changed. Windows packaging and real clinical
data acceptance remain unverified.

### Rollback restoration hardening — 2026-12-13 luna5.6 high

Rollback now reports restoration failures instead of swallowing them. A
successful rollback restores the previous finals and safely removes consumed
backups. If a previous artifact cannot be restored, its `.bak` file is kept as
recovery material, the affected artifact is named in the raised contract
error, and unrelated directory files remain untouched.

## Remaining Table Builder Persistence Migration Plan — 2026-12-13 luna5.6 high

**Status:** Planning only; production implementation has not started.

### 1. Goal and boundary

Continue the approved config/input/snapshot persistence migration for the
remaining production Builders, in three independently reviewable phases:

1. ordinary PROC MEANS;
2. Baseline Characteristics;
3. Shift Table.

The existing `TableArtifactBundle`, envelope/versioning, `contract_id`,
`run_id`, explicit source/population roles, transactional writer, rollback,
duplicate-key rejection, compatibility assembly, and
`DatasetHandle.configuration_path` remain frozen. This work changes only
persistence ownership and persisted-artifact assembly. It does not change
calculation, statistics, denominators, filters, drill-down behavior, GUI
behavior, or generated SAS/R semantics.

`PROC MEANS` in this plan means the ordinary `clinical_data_viewer/proc_means`
Builder. `proc_means_vertical` is not migrated in this batch and remains
outside scope.

### 2. Current architecture findings

The three remaining configuration writers still emit one mixed JSON mapping:

```text
typed Config + DatasetHandle(s)
        ↓
Python Engine calculates directly against SQLite
        ↓
configuration writer emits one mixed *_config.json
        ↓
DatasetHandle.configuration_path points to that file
```

The Python Engines already consume typed Config objects and DatasetHandles
directly. They must continue to do so. The shared artifact loader is only for
persisted-artifact consumers and replay/validation paths:

```text
config + input + optional/required snapshot
        ↓
shared loader + Builder-specific adapter
        ↓
complete legacy-compatible runtime mapping
        ↓
SAS/R generator, replay, validation, or artifact reader
```

The current contracts were inspected in:

* `proc_means/configuration.py`, `proc_means/engine.py`, and
  `proc_means/result_store.py`;
* `baseline_characteristics/configuration.py`, `baseline_characteristics/engine.py`,
  and `baseline_characteristics/result_store.py`;
* `shift_table/configuration.py`, `shift_table/engine.py`, and
  `shift_table/result_store.py`;
* the three analysis Controllers and their SAS/R generator entry points;
* the existing configuration, Engine, lifecycle, and code-generation tests.

### 3. Shared implementation approach

Extend the frozen shared layer only with narrow Builder registration and
Builder-specific persistence adapters. The shared package may own:

* stable Builder identifier, contract ID, and filename prefix;
* snapshot applicability (`required`, `omitted/not applicable`);
* common envelope, run/contract linkage, role validation, staging, rollback,
  JSON decoding, and sibling discovery;
* common source/population manifest mechanics.

It must not own table statistics or business calculations. Each Builder's
configuration module should map its current complete v1 runtime mapping into:

```text
module adapter
    ├── reusable config payload
    ├── source/population input manifests
    └── runtime snapshot payload, when applicable
```

The adapter must also assemble the same legacy complete mapping for existing
generators. Engines do not call the assembler before calculation and no
generator independently opens the three sibling files.

The implementation should preserve the existing first-batch adapters for AE,
AE Worst Grade, Rule-Based, and Categorical. New registrations must not alter
their artifact shape or snapshot requirements.

### 4. Exact ownership contract

#### 4.1 Ordinary PROC MEANS

`proc_means_config.json` contains reusable business semantics:

* `type` and module business `version`;
* filter text and serialized Filter AST;
* analysis, BY, and CLASS variables;
* selected statistics;
* confidence and alpha/statistical calculation policy;
* missing BY/CLASS behavior, N/NMISS/subject-count semantics;
* decimal-group selection and decimal offsets;
* decimal inference policy, including its runtime-from-filtered-input method;
* rounding/display/output layout;
* reusable SAS/R target semantics except concrete source member identity.

`proc_means_input.json` contains only the concrete source manifest:

* source kind, format, dataset/member identity, source path/directory when
  retained by the existing contract;
* complete source variable metadata (type, label, length, format);
* concrete SAS source member identity.

No `proc_means_snapshot.json` is created. The current PROC MEANS JSON contract
persists decimal inference policy, not resolved decimal values; the actual
decimal bases are written to the result SQLite rows. The runtime-only
`execution_snapshot.sqlite` used for display-encoding reproducibility is a
different result artifact and is not a Table Builder snapshot JSON.

The assembler restores the existing `input` and `variables` mapping and the
SAS source member so current `SasProcMeansGenerator`, `RProcMeansGenerator`,
replay, and validation consumers receive the same complete runtime mapping.

#### 4.2 Baseline Characteristics

`baseline_characteristics_config.json` retains reusable semantics:

* item definitions, item roles, labels, units, configured categorical levels
  and labels, missing-level policy, percent digits, and continuous statistics;
* dataset and population filters plus serialized Filter ASTs;
* subject/treatment/population-treatment variables and Total policy;
* denominator/header-N semantics and duplicate/missing-subject policy;
* calculation, sorting, display, drill-down, output, and SAS target policy;
* concrete source/population member names are removed from targets and moved to
  input manifests.

`baseline_characteristics_input.json` contains separate explicit `source` and
`population` manifests when a population DatasetHandle is used. Each manifest
contains only kind, format, dataset/member identity, path/directory, and full
variable metadata. The population manifest is never merged into source
metadata.

`baseline_characteristics_snapshot.json` is required for a completed run and
contains only the runtime-derived header value:

```json
{
  "runtime_header_n": 3
}
```

`analysis_universe.runtime_header_n` is removed from the persisted config
payload and restored there by the Baseline adapter during assembly. A valid
zero header value is still a present snapshot; a missing required snapshot is
an error. The snapshot never contains result rows, subject IDs, statistics, or
SQLite contents.

#### 4.3 Shift Table

`shift_table_config.json` retains all reusable analysis choices:

* layout mode and variable roles;
* explicitly configured parameter, visit, treatment, and grade levels and
  their labels/order;
* one-way/two-way flag variables and configured values;
* filters and serialized Filter ASTs;
* duplicate confirmation policy, denominator/direction/Total semantics;
* percent/display/layout/drill-down policy and SAS target semantics.

The `ordering.parameters`, `ordering.visits`, `ordering.treatments`, and
`ordering.grade_levels` arrays are configured analysis rules, not snapshots.
They remain in config even though they contain ordered levels.

`shift_table_input.json` contains separate explicit `source` and `population`
manifests with concrete dataset identity, member/path information, and full
variable metadata. The current Builder uses the source as the effective
population when no separate population is selected; the input adapter must
preserve that existing behavior while still marking the manifest role
explicitly.

No `shift_table_snapshot.json` is created unless direct implementation
inspection finds a genuinely runtime-resolved persisted value. Resolved result
rows, counts, subjects, and SQLite contents remain in the existing result
store, not in JSON.

### 5. Runtime and compatibility flow

For each migrated Builder:

```text
Builder selection
    ↓
typed Config + DatasetHandle(s)
    ↓
Python Engine calculation and runtime resolution
    ↓
module adapter splits the complete mapping
    ↓
shared TableArtifactBundle writer
    ↓
config + input + optional/required snapshot
```

For persisted consumers:

```text
configuration_path
    ↓
shared envelope loader
    ↓
Builder adapter validates roles, IDs, and snapshot applicability
    ↓
complete legacy-compatible runtime mapping
    ↓
unchanged SAS/R generator, replay, or validation
```

`DatasetHandle.configuration_path` continues to point to the config sibling.
New readers must use the shared loader/adapter rather than treating the config
envelope as the complete mapping. Existing mixed v1 files remain read-only and
loadable:

* PROC MEANS extracts `input`/`variables`; no snapshot is required;
* Baseline extracts source/population metadata and moves the old
  `analysis_universe.runtime_header_n` into an in-memory snapshot before
  restoring the legacy mapping;
* Shift extracts source/population metadata; all configured ordering remains
  config and no snapshot is synthesized.

Missing required Baseline snapshots, mismatched run/contract IDs, malformed
JSON, role swaps, or builder/contract mismatches must fail clearly. A valid
omitted snapshot for PROC MEANS or Shift must not be treated as an error.

### 6. Phase and commit order

#### Phase 1 — ordinary PROC MEANS

* Register the current `proc_means` Builder identifier and no-snapshot policy.
* Add the narrow PROC MEANS split/assembly adapter.
* Change only the PROC MEANS persistence writer to emit config/input siblings.
* Preserve the ordinary Python Engine, execution overlay, result SQLite, and
  `configuration_path` behavior.
* Add ownership, no-snapshot, legacy-compatibility, runtime-equivalence, and
  SAS/R generator parity tests.

Suggested commit: `migrate PROC MEANS artifact persistence`.

#### Phase 2 — Baseline Characteristics

* Register Baseline with a required completed-run snapshot.
* Move only `runtime_header_n` to the snapshot adapter payload.
* Split source/population `variable_metadata` manifests without changing
  denominator/header calculation.
* Add Baseline assembly, ownership, required-empty/missing-snapshot, lifecycle,
  and SAS generator parity tests.

Suggested commit: `migrate Baseline Characteristics artifact persistence`.

#### Phase 3 — Shift Table

* Register Shift with no snapshot unless implementation evidence proves an
  existing runtime-derived persisted field.
* Split source/population metadata and concrete members while keeping all
  configured ordering and two-way fields in config.
* Add one-way/two-way ownership, no-snapshot, compatibility, lifecycle, and
  SAS generator parity tests.

Suggested commit: `migrate Shift Table artifact persistence`.

#### Phase 4 — cross-Builder verification and documentation

* Run shared artifact, all three Builder, generator, lifecycle, and full Viewer
  regressions.
* Inspect real synthetic result directories and reopen every produced artifact.
* Remove only obsolete single-file writer paths after all in-repository
  consumers use the assembler.
* Update implementation records with exact snapshot applicability and test
  evidence. Do not migrate PROC MEANS Vertical, Baseline extensions, Shift
  variants outside the current Builder, or unrelated Builders.

### 7. Tests and independent oracles

Add focused real-Builder tests; changing only a Builder type on an AE-shaped
fixture is not sufficient.

#### Shared and ownership tests

For every migrated Builder assert independently that:

* config has no physical dataset paths, source/population variable metadata,
  or runtime-derived values;
* input contains only concrete identity/metadata and explicit roles;
* snapshot is absent for PROC MEANS and Shift, and required/present for a
  completed Baseline run even when `runtime_header_n == 0`;
* serialized filters/ASTs and business fields are unchanged;
* source and population metadata cannot be swapped silently;
* old mixed v1 JSON assembles to the same complete runtime mapping.

#### PROC MEANS tests

* real config/input round-trip with no snapshot file;
* decimal inference policy remains config and resolved row decimal bases remain
  in SQLite only;
* SAS and R output from the assembled new bundle equals output from the legacy
  complete mapping (byte-identical for deterministic fixtures);
* result `configuration_path` points to `proc_means_config.json` and sibling
  discovery works after reopen.

#### Baseline tests

* real categorical and continuous item ownership round-trip;
* source/population manifest isolation;
* `runtime_header_n` exists only in snapshot on disk and is restored in memory;
* zero header N is a valid present snapshot, while a missing snapshot fails;
* denominator/header-N and result SQLite behavior remain unchanged;
* assembled SAS output equals the legacy mapping output.

#### Shift tests

* real one-way and two-way contracts round-trip;
* parameters, visits, treatments, and grades remain config;
* source/population roles and fallback population behavior remain isolated;
* no meaningless snapshot file is produced;
* duplicate/Total/direction semantics and result SQLite behavior remain
  unchanged;
* assembled SAS output equals the legacy mapping output.

#### Lifecycle and compatibility tests

* Engine failure, cancellation, stale-result discard, and result close clean
  sibling artifacts through the existing TempManager lifecycle;
* old mixed single-file fixtures remain readable without rewriting;
* new artifacts reopen after the result directory is retained;
* no Engine opens split files before calculation and no Generator opens them
  independently.

### 8. Validation and acceptance criteria

Run after each phase, then again at Phase 4:

1. shared `tests/test_table_artifacts.py`;
2. the Builder configuration, Engine, lifecycle, and generator tests;
3. `ruff check clinical_data_viewer tests run.py`;
4. changed-file `ruff format --check`;
5. `python -m compileall -q clinical_data_viewer tests run.py`;
6. `python -m unittest discover -s tests -v`;
7. `git diff --check`;
8. synthetic result-directory reopen and assembled-runtime comparison.

Acceptance requires:

* PROC MEANS writes config/input only and no snapshot JSON;
* Baseline writes config/input plus a required runtime-header snapshot;
* Shift writes config/input only unless an existing runtime state is proven;
* all config/input/snapshot envelopes share valid Builder, contract, and run
  IDs and explicit source/population roles;
* assembled mappings preserve current generator inputs and output semantics;
* existing mixed v1 files remain readable;
* Engines continue to use typed Config + DatasetHandle directly;
* no statistics, denominator, filter, drill-down, GUI, or SAS/R behavior
  changes;
* no additional Builder is migrated in these phases;
* Windows packaging and real clinical-data acceptance are reported separately
  and claimed only if actually executed.

### 9. Risks, blockers, and claim boundary

The main implementation risk is that the current shared assembler assumes the
first-batch `variables` key and denominator-nested population layout, while
Baseline and Shift use `variable_metadata` and top-level population blocks.
This is not a reason to redesign the shared persistence architecture; it is a
reason to add narrow Builder adapters and test their exact legacy mappings.

The current code inspection found no calculation blocker. Before implementation
starts, verify whether any external workflow reads these three config paths as
raw JSON instead of using an in-repository generator/adapter. If one exists,
provide an explicit assembled-runtime export or migration note rather than
silently breaking it.

This plan does not claim implementation, test passage, Windows packaging,
real-data validation, or generator equivalence until those checks are executed
in the corresponding phase.

### Remaining migration contract refinements — 2026-12-13 luna5.6 high

#### Baseline `runtime_header_n` lifecycle

`build_baseline_characteristics_configuration(...)` remains valid as an
in-memory generator contract before the Python Engine runs. In that path,
`runtime_header_n=None` means that no completed runtime header exists; it is
not an error and it must not require a persisted snapshot before direct SAS
code generation can proceed.

The Baseline persisted-result adapter/writer has a stricter boundary. After a
successful `BaselineCharacteristicsEngine.run(...)`, the artifact bundle
represents a completed run, so `runtime_header_n=None` is invalid and must
raise an explicit persistence/artifact contract error. `runtime_header_n=0`
is a valid completed value and must be persisted in the required snapshot as
`0`; it is not equivalent to a missing value. The loader and adapter must
continue to distinguish: pre-run in-memory `None`, a completed run with zero,
and a completed run whose required runtime state is missing. The shared
artifact layer must not infer Builder completion globally from nullable
payload values.

#### Exact legacy PROC MEANS runtime mapping

The PROC MEANS input artifact may contain persistence-only manifest metadata,
including an explicit role, kind, or other fields needed for artifact
validation. The PROC MEANS adapter must remove those persistence-only fields
when assembling the legacy runtime mapping. It must reconstruct the existing
input shape exactly (for example `format`, `dataset`, `source_path`, and
`source_directory`, plus only fields that already existed in the old contract)
and preserve the existing variables, filters, targets, and business fields.

The same boundary applies to Baseline and Shift: a richer persisted manifest
may be necessary for artifact mechanics, but manifest metadata must never leak
into a legacy runtime or generator mapping unless that field was already part
of the consumer contract. The invariant is:

```text
legacy complete mapping
    == new config + input[/snapshot]
       -> adapter assembly
       -> legacy-compatible complete mapping
```

#### Shift fallback role identity

When no separate population `DatasetHandle` is selected, the existing Shift
behavior `population_source = population or source` remains authoritative.
Consequently, a valid new input bundle may contain both:

```text
source role      -> dataset X
population role  -> dataset X
```

with the same concrete dataset identity. These are distinct business roles,
not a requirement that two physically different datasets exist. The adapter
must preserve both explicit roles even when they point to the same source, and
the migration tests must cover this fallback case rather than treating it as
a role collision.

### Implementation record — 2026-12-13 luna5.6 high

The remaining migration phases are implemented for ordinary PROC MEANS,
Baseline Characteristics, and Shift Table.

* PROC MEANS now writes `proc_means_config.json` and
  `proc_means_input.json`. Its configured decimal inference policy remains in
  config, resolved decimal bases remain result SQLite state, and no
  `proc_means_snapshot.json` is invented.
* Baseline Characteristics now writes config/input plus a required
  `baseline_characteristics_snapshot.json` for completed Engine results. The
  snapshot stores the runtime-derived `runtime_header_n`; pre-run in-memory
  `None` remains valid, completed `0` is valid, and completed `None` is rejected
  at the persistence boundary.
* Shift Table now writes config/input without a snapshot. Its source and
  population manifests remain independently role-bound, including the existing
  `population or source` same-dataset fallback.
* The shared assembly layer was extended only with narrow Builder registration
  and legacy-shape adapters. It reconstructs the exact existing runtime
  mappings for generators and consumers; persistence-only manifest metadata is
  not exposed in those mappings.

Validation completed for this implementation includes focused migration,
configuration, artifact, and generator tests; the full Viewer unittest suite;
Ruff, format, compileall, and `git diff --check`. Windows packaging, Windows
11 acceptance, real clinical-data validation, and large-dataset performance
validation were not run. No additional Builder migration was started.

### Stale non-applicable snapshot cleanup — 2026-12-13 luna5.6 high

The shared bundle commit now retires only the matching stale snapshot sibling
for Builders whose snapshot contract is not applicable: PROC MEANS and Shift
Table. Retirement is part of the existing transactional commit. A failed
replacement restores the stale file through rollback, while required-snapshot
Builders and unrelated files remain unchanged.

Focused artifact tests and the full Viewer suite pass after this hardening;
Windows packaging, Windows 11 acceptance, real clinical-data validation, and
large-dataset performance validation remain unrun.
