# SAS PRXMATCH V1 validation artifacts

`sas-prxmatch-v1-validation.sas` is a standalone Base SAS program. Copy it
to a SAS environment, set `output_dir` near the top (or leave it at `WORK` for
a disposable run), and execute it without project macros or clinical data.
The source file is ASCII-only so it can be submitted from a UTF-8 editor to a
LATIN1 SAS session; multibyte probe values are constructed from UTF-8 hex
literals and the session encoding is recorded in the output.

It writes:

* `sas_prxmatch_results.csv` — structured valid and unsupported-case results;
* `sas_prxmatch_environment.csv` — SAS version, maintenance level, session
  encoding, host, and output directory;
* `sas_prxmatch_fixture.sas7bdat` and `sas_prxmatch_fixture.xpt` — the same
  synthetic fixed-width source rows in both formats.

The results CSV is the authoritative input for the independent comparison
tool. The `_new` files uploaded from the corrected SAS run are the current
Phase 0 evidence; the original names remain as historical evidence from the
earlier shifted unsupported-case run.

For the current LATIN1 evidence, a Phase 0 Python `re` candidate probe can
read the uploaded SAS7BDAT fixture and compare the 450 executable-pattern
rows with SAS. It is not the production Viewer regex engine:

```text
python scripts/probe_prx_candidate.py \
  --sas docs/validation/sas_prxmatch_results.csv \
  --fixture docs/validation/sas_prxmatch_fixture.sas7bdat \
  --output /tmp/prx_candidate_results.csv
python scripts/compare_sas_prxmatch_validation.py \
  --sas docs/validation/sas_prxmatch_results.csv \
  --viewer /tmp/prx_candidate_results.csv \
  --failures /tmp/prx_candidate_differences.csv
```

The original comparison intentionally reports 120 missing rows for four
unsupported pattern cases. The corrected run has stable unsupported metadata.
To compare the complete 570-row matrix through the production Viewer engine,
use:

```text
python scripts/probe_prx_candidate.py \
  --engine viewer \
  --include-unsupported \
  --sas docs/validation/sas_prxmatch_results_new.csv \
  --fixture docs/validation/sas_prxmatch_fixture_new.sas7bdat \
  --output /tmp/prx_viewer_results_new.csv
python scripts/compare_sas_prxmatch_validation.py \
  --sas docs/validation/sas_prxmatch_results_new.csv \
  --viewer /tmp/prx_viewer_results_new.csv \
  --failures /tmp/prxmatch-differences-new.csv
```

The complete corrected matrix compares with zero differences under the local
V1 profile. This confirms the uploaded SAS 9.4 M8 LATIN1 evidence for the
synthetic fixture; it does not generalize the result to UTF-8 or another SAS
maintenance level.

### Re-run for an additional SAS session encoding

To extend the evidence without replacing the frozen LATIN1 artifacts, run the
same program in the target SAS session with a new, empty output directory. The
session encoding is selected by the SAS installation/session configuration;
the program records it but does not change it. For example, use a directory
named `sas-prxmatch-v1-utf8` for a UTF-8 session and change only the macro
assignment near the top of the program:

```sas
%let output_dir = C:\temp\sas-prxmatch-v1-utf8;
```

Return these four files from that directory:

* `sas_prxmatch_environment.csv`;
* `sas_prxmatch_results.csv`;
* `sas_prxmatch_fixture.sas7bdat`;
* `sas_prxmatch_fixture.xpt`.

The environment CSV must show the actual SAS version, maintenance level, and
session encoding. Do not rename a LATIN1 result as UTF-8 and do not mix fixture
and result files from different runs. The existing `--engine viewer` probe and
`compare_sas_prxmatch_validation.py` commands above can then be run against
the returned SAS7BDAT fixture and results CSV; the comparison is recorded as a
separate encoding-specific result rather than merged into the LATIN1 matrix.

The validator source now uses explicit DATA step assignments for unsupported
patterns and the SAS `DSD` input option for valid pattern readers. This
preserves empty modifier fields and prevents embedded semicolons from shifting
unsupported-case metadata into later CSV columns.

To run the same comparison through the production Viewer V1 engine rather
than the validation-only Python `re` candidate, add `--engine viewer`:

```text
python scripts/probe_prx_candidate.py \
  --engine viewer \
  --sas docs/validation/sas_prxmatch_results.csv \
  --fixture docs/validation/sas_prxmatch_fixture.sas7bdat \
  --output /tmp/prx_viewer_results.csv
```

