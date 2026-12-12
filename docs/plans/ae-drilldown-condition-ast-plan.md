# AE Drill-down Condition AST Unification Plan

**Status:** Implementation completed; Windows validation pending.
**Date:** 2026-12-12
**Scope:** AE Table Builder Drill-down only.
**Related decision:** `docs/decisions.md` — AE Drill-down condition source unification.

## 1. Goal

Unify the business condition used by AE Table Drill-down so that actual filtering,
read-only WHERE display, and Worst Grade subject resolution are derived from one
top-level condition object rather than separate parallel implementations.

Current behavior:

* `clinical_data_viewer/ae_table/drilldown.py::build_cell_filter()` creates SQLite SQL and parameters.
* `build_cell_where_text()` separately reconstructs a user-readable WHERE string.
* `clinical_data_viewer/controllers/analysis/ae_table.py` sends the first output to the query builder and the second output to the Query Tab.

Desired behavior:

```text
AE Cell / Drilldown Context
        ↓
AeDrilldownCondition
        ├── row_predicate
        │       ↓
        │   SQLite renderer → SQL + bound parameters
        └── derived_subject_scope (optional)
                ↓
            Worst Grade resolver → eligible_subjects

Display renderer consumes the complete AeDrilldownCondition and renders the
row predicate plus, when present, a clearly labelled derived-scope description.
```

The user-visible result must remain unchanged for existing AE Table Drill-downs,
while future changes can be made once in the condition builder and verified across
all consumers.

## 2. Current behavior and root cause

The current AE Drill-down flow is:

```text
Result cell click
    ↓
AeTableController.drilldown_ae_table()
    ↓
lookup_cell()
    ↓
build_cell_filter()       → SQLite query predicate
build_cell_where_text()   → Query Tab WHERE text
    ↓
CategoricalQueryBuilder / AeWorstGradeQueryBuilder
    ↓
DatasetTab.set_where_display()
```

Both functions currently encode Dataset/Population Filter, subject non-missing,
Treatment, SOC/PT and `Uncoded` behavior independently. This creates a synchronization
risk: a future change can alter actual rows without changing the displayed WHERE, or
can change generated SAS conditions without changing either Python path.

The Query Tab is intentionally read-only for materialized drill-down results because
the query result may contain only selected columns and cannot safely reapply every
source condition against its own SQLite schema.

## 3. Scope and non-scope

### In scope

* Define an immutable AE Drill-down condition representation.
* Build numerator and denominator conditions from the existing AE config and cell map.
* Render that representation to SQLite SQL plus bound parameters.
* Render the same representation to user-readable WHERE text.
* Define, but do not implement, the future SAS renderer boundary.
* Cover standard AE SOC/PT and the existing Worst Grade semantic scope.
* Preserve `build_cell_filter()` and `build_cell_where_text()` as compatibility entry points during migration.
* Add unit, integration, controller, and regression tests.
* Update the related README and project decision/update records after implementation.

### Out of scope

* Changing AE numerator/denominator business definitions.
* Changing distinct `USUBJID` counting, SOC/PT sorting, missing policies, or Total behavior.
* Redesigning the AE Table Builder UI.
* Changing the AE Table Configuration JSON v1 schema in the first implementation phase.
* Rewriting the entire global Filter AST or replacing the existing WHERE parser.
* Implementing new Worst Grade statistical logic.
* Implementing SAS Generator integration in Phase 1.
* Changing the persisted Configuration JSON v1 contract.

## 4. Existing architecture and data flow

Relevant components:

| Component | Current responsibility |
| --- | --- |
| `clinical_data_viewer/ae_table/models.py` | AE table and denominator configuration. |
| `clinical_data_viewer/ae_table/drilldown.py` | Cell lookup, SQLite predicate construction, and current display WHERE construction. |
| `clinical_data_viewer/ae_table/worst_grade_drilldown.py` | Worst Grade source filtering and derived contributing-subject handling. |
| `clinical_data_viewer/controllers/analysis/ae_table.py` | Cell selection, source/population target selection, background query submission, and Query Tab creation. |
| `clinical_data_viewer/categorical/drilldown.py` | Existing reusable SQL query-builder utilities and temporary query result creation. |
| `clinical_data_viewer/ui/dataset_tab.py` | Read-only provenance WHERE display through `set_where_display()`. |
| `clinical_data_viewer/filter_ast.py` / `where_parser.py` | Existing language-neutral Filter parsing and AST serialization. |
| `clinical_data_viewer/codegen/sas/filter_renderer.py` | Existing SAS renderer for serialized Filter ASTs. |
| `clinical_data_viewer/codegen/sas/ae_table_generator.py` | AE SAS code generation from the persisted configuration contract. |

The source DatasetHandle and optional Population DatasetHandle remain the data
authorities. Query results remain temporary SQLite datasets managed by TempManager.
No source SAS7BDAT/XPT file is modified.

## 5. Proposed design

### 5.1 Immutable top-level condition contract

Add a focused runtime module:

```text
clinical_data_viewer/ae_table/conditions.py
```

Use frozen dataclasses or an equivalent immutable representation. The top-level
contract is explicitly not itself a Boolean predicate:

```text
AeDrilldownCondition(
    row_predicate: ConditionNode,
    derived_subject_scope: DerivedWorstGradeSubjectScope | None,
)
```

`row_predicate` is the only part rendered to SQLite SQL. The optional
`derived_subject_scope` is a parallel execution semantic specification consumed by
the Worst Grade resolver. It is never a Boolean SQL node and never contains patient
data.

The minimum row-predicate node set is:

```text
And(children)
Or(children)
SourceFilter(original_text, compiled_filter)
Missing(variable_ref)
NotMissing(variable_ref)
Equals(variable_ref, value)
```

`VariableRef` is an immutable value containing at least the canonical variable
identifier and its validated kind (`character` or `numeric`):

```text
VariableRef(name, kind)
```

Renderers therefore do not re-query metadata or independently infer missing-value
semantics. `Missing` renders character missing as `NULL OR ""` and numeric missing as
`NULL`; `NotMissing` is the exact inverse used by the existing drill-down helpers.

`SourceFilter` is an opaque compatibility leaf:

```text
SourceFilter(original_text, compiled_filter)
```

The `compiled_filter` is the existing `CompiledFilter(sql, parameters)` produced by
`FilterEngine`; `original_text` is the existing Dataset/Population filter text. No
renderer-generated SQL is parsed back into an AST, no second FilterEngine is created,
and no global WHERE compiler is introduced.

The builder contract is:

```text
build_ae_drilldown_condition(
    metadata,
    config,
    cell,
    *,
    denominator: bool,
    worst_grade_context: optional context,
) -> AeDrilldownCondition
```

The cell is an input to this builder only. After the condition is built, execution
must not reconstruct business semantics from the original cell.

### 5.2 Row-predicate composition and preserved semantics

The builder must preserve current behavior exactly:

* numerator cells may add Dataset Filter, `USUBJID` non-missing, Treatment, SOC,
  and PT nodes as applicable;
* same-universe denominators use the AE Dataset Filter, AE Treatment variable, and
  subject non-missing, with no SOC/PT nodes;
* Population denominators use the Population Filter, Population Treatment variable,
  and subject non-missing, with no SOC/PT nodes;
* Total and Any AE cells retain their existing treatment and hierarchy scope;
* Population denominator composition must never access SOC/PT variables, including
  when the Population fixture has no such columns.

When a hierarchy missing policy is `uncoded` and the selected level is `Uncoded`,
the row predicate must contain:

```text
Or(Missing(VariableRef(...)), Equals(VariableRef(...), "Uncoded"))
```

The `exclude` policy and observed hierarchy values retain the current equality and
eligibility behavior. Character values, numeric values, finite-value validation,
quoted values, Unicode values, and `USUBJID` non-missing semantics remain unchanged.

### 5.3 SQLite renderer

The SQLite contract is unique and intentionally narrow:

```text
render_sqlite(condition.row_predicate) -> (sql, parameters)
```

