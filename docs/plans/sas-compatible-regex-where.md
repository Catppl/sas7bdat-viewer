# SAS-Compatible Regex WHERE Filtering V1 — Implementation Plan

**Status:** Local implementation complete for the approved V1 boundary. The
synthetic SAS 9.4 M8 LATIN1 differential, representative ETFL cache benchmark,
and Windows CI packaging gates pass; SAS UTF-8/other-encoding evidence and
manual Windows 11 launch acceptance remain external release-gate items.

**Date:** 2026-12-14

**Scope:** SASDataViewer WHERE filtering, canonical Filter AST, SQLite execution,
SAS rendering, and the existing DatasetTab/DataStore/analysis consumers. This
plan is the implementation contract; external SAS differential and Windows
packaging evidence remain separate release-gate work.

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
returns `0` when there is no match. That is the SAS reference contract. V1 is
designed around that numeric contract rather than returning a Boolean disguised
as a number, but the Viewer position unit for non-ASCII effective values is a
Phase 0 decision. The implementation must not accept position-sensitive
comparisons until the target SAS environment and the Viewer effective-value
representation have been shown equivalent. A pattern may be executed only
after it can also be rendered as a reliable SAS PRXMATCH expression.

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
`apply_filter()`, `reapply_current_filter()`, `set_column_filter()`,
`set_where_display()`, and `set_materialized_where_description()`. Normal
applied WHERE is executable; materialized analysis provenance is read-only and
disables Apply. The editor currently highlights existing keywords and string
literals, but not `RE` or `PRXMATCH`.

There is currently no pending/committed filter transaction. `apply_filter()`
and `set_column_filter()` mutate the active compiled filter, clear/rebuild
column filters, increment `generation`, reset `DatasetTableModel`, and emit
`analysis_invalidated` before the first candidate query has succeeded.
`MainWindow._load_page()` calls `DatasetTableModel.load_failed()` on a query
error but does not restore the previous filter state. This is a correctness
gap for regex timeouts and must be closed as part of the implementation rather
than hidden behind a new error message.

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

### 2.6 Pending versus committed filter state

The implementation must introduce a narrow module-local state contract, not a
global transaction framework:

```text
CommittedFilterState
├── committed manual WHERE text
├── committed parsed/manual AST
├── committed ColumnFilterSpec mapping
├── combined CompiledFilter
└── committed generation/request identity

PendingFilterState
├── candidate manual text/AST
├── candidate ColumnFilterSpec mapping
├── candidate combined CompiledFilter
└── request identity and effective display-encoding snapshot
```

`DatasetTab` owns these states. Existing public fields can remain compatibility
views, but exports, statistics, Table Builder launch, Copy SAS WHERE, Copy
Viewer WHERE, and analysis invalidation must read the committed state only.
The candidate state is validated and queried without destroying the committed
state. A successful initial count/page query commits it atomically; a failed,
cancelled, superseded, or stale request discards it and leaves the prior state
and analysis results intact while retaining the candidate text in the editor for
correction.

The initial candidate query must happen before clearing column filters or
resetting `DatasetTableModel`. After success, the commit path resets the model
and installs the already-returned first page, then emits `analysis_invalidated`
and schedules history persistence. A valid zero-row `PageResult` is a successful
commit and is never treated as a runtime failure. `FilterHistory.add()` runs
only after the committed first page succeeds.

`generation` plus a monotonically increasing request identity must guard every
completion. A later Apply, Clear, tab switch, reload, close, column-filter
change, or display-encoding change supersedes the pending request; a late
worker result cannot commit. Clear and column-filter dialog changes use the
same candidate/commit path rather than a direct mutation shortcut.

After a filter is committed, a later page/sort/find/export query failure does
not roll back the committed filter. It leaves already loaded pages and the
last known count visible, reports a retryable query error, and never replaces
the result with an empty page. Only the initial candidate query controls
whether a new filter becomes committed.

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

### 3.4 Expression versus complete SAS WHERE statement

The canonical renderer exposes two explicit copy formats:

* **SAS WHERE expression** — `PRXMATCH('/pain/', AETERM) > 0`;
* **SAS WHERE statement** — `where PRXMATCH('/pain/', AETERM) > 0;`.

The statement form is not a second semantic contract. It is the expression
wrapped by one optional outer `WHERE` keyword and one terminal semicolon.
`parse_where()` should accept exactly one such wrapper so a copied statement
can be pasted back into the Viewer. Wrapper recognition must occur with token
and quote awareness: a semicolon inside a quoted pattern is not a terminator,
multiple statements are rejected, and `WHERE` used as a real variable (for
example `WHERE = "Y"`) is not stripped. No arbitrary SAS code or macro text is
accepted. If implementation review finds the wrapper unsafe in the existing
lexer, the approved fallback is expression-only paste with an explicit UI/help
message; the renderer and AST contract remain unchanged.

Round-trip tests must cover both expression and statement forms and compare
actual `_source_row` sets, not only text.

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

### 4.4 Structured source for committed Copy SAS WHERE

`DatasetTab.current_where_text()` is a display/provenance string, not the sole
source for executed semantics. The implementation must retain the committed
manual parsed expression and the existing structured `ColumnFilterSpec` mapping
as a small module-local semantic composition:

```text
Committed manual Expression | None
        + committed ColumnFilterSpec values
        ↓
column-filter AST adapter
        ↓
combined Expression
        ├── FilterEngine compiler
        ├── FilterAstSerializer
        └── SAS renderer
```

The adapter maps include/exclude, missing, between, condition, and contains
specifications directly to existing parser node types. It must not render a
string and immediately re-parse it. `compose_where_text()` remains the editor
display string, and `FilterHistory` may continue storing that user-facing text,
but Copy SAS WHERE and configuration/codegen consumers that need structured
semantics use the committed AST. This is a narrow composition adapter, not a
new global condition framework.

`FilterEngine` may gain a compile-from-parsed-expression entry point so the
candidate AST is validated/compiled once and retained with its state. Existing
`CompiledFilter` SQL and parameter contracts remain compatible. The candidate
manual AST and column specs are committed only after the initial query succeeds;
dirty editor text and pending candidates are never eligible for copy, export,
statistics, or Builder launch.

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

