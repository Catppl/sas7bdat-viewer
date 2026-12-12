# Rule-Based Table Drill-down Scope Consistency Plan

**Status:** Review complete; implementation not started.

**Date:** 2026-12-12

**Owner:** SASDataViewer analysis modules

## 1. Goal

Make Rule-Based Table calculation and Drill-down use one module-specific semantic
description of the source-row universe for each rule cell, while preserving all
current Rule-Based business definitions. The implementation must also make the
calculation, treatment resolution, denominator selection, and Drill-down honor
the same Viewer display-encoding effective values.

The user-visible result is that a Rule-Based cell and its Records/Subjects/
Denominator Drill-down refer to the same rows and treatment labels that were used
to calculate the table, including a character column corrected by a display
encoding override.

This is a targeted runtime consistency change. It is not a statistics redesign,
a persisted configuration migration, or a global filter architecture rewrite.

## 2. Current architecture and review findings

### 2.1 Current data flow

```text
RuleBasedController._rule_based_context()
    -> FilterEngine.compiled Dataset Filter / Row Filters / Population Filter
    -> RuleBasedConfig (runtime and persisted v1 configuration)

run_rule_based()
    -> RuleBasedEngine.resolve_treatment_levels()
    -> RuleBasedEngine._denominator()
    -> RuleBasedEngine._numerator() for each row
    -> RuleBasedResultWriter + rule_based_cell_map + rule_based_config.json

cell click
    -> lookup_cell()
    -> build_cell_filter() or build_population_cell_filter()
    -> CategoricalQueryBuilder.run()
    -> temporary Query result
```

The Engine and the Drill-down builder both query cached SQLite columns directly.
`CategoricalQueryBuilder` then materializes selected raw columns into another
temporary dataset. `RuleBasedResultContext` currently stores only:

```text
source DatasetHandle
population DatasetHandle | None
RuleBasedConfig
```

It does not store the effective-value interpretation used by the completed run.

### 2.2 Confirmed Engine/Drill-down duplication

The following conditions are independently assembled in the Engine and in
`rule_based.drilldown`:

| Semantic condition | Engine path | Drill-down path | Review result |
|---|---|---|---|
| Source Dataset Filter | `_combined_filter()` in treatment-level and numerator paths; `_denominator()` for source denominators | `build_cell_filter()` | Same raw SQL today, duplicated source |
| Row Filter | `_combined_filter()` and `_check_missing_treatments()` | `build_cell_filter()` for numerator only | Same raw SQL today; denominator intentionally excludes row filter |
| Treatment equality | `GROUP BY` / treatment checks in Engine | `_exact_clause()` in `build_cell_filter()` | Same raw value today, duplicated |
| Nonmissing treatment validation | `_check_missing_treatments()` | Run is already blocked before a cell can be drilled down | Separate implementation boundary |
| Same-universe denominator | Dataset Filter + treatment + nonmissing subject in Engine | Dataset Filter + treatment, then subject mode in `CategoricalQueryBuilder` | Equivalent for valid data, split across modules |
| Nonmissing denominator | Dataset Filter + analysis nonmissing + treatment + nonmissing subject | `build_cell_filter()` adds analysis nonmissing; QueryBuilder adds subject condition in denominator mode | Equivalent for valid data, split across modules |
| Population denominator | Population Filter + population treatment + nonmissing subject in Engine | `build_population_cell_filter()` + QueryBuilder subject mode | Equivalent for raw values, split across modules |
| Total | Engine recomputes distinct subject count without treatment equality | `treatment=None` omits treatment equality; QueryBuilder materializes selected mode | Equivalent for current raw semantics |
| Subject counting | `count(DISTINCT USUBJID)` and explicit nonmissing subject | QueryBuilder adds nonmissing subject and groups by subject for Subjects/Denominator | Deliberately split by output mode |

The current paths are therefore mostly equivalent for ordinary raw-cache data,
but they do not have a single semantic source. A future edit to one path can
change the Engine result without changing the Drill-down rows, or vice versa.

`CategoricalQueryBuilder` contributes materialization semantics that are not in
the Rule-Based builders: Records returns source rows in source-row order;
Subjects and Denominator add the nonmissing subject predicate, group to one row
per subject, and order the result. That behavior must remain a materialization
concern, not become a second Rule-Based business-scope source.

Treatment-level resolution uses the raw source Dataset Filter + each Row Filter,
and for a population denominator the raw Population Filter + population
treatment. This is the same raw universe that the cell filters use, but it is
resolved separately and merged across rows. The implementation must keep this
ordering and union behavior unchanged.

### 2.3 Display-encoding review

