# PROC MEANS Drill-down Condition Consistency Plan

**Status:** Review and planning complete; production implementation not started.

**Date:** 2026-12-12

**Model:** luna5.6 high

## 1. Goal

Make ordinary PROC MEANS Builder and PROC MEANS Table Builder (Vertical) Drill-down
use one semantic source for source-row selection and read-only WHERE provenance,
while preserving all existing PROC MEANS statistics and configuration contracts.

The review also establishes a separate execution-semantics boundary for display
encoding overrides. A PROC MEANS result must be reproducible from the effective
values used when it was run, and Drill-down must return the same contributing rows
under that effective-value interpretation.

This is a targeted runtime Drill-down/provenance refactor. It is not a statistics
redesign, a global Filter AST redesign, or a code-generation change.

## 2. Current architecture and confirmed findings

### 2.1 Ordinary PROC MEANS has parallel condition implementations

`clinical_data_viewer/proc_means/drilldown.py` currently contains two independent
builders:

* `build_drilldown_filter()` creates SQLite SQL and bound parameters.
* `build_drilldown_where_text()` creates copyable SAS-like WHERE text.

Both independently maintain:

* the dataset filter (`config.compiled_filter` versus `config.filter_text`);
* BY/CLASS group variables and group values;
* character and numeric missing-group semantics;
* quoted character and finite numeric literal handling;
* analysis-variable missing versus non-missing conditions (`NMISS` versus other
  statistics);
* non-missing `USUBJID` for `SUBJECT_N`.

The current controller path in
`ProcMeansController.drilldown_proc_means()` obtains the result group values,
then calls the two builders separately before starting `ProcMeansQueryBuilder`.
The SQL and display output are currently often equivalent, but the business
condition is maintained twice. A future change to only one builder can make the
executed rows and the displayed provenance diverge.

### 2.2 Vertical PROC MEANS inherits the parallel implementation and repeats context resolution

`proc_means_vertical/drilldown.py` uses the ordinary PROC MEANS builders rather
than a separate SQL implementation. However:

* `build_cell_filter()` calls `_drilldown_context()` and then the SQL builder;
* `build_cell_where_text()` calls `_drilldown_context()` again and then the display
  builder.

Therefore one click independently resolves the vertical cell mapping twice. The
mapping covers column groups, row groups, row-plus-column groups, and Total cells.
It is currently consistent, but the duplicated context construction creates a
future drift risk for group ordering, Total mapping, `NMISS`, and subject-count
cells. Vertical does not need a second condition architecture; it needs one
vertical context resolution followed by the same module-specific semantic
condition builder.

### 2.3 Display encoding correctness gap is confirmed for ordinary PROC MEANS

`ProcMeansEngine.run()` accepts `display_encodings` and uses
`DataStore._display_expression()` and
`DataStore._filter_with_display_encodings()` for:

* dataset filtering;
* group selection and ordering;
* selected analysis/group expressions used for statistics and decimal inference.

The overlay is stored in the session SQLite table
`display_encoding_overrides`; raw cached columns remain unchanged.

The current Drill-down path does not pass an encoding snapshot to
`build_drilldown_filter()` or `ProcMeansQueryBuilder.run()`. It binds the displayed
group value directly against the raw cached column. The result context also stores
only `source` and `config`, not the encodings used at run time.

This was verified with the existing synthetic PROC MEANS fixture, without changing
repository files:

* raw `PARAMCD` values were `ALB`;
* the display overlay changed the relevant rows to `日本語`;
* PROC MEANS run with `display_encodings={"PARAMCD": "UTF-8"}` produced
  `('日本語', 2, 1.55)`;
* the current Drill-down builder generated
  `("PARAMCD" = ?) AND "PARAMCD" = ? AND NOT ("AVAL" IS NULL)` with two
  `日本語` parameters;
* executing that predicate against the raw cache returned no rows.

Classification: **confirmed current correctness gap (A)** for ordinary PROC MEANS.

### 2.4 Vertical PROC MEANS has an independent encoding consistency gap

