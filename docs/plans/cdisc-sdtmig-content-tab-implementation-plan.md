# CDISC CORE ID / SDTMIG Content Tab Implementation Plan

## Scope

Add one new `SDTMIG Content` tab to the CDISC Rules Checker result explorer.
The tab will show the SDTMIG traceability metadata for each CORE ID in the
current validation result. Existing CORE validation, native CORE JSON/XLSX
reports, filters, issue drill-down, and source-location behavior remain
unchanged.

## Design

### Permanent packaged rule catalog

The repository keeps a generated, read-only catalog at
`sidecars/cdisc-rules-checker/resources/core-rule-catalog.json`. It is generated
from the vendored CORE rules cache for each supported SDTMIG version (3.2, 3.3,
and 3.4), committed with the side-car, and always bundled with the CDISC
package. The staged manifest passes the bundle-relative catalog path explicitly;
the package build fails if the permanent file is missing.

The catalog retains the raw reference data and one entry for every
rule/reference combination, rather than overwriting multiple references for one
CORE ID.

### Version-aware lookup contract

The catalog lookup must not use CORE ID alone. The exact lookup key is:

```text
CORE ID
+ current validation SDTMIG version
+ rules revision
+ rules SHA-256
```

The current validation SDTMIG version comes from the version selected by the
user in the CDISC validation setup and stored in `ValidationRequest`. The
result explorer passes that value to the catalog lookup together with the
rules revision and rules hash reported by the validation result.

The catalog generator filters CORE references by the requested SDTMIG standard
and version, then expands the CORE reference `Citations` entries into separate
catalog rows. Therefore, a CORE ID that exists in SDTMIG 3.2, 3.3, and 3.4 can
resolve to different Document, Section, Item, or Cited Guidance values without
cross-version references appearing in the result.

#### Why the version must be part of the match

The same CORE ID can be reused across SDTMIG releases while its official
reference changes. Matching by CORE ID only could display a valid-looking but
incorrect SDTMIG section or guidance for the selected validation. Including the
selected version provides:

1. **Traceability:** the displayed reference corresponds to the standard used
   by the current CORE run.
2. **Correctness:** version-specific changes do not leak into another version's
   result.
3. **Reproducibility:** the same dataset, CORE rules revision, and SDTMIG
   version resolve to the same local metadata after the package is rebuilt.
4. **Safe failure:** a missing or mismatched version/revision/hash produces
   `No matching local rule metadata` instead of an inferred or cross-version
   reference.

This is a traceability contract, not a statistical or validation-rule change.
CORE continues to determine validation outcomes; the Viewer only selects the
matching local reference metadata for display.

Each entry is identified by:

```text
CORE ID + standard + standard version + rules revision + rules SHA-256
```

The normalized fields are CORE ID, description, authorities, SDTMIG document,
section, item, cited guidance, rule identifier, domains, conditions, actions,
and the original reference payload. A catalog entry without an explicit SDTMIG
reference is retained and marked as not mapped; no section or guidance text is
inferred.

### Runtime lookup

The result explorer will select catalog entries using the validation result's
SDTMIG version, rules revision, and rules hash. A missing or mismatched catalog
will show a clear `No matching local rule metadata` state and will not prevent
the existing result tabs or exports from working.

### User interface

The new tab will contain:

- a table of CORE IDs from the current run and their SDTMIG mapping status;
- document, section, item, and domain columns for quick review;
- a read-only detail area for the selected CORE ID, including authorities,
  guidance, conditions, actions, and raw references.

Clicking a CORE ID in Rules Report, Issue Summary, or Issue Details will select
the corresponding entry and switch to `SDTMIG Content`. Multiple references are
shown as separate rows. The existing issue filtering state is preserved so the
user can return to Issue Details without losing the selected CORE ID.

The native CORE reports are not modified. This is a Viewer-side traceability
view only.

### Result Explorer layout adjustment