Viewer browsing/filtering can use `DataStore._display_expression()` and
`DataStore._filter_with_display_encodings()`. These expressions join
`display_encoding_overrides` by `(_source_row, variable)` and fall back to the
raw cached column. The override table is created and changed by
`sas_reader.py`; the SAS source file and normal raw cache are not changed.

Rule-Based currently does not receive `DatasetTab.display_encodings` in
`RuleBasedController.run_rule_based()`, does not pass an encoding context to
`RuleBasedEngine.run()`, and does not pass one to `CategoricalQueryBuilder.run()`.
Every Engine query and every Drill-down query therefore compares raw SQLite
columns.

The following are confirmed current correctness gaps:

* **Dataset Filter: confirmed.** A read-only synthetic probe created a raw
  `PARAMCD=corrupt` row and an override value `PARAMCD=日本語`. Viewer
  `DataStore.query_page(..., display_encodings={"PARAMCD": "UTF-8"})` returned
  one effective row for `PARAMCD = "日本語"`, while the current Rule-Based
  Engine returned a zero total and no treatment cell for the same compiled
  filter.
* **Row Filter: confirmed.** With an empty Dataset Filter and a Row Filter
  `PARAMCD = "日本語"`, the same raw/override fixture produced zero Rule-Based
  rows even though the effective Viewer value matched.
* **Treatment: confirmed by code path and probe.** Treatment levels,
  missing-treatment checks, grouping, cell-map keys, and Drill-down equality all
  read the raw treatment column. A raw `TRT=raw-trt` with an effective override
  `TRT=Placebo` produced a cell map containing `"raw-trt"`, not `"Placebo"`.
* **Population Filter / Population Treatment: confirmed by code path.** The
  population path uses only `population_filter.sql` and raw population columns;
  no population tab encoding state is passed. A source overlay must never be
  applied to the population handle, so this requires a separately bound
  population execution context.

This is not a missing-USUBJID redesign. For this plan, valid Rule-Based analysis
data is assumed to have nonmissing `USUBJID`; the existing distinct-subject and
subject-missing behavior remains the business contract.

### 2.4 Result and reload lifecycle

On completion, the controller retains the source and optional population
temporary directories and stores their `DatasetHandle` objects in
`RuleBasedResultContext`. Reloading a source tab replaces the live tab handle,
clears that tab's mutable display-encoding selections, and does not redirect the
old result context. The old source/population directories remain retained until
the result tab is closed.

This means the future effective-value state must be bound to the handles used for
the completed result. It must not read the current live tab's mutable encoding
state when an old result is drilled down.

### 2.5 Code generation boundary

`rule_based/configuration.py` serializes the approved Rule-Based configuration v1
and the SAS generator consumes that persisted contract. The review found no
reason to change the JSON schema, Filter AST, SAS templates, or SAS generator for
this runtime problem. Existing Rule-Based code-generation regression tests remain
a gate, but code generation is outside the implementation phases below.

## 3. Scope and non-scope

### In scope

* One Rule-Based-specific semantic source-row scope used by Engine and
  Drill-down builders.
* Parity for Dataset Filter, Row Filter, treatment, all three denominator modes,
  Total, treatment-level resolution, and existing subject/record materialization
  semantics.
* Effective display-encoding execution for source and population handles,
  including treatment and filter variables.
* A result-owned, runtime-only execution snapshot sufficient to reproduce the
  completed run and old-result Drill-down.
* Effective-value materialization in temporary Drill-down Query results where an
  active override applies.
* Focused semantic, encoding, lifecycle, controller, and regression tests.

### Explicitly out of scope

* Changing distinct `USUBJID` counting, denominator definitions, treatment order,
  Total recomputation, percent calculation, rounding, or zero-denominator display.
* Treating theoretical missing `USUBJID` rows as a new business rule.
* Replacing the global `FilterEngine`, WHERE parser, or Filter AST.
* Importing AE or PROC MEANS condition modules, or creating a universal analysis
  AST.
* Changing persisted Rule-Based configuration JSON v1.
* Changing SAS/R generators or templates.
* Adding Drill-down WHERE provenance in the first two phases. This can be a later
  optional phase because the current Rule-Based Query Tab has no executable WHERE
  provenance contract.
* Copying an entire source or population dataset into Python or a new full-cache
  representation.

## 4. Recommended architecture

### 4.1 Options considered

**A — Shared SQL helper only.** Extract common filter assembly functions and let
the Engine and Drill-down continue to pass SQL tuples around. This is the smallest
change, but it leaves semantic state implicit and makes effective-value and
denominator scope harder to validate.

