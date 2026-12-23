# Regex Help Panel — Implementation Plan

**Status:** Plan only; production implementation has not started.

**Date:** 2026-12-16

## 1. Goal

Add a small, non-blocking, movable and resizable Regex Help window to the
existing SAS-compatible Regex WHERE feature. The panel explains only the
approved `SAS_PRX_V1` language and gives users copyable examples without
changing the WHERE editor, applying a filter, or executing a query.

The user-visible result is:

```text
DatasetTab WHERE panel
        └── compact RE button
                ↓ click
        one reusable Qt.Tool RegexHelpPanel
                ├── Chinese / English content switch
                ├── seven scrollable tabs
                └── copy-to-clipboard examples
```

The panel is documentation UI only. `clinical_data_viewer/prx_compat.py`, the
parser, FilterEngine, SQLite UDF, SAS renderer, and the V1 support boundary
remain the sole Regex contract.

## 2. Current behavior verified from the repository

* `clinical_data_viewer/ui/dataset_tab.py::DatasetTab` owns the WHERE panel.
  The title is a `QLabel`, the editor is `WhereEditor`, and Apply/ Clear /
  History are in a separate button row.
* `WhereEditor` emits `apply_requested` for Ctrl+Enter. DatasetTab emits
  `apply_requested` to `MainWindow`, which starts the normal asynchronous
  filter flow.
* `DatasetTab.set_materialized_where_description()` makes provenance text
  read-only and disables Apply. The Help panel must not alter this behavior.
* `MainWindow._make_dataset_tab()` is the existing signal-wiring boundary and
  is the appropriate place to route a new UI-only signal.
* The repository has no application-wide `QTranslator` or language setting.
  Existing strings are mostly literal English. The panel therefore needs a
  local bilingual content state and must not introduce a global translation
  refactor.
* Existing dialogs use ordinary Qt widgets, scroll areas, fixed-width fonts for
  code, and explicit Copy buttons. Existing UI tests run with
  `QT_QPA_PLATFORM=offscreen` and a shared `QApplication`.
* The current V1 profile is implemented in `prx_compat.py`. It supports the
  validated literal/alternation/class/anchor/quantifier/escape subset and
  `i`, `m`, `s`; it rejects the unsupported constructs listed in the current
  Regex plan. Help content must be checked against this implementation, not
  against the underlying `regex` package alone.

## 3. Scope

### In scope

* A compact `RE` button in every DatasetTab WHERE header.
* One reusable non-modal Regex Help floating window owned by MainWindow.
* Seven bilingual, scrollable tabs with the approved Regex-only content.
* Local Chinese/English switching that keeps the window, current tab, and
  geometry intact.
* Copy buttons that copy an example expression only; they never insert text
  into WHERE or apply it.
* Content-catalog tests proving supported examples are accepted by the current
  V1 validator and unsupported examples remain rejected.
* Qt UI tests for opening, closing, non-modality, tab/language state, copy
  behavior, and no-query/no-WHERE-mutation guarantees.

### Out of scope

* Any new Regex syntax, modifier, delimiter, encoding, position, or timeout
  behavior.
* A global application translation system or translation of unrelated UI.
* A toolbar/menu Help redesign, persistent documentation database, or web help.
* Automatic insertion into the WHERE editor, automatic Apply, query execution,
  FilterEngine changes, or filter-history changes.
* Changes to ordinary WHERE syntax, column filters, SAS/R generation, or
  persisted configuration contracts.
* Replacing the existing dialogs or changing the existing help/about menu.

## 4. Existing architecture and proposed data flow

The implementation must preserve the current UI ownership boundaries:

```text
DatasetTab WHERE header
    └── RE QToolButton
            ↓ regex_help_requested signal
MainWindow
    └── one lazily-created RegexHelpPanel
            ├── RegexHelpContentCatalog (static bilingual data)
            ├── QTabWidget + scrollable pages
            └── QApplication clipboard only
```

No signal from the panel reaches `apply_requested`, `_apply_filter()`,
`FilterEngine`, a Worker, `DataStore`, or any analysis controller. The panel
does not know the active DatasetHandle and does not need one.

`MainWindow` keeps one global panel instance alive for the session. The RE
button is a global toggle across every DatasetTab: when the panel is hidden,
clicking any RE button shows, raises, and activates that same instance; when it
is visible, clicking any RE button hides that same instance. The implementation
does not track which DatasetTab initiated the toggle and never creates one
panel per data tab. Hiding and reopening retains the current session language,
tab, position, and size. MainWindow closes the panel as part of normal
application shutdown.

## 5. Proposed components

### 5.1 `RegexHelpContentCatalog`

Add a small declarative content module, preferably
`clinical_data_viewer/ui/regex_help_content.py`, containing immutable
dataclasses or equivalent constants:

```text
RegexHelpLanguage = "zh" | "en"
RegexHelpTabId =
    quick_start | common_examples | syntax | modifiers |
    sas_prxmatch | unsupported | tips

RegexHelpExample(
    expression,
    purpose_zh, purpose_en,
    matches_zh, matches_en,
)
```

`expression` is the complete Viewer expression and is the only source of truth
for that example. The clipboard payload is exactly `expression`; the UI never
reconstructs an expression by combining a variable, operator, and pattern.
This naturally supports both `RE` and `NOT RE`, for example
`AETERM NOT RE '(?i)headache|migraine'`. Optional display-only fields may be
added for layout, but they cannot replace or override `expression`.

The same rule applies to any copyable Quick Start, Syntax, or Modifiers row:
its catalog entry stores a complete expression such as `TEXT RE '\d+'`, not a
standalone pattern that the UI later wraps. Non-copyable explanatory text may
show syntax tokens without becoming a runtime expression.

The catalog owns bilingual labels and copy payloads, not validation logic. The
content module must not import or call `FilterEngine` at runtime. Tests parse
each complete catalog expression with the existing `parse_where()` and validate
its PRX payload through the existing `prx_compat` functions. This reuses the
production parser/validator and does not create a UI-side validator.

### 5.2 `RegexHelpPanel`

Add `clinical_data_viewer/ui/regex_help_panel.py` as the only UI owner of the
help window. It should be a reusable `QDialog`/`QWidget` with native Qt window
behavior, not a modal `exec()` dialog:

* use a native `Qt.Tool` window with a close button and normal resize frame;
* call `show()`, `raise_()`, and `activateWindow()`; never call `exec()`;
* keep `WA_DeleteOnClose` disabled or equivalent so close means hide;
* use the native title bar for dragging and resizing, avoiding a custom drag
  handler that could steal mouse selection from the body;
* provide a minimum size and a screen-available-size clamp for small displays;
* close/hide on Escape and on the native close button;
* set a clear bilingual/localized title such as
  `正则表达式帮助 / Regex Help`.

The panel contains:

1. `中文` and `English` language buttons;
2. a `QTabWidget` in the fixed seven-tab order;
3. one scrollable page per tab;
4. selectable text and fixed-width styling for Regex/code snippets;
5. a lightweight Copy button per Common Examples row (and for any Quick Start
   snippet included as a copyable example).

The panel is responsible for rendering catalog data and clipboard writes only.
It must not receive or mutate `WhereEditor`.

### 5.3 DatasetTab and MainWindow wiring

In `DatasetTab`:

* add a compact `QToolButton` or equivalent named `regexHelpButton` with text
  `RE` in the existing WHERE title row, aligned to the right;
* keep the editor width and Apply/Clear/History row unchanged as far as
  possible; the button must not become a toolbar action;
* expose `regex_help_requested = Signal()` and emit it on click;
* set the fixed tooltip `Regex Help / 正则表达式帮助`; no language-aware
  tooltip API is needed.

In `MainWindow`:

* create the panel lazily or during initialization and retain one instance;
* connect each DatasetTab's `regex_help_requested` to a single show/raise
  method;
* do not pass the DatasetHandle or WHERE text into the panel;
* do not alter existing DatasetTab Apply, Ctrl+Enter, materialized WHERE,
  history, or query-worker wiring.

## 6. UI behavior contract

### Entry and visibility

* The `RE` button is small, visually secondary, and located in the WHERE
  header's upper-right area.
* Its fixed tooltip is `Regex Help / 正则表达式帮助`; panel language changes
  do not affect DatasetTab or MainWindow UI strings.
* The button is a global toggle: from any DatasetTab, a hidden panel is shown,
  raised, and activated; a visible panel is hidden.
* Clicking from another DatasetTab follows the same toggle rule. It never
  creates a second panel, merely raises a visible panel, or tracks the source
  DatasetTab.
* Opening or closing the panel never changes WHERE text, dirty state, applied
  filter, history, result rows, or query generation.

### Non-blocking interaction

* The panel is non-modal (`isModal() == False`, no nested event-loop `exec()`).
* The WHERE editor remains editable while the panel is visible.
* Apply and Ctrl+Enter continue through the existing path while the panel is
  open.
* The data table remains navigable and the panel does not disable the parent
  window.
* The panel never starts a Worker or calls `DataStore`.

### Movement and size

* Native title-bar dragging moves the panel without intercepting body text
  selection.
* The native resize frame remains active; minimum/default sizes are bounded for
  typical Windows desktop and offscreen tests.
* Session-only geometry retention is sufficient for V1: the same panel object
  retains position and size after hide/show. No settings schema change is
  needed unless implementation evidence shows that the existing AppSettings
  mechanism is already required.

### Language switching

* The panel has complete Chinese and English strings for every tab and example.
* Switching language updates visible labels/content in place without hiding or
  recreating the window.
* The selected tab index is unchanged.
* Window position and size are unchanged.
* WHERE text and all DatasetTab state are unchanged.
* The first RegexHelpPanel created after application startup always starts in
  English. It does not read system locale or choose Chinese automatically.
* The user may switch to Chinese or English inside the panel. This state is
  panel-local and never controls the fixed RE tooltip or any other application
  UI.

### Default tab and tabs

The fixed order is:

1. Quick Start / 快速开始
2. Common Examples / 常用示例 — selected by default
3. Syntax / 语法速查
4. Modifiers / 修饰符
5. SAS PRXMATCH
6. Unsupported / 暂不支持
7. Tips / 使用技巧

Each page has its own vertical scroll area. A language refresh should preserve
the current tab and, where pages are rebuilt, restore each page's scroll value.

## 7. Content contract

The content is intentionally limited to Regex V1. Every user-facing example
must be either accepted by the current V1 validator or explicitly presented as
unsupported; the panel must not imply broader Python `regex` support.

### 7.1 Quick Start / 快速开始

Include copyable, bilingual explanations for:

```text
AETERM RE 'headache'
AETERM RE '(?i)headache'
AETERM RE '(?i)headache|migraine|dizziness'
AETERM NOT RE '(?i)headache|migraine'
AETERM RE '(?i)\bpain\b'
```

Explain that `RE`/`NOT RE` are Viewer Regex shorthand and that Copy SAS WHERE
renders the same canonical semantic condition as SAS `PRXMATCH`.

### 7.2 Common Examples / 常用示例

This is the primary copy-oriented page. Each row has purpose, complete Viewer
expression, a concise matching explanation, and Copy. It must include at least
these 25 examples:

| Purpose | Expression |
| --- | --- |
| Contains a word | `AETERM RE 'pain'` |
| One of several keywords | `AETERM RE '(?i)headache&#124;migraine&#124;dizziness'` |
| Ignore case | `AETERM RE '(?i)headache'` |
| Starts with text | `AETERM RE '(?i)^head'` |
| Ends with text | `AETERM RE '(?i)pain$'` |
| Exact whole value | `PARAMCD RE '^ALT$'` |
| Complete word | `AETERM RE '(?i)\bpain\b'` |
| Contains digits | `VALUE RE '\d+'` |
| Digits only | `VALUE RE '^\d+$'` |
| Exactly four digits | `VALUE RE '^\d{4}$'` |
| Three digits-dash-four digits | `VALUE RE '^[0-9]{3}-[0-9]{4}$'` |
| Uppercase letters and digits only | `VALUE RE '^[A-Z0-9]+$'` |
| Letters/digits/underscore | `VALUE RE '^\w+$'` |
| Contains whitespace | `TEXT RE '\s+'` |
| Two or more ordinary spaces | `TEXT RE ' {2,}'` |
| Two or more whitespace characters | `TEXT RE '\s{2,}'` |
| Decimal form | `VALUE RE '^\d+\.\d+$'` |
| Optional character | `TEXT RE 'colou?r'` |
| Repetition count | `TEXT RE 'A{2,4}'` |
| Character range | `TEXT RE '[A-Z]'` |
| Exclude digits | `TEXT RE '[^0-9]'` |
| Complete candidate values | `PARAMCD RE '^(ALT&#124;AST&#124;ALP)$'` |
| Visit prefix | `VISIT RE '^Week \d+$'` |
| Text suffix | `TEXT RE '(?i)abnormal$'` |
| Digits in parentheses | `TEXT RE '\(\d+\)'` |