An equivalent `render_sqlite(condition)` wrapper may internally read only
`condition.row_predicate`, but its return value must still be exactly SQL plus bound
parameters. It must not return resolver specifications. The renderer receives no
`derived_subject_scope`; that scope is passed only to the Worst Grade resolver.

Requirements:

* use `quote_identifier()` for identifiers;
* use bound parameters for all values;
* reuse `SourceFilter.compiled_filter.sql` and `.parameters` directly;
* preserve existing target selection, query shape, and row counts;
* do not load the full source dataset into Python to create a predicate.

`build_cell_filter()` remains a compatibility wrapper that builds one condition and
renders its `row_predicate`. It is not the Controller's new main path.

### 5.4 Display renderer

The Display renderer consumes the complete top-level object:

```text
render_display(condition) -> readable WHERE/provenance text
```

It renders `condition.row_predicate` using `VariableRef` semantics and
`SourceFilter.original_text`, then appends a clearly labelled derived-scope
description when `condition.derived_subject_scope` is present. It must not parse SQL,
re-read the cell label, or independently reconstruct Worst Grade scope. The Query Tab
continues to call `set_where_display()` and remains read-only.

### 5.5 Worst Grade derived subject scope and resolver

Worst Grade record drill-down has a source row predicate plus a derived contributing-
subject scope. The top-level scope specification is:

```text
DerivedWorstGradeSubjectScope(
    scope_type,
    rule_type,
    rule_rank,
    treatment,
    soc,
    pt,
)
```

It may include additional stable semantic fields required by the existing resolver,
but it must never contain `frozenset[USUBJID]`, a list of subject IDs, resolved rows,
or other patient-level data.

All current `_eligible_hierarchy_clauses()` SOC/PT non-missing conditions remain in
`AeDrilldownCondition.row_predicate`, selected by the existing `rule_type`,
`scope_type`, `row_type`, and missing-policy rules. They must not be hidden inside
the derived scope.

The runtime data flow is:

```text
cell + config
      ↓
build_ae_drilldown_condition()
      ↓
AeDrilldownCondition
      ├── row_predicate → SQLite renderer → SQL + parameters
      ├── complete condition → Display renderer → WHERE + scope description
      └── derived_subject_scope → Worst Grade resolver → eligible_subjects
```

The resolver must consume the `DerivedWorstGradeSubjectScope` from this exact
condition object. It must not accept the original cell as the source of scope
semantics or independently reconstruct `scope_type`, `rule_type`, `rule_rank`,
Treatment, SOC, or PT. Existing result data such as
`ae_worst_grade_subject_scope` remains the runtime source used to resolve the
patient-level `eligible_subjects` set.

### 5.6 SAS boundary

Phase 1 has a fixed boundary:

```text
SQLite renderer                 IMPLEMENT
Display renderer                IMPLEMENT
Worst Grade resolver integration IMPLEMENT
SAS Generator integration       NOT IMPLEMENTED
Persisted JSON contract         NOT CHANGED
```

The existing `clinical_data_viewer/codegen/sas/filter_renderer.py` may be referenced
for a future adapter design, but `clinical_data_viewer/codegen/sas/ae_table_generator.py`
and generated SAS output must remain unchanged in this phase. There is no
implementation-time decision gate for enabling SAS rendering.

## 6. UI behavior

No layout redesign is required.

### Existing states preserved

* Result cell click still opens the existing Numerator Records, Numerator Subjects,
  or Denominator Subjects choice dialog.
* Query generation remains asynchronous and does not block the Qt thread.
* Query Tab still opens only after successful materialization.
* The WHERE editor remains read-only for materialized drill-down results.
* Empty result, stale source tab, cancelled task, and query failure behavior remain
  unchanged.

### New consistency behavior

The visible WHERE text must always be rendered from the same condition object used
to execute the query. The UI must not reconstruct conditions from the cell label or
from the generated SQL.

## 7. Data and state changes

Phase 1 should keep the existing persisted `ae_table_config.json` v1 schema and
temporary SQLite schema unchanged.

The new AST is an internal runtime object. If later phases need to persist it for
diagnostics or SAS generation, add a versioned optional `drilldown` block only after
reviewing Configuration JSON compatibility and updating the relevant contract tests.

