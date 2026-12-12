# AE Drill-down Condition AST Unification Plan

**Status:** Approved for planning; implementation not started.
**Date:** 2026-12-12
**Scope:** AE Table Builder Drill-down only.
**Related decision:** `docs/decisions.md` — AE Drill-down condition source unification.

## 1. Goal

Unify the business condition used by AE Table Drill-down so that actual filtering,
read-only WHERE display, and future SAS condition generation are derived from one
condition AST rather than separate parallel implementations.

Current behavior:

* `clinical_data_viewer/ae_table/drilldown.py::build_cell_filter()` creates SQLite SQL and parameters.
* `build_cell_where_text()` separately reconstructs a user-readable WHERE string.
* `clinical_data_viewer/controllers/analysis/ae_table.py` sends the first output to the query builder and the second output to the Query Tab.

Desired behavior:

```text
AE Cell / Drilldown Context
        ↓
AeDrilldownCondition AST
        ├── SQLite renderer → SQL + bound parameters
        ├── Display renderer → read-only user-facing WHERE
        └── SAS renderer → SAS condition expression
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
* Define the renderer boundary needed for future SAS generation.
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
* Executing SAS or changing SAS output datasets.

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

### 5.1 Condition model

Add a focused AE condition module, preferably:

```text
clinical_data_viewer/ae_table/conditions.py
```

The implementation may use frozen dataclasses or an equivalent immutable structure.
The model should distinguish semantic nodes from renderer-specific SQL strings.
The minimum node set is:

```text
And(children)
Or(children)
SourceFilter(filter_ast, original_text)
NotMissing(variable)
Equals(variable, value)
```

`SourceFilter` must retain the already validated existing Filter AST/original text;
it must not require reparsing a renderer-generated SQL string. The existing global
Filter parser and serializer remain the source for user-entered Dataset/Population
WHERE expressions.

The builder should return a context-aware condition object:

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

It must select the Population Filter and Population Treatment variable only when
the denominator uses Population N. For numerator and Same-universe denominator
queries, it must use the AE Dataset Filter and AE Treatment variable.

### 5.2 Hierarchy and missing-value semantics

The condition builder must preserve the current rules exactly:

* numerator cells may add SOC and/or PT conditions;
* denominator cells must never add SOC/PT conditions;
* `exclude` missing policy renders a normal equality only for an observed level;
* `uncoded` with value `Uncoded` renders an OR condition matching missing values or
  the literal `Uncoded` value;
* character values are escaped with the existing project conventions;
* numeric values remain numeric and must pass finite/type validation;
* `USUBJID` non-missing remains part of every drill-down condition.

### 5.3 SQLite renderer

Implement a renderer that returns the existing `sql, parameters` contract used by
`CategoricalQueryBuilder` and `AeWorstGradeQueryBuilder`.

Requirements:

* use `quote_identifier()` and bound parameters;
* never concatenate user values into SQL;
* preserve current clause semantics and row counts;
* preserve the current target selection between ADAE and ADSL;
* keep the compatibility wrapper:

```python
def build_cell_filter(...):
    condition = build_ae_drilldown_condition(...)
    return render_sqlite(condition)