The two table cells above use `&#124;` only to keep Markdown table syntax
intact. The runtime catalog, displayed Regex text, parser input, validator
input, and clipboard payload must contain the actual bare alternation operator
`|`:

```text
AETERM RE '(?i)headache|migraine|dizziness'
PARAMCD RE '^(ALT|AST|ALP)$'
```

The catalog test must parse each complete `expression`, including `RE` versus
`NOT RE`, through the existing V1 parser/validator. It must assert that these
runtime alternation expressions contain bare `|` rather than the Markdown-only
escape representation. If an example is not accepted by the current profile,
remove or replace that example in the catalog; do not broaden V1 to make
documentation pass.

### 7.3 Syntax / 语法速查

Show only Regex syntax, meaning, and a validated example for:

```text
.  ^  $  |  ()  []  [A-Z]  [^...]  *  +  ?
{n}  {n,m}  {n,}
\d  \D  \w  \W  \s  \S  \b  \B
\.  \\  \t  \n  \r  \xNN
```

Examples must be chosen from the current profile and kept concise. The page
must not imply that a backslash, Unicode class, or position behavior is broader
than the evidence documented in the V1 plan.

### 7.4 Modifiers / 修饰符

Explain only the verified modifiers:

```text
i  ignore case       AETERM RE '(?i)headache'
m  multiline         TEXT RE '(?m)^ERROR'
s  dot matches NL    TEXT RE '(?s)start.*end'
im combined          TEXT RE '(?im)^headache'
```

State that modifiers are canonicalized; unknown or duplicate modifiers are
rejected. Do not document unverified modifiers.

### 7.5 SAS PRXMATCH

Explain the semantic mapping without exposing implementation details:

```text
AETERM RE '(?i)headache'
→ PRXMATCH('/headache/i', AETERM) > 0

AETERM NOT RE '(?i)headache'
→ PRXMATCH('/headache/i', AETERM) = 0
```

Explain that successful SAS PRXMATCH returns the first match position and no
match returns `0`, while the current Viewer acceptance boundary primarily
advertises Boolean match/no-match filtering. Do not claim unverified UTF-8 or
non-ASCII position equivalence.

Also state that Viewer `RE`, `NOT RE`, and literal `PRXMATCH` share the same V1
compatibility engine and that Copy SAS WHERE emits canonical PRXMATCH.

### 7.6 Unsupported / 暂不支持

Clearly label this as a V1 whitelist boundary, not a complete Python Regex
reference. List at least:

```text
(?:...)  (?=...)  (?!...)  (?<=...)  (?<!...)
\1, \2, ...  (?P<name>...)  \p{...}  \P{...}
\X  \G
dynamic PRX patterns, Perl code execution, /g, /e, /c,
unsupported local modifiers, and unverified Unicode-specific constructs
```

Explain that a construct supported by the underlying library is still rejected
unless it belongs to the SAS-validated V1 profile.

### 7.7 Tips / 使用技巧

Explain only Regex usage:

* `.` means any character; use `\.` for a literal period.
* `^` and `$` anchor the beginning/end; use `^ABC$` for an exact value.
* Group alternatives with `^(ALT|AST)$`, rather than relying on ambiguous
  `^ALT|AST$` precedence.
* Use `\bpain\b` for a complete word and `(?i)` for case-insensitivity.
* Keep `.*` and other complex patterns purposeful; each match is bounded and
  the overall query has a deadline/cancellation boundary, so unnecessary
  complexity may be terminated.

## 8. State and compatibility contract

The panel has only presentation state:

```text
RegexHelpPanelState
├── language: zh | en
├── current_tab_index: int
├── geometry: session-only Qt geometry
└── visible: bool
```

The initial `language` is always `en`. During one application session, hide,
show, close, and reopen preserve the last selected language. A full application
restart creates the panel with `en` again. This is session-only state; no
persisted setting is added.

It must not store WHERE text, AST, DatasetHandle, filter history, or query
results. No JSON, SQLite schema, configuration artifact, or user preference is
added. Existing callers of DatasetTab, MainWindow, WhereEditor, and
`set_materialized_where_description()` remain compatible.

Opening Help from a materialized/read-only result tab is allowed and remains
read-only; the Help button does not re-enable Apply.

## 9. Error and edge-case behavior

* A missing clipboard is a copy UI failure only; it must not modify WHERE or
  trigger Apply. The panel may show a small local status such as `Copied` /
  `已复制`, but no modal error is needed for normal clipboard failure.
* If the available screen is smaller than the default panel size, clamp the
  initial geometry and keep the native resize behavior.
* Escape, native close, and RE-toggle all hide the same panel instance.
* Reopening after close restores the last session tab, language, position, and
  size; restarting the application starts with the default tab and English
  language.
* Switching language during text selection or while a Copy button is focused
  must not alter WHERE or invoke a query.
* Unsupported examples are documentation rows only and must never be offered
  as automatically executable filters.
* If a test or future edit adds a pattern outside the V1 profile, the content
  test fails; production code must not silently expand support.

## 10. Files and modules expected to change during implementation

### UI and content

* `clinical_data_viewer/ui/regex_help_content.py` — bilingual immutable tab,
  syntax, modifier, example, and unsupported-content catalog.
* `clinical_data_viewer/ui/regex_help_panel.py` — non-modal Qt.Tool window,
  tabs, language switching, scrolling, native close/resize behavior, and
  clipboard copy.
* `clinical_data_viewer/ui/dataset_tab.py` — compact RE button and
  `regex_help_requested` signal only; no Regex execution logic.
* `clinical_data_viewer/ui/main_window.py` — one panel lifecycle and signal
  routing; no help prose or validator logic.

### Tests

* `tests/test_regex_help_panel.py` — content validation and offscreen UI
  interaction tests.
* `tests/test_ui_smoke.py` — only extend if a shared DatasetTab/MainWindow
  regression is more appropriate than a focused test; avoid duplicating all
  panel cases.
