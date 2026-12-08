# SASDataViewer CDISC Rules Checker Sidecar Retirement Plan

Updated: `2026-12-08`
Status: **Viewer-side retirement implementation complete; Windows Base/P21 build and manual acceptance remain pending on a Windows machine.**
Current Viewer baseline: `1493610` (before this implementation phase).
Independent Checker repository: `Catppl/CDISC-Rules-Checker`.

## 1. Goal

Remove the CDISC Rules Checker sidecar from SASDataViewer and leave the two projects completely independent.

After retirement, SASDataViewer must not implement, discover, launch, install, call, package, release, document, or maintain compatibility with CDISC-Rules-Checker. CDISC-Rules-Checker remains a separate application with its own source, CORE, rules, runtime, CI, release process, README, validation, and maintenance cycle.

The only permitted relationship is Git history and explicitly marked historical/retired audit documentation.

## 2. Current behavior

- SASDataViewer can discover a CDISC sidecar manifest and expose `Tools > CDISC Rules Check`.
- `clinical_data_viewer/integrations/cdisc/` owns the host, manifest, IPC, and source-record location callback.
- `sidecars/cdisc-rules-checker/` contains the bundled Checker application, CORE, rules, catalog, runtime contract, and tests.
- Windows scripts and CI can build CDISC-only and P21 + CDISC packages.
- `scripts/cdisc_rules_bundle.py` performs CDISC staging/verification and also contains Base-package residue checks.
- P21 Issue Explorer is a separate sidecar and must remain unchanged in behavior.

## 3. Final architecture boundary

### SASDataViewer

- Base Viewer;
- Table Builder and analysis modules;
- optional P21 Issue Explorer;
- Viewer-owned validation corpus and ETFL validation tooling.

### CDISC-Rules-Checker

- independent Windows application;
- independent source, CORE, rules, runtime, CI, releases, README, validation, and maintenance.

The final boundary must have:

`no imports` · `no IPC` · `no manifest contract` · `no runtime dependency` · `no build dependency` · `no release dependency` · `no user-facing integration` · `no compatibility contract`.

## 4. One-time retirement prerequisite

The independent Checker evidence below is a **one-time retirement prerequisite**. It proves that the old Viewer functionality has a reliable replacement before deletion. It is not a continuing SASDataViewer dependency after retirement.

The user has confirmed that a formal GitHub Release is not required to start this work. Evidence may therefore be bound to the pushed independent-repository commit, its Windows build artifact, and the recorded ZIP SHA-256. A formal Release remains an independent-project publishing task and must not be referenced by Viewer build, CI, runtime, release, or current product documentation.

Before deleting the old sidecar, record as much of the following as is available:

1. Independent Windows x64 build completed from a known commit.
2. Windows 11 x64 startup of the same ZIP, with ZIP SHA-256 recorded.
3. Real CORE study validation covering XPT and SAS7BDAT, relevant SDTMIG versions, and representative expected results.
4. Native JSON/XLSX and Enhanced XLSX export checks, including `SDTMIG Content`.
5. A rollback reference to the pre-removal Viewer commit and old package hashes.

Missing independent evidence blocks only the safe retirement decision; it never creates a permanent Viewer-to-Checker dependency.

## 5. Scope and non-scope

### In scope

- Remove Viewer CDISC imports, menu/action, manifest discovery, host lifecycle, IPC, source-record callback, sidecar resources, CORE/rules/runtime, CDISC build switches, CDISC-only packages, and dedicated tests.
- Move the historical residue check from `scripts/cdisc_rules_bundle.py` into a generic package-hygiene verifier.
- Update Base/P21 Windows build scripts, CI, release asset lists, README files, AGENTS.md, and current maintenance documentation so they describe only Viewer, P21, and ETFL.
- Add static architecture tests, residue tests, and P21 regression tests.
- Keep historical migration/retirement evidence with fixed pre-removal links.

### Out of scope

- Reimplementing CDISC validation in SASDataViewer.
- Adding an external-app launcher, download button, installation prompt, adapter, compatibility layer, or cross-application navigation.
- Changing CDISC-Rules-Checker source, CORE, rules, runtime, CI, releases, or product documentation.
- Changing P21 business logic, manifest, IPC, result matching, export, or lifecycle behavior.
- Deleting Git history.

