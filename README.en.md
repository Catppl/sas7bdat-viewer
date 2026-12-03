# SASDataViewer

[中文](README.md) | [English](README.en.md)

A compact, read-only Windows desktop viewer for clinical `.sas7bdat` and SAS Transport `.xpt` datasets. SASDataViewer uses PySide6, pyreadstat, paged `QTableView` rendering, and a SQLite cache so that day-to-day browsing stays responsive without holding the original SAS file open.

## Contents

- [Features](#features)
- [Mini File Manager workspace integration](#mini-file-manager-workspace-integration)
- [Table Shell Gallery](#table-shell-gallery)
- [Baseline Characteristics Builder module](#baseline-characteristics-builder-module)
- [Change from Baseline module](#change-from-baseline-module)
- [Shift Table Builder module](#shift-table-builder-module)
- [User guide](#user-guide)
  - [Start the application](#start-the-application)
  - [SAS Unicode and ENCODING=ANY](#sas-unicode-and-encodingany)
  - [Common operations](#common-operations)
  - [Source files and temporary data](#source-files-and-temporary-data)
- [PROC MEANS module](#proc-means-module)
  - [Statistics and precision](#statistics-and-precision)
  - [Configuration JSON and code generators](#configuration-json-and-code-generators)
- [Categorical Table module](#categorical-table-module)
- [AE Table Builder module](#ae-table-builder-module)
- [Listing Generator module](#listing-generator-module)
- [Rule-based Table module](#rule-based-table-module)
- [Dataset Compare module](#dataset-compare-module)
- [Merge Datasets module](#merge-datasets-module)
- [P21 Issue Explorer optional extension](#p21-issue-explorer-optional-extension)
- [System testing and packaging](#system-testing-and-packaging)
  - [Test environment](#test-environment)
  - [Automated checks](#automated-checks)
  - [Manual acceptance checklist](#manual-acceptance-checklist)
  - [Verify the source file is not held open](#verify-the-source-file-is-not-held-open)
  - [Build a Windows ZIP](#build-a-windows-zip)
- [Adding a Table Builder](#adding-a-table-builder)
- [Project structure](#project-structure)
- [License](#license)

## Features

| Area | Supported functionality |
| --- | --- |
| Datasets | Open multiple `.sas7bdat` / `.xpt` files in tabs; open files from the command line or Windows file association; browse first-level datasets through a searchable Folder Panel. |
| File safety | Copy the source to a session temporary directory, read only the copy/cache, and clean temporary data on tab close and application exit. |
| Large data | Show metadata and the first batch quickly, then continue caching in the background. Virtual paging avoids rendering the full dataset at once. |
| Encoding compatibility | Use SAS metadata for normal reads; only after a decoding failure, retry UTF-8, Shift-JIS, and finally Latin-1 so that some SAS Unicode datasets marked `ENCODING=ANY` can still be opened. |
| Variables | Collapsible Variables panel, search, metadata, column visibility, Select All, and variable-to-column navigation. |
| Filtering | Hand-written SAS-like WHERE expressions, Excel-style column filters, filter history, column-to-column comparisons, missing-value conditions, SAS temporal literals, and common character functions. |
| Navigation | Sortable columns, `Ctrl+F`/`F3` search, `Ctrl+G` row navigation, copy cells/rows/ranges, and horizontal/vertical scrolling. |
| Analysis | PROC MEANS Simple, PROC MEANS Builder, PROC MEANS Table Builder (Vertical), Baseline Characteristics, Change from Baseline, Shift Table, Efficacy Continuous, Efficacy Categorical, Categorical Table, Rule-based Table, AE Table, row comparison, Dataset Compare, Merge Datasets, and temporary result tabs. |
| Listing | `Tools > Listing Generator` builds record-level QC listings with an optional ADSL LEFT merge, filter, derived columns, stable sort, normal Viewer result tab, and Jinja2 SAS/PROC REPORT code generation. |
| Export | Background CSV export of the current filtered result, current visible columns, and current sort order. UTF-8 BOM is used; manual row highlights are recorded in an additional `HIGHLIGHT` column because CSV cannot store cell background colors. |
| Code generation | JSON-backed Jinja2 SAS generators for the supported table modules, plus the PROC MEANS R generator. The Viewer previews or saves code and never executes it. |
| P21 extension | The optional P21 package imports P21 Excel reports, matches issues to currently opened datasets, opens candidate records, compares latest/previous reports, and exports enriched Excel results. |

The interface follows a compact Windows 11 / SAS Studio-style layout: menu bar, toolbar, dataset tabs, Variables panel, data table, WHERE editor, and status bar.

`View > Apply SAS Date/Time Formats` optionally displays numeric values using each variable's SAS DATE/DATETIME/TIME metadata format; it never changes the raw SQLite value used by WHERE, sorting, comparison, Merge, or analysis. WHERE also accepts metadata-validated SAS literals such as `ADT = '2026-08-03'd`, `ADTM >= '2026-08-03T12:30:00'dt`, and `ATM = '12:30:00't`, plus `INDEX()`, `FIND()`, `UPCASE()`, and `LOWCASE()`.

![SASDataViewer analysis view](docs/screenshots/SASDataViewer-analysis.png)

## Mini File Manager workspace integration

Mini File Manager can open any selected folder directly through this command-line contract:

```text
SASDataViewer.exe --workspace "C:\clinical\project\adam"
```

- Mini File Manager should let the user configure or select the actual `SASDataViewer.exe` path instead of hard-coding an installation location.
- Launch the process with an argument array such as `[viewer_executable, "--workspace", selected_folder]`; do not assemble a shell command string.
- `selected_folder` may be any readable folder, even if it has never been opened or favorited in SASDataViewer. The first external open does not automatically add it to Favorites.
- v1 may open a new SASDataViewer window for every request; single-instance IPC is not required.
- The `Folder Panel` will list first-level `.sas7bdat` and `.xpt` files without recursion and will not automatically open every dataset.
- Path handling must cover spaces, non-ASCII characters, quotes, `#`, and UNC paths.

The current release supports `--workspace`. It opens a new SASDataViewer window and shows the Folder Panel without automatically opening or favoriting datasets in that folder. See [`docs/plans/workspace-folder-view-design.md`](docs/plans/workspace-folder-view-design.md) for the detailed design.

## Table Shell Gallery

`Tools > Table Shell Gallery` opens a large standalone browser for the available table shells. Cards show shell thumbnails (or one shared placeholder when an image is not available); click a card to preview it, then confirm before opening its Builder. The current Gallery includes vertical PROC MEANS, Baseline Characteristics, Change from Baseline, Efficacy Continuous, Efficacy Categorical, Categorical, Rule-based, AE Table, and Shift from Baseline, but not Listing or the regular PROC MEANS Builder.

### Efficacy Continuous Analysis phase one

Phase one is implemented within a deliberately narrow contract and is available from the Gallery. It supports exactly two independent treatment groups, one directly selected numeric outcome, zero or more Context variables, and an unadjusted comparison. The user explicitly identifies the Control and Treatment raw values, and the difference is always **Treatment - Control**. The method is user-selected Welch (default) or pooled Student t-test. Shapiro-Wilk and variance diagnostics are informational only and never switch the selected method. `Summary statistics` and `Unadjusted analysis` can be enabled independently, and each section exposes its own selectable display items in the fixed shell order; both sections and all items are selected by default. Header N comes from a separately selectable Population Dataset.

Adjusted ANCOVA/GLM/LSMean models, interaction or overall tests, repeated measures including MMRM/GEE, median confidence intervals, Mann-Whitney U-tests, automatic method selection, and a Total treatment column remain explicitly outside phase one. See the [Efficacy Continuous Analysis implementation plan](docs/plans/efficacy-continuous-analysis-plan.md) for the exact contract and deferred scope.

### Efficacy Categorical Analysis phase one

Open `Tools > Efficacy Categorical Builder` or its Gallery card. Each ordered Analysis Block selects one categorical outcome and one or more explicit raw event levels; the remaining observed nonmissing levels are non-events. Header N must come from a separate Population Dataset, while level percentages use the observed nonmissing n for the current Context and Treatment. Direction is fixed as Treatment minus Control for risk difference and Treatment divided by Control for odds ratio. There is no Total treatment column.

The user manually selects Pearson Chi-square without Yates correction or two-sided Fisher Exact. The application never switches tests automatically; an expected 2x2 cell below 5 creates a warning when Chi-square is selected. The unstratified model is a participant-level binomial GLM with logit link. The stratified model treats selected strata as categorical fixed effects, with group odds interpreted at the explicit reference profile. The Builder independently exposes 80% and 95% log-scale Wald intervals and an optional global Wald test for treatment by categorical interaction. Separation, nonconvergence, or rank deficiency does not suppress counts; affected model values display `NE` with diagnostics and no automatic 0.5, Firth, or exact-logistic fallback. Results retain the wide/long/cell mapping, JSON v1, and cell drilldown. The SAS generator consumes the same JSON contract; real-SAS execution, Windows/PyInstaller packaging, and clinical-data acceptance remain separate validation steps. See the [Efficacy Categorical Analysis implementation plan](docs/plans/efficacy-categorical-analysis-plan.md) for the complete boundary.

## Baseline Characteristics Builder module

`Tools > Baseline Characteristics Builder` is an independent mixed-item table-shell module with one editable `Overall (N=xx)` summary column. The user explicitly chooses Categorical or Continuous when adding an item, while physical character/numeric storage type always comes from dataset metadata. Character variables are categorical-only; numeric variables may use either role. The filtered source must contain exactly one row per nonmissing `USUBJID`.

Categorical items count distinct participants, exclude missing levels, and support runtime raw-value or custom raw-value ordering. Continuous items have the fixed n, Mean, SD, Median, Q1/Q3, and Min/Max shell order with sample SD and QNTLDEF=5, plus per-statistic Auto/0–4 decimals. A run produces the clinical wide result, an authoritative long result, JSON v1, and raw cell mapping. Categorical drill-down offers numerator and denominator participants; continuous drill-down opens nonmissing source rows. Physical SAS sources support Jinja2 SAS generation; Merge sources do not. The packaged shell preview has no footnote.

## Change from Baseline module

Open `Tools > Change from Baseline Builder` or the matching Gallery card. This module uses an existing numeric change variable in the dataset; it does not derive baseline inside the Viewer. Select an Item, optional Treatment, and one or more Row Variables, then configure independent Dataset and Postbaseline WHERE expressions. Row Variables support user-defined sorting, and Item labels are maintained centrally as `value=label` pairs.

Statistics are selectable and display in the fixed n, Mean, SD, Median, Q1, Q3, Min, Max order. Every statistic except n can use its own 0–4 decimal setting. When Treatment expands across columns, Total can be enabled or disabled and is recomputed independently. Missing change values do not contribute, missing subjects are excluded, and missing treatment values block the run. Duplicate change records produce a warning and are never silently reduced to maximum, first, or last.

Run creates a clinical wide result, an authoritative long result, and `change_from_baseline_config.json` v1. Double-click a statistic cell to open contributing records or distinct subjects. Physical SAS7BDAT sources support Jinja2 SAS generation; Merge Results are limited to the Python reference engine. The Viewer previews or saves generated SAS and never executes it.

## Shift Table Builder module

> **Business status: not yet confirmed.** The current Builder, shell, Python/SAS outputs, and the description below document the existing implementation behavior; they do not constitute an approved production statistical contract. Shift Table results must not be used for a formal analysis until the Parameter/Visit universe, duplicate-record behavior, Missing grade handling, cell/row/column/Total denominators, Treatment Total, Population N, and drill-down rules receive business confirmation. See the [Shift Table design and implementation plan](docs/plans/shift-table-design.md) for the pending scope.

The Builder now contains isolated `One-Way by Treatment` and provisional `Two-Way Overall (Increase / Decrease)` layouts. Two-Way Overall shares one Baseline Grade, uses separately selected pre-derived Increase/Decrease Grade variables and flags, and does not expand Treatment. Blank grades remain visible as blank rows and columns, and each percentage uses the distinct-subject Row Total for the current direction and Baseline Grade. This layout is implemented for technical review but has not completed business acceptance or real-SAS validation.

Open `Tools > Shift Table Builder` or the Gallery's `Shift from Baseline` card. Select the analysis dataset and the Subject, Parameter, Visit, Treatment, Baseline Grade, Post-baseline Grade, and Analysis Flag variables. Load and reorder the Parameter, Visit, Treatment, and Grade levels; their editable display labels and user-defined order drive the output. Parameter and Visit create vertical matrix sections, while v1 expands Treatment across columns only.

Each cell is distinct-subject `n (%)`. Its denominator is the distinct subjects with both grades present in the current Parameter × Visit × Treatment universe. Row, column, grand, and optional overall Treatment totals are independently recomputed. A separate Population Dataset may supply treatment header N; if it is omitted, the Builder asks before using the analysis dataset. Missing grades are excluded with a visible summary. Duplicate Subject × Parameter × Visit × Treatment records produce a warning and are never silently reduced to maximum, first, or last.

Run creates a temporary wide result, an authoritative long result, and `shift_table_config.json`. Double-click or right-click a result cell to drill down to analysis rows; double-click a header to inspect Population N. `SAS Code Generator…` supports physical SAS7BDAT sources and renders `work.shift_table` plus `work.shift_table_long` from the same JSON contract through Jinja2; the Viewer does not execute SAS. The Gallery's Shift from Baseline card contains pageable One-Way and Two-Way Overall shells. Their editable sources are `docs/shells/shift-table-shell.docx` and `docs/shells/shift-table-two-way-overall-shell.docx`.

## User guide

### Start the application

Most users should run the packaged `SASDataViewer.exe`; Python and SAS are not required on the target computer. For source-code execution, use 64-bit Python 3.11 or newer:

```powershell
cd C:\path\to\sas7bdat-viewer
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --trusted-host pypi.org --trusted-host files.pythonhosted.org -r requirements.txt
python -m clinical_data_viewer
```

The project declares `requires-python >=3.11`; it does not pin a specific patch or upper Python version. SASDataViewer does not depend on SAS and does not execute generated SAS programs.

### SAS Unicode and ENCODING=ANY

For normal `.sas7bdat` files, the Viewer uses the encoding reported by file metadata. Only when pyreadstat cannot open a file because of a decoding error does the reader retry, in order, UTF-8, Shift-JIS, and Latin-1.

`ENCODING=ANY` tells SAS not to transcode but does not identify the actual character encoding. If one dataset contains mixed UTF-8, Shift-JIS, or other byte sequences, no single whole-file encoding can guarantee that every text column is decoded correctly. Shift-JIS is commonly relevant to MedDRA/J text. Latin-1 is the final byte-preserving fallback: ASCII English, numbers, and common symbols usually remain readable, but Japanese text may be garbled.

The fallback never changes a dataset that opens normally and never modifies the source file. Its purpose is to let the dataset open so metadata, English variables, and non-Japanese columns remain available. Japanese content should still be verified in the SAS Unicode environment that created the dataset. The first batch and all background cache chunks use the same retry strategy, preventing a file from opening initially and then failing during continued caching.

### Common operations

#### Open, browse, and manage columns

| Action | How to use it | Notes |
| --- | --- | --- |
| Open datasets | Click `Open`; select one or more `.sas7bdat` / `.xpt` files | Each file gets its own tab. |
| Direct open | Run `SASDataViewer.exe "C:\project data\中文\adae.sas7bdat"`, or associate `.sas7bdat` / `.xpt` with the EXE | Spaces and non-ASCII paths are supported. The current version uses multiple windows. |
| Sort | Click a column header; click again to reverse the order | Equal values remain stable by source row order. |
| Choose columns | Check variables in the Variables panel | `Select All` toggles all variables and can restore them after clearing the selection. |
| Inspect metadata | Expand `All Variables` | Shows Variable, Label, Type, Length, and Format. |
| Copy | Select a cell, row, or range and press `Ctrl+C` | The context menu can also copy column names. |

#### Filter and navigate

| Action | Shortcut or entry point | Notes |
| --- | --- | --- |
| Hand-written WHERE | Bottom WHERE editor, `Apply`, or `Ctrl+Enter` | Supports comparisons, column-to-column comparisons, `IN`, `BETWEEN`, `CONTAINS`, `LIKE`, missing checks, and logical operators. Invalid input stays in the editor with an error message. |
| Column filter | Click the `▼` at the right of a header | Supports values, Missing, numeric Between, and character Contains; the generated condition is synchronized to WHERE. |
| Exact value filter | Search a loaded value such as `ALB` | Generates `PARAMCD in ("ALB")`, not `not missing(PARAMCD)`. |
| Text search | `Ctrl+F`, `F3`, `Shift+F3` | Searches the current filtered result and visible columns. |
| Go to row | `Ctrl+G` | Enter a 1-based row number in the current result. |
| Filter history | `Filter History` | Restore, delete, or clear successful WHERE conditions. Applying is required after a condition is filled back in. |
| Clear filter | `Clear Filter` or `Clear` | Restores the display without changing source data. |

#### Analysis and export

| Feature | Entry point | Result |
| --- | --- | --- |
| PROC MEANS Simple | Right-click a numeric column → `PROC MEANS (Simple)` | Statistics for the current filtered result. `n (Subjects)` is distinct nonmissing `USUBJID`; `N (Values)` is the number of nonmissing analysis values. |
| PROC MEANS Builder | `Tools > PROC MEANS Builder` | Multiple Analysis/BY/CLASS variables, Decimal Group Variables, statistics, a long-format temporary result tab, and configuration JSON. |
| Categorical Table | `Tools > Categorical Table Builder` | Multiple categorical items, treatment `n (%)`, denominator strategies, Total, drill-down, JSON v1, and SAS code generation. |
| AE Table | `Tools > AE Table Builder` | Automatically discovers Any AE → SOC → PT rows, counts distinct `USUBJID`, supports Population/Same-universe denominators, long result, drill-down, and JSON v1. |
| SAS/R code | `SAS Code Generator…` or `R Code Generator…` in Builder | Read-only code preview and Save As; SAS/R is not executed by the viewer. |
| Row comparison | Select multiple row numbers with `Ctrl`, then right-click Compare | Highlights only different columns in the selected rows. |
| Dataset Compare | `Tools > Compare Datasets` | Main/QC matching, difference output, warning rows, source-row navigation, filtering, sorting, and CSV export. |
| Merge Datasets | `Tools > Merge Datasets` | Select Left/Right datasets and common BY variables, run four join types, detect incompatible or many-to-many keys, and create a lineage-preserving temporary result tab. |
| P21 issue review | `Tools > P21 Issue Explorer` in the optional P21 package | Import a P21 report and match Domain/Rule issues against currently opened datasets. The base package does not show this entry. |
| CSV export | `Export CSV` | Exports current filtered rows, visible columns, and current sort order in the background. |
| Reload | `Reload` | Recreates the temporary copy from the original path and attempts to preserve WHERE and visible columns. |

While a large dataset is still caching, the table shows a `Rows cached` status. Browsing, copying, and column selection remain available; filtering, sorting, search, row navigation, and export wait for the complete cache so that results cannot be incomplete.

### Source files and temporary data

The original file is opened only long enough to create a session copy. After that, pyreadstat and SQLite read the temporary copy/cache, so SAS can overwrite, delete, or regenerate the original file.

Typical Windows locations:

```text
%LOCALAPPDATA%\ClinicalDataViewer\temp\cde-<time>-<pid>-<id>\<dataset-id>\
%LOCALAPPDATA%\ClinicalDataViewer\filter_history.sqlite
%LOCALAPPDATA%\ClinicalDataViewer\settings.json
```

Closing a dataset tab removes its temporary directory. Normal exit removes the session directory; startup also removes stale directories from abnormal exits. Filter history stores the original path, filename, WHERE text, and UTC time, not data rows.

## PROC MEANS module

PROC MEANS is read-only and never writes back to SAS7BDAT. Simple analyzes one numeric variable. Builder supports multiple Analysis, BY, and CLASS variables and writes a temporary long-format SQLite result tab.

`Tools > PROC MEANS Table Builder (Vertical)` is an independent clinical-table builder and does not change Simple or the existing Builder. Select multiple Analysis Variables, Group Variables such as Treatment/Visit, and statistics; use Up/Down to set statistic order. Each analysis variable becomes an Item, with centralized `variable = label` maintenance and per-variable Base Decimal Places. Q1/Q3, Min/Max, and 95% CI Mean are displayed as combined rows. A separate Population Dataset and Population Treatment Variable are supported; without one, Run asks whether to calculate header N from the current analysis dataset. The result is a temporary SQLite tab with `proc_means_vertical_config.json`; use `View > Open PROC MEANS Vertical Long Result` for the long result, or `SAS Code Generator…` for a readable runtime PROC MEANS program. Merged sources are not supported by this generator yet.

### Statistics and precision

- `n (Subjects)`: distinct nonmissing `USUBJID` values among rows where the analysis variable is nonmissing.
- `N (Values)`: nonmissing analysis observations.
- `NMISS`: missing analysis observations.
- Mean, sample SD, SE, Median, Q1, Q3, Min, Max, LCLM, and UCLM.
- Q1/Q3/Median follow the Python implementation of SAS `QNTLDEF=5`.
- BY and CLASS are stored separately but both participate in grouping; CLASS uses NWAY semantics and retains missing groups.

Settings support `+0` through `+4` decimal offsets for each statistic. The final display precision is:

```text
min(observed base decimals + statistic offset, 4)
```

Builder can infer base precision by Analysis Variable plus the complete Decimal Group combination. SQLite keeps full precision; table and CSV use the same half-up display formatting.

### Configuration JSON and code generators

Builder writes `proc_means_config.json` next to the temporary result. JSON v3 is shared by the SAS and R generators and stores the original source path, variable metadata, the Python WHERE AST, Analysis/BY/CLASS variables, statistics, Python calculation semantics, and dynamic decimal rules. It does not store a viewer temp path or a fixed precision for one parameter.

The SAS generator renders Jinja2 templates under `clinical_data_viewer/codegen/sas/templates/`. Work members use the lower-case source dataset prefix, for example `work.adlb_source` and `work.adlb_aval_stats`; the final result remains `work.proc_means_result`.

The R generator renders `clinical_data_viewer/codegen/r/templates/proc_means.R.j2`. It uses `haven::read_sas()` for SAS7BDAT and `haven::read_xpt()` for XPT, the saved Python WHERE AST, missing-aware grouping, the Python PROC MEANS statistics contract, dynamic precision inference, and half-up display columns. Install the R dependency once with:

```r
install.packages("haven")
```

Generated scripts produce a `proc_means_result` data frame. The viewer previews and saves code but does not execute SAS or R.

![PROC MEANS Builder](docs/screenshots/SASDataViewer-proc-means-builder.png)

![SAS Code Generator](docs/screenshots/SASDataViewer-sas-code-generator.png)

## Categorical Table module

Open `Tools > Categorical Table Builder` to configure one or more categorical Items, treatment and subject-ID variables, the counting unit, percent digits, and an independent `Numerator WHERE`. It is initially inherited from the active source tab, but editing it never changes that source tab. Run creates a paged `Categorical Table Result` SQLite tab which retains normal visible-column selection, WHERE filtering, sorting, copying, and CSV export. Its default clinical-table layout uses a bold Item header row, indented Levels, and treatment/Total `freq (percent)` columns.

| Denominator | Source and rule |
| --- | --- |
| Population N | Numerator uses source + Numerator WHERE; denominator uses only the user-opened or browsed ADSL + Population WHERE. Treatment, subject ID, and context variables are configurable; Total is recomputed for the eligible ADSL population. |
| Non-missing N | The current analysis dataset + Numerator WHERE, restricted to a configurable non-missing analysis-value variable. |
| Baseline + Postbaseline n1 | The current analysis dataset + Numerator WHERE, with the required baseline and postbaseline WHERE predicates layered on top. A postbaseline record is eligible only when the same treatment/context/subject has an eligible baseline record. Record-count mode does not deduplicate. |

Each Item can have its own context variables, such as `PARAMCD + AVISIT`, and may opt into a `(Missing)` level. The same session SQLite retains an authoritative long table with `ITEM`, `ITEM_LABEL`, context variables, `LEVEL`, `TRT`, `FREQ`, `DENOM`, and `PCT`. With the default Result tab active, select `View > Open Categorical Long Result` to open it as an independent normal Viewer tab with WHERE, sorting, visible-column selection, and CSV export. Double-clicking a populated `n (%)` cell offers Numerator Records, Numerator Subjects, and Denominator Subjects as independent temporary query tabs. Closing the Categorical Result tab does not clear the Builder configuration; only the Builder's bottom `Clear` button clears its Items, WHERE, denominator, and table settings.

Every successful run stores `dataset.sqlite` and `categorical_config.json` v1 in the same session-temporary result directory. The JSON is the stable cross-language business contract for variable metadata, Filter ASTs, Items and Contexts, count type, resolved treatment order, Population/Non-missing/n1 denominators, Total, sorting, and display rounding. Physical SAS7BDAT/XPT sources can use `SAS Code Generator…` directly from the Builder. Its Jinja2 template follows the readable Rule-based generator style: short WORK names, explicit treatment conditional counts, an independent section per Item, and final `item + col1-colN` plus long output. Merge Results remain valid Python Categorical sources, but their SAS generator is disabled because they do not represent a physical SAS source. The viewer previews/saves code and does not execute SAS; real-SAS validation is still required.

## AE Table Builder module

Open `Tools > AE Table Builder` to create the standard clinical Adverse Events by System Organ Class and Preferred Term table. Select the source, independent Dataset Filter, treatment variable, SOC variable (AEBODSYS is preferred when present), and PT variable (AEDECOD is preferred when present). Subject ID is fixed to `USUBJID`; every frequency is a distinct-subject count, and SOC frequencies are calculated independently rather than summed from PT rows.

Version 1 supports Population N (ADSL) and Same-universe N. The Population WHERE is independent from the AE Dataset Filter. Any AE and Total rows can be enabled, and percentages support 0–4 digits. The subject count variable is fixed to `USUBJID`. SOC and PT rows are sorted by descending Total frequency with case-insensitive alphabetical tie-breaking. Missing SOC/PT values are excluded by default, with an option to display them as `Uncoded`. Missing treatment values block calculation.

Each successful run creates a paged `AE Table Result` tab and stores `dataset.sqlite`, `ae_table_config.json` v1, and the authoritative long result in the same session-temporary directory. The JSON `sort` block is the reusable business contract: generated AE SAS code recalculates SOC/PT frequencies on every run and applies that rule. `resolved_hierarchy` is only the current Python reference-run snapshot for audit, debugging, and validation; it is not a fixed ordering input for the generator. The long result stores explicit `TRT_ORDER` and displays rows by `ROW_ORDER, TRT_ORDER`, never by SQLite insertion order. Use `View > Open AE Table Long Result` to open the long table. Double-click an Any AE, SOC, or PT `n (%)` cell to drill down to numerator records, numerator subjects, or denominator subjects. AE results reuse normal paging, WHERE filtering, sorting, visible-column selection, copying, and CSV export. Merge Results are accepted as Python AE sources; AE SAS code generation is available for physical SAS sources and is disabled for Merge Results.

### Pending: AE SOC/PT/Worst Grade (Toxicity Grade)

The existing standard `Any AE → SOC → PT` logic is unchanged. The additional Worst Grade/Toxicity Grade layout is currently marked as **business logic not yet confirmed and not approved as a production contract**. The derivation scope for worst grade, grade variable and level mapping, the Fatal rule based on `AEOUT='FATAL'`, exact/threshold/Missing/zero-frequency rows, denominators, and drill-down universes still require business confirmation. Any existing shell or preview is a layout reference only and does not mean that the statistical logic has been accepted; the extension must not be used for a formal analysis until confirmation. See the [AE SOC/PT/Worst Grade extension plan](docs/plans/ae-worst-grade-table-implementation-plan.md) for the pending scope.

## Listing Generator module

Open `Tools > Listing Generator` for a lightweight record-level QC Listing. Its pipeline is fixed: **Source Dataset → Optional ADSL LEFT Merge → Data Filter → DATA Step columns → PROC SORT → PROC REPORT**. The Builder remains bound to the source that was active when it was opened; switching tabs never silently changes the source or clears inputs, and closing that source prompts the user to press `Clear` first.

Each compact one-line Column configuration includes Expression, Output Name, Label, Format, Sort, Direction, Report Type, In Report, and an optional division-by-zero post-process. `In Report=Yes` columns are user-named `$200` character display values (for example, `ITEM`). `In Report=No` columns remain visible in the Python Result Tab for QC and can retain numeric/date values for sort, but are excluded from PROC REPORT.

Version 1 supports direct variables, `||`, `CATS`, `CATX`, `STRIP`, `UPCASE`, `LOWCASE`, `SUBSTR`, `SCAN`, `COALESCE`, `COALESCEC`, `PUT`, `INPUT`, and simple arithmetic. Expressions are stored as ASTs shared by the Python reference engine and SAS generator. Numeric values in character concatenation use the variable metadata SAS format when present. `CATX` suppresses missing arguments and their delimiters. For a direct `A / B` expression, the optional post-process returns missing when `B=0` and emits an explanatory SAS comment.

The optional ADSL merge defaults to `USUBJID` and is always a source LEFT merge. ADSL missing BY values are warned and excluded from the merge; source missing BY values remain unmatched; duplicate non-missing ADSL BY values block execution. Keep and Drop are mutually exclusive. Non-BY duplicate variables require Ignore or an explicit Rename such as `AGE=AGE_ADSL`; source values are never silently overwritten. The Data Filter runs after the merge and before derivation, so it may reference selected ADSL variables. Derived columns cannot yet be inputs to other derived expressions or the filter.

Run creates a background, session-temporary SQLite `Listing Result` tab that reuses normal Variables, WHERE, sorting, copying, search, and CSV. There is no separate long result or drill-down because the Listing is already record-level. The result directory includes `listing_config.json` v1 and is removed when the result closes. A real SAS7BDAT/XPT source can use `SAS Code Generator…`; the Jinja2 `listing.sas.j2` template renders merge, filter/derivation, sort, and PROC REPORT. A Merge Result may run the Python Listing but its SAS generator is disabled because it has no real SAS source path. The application previews/saves SAS but never executes it.

## Rule-based Table module

Open `Tools > Rule-based Table Builder` to turn multiple clinical rules into an `n (%)` table. Each row has an Item, an optional WHERE condition, an indentation level, and a fixed `distinct USUBJID` count. The Dataset-level Filter initially inherits the active dataset tab's WHERE, but editing it in the Builder never changes the source tab.

The first version supports three independent denominators:

| Denominator | Scope |
| --- | --- |
| Population N | Numerator: source + Dataset Filter + Row Filter. Denominator: the opened or browsed ADSL + Population WHERE. The two WHERE conditions remain independent. |
| Non-missing N | Source + Dataset Filter, with the selected Analysis Value required to be non-missing for the denominator universe. |
| Same-universe N | The source Dataset Filter treatment universe; a rule's Row Filter is not incorrectly applied to the denominator. |

Calculation is blocked when a Rule row contains missing treatment values; the warning lists the affected Rule row and record count, and the user must change the Dataset Filter or Row Filter before rerunning. Results are stored in session-temporary SQLite, never written as SAS files, and reuse normal paging, WHERE filtering, sorting, visible-column selection, copying, CSV export, and drill-down. The default result is a clinical wide table; use `View > Open Rule-based Long Result` to open the same result in a long-format Viewer tab. Closing the result tab releases the result and the retained source/ADSL temporary caches.

Each successful Rule-based Result directory also contains `dataset.sqlite` and `rule_based_config.json`. The JSON follows the fixed Rule-based Table configuration v1 contract and records the input dataset, complete variable metadata, Dataset/Row/Population filter text and Filter AST, distinct `USUBJID`, resolved treatment order, denominator, Total, percent, and display-rounding semantics. It is the only business configuration source for the SAS Generator. This version provides Rule-based SAS Code Generator v1 for real SAS7BDAT/XPT sources; a Merge Result is explicitly stored as `input.kind="merge"` and is not available for code generation. The Rule-based R Generator is not implemented.

![Rule-based Table clinical wide result](docs/screenshots/SASDataViewer-rule-based-result.png)

## Dataset Compare module

`Tools > Compare Datasets` opens the right-side panel. Select or browse a Main dataset and a QC dataset. The comparison always uses the complete original caches and ignores the current WHERE, visible columns, and sort order of the input tabs.

| Setting | Behavior |
| --- | --- |
| Group Variables | Up to three variables with identical values and frequencies can be recommended automatically; users can adjust them. |
| Match Variables | All comparable common variables are selected by default. Weights and numeric tolerance are configurable. |
| Key Variables | Optional; controls which differences are emitted, but does not force observation matching. |
| Matching | Within each group, weighted costs and a Hungarian one-to-one assignment determine Main/QC pairs. Threshold and ambiguity checks can reject unsafe matches. |
| Output status | `Different`, `Main only`, `QC only`, `Unmatched`, and `Ambiguous`. Main/QC-only and unmatched records are shown as warnings with a pale red background. |
| Result tab | Temporary SQLite-backed tab with Main followed immediately by QC for each pair. It supports WHERE, column filters, sorting, copying, source navigation, and CSV. |
| Advanced details | `COMPARE_PAIR`, `MATCH_COST`, and `MATCH_MARGIN` are hidden by default. They may be displayed in the result tab, but are never exported to CSV. |

Compare Result does not create a SAS file. Closing the tab removes its temporary SQLite. It cannot be reloaded, re-compared, or used as a PROC MEANS source.

## Merge Datasets module

Open `Tools > Merge Datasets` to show the right-side panel. Select two already-open, fully cached datasets as Left and Right, then check one or more common BY Variables. The input tabs' current WHERE, column filters, sort order, and visible-column selection are ignored: Merge always uses both complete caches.

| Setting | Behavior |
| --- | --- |
| Join Type | `Left Join`, `Right Join`, `Inner Join`, or `Full Join`. |
| BY Variables | Only variables present on both sides are listed; multiple variables form one composite key. Types must match and are never silently cast. |
| Duplicate names | BY variables are kept once. Non-BY duplicate Right variables use a stable `_RIGHT` suffix, then `_2` if needed. |
| Missing BY values | Missing values do not match another missing value; empty/whitespace character keys are also treated as missing. |
| Many-to-many | Duplicate-key counts are checked before execution. If a key is duplicated on both sides, a warning requires explicit confirmation. |

The result opens as `Merge Result - Left + Right` and reuses the normal Viewer Variables panel, WHERE, column filters, sorting, copying, and CSV export. It preserves:

- `_MERGE_STATUS`: `MATCHED`, `LEFT_ONLY`, or `RIGHT_ONLY`.
- `_LEFT_SOURCE_ROW` / `_RIGHT_SOURCE_ROW`: source-cache `_source_row` values, or blank when one side is absent.

The result is written only to session-temporary SQLite. Left and Right are never modified and no SAS file is generated. Closing the Merge Result tab releases its result and any retained source-cache directories.

Merge Result keeps `kind="merge"`, but is accepted as an analysis source for PROC MEANS, Categorical Table, Rule-based Table, and another Merge. Other temporary result kinds are not automatically added to those source selectors. The optional `Sort by` editor accepts a result variable on Enter, defaults each new item to `ASC`, supports `DESC`, reordering, and removal. With no user sort, the output uses a stable source-row order; user sort values are followed by source-row tie-breakers.

## P21 Issue Explorer optional extension

P21 Issue Explorer is an optional side-car process, separate from the Viewer. `Tools > P21 Issue Explorer` is shown only in a package built with `scripts/build_windows.ps1 -IncludeP21` and only after the manifest and executable integrity checks pass. The base package neither loads nor exposes this entry.

The Explorer imports a P21 Excel report, locates the `Issue Details` worksheet and headers, and presents issues, rule summaries, and candidate records by Domain and Rule ID. Authenticated local IPC requests read-only snapshots of currently opened Viewer datasets. Matching supports character, numeric, DTC, and missing values, plus report-record-based Record Match. Record Match is a reliable cross-check only when the P21 report and current dataset use the same data version and row order.

Candidate records can be opened as a Viewer `P21 Result View` or exported to Excel with P21 Record, Message, Match Status, and current-data variables. When a report references `DM:variable`, the Result View and Excel export can add matching `DM_` columns by `USUBJID`; those display-only columns do not participate in issue matching. The extension also compares latest and previous reports. Data exchange uses session-temporary snapshots that follow the Viewer/side-car lifecycle.

CDISC Result Explorer tables give the `Message` column extra initial width because rule messages are commonly the longest review text. Users can drag the column boundary to resize it, and long messages remain available through horizontal scrolling rather than being silently elided. Run metadata is collapsed by default; the SDTMIG table and selected-entry details use a user-resizable vertical splitter, while concise no-match feedback remains visible without hiding result controls. `Save Enhanced XLSX...` creates a separate copy of the native CORE workbook, adds an `SDTMIG Content` sheet, and links CORE IDs from the three result sheets to the matching traceability row; the native workbook is unchanged.

## System testing and packaging

### Test environment

Run the following on Windows 10/11 64-bit before release:

```powershell
cd C:\path\to\sas7bdat-viewer
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --trusted-host pypi.org --trusted-host files.pythonhosted.org --upgrade pip
python -m pip install --trusted-host pypi.org --trusted-host files.pythonhosted.org -r requirements-build.txt
python --version
python -c "import PySide6, pyreadstat, jinja2; print('PySide6 OK'); print('pyreadstat', pyreadstat.__version__); print('Jinja2', jinja2.__version__)"
```

### Automated checks

```powershell
ruff check clinical_data_viewer tests run.py
ruff format --check clinical_data_viewer tests run.py
python -m compileall -q clinical_data_viewer tests run.py
python -m unittest discover -s tests -v
```

Expected results:

- Ruff reports `All checks passed!`.
- Compilation exits successfully.
- The test suite reports `OK`; the UI smoke test should not be skipped when PySide6 is installed.
- Tests cover WHERE parsing/type validation, paging/filtering/sorting, CSV and UTF-8 BOM, history persistence, temp cleanup, PROC MEANS JSON v3 and code generation, SAS/R runtime decimal behavior, and Dataset Compare matching/output rules.

### Manual acceptance checklist

Use copies of real SDTM/ADaM files, not the only production copy. Check the following:

1. Open 2–3 datasets and verify tabs, row counts, column counts, and metadata.
2. Clear all selected variables, click Select All again, and verify that every variable returns.
3. Test sorting, cell/row/range copying, WHERE syntax, column-to-column comparisons, column filters, Filter History, `Ctrl+F`, `Ctrl+G`, and CSV output.
4. Run PROC MEANS Simple and Builder, including missing groups, multiple Decimal Group Variables, long-format output, query drill-down, JSON v3, SAS/R code preview, and precision offsets.
5. Test Row Comparison with non-contiguous Ctrl-selected rows; only selected rows and differing columns should be highlighted.
6. Test Dataset Compare with reordered rows, duplicate groups, tolerance, threshold, ambiguity, Main/QC-only records, one-sided variables, source navigation, Advanced details, filtering, sorting, and CSV exclusion of internal fields.
7. Close and reopen the application; verify WHERE history restoration and stale temporary-directory cleanup.
8. Launch the EXE with `.sas7bdat` and `.xpt` paths containing spaces and non-ASCII characters, and test both file associations.

### Verify the source file is not held open

Create a dedicated test copy, open it, wait for caching to complete, then in another PowerShell window run:

```powershell
Remove-Item ".\manual-test\lock-test.sas7bdat"
Copy-Item ".\manual-test\lock-test-backup.sas7bdat" ".\manual-test\lock-test.sas7bdat"
```

Both commands should succeed while the old tab remains browsable.

### Build a Windows ZIP

Build on Windows. macOS cannot cross-build a usable Windows EXE with PyInstaller. The project uses PyInstaller `onedir`; the release artifact is a ZIP containing the full program directory.

Recommended:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\build_windows.ps1
```

The default command builds the base package. To build both the base and optional P21 editions:

```powershell
.\scripts\build_windows.ps1 -IncludeP21
```

The base ZIP is created before the side-car is injected and contains no P21 manifest, so its Tools menu does not expose P21 Issue Explorer. The P21 build places the independently packaged side-car under `_internal\p21-sidecar`, writes a protocol/executable/SHA256 manifest, and produces `dist\SASDataViewer-P21-Windows-x64.zip`. The manifest contains no patient data or environment secrets.

To create all four unique release packages (Base, P21-only, CDISC-only, and P21 + CDISC) in one command, use:

```powershell
.\scripts\build_windows_all.ps1
```

This reuses the full CDISC + P21 build once, then derives and re-verifies the CDISC-only package from the verified combined bundle. It produces:

```text
dist\SASDataViewer-Windows-x64.zip
dist\SASDataViewer-P21-Windows-x64.zip
dist\SASDataViewer-CDISC-Windows-x64.zip
dist\SASDataViewer-P21-CDISC-Windows-x64.zip
```

Use `-RecreateVenv` when the existing build environment must be recreated:

```powershell
.\scripts\build_windows_all.ps1 -RecreateVenv
```

The existing `build_windows.ps1` and `build_windows_cdisc.ps1` scripts remain available for single-edition or selected-combination builds.

Command-to-package mapping:

| Command | ZIP packages |
| --- | --- |
| `.\scripts\build_windows.ps1` | `SASDataViewer-Windows-x64.zip` |
| `.\scripts\build_windows.ps1 -IncludeP21` | `SASDataViewer-Windows-x64.zip`, `SASDataViewer-P21-Windows-x64.zip` |
| `.\scripts\build_windows_cdisc.ps1` | `SASDataViewer-Windows-x64.zip`, `SASDataViewer-CDISC-Windows-x64.zip` |
| `.\scripts\build_windows_cdisc.ps1 -IncludeP21` | `SASDataViewer-Windows-x64.zip`, `SASDataViewer-P21-Windows-x64.zip`, `SASDataViewer-P21-CDISC-Windows-x64.zip` |
| `.\scripts\build_windows_all.ps1` | All four ZIP files above |

Base and P21-only may be regenerated and overwritten by combination builds. Use `build_windows_all.ps1` when all four unique release packages are required.

#### ETFL validation data

The repository keeps the siera ETFL validation corpus under `validation_data\etfl`, preserving its `adam`, `metadata`, and `reference` directories. See [validation_data/etfl/SOURCE.md](validation_data/etfl/SOURCE.md) for the pinned upstream commit and license. Local standard release packages exclude this approximately 37 MB corpus by default; build a validation package explicitly with:

```powershell
.\scripts\build_windows_all.ps1 -IncludeValidationData
```

The switch is available only on `build_windows_all.ps1` and places the corpus only in the most complete `SASDataViewer-P21-CDISC-Windows-x64.zip`; the Base, P21-only, and CDISC-only packages do not contain it. The files are copied read-only to `validation_data\etfl` in the extracted application directory, where users can open the XPT files directly. This corpus is for software validation only and is not project clinical data.

#### GitHub Actions automatic build

The repository workflow at `.github/workflows/windows-build.yml` starts the Windows build and candidate release automatically after a push to `main`; no manual trigger is required. The workflow:

1. Prepares 64-bit Python 3.12 on a GitHub Windows runner.
2. Runs the existing `scripts\build_windows_all.ps1` without skipping Ruff, unit tests, PyInstaller, or side-car manifest/hash verification.
3. Produces the Base, P21-only, CDISC-only, and P21 + CDISC ZIP files.
4. Reads the latest formal SemVer tag from GitHub (for example, `v0.90.02`) and generates a pre-release tag such as `v0.90.3-auto.20261203.42`.
5. Uses `-IncludeValidationData` so the ETFL validation corpus is included only in the most complete P21 + CDISC automatic release package.
6. Calculates `SHA256SUMS.txt` and uploads each ZIP as a separate GitHub Release asset.

After the run completes, download the four ZIP files and `SHA256SUMS.txt` separately from the GitHub **Releases** page. The Actions Artifact is only used to transfer files inside the build and is not the end-user download entry. Automatically created versions carry the `-auto` suffix and are marked as pre-releases; after completing the [Windows acceptance checklist](docs/windows-acceptance.md), create the formal version manually without the `-auto` suffix. If the repository has no formal `vMAJOR.MINOR.PATCH` tag, the workflow stops and asks for an initial version instead of guessing.

The script accepts any Python 3.11+ interpreter without hard-coding a patch version:

```powershell
.\scripts\build_windows.ps1 -PythonExe "C:\Path\To\Python311\python.exe"
.\scripts\build_windows.ps1 -PythonExe "C:\Path\To\Python311\python.exe" -RecreateVenv
```

It creates/updates `.venv`, installs dependencies, runs checks and tests, builds the GUI `onedir`, creates `dist\SASDataViewer-Windows-x64.zip`, and prints artifact sizes and SHA256 values.

Manual equivalent:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --trusted-host pypi.org --trusted-host files.pythonhosted.org -r requirements-build.txt
ruff check clinical_data_viewer tests run.py
ruff format --check clinical_data_viewer tests run.py
python -m compileall -q clinical_data_viewer tests run.py
python -m unittest discover -s tests -v
pyinstaller --noconfirm --clean SASDataViewer.spec
Compress-Archive -Path .\dist\SASDataViewer `
    -DestinationPath .\dist\SASDataViewer-Windows-x64.zip `
    -CompressionLevel Optimal
```

Expected release layout:

```text
dist\SASDataViewer\SASDataViewer.exe
dist\SASDataViewer\_internal\...
dist\SASDataViewer-Windows-x64.zip
```

Verify the archive on a clean Windows computer:

```powershell
Get-FileHash .\dist\SASDataViewer-Windows-x64.zip -Algorithm SHA256
Expand-Archive .\dist\SASDataViewer-Windows-x64.zip .\dist\zip-test -Force
Start-Process .\dist\zip-test\SASDataViewer\SASDataViewer.exe
& .\dist\zip-test\SASDataViewer\SASDataViewer.exe "C:\clinical test\中文\adae.sas7bdat"
```

Keep the EXE and `_internal` directory together. The build is unsigned, so Windows SmartScreen may show an unknown-publisher warning. Code signing can be added for an internal release.

## Adding a Table Builder

Before adding an independent Builder, Python reference engine, configuration JSON, Jinja2 SAS Code Generator, or Table Shell Gallery card from a clinical table shell, follow:

- [Table Shell Builder, SAS Code Generator, and Gallery implementation playbook](docs/table-shell-builder-codegen-gallery-execution-playbook.md)

The playbook defines module layout, the `MainWindow`/Controller boundary, synchronized DOCX/PNG shell assets, the JSON contract, temporary SQLite results, Jinja2 code generation, Gallery routing, regression tests, and acceptance order. Business calculations must not be placed in `MainWindow`; Gallery navigation must use MainWindow's `show_*_builder()` entry so the Analysis Dock is restored correctly.

For a shell that still needs requirements review, use:

```text
Follow docs/table-shell-builder-codegen-gallery-execution-playbook.md strictly.
Review this shell, list every unresolved business contract, and wait for my approval
before adding its independent Builder, SAS Code Generator, and Gallery card.
```

For an approved shell, use:

```text
This shell and its business contract are approved. Follow the Table Builder playbook,
preserve unrelated modules, and implement the Python reference path, JSON contract,
Jinja2 SAS Generator, Gallery integration, and required regression tests.
```

## Project structure

```text
clinical_data_viewer/
  controllers/
    analysis_controller.py analysis entry points, shared lifecycle, and cross-module coordination
    workspace_controller.py Folder Panel, favorites, scanning, and bulk metadata export coordination
    analysis/          independent Listing, PROC MEANS, Categorical, Rule-based, and AE controllers
  ae_table/            AE SOC/PT configuration, Python engine, drill-down, result store, and JSON
  categorical/         Categorical configuration, engine, drill-down, wide/long results, and JSON
  baseline_characteristics/ mixed Baseline Characteristics items, engine, drill-down, wide/long results, and JSON
  change_from_baseline/ horizontal Change from Baseline configuration, engine, drill-down, and results
  listing/             Listing configuration, expression AST, Python engine, and record-level results
  proc_means/          PROC MEANS Builder configuration, grouped statistics, drill-down, long result, and JSON
  proc_means_vertical/ vertical PROC MEANS table, Population N, results, and JSON
  shift_table/         Shift from Baseline configuration, Python engine, drill-down, wide/long results, and JSON
  rule_based/          Rule-based configuration, engine, drill-down, wide/long results, and JSON
  compare_engine/      streaming groups, weighted Hungarian matching, and variable comparison
  merge_datasets/      Merge configuration, join engine, source tracing, and temporary results
  workspace/           Folder Panel scanning, workspace favorites, and incremental SQLite persistence
  integrations/p21/    P21 side-car host, snapshots, Result View, DM enrichment, and Excel export
  codegen/
    sas/               SAS generators, shared filter renderer, and Jinja2 templates for table modules
    r/                 PROC MEANS R generator and Jinja2 template
  ui/                  main window, dataset tabs, builders, Gallery, Shell Preview, and side panels
  assets/shells/       DOCX/PNG shell resources used by the Gallery
  sas_reader.py        SAS7BDAT/XPT initial reads, encoding fallback, background cache, and SQLite writes
  xpt_reader.py        sequential XPORT V5/V8 reader adapter
  data_store.py        paged SQLite data access shared by the Viewer and analysis modules
  sqlite_access.py     cross-platform SQLite URI and read-only connection handling
  table_model.py       QAbstractTableModel lazy paging, sorting, and display formatting
  where_parser.py      SAS-like WHERE lexer/parser
  filter_engine.py     metadata validation, AST compilation, and parameterized SQL
  filter_ast.py        language-neutral WHERE AST serialization
  sas_value_formatter.py metadata-driven SAS DATE/DATETIME/TIME display
  column_filters.py    header filters and composition with hand-written WHERE conditions
  statistics.py       PROC MEANS statistics, QNTLDEF=5, and Student-t CI
  csv_exporter.py      background CSV export for the current view
  excel_exporter.py    dataset data and metadata Excel export
  workspace_metadata_exporter.py multi-sheet metadata export for an entire workspace
  temp_manager.py     source copies, result directories, session cleanup, and stale cleanup
  settings.py         user preferences and Windows paths
  workers.py          QThreadPool/QRunnable background tasks
assets/               source PNG and multi-size Windows ICO icon
docs/                 designs, implementation playbooks, acceptance notes, shell DOCX files, and screenshots
sidecars/
  p21-issue-explorer/  optional P21 report import, matching, comparison, and standalone PyInstaller app
tests/                engine, JSON, codegen, controller, workspace, UI, and packaging regression tests
SASDataViewer.spec    Windows PyInstaller build configuration
```

## License

MIT