* Existing `tests/test_prx_compat.py`, WHERE, transaction, and renderer tests
  — run unchanged as Regex V1 regression gates; modify only if a genuine
  integration seam requires a narrowly scoped assertion.

### Documentation

* `docs/decisions.md` — record the panel boundary, local bilingual state, and
  no-query/no-FilterEngine contract after implementation begins.
* `docs/updates.md` — record actual files and test results; do not mark the
  panel implemented during this plan-only phase.
* `docs/plans/sas-compatible-regex-where.md` — link the Help panel as a UI-only
  follow-up if the implementation changes the V1 plan status.

No changes are planned for `prx_compat.py`, `where_parser.py`,
`filter_engine.py`, `filter_ast.py`, `sqlite_access.py`, SAS/R renderers,
DataStore, analysis engines, or persisted artifacts.

## 11. Testing strategy

### Content/unit tests

* The catalog contains exactly seven tabs in the specified order and Common
  Examples is index 1.
* Every supported copyable Quick Start/Common/Syntax/Modifier entry parses as
  its complete catalog `expression` through the existing V1 parser/validator;
  test native SAS literal forms where shown without reconstructing expressions.
* Every listed unsupported construct is either rejected by the existing
  validator or marked as an intentionally non-submittable conceptual example;
  no unsupported construct is accidentally labeled supported.
* The 25 Common Examples have non-empty bilingual purpose/match text and a
  deterministic copy payload equal to their complete `expression`.
* Alternation examples contain a bare `|` in the runtime catalog expression
  and clipboard text; `&#124;` is permitted only in this Markdown table.
* The catalog contains no ordinary WHERE-only syntax outside the requested
  Regex explanations.

### Focused Qt tests (offscreen)

* A DatasetTab exposes a compact `RE` button in the WHERE header with the fixed
  tooltip `Regex Help / 正则表达式帮助` and emits only
  `regex_help_requested` on click.
* MainWindow opens one reusable panel; repeated clicks toggle visibility and
  never create a second panel.
* The panel is visible, non-modal, a tool/floating window, resizable, and
  closable with Escape/native close.
* All seven tabs exist, Common Examples is selected initially, and every page
  can scroll.
* While the panel is open, the WHERE editor accepts text, Apply/Ctrl+Enter
  remains wired, and no query/worker/filter signal is emitted by Help actions.
* Switching `中文`/`English` preserves visibility, selected tab, geometry, and
  WHERE text, and does not change the RE button tooltip or other MainWindow UI.
* Copying a Common Examples row changes the clipboard to that row's expression
  only; WHERE text, applied filter, history, and query count remain unchanged.
* Opening Help from a materialized/read-only DatasetTab does not re-enable
  Apply.
* Session close/reopen retains tab/language/geometry; a new panel starts with
  Common Examples and English defaults.
* DatasetTab A opens the panel, then DatasetTab B is selected and its RE button
  hides the same panel instance. A subsequent RE click from either tab shows,
  raises, and activates that same instance with its prior session state; no
  second panel is created.

### Existing regression tests

Run the focused Regex V1, WHERE editor/transaction, DataStore, and UI smoke
tests unchanged. The Help implementation must not change expected parser,
FilterEngine, SAS renderer, timeout, cancellation, display-overlay, or
materialized-provenance behavior.

## 12. Validation and manual acceptance

Automated validation after implementation:

```text
.venv/bin/python -m unittest tests.test_regex_help_panel -v
.venv/bin/python -m unittest \
    tests.test_prx_compat tests.test_where_filter tests.test_filter_transaction \
    tests.test_ui_smoke -v
.venv/bin/python -m unittest discover -s tests -p 'test*.py'
.venv/bin/ruff check <changed Python files>
.venv/bin/ruff format --check <changed Python files>
.venv/bin/python -m compileall -q clinical_data_viewer tests run.py
git diff --check
```

Manual Windows/offscreen acceptance should verify:

1. Open a real dataset, click RE, and confirm the native floating panel does
   not block typing or Apply.
2. Drag by the title bar and resize from multiple edges; confirm body text,
   tabs, and Copy controls remain usable.
3. Switch language on Common Examples and another tab; confirm the window,
   selected tab, geometry, and WHERE are preserved.
4. Copy examples and paste elsewhere; confirm WHERE is unchanged and no query
   starts.
5. Open from DatasetTab A, switch to DatasetTab B, click B's RE button to hide
   the shared panel, then click RE again from either tab to show/raise the same
   instance with its language/tab/geometry state; also test a read-only
   materialized result.
6. Close with Escape, the native close button, and the RE toggle; reopen and
   verify session state.

Real Windows 11 visual/DPI acceptance must only be claimed if actually run.
Offscreen Qt PASS does not prove native Windows dragging or resize behavior.

## 13. Performance and observability

The panel is static documentation and must be created once per MainWindow.
Opening, tab switching, language switching, and copying should be synchronous
and bounded to UI rendering/clipboard work; no Worker, disk read, network call,
SQLite query, or Regex match is allowed.

If a copy status is shown, it is local panel state only. No patient values,
WHERE text, or clipboard contents should be logged. Help actions need no
application telemetry or persistent history.

## 14. Risks and mitigations

| Risk | Mitigation |
| --- | --- |
| Panel becomes modal and blocks Apply | Use `show()`/`Qt.Tool`, no `exec()`, and assert `isModal() == False`. |
| UI content drifts from V1 | Keep a single declarative catalog and validate supported patterns through existing `prx_compat` in tests. |
| Help accidentally changes WHERE or executes a query | Panel has no DatasetTab reference and tests spy on editor text, Apply, and worker/query calls. |
| Large prose makes main_window.py unmaintainable | Keep all copy in `regex_help_content.py`; MainWindow only owns lifecycle. |
| Language switch resets user context | Update existing page widgets in place or restore index/scroll/geometry explicitly. |
| Native title/resize behavior differs by platform | Use native Qt tool-window flags, retain an offscreen contract test, and require Windows manual acceptance for the final claim. |
| Unsupported example is copied and applied manually | Mark unsupported rows clearly and never offer automatic insertion/Apply. |
| Tooltip behavior grows into localization work | Keep the fixed bilingual tooltip in DatasetTab; panel language stays internal and never propagates to MainWindow UI. |

## 15. Implementation order

