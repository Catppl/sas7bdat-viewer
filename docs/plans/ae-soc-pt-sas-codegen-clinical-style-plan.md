# AE SOC/PT SAS Code Generation — Clinical-Style Refactor Plan

**Status:** Awaiting approval. This document is a plan only; production code and
tests are not changed by this plan.

**Execution note:** The plan was subsequently approved and implemented as
described in the implementation record at the end of this document. The
original status is retained as the pre-implementation record.

**Scope:** Standard AE Table SOC/PT SAS generation only. This plan does not
redesign the AE Table Builder, Python reference engine, persisted artifacts,
drill-down conditions, or any other Table Builder.

## 1. Goal

Refactor the generated SAS program so that it reads like a conventional
clinical-programming AE summary while preserving the existing calculation and
output contract exactly.

The generated program should make the following analysis levels immediately
recognizable:

```text
Any AE       -> count(distinct subject)
SOC          -> count(distinct subject) grouped by treatment, SOC
SOC + PT     -> count(distinct subject) grouped by treatment, SOC, PT
```

The refactor is a SAS code-generation/style/structure change. It is not a
statistical-method change and is not a general SAS generator framework
redesign.

## 2. Current implementation evidence

The current flow is retained:

```text
AE configuration / assembled runtime mapping
        -> SasAeTableGenerator._prepare()
        -> Jinja2 context
        -> ae_table.sas.j2
        -> generated SAS program
```

The inspected implementation establishes these boundaries:

* `clinical_data_viewer/codegen/sas/ae_table_generator.py` validates the AE
  JSON v1 contract and prepares the template context.
* `clinical_data_viewer/codegen/sas/filter_renderer.py` remains the source of
  SAS filter expressions. The generator must not fall back to inserting raw
  filter text.
* Treatment levels are discovered by the generated SAS program from the
  denominator universe. The persisted Python `resolved_levels` snapshot is not
  the SAS generator's ordering authority.
* `_raw_value()` deliberately avoids `VVALUE()` and preserves raw-value
  semantics for numeric and character treatment, subject, SOC, and PT values.
* The template currently creates `ae0`, optional `pop0`, `trt`, `denom`,
  `any_freq`, `soc_freq`, `soc_total`, `pt_freq`, `pt_total`, hierarchy-order
  tables, `items`, several long-result pass-through tables, and a dynamically
  widened final table.
* Existing tests assert runtime treatment discovery, runtime SOC/PT ordering,
  distinct-subject counts, AST-rendered filters, XPT handling, independent
  SOC/PT missing policies, numeric treatment handling, population treatment
  independence, split-artifact assembly parity, and dynamic output labels.

The refactor must review each intermediate member before removing it. A member
may be removed only when its business meaning is represented by an equivalent,
more readable SAS step and the independent semantic tests remain valid.

## 3. External style references

The following SAS-authored references are style and structure references, not
code to copy verbatim:

* [SAS Global Forum 2008, Paper 088-2008 — Labor-Saving SQL Constructs](https://support.sas.com/resources/papers/proceedings/pdfs/sgf2008/088-2008.pdf), especially the section on summarizing distinct values within grouping levels. It is useful for identifying unnecessary DATA/PROC boundaries and for presenting grouped distinct counts directly.
* [SAS PROC SQL summary functions](https://support.sas.com/documentation/cdl/en/proc/61895/HTML/default/a002473699.htm), including `COUNT(DISTINCT expression)` and grouped summary semantics.
* [SAS PROC TRANSPOSE syntax](https://support.sas.com/documentation/cdl/en/proc/61895/HTML/default/a000063662.htm), [ID](https://support.sas.com/documentation/cdl/en/proc/61895/HTML/default/a000063668.htm), and [IDLABEL](https://support.sas.com/documentation/cdl/en/proc/61895/HTML/default/a000063672.htm) documentation. These define the gate for replacing generated SQL CASE columns while preserving `col1...colN` and treatment labels.
* SAS-hosted AE summary examples using SOC, preferred term, treatment, `n (%)`, `PROC SQL`, and `PROC REPORT`. These are used to recognize conventional source-preparation, denominator, summary, and presentation boundaries; historical macro architectures are not copied merely because they are familiar.

## 4. Frozen business and compatibility contract

The following behavior is out of scope for change:

* distinct `USUBJID` numerator counts for Any AE, SOC, and PT;
* Same-universe N versus Population N and their independent filters;
* Population treatment variable differences from the AE treatment variable;
* denominator totals and all Total rows, which are recomputed distinct-subject
  counts rather than sums of treatment columns;
* runtime treatment discovery and treatment ordering;
* runtime SOC/PT hierarchy ordering: descending Total frequency followed by
  case-insensitive alphabetical tie breaking;
* independent SOC and PT missing policies (`exclude` or `Uncoded`);
* treatment-missing error behavior and subject-missing exclusion;
* raw-value, numeric-treatment, character-treatment, quoted-value, Unicode,
  and XPT/SAS7BDAT behavior;
* configured percentage digits, half-up rounding, and zero-denominator
  display `0 (—)`;
* AST-based rendering of AE and population filters;
* generated output dataset name, `item` column, `col1...colN` column contract,
  treatment labels, and Total-as-last-column behavior;
* Python Engine, AE Worst Grade, AE drill-down, Table Artifact persistence,
  SQLite result storage, GUI behavior, and other Builder generators.

The generated SAS remains preview/save-only. It is not executed by
SASDataViewer.

## 5. Target generated-program organization

The target shape is a readable sequence of clinical analysis sections:

```text
concise header
source/population LIBNAME setup
/* Prepare analysis data */
AE source preparation and canonical values
population preparation when Population N is selected
/* Denominators */
runtime treatment levels and distinct-subject denominator counts
/* AE counts */
Any AE, SOC, and SOC + PT summaries
/* SOC/PT order */
runtime Total-frequency ordering and row construction
/* Build long result */
frequency + denominator + n (%) display values
/* Final table */
long-to-wide materialization and labels
```

The exact number of SAS members is not a goal. The goal is that every retained
member has a visible business purpose and that pass-through members are not
created solely by the generic renderer.

## 6. Planned template changes

### 6.1 Concise header and comments

Replace the current configuration dump with a short header such as:

```sas
/*
  AE Summary by System Organ Class and Preferred Term
  Generated by SASDataViewer
*/
```

The source member may remain when it helps a programmer identify the input.
Remove internal implementation metadata such as `Reference engine:
python_ae_soc_pt_v1`, serialized policy dumps, and runtime-sorting explanations
from the generated comment block. Those details remain in the persisted
configuration/artifacts.

Keep comments only at meaningful section boundaries (`Prepare analysis data`,
`Denominators`, `AE counts`, `SOC/PT order`, `Final table`). Do not add comments
that merely narrate an individual `SET`, `JOIN`, or assignment statement.

### 6.2 Source preparation and canonical values

Review `_trt`, `_trt_key`, `_soc`, `_soc_key`, `_pt`, `_pt_key`, and `_subjid`
one variable at a time.

* Remove a canonical variable only if direct use of the original column is
  proven equivalent for all supported input types and policies.
* Retain canonical values where they protect numeric treatment support, raw
  rather than formatted comparison, case-insensitive alphabetical keys,
  Unicode/quoted values, missing mapping, or different AE/population treatment
  variables.
* Keep `length` before `SET` and keep filters generated from the AST.
* Preserve treatment-missing error handling and subject-missing exclusion.

This is a readability review, not permission to remove the canonical-value
layer for cosmetic reasons.

### 6.3 Runtime treatment levels and denominators

Treatment levels must continue to be discovered at SAS runtime from the
configured denominator universe:

```text
runtime denominator source
        -> distinct treatment values
        -> stable treatment order/labels
        -> denominator counts and result columns
```

Do not use Python `resolved_levels` as a fixed SAS ordering input. Reduce
`trt`, `trt_order`, `trt_label`, macro labels, or related members only when the
replacement still preserves dynamic treatment count, character/numeric raw
values, labels, population treatment variables, and Total-last behavior.

Denominator logic remains visibly separate from event frequencies:

* Same-universe N uses the configured AE analysis universe and is not filtered
  by SOC/PT.
* Population N uses the independent population filter and population treatment
  variable and is not filtered by SOC/PT.
* All denominator and Total counts remain distinct-subject counts.

### 6.4 Explicit Any AE, SOC, and PT summaries

The generated program should expose the three clinical summary levels with
straightforward `PROC SQL` aggregation using `COUNT(DISTINCT ...)`. It may
combine compatible SQL statements into one `PROC SQL` phase, but it must not
hide the three levels inside an opaque generic macro.

The final implementation may use separate readable members (`ae_any`, `ae_soc`,
`ae_pt`) or one clearly structured long summary. The selection must be based on
which form makes the denominator, missing-policy, Total, and runtime-order
semantics easiest to audit.

### 6.5 Remove the `dictionary.tables` Any-AE trick

The current `items` query materializes the Any AE row by querying
`dictionary.tables` only to obtain one row. This is a generator artifact and
must be removed.

The preferred replacement is an explicit one-row DATA step (or another direct,
portable constant-row construction verified in the target SAS environment) that
creates the Any AE item only when `include_any_ae` is enabled. It must not use
metadata tables as a one-row source, and `include_any_ae=false` must continue to
omit the row entirely.

### 6.6 Runtime SOC/PT ordering

Keep hierarchy ordering visibly derived from current runtime Total frequencies:

```text
SOC: descending Total frequency, case-insensitive alphabetical tie break
PT : within SOC, descending Total frequency, case-insensitive alphabetical tie break
```

Do not consume `resolved_hierarchy` as a fixed order. Simplify `soc_order`,
`soc_order2`, and `pt_order` only if the resulting SAS still exposes the same
ordering and row numbers for ties, missing policies, Unicode, and empty levels.

### 6.7 Long result and final widening

Review the current `items -> long0 -> long_total -> long1 -> long` chain and
remove pass-through members where they add no business meaning. A preferred
shape is:

```text
items / runtime hierarchy
        + denominator and frequency summaries
        -> one auditable long result
        -> n (%) display values
        -> final wide result
```

The implementation must not combine separate Total calculations into a macro
that obscures the distinct-subject Total contract.

The final widening must first receive a small proof-of-concept evaluation of
`PROC TRANSPOSE` using `BY`, `ID`, `IDLABEL`, and `PREFIX=col`. It may replace
the generated `max(case when ...)` SQL only if it preserves all of the
following:

* contiguous treatment order and dynamic treatment count;
* treatment labels and `col1...colN` names;
* Total as the last column;
* item/row ordering and stable output schema;
* empty frequencies and `0 (—)` values;
* output compatibility with the existing Viewer result contract.

The public output schema is an exact compatibility gate, not merely a visual
similarity check. If `PROC TRANSPOSE` is adopted, the configured output dataset
must contain only the existing public columns:

```text
item, col1, col2, ..., colN
```

with Total last when enabled. Intermediate helper columns such as `_NAME_`,
`_LABEL_`, `row_order`, `trt_order`, `row_type`, `soc`, `pt`, and `indent` may
exist in WORK members, but must not leak into the final configured output.
The exact item indentation/display text, row order, dynamic treatment count,
treatment labels/order, empty-frequency values, and `0 (—)` representation
must remain unchanged. If restoring this schema requires brittle post-
processing, retain the current dynamic widening and document why; shorter SAS
is not sufficient justification for adopting TRANSPOSE.

If the proof cannot preserve the contract cleanly (for example, because ID
values, labels, or ordering require brittle post-processing), retain the
dynamic SQL widening and document that deviation. A shorter program is not a
success if it changes the public output.

### 6.8 SQL phase boundaries and cleanup

Combine adjacent SQL operations when they form one natural analysis phase, but
do not combine unrelated denominator, event-frequency, ordering, or output
logic merely to reduce line count. Keep the program executable and reviewable
in sequential sections.

Any cleanup must remove only intermediate WORK members. It must never remove
the final output or alter the existing result lifecycle.

## 7. Python generator boundary

`SasAeTableGenerator` remains a JSON validator, context preparer, and Jinja2
renderer. The likely implementation is template-focused; context changes are
allowed only when required by the selected SAS structure (for example, a
transpose-specific label/order field).

The generator must continue to:

* reject unsupported contracts rather than silently changing algorithms;
* use `sas_filter_expression()` for both AE and population filters;
* validate source kind/format and variable metadata;
* ignore persisted `resolved_hierarchy` as a fixed sort input;
* preserve the existing assembled runtime configuration and artifact loader
  boundaries.

No Python Engine, configuration schema, artifact schema, or shared renderer
refactor is part of this plan.

## 8. Test plan

### 8.1 Existing semantic tests remain authoritative

Keep and update only affected structural assertions in
`tests/test_ae_table_sas_codegen.py`; do not weaken semantic coverage. The
following cases must continue to pass:

* runtime treatment discovery and labels;
* dynamic treatment columns and Total-last behavior;
* Any AE, SOC, and PT distinct-subject counts;
* Same-universe and independent Population N filters;
* different AE/population treatment variable names;
* numeric and character treatment raw-value handling;
* runtime SOC/PT sorting and case-insensitive ties;
* independent SOC and PT `exclude`/`Uncoded` policies;
* combined AST filters and XPT input;
* zero denominator display and configured percentage precision;
* split-artifact assembly parity and legacy runtime configuration compatibility.

Tests must assert structural intent rather than insignificant whitespace.

### 8.2 New style-regression tests

Add focused assertions for the deliberate style contract, as applicable to the
chosen implementation:

* generated code has a concise AE summary header;
* it does not contain `Reference engine: python_ae_soc_pt_v1` in the header;
* it does not use `dictionary.tables` to create Any AE;
* meaningful section markers remain, while the old configuration-dump comments
  and excessive statement-by-statement narration are absent;
* Any AE/SOC/PT aggregation remains visibly based on `count(distinct ...)`;
* if `PROC TRANSPOSE` is adopted, it appears in the generated program and the
  dynamic `%macro ae_columns` is absent;
* if the transpose proof fails, the test records the documented reason and
  protects the retained dynamic-column contract instead;
* no unrendered Jinja markers or unsupported Python-resolved hierarchy order
  appear in generated code.

Do not replace these focused tests with a brittle full-string snapshot.

### 8.3 Optional representative fixture

If review benefits from a stable human-readable sample, add
`tests/fixtures/ae_table_standard_expected.sas` for a configuration containing
Population N, independent population filter, AE filter, Any AE, Total,
character treatment, one decimal digit, and independent missing policies.
The fixture must be regenerated by the formal Jinja2 generator; semantic unit
tests remain the primary oracle.

### 8.4 Real SAS differential acceptance

Generator structural/regression tests and real SAS execution are separate
validation layers. Passing Python tests or string/structure assertions proves
that the generator contract is exercised; it does not prove that SAS produces
statistically equivalent output.

The final acceptance layer must use a fully synthetic fixture and the same
configuration for both the Python reference engine and the generated SAS
program. The fixture must include, at minimum:

* multiple AE records for one `USUBJID`;
* one subject contributing to multiple PTs within one SOC;
* duplicate records for the same PT;
* at least two treatment groups;
* independent AE and Population filters;
* Population N and Same-universe N scenarios;
* missing SOC, missing PT, and `Uncoded` behavior;
* Total and a feasible zero-denominator case;
* SOC/PT Total-frequency ties requiring alphabetical tie breaking.

When a real SAS runtime is available, execute the generated program and compare
the Python and SAS results independently for:

* row order and item text/indentation;
* treatment column order and labels;
* `col1...colN` values and `n (%)` display text;
* Total values and placement;
* SOC/PT hierarchy ordering and tie breaks.

The differential harness must compare result data, not generated source text,
and must record the SAS version/maintenance level and input fixture identity.
If no SAS runtime is available, the status remains explicitly:

```text
Automated generator regression: passed
Real SAS differential validation: pending
```

The pending state is not a reason to block plan approval or template work, but
no real SAS execution or statistical-equivalence claim may be made without
actual execution evidence.

## 9. Implementation phases and reviewable commits

No phase below is authorized by this plan alone. Each phase requires approval
and must preserve the current worktree's unrelated changes.

### Phase 0 — Baseline and structural review

Record the current generated program shape, run the focused generator tests,
map each intermediate member to a business requirement, and perform the
`PROC TRANSPOSE` feasibility proof-of-concept. No production behavior changes.

### Phase 1 — Header, comments, and section boundaries

Simplify the header and comments, consolidate only natural adjacent SQL phases,
and retain all current calculation members. Add style assertions without
changing business semantics.

### Phase 2 — Explicit clinical summaries

Remove the `dictionary.tables` Any-AE construction, make Any AE/SOC/PT
`COUNT(DISTINCT ...)` sections obvious, and simplify only proven pass-through
members. Re-run all AE semantic tests before proceeding.

### Phase 3 — Long-to-wide implementation

Simplify the long-result chain and adopt `PROC TRANSPOSE` only if the proof
preserves the complete output contract. Otherwise retain dynamic CASE widening
with a documented deviation and focused regression coverage.

### Phase 4 — Fixture, documentation, and final regression

Add or refresh the optional representative fixture, record removed complexity
and intentionally retained complexity, run all validation gates, and perform
human review of the generated SAS. Do not touch unrelated Builder generators.

Recommended commit boundaries are one commit per phase, with a separate test
or fixture commit only when that separation makes review clearer.

## 10. Validation and claim boundaries

For each implementation phase, run the focused AE SAS generator tests first,
then affected Table Builder/codegen tests. These are the structural/regression
layer. At final completion run:

```text
python -m unittest tests.test_ae_table_sas_codegen -v
python -m unittest discover -s tests -v
ruff check clinical_data_viewer tests run.py
ruff format --check <changed Python files>
python -m compileall -q clinical_data_viewer tests run.py
git diff --check
```

The exact affected test selection may include AE configuration, artifact,
controller, and codegen regression tests. If no real SAS runtime is available,
report `Automated generator regression: passed` only when those tests pass and
report `Real SAS differential validation: pending`. Do not claim SAS execution,
Windows acceptance, clinical-data validation, or statistical equivalence
without the separate differential run described in section 8.4.

## 11. Risks and stop conditions

Stop and document a deviation before proceeding if any change would require:

* changing the AE JSON v1 schema, artifact contract, or output dataset/column
  names;
* using Python `resolved_hierarchy` or resolved treatment levels as SAS
  authority;
* changing denominator, Total, missing, rounding, sorting, or filter semantics;
* removing canonical variables without proof across numeric/character,
  Unicode, quoted, missing, and source/population treatment cases;
* replacing dynamic widening without proving `PROC TRANSPOSE` output schema;
* modifying the Python AE engine, drill-down AST, shared FilterEngine, artifact
  layer, or unrelated Builder modules;
* changing SAS error/warning behavior or silently deleting records.

Known validation limitation before implementation: this repository does not
provide a real SAS runtime in the normal test command. A real SAS syntax and
execution check remains a separate, explicitly reported acceptance layer.

## 12. Acceptance criteria

The implementation may be considered complete only when all applicable items
are evidenced:

- [ ] AE calculation and output semantics are unchanged.
- [ ] Generated SAS has a concise header and meaningful section boundaries.
- [ ] Internal reference-engine/configuration dumps are absent from generated
      comments.
- [ ] Any AE, SOC, and SOC + PT distinct-subject calculations are obvious.
- [ ] The `dictionary.tables` Any-AE one-row trick is removed.
- [ ] Runtime treatment discovery remains authoritative and dynamic.
- [ ] Population and Same-universe denominator logic remains independent and
      visibly separate from SOC/PT event filters.
- [ ] Total is recomputed from the appropriate distinct-subject universe.
- [ ] Runtime SOC/PT sorting and independent missing policies are unchanged.
- [ ] Numeric/character treatment, raw-value, Unicode, quoted-value, and XPT
      behavior remain covered.
- [ ] AST filters still render through the shared SAS filter renderer.
- [ ] Intermediate datasets are reduced only where their business meaning is
      preserved.
- [ ] `PROC TRANSPOSE` replaces dynamic CASE widening only if all output
      contract checks pass; otherwise the retained deviation is documented.
- [ ] If `PROC TRANSPOSE` is adopted, the final public dataset contains exactly
      `item`, `col1...colN` (Total last when enabled), with no helper columns
      leaked from intermediate WORK members.
- [ ] Existing semantic tests and new structural style tests pass.
- [ ] Python Engine, Table Artifact persistence, AE drill-down, and unrelated
      Builders are untouched.
- [ ] Generated SAS was reviewed; real SAS execution is claimed only if run.
- [ ] Structural/regression validation is reported separately from real SAS
      differential validation, and the latter is explicitly pending when no
      SAS runtime was used.
- [ ] When executed, the synthetic Python-vs-SAS differential comparison
      covers duplicate subjects/records, filters, denominator modes, missing
      and Uncoded values, Total, zero denominator, and hierarchy ties.
- [ ] The implementation note lists removed complexity and intentionally
      retained complexity.

## 13. Implementation note required before final commit

Before the implementation commit, add a concise note (in the implementation
record or final report) with two lists:

### Removed complexity

List only items actually removed, such as the metadata-table Any-AE trick,
unnecessary pass-through long members, verbose generator metadata comments,
or the dynamic column macro if a proven transpose replacement is adopted.

### Complexity intentionally retained

Explain members retained for correctness, such as canonical treatment/SOC/PT
values, case-insensitive tie keys, runtime treatment discovery, separate
population denominators, and explicit Total recomputation.

This note prevents a shorter generated program from being mistaken for a more
correct one.

## 14. Implementation record — 2026-12-14 luna5.6 high

### Implemented

* Reworked `clinical_data_viewer/codegen/sas/templates/ae_table.sas.j2` into a
  concise clinical-style program with meaningful analysis boundaries.
* Removed the generated configuration dump and internal reference-engine
  comment.
* Consolidated the Any AE, SOC, and PT frequency creation into one readable
  AE-count SQL phase while preserving distinct-subject aggregation.
* Replaced the `dictionary.tables` Any-AE one-row trick with an explicit
  `any_item` DATA step that is emitted only when Any AE is enabled.
* Removed the pass-through `long1` dataset and materialized indentation before
  the final widening step.
* Replaced dynamic SQL CASE-column generation and label macros with
  `PROC TRANSPOSE`, `ID`, `IDLABEL`, and `PREFIX=col`, followed by
  `keep item col:` so helper columns cannot enter the public result.
* Preserved runtime treatment discovery, treatment labels, Total-last order,
  raw canonical values, AST filter rendering, denominator separation, missing
  policies, hierarchy sorting, percentage rounding, and zero-denominator text.
* Removed the now-unused `max_column` template context value.
* Added structural regression tests for the clinical-style boundaries,
  Any-AE construction, transpose contract, public-schema helper-column
  exclusion, and treatment labels.

### Removed complexity

* Verbose generated configuration and reference-engine comments.
* `dictionary.tables` metadata lookup used only to create one Any AE row.
* The `long1` pass-through DATA step.
* Dynamic `%macro ae_columns` SQL CASE generation and the separate treatment
  label macro.

### Complexity intentionally retained

* `_trt`, `_trt_key`, `_soc`, `_soc_key`, `_pt`, `_pt_key`, and `_subjid` remain
  because they preserve raw numeric/character treatment behavior, missing
  mapping, Unicode/quoted values, and case-insensitive hierarchy tie keys.
* Runtime treatment discovery remains data-driven from the denominator universe;
  Python `resolved_levels` and `resolved_hierarchy` remain non-authoritative.
* Separate denominator, Total, SOC/PT frequency, and hierarchy-order members
  remain where they expose independent clinical semantics.

### Tests executed

* Focused AE SAS codegen tests: **16 passed**.
* AE/AE Worst Grade focused regression set: **46 passed**.
* Full Viewer unittest suite: **616 passed, 6 skipped**.
* Ruff check, changed-file format check, compileall, and `git diff --check`:
  **passed**.

### Validation performed

* Generated output was inspected structurally for both Any AE/Total enabled and
  disabled configurations.
* The final DATA step keeps only `item` and `col:` columns, protecting the
  public schema from transpose helper columns.

### Not validated / blocked

* No real SAS runtime is available in this environment. Therefore the status is
  explicitly:

  ```text
  Automated generator regression: passed
  Real SAS differential validation: pending
  ```

* No statistical-equivalence, real SAS execution, Windows acceptance, or
  clinical-data validation claim is made.

### Remaining work

* Run the synthetic Python-vs-SAS differential fixture in a Base SAS
  environment and record SAS version, maintenance level, fixture identity, and
  output comparison evidence before claiming final SAS acceptance.

## 15. Differential validation harness prepared — 2026-12-14 luna5.6 high

The implementation now includes two validation-only helpers:

* `scripts/prepare_ae_sas_differential.py` creates XPT inputs, independent
  Python reference CSVs, column-label expectations, and generated SAS programs
  for Same-universe N and Population N.
* `scripts/compare_ae_sas_differential.py` compares SAS result rows, public
  column order, treatment labels, and values, writing independent mismatch
  details.

The synthetic data covers duplicate records, multiple PTs per subject,
independent AE/Population filters, missing and `Uncoded` hierarchy values,
Total, hierarchy ties, and a treatment with a zero denominator. The helper was
executed locally to generate the fixture and the comparator was self-checked
with identical expected/actual CSVs; no SAS runtime was available, so real SAS
differential validation remains pending.

The treatment-column label expression was also changed to explicit
`CATX(' ', _trt, 'n (%)')` so SAS does not remove the separator while trimming
arguments. This preserves the existing `Treatment n (%)` public label contract.

### Verification correction — 2026-12-14 luna5.6 high

After the label-spacing fix, the focused AE codegen suite passed **16 tests**,
the AE/AE Worst Grade regression set passed **46 tests**, and the full Viewer
suite passed **616 tests with 6 skipped**. Ruff, format, compileall, and
`git diff --check` passed. The two generated fixture scenarios also passed the
comparator self-check; actual Base SAS execution remains pending.
