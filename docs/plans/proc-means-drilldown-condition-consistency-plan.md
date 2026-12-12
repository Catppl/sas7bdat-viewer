# PROC MEANS Drill-down Condition Consistency Plan

**Status:** Final implementation contract; production implementation not started.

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
* A result-owned immutable effective-value overlay retained with the result context;
  an encoding-name mapping alone is not a complete snapshot.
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
* Persisting effective-value overlays, display encoding snapshots, or patient-level
  values in configuration JSON or the condition tree.
* Changing source-file contents or the read-only lifecycle of source datasets.

## 4. Proposed condition architecture

PROC MEANS does not have AE's Worst Grade derived subject scope. Use a small
module-specific top-level condition rather than mechanically copying the complete
AE abstraction:

```text
ProcMeansDrilldownContext
        ↓
ProcMeansDrilldownCondition
        └── row_predicate
                ├── SourceFilter
                ├── And / Or
                ├── Missing / NotMissing
                └── Equals

Completed ProcMeansResultContext
        ├── source snapshot
        ├── config
        └── execution_snapshot (runtime-only)
```

`row_predicate` is the only Boolean condition rendered to SQLite. It must cover the
dataset filter, group predicates, analysis missingness, and subject non-missing
semantics required by the selected statistic. It must not contain SQL strings
except the existing compiled-filter payload carried by `SourceFilter`.

PROC MEANS owns a small module-specific immutable predicate model. The AE condition
module is a design reference only; PROC MEANS must not import types from
`clinical_data_viewer.ae_table.conditions`, refactor AE, or create the dependency
`proc_means → ae_table`. Minor frozen-dataclass shape duplication is acceptable.
Only a future neutral shared module, after multiple modules prove a stable need, may
be considered. A universal analysis-condition framework is out of scope here.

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
ProcMeansDrilldownCondition(row_predicate only)
        ├── render_sqlite(condition.row_predicate)
        ├── apply result-context execution_snapshot
        ├── select source rows
        ├── materialize Query result using the same execution_snapshot
        └── render_display(condition) as executable WHERE text
```

Vertical must first call one `_drilldown_context()` equivalent, then pass that
resolved context into the same condition builder. Compatibility wrappers may remain
for existing callers/tests, but the controller's main path must not build SQL and
Display conditions independently.

### 5.2 Display encoding is an execution adapter, not a Boolean node

Display encoding overlays are not business Boolean predicates and must not be
stuffed into `Equals` or serialized into the condition tree. They are an execution
adapter/effective-value snapshot owned by the completed result context and shared
by every Drill-down cell from that result.

The run must freeze exact effective values when it starts, not merely store selected
encoding names. The result context must retain a result-owned runtime overlay keyed
by source identity, `_source_row`, and only variables with active overrides. The
overlay must be cleaned with the result and passed to both the statistics engine and
Drill-down execution.

The implementation must define and test:

* how the execution adapter applies the result-owned overlay to a rendered
  Drill-down predicate;
* how `SourceFilter` is adapted without recompiling the global WHERE language;
* whether group values are compared as effective display values (required for
  reproducibility) while source rows remain raw and read-only;
* how the QueryBuilder materializes effective values in the temporary Query result
  so that Query Tab's executable WHERE remains valid after it is applied;
* how analysis/group variables and population/treatment variables in Vertical use
  the same snapshot.

Changing or clearing the source tab's current encoding after a result is generated
must not change that result's Drill-down behavior. A source reload replaces only the
live Tab handle; the existing result continues to use its retained source handle and
result-owned effective overlay until the result is closed.

### 5.3 Query Tab materialization contract

`MainWindow.show_proc_means_query_result()` currently creates a new DatasetTab and
calls `query_tab.apply_filter(FilterEngine(...).compile(where_text), where_text,
add_history=False)`. The PROC MEANS Query Tab therefore treats the displayed WHERE
as executable input, not as display-only provenance. Phase B must preserve this
contract.

After the result-owned execution snapshot selects contributing source rows, the
future `ProcMeansQueryBuilder` must materialize the selected rows using that same
snapshot:

```text
raw source cache
    ↓ select rows with effective execution semantics