`ProcMeansVerticalEngine.run()` has no `display_encodings` input and selects raw
cached columns for dataset filtering, row/column groups, treatment, population
counts, and analysis values. `ProcMeansVerticalController` likewise does not pass
the source tab's display encoding state and its result context stores no snapshot.

Thus Vertical currently has no effective-value overlay contract. If a source tab has
a display encoding override, the Viewer can display corrected values while Vertical
statistics and its Drill-down remain raw-cache based. This is a **confirmed missing
execution-semantics path in the current implementation**; the implementation phase
must add an end-to-end controlled regression fixture before claiming the fix.

This is related to, but not hidden inside, the condition-tree refactor.

### 2.5 Result contexts do not preserve run-time encoding state

`ProcMeansResultContext` stores only `source` and `config`.
`ProcMeansVerticalResultContext` stores only `source`, optional `population`, and
`config`.

`DatasetTab.display_encodings` is mutable and is cleared on reload. A result
Drill-down must reproduce the execution semantics of the completed run, not the
current mutable source-tab state after the user changes or clears an override.

## 3. Scope and non-scope

### In scope

* A PROC MEANS-specific immutable semantic Drill-down condition model.
* One condition build per ordinary or Vertical Drill-down click.
* SQLite and read-only Display renderers consuming the same condition.
* One Vertical context resolution per click.
* An immutable run-time display-encoding snapshot retained in result context.
* Propagation of the same effective-value semantics to ordinary and Vertical
  statistics and Drill-down execution.
* Independent unit, renderer, controller, Vertical mapping, encoding, and
  regression tests.
* Documentation of provenance, compatibility, and validation boundaries.

### Out of scope

* Changing `N`, `NMISS`, `SUBJECT_N`, Mean, SD, SE, Median, Q1/Q3, Min/Max,
  LCLM/UCLM, QNTLDEF=5, Student-t CI, sample SD, decimal inference, rounding,
  BY/CLASS missing/NWAY semantics, Total behavior, or Population N definitions.
* Rewriting the global `FilterEngine`, WHERE parser, or persisted Filter AST.
* Creating a universal analysis AST framework.
* Changing `proc_means_config.json` v3 or Vertical configuration JSON contracts.
* Changing SAS or R generator output, templates, or execution semantics.
* Persisting display encoding snapshots or patient-level values in configuration
  JSON or the condition tree.
* Changing source-file contents or the read-only lifecycle of source datasets.

## 4. Proposed condition architecture

PROC MEANS does not have AE's Worst Grade derived subject scope. Use a small
module-specific top-level condition rather than mechanically copying the complete
AE abstraction:

```text
ProcMeansDrilldownContext
        ↓
ProcMeansDrilldownCondition
        ├── row_predicate
        │       ├── SourceFilter
        │       ├── And / Or
        │       ├── Missing / NotMissing
        │       └── Equals
        └── execution_snapshot
                └── display encoding snapshot
```

`row_predicate` is the only Boolean condition rendered to SQLite. It must cover the
dataset filter, group predicates, analysis missingness, and subject non-missing
semantics required by the selected statistic. It must not contain SQL strings
except the existing compiled-filter payload carried by `SourceFilter`.

Recommended immutable primitive reuse is **option B**:

* reuse the already-stable AE primitive shapes (`VariableRef(name, kind)`,
  `SourceFilter`, `Missing`, `NotMissing`, `Equals`, `And`, and `Or`);
* keep a PROC MEANS-specific condition builder and renderer contract;
* do not create a global shared analysis-condition framework in this phase.

Option A (a fully separate duplicate primitive set) would preserve unnecessary
duplication. Option C (a universal framework) would be premature because PROC MEANS
and AE have different semantic needs and no evidence yet requires global coupling.

`VariableRef(name, kind)` must carry type semantics so renderers do not re-infer
character versus numeric missing behavior from metadata independently. Group values
in the condition represent the effective values used by the run, not a second raw
value interpretation.