The current result area gives too much vertical space to run metadata and the
fixed-height catalog message, leaving the SDTMIG section content difficult to
read. The UI update will:

- remove the multi-line Rules / Scope / CT / Define-XML banner from the primary
  result content area;
- retain that traceability information in `Diagnostics` or a compact,
  user-expandable `Run Metadata` area;
- replace the fixed-height SDTMIG detail panel with a vertical `QSplitter` so
  the user can resize the reference table and selected-entry details;
- give the `Message` column priority width because it usually contains the
  longest review text; keep short identifier columns compact and allow the
  user to drag column boundaries to adjust the layout;
- keep long `Message` values readable through wrapping, horizontal scrolling,
  or the existing detail area without truncating the underlying value;
- keep the no-match state as a short, field-specific status message instead of
  occupying a large detail region;
- preserve the existing result filters, pagination, CORE ID navigation, and
  native report actions;
- place `Save Enhanced XLSX...` beside the existing native export action while
  keeping the native action's behavior unchanged.

This is a presentation-only change. Rules execution, result normalization,
catalog matching, and native report contents remain unchanged.

#### Implementation record — 2026-12-03

- **Updated:** Rules Report, Issue Summary, and Issue Details now give the
  `Message` column a wider interactive initial allocation and disable silent
  text elision; the complete value remains available through horizontal
  scrolling.
- **Reason:** Rule messages are commonly the longest review field, so equal or
  narrow column allocation made issue review unnecessarily difficult and could
  make the visible text appear incomplete.
- **Impact and limits:** This changes only table presentation. It does not
  change normalized messages, filters, sorting, pagination, validation
  outcomes, or native report contents. A UI regression test covers the width,
  resizability, and no-elision contract.

### Enhanced XLSX export

Add a separate `Save Enhanced XLSX...` action. The existing
`Save Native XLSX...` action remains an unchanged byte-for-byte copy of the
CORE-generated native workbook.

The enhanced export will:

1. copy the native CORE XLSX to a new destination;
2. add one `SDTMIG Content` worksheet populated from the local catalog;
3. include SDTMIG 3.2, 3.3, and 3.4 metadata with an explicit
   `SDTMIG Version` column;
4. add hyperlinks from CORE ID cells in the native Rules Report, Issue Summary,
   and Issue Details sheets to the matching row in `SDTMIG Content`;
5. use the current validation version when resolving a hyperlink, so a CORE ID
   shared by multiple SDTMIG releases never jumps to the wrong reference.

The enhanced workbook is a presentation and traceability artifact only. It
does not replace the native CORE report, change validation outcomes, or become
the runtime source for catalog matching. The Viewer continues to use the
version/revision/hash-checked JSON catalog.

The export must remain non-fatal to validation: if the native XLSX is absent,
the existing native export behavior is preserved; if the enhanced workbook
cannot be written, the user receives a field-specific export error and the
native report remains available.

## Implementation steps

1. [x] Add the catalog schema, loader, exact-version/revision/hash lookup, and a
   build helper that converts `list-rules` JSON to the local catalog format.
2. [x] Add the `SDTMIG Content` tab and selected-rule detail view to
   `ResultExplorer`.
3. [x] Add CORE ID navigation from all three existing result tables.
4. [x] Add an explicit bundle-relative `--rule-catalog` argument and require the
   permanent catalog during CDISC packaging; absence or mismatch remains
   non-fatal only for development/runtime result viewing.
5. [x] Add fixtures and tests for exact lookup, multiple references, unmapped
   rules, revision/hash mismatch, tab rendering, and navigation.
6. [x] Run the sidecar unit suite, Ruff, and the UI smoke tests.
7. [x] Add the independent enhanced XLSX export, preserving the native export and
   covering worksheet creation, version-aware CORE ID hyperlinks, duplicate
   CORE IDs, missing catalog entries, and write failures.