1. Freeze the content catalog shape and enumerate the approved examples.
2. Add catalog unit tests that reuse the existing V1 validator.
3. Implement `RegexHelpPanel` shell, tool-window lifecycle, tabs, scroll pages,
   English initial language, session language state, and copy handling without
   DatasetTab wiring.
4. Add focused panel tests for language/tab/copy/non-modal behavior.
5. Add the DatasetTab RE button and signal without changing Apply behavior.
6. Wire MainWindow to one reusable panel and add end-to-end offscreen tests.
7. Run existing Regex/WHERE/UI regression tests and static checks.
8. Perform manual Windows 11 drag/resize/DPI and non-blocking acceptance if the
   environment is available.
9. Update `docs/decisions.md`, `docs/updates.md`, and the Regex plan with only
   actual implementation/test evidence.

## 16. Acceptance criteria

- [x] The `RE` button is compact, in the WHERE header's upper-right area, and
      has the fixed tooltip `Regex Help / 正则表达式帮助`.
- [x] Clicking RE opens/reuses one floating panel; clicking again hides it.
- [x] The panel is non-modal, does not block WHERE editing, Apply, Ctrl+Enter,
      table viewing, or normal navigation.
- [x] The panel never modifies WHERE, FilterEngine state, history, or query
      execution.
- [x] The panel is natively draggable/resizable, has a close button, and
      closes on Escape.
- [x] Seven tabs exist in the specified order, with Common Examples selected
      by default and each tab independently scrollable.
- [x] The first panel created after application startup uses English, regardless
      of system locale; switching to Chinese is available inside the panel.
      A full application restart resets the default to English, while hide/show
      and close/reopen within one session preserve the selected language.
- [x] Chinese/English switching keeps the panel open, current tab, geometry,
      and WHERE state unchanged, without changing DatasetTab/MainWindow UI.
- [x] RE is one global toggle across all DatasetTabs: A opens the shared panel,
      B hides the same instance while it is visible, and a later click from
      either tab shows/raises that same instance with its session state.
- [x] Quick Start, Common Examples, Syntax, Modifiers, SAS PRXMATCH,
      Unsupported, and Tips contain complete bilingual Regex-only content.
- [x] All 25 Common Examples and every advertised supported syntax row pass
      the current V1 validator; unsupported constructs are clearly labeled and
      remain rejected.
- [x] Alternation catalog expressions and clipboard payloads contain the bare
      Regex operator `|`; Markdown table escaping is never passed to runtime
      validation or displayed/copyable content.
- [x] Every Common Example Copy action copies exactly its complete catalog
      `expression` (including bare `|` for alternation) and never inserts or
      applies it.
- [x] The panel does not introduce a second Regex validator, parser, filter
      path, persistence schema, or global language framework.
- [x] Existing Regex V1 execution, SAS rendering, display-encoding, timeout,
      cancellation, and read-only provenance behavior are regression-tested
      unchanged.
- [x] Each copyable row presents Purpose, Viewer RE, and SAS PRXMATCH in one
      shared three-column table with independent copy controls; the SAS value
      is generated through the existing production renderer.
- [x] Every row supports stable-ID expansion/collapse, selected and
      not-selected teaching examples, and section-level Expand all / Collapse
      all without changing the copy payload or Regex semantics.
- [x] Expansion state survives language/tab changes and panel hide/show within
      a session and resets with a new application instance.
- [x] Focused help tests, affected Regex/UI tests, full Viewer tests, Ruff,
      format, compileall, and `git diff --check` pass.
- [ ] Windows 11 drag/resize/DPI acceptance is claimed only when actually run.

## 17. Plan confidence and open implementation confirmations

**Plan confidence:** High for repository integration boundaries and the
requested UI behavior; medium for exact native window flags across all desktop
platforms until the Qt implementation is exercised.

Verified directly:

* DatasetTab WHERE layout, WhereEditor Apply path, materialized read-only path,
  MainWindow DatasetTab signal wiring, existing dialog/scroll/copy patterns,
  AppSettings behavior, offscreen UI test conventions, and current V1
  `prx_compat` support/rejection behavior.
* The listed Common Examples were read-only checked against
  `parse_viewer_pattern()` and accepted by the current V1 validator.

Implementation should confirm:

* the final Qt flag combination preserves native resize/title-bar behavior on
  the supported Windows build;
* the exact visual width/spacing of the RE button at the supported DPI scales.

## Implementation refinement record — 2026-12-17

[2026-12-17 gpt-5 high] Refined the implemented panel to use the approved
paired reference-table layout. Each catalog row now keeps a stable row ID,
always shows Purpose, the complete Viewer expression, and the corresponding
SAS PRXMATCH WHERE expression in one three-column row, with independent copy
buttons. The SAS column is produced by the existing parser, AST serializer,
and production SAS filter renderer; it is not a second Regex conversion path.

Rows can be expanded or collapsed in place. Expanded teaching content spans
the table, shows the catalog's synthetic selected and not-selected examples,
and supports Expand all / Collapse all for the section. Expansion state is
session-only, keyed by the stable row ID, and survives language switches,
tab switches, and panel hide/show. Copy remains clipboard-only and never
changes WHERE or executes a query. Syntax highlighting is display-only and
does not alter the catalog expression or clipboard payload.

Focused panel coverage now includes row expansion, bulk expand/collapse,
state retention, and the independently copied production SAS expression.
Windows native drag/resize/DPI acceptance remains unrun and is not claimed.

## Copy SAS WHERE button — 2026-12-17

[2026-12-17 gpt-5 high] Added a narrow DatasetTab action immediately after
Apply and before Clear. It parses and validates the current WHERE editor text
through the existing FilterEngine/AST path and SAS filter renderer, so Viewer
`RE` / `NOT RE` predicates are copied as
`PRXMATCH` Boolean conditions while ordinary WHERE predicates and Boolean
grouping retain the established renderer behavior. The action is clipboard
only: it does not edit WHERE, apply a filter, start a query, or change Regex
V1 semantics. It is disabled when the editor is empty or when the tab is a
materialized read-only result. Existing Edit-menu actions continue to use the
committed filter AST.

The RE entry point uses the same blue primary-button treatment as Apply while
remaining compact in the WHERE header, so its help affordance is visually
discoverable without changing the panel toggle contract.

The plan-only phase ended before implementation; the implementation record below
records the subsequent approved execution.