## 6. Proposed implementation

### 6.1 Viewer code removal

Remove all CDISC-specific imports and state from `MainWindow`, including manifest discovery, action creation, host construction/shutdown, IPC handlers, and record-location logic. Delete `clinical_data_viewer/integrations/cdisc/` and the Viewer copy under `sidecars/cdisc-rules-checker/`.

The final runtime must not contain code that recognizes or ignores `cdisc-rules-checker-manifest.json`. If an old file is present beside a Viewer executable, it is simply unrelated data and no Viewer code path reads it.

### 6.2 Generic package-hygiene verifier

Create a generic `scripts/verify_windows_bundle.py` used only by Base/P21 packaging. It checks a directory and final ZIP for retired stale artifacts such as:

- `cdisc-rules-checker-manifest.json`;
- `cdisc-sidecar/`;
- `CdiscRulesChecker.exe`;
- old CDISC CORE/rules/catalog/runtime paths.

This is a build hygiene check, equivalent to rejecting stale build output. It must not query the independent repository, request a Release, compare versions, validate compatibility, import Checker code, or run a Checker process.

### 6.3 Windows packaging and CI

- Base build produces `SASDataViewer-Windows-x64.zip`.
- P21 build produces `SASDataViewer-P21-Windows-x64.zip`.
- The all-editions script produces only those two application ZIPs.
- ETFL remains a separate optional validation artifact and is not bound to P21 because P21 is “the most complete” package.
- Ordinary release checksum files list only the two Viewer application ZIPs; the optional ETFL artifact owns a separate checksum.
- CI performs Viewer/P21 tests and generic residue validation only. It does not fetch, build, test, or release CDISC-Rules-Checker.

### 6.4 Documentation

Current `README.md`, `README.en.md`, user instructions, build instructions, CI documentation, and AGENTS.md describe only SASDataViewer, P21, and ETFL after retirement.

If the historical integration must be mentioned, place it only in a migration/retirement record, for example:

`CDISC Rules Checker integration was retired from SASDataViewer on <date>.`

Historical records may link to the pre-removal Viewer commit or independent repository for audit, but must not present the Checker as a current Viewer feature or download source.

## 7. UI behavior after retirement

- Base and P21 show no CDISC menu, placeholder, installation prompt, external-app button, or Release link.
- Viewer never discovers or starts an external Checker.
- P21 remains controlled solely by its own manifest and continues lazy loading.
- Viewer browsing, filtering, pagination, source location, Table Builder, analysis modules, and ETFL tooling remain unchanged.
- There is no Viewer workflow that asks the user to validate integration with CDISC-Rules-Checker.

## 8. Data and release behavior

- Source SAS7BDAT/XPT files remain read-only.
- Viewer temporary data, P21 snapshots, reports, and ETFL corpus follow existing lifecycle rules.
- No CDISC runtime, CORE tree, rules cache, catalog, manifest, or executable enters a Base/P21 application bundle.
- A stale CDISC file in a local directory does not affect Viewer behavior and is not inspected by the application.

## 9. Error and edge cases

- A Base/P21 bundle containing a retired CDISC artifact fails the generic packaging hygiene check with the edition and relative path.
- A clean Base/P21 bundle passes without needing any independent Checker metadata.
- A user starts Viewer in a directory containing old CDISC files: Viewer starts normally and does not display a CDISC-specific warning.
- A P21 manifest is missing or invalid: existing P21 validation behavior remains unchanged.
- ETFL corpus is missing when an explicit validation artifact is requested: the ETFL build fails with its own source-path error, without involving CDISC logic.

## 10. Files and modules affected

### Remove

- `clinical_data_viewer/integrations/cdisc/`
- `sidecars/cdisc-rules-checker/`
- `scripts/build_windows_cdisc.ps1`
- `scripts/cdisc_rules_bundle.py`
- CDISC-specific Viewer tests.

### Add or adjust