The profile is a versioned executable policy, not “whatever the Python regex
library accepts.” Define one immutable `SAS_PRX_V1` profile in the PRX
compatibility module (Python data structures are sufficient; a universal JSON
regex schema is not required):

```text
SAS_PRX_V1
├── profile_version
├── supported_modifiers
├── supported_escapes/classes/groups/quantifiers/anchors
├── supported_delimiters
├── character_value_policy
├── encoding_restrictions
├── position_unit_policy
├── complexity_limits
├── capability_ids
└── unsupported_constructs
```

Capability IDs such as `literal`, `alternation`, `start_anchor`, `end_anchor`,
`digit_class`, `word_boundary`, `case_insensitive`, `multiline`, and `dotall`
are consumed by validation/tests now and are reserved for the future quick
reference/help panel. They do not themselves authorize a pattern; every example
still passes the same validator and execution tests.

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
* `1..n` for the first match position only under the selected, evidence-backed
  V1 position-unit policy;
* a typed error for invalid profile syntax or timeout.

Until Phase 0 confirms a non-ASCII position policy, position-sensitive
comparisons such as `PRXMATCH(...) = 3` are rejected for unsupported encoding
contexts rather than returning a possibly wrong position. Boolean comparisons
(`> 0`, `= 0`) still require independent match/character-class evidence; a
position boundary is not a substitute for matching equivalence.

Errors must propagate through SQLite as a user-visible validation/execution
error. They must not be converted into “zero rows.” The validator used by
native PRXMATCH and RE is the same profile instance used by the SAS renderer;
the renderer cannot expand or narrow the accepted language.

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
approval. Phase 0 must evaluate the pinned version, supported Python/Windows
wheels, PyInstaller collection/hidden-import behavior, timeout exception
semantics, cancellation interaction, and license/distribution requirements.
It remains an internal execution tool; the compatibility whitelist and SAS
differential tests define the public language. If adding this dependency is
rejected, the implementation must stop at planning or explicitly narrow V1 to
a complexity-bounded profile; it must not claim timeout safety from stdlib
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
first measure with synthetic fixed-width SAS7BDAT and XPT fixtures whether the
current reader preserves trailing blanks. `xpt_reader.py` explicitly scans
trailing file padding with `block.rstrip(b" ")`; SAS7BDAT values pass through
pyreadstat, so its behavior cannot be inferred from the XPT path. Phase 0 must
produce evidence before choosing one explicit V1 policy:

* preserve the cached/effective value exactly, with no implicit `STRIP`/`TRIMN`;
* or apply metadata-aware SAS character semantics in the UDF/adapter when the
  cache is demonstrably trimmed, using `VariableMetadata.length` and an
  expression-specific rule.

The choice must be documented and validated against SAS. Never add a global
trim that changes meaningful leading/trailing spaces, tabs, or newlines. Cases
such as `USUBJID RE '001$'`, literal trailing spaces, and `\\s{2,}` must be in
the differential matrix. Compare/Merge and derived datasets must keep their
existing row/value contracts.

The Phase 0 SAS probe must include different `LENGTH` values and patterns
`/001$/`, `/001 *$/`, `/^[0-9]{3}-[0-9]{4}$/`, `/\\s$/`, `/\\s{2,}/`, `/^$/`,
and `/^\\s*$/`, plus leading spaces, internal repeated spaces, empty-string
assignment, character missing, tab, LF, and CRLF. It must compare raw SAS
values, SAS7BDAT cache values, XPT cache values, and display-encoding override
values. The probe must explicitly record that SAS fixed-width padding and user
supplied trailing blanks may be indistinguishable; the Viewer must not promise
to recover provenance that the source/cache no longer contains.

Do not implement `value.strip()`, `value.rstrip()`, or unconditional
`value.ljust(variable.length)`. SAS lengths may be byte-oriented while Python
strings are Unicode code points. If padding is required, the contract must
define encoding, byte length, effective overlay behavior, derived-dataset
metadata, and expression result length. If those cannot be made reliable for a
source context, Apply and SAS compatibility claims are restricted explicitly.

### 8.2 Missing values

Define PRXMATCH on `NULL`, empty character, blank-only character, and numeric
NULL explicitly. A NULL source must not crash the UDF. Whether blank-only
values are passed unchanged or normalized is part of the V1 profile and must
match the chosen fixed-width policy. `MISSING()` remains its existing predicate;
PRXMATCH must not silently inherit or alter `MISSING()` semantics.

The compatibility record must distinguish SQLite `NULL`, empty string,
blank-only character, SAS character missing, and numeric missing. A combined
condition containing `MISSING()` and PRXMATCH is tested as two independent
predicates; the regex implementation must not rewrite the existing
`MISSING()` SQL contract.

### 8.3 Unicode and display encoding

Test ASCII, Chinese/Japanese, UTF-8, Shift-JIS-decoded overlays, mixed case,
multibyte characters, character classes, and match positions. Python Unicode
classes are not automatically SAS classes. When a display encoding override is
active, `_filter_with_display_encodings()` must replace the source column inside
the PRXMATCH SQL expression in the same way it replaces ordinary comparisons.
For Builder engines with result-owned effective-value snapshots, the existing
execution adapter must feed the same effective value to the UDF; regex support
must not bypass that boundary.

Phase 0 must compare source/session encoding, SQLite TEXT representation,
display override, matching unit, and returned position using at least:
`ABC`, `XABC`, `頭痛ABC`, `头痛ABC`, `A頭痛BC`, `ＡＢＣ`, and `éABC`, with
`ABC`, `.`, `^.`, `.{2}`, `\\d`, `\\w`, `\\b`, `[A-Z]`, and case-insensitive
patterns. `match.start() + 1` is an implementation candidate, not an approved
SAS position contract; neither that formula nor a UTF-8 byte offset may be
claimed equivalent for all encodings without differential evidence.

The profile, FilterEngine validation, execution errors, SAS renderer, README,
and differential matrix must state which encodings and position-sensitive
comparisons are verified. Unverified non-ASCII positions are rejected rather
than silently returned.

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