8. [x] Update the Result Explorer layout with compact run metadata, a resizable
   SDTMIG table/detail splitter, a concise no-match state, and the separate
   enhanced-export action.
9. [x] Add unit and regression tests before Windows acceptance.

`[x]` means implemented in source and covered by the available automated
checks. Windows 11 packaging, real CORE execution, and manual target-machine
acceptance remain separate gates and are not implied by a checked item.

### Implementation status — 2026-12-03

The source implementation now covers the approved plan items above: the
version-aware catalog and `SDTMIG Content` tab, CORE ID navigation, compact
collapsible run metadata, a resizable SDTMIG table/detail splitter, concise
no-match feedback, the separate Enhanced XLSX export with internal CORE ID
links, and unit/UI regression coverage including long Unicode messages.

These changes were implemented together because the catalog, UI traceability
view, and enhanced workbook must use the same version/revision/hash lookup;
implementing only one consumer would make the displayed and exported
traceability inconsistent. The native CORE workbook, validation outcomes,
filters, pagination, and source-location behavior remain unchanged.

Still pending are Windows 11 packaging, real CORE validation, and manual
synthetic-data acceptance on the target machine. Automated tests do not claim
those acceptance levels.

### Acceptance record — 2026-12-04

- **Updated:** The GitHub Actions automatically generated CDISC ZIP was
  downloaded, fully extracted, and used on Windows.
- **Result:** The CDISC package started and operated normally; no blocking issue
  was observed during this user smoke acceptance.
- **Reason for recording:** This provides real target-machine evidence for the
  CDISC package while keeping package-level acceptance traceable in the same
  construction plan as the implementation decisions.
- **Scope limit:** This does not confirm Base, P21-only, or P21 + CDISC package
  acceptance, full real CORE validation, or completion of every Windows
  acceptance checklist item.

### Follow-up issue — 2026-12-04

- **Observed:** After running validation on an XPT dataset, the user selected
  `Save Enhanced XLSX...`, but the exported workbook did not contain the
  `SDTMIG Content` worksheet or its metadata.
- **Expected:** Enhanced XLSX must always be a copy of the native workbook with
  the SDTMIG Content worksheet added, even when individual CORE IDs have no
  matching local metadata; unmatched rows should be shown as `NOT MAPPED`.
- **Status:** Investigation and fix pending. This is separate from the
  confirmed CDISC package startup/user smoke acceptance above.
- **Initial scope:** Check the XPT-specific native workbook path, Enhanced XLSX
  export invocation, packaged `openpyxl` availability, and catalog/result
  hand-off before changing validation or native report behavior.

[2026-12-04 luna5.6 high] **Investigation and implementation update**

- **Root cause:** `ResultExplorer` did not update the enabled state of
  `Save Enhanced XLSX...` according to whether the current run actually
  produced a native XLSX report. When `native_report_paths` did not contain an
  `.xlsx` file, the button could remain clickable while `save_enhanced_xlsx()`
  silently returned after failing to find the source. This could mask an
  XPT/SAS7BDAT report-path problem and make the user believe that an enhanced
  file had been exported while opening an old or native workbook instead. The
  exporter also did not reopen the saved artifact to verify that
  `SDTMIG Content` was present.
- **Changes:**
  1. Enable the native XLSX and Enhanced XLSX buttons from the current
     `.xlsx` report path; show a clear error when the native XLSX is missing
     instead of returning silently.
  2. Write Enhanced XLSX to a temporary file, create `SDTMIG Content`, add the
     CORE ID links, reopen the file to verify the worksheet, and only then
     replace the destination. This prevents incomplete output artifacts.
  3. Keep the native XLSX unchanged; when no SDTMIG metadata matches, retain
     the worksheet and write `NOT MAPPED` without changing CORE validation
     results or the catalog lookup contract.