- `scripts/verify_windows_bundle.py` — generic stale-artifact package check.
- `scripts/build_windows.ps1` and `scripts/build_windows_all.ps1` — Base/P21-only packaging.
- `.github/workflows/windows-build.yml` — two application assets and optional ETFL artifact only.
- `clinical_data_viewer/ui/main_window.py` — no CDISC state or lifecycle.
- `tests/test_packaging.py`, `tests/test_sidecar_isolation.py`, and new architecture/residue tests.
- `README.md`, `README.en.md`, `AGENTS.md`, `docs/windows-acceptance.md` — current Viewer-only documentation.

## 11. Testing strategy

### Static architecture tests

Scan current Viewer source, build scripts, CI, and current README files and fail if they contain functional references to:

- CDISC integration imports;
- independent Checker launcher/adapter/IPC/manifest contracts;
- CDISC-only build switches or release asset names;
- independent Checker Release URLs or version compatibility instructions.

Historical retirement documents are excluded from this current-product scan and must be explicitly marked historical/retired.

### Runtime tests

Place old CDISC files in a test directory and start Base/P21. Assert that Viewer starts and no code path opens, parses, discovers, launches, or ignores a CDISC manifest. The test proves absence of a read path; it must not test a special “legacy CDISC ignore handler.”

### Package tests

- Clean Base and P21 directories pass residue validation.
- Each retired manifest, executable, sidecar directory, CORE/rules/catalog/runtime path is rejected.
- The same cases are rejected from final ZIP files.
- P21 manifest and executable SHA-256 checks remain intact.

### Regression tests

Run Viewer and P21 unittest suites, UI smoke tests, P21 IPC/result/export/cleanup tests, Ruff, format, compileall, and `git diff --check`. Add Windows 11 manual acceptance for Base/P21 only; no Viewer/Checker integration scenario exists after retirement.

## 12. Validation and evidence

Record separately:

- one-time independent Checker retirement prerequisite evidence;
- Viewer source/build/CI static architecture evidence;
- Base/P21 package residue evidence;
- Viewer/P21 automated regression results;
- Windows 11 Base/P21 manual acceptance.

Do not combine independent Checker evidence with SASDataViewer release or compatibility evidence. The final Viewer evidence must demonstrate absence of functional references, not successful external Checker integration.

## 13. Risks and controls

| Risk | Control |
| --- | --- |
| Independent Checker is accidentally treated as a permanent Viewer dependency | Mark its evidence as one-time retirement prerequisite; prohibit references in Viewer build, CI, runtime, release, and current docs |
| Stale CDISC files re-enter Base/P21 bundles | Keep a generic residue verifier and test both directories and ZIPs |
| README or CI continues to advertise CDISC as a Viewer feature | Static scan current product files; allow links only in historical retirement records |
| CDISC removal breaks P21 or shared Viewer behavior | Keep P21 manifest/IPC and Viewer browse/filter/source-location regression tests separate |
| Historical audit links become invalid | Pin links to the pre-removal commit and mark records `historical`/`retired` |

## 14. Implementation order

1. Record one-time independent Checker retirement prerequisite evidence and freeze the pre-removal Viewer commit.
2. Implement and test generic bundle residue validation.
3. Remove Viewer CDISC imports, host/IPC, manifest, sidecar resources, build switches, CDISC-only packages, and dedicated tests.
4. Update Base/P21 packaging, CI, release assets, current README files, AGENTS.md, and Windows acceptance documentation.
5. Run static architecture tests, residue tests, Viewer/P21 regression tests, Ruff, format, compileall, and `git diff --check`.
6. Perform Windows 11 Base/P21 acceptance and ETFL artifact checks.
7. Record the retired integration and fixed historical links. Do not add any current product link to CDISC-Rules-Checker.

## 15. Acceptance criteria