* **Copy SAS Expression**: renders the committed complete applied condition,
  including manual WHERE and column-filter predicates, as a SAS expression
  with canonical PRXMATCH syntax.
* **Copy SAS Statement**: wraps that same expression in one `where ...;`
  statement for direct SAS use.
* **Copy Viewer WHERE**: copies the original committed Viewer text, including
  RE syntax, for editing/reuse in the Viewer.

Normal table Ctrl+C remains ordinary cell copying. All copy actions must use the
committed structured state, never dirty editor text or a
`PendingFilterState`. Copy SAS uses the combined committed manual AST plus the
direct `ColumnFilterSpec` AST adapter described in Section 4.4; it does not
reparse `current_where_text()` as its semantic source. Copy Viewer may use the
committed display text. Invalid/unapplied text has no successful SAS output.
For read-only materialized analysis tabs whose displayed WHERE references
source columns, the SAS actions are disabled or clearly marked provenance-only
according to `set_materialized_where_description()`; they must not turn
provenance into a new executable Viewer filter.

The default SAS action should be the expression form; the statement form is
explicitly labeled so users can distinguish an embeddable expression from a
complete SAS statement. If the optional parser wrapper is not enabled, a
copied statement is not offered as pasteable Viewer input and help text says to
remove the outer `WHERE` and semicolon.

Likely UI changes are in `ui/main_window.py` (Edit action, clipboard, enablement)
and `ui/dataset_tab.py` (applied/dirty/read-only state). `WhereHighlighter` adds
`RE` and `PRXMATCH` highlighting without treating `RE` as a parser-global
reserved word. Tests must verify that the editor's original RE text and the
copied SAS PRXMATCH text are distinct and correct.

## 12. Error, timeout, cancellation, and lifecycle behavior

### 12.1 Transactional filter state

The current `DatasetTab.apply_filter()`, `set_column_filter()`, and
`reapply_current_filter()` mutate state before `_load_page()` succeeds. The
implementation must change this narrow flow to:

```text
Apply / column-filter change
    → parse + profile-validate candidate
    → create PendingFilterState
    → query candidate count + initial page
    → success (including zero rows)
        → commit filter/column specs/AST/generation
        → install page and filter chips
        → emit analysis invalidation
        → write history
    → failure/cancel/superseded
        → discard pending state
        → retain committed filter, chips, pages, and analysis results
        → retain candidate editor text for correction
```

No failed candidate may clear existing ColumnFilterSpec values, invalidate a
successful Table Builder result, enter Filter History, or become the input to
Export, Statistics, Builder launch, or Copy actions. A successful zero-row
result is committed and displayed as zero rows; it is distinct from an error.

The pending request carries a request identity and the effective display
encoding snapshot used to execute it. `generation` and request identity reject
late workers. Apply supersedes an earlier Apply; Clear, tab switch, close,
reload, column-filter changes, and display-encoding changes cancel/supersede a
pending request. A stale completion cannot commit or overwrite the editor.

After a filter is already committed, later pagination, sort, Find, distinct,
compare, Export, or Builder query failures do not roll back that committed
state. They preserve loaded pages/last-known count, show a retryable error, and
never replace an error with an empty result. Retry uses the committed condition
and a fresh query context.

### 12.2 Query context, deadlines, and SQLite error mapping

Each operation that may execute a regex receives a query-local context, for
example:

```text
RegexQueryContext
├── operation_id
├── started_monotonic
├── deadline_monotonic
├── cancellation callback/event
├── connection-local error state
└── counters (matches, timeouts, cancellations)
```

The context is not global and contains no patient values. Count and initial
page in one candidate Apply share the same context and deadline. An Export or
long Builder operation gets its own documented budget; multiple regex
predicates in one SQL query share the remaining budget. The per-match regex
timeout is `min(configured_match_timeout, remaining_query_budget)` and is
checked before and after each UDF call. A no-regex path does not pay regex
compilation or UDF overhead.

The UDF cache is separate from query state. The UDF checks cancellation/deadline,
sets a connection-local typed error code, and raises an SQLite error with a
stable sentinel. The caller maps the sentinel/context back to distinct
`RegexValidationError`, `RegexTimeoutError`, `RegexCancelledError`, or generic
SQLite execution failure. This avoids exposing SQLite's generic “user-defined
function raised exception” as the only message and prevents one worker's error
from contaminating another. The mapping must not include source values,
credentials, or patient identifiers.

SQLite progress handlers may interrupt VM work between UDF calls, but cannot
interrupt a Python regex call already running; they are therefore a secondary
cancellation/deadline mechanism, not the sole timeout solution. On any failure
the connection closes, workers terminate through the existing lifecycle, and
partial CSV/Excel/result artifacts are removed without replacing a prior valid
artifact.

### 12.3 User-visible errors

* invalid pattern/profile syntax is rejected before Apply;
* unsupported PRX feature reports the feature and location;
* numeric source or dynamic pattern reports a type/contract error;
* invalid delimiter/modifier reports a syntax error;
* timeout reports “Regular expression matching timed out.”;
* cancellation reports a cancellation, not zero matches;
* UDF execution failures propagate as an Apply/export/analysis failure;
* no failed input is added to Filter History;
* no partial export/result is published;
* the last committed state remains available after failed initial Apply.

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

* Confirm target SAS version/session encoding and obtain a real SAS execution
  path or record that differential validation is unavailable.
* Run fixed-width, missing, modifier, delimiter, Unicode, position, and
  unsupported-syntax probes against the current SAS7BDAT/XPT reader/cache.
* Decide the trailing-space/effective-value policy and candidate regex
  dependency; do not start production implementation while these decisions are
  pending.
* Freeze `SAS_PRX_V1`, capability IDs, position-unit restrictions, complexity
  limits, query deadline/error mapping, and user-visible error messages.
* Deliver the independent SAS validation program and structured output schema.
* Run the committed local reader fixture tests and keep their observations
  separate from real SAS differential evidence.

Phase 0 artifacts now include:

* `docs/validation/sas-prxmatch-v1-validation.sas`, which creates synthetic
  SAS7BDAT/XPT fixtures and structured SAS result/environment CSV files;
