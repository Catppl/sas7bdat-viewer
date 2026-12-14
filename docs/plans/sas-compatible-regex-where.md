# SAS-Compatible Regex WHERE Filtering V1 — Implementation Plan

**Status:** Plan only; production implementation has not started.

**Date:** 2026-12-14

**Scope:** SASDataViewer WHERE filtering, canonical Filter AST, SQLite execution,
SAS rendering, and the existing DatasetTab/DataStore/analysis consumers. This
plan does not authorize code changes until it is reviewed and approved.

## 1. Goal and compatibility boundary

Add two equivalent ways to express a literal SAS PRX match in the existing
SAS-like WHERE editor:

```text
AETERM RE 'headache|migraine'
AETERM NOT RE '^[0-9]{3}-[0-9]{4}$'
PRXMATCH('/headache/i', AETERM) > 0
```

`RE` is Viewer syntax sugar. `PRXMATCH` is the compatibility baseline and is
the only form emitted for SAS. Both inputs must become one normalized semantic
representation, use one validation path, use one execution path, and select
the same `_source_row` values in the same execution context.

SAS PRXMATCH returns the first match position using 1-based positions and
returns `0` when there is no match. V1 will implement that numeric contract,
including position comparisons, rather than returning a Boolean disguised as a
number. This permits `> 0`, `= 0`, `NE 0`, and position checks such as `= 3`
to have honest semantics. A later implementation must not accept a pattern that
can be executed in the Viewer but cannot be rendered as a reliable SAS
PRXMATCH expression.