- **Current status:** Source changes and automated regression coverage are
  complete. Windows 11 target-machine retesting is still pending, so the
  original issue's Windows verification boundary remains open.
- **Tests:** Added a UI export regression test using the XPT input path,
  confirming that the output workbook contains `SDTMIG Content`; added tests
  for disabling both export buttons when no native XLSX exists and retaining
  the worksheet when the catalog has no match. Ten focused Result Explorer
  tests passed. The complete CDISC side-car suite passed 56 tests, with one
  real CORE integration test skipped under its existing environment
  precondition. Ruff, compileall, and `git diff --check` also passed.
- **Verification boundary:** A real XPT/SAS7BDAT run has not yet been repeated
  on Windows 11 to open the resulting Enhanced XLSX. The real CORE integration
  test still requires `CORE_ROOT`, `CORE_PYTHON`, and its fixture.

### Follow-up issue — SAS7BDAT validation may appear hung on another Windows PC — 2026-12-04

- **Observed:** During CDISC validation of a SAS7BDAT study on another
  Windows computer, the run repeatedly appeared to hang and the application
  became difficult or impossible to interact with. This has not yet been
  reproduced or confirmed as either a CORE process stall or a Qt UI-thread
  stall.
- **Expected:** Validation should remain visibly active while CORE is running;
  the window should continue repainting, show elapsed/progress state, and
  allow the user to cancel or inspect diagnostics. A slow SAS7BDAT validation
  must not be presented as an unresponsive application.
- **Status:** Recorded for diagnosis; no code change is authorized by this
  record. The issue remains open until a reproducible trace identifies the
  blocking stage and a regression test is added.
- **Why this is separate:** The previous Windows acceptance only confirmed
  that the automatically generated CDISC package started and operated in a
  smoke test. It did not establish that a full SAS7BDAT CORE run remains
  responsive on every target machine.
- **Diagnostic scope:** Check the worker/thread boundary, CORE subprocess
  stdout/stderr draining, progress-signal frequency, result/catalog parsing
  after process completion, SAS7BDAT-versus-XPT input paths, and packaged
  runtime/antivirus/path-permission differences. Do not change CORE rules or
  native report behavior as a workaround.
- **Evidence required for implementation:** run timestamp and selected input
  type, last visible domain/progress message, whether CPU usage and the CORE
  child process continue, cancellation result, and the local run diagnostics
  or stderr log. A fix must include a stable automated regression test for the
  identified blocking condition plus a Windows synthetic-data acceptance
  check.

### [2026-12-04 luna5.6 high] Investigation update — validation and report-generation responsiveness

- **New observation:** Follow-up discussion narrowed the visible delay. SAS7BDAT
  loading itself is generally progressing normally; the longer quiet period is
  usually during CORE rule validation, followed by an apparent `No response`
  state while the JSON report is being generated or handed back to the Viewer.
  This is still a code-level diagnosis and has not been confirmed by a Windows
  debugger or a reproducible production-data trace.
- **Likely validation-stage cause:** the SQL validation entry point iterates
  through rules sequentially. Each rule can iterate through all uploaded
  datasets and execute one or more large SQL scans, joins, variable expansions,
  or result-evaluation queries. The existing process-pool block is disabled.
  A single expensive rule can therefore leave the UI without a new message for
  a long time even while the CORE child process is active.
- **Progress-observability cause:** the current `percents` reporter emits a
  value when a rule finishes, not while that rule is parsing, executing, or
  evaluating. The Viewer consequently has no reliable current CORE ID, rule
  index, or last-activity heartbeat during a long rule. The validation worker
  remains on a background `QThread`, so this symptom is more consistent with
  missing progress visibility and resource pressure than with a confirmed Qt
  main-thread block.