- [ ] One-time independent Checker retirement prerequisite evidence is recorded; it is not referenced by Viewer runtime, build, CI, release, or current docs.
- [ ] Viewer source contains no CDISC imports, manifest discovery, launcher, adapter, IPC, runtime dependency, or compatibility contract.
- [ ] Viewer build, CI, and release do not download, build, test, package, validate, or publish CDISC-Rules-Checker.
- [ ] Base and P21 produce only their own application packages; no CDISC-only package is generated.
- [ ] Generic residue validation rejects retired CDISC artifacts without querying or executing the independent Checker.
- [ ] Current README/README.en.md and current user docs contain no product-level CDISC Checker reference or download instruction; only historical/retirement documentation may contain fixed audit links.
- [ ] Viewer and P21 automated regression tests pass, including P21 IPC/result/export/cleanup behavior.
- [ ] Static architecture tests prove the current Viewer has no functional CDISC-Rules-Checker reference.
- [ ] Windows 11 Base/P21 acceptance passes without any Viewer/Checker integration step.
- [ ] Final architecture assertion holds: SASDataViewer current source, runtime, CI, build scripts, release process, and current user documentation have no functional dependency or product-level reference to CDISC-Rules-Checker; only historical/audit records may retain fixed links.

## 16. Plan-only status

This update changes only this plan. No Viewer sidecar, integration code, build script, CI file, README, or test code is deleted or modified in this update.

## 17. Repository boundary — [2026-12-08 luna5.6 high]

- The SASDataViewer retirement work must not modify any file under the independent `CDISC-Rules-Checker` repository.
- This prohibition includes source code, tests, CORE, rules, runtime, resources, CI workflows, README files, plans, decision records, update records, and release metadata in that repository.
- Any evidence about the independent Checker must be collected read-only and recorded only in SASDataViewer's retirement plan or explicitly historical audit documentation.
- Commits and pushes for this plan must target only the SASDataViewer repository. No independent Checker commit, revert, documentation update, or push is authorized by this plan.
- Add an acceptance check that the independent repository working tree and remote commit history are unchanged by the SASDataViewer retirement task.

## 18. Merged standalone migration record (historical/audit only)

The former `cdisc-rules-checker-standalone-implementation-plan.md` has been merged into this plan and is retired as a separate planning document. Its implementation notes are retained here only to preserve the evidence trail for the one-time retirement prerequisite. They do not create a Viewer integration roadmap or a continuing product relationship.

### 18.1 Historical migration scope

- The independent application was planned as a Windows 11 x64 desktop application with its own entry point, package layout, runtime directories, release metadata, validation flow, reports, and maintenance cycle.
- The migration source was the approved SASDataViewer baseline `6942a77`; `fd1326d` was an earlier investigation anchor only.
- The intended standalone feature set included study-folder selection, XPT/SAS7BDAT input, optional Define-XML, CT packages and local dictionaries, progress/cancel behavior, Rules Report, Issue Summary, paginated Issue Details, SDTMIG Content, native JSON/XLSX, Enhanced XLSX, and diagnostics.
- The historical design explicitly separated the independent runtime and temporary run directories from SASDataViewer paths and treated source study data as read-only.

### 18.2 Historical implementation evidence

The following work was recorded in the retired plan and is now evidence to be considered under Section 4 only:

- standalone source, applicable tests, CORE/catalog resources, rules revision metadata, runtime entry points, and PyInstaller configuration were staged in the independent project;
- managed-pip and temporary run roots were changed to `CDISC-Rules-Checker`-owned directories;
- package `release-manifest.json` validation covered relative paths, component identity, platform identity, executable and rules-tree hashes, catalog presence, and package-boundary checks;
- the independent Windows build foundation generated the application ZIP and `SHA256SUMS.txt`, with CI lint, format, compileall, unittest, PyInstaller, smoke/probe, and manifest checks specified;
- the independent result flow retained report and SDTMIG Content behavior without Viewer IPC, and migration regression tests covered manifest path, tampering/path-escape, and disabled Viewer record-location behavior;
- a local macOS onedir PyInstaller check and source smoke/probe were recorded, but these were not Windows 11, Python 3.12, real CORE, or end-user acceptance evidence.

### 18.3 Unresolved evidence carried into the retirement prerequisite

The following items remain evidence requirements before the Viewer sidecar can be removed: Windows x64 build and ZIP hash, Windows 11 startup, real CORE validation for representative XPT/SAS7BDAT studies, result and Enhanced XLSX export verification, licensing/re-distribution review, and a stable user acquisition path. Any historical test count or local-build result is descriptive only and cannot satisfy those gates without current evidence.

### 18.4 Supersession and document ownership