**B — Rule-Based-specific immutable scope model (recommended).** Build a small
module-owned semantic object for a cell/source-row universe. The Engine uses it to
render calculation predicates and the Drill-down uses the same object to render
its source-row predicate. Categorical projection/materialization remains a
downstream concern. This gives a single business source without cross-module
dependencies.

**C — Global universal analysis AST.** Extract AE, PROC MEANS, and Rule-Based
predicates into a shared framework. This is premature: their derived scopes,
statistics, Query Tab contracts, and execution snapshots differ. It would expand
the change far beyond this correctness issue.

Choose **B**. A few immutable predicate shapes may resemble AE/PROC MEANS, but
Rule-Based must own its model and must not import `ae_table.conditions` or
`proc_means` modules.

### 4.2 Rule-Based scope contract

The exact class names may follow repository conventions, but the neutral shared
object must be named `RuleBasedScope` (or `RuleBasedCellScope` only if a concrete
module naming conflict is discovered). It must remain equivalent to:

```text
RuleBasedScope
    target: source | population
    target_filter: SourceFilter
    row_filter: SourceFilter | None
    treatment_predicate:
        Equals(VariableRef, value)
        | Missing(VariableRef)
        | None
    analysis_nonmissing: NotMissing(VariableRef) | None
```

`SourceFilter` is an opaque semantic leaf carrying the already compiled
`CompiledFilter(sql, parameters)` and its original text. The model may use a
small immutable `And`/`Equals`/`NotMissing` representation, but it must not parse
SQL back into a new AST or create a second FilterEngine.

`RuleBasedScope` answers only: **which source rows belong to this Rule-Based
business universe?** It contains no Records/Subjects/Denominator projection
choice and no UI-oriented materialization mode.

`target_filter` is deliberately target-neutral: when `target=source` it carries
the Dataset Filter; when `target=population` it carries the Population Filter.
Source and population execution snapshots remain independent.

`treatment_predicate=None` means **no treatment restriction**. Treatment-level
resolution and Total both use this state where their corresponding scope does
not restrict treatment. A normal cell uses `Equals(VariableRef, value)`.
Missing-treatment validation uses explicit `Missing(VariableRef)`, including the
existing project semantics for SQL NULL and blank character values;
`Equals(variable, None)` must not be used as an undocumented missing-value
encoding.

The implementation mapping is frozen as follows:

| Consumer | Target | `target_filter` | `row_filter` | `treatment_predicate` | `analysis_nonmissing` |
|---|---|---|---|---|---|
| Numerator | source | Dataset Filter | Row Filter | optional `Equals` | none |
| Same-universe denominator | source | Dataset Filter | none | optional `Equals` | none |
| Nonmissing denominator | source | Dataset Filter | none | optional `Equals` | `NotMissing(analysis)` |
| Population denominator | population | Population Filter | none | optional population `Equals` | none |
| Total | corresponding target | corresponding filter | corresponding scope | none | corresponding scope |
| Treatment-level resolution | source/population | applicable filter | applicable row scope | `None` | none |
| Source missing-treatment validation | source | Dataset Filter | Row Filter | `Missing(source treatment)` | none |
| Population missing-treatment validation | population | Population Filter | none | `Missing(population treatment)` | none |

The Total row is the corresponding numerator or denominator scope with treatment
equality removed; it is not a separate business universe.

The boundary is:

```text
RuleBasedScope
    ↓
effective-value execution adapter
    ↓
matching source rows
    ↓
projection / materialization
    ├── source records
    └── distinct subjects / denominator subjects
```

`RuleBasedEngine` owns aggregation semantics: it applies the scope, then performs
`COUNT(DISTINCT USUBJID)`, `GROUP BY treatment`, Total recomputation, and the
existing percentage calculation. The Drill-down chooses Records or Subjects only
after the matching rows have been selected. `CategoricalQueryBuilder` remains a
materializer and may add its existing subject projection constraints (such as
nonmissing subject and distinct grouping), but it does not invent another
Rule-Based business scope.

The scope builder must encode the current scopes exactly:

* numerator: source Dataset Filter + Row Filter + optional treatment;
* same-universe denominator: source Dataset Filter + optional treatment;
* nonmissing denominator: source Dataset Filter + `analysis` nonmissing +
  optional treatment;
* population denominator: population Filter + optional population treatment;
* Total: the corresponding scope without a treatment equality;
* treatment-level resolution: the applicable Dataset/Population scope with no
  treatment predicate;
* missing-treatment validation: source Dataset Filter + Row Filter +
  `Missing(source treatment)`;
* population missing-treatment validation: population Filter +
  `Missing(population treatment)`;
* subject projection: existing Categorical materialization adds the nonmissing
  subject and distinct-subject grouping, without changing the Engine's count
  definition.