No source dataset, result table, or raw patient-level data is copied into the AST.

## 8. Error and edge cases

The implementation must define and test behavior for:

* empty Dataset/Population Filter;
* invalid or unsupported Filter AST;
* unknown variables;
* character values containing quotes or Unicode;
* numeric treatment values and non-finite values;
* missing treatment values;
* `Uncoded` SOC/PT with mixed missing policies;
* Any AE/Total cells with no SOC/PT restriction;
* Population denominator where ADSL does not contain SOC/PT;
* zero matching rows;
* stale or closed AE result tabs;
* Worst Grade cells with no contributing subjects;
* query builder failure or cancellation.

Errors should identify the AE Drill-down condition or source field that failed and
must not silently fall back to an unfiltered query.

## 9. Files and modules affected

### Core logic

* `clinical_data_viewer/ae_table/conditions.py` — new shared condition model,
  builder, and renderer interfaces.
* `clinical_data_viewer/ae_table/drilldown.py` — compatibility wrappers and cell
  lookup integration; remove parallel condition construction after migration.
* `clinical_data_viewer/ae_table/worst_grade_drilldown.py` — integrate derived
  Worst Grade scope into the shared condition model without changing its current
  subject-resolution semantics.
* `clinical_data_viewer/controllers/analysis/ae_table.py` — request one condition
  and pass renderer outputs to query builders and Query Tabs.

### SAS boundary

* `clinical_data_viewer/codegen/sas/filter_renderer.py` — reference only for a
  future adapter design; no Phase 1 implementation change.
* `clinical_data_viewer/codegen/sas/ae_table_generator.py` — explicitly unchanged
  in Phase 1; its persisted JSON contract and generated SAS output are regression
  boundaries.

### Tests

* `tests/test_ae_table.py` — SQL/display, denominator, missing-value, and row-scope
  regressions.
* `tests/test_analysis_controller.py` — one-build-per-click and Query Tab display.
* New `tests/test_ae_drilldown_conditions.py` — condition-tree, renderer, and
  Worst Grade scope resolver unit tests.
* Existing AE SAS codegen tests — regression only; no new SAS renderer tests in
  Phase 1 because SAS integration is out of scope.

### Documentation

* `README.md` / `README.en.md` — describe the preserved WHERE provenance behavior
  after implementation.
* `docs/decisions.md` — append implementation decisions and deviations.
* `docs/updates.md` — append actual implementation and validation results.

## 10. Testing strategy

Tests must not use one renderer as the oracle for another. Expected semantic trees,
SQL/parameters, displayed text, and row/subject sets must be independently defined.

### A. Condition-builder unit tests

Assert the complete `AeDrilldownCondition`:

```text
AeDrilldownCondition
├── expected row_predicate
└── expected derived_subject_scope (optional)
```

Cover Any AE, SOC, PT, treatment-specific and Total cells; numerator,
same-universe denominator, and Population denominator; Dataset/Population filters;
empty filters; `exclude` and `uncoded`; mixed missing policy; numeric, quoted and
Unicode values; `USUBJID` non-missing; and Worst Grade hierarchy eligibility plus
derived scope.

### B. SQLite renderer tests

Test explicitly constructed row-predicate trees independently for SQL and parameters,
then execute them against synthetic ADAE/ADSL SQLite fixtures. Compare returned rows
and subjects against independently authored expected sets. Population fixtures must
omit SOC/PT columns. Verify all user values remain bound parameters.

### C. Display renderer and Worst Grade resolver tests

Display tests receive a complete `AeDrilldownCondition` directly and assert the real
row WHERE plus the derived-scope description, especially `Uncoded`, Population
denominator, and Worst Grade. Resolver tests receive a directly constructed
`DerivedWorstGradeSubjectScope`, not an original cell, and assert expected
`eligible_subjects` from synthetic `ae_worst_grade_subject_scope` data.

### D. Controller and pre-refactor regression tests