selected rows
    ↓ materialize using the same execution_snapshot
temporary Query result
    ↓ apply executable WHERE through FilterEngine
Query Tab
```

For variables covered by an active frozen overlay, the temporary Query result stores
the effective decoded value. Variables without an active override retain their raw
cached value. The source SAS file and raw SQLite cache are never changed. The
materialization must preserve row order, schema, variable names/kinds, and the
existing temporary-result lifecycle, and must copy only selected rows rather than
the complete source or population dataset.

This prevents the Phase B failure mode in which effective rows are selected but raw
values are copied, after which `apply_filter(where_text)` filters the rows away.
The effective-value materialization keeps statistics semantics, source-row
selection, Query Tab values, and executable WHERE semantics aligned. Do not replace
`apply_filter()` with AE-style display-only `set_where_display()` unless future
implementation evidence proves the current contract cannot be preserved.

### 5.4 Vertical effective-value boundary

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
* Extend the query execution boundary so the result context's execution snapshot is
  honored both when selecting rows and when materializing temporary Query result
  columns; raw source SQLite columns remain unchanged.
* Capture the result-owned effective-value overlay and source identity in
  `ProcMeansResultContext`; the condition itself contains only row semantics.
* Keep `ProcMeansQueryBuilder` lifecycle, temporary result cleanup, cancellation,
  stale-tab handling, and read-only source behavior unchanged.

### Vertical PROC MEANS

* Resolve the cell-to-row/column group context once.
* Build one PROC MEANS condition from the resolved context and cell statistic.
* Use the same condition for SQL, Display, and any effective-value query adapter.
* Add isolated source and population effective-value overlays to the result context
  as applicable.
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
  If an effective-value snapshot affects the query, the existing read-only
  provenance area should make that context clear without exposing technical SQL
  overlay internals. Because the current Query Tab path recompiles WHERE text
  through FilterEngine, encoding provenance must be separate UI metadata/label and
  must not be appended to executable WHERE text.
* Running, cancellation, stale-result, zero-row, and query-error states keep the
  existing controller behavior.
* No new user-facing configuration JSON field is required by this plan.

## 8. Data and state changes

Runtime-only additions are expected:

```text
ProcMeansResultContext
    source
    config
    execution_snapshot

ProcMeansVerticalResultContext
    source
    population
    config
    source_execution_snapshot
    population_execution_snapshot (optional)