- **Likely report-generation cause:** the CORE command requests both JSON and
  XLSX. JSON generation first materializes the complete summary, issue-detail,
  and rules-report structures in memory and sorts the full issue-detail list,
  then serializes the result. The current detail aggregation repeatedly builds
  larger lists, which can amplify CPU and memory use for very large issue
  sets. The parent side then reads the entire JSON into memory, normalizes all
  issue records, and writes them into SQLite before it emits completion. A
  large report can therefore cause paging or heavy disk I/O and make Windows
  label the application as unresponsive even though the worker is still
  processing.
- **Progress-boundary cause:** the Viewer currently reports `90%` as one broad
  `Normalizing CORE JSON results` phase. That label can include JSON parsing,
  result normalization, and SQLite persistence; it does not distinguish those
  operations from CORE's child-process JSON/XLSX generation. The user cannot
  tell which operation is waiting from the current status text.
- **Secondary UI risk:** after the worker completes, `ResultExplorer.refresh()`
  scans all outcomes and issue records to rebuild the rules, summary, catalog,
  and detail state. Very large result sets may therefore create a separate
  short main-thread freeze after CORE has already finished. This must be
  distinguished from a CORE validation delay by comparing the child-process
  state and the final progress message.
- **Immediate diagnostic evidence:** for each reproduction, retain the run
  timestamp, selected format, last `core-stdout.log` line, current CORE ID or
  rule percentage, child-process CPU/memory/disk activity, JSON/XLSX file sizes,
  cancellation result, and the elapsed time for source hashing, CORE execution,
  report generation, JSON parsing, SQLite persistence, and UI refresh. A log
  ending at a rule message indicates validation or cleanup; a completed CORE
  process with a large report indicates parsing/persistence; a delay only when
  switching to Results indicates UI materialization.
- **Recommended implementation order:**
  1. add phase-specific status and a non-destructive heartbeat with current
     rule, rule index, phase, last output time, and elapsed time;
  2. record separate timings for CORE validation, JSON generation, XLSX
     generation, JSON parsing, SQLite persistence, and result rendering;
  3. optimize report aggregation and SQLite insertion without changing report
     contents;
  4. only after timing evidence, evaluate SQL/index improvements or controlled
     rule parallelism. Do not enable the existing process-pool block without
     proving database isolation, deterministic results, cancellation behavior,
     and bounded memory use.
- **Regression boundary:** no validation rule, native JSON/XLSX contract, or
  source-data handling is changed by this investigation record. Any later fix
  must add synthetic large-result tests, long-running-rule progress tests,
  cancellation tests, JSON/XLSX equivalence checks, and a Windows 11 acceptance
  run that demonstrates the window remains repaintable and actionable.

### Future architecture item — standalone CDISC application — 2026-12-04

- **Requested direction:** In a later phase, package CDISC Rules Checker as an
  independent Windows application instead of loading it as a SASDataViewer
  sidecar.
- **Current status:** Recorded for future planning only; not started and not
  approved for implementation in the current phase.
- **Reason:** A standalone app could have an independent release cadence,
  runtime, CORE resources, validation workspace, diagnostics, and acceptance
  cycle without coupling CDISC packaging to the main Viewer package.
- **Compatibility constraint:** Until a separate migration plan is approved,
  preserve the current sidecar behavior, lazy loading, manifest/SHA-256/IPC
  checks, native CORE reports, and the existing Base, P21-only, CDISC-only,
  and combined package contracts.
- **Planning scope for a future phase:** define the standalone executable and
  data-directory layout, configuration and version ownership, dataset-folder
  handoff, result/report export, update and rollback strategy, Windows file
  association expectations, security boundary, and migration/compatibility
  tests. The future plan must also state whether the standalone app remains
  usable without SASDataViewer and how the Viewer launches or links to it.

### Test requirements

Unit tests must cover:

- exact CORE ID plus SDTMIG version, rules revision, and rules hash lookup;
- same CORE ID with different SDTMIG references resolving to different rows;
- `Citations` expansion and unmapped-reference handling;
- enhanced workbook creation with the `SDTMIG Content` sheet;
- version-correct CORE ID hyperlinks, including duplicate CORE IDs;
- missing catalog entries, missing native XLSX, and enhanced-workbook write
  failures;
