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
- one current XPT or SAS7BDAT dataset;
- single-dataset partial validation.

The package does not import `clinical_data_viewer` and does not modify or reuse
the P21 side-car.

Implemented development capabilities include isolated single-dataset staging,
source SHA-256, run manifests, CORE JSON/XLSX preservation, normalized SQLite
results, cancellation, Rules/Issue Summary/paged Issue Details views, filters,
native report export and a minimized diagnostics ZIP.

The Viewer host integration is also implemented for development testing. The
Viewer discovers and verifies the independent manifest at startup but does not
start this process until the user selects **Tools > CDISC Rules Check**. Source
record navigation uses token-authenticated local IPC and rechecks the source
file SHA-256 before locating a row. The Viewer never sends its SQLite cache as
validation input.

The checked-in manifest template intentionally keeps
`validation_available=false`. P6 must build the Windows 11 bundle, replace the
executable and rules hashes, and pass combination testing before the action is
available in a release installation.

The P6 bundle tool is `scripts/cdisc_rules_bundle.py`. It stages an independently
frozen side-car together with an approved CORE v1.0.0 source tree, a portable
Python 3.12 runtime whose root contains `python.exe`, and a rules/cache path
inside that CORE tree. It writes hashes from the packaged executable and rules
files; Viewer rechecks both before exposing the action. The tool deliberately
does not manufacture or download the approved CORE runtime.

On Windows 11, `scripts/build_windows.ps1 -IncludeCdisc` runs side-car tests,
freezes it, stages the supplied Engine bundle, verifies the manifest, and runs
the packaged CORE probe before creating a ZIP. The actual Windows bundle and
clean-machine acceptance remain pending.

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
  --source /path/to/dm.xpt \
  --domain DM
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