```

`ProcMeansDrilldownCondition` is not included in this ownership structure: it contains
only `row_predicate`. The effective overlay must be immutable, normalized, and tied to the exact completed
run and DatasetHandle/source cache. It may contain only required `_source_row`,
variable, and effective decoded value entries. It must not contain full patient rows,
resolved subject sets, or USUBJID lists. Persisted PROC MEANS JSON contracts remain
unchanged.

The execution snapshot lifecycle is explicit: create it before the run can complete;
retain it on successful result creation; remove it on failure, cancellation, stale or
discarded result generation, and result close. No orphan overlay database or
temporary snapshot directory may remain.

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

### Query Tab materialization and executable-WHERE tests

The Query Tab regression must execute the same path as production: render a WHERE
from the condition, select rows with the frozen execution snapshot, materialize the
temporary Query result, compile the WHERE through `FilterEngine`, and apply it to that
materialized result. The expected rows must be authored independently of both
renderers. At minimum cover:

* raw `PARAMCD=ALB` with frozen effective `PARAMCD=日本語`: the materialized Query
  result contains `日本語`, and applying the executable WHERE retains the rows;
* no active override: materialization is byte/behavior-compatible with current raw
  copying;
* mixed columns: overridden character values are effective while unoverridden
  character and numeric columns remain raw;
* post-run override change/clear and source reload: old-result Query values still
  come from the retained source and frozen execution snapshot;
* failure, cancellation, stale/discarded result, and result-close cleanup leave no
  snapshot artifacts.

### Encoding regression tests

Use a controlled synthetic dataset where raw character values are incorrectly
decoded and the overlay supplies corrected Unicode values. Verify for ordinary and
Vertical runs that:

1. corrected values participate in filters/groups/statistics;
2. Drill-down returns exactly the contributing rows used by the result;
3. source and population overlays are not mixed;
4. changing or clearing the source tab's current encoding after the result exists
   does not change old-result Drill-down behavior;
5. a source reload leaves the old result on its retained DatasetHandle/source
   snapshot and does not redirect it to the new live Tab handle.

Additional Phase B cases are mandatory:

6. run with UTF-8 effective values, change the same source variable to SHIFT_JIS,
   and verify old-result Drill-down returns the original contributing rows;
7. run, clear the source-tab encoding override, and verify old-result Drill-down is
   unchanged;
8. Vertical uses isolated source and population snapshots (A and B) without
   cross-application;
9. snapshot storage contains only active override variables, row identity, and
   effective values, and is cleaned with the result.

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
* Effective-value materialization must use SQLite streaming/chunked copying and
  indexed lookup of only selected rows and active override columns. Measure the
  no-override path, mixed-column path, and large Drill-down row counts.
* Reuse the existing correlated display-overlay expression or replace it only with
  an equivalent measured adapter backed by the result-owned overlay. Check query
  plans and large-dataset behavior.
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
| Mutable source-tab encoding changes old results | Store result-owned effective overlays, not only encoding names, and test post-run edits/clear. |
| Source and population overlays are mixed | Separate snapshots keyed to each DatasetHandle; reject wrong-dataset use. |
| Hidden changes to statistics or JSON contracts | Explicit non-scope, codegen regression tests, and configuration JSON assertions. |
| New overlay expressions slow large datasets | Reuse existing DataStore expression, inspect query plans, and retain chunked query copying. |
| Compatibility wrappers become a second business source | Keep wrappers thin and test that controllers do not use them as independent paths. |

## 15. Implementation order

1. Freeze this plan and the runtime snapshot/condition contracts.
2. Add/confirm the small immutable predicate primitives and PROC MEANS-specific
   builder without changing global FilterEngine behavior.
3. Implement ordinary SQLite and Display renderers from one condition object.
4. Define and capture the result-owned execution snapshot together with the source
   DatasetHandle snapshot; specify success/failure/cancel/stale/close cleanup.
5. Change the ordinary controller to one-build-per-click, apply the result-owned
   snapshot before query execution, and materialize effective Query values with the
   same snapshot; add executable-WHERE regression tests.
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
- [ ] Results retain immutable effective-value overlays tied to the exact source
      DatasetHandle; encoding-name mappings alone are not treated as snapshots.
- [ ] `ProcMeansDrilldownCondition` contains semantic row predicates only; it does
      not own the run execution snapshot.
- [ ] `ProcMeansResultContext` owns the execution snapshot shared by every
      Drill-down from that result.
- [ ] Vertical result context owns isolated source and optional population execution
      snapshots.
- [ ] Ordinary statistics and Drill-down use the same effective display values.
- [ ] Vertical source, group, treatment, population, and Drill-down paths have an
      explicit and tested effective-value contract.
- [ ] Changing/clearing a source-tab encoding after a run does not change old-result
      Drill-down behavior.
- [ ] Raw source/cache values remain read-only; runtime overlays contain only required
      row identity/effective values and are not stored in the condition model or
      persisted configuration.
- [ ] Selected source rows are materialized into the temporary Query result using the
      same frozen execution snapshot: active override variables use effective values,
      and other variables retain raw values.
- [ ] Query Tab executable WHERE remains valid FilterEngine input against the
      materialized effective-value Query result; effective Drill-down rows do not
      disappear during `apply_filter()`.
- [ ] No full source or population dataset copy is introduced merely to support the
      overlay.
- [ ] Failed, cancelled, stale/discarded, and closed results clean execution
      snapshot artifacts.
- [ ] Existing N/NMISS/SUBJECT_N/statistics, grouping, Total, Population N,
      precision, rounding, and ordering results are unchanged.
- [ ] Persisted PROC MEANS configuration JSON contracts remain unchanged.
- [ ] SAS and R generator output remains unchanged in this phase.
- [ ] Independent builder, SQLite, Display, Vertical, controller, and encoding
      regression tests pass.
- [ ] Existing Filter/DataStore and SAS/R codegen regression tests pass.
- [ ] Qt offscreen validation passes for representative ordinary and Vertical flows.
- [ ] Query Tab WHERE remains valid FilterEngine input; encoding provenance is kept
      in separate UI metadata rather than appended to the WHERE expression.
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
* Existing result tabs created before a code upgrade may not contain an effective
  overlay. The implementation must choose an explicit compatibility behavior rather
  than silently using mutable current-tab encodings.
* The exact user-facing encoding provenance label remains to be selected, but it
  must be separate from the executable WHERE text because Query Tab recompiles that
  text through FilterEngine. The Query result itself must already contain the
  effective values before this WHERE is applied.

## 18. Plan confidence

**High for current findings.** The relevant controllers, engines, drill-down builders,
DataStore overlay code, result contexts, configurations, and tests were inspected
directly. A controlled synthetic probe reproduced the ordinary encoding mismatch:
statistics grouped on the corrected display value while current Drill-down against
the raw cache returned zero rows.

**Implementation assumptions.** The existing DataStore display-expression behavior
can be reused through a narrow execution adapter, and a result-owned runtime overlay
can be added without changing persisted JSON. The exact storage filename/schema and
the separate UI provenance label remain implementation details, but the effective
value, lifecycle, renderer order, and FilterEngine boundaries are fixed above.

**Review status.** This document is a review and implementation plan only.
Production implementation: **NOT STARTED**.
New tests for the proposed implementation: **NOT RUN**.

## 20. Implementation record — 2026-12-12

This dated record supersedes the earlier review-only status statements above for
the implementation work completed from the frozen `93f7b40` contract. The plan
was implemented in the approved Phase A / Phase B order; no statistics, persisted
JSON, SAS/R generator, global FilterEngine, or AE architecture redesign was added.

### Phase A — semantic Drill-down de-duplication

Implemented:

* `clinical_data_viewer/proc_means/conditions.py` now owns the immutable,
  PROC MEANS-specific `VariableRef`, `SourceFilter`, `Missing`, `NotMissing`,
  `Equals`, `And`, `Or`, and `ProcMeansDrilldownCondition(row_predicate)` model.
* Ordinary PROC MEANS builds one condition per click; SQLite and Display renderers
  consume that same condition. Existing `build_drilldown_filter()` and
  `build_drilldown_where_text()` remain compatibility wrappers.
* Vertical resolves its cell context once, then uses the same condition builder and
  renderers. Its compatibility wrappers remain available without driving the
  controller path.

### Phase B — effective-value execution consistency

Implemented:

* `clinical_data_viewer/proc_means/execution.py` freezes active effective display
  overrides into a result-owned runtime SQLite overlay keyed by source identity,
  `_source_row`, variable, and effective value. The source cache and SAS file are
  unchanged; persisted configuration JSON is unchanged.
* Ordinary PROC MEANS result contexts retain the snapshot. The statistics engine,
  Drill-down query selection, and temporary Query result materialization use the
  same snapshot. Active overridden columns are materialized with effective values;
  non-overridden columns retain raw cached values, so the existing executable
  Query Tab WHERE remains valid after `apply_filter()`.
* Vertical source and population snapshots are isolated and passed to the matching
  dataset only. Vertical statistics, population counts, and Drill-down use the
  appropriate snapshot.
* Snapshot artifacts are copied into successful result directories and removed on
  engine failure, worker cancellation through the existing progress boundary,
  stale/discarded results, and result close through the existing result-directory
  lifecycle. Vertical data loops now periodically call the existing progress
  callback so cancellation can interrupt long runs and trigger cleanup.

### Tests and validation evidence

* Focused PROC MEANS/Vertical/controller/UI regression: **32 tests passed**.
* Full Viewer unittest suite: **565 tests passed, 2 skipped**.
* Changed-file Ruff check, changed-file format check, compileall, and
  `git diff --check`: **passed**.
* Repository-wide `ruff format --check clinical_data_viewer tests run.py` remains
  blocked by pre-existing formatting differences in unrelated files; those files
  were not changed.
* Windows 11 manual acceptance, real SAS execution, and large-dataset performance
  validation: **not run in this environment**.

### Deviation record

The plan reserved a separate user-facing encoding provenance label but did not
require it for executable correctness. The implementation keeps the WHERE text
executable and preserves effective values in the materialized Query result; no new
encoding label was added. This is a presentation omission only and does not change
the frozen execution or provenance contract.

## 19. Final implementation contract refinement — 2026-12-12

This section is the authoritative contract for implementation. It supersedes any
earlier wording in this plan that treats a variable-to-encoding mapping as a
complete snapshot, assumes source reload invalidates an existing result, or leaves
the renderer/encoding-adapter boundary open.

### 19.1 Effective-value snapshot, not encoding-selection snapshot

An immutable mapping such as `{"PARAMCD": "UTF-8"}` is only metadata about how a
value was decoded. It is not sufficient to reproduce a completed run because the
actual decoded values live in the mutable `display_encoding_overrides` SQLite table,
which can be deleted and repopulated when a user changes or clears an override.

The completed-result contract is therefore:

```text
Run starts
    ↓