The plan targets the modified Perl regular-expression behavior used by SAS,
not the full Python `re` or `regex` language. The official SAS references
describe PRXMATCH as returning the first match position and document that SAS
uses a modified Perl 5.6.1 implementation with explicit unsupported features:
[SAS PRX syntax and PRXMATCH reference](https://support.sas.com/documentation/cdl/en/lefunctionsref/63354/HTML/default/p1vz3ljudbd756n19502acxazevk.htm),
[SAS PRX compatibility limitations](https://support.sas.com/documentation/cdl/en/lrdict/64316/HTML/default/a002326488.htm).
The implementation must validate against the target SAS 9.4 environment before
claiming full cross-engine equivalence.

## 2. Current architecture and evidence

### 2.1 WHERE parser and AST

`clinical_data_viewer/where_parser.py` currently provides:

* `Lexer` and `Parser` with precedence `NOT` > `AND` > `OR`;
* `VariableOperand`, `LiteralOperand`, and `FunctionOperand`;
* comparison, `IN`, `BETWEEN`, `LIKE`, `CONTAINS`, `MISSING`, unary-not and
  Boolean nodes;
* quoted strings, doubled-quote escaping, SAS temporal literals, and operators
  such as `EQ`, `NE`, `&`, `|`, and `~`.

The current `Lexer._string()` treats a backslash followed by any character as
an escape and stores only the following character. Therefore
`'^[0-9]\\d$'` can lose its backslashes before parsing. `/` is currently not a
token. `RE` is not a global reserved word, which is important because a real
variable named `RE` must continue to work.

`clinical_data_viewer/filter_ast.py` serializes the parser tree to the
language-neutral JSON filter contract used by Builder configuration and code
generation. Existing AST shapes must remain readable and unchanged for
non-regex expressions.

### 2.2 Runtime compilation

`clinical_data_viewer/filter_engine.py` resolves variables through
`VariableMetadata`, validates numeric/character values, emits SQLite SQL with
bound parameters, and currently supports `INDEX`, `FIND`, `UPCASE`, and
`LOWCASE`. `MissingPredicate` emits character `NULL OR ''` semantics and
numeric `NULL` semantics.

`clinical_data_viewer/data_store.py` is the normal DatasetTab execution path.
It opens read-only SQLite connections directly, applies `_filter_with_display_encodings()`
to replace overridden column references with a correlated
`display_encoding_overrides` lookup, and is used by pagination, counts,
sorting, find, distinct values, compare navigation, and row comparison.

`clinical_data_viewer/csv_exporter.py` and `excel_exporter.py` repeat the
read-only connection pattern and use the same DataStore filter/overlay helpers.
`clinical_data_viewer/statistics.py` also executes compiled filters directly.

`clinical_data_viewer/sqlite_access.py` already centralizes URI/read-only and
attachment helpers, but it currently does not register user-defined functions.
Several Builder engines and Drill-down modules still open SQLite connections
directly. A regex implementation therefore requires an explicit consumer audit,
not only a change to `FilterEngine`.

### 2.3 Dataset values and display encoding

`VariableMetadata` contains `name`, `kind`, `length`, `label`, and `format`.
`SasDatasetReader._create_cache()` stores character values as SQLite `TEXT`
and numeric values as `REAL`; `_source_row` is the stable source identity.
`normalize_value()` converts missing/NaN values to `NULL` but does not apply a
global trim.

For SAS7BDAT, `apply_column_encoding_override()` creates the session-only
`display_encoding_overrides(_source_row, variable, value, encoding)` table.
`DataStore._display_expression_sql()` returns the override value when present,
and `_filter_with_display_encodings()` rewrites compiled column references.
The source file and ordinary cache remain unchanged. XPT uses the sequential
reader and has no SAS7BDAT column-override path.

This means regex execution must receive the same effective value as an ordinary
comparison. The plan must not introduce a second decode table, trim every
value, or silently use raw cache values in an analysis path that already has an
execution snapshot.

### 2.4 UI and copy behavior

`clinical_data_viewer/ui/dataset_tab.py` has `WhereEditor`, `WhereHighlighter`,
`apply_filter()`, `set_where_display()`, and
`set_materialized_where_description()`. Normal applied WHERE is executable;
materialized analysis provenance is read-only and disables Apply. The editor
currently highlights existing keywords and string literals, but not `RE` or
`PRXMATCH`.

`clinical_data_viewer/ui/main_window.py::_apply_filter()` compiles text through
`FilterEngine` and leaves the previous successful state intact on a validation
error. The Edit menu currently has Clear Filter and Filter History only. There
is no existing Copy WHERE action. `DatasetTab.current_where_text()` combines
the applied manual WHERE and column-filter conditions; `where_editor_is_dirty()`
distinguishes unapplied editor text.

`clinical_data_viewer/filter_history.py` persists the original applied text,
not a generated SQL string. This raw history behavior must remain unchanged.

### 2.5 Code generation and analysis consumers

`clinical_data_viewer/codegen/sas/filter_renderer.py` renders serialized Filter
AST nodes for the SAS generators and currently allows only the existing four
function names. `clinical_data_viewer/codegen/r/generator.py` has a separate R
renderer for PROC MEANS. A new PRXMATCH node must be handled explicitly in both
directions: SAS renders it; R either gets a separately validated equivalent or
rejects it with a clear unsupported-feature error. It must never silently omit
the predicate.

Compiled-filter consumers include DataStore, CSV/Excel export, statistics,
PROC MEANS and Vertical PROC MEANS execution/Drill-down, AE Table and Worst
Grade, Categorical, Baseline Characteristics, Rule-Based, Shift Table, Change
from Baseline, Efficacy modules, Listing, and related result Drill-down paths.
The implementation phase must inventory each direct `sqlite3.connect()` that
executes a `CompiledFilter`; result-store connections that only create/read
result tables are not automatically in scope.

## 3. V1 syntax contract

### 3.1 Viewer `RE` syntax

Accepted forms:

```text
<character-variable> RE '<viewer-pattern>'
<character-variable> NOT RE '<viewer-pattern>'
```

Rules:

* `RE` and `NOT RE` are case-insensitive keywords only in the predicate
  position. They are not global reserved words, so `RE = "Y"` remains a valid
  comparison for a variable named `RE`.
* Both single and double quoted pattern strings are accepted with SAS doubled
  quote escaping.
* A Viewer pattern is the pattern body, without PRX delimiters. A trailing
  modifier syntax that is explicitly admitted by the compatibility profile may
  be accepted, but the preferred user form is `(?i)`/`(?m)`/`(?s)` at the start
  for the V1 mapping examples.
* `NOT RE` normalizes to a PRXMATCH position comparison equal to zero.
* No `REGEXP`, `REGEX`, `~`, `!~`, or independent Regex Mode is added.

### 3.2 Native `PRXMATCH` syntax

V1 accepts a literal first argument whose value is a SAS PRX delimited pattern,
and a character variable or explicitly supported character expression as the
second argument:

```text
PRXMATCH('/headache/', AETERM)
PRXMATCH('/headache/i', AETERM) > 0
PRXMATCH('/headache/', AETERM) = 0
PRXMATCH('/headache/', AETERM) NE 0
NOT PRXMATCH('/headache/', AETERM)
```

The first argument may not be a variable, `PRXPARSE()` result, macro expansion,
or another dynamic expression. V1 rejects `PRXPARSE`, `PRXCHANGE`, `PRXPOSN`,
`PRXSUBSTR`, and dynamic pattern IDs. A bare PRXMATCH predicate is normalized
to `PRXMATCH(...) > 0`; `NOT PRXMATCH(...)` remains a Boolean negation or is
normalized to an equivalent `= 0` comparison, but both paths use the same
function execution.

The initial implementation should support a direct character variable. Support
for `UPCASE()`/`LOWCASE()` or another character expression is allowed only if
the same effective-value, type, and SAS rendering contract is proven; otherwise
it is rejected rather than implicitly coercing numeric values to character.

### 3.3 Canonical equivalence

These inputs must produce the same normalized semantic tree:

```text
AETERM RE 'pain'
PRXMATCH('/pain/', AETERM) > 0
```

and these must also be equivalent:

```text
AETERM NOT RE 'pain'
PRXMATCH('/pain/', AETERM) = 0
```

The canonical function argument order follows SAS: pattern first, source
second. `RE` is never retained in the execution AST. Original text remains
available separately for editor/history display, but no executor or renderer
may reconstruct semantics by string replacement.

## 4. Canonical AST and pattern model

### 4.1 Minimal model

Extend the existing parser model rather than create a second regex AST:

```text
PrxPattern(
    body: str,
    modifiers: tuple[str, ...],
    delimiter: str = '/',
)

Comparison(
    left=FunctionOperand(
        name='PRXMATCH',
        arguments=(LiteralOperand(PrxPattern), VariableOperand(source)),
    ),
    operator='>',
    operand=LiteralOperand(0),
)
```

`PrxPattern` is an immutable pattern value carried by the existing
`LiteralOperand`; it is not a renderer-specific SQL string. If the current
typing makes this unsafe, a dedicated immutable PRX pattern operand may be
introduced, but it must serialize into the same language-neutral function
contract. Do not create separate `RePredicate` and `PrxMatchPredicate` executor
paths.

The normalized tree preserves canonical variable names, pattern body, modifier
set/order, Boolean precedence, and numeric position comparison. It does not
store compiled Python regex objects, SQLite connections, display overlays,
patient rows, or mutable UI state.

### 4.2 Serialized Filter AST

`filter_ast.py` should keep every existing node shape stable. A new literal
representation is required only for PRX patterns, for example:

```json
{
  "type": "literal",
  "value_type": "sas_prx_pattern",
  "value": {
    "body": "headache",
    "modifiers": ["i"],
    "delimiter": "/"
  }
}
```

The exact field names may follow existing schema conventions, but the new shape
must be versioned/documented and deterministic. Old persisted Filter ASTs must
continue to load unchanged. A loader that cannot understand a PRX node must
fail explicitly; it must not drop the filter.

### 4.3 One validation/normalization entry point

Introduce a small PRX compatibility module, preferably
`clinical_data_viewer/prx_compat.py` (or an equally narrow name), owning:

* parsing a literal PRX delimiter and modifier suffix;
* converting supported inline modifiers to canonical trailing modifiers;
* validating the V1 compatibility profile;
* escaping/rendering a SAS PRX literal;
* compiling/cache lookup for execution;
* returning SAS-style 1-based match positions;
* rejecting unsupported syntax with a typed error.

`where_parser.py` calls this module for both RE and PRXMATCH. `filter_engine.py`,
the SAS renderer, and any future renderer consume the normalized representation;
none of them independently parse regex text.

## 5. Lexer and pattern parsing plan

The lexer change must be context-aware without changing ordinary string
semantics by accident.

1. Preserve the existing decoded value behavior for ordinary WHERE literals,
   temporal literals, LIKE patterns, and ESCAPE values unless a regression test
   proves the current behavior is incorrect.
2. Retain enough source lexeme information (a raw quoted payload or equivalent
   immutable token field) for a PRX pattern to preserve every backslash. The
   PRX parser, not a global text replacement, owns backslash interpretation.
3. Support doubled quote escaping inside both ordinary strings and PRX pattern
   literals.
4. Parse a native PRXMATCH string such as `'/a\\/b/i'` as a delimiter/body/
   modifier structure. An escaped delimiter remains part of the pattern body;
   an unescaped delimiter closes the pattern. Bare slash-delimited tokens are
   not required unless the parser review proves they are needed by accepted SAS
   input.
5. Do not treat every slash as a new token globally; preserve current syntax
   errors for unsupported slash usage.
6. Reject an unterminated delimiter, unknown modifier, duplicate modifier,
   malformed inline modifier, or unescaped delimiter that makes the pattern
   ambiguous with a `WhereSyntaxError`/`WhereValidationError` containing line
   and column.
7. Verify that the complete path preserves `\\d`, `\\b`, `\\.`, `\\\\`, `\\t`,
   and `\\xNN` from editor input through AST, parameters, execution, history,
   SAS output, and configuration export.

The test suite must prove ordinary WHERE backslash behavior, temporal literals,
LIKE ESCAPE, and doubled quotes are unchanged. No global `replace('\\', ...)`
solution is acceptable.

## 6. SAS PRX Compatibility Profile V1

The profile is a whitelist, not “whatever the Python regex library accepts.”
Each accepted construct must have a SAS differential case before the feature is
called compatible.

### 6.1 Initial candidate support

The first implementation batch should cover and test:

* literal text, alternation, `.`, `.*`, `^`, `$`;
* character classes, ranges, negated classes, ASCII digits;
* grouping and the quantifiers `*`, `+`, `?`, `{n}`, `{n,m}`, `{n,}`;
* `\\d`, `\\D`, `\\w`, `\\W`, `\\s`, `\\S`, `\\b`, `\\B`, escaped dot,
  escaped backslash, tab/newline/carriage-return, and `\\xNN` only where the
  target SAS profile confirms equivalent behavior;
* case-sensitive default and confirmed `i`, `m`, and `s` modifiers;
* the requested mapping from `(?i)pattern`, `(?m)pattern`, `(?s)pattern`, and
  `(?im)pattern` to canonical modifier flags where SAS accepts the equivalent.

Modifier order is canonicalized to a fixed order such as `ims`; duplicates and
unknown flags are rejected. Inline/local modifiers that cannot be represented
as one SAS PRXMATCH literal are rejected, not partially translated.

### 6.2 Explicit exclusions unless differential-tested

Reject, with a specific message, at least:

* dynamic pattern IDs and all PRX functions outside literal PRXMATCH;
* Python-only named groups, Python-specific escapes, and engine-specific
  extensions without a SAS mapping;
* Perl code execution, named-character syntax, `\\p`, `\\P`, `\\X`, `\\G`,
  `/c`, `/g`, `/e`, and unsupported Unicode pattern behavior documented by SAS;
* malformed groups, invalid ranges, invalid quantifiers, catastrophic or
  unbounded constructs that cannot meet the execution deadline;
* a source expression whose type cannot be proven character.

Lookahead, lookbehind, non-greedy matching, non-capturing groups, and numeric
backreferences remain profile candidates. They must be admitted one by one
after both the local compatibility implementation and a real SAS validation
program agree. V1 must not silently accept them merely because an internal
engine compiles them.

### 6.3 Position and error contract

The execution adapter returns:

* `0` for no match;
* `1..n` for the first match position under the selected V1 character-position
  policy;
* a typed error for invalid profile syntax or timeout.

Errors must propagate through SQLite as a user-visible validation/execution
error. They must not be converted into “zero rows.”

## 7. Regex execution engine and SQLite UDF

### 7.1 Engine selection

Evaluate three options during implementation review:

| Option | Benefit | Risk/decision |
| --- | --- | --- |
| stdlib `re` | no new dependency, easy Windows packaging | no per-match timeout; Python Unicode behavior is not SAS PRX; unsafe as the sole V1 engine for untrusted complex patterns |
| third-party `regex` | per-match timeout, bounded execution, richer controls | new runtime/build dependency and still needs SAS compatibility whitelist |
| PCRE-compatible binding | familiar regex behavior | additional native packaging and greater semantic distance from SAS's modified Perl implementation |

The recommended implementation is a small `regex`-backed compatibility layer
with a fixed per-match timeout, only after dependency and Windows packaging
approval. It remains an internal execution tool; the compatibility whitelist
and SAS differential tests define the public language. If adding this dependency
is rejected, the implementation must stop at planning or explicitly narrow V1
to a complexity-bounded profile; it must not claim timeout safety from stdlib
`re` alone.

Use a bounded per-connection or process-safe LRU of compiled patterns keyed by
canonical `(body, modifiers, profile_version)`. The cache must never retain
patient values. Cache size and timeout are constants/settings covered by tests.

### 7.2 UDF contract

Register one scalar function for all execution paths, conceptually:

```sql
sas_prxmatch(?, "AETERM") > 0
```

The pattern is always a bound parameter. User text is never SQL-spliced. The
function returns the numeric SAS position, accepts SQL NULL as missing input,
and applies the documented V1 missing/character policy. If metadata-aware
trailing-space handling requires a third argument, that must be a stable,
non-user-controlled metadata parameter and must be used consistently by both
DataStore and analysis execution; do not silently add a different policy per
module.

Add a narrow registration helper to `clinical_data_viewer/sqlite_access.py`,
for example `register_where_functions(connection, metadata=...)`. The helper
must be idempotent and preserve URI, read-only, PRAGMA, ATTACH, and connection
lifecycle behavior. Do not modify SQLite cache schema.

### 7.3 Registration audit

At implementation time, replace only compiled-filter execution connections with
the helper or call it immediately after opening the connection. The audit must
cover at least:

* every DataStore method: page/count, view index, compare navigation, row
  values, find, distinct, and compare rows;
* CSV and Excel export and `statistics.calculate_statistics()`;
* PROC MEANS/Vertical execution and Drill-down, including execution snapshot
  adapters;
* AE/Worst Grade, Categorical, Baseline, Rule-Based, Shift, Change from
  Baseline, Efficacy, and Listing paths that execute a compiled filter;
* result Drill-down/query builders that execute source compiled filters;
* attached source/population connections where the compiled SQL is executed.

Connections used only to create result tables, write caches, or store filter
history are not required to register the UDF. A focused grep/code review and a
test that executes a PRXMATCH through every supported public route are required
before implementation is complete.

## 8. Character values, missingness, and encoding

### 8.1 Trailing spaces

SAS character variables are fixed-width, while cached SQLite values and
`display_encoding_overrides.value` are ordinary text. The implementation must
first measure with synthetic fixed-width SAS/XPT fixtures whether the current
reader preserves trailing blanks. It must then choose one explicit V1 policy:

* preserve the cached/effective value exactly, with no implicit `STRIP`/`TRIMN`;
* or apply metadata-aware SAS character semantics in the UDF/adapter when the
  cache is demonstrably trimmed, using `VariableMetadata.length` and an
  expression-specific rule.

The choice must be documented and validated against SAS. Never add a global
trim that changes meaningful leading/trailing spaces, tabs, or newlines. Cases
such as `USUBJID RE '001$'`, literal trailing spaces, and `\\s{2,}` must be in
the differential matrix. Compare/Merge and derived datasets must keep their
existing row/value contracts.

### 8.2 Missing values

Define PRXMATCH on `NULL`, empty character, blank-only character, and numeric
NULL explicitly. A NULL source must not crash the UDF. Whether blank-only
values are passed unchanged or normalized is part of the V1 profile and must
match the chosen fixed-width policy. `MISSING()` remains its existing predicate;
PRXMATCH must not silently inherit or alter `MISSING()` semantics.

### 8.3 Unicode and display encoding

Test ASCII, Chinese/Japanese, UTF-8, Shift-JIS-decoded overlays, mixed case,
multibyte characters, character classes, and match positions. Python Unicode
classes are not automatically SAS classes. When a display encoding override is
active, `_filter_with_display_encodings()` must replace the source column inside
the PRXMATCH SQL expression in the same way it replaces ordinary comparisons.
For Builder engines with result-owned effective-value snapshots, the existing
execution adapter must feed the same effective value to the UDF; regex support
must not bypass that boundary.

The plan distinguishes four claims:

1. SAS syntax is accepted.
2. The pattern language is locally executable.
3. Matching is equivalent on the same effective character values.
4. Viewer result rows can be reproduced from the original SAS dataset under
   the same encoding/derived-data context.

Only the claims actually demonstrated by tests and SAS evidence may be made.

## 9. Data flow and affected features

The intended common flow is:

```text
WHERE text (RE or literal PRXMATCH)
        ↓
Lexer / Parser
        ↓
canonical PRXMATCH FunctionOperand + Comparison
        ├── Filter AST serialization (configuration/history contract)
        ├── SQLite compiler → sas_prxmatch(...) + bound parameters
        ├── Display/original text handling
        └── SAS renderer → PRXMATCH('/body/modifiers/', variable)
```

For normal DatasetTab execution:

```text
canonical CompiledFilter
        ↓
DataStore display-encoding adapter
        ↓
read-only SQLite connection with UDF registered
        ↓
pagination / sort / count / find / distinct / compare / export
```

For analysis modules:

```text
typed Config + DatasetHandle / existing execution snapshot
        ↓
compiled Filter AST and module-specific effective-value adapter
        ↓
SQLite connection with the same UDF
        ↓
Engine calculation and Drill-down source rows
```

The feature must not change AE Condition AST, PROC MEANS execution snapshots,
Rule-Based Scope, Categorical semantics, denominator definitions, or any
Table Builder business rules. It only adds a shared WHERE predicate capability
and ensures existing effective-value adapters do not lose it.

Column filters continue to produce ordinary canonical WHERE text through
`column_filters.py`; combining a column filter with RE uses the existing AND
composition. Compare pair-preserving selection and Merge's explicit behavior
of not applying input-tab WHERE remain unchanged.

## 10. SAS renderer and R boundary

### 10.1 SAS output

Extend `clinical_data_viewer/codegen/sas/filter_renderer.py` to render the
canonical function, never the raw `RE` text. Examples:

```text
AETERM RE '(?i)headache|migraine'
→ PRXMATCH('/headache|migraine/i', AETERM) > 0

AETERM NOT RE 'pain'
→ PRXMATCH('/pain/', AETERM) = 0
```

The renderer must preserve the normalized body and modifiers, escape SAS string
quotes, and choose/escape a delimiter according to the compatibility profile.
If a body contains a delimiter that cannot be safely represented under the V1
SAS profile, generation fails explicitly rather than emitting a misleading
program. Rendering must preserve Boolean parentheses, comparison operators,
and source variable names. No module may implement a second RE-to-PRXMATCH
string conversion.

### 10.2 R output

R generation is not the compatibility baseline. `codegen/r/generator.py` must
recognize the new serialized node. V1 should either:

* implement a separately tested `grepl`/position adapter with documented
  differences; or
* reject a PRXMATCH filter with a clear “R generation does not support the V1
  SAS PRX predicate” error.

The recommended first implementation is explicit rejection unless a focused R
contract is approved. Existing non-regex R output must remain byte/semantic
equivalent. Silent omission or an unverified `grepl` substitution is forbidden.

## 11. Copy SAS WHERE design

Add explicit copy actions only after the canonical AST and renderer exist:

* **Copy SAS WHERE**: renders the currently successful complete applied
  condition, including manual WHERE and column-filter predicates, as SAS
  PRXMATCH syntax.
* **Copy Viewer WHERE**: copies the original applied Viewer text, including RE
  syntax, for editing/reuse in the Viewer.

Normal table Ctrl+C remains ordinary cell copying. The action must use the
current applied state, not dirty editor text. `DatasetTab.current_where_text()`
is the starting source, but implementation must ensure the text is canonicalized
and parsed with the same variables before rendering. Invalid or unapplied text
must never be presented as successful SAS output. For read-only materialized
analysis tabs whose displayed WHERE references source columns, the Copy SAS
action is disabled or clearly marked provenance-only according to the existing
`set_materialized_where_description()` contract; it must not turn provenance
into a new executable filter.

Likely UI changes are in `ui/main_window.py` (Edit action, clipboard, enablement)
and `ui/dataset_tab.py` (applied/dirty/read-only state). `WhereHighlighter` adds
`RE` and `PRXMATCH` highlighting without treating `RE` as a parser-global
reserved word. Tests must verify that the editor's original RE text and the
copied SAS PRXMATCH text are distinct and correct.

## 12. Error, timeout, cancellation, and lifecycle behavior

Errors must preserve the last successful filter state:

* invalid pattern/profile syntax is rejected before Apply;
* unsupported PRX feature reports the feature and location;
* numeric source or dynamic pattern reports a type/contract error;
* invalid delimiter/modifier reports a syntax error;
* UDF timeout reports “Regular expression matching timed out.”;
* UDF execution failures propagate as an Apply/export/analysis failure;
* no failure is converted to zero matches;
* no failed input is added to Filter History;
* no partial export/result is published.

The UDF layer must use a per-match timeout and a query-level deadline/cancellation
check where possible. SQLite progress handlers can interrupt work between UDF
calls but cannot reliably interrupt a Python regex call already in progress;
therefore the regex timeout is mandatory. Worker cancellation must close/abort
the connection in the same manner as existing query workers and clean temporary
result files through existing lifecycle managers.

## 13. Performance and observability

Use a bounded compiled-pattern cache and avoid compiling a pattern once per row.
Benchmark synthetic 100,000-row and 1,000,000-row caches with:

* no regex filter (regression/no-overhead path);
* a simple literal/anchor regex;
* alternation and character class;
* a deliberately rejected or timeout-prone pattern;
* active display overlay and no overlay;
* export and pagination paths.

Do not use machine-specific absolute time thresholds in CI. Record rows/sec,
compiled-pattern count, timeout count, and cancellation/error outcome in the
benchmark/validation report. SQLite query plans must show that ordinary
non-regex filters remain unchanged; regex necessarily evaluates per candidate
row and must not load the complete dataset into Python.

## 14. Exact implementation staging

### Phase 0 — compatibility probe and contract freeze

* Confirm target SAS version/encoding and obtain a real SAS execution path.
* Run fixed-width, missing, modifier, delimiter, Unicode, position, and
  unsupported-syntax probes against the current reader/cache.
* Decide the trailing-space policy and candidate regex dependency.
* Freeze the V1 whitelist and error messages.
* Deliver the independent SAS validation program before claiming compatibility.

### Phase 1 — parser, normalized AST, and local compatibility module

Planned files:

* `clinical_data_viewer/prx_compat.py` (new);
* `clinical_data_viewer/where_parser.py`;
* `clinical_data_viewer/filter_engine.py`;
* `clinical_data_viewer/filter_ast.py`;
* focused `tests/test_where_filter.py` or new `tests/test_prx_where.py`.

Implement RE/NOT RE and literal PRXMATCH parsing, raw backslash preservation,
canonical `PrxPattern`, numeric position semantics, type/profile validation, and
AST round trips without changing ordinary WHERE behavior.

### Phase 2 — SQLite UDF and execution registration

Planned files:

* `clinical_data_viewer/sqlite_access.py`;
* `clinical_data_viewer/data_store.py`;
* `clinical_data_viewer/csv_exporter.py`;
* `clinical_data_viewer/excel_exporter.py`;
* `clinical_data_viewer/statistics.py`;
* each audited compiled-filter execution module, limited to connection
  registration and existing effective-value adapter integration;
* `tests/test_sqlite_access.py` and targeted DataStore/export/analysis tests.

No cache schema change, whole-dataset Python reload, or unrelated SQLite
connection refactor is allowed. The phase is incomplete until every supported
compiled-filter connection registers the same UDF.

### Phase 3 — SAS renderer and persisted/config consumers

Planned files:

* `clinical_data_viewer/codegen/sas/filter_renderer.py`;
* configuration/export callers that use `serialize_filter_ast()`;
* `clinical_data_viewer/codegen/r/generator.py` for explicit support/rejection;
* SAS/R codegen tests and existing Builder configuration tests.

Verify old ASTs and old configuration files remain readable and new PRX ASTs
never disappear during assembly.

### Phase 4 — UI and copy actions

Planned files:

* `clinical_data_viewer/ui/dataset_tab.py`;
* `clinical_data_viewer/ui/main_window.py`;
* `tests/test_ui_smoke.py` and any focused UI test module;
* `README.md`, `README.en.md`, and a concise regex quick-reference document.

Add highlighting, Copy SAS WHERE, Copy Viewer WHERE, enablement, and clear
help text while preserving Apply/Clear/Ctrl+Enter/History behavior.

### Phase 5 — integration and acceptance

Run the complete public-route matrix, Builder/Drill-down regression, synthetic
performance benchmark, and independent SAS validation. Fix only regressions
inside the approved scope. Do not alter calculation/statistical contracts.

## 15. Test and validation matrix

### 15.1 Parser and normalized AST tests

Cover:

* RE/NOT RE, keyword case, single/double quotes, doubled quotes;
* variable named `RE`;
* PRXMATCH literal, comparison operators, bare function, `NOT` and parentheses;
* preservation of `\\d`, `\\b`, `\\.`, `\\\\`, `\\t`, `\\n`, and `\\xNN`;
* internal delimiter and escaped delimiter;
* modifiers and inline-to-trailing normalization;
* AND/OR/NOT precedence and mixed existing predicates;
* dynamic pattern, PRXPARSE, numeric source, unsupported function, malformed
  pattern, unsupported profile syntax, and position validation errors;
* ordinary string, LIKE ESCAPE, temporal literal, and existing function
  regressions.

Independent AST assertions must prove RE and equivalent PRXMATCH inputs have
the same canonical tree. They must not compare only generated SQL text.

### 15.2 SQLite/UDF tests

Use a real synthetic SQLite cache and assert independent expected `_source_row`
sets for:

* literal/alternation/anchors/classes/quantifiers;
* case-insensitive and multiline/dotall cases;
* numeric match positions and zero for no match;
* NULL, empty, blank-only, leading/trailing spaces, tabs, and newlines;
* ASCII, Chinese, Japanese, and Shift-JIS/UTF-8 display overlays;
* `RE` and native PRXMATCH equivalence;
* bound pattern parameter (no SQL injection/string interpolation);
* UDF registration on read-only, result, and attached source/population paths;
* cache reuse, timeout propagation, cancellation, and no silent zero-match;
* no-regex performance path.

Expected rows are independently specified. A display renderer or SAS renderer
must not be used as the oracle for SQLite rows.

### 15.3 DataStore/export/public route tests

Extend focused tests for:

* pagination and filtered counts;
* sorting and source-row navigation;
* find, distinct values, compare rows;
* CSV and Excel export using effective regex values;
* column-filter AND composition;
* Filter History and workspace restoration with backslashes;
* display encoding overlay and clear/change behavior;
* failure preserving previous applied state and avoiding history insertion.

### 15.4 Analysis and Drill-down regression

For AE, Worst Grade, PROC MEANS (ordinary and Vertical), Rule-Based,
Categorical, Baseline, Shift, Change, Efficacy, and Listing, identify every
compiled-filter execution path and add the smallest applicable test proving:

* the connection has the UDF;
* the same `_source_row` universe is used as an equivalent ordinary WHERE;
* existing execution snapshots/display overlays are not bypassed;
* no statistics, denominator, Total, treatment, or Drill-down rule changes.

Use synthetic data with a regex-referenced overridden character column for
paths that support display encoding. Do not introduce a global condition AST or
cross-import AE/PROC MEANS semantic models.

### 15.5 SAS renderer/codegen tests

Assert canonical output for RE and PRXMATCH, position comparisons, modifiers,
delimiter escaping, quotes, Unicode, Boolean parentheses, and unsupported
profiles. Verify existing non-regex SAS generator output remains unchanged.
Verify R either produces a separately approved equivalent or fails explicitly.

### 15.6 Independent SAS differential validation

Add a standalone, human-runnable validation program such as
`docs/validation/sas-prxmatch-v1-validation.sas` plus a documented synthetic
fixture/data-generation recipe. It should output structured rows containing
source row ID, source value, PRXMATCH position, Boolean result, and case/profile
label. Run the same fixture through Viewer and compare:

* match rows and positions;
* `NOT RE`/`= 0` behavior;
* missing and trailing-space cases;
* modifiers, anchors, classes, Unicode, and encoding;
* escaped delimiters and rejected syntax.

If no licensed/local SAS runtime is available, mark SAS differential **NOT RUN**
and deliver the program for Windows/SAS execution. Viewer round-trip tests do
not count as real SAS validation.

## 16. Documentation and user-facing changes

After implementation, update `README.md` and `README.en.md` with a concise
Regex WHERE section and add a short quick reference covering:

* RE/NOT RE versus native PRXMATCH;
* common patterns and clinical QC examples;
* backslash and delimiter escaping;
* modifiers and case behavior;
* missing/trailing-space/encoding limitations;
* Copy SAS WHERE versus Copy Viewer WHERE;
* unsupported V1 syntax and position semantics.

Before implementation, append only planning decisions and status to
`docs/decisions.md` and `docs/updates.md`. Do not describe the feature as
implemented or SAS-validated.

## 17. Acceptance criteria

The implementation is complete only when all applicable criteria are evidenced:

* RE and NOT RE parse without reserving a variable named `RE`.
* Literal PRXMATCH parses with the documented dynamic-pattern exclusions.
* RE and equivalent PRXMATCH produce one canonical AST and one execution path.
* Backslashes, quotes, delimiters, and modifiers survive the complete pipeline.
* PRXMATCH returns SAS-style 1-based position/zero semantics, or the exact
  approved V1 position boundary is enforced.
* Unsupported Python-specific or unverified SAS syntax is rejected before Apply.
* All compiled-filter SQLite connections register the same UDF.
* Patterns are bound parameters; no user regex is SQL-spliced.
* Display encoding overlays and existing result execution snapshots remain the
  effective-value source for regex matching.
* Missing, trailing-space, Unicode, and encoding behavior is documented and
  supported only where evidence exists.
* DataStore, pagination, sorting, find, distinct, compare, CSV, Excel, and
  applicable Builder/Drill-down paths have regression coverage.
* Copy SAS WHERE emits canonical PRXMATCH; Copy Viewer WHERE preserves RE/raw
  applied text; dirty/unapplied input is not treated as successful state.
* Query/provenance read-only behavior is unchanged; no displayed provenance is
  recompiled against a materialized result.
* Existing Filter AST/configuration files and ordinary WHERE behavior remain
  backward compatible.
* SAS renderer output is tested; R explicitly supports or rejects the node.
* Independent SAS differential evidence is either passed or explicitly marked
  NOT RUN; no unsupported claim is made.
* 100k/1m-row benchmark, timeout, cancellation, and cleanup evidence is recorded.
* Focused tests, full Viewer tests, Ruff, format, compileall, and
  `git diff --check` pass; Windows acceptance is claimed only if executed.

## 18. Risks, assumptions, and open questions

1. **SAS PRX versus Python engine:** even a profile-whitelisted local pattern
   may differ in Unicode classes, byte/character positions, or backreferences.
   Real SAS differential testing is a release gate.
2. **Fixed-width values:** current cache behavior must be measured before a
   padding/trim policy is frozen. No blanket TRIMN/STRIP is allowed.
3. **Dependency and packaging:** a timeout-capable `regex` dependency affects
   requirements and PyInstaller hidden imports. If not approved, V1 must narrow
   its profile instead of silently losing timeout protection.
4. **Direct SQLite connections:** the compiled-filter consumer audit may find a
   path that cannot use the shared registration helper without a small adapter.
   Stop and record a deviation rather than redesigning the database layer.
5. **R generation:** no R PRXMATCH contract is approved yet; explicit rejection
   is safer than an unverified `grepl` mapping.
6. **Copy action scope:** analysis result tabs may expose source provenance that
   is not executable against the materialized result. Such tabs must remain
   read-only and distinguish provenance from an executable Viewer filter.
7. **Performance:** a Python UDF is inherently slower than SQLite comparisons;
   benchmark evidence must determine whether a later optimization is needed,
   without loading full datasets into Python.

No production implementation should begin until the trailing-space policy,
target SAS version/encoding, PRXMATCH position contract, and dependency choice
are explicitly approved. This is the current implementation gate, not a claim
that the feature is blocked permanently.

## 19. Plan confidence and validation claim boundary

**Plan confidence:** Medium-high for repository integration boundaries and test
scope; medium for exact SAS character/Unicode behavior until the independent
SAS probe is run.

**Known current evidence:** parser, FilterEngine, AST serializer, DataStore
display overlay, direct SQLite connection inventory, SAS renderer, UI read-only
WHERE behavior, and existing tests were inspected. No production code or tests
were changed for this plan.

**Not yet validated:** actual SAS 9.4 execution, fixed-width trailing-space
parity, Unicode/encoding match positions, regex timeout behavior under the final
packaged dependency, Windows PyInstaller packaging, and 100k/1m-row benchmark.