## Implementation record — 2026-12-16

[2026-12-16 gpt-5 high] Implemented the approved Regex Help panel without
changing Regex V1 execution semantics.

### Implemented

* Added the immutable bilingual catalog in
  `clinical_data_viewer/ui/regex_help_content.py`. Copyable entries store the
  complete Viewer expression, including `RE`/`NOT RE` and bare alternation
  `|`.
* Added the reusable non-modal `RegexHelpPanel` with seven scrollable tabs,
  English initial language, session-only language/tab/geometry state, native
  close/resize behavior, Escape hiding, and clipboard-only Copy actions.
* Added the fixed-tooltip `RE` button to every DatasetTab and one MainWindow
  global toggle shared by all DatasetTabs.
* Added content, parser/V1 validation, copy, language, and cross-tab toggle
  regression tests in `tests/test_regex_help_panel.py`.

### Deviations and validation boundary

* The implementation uses a compact catalog section model rather than adding
  a generic documentation framework; this preserves the approved UI-only
  boundary.
* Offscreen Qt tests exercise lifecycle and interaction behavior. Native
  Windows 11 drag/resize/DPI acceptance was not run and is not claimed.

### Tests executed

* Focused Regex Help tests: **5 passed**.
* Existing Regex/WHERE/filter regressions: **34 passed**.
* UI smoke tests: **21 passed**.
* Full Viewer unittest suite: **652 passed, 2 skipped**.
* Ruff check, compile checks, and `git diff --check`: **passed**.

## Post-implementation UI/content refinements and catalog audit — 2026-12-17

[2026-12-17 gpt-5 high] Consolidated the current follow-up requests and
read-only catalog audit after the approved panel implementation. These items
are pending for one later content/UI update; production implementation and
Regex V1 changes remain out of scope.

### UI and table contract

1. Replace the grey-heavy panel presentation with a light-blue and white
   palette while preserving contrast, tabs, scrolling, and readability.
2. Every Common Examples row has exactly three semantic columns, in this order:
   **Purpose / 用途**, **Viewer RE**, and **SAS PRXMATCH**. The three columns
   share one header and remain horizontally aligned on the same row.
3. Copy icons are compact controls embedded/aligned inside the Viewer RE and
   SAS PRXMATCH cells; they are not additional semantic data columns. The
   expand arrow belongs to Purpose, and expanded teaching content spans all
   three columns.
4. Align Copy controls consistently across the first and subsequent rows.
5. Render each selected and not-selected teaching value on its own line rather
   than joining values with ideographic commas.
6. For the `A{2,4}` n-to-m example, retain the requested positive order
   `AA`, `AAA`, `AAAA`. Before implementation, reconcile the negative examples
   with the audit below: `AAAAA` cannot be negative for an unanchored pattern,
   so use an anchored whole-value expression or explicitly teach substring
   semantics.
7. Make `(?m)^ERROR` visibly demonstrate a line-oriented match: a positive
   contains a line break with `ERROR` at the beginning of a later line, such as
   `INFO\nERROR: failed`; negatives keep the same case/text and vary only line
   start, such as `INFO ERROR` and `INFO\nXERROR: failed`. Do not use
   `INFO\nerror`, which introduces a case mismatch. Preserve/visualize the line
   break without changing Regex V1 or SAS conversion.
8. Audit every selected/not-selected pair so each negative is excluded for the
   rule being taught, not an unrelated case, extra character, delimiter,
   anchor, or quantifier difference. This applies across all tabs.

### Quick Start semantic bridge

Quick Start must begin by stating that Viewer `RE` / `NOT RE` and SAS
`PRXMATCH` have the same match/no-match meaning under the validated V1 profile.
Then introduce both forms with complete examples:

```text
Viewer WHERE:  AETERM RE '(?i)headache'
SAS WHERE:     PRXMATCH('/headache/i', AETERM) > 0

Viewer WHERE:  AETERM NOT RE '(?i)headache'
SAS WHERE:     PRXMATCH('/headache/i', AETERM) = 0
```

The workflow must be explicit: users write `RE`/`NOT RE` in the Viewer WHERE;
Viewer execution follows the corresponding V1 `PRXMATCH` semantics; Copy SAS
WHERE automatically converts the parsed expression to canonical SAS syntax;
and Copy only writes the clipboard, without replacing WHERE, applying, or
executing a query. Complete Viewer expressions remain catalog copy sources of
truth, and SAS examples use the existing parser/AST/SAS renderer path.

Add content assertions for this opening statement, both mappings, automatic
conversion, and clipboard-only/no-Apply behavior. Existing parser and renderer
tests remain authoritative for translation.

### Catalog audit evidence

A read-only audit covered all 64 current entries across seven tabs by parsing
each complete Viewer expression and evaluating selected/not-selected values
with the existing `prx_compat` V1 matcher. No production code, catalog value,
or test was changed.

Confirmed label mismatches:

* `TEXT RE 'A{2,4}'`: `AAAAA` matches a four-character substring. The entry
  appears in Common Examples and Syntax. The requested `AA`, `AAA`, `AAAA`
  positives with `A`/`AAAAA` negatives require `^A{2,4}$` or an explanation
  that the expression is unanchored.
* `TEXT RE '\d{4}'`: `20240` matches a four-digit substring. Whole-value
  “exactly four digits” requires anchors; otherwise use a negative with no
  four-digit run, such as `20A4`.
* `TEXT RE '\w+'`: `A-B` and `A B` match word-character substrings. Use
  `^\w+$` for an entire-value lesson or explicitly teach unanchored matching.

These are teaching-catalog blockers, not Regex V1 engine defects.

Wrong-cause or confounded cases requiring the same content pass:

* `AETERM RE 'pain'` with `Pain in leg`, `PARAMCD RE '^ALT$'` with `alt`, and
  `TEXT RE '^ABC'` with ` abc` introduce case/whitespace differences while
  teaching text presence or anchoring.
* `TEXT RE 'ABC$'` with `AB C` does not isolate the end anchor.
* `TEXT RE 'A{2,}'` with `B` fails because `A` is absent, not because the
  lower bound is violated; use a value containing only one `A`.
* `VISIT RE '^Week \\d+$'` mixes content, spacing, suffix, and case failures;
  use controlled one-cause negatives or explain each cause.