```

### 5.4 Display renderer

Implement a renderer that converts the same condition tree to the existing readable
WHERE style, for example:

```text
(SAFFL = "Y") and not missing(USUBJID) and TRT01A = "A"
```

The Query Tab continues to call `set_where_display()` and remains read-only. The
display renderer must not independently decide which business clauses exist.

### 5.5 SAS renderer boundary

Define a SAS renderer over the same semantic nodes. It should reuse the existing
serialized Filter AST and `clinical_data_viewer/codegen/sas/filter_renderer.py`
where possible, while applying SAS identifier/value escaping through existing helpers.

The first implementation may keep the existing AE SAS Generator output unchanged if
the condition AST is not yet part of the persisted generator contract. If the SAS
renderer is enabled in the same phase, generated SAS must be compared against the
existing JSON Filter AST behavior and the existing codegen tests must be extended.

No new SAS statistical logic may be introduced by this refactor.

### 5.6 Worst Grade derived scope

Worst Grade Drill-down is not always a simple row predicate: record-level output may
include all eligible records for subjects whose derived worst-grade scope matches a
cell. The unified model must represent this semantically rather than pretending it is
only `grade = ...`.

Recommended representation:

```text
DerivedWorstGradeSubjectScope(
    scope_type,
    rule_type,
    rule_rank,
    contributing_subjects / resolver reference
)
```

The SQLite renderer may continue to use the current materialized eligible-subject
set and query-builder post-filter. The Display renderer must show the source scope
conditions plus a clear derived-scope description, not a misleading executable
predicate. The SAS renderer must remain a future extension until the Worst Grade
business contract and SAS derivation are approved.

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

* `clinical_data_viewer/codegen/sas/filter_renderer.py` — reuse or extend only if
  the shared condition AST needs a SAS rendering adapter.
* `clinical_data_viewer/codegen/sas/ae_table_generator.py` — only if the approved
  implementation phase connects the new renderer to AE SAS generation; preserve
  existing output contract otherwise.

### Tests

* `tests/test_ae_table.py` — SQL/display parity, denominator, missing-value and
  row-scope regressions.
* `tests/test_analysis_controller.py` — Query Tab receives the renderer output.
* New `tests/test_ae_drilldown_conditions.py` — condition-tree and renderer unit
  tests, if the new module warrants isolated coverage.
* `tests/test_ae_table_sas_codegen.py` — only if SAS rendering changes.

### Documentation

* `README.md` / `README.en.md` — describe the preserved WHERE provenance behavior
  after implementation.
* `docs/decisions.md` — append implementation decisions and deviations.
* `docs/updates.md` — append actual implementation and validation results.

## 10. Testing strategy

### Unit tests

Test that one condition AST renders consistently to:

1. SQLite SQL and parameters;
2. readable WHERE text;
3. SAS expression, when that renderer is enabled.

Required cases include:

* Any AE, SOC, PT, treatment-specific and Total cells;
* numerator versus Same-universe denominator;
* Population N with a different ADSL Treatment variable;
* Dataset Filter and Population Filter independence;
* `exclude` and `uncoded` policies;
* quoted, Unicode and numeric values;
* subject non-missing behavior;
* no SOC/PT added to denominator conditions;
* Worst Grade derived scope metadata.

### Integration tests

Using synthetic ADAE/ADSL SQLite fixtures:

* execute the rendered SQL through the existing query builder;
* compare returned rows/subjects with the pre-refactor expected result;
* verify the displayed WHERE is generated from the same condition object;
* verify the result remains a temporary Query Tab and source data is unchanged.

### Regression tests

Keep all existing AE Table, Worst Grade, Configuration JSON, SAS codegen and
Controller tests. Add a regression test that fails if a future change modifies the
SQL renderer without changing the display renderer contract (or vice versa).

## 11. Validation strategy

The implementation phase must run, in order:

1. focused condition and AE Drill-down tests;
2. AE Table, Worst Grade, Controller, and SAS codegen tests;
3. `ruff check`, `ruff format --check`, and `compileall` for changed files;
4. the full Viewer unittest suite;
5. a Qt offscreen synthetic UI flow covering numerator and Population denominator
   Drill-down;
6. if SAS rendering changes, generated-code inspection and real SAS validation in
   the approved Windows environment.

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
| SQL and display semantics still diverge | Both compatibility functions delegate to one condition builder; parity tests compare all renderers. |
| Existing Filter AST cannot represent a new node | Keep user Filter AST separate from AE semantic nodes and add explicit renderer adapters. |
| Worst Grade records are incorrectly reduced to grade-matching rows | Use a semantic derived-subject-scope node and preserve the current eligible-subject resolver. |
| Population denominator accidentally receives SOC/PT | Build denominator context explicitly and test against an ADSL schema without SOC/PT. |
| Query Tab tries to reapply source predicates | Keep `set_where_display()` read-only and test the result-tab lifecycle. |
| Codegen output changes unexpectedly | Keep SAS renderer behind an explicit phase gate and compare generated programs before enabling it. |
| Large conditions or repeated rendering affect responsiveness | Construct once, render cheaply, and keep background query execution unchanged. |

## 14. Implementation order

1. Confirm this plan and the `docs/decisions.md` entry.
2. Add the internal condition model and explicit semantic node contract.
3. Implement the SQLite renderer and migrate `build_cell_filter()` to delegate to it.
4. Implement the Display renderer and migrate `build_cell_where_text()` to delegate to it.
5. Integrate standard AE Controller Drill-down and preserve Query Tab behavior.
6. Integrate Worst Grade derived-scope semantics without changing subject selection.
7. Add focused parity, edge-case, integration, and Controller regression tests.
8. Decide whether the SAS renderer is enabled in this phase; if yes, integrate it
   through the existing SAS filter renderer and extend codegen tests.
9. Run targeted and full regression checks.
10. Perform synthetic UI acceptance and, only if applicable, Windows/real-SAS validation.
11. Update README, `docs/decisions.md`, and `docs/updates.md` with actual results,
    deviations, and remaining validation.

## 15. Acceptance criteria

* [ ] `build_cell_filter()` and `build_cell_where_text()` delegate to one shared
  AE Drill-down condition builder.
* [ ] Numerator and denominator conditions preserve current row-level semantics.
* [ ] Population N conditions use Population Filter/Treatment and never add SOC/PT.
* [ ] `Uncoded`, Unicode, quoted, numeric, missing-subject and empty-filter cases
  have explicit tests.
* [ ] Standard AE Drill-down rows are unchanged before and after the refactor.
* [ ] Worst Grade derived-subject behavior remains unchanged and is represented
  explicitly rather than flattened into an incorrect row predicate.
* [ ] Query Tab WHERE text is rendered from the same condition object as the query.
* [ ] SAS rendering, if enabled, consumes the same condition source and has
  dedicated codegen tests.
* [ ] Source SAS7BDAT/XPT files remain read-only and temporary result lifecycle is unchanged.
* [ ] Targeted tests, affected-module tests, and full regression tests pass.
* [ ] Synthetic UI acceptance confirms rows and displayed WHERE conditions match.
* [ ] No real SAS or Windows acceptance is claimed without executing those checks.
* [ ] `docs/decisions.md` explains implementation decisions and `docs/updates.md`
  records what was actually implemented and validated.

## Plan confidence

**High for the standard AE SOC/PT path.** The current `build_cell_filter()`,
`build_cell_where_text()`, Controller flow, query builders, Filter AST, SAS Filter
renderer, and related tests were inspected directly.

**Open implementation detail:** the exact internal representation for Worst Grade's
derived subject scope must be finalized before coding, because record-level output
is intentionally broader than a simple grade predicate. This plan requires that
semantic distinction to remain explicit and testable.

This document is a plan only. No production code is changed by this planning update.