This still uses the uploaded SAS CSV and LATIN1 fixture; it is a local
production-engine comparison, not a new SAS execution.

```text
python scripts/compare_sas_prxmatch_validation.py \
  --sas /path/to/sas_prxmatch_results.csv \
  --viewer /path/to/viewer_prxmatch_results.csv \
  --failures /path/to/prxmatch-differences.csv
```

The stable comparison key is `(case_id, source_row_id, profile_version)`.
The comparator checks pattern metadata, declared length, source hex/byte and
character lengths, PRXMATCH position, Boolean results, status, and error class.
It does not treat a locally generated Viewer result as SAS evidence; real SAS
output must come from the standalone program.

The committed fixture files under `fixtures/` are generated from the same
synthetic shape for local reader tests.  Their provenance is recorded in
`fixtures/MANIFEST.txt`; they are not real clinical data.

The unsupported-pattern section uses explicit DATA step assignments because
the `multiple_statement` probe intentionally contains semicolons as data.
This avoids delimiter parsing that could shift the error metadata into later
CSV columns when the program is rerun in SAS.

## AE SOC/PT SAS differential validation

`scripts/prepare_ae_sas_differential.py` prepares a fully synthetic AE
validation directory. It uses the Python AE Engine to write independent
expected CSVs, writes ADAE/ADSL XPT inputs, and renders the current Jinja2 SAS
program for both Same-universe N and Population N. The fixture includes
duplicate records, subjects contributing to multiple PTs, independent filters,
missing/Uncoded SOC and PT values, tied hierarchy frequencies, and a
zero-denominator treatment level.

```text
python scripts/prepare_ae_sas_differential.py --output-dir /path/to/ae-diff
```

Run the generated `same_universe.sas` and `population.sas` in Base SAS. The
programs export both the public result and column metadata. Compare each run
with the independent Python reference using:

```text
python scripts/compare_ae_sas_differential.py \
  --expected /path/to/ae-diff/same_universe_expected.csv \
  --sas /path/to/ae-diff/same_universe_sas.csv \
  --expected-columns /path/to/ae-diff/same_universe_expected_columns.csv \
  --sas-columns /path/to/ae-diff/same_universe_sas_columns.csv \
  --failures /path/to/ae-diff/same_universe-failures.csv
```

The helper prepares and compares artifacts but does not execute SAS. Until
the generated programs are run in Base SAS, the acceptance status remains
`Automated generator regression: passed` and `Real SAS differential
validation: pending`.

## SAS WHERE character-function differential validation

`sas-where-functions-v1-validation.sas` is a standalone synthetic Base SAS
program for the planned `STRIP`, `COMPRESS`, `SCAN`, `SUBSTR`, and `COUNTW`
profile. It records SAS version, maintenance level, and session encoding, and
writes a SAS7BDAT fixture, an XPT fixture, a structured results CSV, and an
environment CSV. Set `output_dir` near the top of the program when a durable
output directory is preferred; the default is the current SAS `WORK`
directory.

After running it in the target SAS session, produce an independently generated
Viewer CSV with the same `(case_id, source_row_id)` keys and compare the two
exports with:

```text
python scripts/probe_sas_where_functions.py \
  --sas /path/to/sas_where_function_results.csv \
  --fixture /path/to/sas_where_function_fixture.sas7bdat \
  --output /path/to/viewer_where_function_results.csv
python scripts/compare_sas_where_functions.py \
  --sas /path/to/sas_where_function_results.csv \
  --viewer /path/to/viewer_where_function_results.csv
```

The probe also accepts the generated `.xpt` fixture. It reads the SAS case
matrix and source rows, but calculates Viewer values through the production
FilterEngine and SQLite function registry; SAS result values are not used as
the Viewer expected-value oracle.

The XPORT V5 fixture uses `ROW_ID` instead of `SOURCE_ROW_ID` because the
format limits variable names to eight characters. The probe maps that
XPORT-only alias back to the stable `source_row_id` comparison key; the
SAS7BDAT fixture and results CSV continue to use `source_row_id`.
The results CSV also includes `result_character_hex` so leading/trailing
blanks in character-function results remain observable despite CSV exporters
trimming displayed character fields.

The comparator does not calculate expected values and does not treat either
implementation as an oracle. Without a real SAS execution, this acceptance
layer remains `pending external SAS validation`.