* `TEXT RE '(?s)start.*end'` lacks a controlled newline-only contrast; add a
  same-text cross-line pair showing what `s` changes.
* `TEXT RE 'A*'` and `TEXT RE 'A?'` correctly match `XYZ` and the empty string
  through unanchored zero-length matches. Explain this explicitly rather than
  implying whole-value A-only matching.

Other unanchored examples, including character classes and `\\S+`, must state
substring semantics clearly. Do not change the V1 execution contract.

### Follow-up validation

Before updating catalog content, rerun an independent parser/V1 audit for every
selected and not-selected label, including duplicate expressions in multiple
tabs and literal escape/newline values. Manually review each negative for one
teaching cause, and verify that “exactly”/“whole value” wording uses anchors.
Passing UI/catalog rendering tests alone is not proof that a negative is
excluded for the intended reason.

At the time this post-implementation refinement record was added, these items
were pending; their implementation and validation are recorded below.

## User-guide refinement implementation record — 2026-12-17

[2026-12-17 gpt-5 high] Implemented the approved Regex Help user-guide
refinements only. Regex V1 execution semantics, parser, validator, FilterEngine,
SQLite PRXMATCH UDF, SAS renderer, and WHERE conversion behavior were not
modified.

### Implemented

* Updated Quick Start to lead with Viewer `RE` / `NOT RE` and SAS `PRXMATCH`
  semantic equivalence, then show both mappings and the clipboard-only Copy
  SAS WHERE workflow.
* Changed the help table to three semantic columns—Purpose, Viewer RE, and SAS
  PRXMATCH—with Copy controls embedded in the two expression cells.
* Applied the light-blue/white help-panel palette and kept expression columns
  horizontally aligned.
* Rendered selected and not-selected teaching values one per line.
* Corrected audited teaching values, including anchored whole-value quantifier
  examples, controlled multiline/modifier negatives, and unambiguous anchor,
  character, and repetition examples.
* Added independent catalog assertions that evaluate all 64 teaching entries
  through the existing V1 matcher and focused UI/content assertions for the
  Quick Start bridge, three-column headers, and one-value-per-line layout.

### Scope boundary

Only Regex Help user-guide content, presentation, and its focused tests were
changed. No Regex rule, execution path, or general WHERE behavior was changed.

### Tests and validation

* Regex Help focused suite: **11 passed**.
* Full Viewer unittest suite: **658 passed, 2 skipped**.
* Independent catalog audit: **64 entries, 0 selected/not-selected mismatches**.
* Ruff check: **passed**.
* Ruff format check for changed Python files: **passed**.
* `python -m compileall -q clinical_data_viewer tests run.py`: **passed**.
* `git diff --check`: **passed**.

Native Windows drag/resize/DPI visual acceptance was not run in this
environment and remains unclaimed.

## Open UI issue — Chevron does not expand examples on Windows — 2026-12-18

[2026-12-18 undefined model high] A Windows user reported that clicking the
blue Chevron expand control beside a Regex Help example did not open the
teaching example. The screenshot confirms that the four-tab panel renders the
blue control and the row-level expansion affordance, but the observed click
does not produce the expected expanded detail.

### Expected behavior

Clicking the blue Chevron, or another non-Copy area of the same example row,
must expand that row in place. The Chevron must change from `▶` to `▼`, and
the teaching detail must appear below the row. Copy buttons must remain
independent and must not toggle expansion.

### Current status and follow-up boundary

This is an open Windows UI interaction issue, not a Regex V1 execution issue.
The root cause has not been established; the next implementation review should
inspect Qt mouse-event delivery through the clickable label, row container,
and nested cell layouts on the supported Windows build. The existing offscreen
test only verifies the connected signal path and is not evidence of native
Windows mouse hit-testing.

No production code or tests were changed while recording this issue. Any fix
must remain limited to Regex Help row interaction and preserve the existing
catalog, Copy behavior, four-tab contract, and Regex V1 semantics.

## Open UI issue — Chinese language button text is not visible on Windows — 2026-12-18

[2026-12-18 undefined model high] A Windows screenshot shows the Regex Help
panel's upper-right language controls with the `English` label visible, while
the adjacent Chinese-language button appears as a blank button. The control is
present in the expected position, but the user cannot see the `中文` label.

### Expected behavior

The two language controls must visibly display `中文` and `English` at the
same time, with the selected-state styling preserved. Clicking either control
must continue to switch only the Regex Help panel language and must not change
the WHERE text, active tab, or query state.

### Current status and follow-up boundary

This is an open Windows rendering/UI issue. The screenshot alone does not
establish whether the cause is button geometry, font/glyph rendering, palette
contrast, or another native Qt style interaction. The next implementation
review should inspect the actual button text, size hint, font, stylesheet, and
the supported Windows DPI/style environment. No fallback to system-locale
selection or Regex/content change is intended.

No production code or tests were changed while recording this issue. Any fix
must remain limited to Regex Help language-button presentation and preserve the
fixed English initial state, session language behavior, and Regex V1 semantics.

## Open UI issue — Chinese expansion hint remains visible in English mode — 2026-12-18

[2026-12-18 undefined model high] A Windows screenshot shows the Regex Help
panel in English mode: the tab titles, section heading, and example content are
English, but the row-expansion hint still contains the Chinese text
`点击任意行查看示例 / Click any row to view examples`.

### Expected behavior

English mode should display the English hint only:

```text
Click any row to view examples
```

Chinese mode should display the Chinese hint only:

```text
点击任意一行查看示例
```

Language-specific panel text should not remain bilingual in one mode unless a
specific bilingual title is part of the approved contract. Switching language
must update this hint together with the other panel content while preserving
the current tab, expansion state, geometry, WHERE text, and query state.

### Current status and follow-up boundary

This is a documentation/presentation consistency issue in Regex Help. It is
separate from the earlier missing Chinese button-label issue and the Chevron
click issue. The next UI review should audit all newly added hints, tooltips,
and control labels for language-conditional rendering. No Regex V1 parser,
matcher, SAS renderer, or execution behavior is involved.

No production code or tests were changed while recording this issue.

## UI localization refinement implementation — 2026-12-18

[2026-12-18 undefined model high] Updated the Regex Help panel's remaining
mixed-language presentation strings. The row-expansion hint, Chevron
expand/collapse tooltip, Viewer Copy tooltip, SAS Copy tooltip, and clipboard
success status now each render in the panel's active language. Switching
language also refreshes an already-visible `Copied` status instead of leaving
the previous language behind.