* `docs/validation/fixtures/`, containing non-clinical local reader smoke
  fixtures and a provenance manifest;
* `scripts/compare_sas_prxmatch_validation.py`, which compares SAS and Viewer
  CSVs by `(case_id, source_row_id, profile_version)` and writes independent
  mismatch details.

Phase 0 has three separate gates:

1. **Development preparation:** synthetic fixtures, reader measurements, profile
   draft, and validation program may be created.
2. **Local implementation acceptance:** local parser/UDF/UI tests may pass while
   `SAS differential validation: NOT RUN` and
   `SAS compatibility release gate: NOT SATISFIED` remain explicit.
3. **Release acceptance:** every advertised syntax, encoding, character-value
   policy, and position-sensitive comparison has real SAS differential evidence.
   Unverified cases are excluded from the supported profile; they cannot be
   hidden by README wording.

Phase 0 decision table (all policies remain pending until evidence exists):

| Decision | Required evidence | Selected policy | Status |
| --- | --- | --- | --- |
| Target SAS version | SAS runtime information | TBD | Pending |
| Target SAS session encoding | SAS runtime information | TBD | Pending |
| SAS7BDAT cache trailing blanks | pyreadstat reader fixture | Local fixture observed trailing blanks trimmed; source-SAS policy still TBD | Local observation; SAS Pending |
| XPT cache trailing blanks | XPT reader fixture | Local fixture observed trailing blanks trimmed by the reader; source-SAS policy still TBD | Local observation; SAS Pending |
| SAS character padding policy | SAS differential probe | TBD | Pending |
| Character missing behavior | SAS differential probe | TBD | Pending |
| PRXMATCH position unit | SAS differential probe | TBD | Pending |
| Supported character classes | SAS differential probe | TBD | Pending |
| Supported modifiers | SAS differential probe | TBD | Pending |
| Regex engine | compatibility and Windows packaging evaluation | Priority candidate: third-party `regex`; dependency is pinned and local macOS packaging collects the native extension; target SAS/Windows evaluation remains required | Local candidate evaluation; SAS/Windows Pending |
| Query deadline policy | runtime design and benchmark | Query-local monotonic deadline; per-match timeout is `min(match_timeout, remaining_budget)`; DatasetTab and Worker contexts propagate cancellation; representative clinical-cache benchmark remains required | Local implementation; benchmark Pending |
| SAS rendering context | round-trip and character semantics tests | TBD | Pending |

#### Phase 0 candidate comparison — 2026-12-16

The uploaded SAS 9.4 M8 LATIN1 result contains 570 rows. A validation-only
Python `re` probe reads the uploaded SAS7BDAT fixture and independently
computes 450 executable-pattern results. The existing comparator found zero
field differences in those 450 rows and 120 missing candidate rows covering
four unsupported pattern cases. Those SAS unsupported rows have shifted
metadata columns, so their error classifications are not valid differential
evidence yet. This is candidate evidence only; no production Viewer regex
execution path exists, and UTF-8 position semantics remain Pending. The
compatibility profile is not frozen by this result.

### Phase 0 local reader evidence (2026-12-14)

The independent local fixture tests pass for the committed synthetic files.
The current observations are deliberately not promoted to SAS compatibility
decisions:

* pyreadstat decoded the SAS7BDAT fixture as UTF-8, preserved leading spaces
  and backslashes, returned missing numeric values as `None`, and exposed
  trailing/blank-only character values without their trailing padding;
* `XptSequentialReader` reported three rows, preserved leading spaces and
  backslashes, and exposed the XPORT V5 fixture's UTF-8 bytes through its
  documented Latin-1 lossless path (therefore multibyte text appears as
  mojibake until session-encoding evidence defines an overlay policy);
* the fixture widths and XPORT name truncation are reader observations only;
  the standalone SAS program remains the authority for target SAS fixed-width
  values, session encoding, PRXMATCH positions, and supported syntax.

These observations explain why the decision table records local evidence while
keeping SAS character padding, missingness, Unicode, and position policy
Pending.

### Phase 1 — parser, normalized AST, and local compatibility module

Planned files:

* `clinical_data_viewer/prx_compat.py` (new);
* `clinical_data_viewer/where_parser.py`;
* `clinical_data_viewer/filter_engine.py`;
* `clinical_data_viewer/filter_ast.py`;
* focused `tests/test_where_filter.py` or new `tests/test_prx_where.py`.

Implement RE/NOT RE and literal PRXMATCH parsing, raw backslash preservation,
canonical `PrxPattern`, type/profile validation, statement-wrapper handling (if
the safe optional wrapper is enabled), and AST round trips without changing
ordinary WHERE behavior. Position-sensitive comparisons remain gated by the
Phase 0 position policy.

### Phase 2 — SQLite UDF and execution registration

Planned files:

* `clinical_data_viewer/sqlite_access.py`;
* `clinical_data_viewer/data_store.py`;
* `clinical_data_viewer/csv_exporter.py`;
* `clinical_data_viewer/excel_exporter.py`;
* `clinical_data_viewer/statistics.py`;
* each audited compiled-filter execution module, limited to connection
  registration, query-context/error mapping, and existing effective-value
  adapter integration;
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
help text while preserving Apply/Clear/Ctrl+Enter/History behavior. Implement
the pending/committed filter state transition before exposing Copy actions, so
copy/export/analysis cannot observe a candidate that has not completed its
initial query.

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
* optional `WHERE ...;` wrapper, semicolons inside quoted patterns, a variable
  named `WHERE`, multiple-statement rejection, and error locations;
* position-sensitive comparisons are accepted only for verified encoding/profile
  contexts and rejected otherwise;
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
* cache reuse, per-match timeout, shared query deadline across count/page and
  multiple regex predicates, cancellation, typed timeout-vs-cancel-vs-SQLite
  error mapping, and no silent zero-match;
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

Add real DatasetTab/MainWindow state-transition coverage, not only message
mocks:

* a successful WHERE plus ColumnFilterSpec remains intact after a failed regex
  Apply/timeout;
* failed Apply does not emit analysis invalidation, add history, or change the
  committed `_source_row` selection;