freeze exact effective-value interpretation
    ↓
statistics run
    ↓
result-owned runtime execution snapshot
    ↓
future Drill-down
    ↓
same frozen effective values
```

The preferred design is a result-owned, runtime-only effective overlay. It may be a
small SQLite artifact or an equivalent immutable store under the result lifecycle.
The exact filename and schema are intentionally not fixed here. The artifact must:

* belong only to the completed result;
* be cleaned up with that result;
* preserve the exact source identity/handle snapshot to which it applies;
* leave the raw source cache and source file unchanged;
* remain independent of later mutable source-tab encoding state;
* be reusable by future Drill-down execution;
* never be written into persisted PROC MEANS configuration JSON.

The snapshot is allowed to contain only the minimum execution overlay needed for
reproducibility, for example:

```text
_source_row + variable + effective decoded value
```

It must not contain full patient records, resolved subject sets, USUBJID lists, or
clinical row copies unrelated to the display-encoding execution adapter. This
overlay is an execution artifact, not a condition AST and not a persisted business
configuration.

Only variables with active display encoding overrides should incur snapshot storage;
ordinary runs with no active overrides must not copy the dataset or create a large
unnecessary artifact.

### 19.2 Renderer versus execution-adapter order

The implementation must use this explicit separation:

```text
ProcMeansDrilldownCondition.row_predicate
        ↓