The language button labels remain `中文` and `English` because they identify
the two language choices. The DatasetTab `RE` button keeps its approved fixed
tooltip `Regex Help / 正则表达式帮助`; it is outside the panel-local language
content contract. Regex Help title, tab labels, section text, teaching labels,
and the newly localized controls remain synchronized with the selected panel
language.

Focused Regex Help tests: **13 passed**. Full Viewer suite: **684 passed, 2
skipped**. Ruff, format, compileall, and `git diff --check` passed. No Regex
V1 parser, matcher, SAS renderer, or execution behavior changed.

## UI refinement implementation — language-specific title and blue language bar — 2026-12-18

[2026-12-18 undefined model high] Implemented the approved narrow presentation
refinement for the Regex Help panel. The default English session now uses the
window title `Regex Help`; switching the panel to Chinese changes the title to
`正则表达式帮助`. Switching back to English restores the English title.

The internal language-control bar at the top of the panel now uses the blue
accent treatment, while the `中文` and `English` controls retain their
selected-state contrast. Language state remains panel-local and session-only;
WHERE text, active tab, expansion state, geometry, and query execution are
unchanged. The native operating-system title-bar frame remains owned by the
platform Qt window style and is not replaced with a custom frame.

Focused Regex Help tests cover the English/Chinese window-title transition;
the full Viewer suite passed with **684 tests passed, 2 skipped**. No Regex V1
parser, matcher, SAS renderer, or execution behavior was changed.

## UI correction implementation — light-blue language bar, Chinese label, and expansion latency — 2026-12-18

[2026-12-18 undefined model high] Corrected the follow-up presentation and
interaction issues reported from Windows. The internal language-control bar
was restored to the approved light-blue treatment rather than the darker blue
accent. The `中文` and `English` controls now have explicit minimum widths and
foreground styling so the Chinese label remains visible in English mode as
well as Chinese mode.

Row expansion no longer rebuilds every Regex Help tab. After a row or section
Expand all / Collapse all action, only the active tab page is refreshed, the
current scroll position is restored, and SAS expression rendering is cached by
complete Viewer expression. This keeps the existing stable row IDs, expansion
state, language behavior, and Copy payloads while removing the unnecessary
full-panel rebuild from the click path.

Focused Regex Help tests: **13 passed**. A local offscreen timing probe changed
the representative toggle from approximately **0.129s** to **0.044s** after
construction. Full Viewer regression and final static checks remain required
before commit/push; Windows native visual confirmation remains an external
acceptance step.

## UI correction — remove language-bar background — 2026-12-18

[2026-12-18 undefined model high] The language controls remain available, but
the full-width colored strip behind them was removed. The language-bar
container is now transparent so it no longer creates a separate blue band at
the top of the panel; button-level selected styling and language behavior are
unchanged.

## UI correction — soften language-bar background — 2026-12-18

[2026-12-18 undefined model high] Replaced the transparent language-bar
background with the low-contrast light-blue `#f4faff` panel color. The bar now
has a gentle visual grouping without the abrupt saturated-blue strip; language
buttons and all panel behavior remain unchanged.

## Follow-up — row click and teaching wording — 2026-12-22

[2026-12-22 gpt-6-sol undefined reasoning level] A real Qt mouse click on the
Chevron emitted the row toggle twice: once through the clickable label and
again through the parent row's mouse release. Accepting the handled left-click
event makes a click expand once, and a second click collapse once. A real
`QTest.mouseClick` regression covers this path; the existing signal-only test
had not exposed the event propagation.

The Common Examples explanations now clarify `?` as zero or one preceding
character, `^A{2,4}$` as an entire-value match, and `[^0-9]` as finding a
non-digit anywhere. `SAA` and `AAAB` are added as anchored repetition negative
examples. The Syntax negated-set entry distinguishes `^` outside brackets
from `^` at the first position inside brackets. Regex V1 matching and SAS
rendering are unchanged. Windows native click confirmation remains pending.

## Follow-up — reviewed teaching examples and visible whitespace — 2026-12-23

[2026-12-23 gpt-6.1-sol high] Implemented the seven review recommendations
authorized in the conversation. This is the current four-tab follow-up; the
earlier seven-tab implementation and its completed records remain historical.

- [x] Quote teaching values and escape tab, newline, carriage return, quotes,
      and literal backslashes at display time; distinguish an empty string
      (`""`), one ordinary space (`" "`), trailing spaces, and no examples (`—`).
      The explanation legend follows the active panel language.
- [x] Explain `$` matching at the end or before a final newline. Include
      `ALT\n`, `123\n`, and `ABC\n` as selected teaching values and qualify
      related anchored explanations rather than changing their expressions.
- [x] Rename the Week example to `Week + digits format`, with separate
      missing-space and extra-suffix negatives.
- [x] Rename the unanchored pain example to `Contains text` and explain
      substring versus word-boundary matching.
- [x] Show `AB` as selected by `.`, and an empty string/newline as not selected;
      explain that the entire source need not have only one character.
- [x] Explain unsigned decimal syntax with `-12.34`, `.5`, and `12.` negatives.
- [x] Explain that `\Bpain` constrains only the preceding boundary, including
      `xpainful` as a selected value.
- [x] Update bilingual UI/content regression coverage and retain the existing
      matcher-based verification of every selected/not-selected value.

Validation: the two new tests failed before implementation and passed afterward.
The focused Help suite passes 16 tests; the affected Help/PRX/WHERE/transaction/
UI/sidecar-isolation/packaging set passes 84 tests. The full Viewer suite ran
699 tests: 697 passed and 2 skipped. Ruff check, changed-file format check,
compileall, and `git diff --check` pass. A rendered-label audit round-tripped
552 value occurrences across both languages without losing whitespace or
literal escapes, and a local offscreen detail screenshot was visually checked.

All 62 ordered Viewer expression/clipboard payloads are unchanged from the
pre-update revision. No parser, matcher, SAS renderer, FilterEngine, or WHERE
execution file changed. Newlines in this note use escaped display notation;
the catalog retains actual control characters for matching tests.

- [ ] Native Windows visual/DPI acceptance and fresh real-SAS execution were
      not run for this presentation update; no such acceptance is claimed.