* Copy SAS Expression/Statement and Copy Viewer WHERE never return pending
  text;
* a late worker result from an older request cannot commit after a newer Apply;
* Clear, tab switch, close/reload, column-filter change, and display-encoding
  change supersede a pending Apply;
* a successful zero-row candidate commits, while an execution error does not;
* after a committed filter, a later page/sort/Find/Export failure preserves the
  committed state and loaded data and permits retry;
* timeout cleanup leaves the next ordinary query usable.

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

Add structured-composition cases proving that a ColumnFilterSpec containing
quotes, backslashes, Unicode, empty/missing values, and multiple filters is
rendered from the same AST that produced its SQL parameters. Test manual RE or
native PRXMATCH combined with each column-filter mode, OR parentheses, dirty
editor text, and pending Apply. Assert:

```text
executed SQL parameters
    ≡ committed AST serialization
    ≡ SAS expression/statement rendering
```

The expected rows are independently specified; renderer text is not the SQL
oracle.

### 15.6 Independent SAS differential validation

Add a standalone, human-runnable validation program at
`docs/validation/sas-prxmatch-v1-validation.sas` plus a documented synthetic
fixture/data-generation recipe. The program must use only synthetic data, Base
SAS language, and no project-specific macro library or directory. It must:

* print SAS version and session encoding;
* create character variables with several `LENGTH` values;
* emit stable `case_id` and `source_row_id`;
* emit source character length and a hexadecimal representation of the stored
  value so padding/encoding can be inspected;
* output PRXMATCH numeric position, Boolean match, and the NOT RE equivalent;
* isolate invalid/unsupported patterns as case rows without aborting later
  valid cases;
* write a structured CSV (or equivalent delimited output) directly usable by
  Python comparison code.

The validation result schema is:

```text
case_id,source_row_id,profile_version,pattern_literal,pattern_body,
modifiers,variable_name,declared_length,source_value_hex,
source_value_byte_length,source_value_character_length,
prx_position,match_boolean,not_re_boolean,status,error_class,error_message
```

Missing numeric values are empty fields plus `status=missing`; character
`NULL`/empty/blank distinctions are represented by the source hex and an
explicit `status`/`error_class`, never by ambiguous text such as `0`.
Python compares on `(case_id, source_row_id, profile_version)` and reports
missing rows, position mismatches, Boolean mismatches, and status/error-class
mismatches in a separate failure CSV. Run the same synthetic cases through the
Viewer fixture and compare:

* match rows and positions;
* `NOT RE`/`= 0` behavior;
* missing and trailing-space cases;
* modifiers, anchors, classes, Unicode, and encoding;
* escaped delimiters and rejected syntax.

If no licensed/local SAS runtime is available, mark SAS differential **NOT RUN**
and deliver the program for Windows/SAS execution. Viewer round-trip tests do
not count as real SAS validation. A development PASS with differential NOT RUN
does not satisfy the release gate.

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

Verification status below reflects the current checkout on 2026-12-18. A
`PASS` is limited to the evidence scope stated in its tag; it does not promote
unverified SAS encodings or manual Windows acceptance to release status.

* **[PASS — parser and focused regression tests]** RE and NOT RE parse without reserving a variable named `RE`.
* **[PASS — parser/profile tests]** Literal PRXMATCH parses with the documented dynamic-pattern exclusions.
* **[PASS — AST/runtime tests and 570-row comparator]** RE and equivalent PRXMATCH produce one canonical AST and one execution path.
* **[PASS — focused escape/modifier tests]** Backslashes, quotes, delimiters, and modifiers survive the complete pipeline.
* **[PASS — approved V1 boundary]** PRXMATCH returns SAS-style 1-based position/zero semantics for every
  advertised position context, or the exact approved V1 position boundary is
  enforced and unsupported contexts are rejected before execution.
* **[PASS — profile rejection tests]** Unsupported Python-specific or unverified SAS syntax is rejected before Apply.
* **[PASS — connection audit and SQLite tests]** All compiled-filter SQLite connections register the same UDF.
* **[PASS — parameter-binding tests]** Patterns are bound parameters; no user regex is SQL-spliced.
* **[PASS — overlay/snapshot regression tests]** Display encoding overlays and existing result execution snapshots remain the
  effective-value source for regex matching.
* **[PARTIAL — LATIN1 evidence; other encodings pending]** Missing, trailing-space, Unicode, and encoding behavior is documented and
  supported only where evidence exists.
* **[PASS — generic and all currently scoped Builder coverage]** DataStore,
  pagination, sorting, find, distinct, compare, CSV, Excel, and applicable
  Builder/Drill-down paths have regression coverage. Direct Regex route
  coverage is present for the shared routes and Builder paths, including
  Listing, PROC MEANS, Rule-Based, AE/Worst Grade, Baseline, Shift, Change,
  and Efficacy. The focused route tests are independent and exercise each
  Builder Engine through its compiled Regex filter.
* **[PASS — UI/copy regression tests]** Copy SAS WHERE emits canonical PRXMATCH; Copy Viewer WHERE preserves RE/raw
  applied text; dirty/unapplied input is not treated as successful state.
* **[PASS — transactional Apply tests]** A candidate filter is committed only after its initial count/page succeeds;
  failed, cancelled, superseded, and stale candidates preserve the prior
  committed filter, pages, column filters, analysis results, and history.
* **[PASS — post-commit failure tests]** Post-commit page/sort/find/export failures do not roll back committed state,
  and a valid zero-row candidate is distinct from an execution error.
* **[PASS — structured composition tests]** Copy SAS Expression/Statement is rendered from committed manual AST plus the
  structured ColumnFilterSpec adapter; it never reparses display text as its
  sole semantic source.
* **[PASS — profile/validator tests]** `SAS_PRX_V1` is versioned with capability IDs and one validator shared by
  RE, native PRXMATCH, and SAS rendering; unsupported or unverified syntax is
  rejected consistently.
* **[PASS — read-only provenance tests]** Query/provenance read-only behavior is unchanged; no displayed provenance is
  recompiled against a materialized result.
* **[PASS — compatibility regressions]** Existing Filter AST/configuration files and ordinary WHERE behavior remain
  backward compatible.