Controller integration tests prove one condition object per drill-down action, that
the same object feeds SQLite, Display, and the runtime scope resolver, and that
`set_where_display()` remains read-only. Preserve async worker, stale-tab,
cancellation, query failure, zero-result, and temporary cleanup behavior. Keep
existing AE, Worst Grade, Configuration JSON, SAS codegen, and Controller tests, and
compare representative pre-refactor row/subject expectations for both standard AE
and Worst Grade drill-downs.

## 11. Validation strategy

The implementation phase must run, in order:

1. condition-builder, SQLite renderer, Display renderer, and Worst Grade resolver
   tests;
2. AE Drill-down, Worst Grade, and Controller tests;
3. Configuration JSON and existing SAS codegen regression tests;
4. `ruff check`, `ruff format --check`, and `compileall` for changed files;
5. the full Viewer unittest suite;
6. a Qt offscreen synthetic flow covering standard numerator, numerator subjects,
   same-universe denominator, Population denominator, and Worst Grade derived scope.

No new real SAS execution is required by this phase because SAS Generator
integration is explicitly not implemented. Existing SAS codegen regression must
remain passing. Windows manual acceptance is `NOT RUN` unless it is actually
executed on Windows 11.

The following evidence categories must remain separate:

* implementation complete;
* automated tests passed;
* generated SQL/WHERE/SAS artifact inspected;
* real SAS validation passed;
* Windows user acceptance passed.

## 12. Performance and observability

* Build the condition once per Drill-down click; do not parse or resolve the same
  filter repeatedly for each renderer.
* Keep SQL parameter binding and existing SQLite indexes/query shape.
* Do not load the full source dataset into Python to render a WHERE string.
* Keep query generation in the existing Worker path.
* Error messages should identify renderer, variable, or condition node when a
  condition cannot be rendered.
* Diagnostic output must not include patient-level values or credentials.

## 13. Risks and mitigations

| Risk | Mitigation |
| --- | --- |
| SQL and display semantics still diverge | One `AeDrilldownCondition` contains `row_predicate`; SQLite and Display consume that same object. |
| Existing Filter AST cannot represent a new node | Keep `SourceFilter(original_text, compiled_filter)` opaque and separate from AE semantic nodes. |
| Worst Grade records are incorrectly reduced to grade-matching rows | Keep `derived_subject_scope` parallel to the row predicate and let the resolver consume that specification. |
| Worst Grade resolver reconstructs scope from the cell | Pass only `condition.derived_subject_scope` to the resolver in the new Controller path; test resolver input directly. |
| Patient-level identifiers leak into the AST | Restrict the scope object to stable semantic fields; resolve `eligible_subjects` only at runtime. |
| Population denominator accidentally receives SOC/PT | Build denominator context explicitly and test against an ADSL schema without SOC/PT. |
| Query Tab tries to reapply source predicates | Keep `set_where_display()` read-only and test the result-tab lifecycle. |
| Codegen output changes unexpectedly | Keep SAS Generator and persisted Configuration JSON explicitly unchanged; run existing codegen regressions. |
| Large conditions or repeated rendering affect responsiveness | Construct once, render cheaply, and keep background query execution unchanged. |

## 14. Implementation order

1. Confirm this plan and the `docs/decisions.md` entry.
2. Add the immutable `VariableRef`, row-predicate nodes, `DerivedWorstGradeSubjectScope`,
   and top-level `AeDrilldownCondition` contract.
3. Implement the builder so it composes existing `CompiledFilter` leaves and all
   current hierarchy eligibility clauses without changing business rules.
4. Implement the SQLite renderer for `condition.row_predicate` only, preserving the
   `(sql, parameters)` contract.
5. Implement the Display renderer for the complete condition and its optional scope
   description; migrate compatibility wrappers to delegate to the shared builder.
6. Integrate the Controller so one action builds one condition, then passes its row
   predicate to SQLite, the complete object to Display, and its derived scope to the
   Worst Grade resolver.
7. Update the resolver to consume `DerivedWorstGradeSubjectScope` directly, without
   reconstructing semantics from the original cell.
8. Add the layered builder, renderer, resolver, Controller, and regression tests.
9. Run targeted checks, affected-module checks, lint/format/compileall, full tests,
   and the Qt offscreen synthetic flow.