The Engine's treatment-level resolution and missing-treatment checks must consume
the same scope builder for each row and for the population scope. This preserves
the current union/order behavior while removing independent condition assembly;
there must be no separate handwritten missing-treatment SQL path.

### 4.3 Effective-value execution adapter

Display encoding is an execution adapter, not a Boolean condition node. The
planned boundary is:

```text
RuleBasedScope
        ↓
raw semantic predicate / CompiledFilter
        ↓
result-owned execution snapshot adapter
        ↓
effective source-row predicate
        ↓
Engine calculation, treatment resolution/checks, or Drill-down row selection
```

The adapter may use the existing overlay expression pattern or a narrow equivalent
that joins `display_encoding_overrides` by `_source_row` and variable. It must
preserve bound parameters and quote identifiers through existing utilities. It
must apply equally to `Equals`, explicit `Missing`, `NotMissing`, and compiled
filters; it must not put encoding names or patient values into the semantic scope
model.

### 4.4 Result-owned execution snapshot

When effective-value support is implemented, each completed result owns a
runtime-only snapshot sufficient to freeze effective interpretation for its
source handle and, for a population denominator, its population handle. The
minimum conceptual contract is:

```text
RuleBasedResultContext
    source DatasetHandle
    population DatasetHandle | None
    config RuleBasedConfig
    source_execution_snapshot
    population_execution_snapshot | None
```

The snapshot must freeze effective values, not merely a variable-to-encoding map.
It may contain only the necessary row identity, overridden variable, and decoded
effective value for active overrides. It is an execution artifact, not a
RuleBasedScope AST, not persisted JSON, and not a resolved subject set. It must be
bound to the exact DatasetHandle/source cache used by the result.

Source and population snapshots are isolated; applying a source snapshot to a
population handle, or vice versa, is an explicit error.

### 4.5 Drill-down materialization

`CategoricalQueryBuilder` should receive the target execution snapshot through a
narrow adapter boundary. It must continue streaming selected rows from SQLite and
must materialize effective values only for active overridden variables. All other
columns remain raw cached values. This is required so a future effective predicate
does not select a row whose Query result still contains the old raw value.

The source SAS file and raw source/population SQLite caches remain unchanged.
Records, Subjects, and Denominator output modes, row order, schema, and temporary
result lifecycle remain unchanged apart from effective values in overridden
columns.

## 5. UI behavior

Phase A must not change the existing Rule-Based Builder, result table, drill-down
dialog, or Records/Subjects/Denominator choices. It only changes the internal
scope source.

Phase B must make the temporary Drill-down Query result show the same effective
character/treatment values that participated in the completed calculation. No
new WHERE/provenance panel is required in Phase A or B. If a future Phase C adds
provenance, it must be read-only and must not imply that the current raw source
file was modified.

Errors must remain actionable: missing or mismatched source/population snapshot,
missing override table, unsupported variable metadata, or an effective-value
query failure must be reported as a Drill-down/Rule-Based error; the application
must not silently run an unfiltered query.

## 6. Data and state changes

* Runtime `RuleBasedResultContext` gains source/population execution snapshot
  references only in Phase B.
* Snapshot artifacts live under the existing temporary-result lifecycle and are
  removed on successful result close, failed run, cancellation, stale/discarded
  result, and result-tab close.
* `rule_based_config.json` v1 remains unchanged and contains no runtime overlay or
  encoding values.
* `RuleBasedResultWriter` schema and the existing `rule_based_cell_map` contract
  remain unchanged unless a narrowly justified runtime handle is needed; no
  patient-level subject set is persisted in the scope or configuration.
* Source and population raw caches remain read-only from the Rule-Based feature's
  perspective.

## 7. Error and edge-case contract

The implementation must explicitly handle:

* empty Dataset/Row/Population filters;
* character and numeric treatment values, including quoted text and Unicode;
* missing character/numeric analysis values for nonmissing denominators;
* missing treatment validation before a run;
* source-only denominators and population denominators with different treatment
  variable names;
* no active display override (zero additional semantic work and unchanged output);
* an override on a variable not present in the target metadata;
* source/population snapshot identity mismatch;
* empty effective result sets;
* source tab reload after a result is complete;
* source encoding override changed or cleared after Run;
* cancellation/failure before snapshot completion and stale result disposal;
* valid data with nonmissing `USUBJID` as the stated business precondition.

No exception may fall back to an unfiltered calculation or Drill-down.

## 8. Files and modules likely affected during implementation

This review changed none of these files. The future implementation should remain
focused on:

### Core Rule-Based runtime

* `clinical_data_viewer/rule_based/scope.py` (or an equivalent existing Rule-Based
  module) — immutable semantic scope and builders.