`SourceFilter` must continue to be an opaque semantic leaf:

```text
SourceFilter(original_text, compiled_filter)
```

SQLite reuses `compiled_filter.sql` and `compiled_filter.parameters`; Display uses
`original_text`. No generated SQL is parsed back into an AST and no second
FilterEngine is introduced.

## 5. Execution and provenance contract

### 5.1 One-build-per-click

The ordinary controller target flow is:

```text
result cell + run-time context
        ↓
build_proc_means_drilldown_condition(...)
        ↓
ProcMeansDrilldownCondition
        ├── render_sqlite(condition.row_predicate)
        ├── render_display(condition)
        └── execute query with the same effective-value snapshot
```

Vertical must first call one `_drilldown_context()` equivalent, then pass that
resolved context into the same condition builder. Compatibility wrappers may remain
for existing callers/tests, but the controller's main path must not build SQL and
Display conditions independently.

### 5.2 Display encoding is an execution adapter, not a Boolean node

Display encoding overlays are not business Boolean predicates and must not be
stuffed into `Equals` or serialized into the condition tree. They are an execution
adapter/effective-value snapshot used by the run and the Drill-down query.

The snapshot must be immutable and captured when the run starts. It should be held
in each result context and passed to both the statistics engine and Drill-down query
execution. The exact representation may be a frozen mapping or an equivalent
immutable value object; it must preserve variable names and selected encodings.

The implementation must define and test:

* how SQLite renders an overlaid variable expression in a Drill-down predicate;
* how `SourceFilter` is adapted without recompiling the global WHERE language;
* whether group values are compared as effective display values (required for
  reproducibility) while source rows remain raw and read-only;
* how Query Tab WHERE text presents effective values without implying that raw
  storage has been changed;
* how analysis/group variables and population/treatment variables in Vertical use
  the same snapshot.

Changing or clearing the source tab's current encoding after a result is generated
must not change that result's Drill-down behavior. Reloading a source invalidates
the source/result relationship through the existing lifecycle, rather than silently
switching the old result to a new encoding state.

### 5.3 Vertical effective-value boundary

Vertical's source dataset, row groups, column groups, treatment, dataset filter,
population dataset, population filter, and population treatment must each have an
explicit decision about effective-value overlay. The implementation should reuse
`DataStore._display_expression()` and
`DataStore._filter_with_display_encodings()` or a narrow equivalent adapter, not
create a second overlay system.

Population encodings must be captured separately when a population tab is used; a
source-tab snapshot must not be applied to a different population dataset.

## 6. Controller, engine, and renderer changes

### Ordinary PROC MEANS

* Add the PROC MEANS condition model/builder (prefer a new focused module under
  `clinical_data_viewer/proc_means/` or an equivalent location that does not alter
  global filter architecture).
* Make the controller build one condition and pass the same object to SQLite and
  Display renderers.
* Extend the query execution boundary so the condition's effective-value snapshot
  is honored when copying rows; raw source SQLite columns remain unchanged.
* Capture the run-time encoding snapshot in `ProcMeansResultContext`.
* Keep `ProcMeansQueryBuilder` lifecycle, temporary result cleanup, cancellation,
  stale-tab handling, and read-only source behavior unchanged.

### Vertical PROC MEANS

* Resolve the cell-to-row/column group context once.
* Build one PROC MEANS condition from the resolved context and cell statistic.
* Use the same condition for SQL, Display, and any effective-value query adapter.
* Add source and population encoding snapshots to the result context as applicable.
* Pass effective-value semantics into Vertical engine paths for dataset filters,
  groups, treatment, analysis values, and population counts.
* Preserve column/row/row-plus-column/Total mappings and the existing result-cell
  map contract.

### SAS/R boundary

The existing persisted configuration contracts already represent one business
configuration used by the SAS and R generators. The condition problem is in runtime
Drill-down selection/provenance, not in the generator architecture. Do not change
`proc_means_config.json` v3, the serialized Filter AST, SAS templates, or the R
generator in this plan. Existing codegen tests remain regression gates.