10. Update README, `docs/decisions.md`, and `docs/updates.md` with actual results,
    deviations, and remaining validation. Do not change SAS Generator integration.

## 15. Acceptance criteria

* [x] `AeDrilldownCondition` explicitly separates `row_predicate` and optional
  `derived_subject_scope`.
* [x] Row-predicate nodes carry sufficient `VariableRef` identifier/type metadata
  for renderer semantics.
* [x] The Controller builds exactly one `AeDrilldownCondition` per action.
* [x] SQLite consumes only `condition.row_predicate` and returns only SQL plus
  bound parameters.
* [x] Display consumes the same complete condition object.
* [x] Worst Grade resolver consumes `condition.derived_subject_scope` and does not
  independently reconstruct scope semantics from the original cell.
* [x] Actual contributing subject IDs remain runtime artifacts and are never stored
  in the condition AST.
* [x] `build_cell_filter()` and `build_cell_where_text()` remain compatibility
  wrappers that delegate to one shared builder.
* [x] Numerator and denominator conditions preserve current row-level semantics.
* [x] Population N conditions use Population Filter/Treatment and never add SOC/PT.
* [x] `Uncoded`, Unicode, quoted, numeric, missing-subject and empty-filter cases
  have explicit tests.
* [x] Standard AE Drill-down rows are unchanged before and after the refactor.
* [x] Worst Grade derived-subject behavior remains unchanged and is represented
  explicitly rather than flattened into an incorrect row predicate.
* [x] Existing Worst Grade hierarchy eligibility clauses remain part of the row
  predicate.
* [x] `SourceFilter` reuses `CompiledFilter` plus original text; no duplicate
  FilterEngine or WHERE compiler is introduced.
* [x] Query Tab WHERE text is rendered from the same condition object as the query.
* [x] Source SAS7BDAT/XPT files remain read-only and temporary result lifecycle is unchanged.
* [x] Persisted Configuration JSON v1 remains unchanged.
* [x] SAS Generator remains unchanged in Phase 1.
* [x] Targeted tests, affected-module tests, and full regression tests pass.
* [x] Synthetic Qt/offscreen tests confirm rows and displayed WHERE conditions match.
* [x] Windows validation is not claimed unless actually executed on Windows 11.
* [x] `docs/decisions.md` explains implementation decisions and `docs/updates.md`
  records what was actually implemented and validated.

## Plan confidence

**High for the standard AE SOC/PT path.** The current `build_cell_filter()`,
`build_cell_where_text()`, Controller flow, query builders, Filter AST, SAS Filter
renderer, and related tests were inspected directly.

**Implementation contract finalized:** the top-level condition separates row
predicate from optional derived subject scope; `VariableRef` carries identifier and
type semantics; and the Worst Grade resolver consumes the scope from the same
condition object. The implementation may choose equivalent frozen dataclasses, but
must not reopen these boundaries without a new decision.

This document began as a planning-only contract. The dated implementation record below
supersedes that initial status without changing the approved business semantics.

## Implementation status — 2026-12-12

The approved Phase 1 implementation is complete for the standard AE Drill-down and
Worst Grade resolver path. The new immutable condition model lives in
`clinical_data_viewer/ae_table/conditions.py`; the Controller builds one condition per
action and passes the same object to the SQLite renderer, Display renderer, and Worst
Grade scope resolver. Compatibility wrappers remain available and delegate to the
shared builder. No FilterEngine, persisted Configuration JSON v1, SAS Generator, or AE
statistical rule was changed.

Validation completed:

* Focused condition, resolver, controller, architecture, AE Table, and Worst Grade
  tests passed (24 tests in the focused follow-up run).
* Full Viewer regression passed: 558 tests, 2 skipped, under Qt offscreen.
* Ruff check, targeted Ruff format check, compileall, and `git diff --check` passed.
* Repository-wide Ruff format check remains limited by pre-existing formatting drift in
  unrelated files; no unrelated files were reformatted.

Remaining acceptance:

* Windows 11 manual validation has not been executed and is not claimed.