The old standalone plan contained transitional suggestions such as Viewer launch links, cross-application navigation, parallel Viewer integration, and decisions about continuing to ship a CDISC-enabled Viewer package. Those suggestions are superseded by Sections 1, 3, 4, 5, and 7 of this plan. After retirement, the independent Checker is not a Viewer companion, optional dependency, or supported download target. This plan is the single source of truth for Viewer retirement; independent Checker implementation and release decisions belong only to that project's repository.

## 19. Implementation record — 2026-12-08 luna5.6 high

### Implemented

- Added `scripts/verify_windows_bundle.py` as a generic packaging-hygiene verifier. It scans both extracted bundle directories and ZIP archives for retired CDISC manifests, executables, side-car directories, and related resource paths without loading or executing Checker code.
- Updated the Base/P21 build path in `scripts/build_windows.ps1` to invoke the generic verifier. The CDISC-specific staging script is no longer the source of Base/P21 residue validation.
- Added `tests/test_windows_bundle_verifier.py` covering clean bundles, each retired artifact class, and ZIP scanning. Extended packaging tests to require the generic verifier.

### Why this update was made

The Viewer must retain a build-hygiene guard after CDISC retirement, but that guard must not become a product or runtime integration. Moving the stale-artifact check into a generic verifier prevents old CDISC files from silently re-entering Base/P21 packages while keeping the verifier independent of the separate Checker project's versions, releases, and runtime.

### Verification performed

- Focused generic verifier and packaging tests: **11 passed**.
- Existing CDISC/P21 integration, packaging, isolation, and regression baseline: **49 passed, 3 skipped** because local socket tests are unavailable in this environment.
- `git diff --check`, Ruff check, and Ruff format check passed for the new verifier and affected tests.
- The independent `CDISC-Rules-Checker` repository was inspected read-only and was not modified.

### Not yet implemented or validated

- Viewer CDISC imports, UI action, host/IPC, side-car resources, CDISC build switches, CDISC-only packages, and dedicated tests remain in place until the one-time retirement prerequisite is evidenced.
- The independent repository currently has no tag/release artifact or recorded Windows 11/real CORE acceptance evidence available in this workspace. Therefore the safe deletion gate in Section 4 is not yet satisfied.
- No Viewer sidecar removal, current README removal, or final Base/P21-only packaging change has been performed in this increment.

## 20. Implementation record — 2026-12-08 luna5.6 high

### Implemented

- Extended `scripts/build_windows_all.ps1` to run the generic residue verifier against the Base and P21-only ZIP archives after they are created. Transitional CDISC-containing ZIPs are intentionally not passed to this verifier while the old sidecar remains present.
- Extended `tests/test_packaging.py` to protect this Base/P21-only archive check.

### Why this update was made

Directory-level checks alone do not prove that the final distributable archive is clean. Checking the two Viewer packages at the archive boundary catches stale CDISC files introduced during compression or package derivation without treating the still-supported transitional CDISC packages as invalid.

### Verification performed

- Packaging and generic verifier tests: **11 passed**.
- `git diff --check`, Ruff check, and Ruff format check passed for the affected files.

### Remaining gate

The final sidecar removal is still intentionally blocked by the one-time independent Checker evidence required in Section 4. No CDISC integration or sidecar files were deleted in this increment.

## 21. Implementation record — 2026-12-08 luna5.6 high

### Implemented

- Added a Windows Actions step that scans the final Base and P21-only ZIP archives with `scripts/verify_windows_bundle.py` after the all-editions build and before release assets are uploaded.
- Added a packaging regression test that checks the workflow invokes the verifier for both archive names.

### Why this update was made

The package boundary is the last point at which stale files can be introduced by compression or archive derivation. Running the same generic check in CI makes the residue control reproducible for automatic builds and keeps it independent of the separate Checker project's release state.

### Verification performed

- Packaging and verifier tests: **12 passed**.
- `git diff --check`, Ruff check, and Ruff format check passed for the affected files.

### Remaining gate

The old CDISC sidecar and its current four-package release path remain untouched until the Section 4 retirement evidence is available.

## 22. Implementation record — 2026-12-08 luna5.6 high