## 7. UI behavior

* Drill-down continues to open a read-only Query Tab and show the generated WHERE
  provenance.
* The displayed WHERE must correspond to the same effective values and missingness
  semantics as the rows returned by the query.
* The UI must not imply that a display encoding override modified the source file.
  If an encoding snapshot affects the query, the existing read-only provenance area
  should make that context clear without exposing technical SQL overlay internals.
* Running, cancellation, stale-result, zero-row, and query-error states keep the
  existing controller behavior.
* No new user-facing configuration JSON field is required by this plan.

## 8. Data and state changes

Runtime-only additions are expected:

```text
ProcMeansResultContext
    source
    config
    display_encoding_snapshot

ProcMeansVerticalResultContext
    source
    population
    config
    source_display_encoding_snapshot
    population_display_encoding_snapshot (optional)
```

The snapshot must be immutable, normalized, and tied to the exact completed run.
It must not contain patient rows or subject identifiers. Persisted PROC MEANS JSON
contracts remain unchanged and older result tabs remain readable through existing
compatibility behavior.

## 9. Error and edge cases

The implementation must fail explicitly rather than silently running a raw or
unfiltered query when:

* a condition references an unknown variable or incompatible type;
* a numeric group value is non-finite;
* a display overlay table is unavailable or malformed for a snapshot that requires
  it;
* a source/population snapshot is applied to the wrong dataset;
* a Vertical cell group mapping is invalid;
* the result context is stale or the source cache is incomplete;
* a condition renderer cannot represent a node.

Existing missing character (`NULL`/empty string) and numeric (`NULL`) semantics,
quoted Unicode values, numeric literals, `NMISS`, `SUBJECT_N`, Total, and empty
ungrouped results must remain explicit and tested.

## 10. Files and modules likely affected during implementation

This review changes no production files. The future implementation is expected to
be limited to the following areas:

**Runtime condition and execution**

* `clinical_data_viewer/proc_means/drilldown.py` — condition builder/renderers and
  compatibility wrappers.
* A focused `clinical_data_viewer/proc_means/conditions.py` or equivalent —
  immutable PROC MEANS semantic model.
* `clinical_data_viewer/proc_means/engine.py` — explicit execution snapshot use if
  required by the chosen adapter.
* `clinical_data_viewer/proc_means_vertical/drilldown.py` and `engine.py` — one
  context resolution plus effective-value semantics.
* `clinical_data_viewer/controllers/analysis/proc_means.py` and
  `proc_means_vertical.py` — one-build controller flow and result snapshots.
* `clinical_data_viewer/data_store.py` — reuse or narrow extension of existing
  display-expression/filter-overlay support.
* `clinical_data_viewer/ui/dataset_tab.py` — only if a stable snapshot API is
  needed; do not change normal mutable-tab behavior unnecessarily.

**Intentionally not expected to change**

* `clinical_data_viewer/filter_engine.py`, `filter_ast.py`, or global WHERE parser;
* `proc_means/configuration.py` and Vertical configuration JSON schema;
* `clinical_data_viewer/codegen/sas/` and `clinical_data_viewer/codegen/r/`;
* `clinical_data_viewer/sas_reader.py` override storage, unless implementation
  evidence shows a storage defect.

**Tests**

* `tests/test_proc_means_builder.py`
* `tests/test_proc_means_vertical.py`
* `tests/test_analysis_controller.py`
* focused condition/renderer tests, if a new module is introduced
* existing filter, DataStore, SAS, and R codegen tests as regression gates

## 11. Testing strategy

Tests must use independent expected conditions, rows, subjects, and display text;
one renderer must not serve as the oracle for another renderer.

### Builder and model tests

Verify the semantic condition for:

* no groups, BY, CLASS, and multiple BY/CLASS groups;
* character and numeric missing groups;
* `N`, `NMISS`, Mean/SD/Median and other statistic keys;
* `SUBJECT_N` with and without `USUBJID`;
* dataset filters, quoted values, Unicode values, and numeric literals;
* ordinary Total/ungrouped behavior;
* Vertical column groups, row groups, row-plus-column groups, Total, `NMISS`, and
  `SUBJECT_N`.