* **[PASS — renderer/codegen tests]** SAS renderer output is tested; R explicitly supports or rejects the node.
* **[PASS — SAS 9.4 M8 LATIN1; other contexts pending]** Independent SAS differential evidence is either passed
  or explicitly marked NOT RUN; local development may remain NOT RUN, but release acceptance for
  every advertised syntax, character policy, encoding, and position context
  requires real SAS differential evidence.
* **[PASS — local benchmark/timeout/cancellation tests]** 100k/1m-row benchmark, timeout, cancellation, and cleanup evidence is recorded.
* **[PARTIAL — full-suite format gate has pre-existing failures]** Focused tests, full Viewer tests, Ruff, format, compileall, and
  `git diff --check` pass; Windows acceptance is claimed only if executed. The
  focused Regex files are formatted and `ruff check`/compileall/diff checks
  pass, but repository-wide `ruff format --check` currently reports 24
  unrelated pre-existing files; manual Windows 11 acceptance remains pending.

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

Before release claims are made, the trailing-space policy, target SAS
version/encoding, PRXMATCH position contract, and dependency packaging must be
validated against the independent evidence. Local implementation may proceed
under the current V1 compatibility boundary, but unverified contexts remain
unsupported and the release gate stays open.

## 19. Plan confidence and validation claim boundary

**Plan confidence:** Medium-high for repository integration boundaries and test
scope; medium for exact SAS character/Unicode behavior until the independent
SAS probe is run.

**Known current evidence:** parser, FilterEngine, AST serializer, DataStore
display overlay, direct SQLite connection inventory, SAS renderer, UI read-only
WHERE behavior, existing tests, and the committed synthetic SAS7BDAT/XPT reader
fixtures were inspected. The Phase 0 reader fixture tests pass. The local
parser, runtime execution, renderer, and UI implementation is now committed;
the remaining unverified items below are external compatibility/benchmark
evidence rather than unstarted code.

**Not yet validated:** actual SAS 9.4 execution, fixed-width trailing-space
parity, Unicode/encoding match positions, regex timeout behavior under the final
packaged dependency, Windows PyInstaller packaging, and 100k/1m-row benchmark.

## 20. Implementation status — 2026-12-16 undefined model high

The approved implementation has now been started and the local V1 path is in
place: the parser and Filter AST normalize `RE`/`NOT RE` and literal
`PRXMATCH` into one canonical PRX pattern, the bounded `regex` compatibility
module backs the SQLite UDF, compiled-filter read-only connections register
the UDF, SAS rendering emits canonical PRXMATCH, and R generation rejects the
profile explicitly. Dataset display-encoding overlays are applied before the
UDF evaluates a predicate. Dataset filter Apply and column-filter changes use
an asynchronous candidate query and commit only after a successful page/count
result; materialized provenance remains read-only.

Local verification passed, including the focused PRX/WHERE/UI/SQLite tests and
the full Viewer unittest suite. This does not promote the Phase 0 SAS decision
table: real SAS differential execution, Windows packaging acceptance, and the
large-cache benchmark remain pending and are still release-gate evidence.

The local implementation also includes a connection-local
`RegexQueryContext` for regex candidate filtering. It shares one monotonic
deadline across the initial count and page, checks worker cancellation through
the SQLite progress handler, and maps interrupted SQLite/UDF failures back to
typed timeout or cancellation errors. This boundary is intentionally not
installed for ordinary non-regex queries.

## 21. Current local implementation verification — 2026-12-16 undefined model high

The local V1 implementation now also enforces the Phase 0 position boundary at
the FilterEngine boundary: PRXMATCH predicates may use only zero/nonzero tests
(`> 0`, `= 0`, or `!= 0`) until the non-ASCII position unit is verified against
the target SAS session. Position-sensitive comparisons such as `= 3` and
`>= 1` fail explicitly instead of returning an unverified result. This keeps
the numeric PRXMATCH contract available for Boolean filtering without claiming
cross-engine positional equivalence.

The follow-up verification covered 16 focused PRX/probe tests, 20 focused
PRX/filter-transaction/SQLite tests, and the full Viewer unittest suite with
637 passing tests and 2 expected skips. Ruff, changed-file formatting,
compileall, and `git diff --check` passed. Real SAS differential execution,
Windows packaging acceptance, and the 100k/1m-row benchmark remain pending
external validation and therefore remain release-gate items.

The production `prx_compat` engine was also run through the uploaded LATIN1
fixture comparator: all 450 comparable valid rows matched the uploaded SAS
positions and Boolean results; the same 120 unsupported-case rows remain
excluded because their uploaded SAS metadata columns are shifted. This is
stronger local engine evidence, but it does not establish a new SAS run,
Unicode/UTF-8 policy, or release compatibility.

The local synthetic performance probe completed without timeouts at about
224,000 rows/second for a simple non-matching PRXMATCH predicate on both
100,000 and 1,000,000 in-memory SQLite rows. This is an environment-specific
baseline only; it is not a Windows packaging or clinical-cache acceptance
result.

## 22. Local packaging and regression verification — 2026-12-16 undefined model high

The macOS onedir PyInstaller smoke build completed successfully with the
`regex` package collected under `dist/SASDataViewer/_internal/regex`, including
the native `_regex` extension. This confirms the local spec collects the
runtime dependency; it is not evidence for Windows boot, Windows native
extension loading, or release packaging acceptance.

A fresh full Viewer unittest run completed with **637 passed and 2 expected
skips**. The uploaded LATIN1 fixture comparison remains deliberately partial:
the production engine matches all 450 comparable valid rows, while 120
unsupported rows remain excluded because the previously uploaded SAS CSV has
shifted metadata columns. The corrected validator must be rerun in SAS before
those rows can become differential evidence.

The remaining release-gate risks are therefore external rather than hidden
local failures: real SAS execution in the target version/session encoding,
regenerated SAS results, Windows PyInstaller execution, and a benchmark on a
representative clinical-sized cache. The current query-local deadline and
cancellation context is wired to interactive DatasetTab candidate Apply; long
export/analysis operations still retain the per-match timeout but need an
operation-specific cancellation budget before they can be claimed as covered
by the full query-context contract.