render_sqlite()
        ↓
raw CompiledFilter(sql, parameters)
        ↓
apply_execution_snapshot(metadata, compiled, result_snapshot)
        ↓
effective CompiledFilter(sql, parameters)
        ↓
query execution
```

The SQLite renderer owns only Boolean semantics for `And`, `Or`, `Missing`,
`NotMissing`, `Equals`, and `SourceFilter`. It returns raw semantic SQL and bound
parameters and never embeds mutable UI encoding state.

The execution adapter owns raw-column versus effective-value mapping. It may reuse
`DataStore._filter_with_display_encodings()` behavior or a narrow equivalent that
reads the result-owned overlay. Every affected variable reference, including
references inside the compiled `SourceFilter`, must pass through that same adapter.
The adapter must not parse `SourceFilter.original_text`, create a second
FilterEngine, or make predicate nodes aware of encoding storage.

`SourceFilter(original_text, compiled_filter)` remains unchanged: the renderer
reuses the existing `CompiledFilter`; the adapter applies the result-owned
effective-value mapping after rendering.

### 19.3 Display renderer and Query Tab boundary

The Display renderer consumes the same condition object and renders human-readable,
read-only provenance. It does not freeze execution state, read current mutable
source-tab encodings, or reverse-engineer generated SQL.

Because `MainWindow.show_proc_means_query_result()` currently compiles the displayed
WHERE text through `FilterEngine` and calls `apply_filter()` before showing the Query
Tab, the executable WHERE text must remain valid filter text. Do not append a
non-filter annotation such as `[using run-time display encoding snapshot]` to that
string. If the UI needs to disclose effective encoding provenance, pass it as
separate read-only metadata or an adjacent label/status field that is not recompiled
as a WHERE expression.

The display value should be the effective value used by the result (for example,
`PARAMCD = "日本語"`) while clearly preserving the existing read-only/source-file
boundary. The renderer must never imply that the raw source file was modified.

Phase B must also make the temporary Query result agree with that executable WHERE.
`ProcMeansQueryBuilder` selects source rows with the result-owned execution snapshot
and materializes effective values for active override variables before
`show_proc_means_query_result()` applies the WHERE. Non-overridden variables retain
their raw cached values. This is an executable provenance contract, not an AE-style
display-only contract.

### 19.4 Verified source reload lifecycle

The current code was rechecked rather than assumed:

* ordinary completion stores the original `source_handle` in
  `ProcMeansResultContext` and calls `retain_analysis_directory()`;
* Vertical completion stores the original source and optional population handles and
  retains both directories;
* source reload replaces only the live `DatasetTab.handle`, clears that tab's
  mutable `display_encodings`, and queues the old directory for removal;
* `_remove_dataset_directory()` defers removal while the result retains that old
  directory;
* closing the result calls `take_result_release_paths()`, after which the retained
  old directory can be removed.

Therefore the current intended lifecycle is:

```text
completed result → old DatasetHandle/source cache retained
source Tab reload → live Tab receives new DatasetHandle
old result Drill-down → continues to use the retained old source snapshot
result close → old source directory is released and cleaned up
```

The future implementation must preserve this behavior and must not silently redirect
an existing result to the newly reloaded Tab handle. The additional effective-value
overlay is required because the retained old SQLite cache's
`display_encoding_overrides` table is still mutable until result release. A future
regression test must run a result, reload the source Tab, and drill down from the old
result, asserting this verified source-snapshot behavior.

### 19.5 Result execution-snapshot contracts

The future runtime context is conceptually:

```text
ExecutionSnapshot
├── source identity / DatasetHandle snapshot
├── effective overlay (runtime-only)
└── encoding metadata (audit/provenance only)
```

Ordinary `ProcMeansResultContext` must retain the source execution snapshot and its
effective overlay. Every Drill-down condition from that result refers to the same
snapshot; the condition does not contain a snapshot field. Vertical must retain two
independent snapshots when applicable:

```text
ProcMeansVerticalResultContext
├── source execution snapshot
└── population execution snapshot (optional)
```

The source snapshot must never be applied to the population DatasetHandle. A
dataset-identity mismatch must fail explicitly rather than silently falling back to
raw or unfiltered execution.

The completed-result flow is therefore:

```text
ResultContext(source snapshot, config, execution_snapshot)
        ↓ selected cell