### SQLite renderer and execution tests

Construct conditions directly, render SQL and bound parameters, execute against a
synthetic cache, and compare with independently authored expected source rows and
subjects. Verify raw source files/cache values remain unchanged.

### Display renderer tests

Render the same explicitly constructed conditions and assert independent expected
WHERE text, including missing semantics, quoting, Unicode, source-filter text, and
encoding-context provenance. Do not derive expected text from generated SQL.

### Controller integration tests

Mock or instrument the condition builder and both renderers to prove that each
ordinary and Vertical click creates exactly one condition object. Verify Vertical
context resolution is called exactly once and that the same object reaches SQLite
and Display paths. Retain async worker, cancellation, stale-tab, zero-result,
query-error, and temporary-cleanup coverage.

### Encoding regression tests

Use a controlled synthetic dataset where raw character values are incorrectly
decoded and the overlay supplies corrected Unicode values. Verify for ordinary and
Vertical runs that:

1. corrected values participate in filters/groups/statistics;
2. Drill-down returns exactly the contributing rows used by the result;
3. source and population overlays are not mixed;
4. changing or clearing the source tab's current encoding after the result exists
   does not change old-result Drill-down behavior;
5. a reload/stale source produces the existing explicit stale-result behavior.

### Regression suites

Run existing PROC MEANS engine, Drill-down, Vertical, controller, Filter/DataStore,
SAS codegen, and R codegen tests. The implementation must not alter the persisted
configuration JSON v3/versioned contracts or statistical results.

## 12. Validation strategy

After implementation, run in order:

1. condition model and renderer unit tests;
2. ordinary PROC MEANS Drill-down tests;
3. Vertical Drill-down and context-mapping tests;
4. controller one-build integration tests;
5. display-encoding regression tests;
6. existing PROC MEANS engine and result-store tests;
7. Filter/DataStore tests;
8. SAS/R codegen regression tests;
9. Ruff check, format check, compileall, and the full Viewer test suite;
10. Qt offscreen synthetic flows for ordinary and Vertical Drill-down;
11. representative manual Windows validation if available.

Validation records must distinguish code complete, focused tests, full regression,
Qt offscreen validation, and Windows acceptance. Windows acceptance must not be
claimed unless actually executed.

## 13. Performance and observability

* Continue using SQLite predicates and bound parameters; do not load complete
  datasets into Python merely to build a condition.
* Reuse the existing correlated display-overlay expression or replace it only with
  an equivalent measured adapter. Check query plans and large-dataset behavior.
* Preserve background workers and progress reporting so Drill-down does not block
  the Qt thread.
* Errors should identify the renderer, condition node, variable, or snapshot scope
  without logging patient values, credentials, or raw clinical rows.
* Encoding regression evidence should include the effective snapshot identity and
  returned row/subject counts, not patient-level values.

## 14. Risks and mitigations

| Risk | Mitigation |
| --- | --- |
| SQL and Display conditions drift again | One immutable condition per click; renderer contract tests and controller identity assertions. |
| Vertical row/column/Total mapping drifts | Resolve context once; direct mapping tests for every layout. |
| Raw/display encoding mismatch returns zero or wrong rows | Capture run-time snapshots and render the same effective-value adapter for run and Drill-down. |
| Mutable source-tab encoding changes old results | Store immutable snapshots in result contexts and test post-run edits/clear. |
| Source and population overlays are mixed | Separate snapshots keyed to each DatasetHandle; reject wrong-dataset use. |
| Hidden changes to statistics or JSON contracts | Explicit non-scope, codegen regression tests, and configuration JSON assertions. |
| New overlay expressions slow large datasets | Reuse existing DataStore expression, inspect query plans, and retain chunked query copying. |
| Compatibility wrappers become a second business source | Keep wrappers thin and test that controllers do not use them as independent paths. |

