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
tool:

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

The comparison intentionally reports 120 missing rows for four unsupported
pattern cases. Their SAS CSV metadata is shifted into the wrong columns, so
this candidate probe does not manufacture a passing result for those cases.
The real Viewer engine and UTF-8 SAS session still require separate validation.

The validator source now uses the SAS `DSD` input option for both pattern
tables, preserving empty modifier fields and preventing unsupported-case
metadata from shifting columns. Regenerate the uploaded SAS CSV with the
updated program before treating unsupported-case rows as comparable evidence.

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