* `clinical_data_viewer/rule_based/engine.py` — consume the shared semantic scope
  for treatment resolution, checks, numerator, denominator, and Total.
* `clinical_data_viewer/rule_based/drilldown.py` — replace parallel SQL assembly
  with the same scope builder and target/snapshot adapter.
* `clinical_data_viewer/rule_based/result_store.py` — preserve current result
  schema and attach runtime snapshot lifecycle only if required.
* `clinical_data_viewer/controllers/analysis/rule_based.py` — capture source and
  population execution state once per completed result and pass it to the Engine
  and QueryBuilder.

### Existing execution infrastructure

* `clinical_data_viewer/categorical/drilldown.py` — add only the narrow effective
  value/materialization boundary required by Rule-Based; do not redesign generic
  categorical semantics.
* `clinical_data_viewer/data_store.py` / `sas_reader.py` — reuse existing display
  overlay behavior or add the smallest adapter support; raw cache behavior remains
  unchanged.
* `clinical_data_viewer/ui/dataset_tab.py` — only if lifecycle hooks are required;
  reload must continue clearing mutable tab encoding state.

### Tests and documentation

* `tests/test_rule_based.py` — Engine, scope, and semantic parity tests.
* Rule-Based controller/lifecycle tests — one context/snapshot per result and
  cleanup/reload behavior.
* Categorical/DataStore display-encoding fixtures — effective materialization and
  source/population isolation.
* Existing Rule-Based configuration and SAS codegen tests — regression gate only;
  persisted contract must remain unchanged.

## 9. Testing strategy

Tests must use independent expected values. A renderer must not be used as the
oracle for another renderer.

### Phase A scope-builder tests

Construct scopes directly and assert semantic structure for:

* numerator Dataset Filter + Row Filter + treatment;
* same-universe denominator;
* nonmissing denominator;
* population denominator and alternate population treatment variable;
* Total without treatment equality;
* no treatment restriction (`treatment_predicate=None`) for treatment-level
  resolution and Total where applicable;
* source missing-treatment validation with `Missing(Treatment)`;
* population missing-treatment validation with `Missing(Population Treatment)`;
* empty filters;
* numeric and character treatment values, quoted values, and Unicode;
* character blank/NULL and numeric NULL missing semantics.

### Phase A parity tests

For synthetic source/population SQLite fixtures, independently assert that:

* The pre-aggregation row predicate used by the Engine numerator selects the same
  source-row universe as Numerator Records Drill-down.
* Applying the existing nonmissing-`USUBJID` distinct-subject aggregation to that
  same numerator row universe produces the same subjects as Numerator Subjects
  Drill-down.
* The same-universe denominator row predicate selects the same source-row
  universe used by Denominator Subjects Drill-down, and the existing distinct
  subject aggregation remains equal.
* The nonmissing denominator row predicate includes analysis nonmissing and its
  distinct-subject materialization agrees with Denominator Subjects Drill-down.
* population denominator uses only Population Filter/Population Treatment;
* Total continues to recompute distinct subjects.

The tests must not treat missing `USUBJID` as a new redesign target.

### Phase B encoding tests

Use a controlled raw/override fixture and verify all of the following:

1. Dataset Filter raw corrupted value vs effective Japanese value.
2. Row Filter raw corrupted value vs effective Japanese value.
3. Treatment override: effective treatment level, Engine grouping, cell map, and
   Drill-down treatment selection all agree.
4. Population Filter and Population Treatment override are bound to the
   population snapshot, while source filtering remains source-bound.
5. Mixed source/population overrides never cross-apply.
6. An effective override that turns a raw blank/corrupt treatment into a
   nonmissing value is recognized by missing-treatment validation.
7. Effective missing checks preserve character blank/NULL and numeric NULL
   semantics; they do not encode missingness as `Equals(variable, None)`.
8. No active override follows the current behavior without extra transformation.
9. Query result materializes effective overridden values and raw values for
   non-overridden columns.

### Lifecycle and controller tests

* Run creates one source snapshot and, when applicable, one population snapshot.
* Every cell click consumes the same result-owned snapshots.
* Changing or clearing a live tab's display encoding after Run does not change an
  old result's Drill-down.
* Reloading a source tab leaves an old result attached to its retained old
  DatasetHandle and snapshot.
* Failed, cancelled, stale/discarded, and closed results clean snapshot artifacts.
* Snapshot identity mismatch fails explicitly.
* The Controller does not call separate scope builders for calculation and
  Drill-down.
* No handwritten Engine-only missing-treatment SQL path remains outside the
  RuleBasedScope builder.

### Regression gates