## 15. Implementation order

1. Freeze this plan and the runtime snapshot/condition contracts.
2. Add/confirm the small immutable predicate primitives and PROC MEANS-specific
   builder without changing global FilterEngine behavior.
3. Implement ordinary SQLite and Display renderers from one condition object.
4. Change the ordinary controller to one-build-per-click and add the result
   encoding snapshot.
5. Adapt query execution to the same effective-value snapshot and add ordinary
   regression tests.
6. Resolve Vertical context once, consume the same condition, and add Vertical
   source/population snapshot propagation.
7. Update Vertical engine/query paths for effective-value overlays and add layout,
   population, and encoding regressions.
8. Run focused, controller, codegen, full, Qt offscreen, and Windows validation.
9. Update `docs/decisions.md`, `docs/updates.md`, and any user documentation only
   after implementation evidence is available.

## 16. Acceptance criteria for the future implementation

- [ ] Ordinary PROC MEANS builds exactly one immutable semantic condition per click.
- [ ] Vertical resolves its cell context exactly once per click.
- [ ] SQLite and read-only Display WHERE renderers consume the same condition object.
- [ ] The condition includes dataset filter, groups, missingness, analysis-variable,
      and subject semantics without duplicating business logic.
- [ ] `SourceFilter` reuses `CompiledFilter` plus original text; no second global
      FilterEngine or WHERE compiler exists.
- [ ] `VariableRef` carries identifier and type semantics required by both renderers.
- [ ] Run-time display encoding snapshots are immutable and retained in result
      contexts for ordinary and Vertical runs.
- [ ] Ordinary statistics and Drill-down use the same effective display values.
- [ ] Vertical source, group, treatment, population, and Drill-down paths have an
      explicit and tested effective-value contract.
- [ ] Changing/clearing a source-tab encoding after a run does not change old-result
      Drill-down behavior.
- [ ] Raw source/cache values remain read-only and patient identifiers are not stored
      in the condition model or persisted configuration.
- [ ] Existing N/NMISS/SUBJECT_N/statistics, grouping, Total, Population N,
      precision, rounding, and ordering results are unchanged.
- [ ] Persisted PROC MEANS configuration JSON contracts remain unchanged.
- [ ] SAS and R generator output remains unchanged in this phase.
- [ ] Independent builder, SQLite, Display, Vertical, controller, and encoding
      regression tests pass.
- [ ] Existing Filter/DataStore and SAS/R codegen regression tests pass.
- [ ] Qt offscreen validation passes for representative ordinary and Vertical flows.
- [ ] Windows acceptance is claimed only if actually executed.
- [ ] `docs/decisions.md` and `docs/updates.md` distinguish planning from completed
      implementation and validation.

## 17. Open questions and limitations

* Confirm during implementation whether the existing overlay expression can be
  reused unchanged for all Vertical population/source combinations or requires a
  narrow table-reference-aware helper.
* Confirm the exact user-facing Query Tab wording for effective display values while
  preserving the current read-only provenance style.
* Measure overlay-query performance on a large dataset before selecting any index or
  materialization optimization.
* Existing result tabs created before a code upgrade may not contain a snapshot; the
  implementation must choose an explicit compatibility behavior rather than silently
  using mutable current-tab encodings.

## 18. Plan confidence

**High for current findings.** The relevant controllers, engines, drill-down builders,
DataStore overlay code, result contexts, configurations, and tests were inspected
directly. A controlled synthetic probe reproduced the ordinary encoding mismatch:
statistics grouped on the corrected display value while current Drill-down against
the raw cache returned zero rows.

**Implementation assumptions.** The plan assumes the existing DataStore display
expression can be reused through a narrow execution adapter and that a runtime-only
snapshot can be added without changing persisted JSON. The exact adapter shape and
Query Tab wording remain implementation decisions to verify in the next phase.

**Review status.** This document is a review and implementation plan only.
Production implementation: **NOT STARTED**.
New tests for the proposed implementation: **NOT RUN**.
