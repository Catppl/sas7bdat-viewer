# CDISC Rules Checker side-car

This is the independent CDISC Rules Checker process for SASDataViewer.

Current phase: **P1 skeleton with a development fake engine**.

The fake engine exists only to validate the standalone Windows 11 UI, worker
lifecycle, cancellation, in-memory run history, diagnostics, manifest and
packaging boundaries. It does not execute CDISC rules and must never be
presented as a conformance result.

The first real-engine target remains:

- Windows 11 x64 only;
- Verisian CORE SQL Engine v1.0.0;
- SDTMIG 3.2, 3.3 and 3.4;
- one current XPT or SAS7BDAT dataset;
- single-dataset partial validation.

The package does not import `clinical_data_viewer` and does not modify or reuse
the P21 side-car.

## Run the P1 skeleton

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

## Test

```bash
PYTHONPATH=sidecars/cdisc-rules-checker/src \
QT_QPA_PLATFORM=offscreen \
  .venv/bin/python -m unittest discover \
  -s sidecars/cdisc-rules-checker/tests -v
```