ProcMeansDrilldownCondition(row_predicate only)
        ↓
render_sqlite(row_predicate) → raw CompiledFilter
        ↓ ResultContext.execution_snapshot
execution adapter → effective CompiledFilter
        ↓
select source rows
        ↓ same execution_snapshot
materialize effective Query values
        ↓
render_display(condition) → executable WHERE text
        ↓
Query Tab apply_filter()
```

The snapshot is created before a run can complete, retained only when the result is
accepted, and cleaned on failure, cancellation, stale/discarded result generation,
or result close. Cleanup must release any overlay SQLite file/directory and must not
leave an orphan temporary snapshot.

### 19.6 PROC MEANS ownership of predicate types

The existing `clinical_data_viewer/ae_table/conditions.py` primitives are a design
reference only. PROC MEANS must not import predicate types from `ae_table`, creating
the dependency `proc_means → ae_table`.

Phase A owns a small PROC MEANS-specific immutable predicate model. Minor frozen
dataclass shape duplication is acceptable. Do not move AE primitives, refactor AE, or
create a neutral shared/global framework in this task. A neutral shared module may
be reconsidered only after multiple independent modules prove a stable need.

### 19.7 Phase boundary

**Phase A — semantic de-duplication** implements one condition per click, one
Vertical context resolution, and shared SQLite/Display condition consumption. It
does not implement the complete frozen effective overlay subsystem, but its adapter
boundary must be explicit and must not make the existing encoding gap worse.

**Phase B — display-encoding execution consistency** freezes effective values in a
result-owned runtime overlay, applies that snapshot before query execution, updates
ordinary and Vertical source/population paths, and proves statistics/Drill-down
reproducibility. It does not alter statistics, JSON, FilterEngine, WHERE parsing, or
SAS/R generation.

### 19.8 Required regression cases

In addition to the previously listed condition and renderer tests, the implementation
must add independent regression cases for:

* run with UTF-8 effective values, change the same source variable to SHIFT_JIS, and
  verify old-result Drill-down returns the original contributing rows;
* run, clear the source-tab encoding override, and verify old-result Drill-down is
  unchanged;
* run, reload the source Tab, and verify old-result Drill-down follows the retained
  source snapshot contract;
* Vertical with source overlay A and population overlay B, proving source queries use
  A, population counts use B, and neither overlay crosses DatasetHandle boundaries;
* snapshot storage with active overrides only, including row-key lookup and cleanup;
* `render_sqlite()` unit tests that know nothing about encoding storage, paired with
  separate adapter tests that know nothing about Display renderer output.
* effective Query materialization tests proving that the existing
  `FilterEngine.compile(where_text)` plus `apply_filter()` path retains the rows
  selected under the frozen effective values;
* no-override and mixed-column materialization tests, where only active override
  variables change and all other values remain raw.

### 19.9 Final acceptance additions

- [ ] A variable-to-encoding mapping alone is never treated as the complete execution snapshot.
- [ ] Completed results retain access to the exact effective-value interpretation used by the run.
- [ ] Changing or clearing source-tab encoding after Run cannot change old-result Drill-down behavior.
- [ ] SQLite predicate rendering returns raw semantic SQL/parameters; effective-value adaptation is a separate step.
- [ ] The execution adapter applies the result-owned snapshot before query execution.
- [ ] `SourceFilter` reuses `CompiledFilter` and is adapted without reparsing original text.
- [ ] Runtime effective-value storage is not persisted in PROC MEANS JSON and contains only required row identity/value overlays.
- [ ] Snapshot storage is bound to the exact DatasetHandle/source snapshot used by the result.
- [ ] Vertical source and population snapshots are isolated and dataset mismatches fail explicitly.
- [ ] Old-result behavior after source reload matches the verified retained-source lifecycle.
- [ ] PROC MEANS does not import predicate primitives from `ae_table.conditions`.
- [ ] No AE refactor or global predicate framework is introduced.
- [ ] Query Tab WHERE text remains valid FilterEngine input; any encoding provenance is separate UI metadata.
- [ ] Query result materialization uses the same result-owned execution snapshot as
      source-row selection; active override variables contain effective values before
      Query Tab `apply_filter()` runs.
- [ ] Non-overridden Query result columns retain raw cached values and selected-row
      order/schema remain unchanged.
- [ ] Failed, cancelled, stale/discarded, and closed results clean snapshot
      artifacts without changing source files or raw caches.

### 19.10 Review-only status

This refinement changed only the implementation contract in this plan. Production
implementation: **NOT STARTED**. Tests for the proposed implementation: **NOT RUN**.
The source-reload conclusion is based on direct code-path inspection; the required
old-result reload regression remains a future implementation test.
