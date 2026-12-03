# CDISC Rules Checker side-car

This is the independent CDISC Rules Checker process for SASDataViewer.

Current phase: **P0-P5 development implementation plus P6 packaging tooling**.

The default command still uses a clearly labelled fake engine. A developer can
explicitly select a Verisian CORE checkout and isolated Python 3.12 runtime to
exercise the real SQL Engine. The release manifest continues to report
`validation_available=false` until the Engine bundle and rules/cache hash have
been built and verified on Windows 11.

The first real-engine target remains:

- Windows 11 x64 only;
- Verisian CORE SQL Engine v1.0.0;
- SDTMIG 3.2, 3.3 and 3.4;
- one SDTM dataset folder containing XPT and/or SAS7BDAT files;
- full-study validation through CORE's directory input;
- optional Define-XML (rules requiring it may be skipped or not applicable).

The package does not import `clinical_data_viewer` and does not modify or reuse
the P21 side-car.

Implemented development capabilities include direct read-only SDTM folder
validation, source-folder and optional Define-XML SHA-256, run manifests, CORE
JSON/XLSX preservation, normalized SQLite results, cancellation, Rules/Issue
Summary/paged Issue Details views, filters, native report export, source
verification and Viewer record-location requests. Result tables give the
`Message` column extra initial width because rule messages are commonly the
longest review text; the column remains user-resizable and is not silently
elided, so the full value can be read with horizontal scrolling. During a real CORE run, the
side-car streams CORE progress so the UI can show the current loading domain,
rule-validation percentage and an estimated completion time when enough timing
data is available.

The result explorer also provides a separate `Save Enhanced XLSX...` action.
It copies the native CORE workbook, adds an `SDTMIG Content` worksheet from the
version/revision/hash-checked local catalog, and adds internal CORE ID links
from the Rules Report, Issue Summary, and Issue Details sheets. The native
workbook remains unchanged; if enhancement fails, the native export remains
available.

Run metadata is collapsed by default so the result tables keep the main
vertical space. The SDTMIG table and selected-entry details use a vertical
splitter that users can resize; a concise no-match status remains visible
without hiding the existing result controls.

The Viewer discovers and verifies the independent manifest at startup but does
not start this process until the user selects **Tools > CDISC Rules Check**.
The CDISC window then selects the SDTM folder directly. Issue Details carry the
resolved dataset file and source-folder digest, and the Viewer verifies that
the study is unchanged before opening or locating the requested source row.

The checked-in manifest template intentionally keeps
`validation_available=false`. P6 must build the Windows 11 bundle, replace the
executable and rules hashes, and pass combination testing before the action is
available in a release installation.

The `SDTMIG Content` result tab reads the permanent catalog at
`resources/core-rule-catalog.json`. The catalog is committed with the CDISC
side-car and is bundled into
`_internal/resources/core-rule-catalog.json`; the staged Viewer manifest passes
that exact bundle-relative path with `--rule-catalog`. The catalog is generated
from the approved rules cache with `scripts/build_core_rule_catalog.py` and must
be regenerated and committed together with any CORE/rules revision update. A
packaged build fails if the catalog is missing. During development, an explicit
`--rule-catalog path\to\core-rule-catalog.json` may still be supplied, and a
missing or mismatched catalog remains non-fatal to validation results.

The P6 bundle tool is `scripts/cdisc_rules_bundle.py`. It supports two explicit
runtime modes. `bundled` stages a portable Python 3.12 runtime whose root
contains `python.exe`. `managed-pip` is the default Windows wrapper mode: it
stages the approved CORE v1.0.0 tree and rules but installs fixed dependencies
into a private Local AppData venv on first use. It writes hashes from the
packaged executable, requirements and rules files; Viewer rechecks executable
and rules integrity before exposing the action.

On Windows 11, `scripts/build_windows_cdisc.ps1` builds the smaller managed-pip
edition. First use runs pip with trusted hosts `pypi.org` and
`files.pythonhosted.org`, then accepts the runtime only when `core.py version`
returns `1.0.0`. The runtime marker is bound to the exact requirements SHA-256,
so the same dependencies are reused while a changed requirements file requires
a new installation. The actual Windows bundle and clean-machine acceptance
remain pending.

## Run with the fake engine

```bash
PYTHONPATH=sidecars/cdisc-rules-checker/src \
QT_QPA_PLATFORM=offscreen \
  .venv/bin/python -m cdisc_rules_checker
```

## Probe

```bash
PYTHONPATH=sidecars/cdisc-rules-checker/src \
  .venv/bin/python sidecars/cdisc-rules-checker/run_cdisc.py --probe-json
```

The probe deliberately reports `validation_available=false` while the real
CORE adapter is not bundled and verified on Windows 11.

## Run with a developer CORE checkout

```bash
PYTHONPATH=sidecars/cdisc-rules-checker/src \
QT_QPA_PLATFORM=offscreen \
  .venv/bin/python -m cdisc_rules_checker \
  --core-root /path/to/verisian-core \
  --core-python /path/to/python3.12 \
  --rules-revision approved-revision \
  --rules-sha256 <64-hex-build-time-digest> \
  --source /path/to/sdtm-folder
```

This mode is for development evidence only. The final target remains Windows
11 x64 and must not claim release availability until P6/P7 pass.

## Test

```bash
PYTHONPATH=sidecars/cdisc-rules-checker/src \
QT_QPA_PLATFORM=offscreen \
  .venv/bin/python -m unittest discover \
  -s sidecars/cdisc-rules-checker/tests -v
```

## Build the local CORE-to-SDTMIG catalog

```bash
PYTHONPATH=sidecars/cdisc-rules-checker/src \
  .venv/bin/python sidecars/cdisc-rules-checker/scripts/build_core_rule_catalog.py \
  --core-python /path/to/python3.12 \
  --core-script /path/to/verisian-core/core.py \
  --cache-path /path/to/verisian-core/resources/cache \
  --rules-revision approved-revision \
  --rules-sha256 <64-hex-build-time-digest> \
  --output /path/to/resources/core-rule-catalog.json
```