Run existing Rule-Based Engine, Drill-down, controller lifecycle, FilterEngine,
DataStore/display-encoding, configuration JSON, and SAS codegen tests. Existing
statistics, treatment ordering, Total, percent, rounding, and codegen fixtures
must remain unchanged.

## 10. Validation strategy

After implementation, execute in order:

1. scope-builder and renderer tests;
2. Rule-Based Engine/Drill-down semantic parity tests;
3. encoding and source/population isolation tests;
4. controller and snapshot lifecycle tests;
5. existing Rule-Based configuration and SAS codegen regression tests;
6. affected Viewer test suite and full offscreen regression;
7. Ruff, format check, compileall, and `git diff --check`;
8. a synthetic UI flow covering numerator Records, numerator Subjects, each
   denominator mode, Total, and an effective-encoding override;
9. Windows 11 acceptance only if it is actually executed.

The final report must distinguish code implemented, focused tests, full regression,
synthetic UI validation, real clinical-data validation, and Windows acceptance.

## 11. Performance and observability

* No active override path must remain essentially unchanged.
* Effective filtering and materialization must remain SQLite-based and streamed;
  no full source/population dataset may be loaded into Python.
* Any runtime overlay must contain only active overridden variables, source-row
  identity, and effective values, with an index supporting row/variable lookup.
* Large Drill-down row counts, mixed overridden/non-overridden columns, and the
  no-override fast path require query-plan or timing review.
* Progress messages should retain the existing Rule-Based stages and identify
  snapshot creation/materialization failures without exposing patient values or
  credentials.

## 12. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Engine and Drill-down still diverge | One Rule-Based scope builder is required for all scopes; parity tests use independent row or subject oracles. |
| Source overlay is applied to population | Snapshot carries DatasetHandle identity; mismatch is an explicit error; separate population tests. |
| Effective filter selects rows but Query result shows raw value | Materialize effective values in selected temporary Query rows. |
| Mutable tab encoding changes old results | Result-owned runtime snapshot bound to retained old handle; lifecycle cleanup tests. |
| Statistics change accidentally | Preserve current counting, ordering, Total, rounding, and JSON/SAS contracts; existing tests are gates. |
| Generic Categorical behavior regresses | Add a narrow Rule-Based adapter; keep generic Records/Subjects semantics and test existing categorical paths. |
| Scope expands into global AST work | Rule-Based owns its small model; no imports from AE/PROC MEANS and no global framework. |
| Snapshot artifacts leak | Cover success, failure, cancellation, stale/discard, and result-close cleanup. |

## 13. Implementation order

### Phase A — semantic scope consistency

1. Freeze the Rule-BasedScope contract and mapping table, including explicit
   `Missing(VariableRef)` treatment predicates.
2. Add immutable Rule-Based scope types/builders without changing persisted
   configuration.
3. Route Engine treatment resolution, missing-treatment checks, numerator,
   denominator, and Total scope construction through that builder.
4. Route Rule-Based Drill-down filters through the same builder while preserving
   Categorical Records/Subjects materialization.
5. Add scope, parity, controller, and no-override regression tests.
6. Run affected and full regression gates.

Phase A must not claim to fix display encoding; it must only avoid making the
current no-override behavior worse.

### Phase B — effective-value execution consistency

1. Define the smallest result-owned source/population execution snapshot.
2. Capture it at Run time and bind it to the exact retained DatasetHandle.
3. Adapt shared semantic predicates to effective-value SQLite expressions without
   rebuilding FilterEngine.
4. Apply the same snapshot to Engine calculation, treatment resolution,
   missing-treatment checks, source/population denominators, and Drill-down
   selection.
5. Materialize effective values into selected temporary Drill-down results.
6. Add encoding, mutation, reload, identity, cleanup, and performance tests.
7. Run all regression and validation gates.

### Optional Phase C — provenance

Only after A/B are stable, consider a read-only Rule-Based Drill-down scope/
provenance display. It must not be used as a reason to alter the executable
calculation contract or persisted configuration.

## 14. Acceptance criteria

### Review/implementation contract

- [ ] Engine and Drill-down use one Rule-Based-specific `RuleBasedScope` source.
- [ ] `RuleBasedScope` uses target-neutral `target_filter`; source maps it to the
      Dataset Filter and population maps it to the Population Filter.
- [ ] Dataset Filter, Row Filter, treatment, same-universe, nonmissing, population,
      Total, treatment-level resolution, and missing-treatment scopes are explicitly
      mapped and unchanged.
- [ ] `treatment_predicate=None` represents no treatment restriction and is used
      by treatment-level resolution and Total where applicable.
