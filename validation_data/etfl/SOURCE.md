# ETFL validation corpus

This validation corpus is copied from the `siera` repository:

- Source: https://github.com/clymbclinical/siera/tree/main/tests/testthat/testdata/etfl
- Upstream repository: https://github.com/clymbclinical/siera
- Pinned upstream commit: `9208a9b6a00876f13d2b17f01aa318290c066674`
- Imported on: 2026-12-03
- License: MIT; see [LICENSE.siera](LICENSE.siera)

The directory structure is preserved from upstream:

- `adam/`: ADaM XPT input datasets grouped by ETFL example;
- `metadata/`: ARS metadata JSON files;
- `reference/`: reference ARD JSON files.

These files are synthetic/open test data used for software validation. They are
not supplied as clinical study data and must not be used as a substitute for
project-specific clinical-data validation.