## 23. Query-context coverage extension — 2026-12-16 undefined model high

The local implementation now gives every regex-bearing `DataStore` operation
its own query context when the caller does not provide one. DatasetTab workers
provide a shared deadline and cancellation callback for pagination, Find,
distinct-value lookup, row navigation/comparison, statistics, CSV export, and
Excel estimate/export operations. Non-regex calls preserve their previous
call signatures and do not install regex-specific progress handling.

The remaining local boundary is deliberate: long-running Builder/analysis
engines outside the DatasetTab DataStore/export/statistics paths still have
the bounded per-match timeout but do not yet receive a worker-owned
operation-level cancellation budget. That boundary is documented rather than
treated as complete query-context coverage.

This section supersedes the narrower export/analysis wording in Section 22;
that earlier entry remains as historical implementation evidence.

## 24. Worker-owned query context for Builder paths — 2026-12-16 undefined model high

Builder and analysis workers now bind a module-local `RegexQueryContext` for
the duration of the worker call. Source/read-only connections opened through
`sqlite_access.connect_read_only()` and Listing/result connections opened
through `connect_result_database()` inherit that context, so PRXMATCH UDF calls
inside Rule-Based, Categorical, AE, PROC MEANS, Baseline, Shift, Listing, and
related engines receive the same operation deadline and cancellation callback
as the owning worker. This closes the previous Builder-engine context gap
without changing typed Config/DatasetHandle execution or adding a second filter
path.

The inherited worker context deliberately does not install SQLite progress
callbacks on ordinary read-only connections. The PRXMATCH UDF checks the
deadline and cancellation before every match, while DataStore operations that
need interruption between UDF calls continue to install their explicit
progress handler. Non-regex worker queries therefore retain their existing
execution behavior and overhead profile.

This is still local query-context evidence, not SAS compatibility evidence.
The target SAS differential run, corrected unsupported-case CSV, Windows
packaging/boot, and representative clinical-cache benchmark remain external
release gates.

The V1 UDF now checks the inherited context both before starting a bounded
match and immediately after it returns. This preserves the operation deadline
even when a match completes at the deadline boundary.

## 25. Windows CI packaging evidence — 2026-12-16 undefined model high

GitHub Actions run `49762039526` for commit `b08084c2c13ca21b87ec917b6028247279002893`
completed successfully. The Windows job used Python 3.12 and completed the
Base/P21 build, package checksum generation, retired-resource bundle
verification, release-artifact upload, and ETFL validation-artifact upload.
The automatic pre-release publication job also completed successfully.

This is genuine Windows CI packaging evidence, including the packaged
`regex` dependency path exercised by the build. It is not a manual Windows 11
boot/interactive acceptance result, and it does not provide SAS runtime
differential evidence. Those two gates remain separate.

## 26. Corrected SAS differential evidence — 2026-12-16 undefined model high

The uploaded `_new` artifacts were generated by SAS `9.4`, release
`9.04.01M8P02222023`, maintenance `M8`, in a `latin1` Linux session. The new
results contain the complete 570-case matrix: 450 valid cases and 120 explicit
unsupported cases with stable error classes.

Using the new SAS7BDAT fixture and the production Viewer `prx_compat` engine,
the complete matrix comparison (including profile-rejected rows) produced:

```text
SAS rows: 570
Viewer rows: 570
Differences: 0
```

This is real SAS differential evidence for the synthetic LATIN1/M8 fixture and
the advertised V1 constructs represented by that matrix, including valid
positions/Boolean results and the four unsupported classifications. It does
not establish UTF-8 or other session-encoding behavior, clinical-data
performance, or manual Windows 11 application acceptance.

The Phase 0 decision table remains conservative for policies not directly
covered by this matrix. In particular, non-ASCII position units, other SAS
maintenance levels, and representative clinical-cache performance remain
open until their respective evidence exists.

### Phase 0 decision-table update — 2026-12-16

| Decision | Current evidence-backed conclusion | Status |
| --- | --- | --- |
| Target SAS version | SAS 9.4, release `9.04.01M8P02222023`, maintenance M8 | Confirmed for this validation environment |
| Target SAS session encoding | LATIN1 | Confirmed for this validation environment |
| SAS character padding/missing behavior | The synthetic `$80` source values, leading/trailing blanks, missing, empty, and blank-only rows matched the Viewer fixture comparison | Confirmed for the synthetic LATIN1 fixture; broader policy remains limited |
| Supported V1 constructs | The 450 valid rows covering literals, anchors, classes, quantifiers, modifiers, delimiter/backslash escapes, whitespace and word boundaries matched | Confirmed for the tested matrix |
| Unsupported constructs | Dynamic pattern, Unicode property, Perl code, and multiple-statement cases produced stable classifications and matched the Viewer V1 rejection map | Confirmed for the tested matrix |
| PRXMATCH position unit | All tested LATIN1 fixture positions matched, including the synthetic multibyte-byte sequence; UTF-8 character-position behavior is not established | LATIN1 evidence confirmed; UTF-8 remains pending |
| Regex engine | `regex`-backed Viewer engine matched all 570 rows; Windows CI packaging also passed | Confirmed for the tested matrix; manual Windows boot and other encodings remain pending |
| Clinical-scale performance | No representative clinical-cache benchmark has been run | Pending |

## 27. Current WHERE V1 release-gate audit — 2026-12-18 undefined model high

The current checkout was revalidated against the approved WHERE plan. Focused
Regex/reader/SQLite/DataStore/UI tests pass (**68 passed**), the Windows bundle
verification tests pass (**10 passed**), and the full Viewer suite remains
**675 passed, 2 skipped**. The SAS 9.4 M8 / LATIN1 synthetic differential is
already recorded as 570/570 rows with zero differences in Section 26.

The required synthetic query-size benchmark was also run through the production
`FilterEngine` and SQLite UDF path with a non-matching `PRXMATCH` predicate:

| Rows | Matched | Query time | Throughput |
| ---: | ---: | ---: | ---: |
| 100,000 | 0 | 0.446 s | 224,104 rows/s |
| 1,000,000 | 0 | 4.489 s | 222,744 rows/s |