- [ ] Normal treatment cells use `Equals(VariableRef, value)`.
- [ ] Source missing-treatment validation uses `Missing(source treatment)` and
      population missing-treatment validation uses `Missing(population treatment)`.
- [ ] Character blank/NULL and numeric NULL missing semantics remain explicit and
      are not represented by `Equals(variable, None)`.
- [ ] Engine missing-treatment validation has no separate handwritten SQL path
      outside the `RuleBasedScope` builder.
- [ ] Treatment-level resolution and missing-treatment validation use the same
      source/population scope semantics as cell Drill-down.
- [ ] `CategoricalQueryBuilder` remains a materializer, not a second Rule-Based
      business-scope source.
- [ ] No AE/PROC MEANS condition import and no global universal AST are introduced.
- [ ] Persisted Rule-Based configuration JSON v1 is unchanged.

### Effective-value behavior

- [ ] Dataset Filter and Row Filter use Viewer effective values when overrides are
      active.
- [ ] Treatment level resolution, missing-treatment validation, treatment grouping,
      denominator treatment, and cell Drill-down use the same effective treatment
      values.
- [ ] The effective-value adapter applies consistently to Equals, Missing,
      NotMissing, and compiled target filters.
- [ ] Source and population effective-value semantics are isolated by DatasetHandle.
- [ ] A variable-to-encoding mapping alone is not treated as the execution snapshot.
- [ ] Completed results retain the effective-value interpretation used by the Run.
- [ ] Changing or clearing live tab encodings cannot change old-result Drill-down.
- [ ] Source reload does not redirect old results to a new handle.
- [ ] Selected Query rows materialize effective values only for active override
      variables; non-overridden values and schema remain unchanged.

### Lifecycle and safety

- [ ] Snapshot artifacts are cleaned on success/close, failure, cancellation,
      stale/discarded result, and identity mismatch.
- [ ] No unfiltered fallback occurs after scope or snapshot errors.
- [ ] Raw SAS files and raw SQLite caches remain unchanged.
- [ ] Missing `USUBJID` is not used to expand the business scope.

### Verification

- [ ] Independent semantic parity tests pass for Records, Subjects, all denominator
      modes, and Total.
- [ ] Encoding regression tests pass for source, row, treatment, and population
      overrides, including post-run mutation and reload.
- [ ] Existing Rule-Based configuration/SAS codegen and Viewer regression tests pass.
- [ ] Performance review confirms no full dataset copy and acceptable no-override
      overhead.
- [ ] Windows acceptance is claimed only if actually executed.

## 15. Open questions / implementation checkpoints

* Select the narrowest existing temporary-directory mechanism for snapshot cleanup;
  do not invent a second lifecycle manager.
* Confirm whether effective-value materialization can be added to
  `CategoricalQueryBuilder` through an optional adapter without changing existing
  categorical callers.
* During implementation, verify that the overlay table is available for every
  supported source format and fail explicitly when it is not.
* If a deviation from this frozen plan is required by real code, record it in
  `docs/decisions.md` and `docs/updates.md` before expanding scope.

## 16. Plan confidence

**High for current findings.** The review directly inspected the Rule-Based Engine,
Drill-down builder, Controller, result context, Categorical QueryBuilder, DataStore,
SAS reader, DatasetTab lifecycle, Rule-Based tests, configuration tests, and SAS
codegen fixtures. Read-only synthetic probes reproduced the Dataset Filter, Row
Filter, and treatment display-encoding mismatches.

**Implementation assumptions.** The exact snapshot storage shape and the narrow
QueryBuilder adapter API should be selected from existing temporary/lifecycle
helpers during implementation. Those choices must not change the semantic,
source/population isolation, persisted JSON, or statistics contracts above.

**Current status:** production implementation **NOT STARTED**; new implementation
tests **NOT RUN**; Windows acceptance **NOT RUN**.

## Implementation record — 2026-12-12 luna5.6 high

The approved Phase A / Phase B scope has now been implemented without changing
Rule-Based statistics, persisted configuration JSON v1, SAS/R generation,
FilterEngine, raw caches, or the source/population business definitions.

### Phase A completed

* Added the module-specific immutable `RuleBasedScope` model and scope builders.
* Routed treatment-level resolution, explicit missing-treatment validation,
  numerator/denominator calculation, and Rule-Based Drill-down filters through
  the same scope semantics.
* Kept `CategoricalQueryBuilder` as a downstream Records/Subjects materializer;
  projection mode is not part of `RuleBasedScope`.

### Phase B completed

* Added result-owned `RuleBasedExecutionSnapshot` overlays containing only active
  display-encoding override values, source-row identity, and source identity
  metadata.
