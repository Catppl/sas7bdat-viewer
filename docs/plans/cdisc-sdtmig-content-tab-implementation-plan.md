# CDISC CORE ID / SDTMIG Content Tab Implementation Plan

## Scope

Add one new `SDTMIG Content` tab to the CDISC Rules Checker result explorer.
The tab will show the SDTMIG traceability metadata for each CORE ID in the
current validation result. Existing CORE validation, native CORE JSON/XLSX
reports, filters, issue drill-down, and source-location behavior remain
unchanged.

## Design

### Build-time rule catalog

The bundle build will use the vendored CORE `list-rules` command for each
supported SDTMIG version (3.2, 3.3, and 3.4). Its JSON output will be
normalized into a read-only local catalog. The catalog will retain the raw
reference data and one entry for every rule/reference combination, rather than
overwriting multiple references for one CORE ID.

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

## Implementation steps

1. Add the catalog schema, loader, exact-version/revision/hash lookup, and a
   build helper that converts `list-rules` JSON to the local catalog format.
2. Add the `SDTMIG Content` tab and selected-rule detail view to
   `ResultExplorer`.
3. Add CORE ID navigation from all three existing result tables.
4. Add an optional `--rule-catalog` application argument and bundle-relative
   catalog discovery; absence of the catalog remains non-fatal.
5. Add fixtures and tests for exact lookup, multiple references, unmapped
   rules, revision/hash mismatch, tab rendering, and navigation.
6. Run the sidecar unit suite, Ruff, and the UI smoke tests.

## Acceptance criteria

- A successful run with a matching catalog displays SDTMIG metadata for every
  CORE ID that has an entry.
- Clicking a CORE ID opens the new tab and highlights the matching content.
- Duplicate CORE IDs across SDTMIG versions or rules revisions never resolve to
  the wrong entry.
- Missing, stale, or incomplete catalog data is visible but does not block
  validation results or native report export.
- No existing validation, issue filtering, source-location, or report-export
  tests regress.

## Out of scope

- Embedding the full licensed SDTMIG text in the side-car.
- Changing CORE's native JSON/XLSX output.
- Rewriting CORE rules or validation behavior.
- Runtime network calls to obtain SDTMIG references.