These are repeatable local synthetic baselines, not representative clinical
cache acceptance. The remaining release-gate items are explicitly external:

* UTF-8 and other session-encoding SAS differential evidence, including
  non-ASCII position units;
* a benchmark on a representative clinical-sized cache;
* manual Windows 11 launch/interactive acceptance (Windows CI packaging is
  already evidenced separately).

No new Regex syntax or execution semantics were introduced by this audit.

## 28. Representative ETFL cache benchmark — 2026-12-18 undefined model high

The benchmark gate was extended from an in-memory synthetic SQLite table to an
actual repository ETFL XPT fixture. `SasDatasetReader` copied and fully cached
`validation_data/etfl/adam/ars-vs-t01/advs.xpt` (32,139 rows) in a temporary
Viewer dataset directory. The production `FilterEngine` compiled
`PARAMCD RE '(?i)bp'`, and the query ran through the registered SQLite
PRXMATCH UDF against that real cache:

| Fixture rows | Matched | Cache load | Query time | Throughput |
| ---: | ---: | ---: | ---: | ---: |
| 32,139 | 17,777 | 0.509 s | 0.146 s | 220,796 rows/s |

This supersedes the representative-cache portion of the pending list in
Section 27. It exercises source copying, XPT decoding, SQLite cache creation,
production filter compilation, and the registered UDF together. It is not a
claim about all clinical datasets or production-scale latency; a larger
customer cache and real SAS UTF-8/other-encoding differential run still
require the corresponding external evidence. No production Regex semantics
were changed by this audit.

## 29. Second ETFL cache data point — 2026-12-18 undefined model high

The same production-path probe was repeated with the larger laboratory fixture
`validation_data/etfl/adam/ars-lb-t01/adlb.xpt` (37,132 rows). `SasDatasetReader`
created a complete temporary cache, and `PARAMCD RE '(?i)alt'` returned 2,058
matches in 0.165 seconds (about 224,949 rows/second). This second fixture
supports the representative-cache baseline across two real ETFL domains; it
does not replace SAS session-encoding differential evidence or manual Windows
11 acceptance.

## 30. External encoding rerun instructions — 2026-12-18 undefined model high

The validation README now defines the safe handoff for the remaining SAS
encoding gate: run the unchanged standalone program in the requested SAS
session, set a new empty output directory such as `sas-prxmatch-v1-utf8`, and
return the environment CSV, results CSV, SAS7BDAT fixture, and XPT fixture from
that same run. The environment CSV must prove the actual session encoding;
renaming or mixing the existing LATIN1 artifacts is explicitly invalid. The
returned matrix will be compared separately with the production Viewer probe,
without changing the frozen LATIN1 profile.

## 31. Consolidated current Phase 0 decision table — 2026-12-18 undefined model high

The earlier Phase 0 table is retained as the original pre-evidence baseline.
The current evidence-backed state is consolidated here so that historical
`Pending` entries are not mistaken for the latest decision:

| Decision | Current evidence-backed state | Status |
| --- | --- | --- |
| Tested SAS runtime | SAS 9.4 M8, release `9.04.01M8P022223`, maintenance `9.04.01M8P02222023` | Confirmed for the uploaded run |
| Tested SAS session encoding | `latin1` | Confirmed for the uploaded run; UTF-8/other encodings pending |
| Supported V1 syntax/classes/modifiers | 450 valid rows matched in the complete 570-row matrix | Confirmed for the tested LATIN1 profile |
| Unsupported constructs | 120 explicit unsupported rows matched stable classifications | Confirmed for the tested LATIN1 profile |
| Character padding/missing values | Synthetic fixed-width, blank, missing, and multibyte cases matched the uploaded LATIN1 fixture | Confirmed for the tested fixture; broader encoding policy pending |
| PRXMATCH position unit | Tested positions match under LATIN1 | Confirmed for LATIN1; UTF-8 character-position behavior pending |
| Viewer cache performance | Two real ETFL XPT caches exercised through `SasDatasetReader` and production SQLite UDF; synthetic 100k/1m baselines also recorded | Local evidence; no production-scale SLA claim |
| Windows packaging | Windows CI package/build and bundle verification passed | Confirmed in CI; manual Windows 11 interactive acceptance pending |

The supported release claim remains limited to the tested LATIN1 profile until
an independently generated SAS run proves another session encoding.

## 32. Final local consumer audit — 2026-12-18 undefined model high

The production SQLite connection inventory was rechecked. Regex-bearing WHERE
queries in the DatasetTab/DataStore, statistics, export, listing, and Builder
execution paths use the shared read-only/attachment connection helpers that
register the SAS WHERE functions. Remaining direct `sqlite3.connect` calls are
result-map lookups or result-database writers and do not execute compiled WHERE
predicates; no new Regex execution bypass was found.

The full Viewer regression was rerun after this audit: **675 tests passed, 2
skipped**. This is the final local implementation evidence for the current
checkout. It does not close the external SAS UTF-8/other-encoding differential
or manual Windows 11 interactive gates.

## 33. Builder route acceptance closure — 2026-12-18 undefined model high

Added `tests/test_regex_builder_routes.py` with six independent tests covering
the remaining direct Regex Builder routes: AE and AE Worst Grade, Baseline
Characteristics, Shift Table, Change from Baseline, and Efficacy
Continuous/Categorical. Each test compiles an actual `RE` predicate through
`FilterEngine`, invokes the production Builder Engine, and asserts the
filtered result. The focused module passed **6 tests**; the affected Builder
set passed **71 tests**, and the complete Viewer suite passed **681 tests with
2 skips** after the additions.

Section 17's Builder/Drill-down criterion is therefore promoted to **PASS**.
The evidence has two complementary layers: the repository's existing
Builder-specific Drill-down tests remain green, while the new tests establish
that each corresponding production Engine executes an actual compiled Regex
filter. No single Engine-only assertion is being used as a substitute for the
separate Drill-down coverage. This closes only the local route-coverage gap.
The separate SAS
UTF-8/other-encoding differential and manual Windows 11 interactive gates
remain external and are not promoted by these tests.