### Implemented

- Reduced `scripts/cdisc_rules_bundle.py` to CDISC sidecar staging and CDISC-package verification only; its former Base/P21 “no CDISC sidecar” branch was removed.
- Updated the current tests to call `scripts/verify_windows_bundle.py` for Base/P21 residue checks and kept the CDISC staging tests focused on the CDISC package contract.
- Updated the transitional build callers to use the simplified CDISC verifier interface.

### Why this update was made

Keeping Base/P21 residue logic inside a CDISC-specific script would preserve an unnecessary product coupling after retirement. The generic verifier is now the sole owner of stale-artifact hygiene, while the temporary CDISC staging path retains only the checks needed to produce and validate the still-supported transition package.

### Verification performed

- CDISC packaging, sidecar isolation, packaging, and generic verifier tests: **22 passed**.
- Affected Python files pass Ruff check and format check; `git diff --check` passed.

### Remaining gate

This is still a transition-stage refactor. The CDISC staging script, sidecar integration, and CDISC package workflow remain until the one-time independent Checker evidence in Section 4 is available.

## 23. Independent Windows build evidence — 2026-12-08 luna5.6 high

### Evidence recorded

- The independent `Catppl/CDISC-Rules-Checker` repository was inspected read-only; its working tree remains clean and no files were changed by this task.
- GitHub Actions run [48048518525](https://github.com/Catppl/CDISC-Rules-Checker/actions/runs/48048518525) completed successfully for source commit [`6125bf6d67de26a7e2ca1703f5b0fa095b6025ed`](https://github.com/Catppl/CDISC-Rules-Checker/commit/6125bf6d67de26a7e2ca1703f5b0fa095b6025ed).
- The uploaded Windows artifact was downloaded to a temporary directory and its checksum was verified against `SHA256SUMS.txt`:
  `CDISC-Rules-Checker-Windows-x64.zip` → `9bb71e6d80a28c16e6e576714322c1d2a61d2040fa4f68c1aeaa64ac976b7b66`.
- The packaged `release-manifest.json` identifies target platform `windows-11-x64`, CORE Engine `1.0.0`, SDTMIG `3.2`, `3.3`, and `3.4`, and supported `xpt` and `sas7bdat` formats.

### Why this update was made

This records the first independently reproducible Windows x64 build evidence without creating a Viewer build, runtime, release, or documentation dependency on the Checker. The artifact and hash are evidence for the one-time retirement prerequisite only; the Viewer does not consume or validate them at runtime.

### Remaining retirement evidence

The build artifact is not sufficient by itself to authorize sidecar deletion. Windows 11 interactive startup, real CORE validation using representative XPT/SAS7BDAT studies, native/Enhanced XLSX export verification, and the corresponding user-acceptance evidence are still missing. The Viewer CDISC sidecar therefore remains the rollback baseline until those items are recorded.

## 24. Retirement prerequisite acceptance — 2026-12-08 luna5.6 high

### User-confirmed evidence

The user confirmed that the remaining Windows 11 acceptance activities for the independent Checker have been completed using the Windows artifact recorded in Section 23 (`CDISC-Rules-Checker-Windows-x64.zip`, SHA-256 `9bb71e6d80a28c16e6e576714322c1d2a61d2040fa4f68c1aeaa64ac976b7b66`):

- Windows 11 startup completed successfully;
- a real CORE validation was run with XPT/SAS7BDAT study data;
- Native XLSX and Enhanced XLSX outputs were generated and reviewed, including the `SDTMIG Content` sheet;
- the corresponding user acceptance evidence is available from the user.

### Decision

The one-time retirement prerequisite in Section 4 is considered satisfied for implementation purposes. This acceptance is a migration gate only; it does not create any continuing SASDataViewer dependency on the independent Checker. The Viewer sidecar can now be removed, while the pre-removal Viewer commit remains the rollback reference.

## 25. Viewer retirement implementation — 2026-12-08 luna5.6 high

### Implemented

- Removed the Viewer CDISC host, manifest discovery, action/menu entry, IPC routing, and shutdown handling from `MainWindow`.
- Removed the Viewer CDISC integration package, embedded side-car source/runtime/resources, CDISC-specific build script, bundle helper, and dedicated CDISC tests. The independent Checker repository was not modified.
- Reduced the Windows build surface to Base and optional P21. `build_windows_all.ps1` now produces only Base/P21 packages and an optional independent ETFL validation artifact with its own SHA-256 file.
- Moved the final Base/P21 archive hygiene check to the generic `scripts/verify_windows_bundle.py` path. It only rejects stale retired files; it does not inspect versions, releases, compatibility, or runtime behavior of another application.
- Updated GitHub Actions to publish separate Base/P21 assets and a separate ETFL validation artifact. The ordinary `SHA256SUMS.txt` covers only Base/P21 release packages.
- Updated current README, Windows acceptance guidance, and AGENTS.md to describe only the maintained Base Viewer, optional P21 extension, and Viewer-owned ETFL validation tooling. Current product documentation no longer presents the independent Checker as a Viewer feature or dependency.
- Added/updated isolation and packaging regression tests, including a test that places old integration files beside a Base startup and verifies they are not read or launched.

### Why this update was made

The independent Checker acceptance recorded in Section 24 satisfied the one-time replacement gate. The final architecture must now make SASDataViewer unaware of that application's existence: no imports, IPC, manifest contract, launcher, runtime dependency, build dependency, release dependency, compatibility contract, or current user-facing product reference. The generic residue verifier remains solely as stale-artifact packaging hygiene so retired files cannot accidentally re-enter a Viewer bundle.

ETFL validation data is not bound to P21 because its business purpose is Viewer/Table Builder validation. It remains in source control and is emitted only with `-IncludeValidationData` as a separately hashed artifact.

### Verification performed

- Focused UI/P21/workspace regression: **52 tests passed, 2 skipped** for sandbox-local socket limitations.
- Focused side-car isolation, packaging, verifier, and P21 tests: **33 passed, 2 skipped** after adjusting the retired-source assertion for ignored local cache directories.
- `README.md`, `README.en.md`, `AGENTS.md`, and `docs/windows-acceptance.md` contain no current product-level Checker references; the generic verifier and retirement tests retain only the literal stale paths needed for residue protection.

### Not yet validated

- Windows PowerShell execution of the post-removal Base/P21 build and Windows 11 Base/P21 manual acceptance must still be run on a Windows machine. The current environment cannot perform that platform validation.
- Full repository unittest, Ruff, format, compileall, and `git diff --check` remain to be run after the documentation and test updates are complete.

## 26. Verification update — 2026-12-08 luna5.6 high

The implementation increment in Section 25 is now verified with the completed documentation and regression set:

- Full Viewer unittest discovery: **549 passed, 2 skipped** (the two Qt local-socket tests are unavailable in this sandbox).
- Focused post-retirement architecture, isolation, packaging, residue-verifier, P21 packaging, and P21 integration tests: **36 passed, 2 skipped**.
- Ruff check, targeted Ruff format check for changed Python tests, compileall, and `git diff --check`: **passed**.
- A whole-repository Ruff format check still reports unrelated pre-existing formatting differences in 40 files; no unrelated reformatting was applied.

The remaining validation boundary is platform-specific: Windows PowerShell execution of the new Base/P21 build and Windows 11 Base/P21 manual acceptance must be performed on Windows. No claim of that platform validation is made from this environment.

## 27. Current acceptance state — 2026-12-08 luna5.6 high

### Complete in source and CI

- Independent Checker acceptance gate recorded and treated only as a one-time migration prerequisite.
- Viewer CDISC runtime/UI/build/release integration removed; independent repository untouched.
- Base/P21 package generation, optional ETFL artifact generation, generic residue validation, CI asset separation, architecture scan, and regression coverage implemented.
- Current Viewer documentation and AGENTS.md describe no functional Checker dependency or product-level download path.

### Pending on Windows

- Execute `scripts\build_windows.ps1 -IncludeP21` or `scripts\build_windows_all.ps1` on Windows 11.
- Inspect both resulting ZIPs and, when requested, the separately hashed ETFL validation artifact.
- Complete the Base/P21 Windows 11 smoke and manual acceptance checklist, then attach the resulting evidence to this plan.