- preservation of the native workbook as a separate, unchanged copy.

UI regression tests must cover:

- the compact result layout and removal of the multi-line metadata banner from
  the main content area;
- user resizing of the SDTMIG table/detail splitter;
- concise no-match messaging without hiding existing result controls;
- `Message` receiving the widest initial allocation, remaining resizable, and
  preserving complete long or multi-line text;
- existing filters, sorting, pagination, CORE ID navigation, and return to
  Issue Details;
- native XLSX export remaining available alongside Enhanced XLSX export.

Packaging regression tests must confirm that the permanent catalog is present
in the CDISC side-car bundle and that Base, P21-only, CDISC-only, and
P21+CDISC bundle contracts remain independent.

### Simulated-data UI acceptance

Before Windows real-data acceptance, use an approved synthetic validation
fixture to exercise the complete Result Explorer flow. The fixture must include:

- multiple CORE IDs with different SDTMIG 3.2, 3.3, and 3.4 references;
- duplicate CORE IDs across versions and multiple citations for one CORE ID;
- long Section, Item, Guidance, Conditions, Actions, and Description values;
- unmapped and missing metadata values;
- non-ASCII text and punctuation;
- enough Rules Report, Issue Summary, and Issue Details rows to exercise
  filtering, sorting, pagination, and CORE ID navigation.

The UI acceptance checks must confirm that:

1. the selected SDTMIG version displays the correct reference and never mixes
   another version's Section or Guidance;
2. long values remain readable through table resizing, horizontal scrolling, or
   the detail panel without truncating the underlying value;
3. the `Message` column is wider than short identifier columns by default and
   can be resized without breaking the other result tables;
4. the no-match state is visible but does not hide result controls;
5. clicking a CORE ID from each result table selects the correct SDTMIG row;
6. the enhanced XLSX contains the same metadata and working hyperlinks as the
   UI selection;
7. the native XLSX remains available and unchanged.

This synthetic fixture is for UI and export acceptance only. It does not claim
that real CORE validation or Windows packaging has been completed.

## Acceptance criteria

- A successful run with a matching catalog displays SDTMIG metadata for every
  CORE ID that has an entry.
- A CORE ID that exists in multiple SDTMIG versions resolves only to the
  references for the version selected for the current validation.
- Clicking a CORE ID opens the new tab and highlights the matching content.
- Duplicate CORE IDs across SDTMIG versions or rules revisions never resolve to
  the wrong entry.
- The CDISC bundle contains
  `cdisc-sidecar/_internal/resources/core-rule-catalog.json`, and its manifest
  passes that path explicitly to the side-car.
- Missing, stale, or incomplete catalog data is visible but does not block
  validation results or native report export.
- `Save Native XLSX...` remains an unmodified native report copy.
- `Save Enhanced XLSX...` creates a separate workbook with an `SDTMIG Content`
  sheet and version-correct CORE ID hyperlinks.
- Failure to create the enhanced workbook does not change validation results or
  remove access to the native XLSX.
- Result metadata remains available without consuming the main SDTMIG content
  area, and the table/detail split can be resized by the user.
- The new unit, UI regression, and packaging regression tests pass without
  weakening existing assertions or skipping existing coverage.
- Synthetic-data UI acceptance confirms complete display of short and long
  SDTMIG metadata, multiple versions, unmapped rows, Unicode text, navigation,
  and enhanced XLSX hyperlinks.
- No existing validation, issue filtering, source-location, or report-export
  tests regress.

## Out of scope

- Embedding the full licensed SDTMIG text in the side-car.
- Changing CORE's native JSON/XLSX output.
- Rewriting CORE rules or validation behavior.
- Runtime network calls to obtain SDTMIG references.