* Captured independent source and population snapshots at Run time and applied
  the matching snapshot to treatment resolution, missing-treatment checks,
  filters, grouping, denominators, and Drill-down execution.
* Materialized effective values only in selected temporary Drill-down rows;
  non-overridden columns retain raw values and source caches remain unchanged.
* Retained snapshot directories with the completed result and released them with
  the existing result lifecycle; failed/cancelled runs clean them up.

### Verification status

* Rule-Based focused tests: **13 passed**.
* Full Viewer unittest suite: **573 passed, 2 skipped**.
* Ruff check, format check for changed files, compileall, and `git diff --check`:
  **passed**.
* Repository-wide `ruff format --check clinical_data_viewer tests run.py` remains
  blocked by pre-existing unrelated formatting differences; no unrelated files
  were changed.
* Windows 11 acceptance, real clinical-data validation, and large-dataset
  performance acceptance: **not run**.

### Verification correction — 2026-12-12 luna5.6 high

The implementation audit tightened the Phase B failure boundary: an active
encoding snapshot now fails explicitly when the source cache has no
`display_encoding_overrides` table or when an override names an unknown target
variable; it no longer creates an empty overlay that could silently fall back to
raw evaluation. The focused Rule-Based tests are now **14 passed**, and the full
Viewer suite is **574 passed, 2 skipped**. The implementation scope and all
previously recorded non-claims remain unchanged.

## Optional Phase C implementation record — 2026-12-12 luna5.6 high

The optional Rule-Based Drill-down provenance phase is now implemented without
changing the Phase A/Phase B scope, statistics, persisted configuration, or
code-generation contracts.

### Implemented contract

* `render_scope_display()` renders human-readable provenance from the same
  `RuleBasedScope` that the controller sends to `render_scope()` for SQLite
  selection. It uses configured filter text and semantic treatment/missingness
  predicates; it does not expose SQL placeholders, snapshot tables, `_source_row`,
  or raw overlay implementation details.
* `RuleBasedController.drilldown_rule_based()` builds one scope per click, renders
  both execution SQL and display text from that object, and passes the display text
  to `DatasetTab.set_materialized_where_description()` after the materialized Query
  result is created.
* The Query Tab WHERE panel remains read-only with Apply disabled. The displayed
  text is provenance only and is not compiled or applied to the already materialized
  Records/Subjects result.
* Source and population scopes remain target-specific. Total cells omit treatment
  equality, while numerator, denominator, nonmissing, and population scopes retain
  their existing mappings. Records versus Subjects remains downstream projection,
  not a `RuleBasedScope` field.

### Verification status

* Added scope-display tests for numerator/Total, nonmissing denominator, and
  population denominator mappings.
* Added a controller integration regression proving one scope feeds SQLite and
  display renderers and that `apply_filter()` is not called.
* Added an offscreen UI regression proving materialized WHERE text is read-only,
  Apply is disabled, and no compiled filter is installed.
* Production implementation and new tests are implemented; full regression,
  Windows 11 acceptance, real clinical-data validation, and large-dataset
  performance acceptance remain to be run for this change.

### Verification update — 2026-12-12 luna5.6 high

* Focused Rule-Based, Controller, and Qt offscreen UI tests: **54 passed**.
* Full Viewer unittest suite: **578 passed, 2 skipped**.
* Ruff check, changed-file format check, compileall, and `git diff --check`:
  **passed**.
* Repository-wide Ruff format check still reports pre-existing unrelated
  formatting drift; no unrelated files were changed.
* Windows 11 acceptance, real clinical-data validation, and large-dataset
  performance acceptance: **not run**.

## Follow-up implementation record — 2026-12-12 luna5.6 high

The narrow post-implementation follow-up closed the remaining regression and
cleanup gaps without changing the approved Rule-Based scope architecture or the
separate Drill-down WHERE/provenance implementation.

* Row Filter and Population Filter effective-value execution are covered by
  independent calculation regressions using result-owned snapshots.
* Snapshot application to another DatasetHandle fails explicitly; post-run
  override mutation and source replacement leave an old result bound to its
  retained source and frozen snapshot.
* Controller snapshot creation requires `denominator.type == "population"`
  for population snapshots, in addition to a valid population tab with active
  encodings. Same-universe and nonmissing runs do not retain one.
* Unused legacy Engine missing helpers were removed; active effective
  expression missing helpers and all missing-value semantics remain unchanged.

Verification: the combined focused Rule-Based/controller suite passed **39
tests**, and the full Viewer suite passed **584 tests with 2 skipped**. Changed
file Ruff, format, compileall, and `git diff --check` checks passed. Windows,
real clinical-data, and large-dataset performance acceptance remain unrun.
