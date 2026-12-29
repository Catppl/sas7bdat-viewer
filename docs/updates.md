# Project Updates

本文档记录已经发生的项目更新。计划、假设和未实施内容必须明确标记，不能写成已完成。

## [2026-12-12 luna5.6 high] AE Drill-down condition unification planning

### Updated

* 新增 `docs/plans/ae-drilldown-condition-ast-plan.md`，定义 AE Drill-down 统一 Condition AST、SQLite/Display/SAS 三类 renderer、Worst Grade 派生条件、测试策略和验收条件。
* 新增 `docs/decisions.md`，记录条件统一化的架构决定及其原因。
* 新增本文件 `docs/updates.md`，作为实际更新记录入口。
* 更新 `AGENTS.md`，要求每次更新前读取 `docs/decisions.md` 和 `docs/updates.md`，并在每次更新后同步记录决定原因和实际变更。

### Status

* 本次仅完成文档和计划更新。
* 未修改 AE Table 生产代码、测试代码、SAS Generator 或 Configuration JSON。
* 未执行程序功能测试；仅应在实现阶段按施工计划执行针对性和回归测试。

## [2026-12-12 luna5.6 high] Git push network access rule

### Updated

* 更新 `AGENTS.md` 的 Git 交付规则：用户明确要求 push 时，使用可访问 GitHub
  的外网访问方式；默认沙箱无法访问时申请网络权限后重试同一推送。
* 在 `docs/decisions.md` 中记录该规则及其原因：此前默认沙箱 DNS 无法解析
  `github.com`，而外网访问方式能够完成同一提交的推送。

### Status

* 本次只更新项目文档和开发规则。
* 未修改程序代码、构建脚本或 Git remote 配置。

## [2026-12-12 luna5.6 high] AE Drill-down plan guardrails amendment

### Updated

* 在 `docs/plans/ae-drilldown-condition-ast-plan.md` 末尾追加当前实施边界，明确
  `SourceFilter` 复用现有 `CompiledFilter`、Controller 每次只构造一个条件对象、
  Uncoded 语义、Worst Grade hierarchy eligibility 和无患者 ID AST 约束。
* 明确 Phase 1 只实现 SQLite/Display renderer；SAS Generator、全局 FilterEngine、
  persisted Configuration JSON 和统计业务定义均不改。
* 补充分层测试、独立 expected rows/subjects、Controller one-build 验证和 Qt/Windows
  验收边界。
* 在 `docs/decisions.md` 记录上述边界及其原因。

### Status

* 本次仅更新计划和决定记录。
* 未修改 AE Drill-down、Worst Grade、Controller、FilterEngine、SAS Generator 或测试代码。
* 未执行实现测试；待用户确认后再开始代码施工。

## [2026-12-12 luna5.6 high] AE Drill-down AST implementation contract finalized

### Updated

* 将 `docs/plans/ae-drilldown-condition-ast-plan.md` 的最终 contract 合并回主章节，
  删除旧正文与 amendment 之间的重复和冲突描述。
* 明确 `AeDrilldownCondition` 由 `row_predicate` 和可选
  `derived_subject_scope` 组成；引入 `VariableRef(name, kind)` 作为 renderer
  所需的变量语义载体。
* 明确 SQLite 只渲染 `row_predicate` 并返回 `(sql, parameters)`；Display 使用
  完整 condition；Worst Grade resolver 直接消费同一 condition 的 scope。
* 明确 `SourceFilter(original_text, compiled_filter)`、无患者 ID AST、Worst Grade
  hierarchy eligibility、Phase 1 不接入 SAS Generator 和不变更 JSON v1。
* 同步修正 `docs/decisions.md` 中现有 AE Drill-down decision，避免新增重复 decision
  section。

### Status

* 本次仅完成计划和决定文档整理。
* 未修改生产 Python、测试代码、FilterEngine、SAS Generator 或 persisted JSON。
* 未执行功能测试；实现尚未开始。

## [2026-12-12 luna5.6 high] AE Drill-down Condition AST implementation

### Updated

* 新增 `clinical_data_viewer/ae_table/conditions.py`，实现 immutable
  `AeDrilldownCondition`、`VariableRef`、row-predicate nodes、SQLite renderer、
  Display renderer 和 Worst Grade derived-scope specification。
* 更新 AE Drill-down compatibility wrappers，使 `build_cell_filter()` 和
  `build_cell_where_text()` 委托同一个 condition builder。
* 更新 `AeTableController`，每次 drill-down 只构造一个 condition，并将其分别
  传给 SQLite、只读 WHERE 展示和 Worst Grade resolver。
* 更新 Worst Grade resolver，使其直接消费 `condition.derived_subject_scope`，不再
  从原始 cell 独立重建 scope；patient-level subject IDs 仍只保留为 runtime artifact。
* 新增 condition、renderer、resolver 和 controller integration tests；修正架构边界
  测试，使 `AGENTS.md` 中的退役历史说明不被误判为产品运行时依赖。
* 更新 AE Table 中英文 README，说明 Query Tab 的执行条件和只读 WHERE 来自同一
  drill-down condition source。
* 同步更新本施工计划与 `docs/decisions.md`，记录实际实现、原因和未完成验收。

### Status

* Focused condition/resolver/controller/architecture tests passed (26 tests)。
* Qt offscreen full Viewer regression passed: 560 tests, 2 skipped。
* `.venv/bin/ruff check clinical_data_viewer tests run.py` passed。
* Changed-file Ruff format check、compileall 和 `git diff --check` passed。
* Repository-wide Ruff format check仍发现与本任务无关的既有格式漂移；未修改这些无关文件。
* 未执行 Windows 11 实机验收、真实 SAS 执行或用户实机验证。
* SAS Generator、FilterEngine、persisted Configuration JSON v1 和 AE 统计业务规则未改动。

## [2026-12-12 luna5.6 high] PROC MEANS Drill-down condition consistency review and plan

### Updated

* 只读审查普通 PROC MEANS 与 PROC MEANS Table Builder (Vertical) 的 Drill-down
  builder、Controller、Engine、DataStore display overlay、result context、配置
  contract 与相关测试。
* 新增 `docs/plans/proc-means-drilldown-condition-consistency-plan.md`，记录：
  * ordinary SQL builder 与 WHERE display builder 的 parallel implementation；
  * Vertical 复用该实现并重复解析 `_drilldown_context()` 的 drift 风险；
  * ordinary display encoding mismatch 的 controlled synthetic probe 证据；
  * Vertical 未接收 display encoding 的独立 execution-semantics gap；
  * Phase A semantic de-duplication 与 Phase B encoding consistency 的边界；
  * runtime snapshot、condition model、SAS/R non-scope、测试、验证和验收条件。
* 决定优先复用 AE 的 immutable predicate primitive shape，但保留 PROC MEANS
  module-specific builder，不提前抽取 global universal analysis AST。

### Status

* 本次只更新计划与 decision/update 文档。
* `production implementation: NOT STARTED`。
* `new implementation tests: NOT RUN`。
* 未修改生产 Python、测试代码、FilterEngine、persisted PROC MEANS JSON、SAS/R
  generator 或 Vertical 统计业务规则。
* 仅执行了只读代码审查和 synthetic encoding probe；不能据此宣称问题已修复或
  Windows acceptance 已完成。

## [2026-12-12 luna5.6 high] PROC MEANS execution snapshot contract finalized

### Updated

* 继续完善 `docs/plans/proc-means-drilldown-condition-consistency-plan.md`，将
  encoding snapshot 从“variable→encoding mapping”收紧为 result-owned、runtime-only
  effective-value overlay；明确 overlay 只保存必要的 `_source_row`、variable 和
  effective decoded value，并随结果清理。
* 明确 SQLite renderer → raw `CompiledFilter` → execution snapshot adapter →
  effective `CompiledFilter` 的责任顺序；`SourceFilter` 仍复用现有 compiled
  filter，不重新解析原始 WHERE 文本。
* 明确 Display renderer 不冻结 execution state，也不把 encoding provenance 拼进
  Query Tab executable WHERE；当前 Query Tab 会重新通过 FilterEngine 编译 WHERE，
  因此 provenance 必须走独立 UI metadata。
* 重新核对 source reload lifecycle：ordinary/Vertical result 会 retain 当次
  DatasetHandle 临时目录，reload 后旧 result 继续引用旧 source snapshot，直到
  result 关闭；计划新增对应 regression acceptance。
* 明确 PROC MEANS 不直接依赖 `ae_table.conditions`，不移动 AE primitives，也不
  建立 global shared AST；Phase A/B 边界保持不变。

## [2026-12-12 luna5.6 high] Rule-Based Table Drill-down consistency review and plan

### Updated

* 只读审查 Rule-Based Engine、Drill-down builders、Controller、
  `CategoricalQueryBuilder`、DataStore display overlay、SAS reader、DatasetTab
  reload lifecycle、Rule-Based result context、相关测试和 SAS codegen fixtures。
* 新增 `docs/plans/rule-based-drilldown-condition-consistency-plan.md`，记录：
  * Engine 与 Drill-down 的 Dataset Filter、Row Filter、Treatment、三类
    denominator、Total 和 subject materialization 的重复组装；
  * `CategoricalQueryBuilder` 额外负责的 subject nonmissing/distinct 与记录
    materialization 边界；
  * Dataset Filter、Row Filter、Treatment 及 Population 路径的
    display-encoding effective-value gap；
  * Rule-Based-specific semantic condition、source/population execution snapshot、
    lifecycle、性能、测试和 Phase A/B 施工顺序；
  * SAS/R、persisted configuration JSON v1、统计业务规则和 global FilterEngine
    的明确 non-scope。
* 在 `docs/decisions.md` 增加 Rule-Based 架构决定，记录为什么采用模块内小型
  condition model 和两阶段执行一致性修复，而不抽取 global universal AST。

### Review evidence

* 合成只读 probe 确认：Viewer 的 `DataStore` 可以用有效日文值筛到 raw cache
  中的记录，而当前 Rule-Based Dataset Filter 和 Row Filter 仍返回零结果。
* Treatment override probe 确认当前 Rule-Based cell map 保存 raw treatment value，
  没有使用 Viewer effective treatment value。

### Status

* `production implementation: NOT STARTED`。
* `new implementation tests: NOT RUN`。
* 本次未修改 production Python、测试代码、FilterEngine、DataStore、Rule-Based
  configuration JSON、SAS/R generator 或统计业务规则。
* 未执行 Windows 11 实机验收、真实临床数据验证或性能验收；本次仅完成代码审查、
  文档计划和只读 synthetic probes。

## [2026-12-12 luna5.6 high] Rule-Based scope/projection contract refinement

### Updated

* 精修 `docs/plans/rule-based-drilldown-condition-consistency-plan.md`：将共享
  语义对象统一命名为 `RuleBasedScope`，并移除 `output_mode`。
* 明确 `RuleBasedScope` 只描述 Rule-Based business row universe；Records、Subjects
  和 Denominator Subjects 属于下游 projection/materialization，不进入 scope。
* 明确 Rule-Based Engine 负责 distinct-subject aggregation、treatment grouping、
  Total 和 percentage；`CategoricalQueryBuilder` 只负责已选行的物化。
* 校正 parity test wording，区分 Engine 的 pre-aggregation row predicate 与
  后续 aggregation output。
* 同步更新 `docs/decisions.md`，保留既有 encoding probe、snapshot 和 Phase A/B
  结论，不扩大实现范围。

### Status

* `production implementation: NOT STARTED`。
* `new implementation tests: NOT RUN`。
* 本次只修改 plan、`docs/decisions.md` 和 `docs/updates.md`；未修改生产代码或测试。

## [2026-12-12 luna5.6 high] Rule-Based no-treatment-restriction terminology refinement

### Updated

* 将 `RuleBasedScope.treatment_predicate=None` 明确定义为 **no treatment
  restriction**，适用于 treatment-level resolution 和 Total 的相应 scope，
  不再限定为 treatment-level resolution。
* 清理 RuleBasedScope 上下文中剩余的 condition-builder/condition source 表述，
  统一使用 scope、scope builder 和 semantic scope consistency；保留对单个
  Boolean predicate 的合法技术描述。
* 同步更新 `docs/decisions.md`，不改变已批准的 encoding、snapshot、projection
  separation 或 Phase A/B 边界。

### Status

* `production implementation: NOT STARTED`。
* `new implementation tests: NOT RUN`。
* 本次只修改 plan、`docs/decisions.md` 和 `docs/updates.md`；未修改生产代码或测试。
* 未修改 production Python、tests、DataStore、sas_reader、AE conditions、JSON、
  SAS/R generator 或 source lifecycle。
* reload 结论来自代码路径核对；旧 result reload 的自动化 regression 仍待后续
  implementation phase 执行。

## [2026-12-12 luna5.6 high] Rule-Based missing-treatment scope refinement

### Updated

* 将 `RuleBasedScope` 的 filter 字段明确为 target-neutral `target_filter`，分别
  对应 source Dataset Filter 和 population Population Filter。
* 将 `treatment_predicate` 明确为三种语义：treatment-level resolution 使用
  `None`，普通 cell 使用 `Equals(VariableRef, value)`，missing-treatment
  validation 使用显式 `Missing(VariableRef)`。
* 明确 source/population missing-treatment checks 也必须经过同一个 Scope builder
  和 Phase B effective-value adapter，不能保留 Engine-only handwritten SQL path。
* 补充 character blank/NULL、numeric NULL、effective override 将 raw missing/
  corrupt treatment 转为 nonmissing 的 scope-builder 和 encoding test 要求。
* 修正 Phase A 名称为 semantic scope consistency，并合并本条目原有重复的两个
  `### Status` 区块。

### Status

* `production implementation: NOT STARTED`。
* `new implementation tests: NOT RUN`。
* 本次只修改 plan、`docs/decisions.md` 和 `docs/updates.md`；未修改生产代码或测试。

## [2026-12-12 luna5.6 high] PROC MEANS Query Tab materialization contract finalized

### Updated

* 将当前 `MainWindow.show_proc_means_query_result()` 的实际行为写入最终计划：
  Query Tab 会通过 `FilterEngine.compile(where_text)` 并调用 `apply_filter()`，
  因此 PROC MEANS WHERE 不是 display-only 文本。
* 冻结 Phase B 的 Query result materialization contract：选中的 source rows 和
  临时 Query result 中 active override variables 都使用同一个 result-owned
  effective-value execution snapshot；未覆盖变量保留 raw cached value，source
  SAS 文件和 raw SQLite cache 不变。
* 将 `ExecutionSnapshot` ownership 明确放在 completed result context，而不是
  `ProcMeansDrilldownCondition`；Vertical 继续隔离 source 与 population snapshot。
* 增加 executable-WHERE regression、mixed-column materialization、post-run
  mutation/source-reload 和 snapshot success/failure/cancel/stale/close cleanup
  验收要求，并补充 SQLite streaming/chunked copying 的性能边界。
* 清理计划中与上述 contract 冲突的旧描述：Query Tab display-only、condition
  持有 snapshot、旧的 snapshot 字段命名，以及只选择 effective rows 但复制 raw
  values 的不完整流程。

### Status

* 本次只更新 `docs/plans/proc-means-drilldown-condition-consistency-plan.md`、
  `docs/decisions.md` 和 `docs/updates.md`。
* `production implementation: NOT STARTED`。
* `new implementation tests: NOT RUN`。
* 未修改 production Python、tests、MainWindow、DatasetTab、ProcMeansQueryBuilder、
  DataStore、statistics、JSON、SAS/R generator、Vertical logic 或 AE code。

## [2026-12-12 luna5.6 high] PROC MEANS Drill-down condition consistency implementation

### Updated

* Implemented Phase A from the frozen `93f7b40` contract: added a focused immutable
  PROC MEANS condition model, unified SQLite/Display rendering, preserved compatibility
  wrappers, and changed ordinary/Vertical controller paths to build one condition per
  Drill-down click.
* Implemented Phase B: added result-owned runtime effective-value snapshots, preserved
  source/population isolation for Vertical, applied the snapshot to statistics and
  Drill-down selection, and materialized effective values in temporary Query results
  so the existing executable Query Tab WHERE remains valid.
* Added regression coverage for condition identity, effective Unicode materialization,
  post-run source-overlay mutation, Vertical source encoding, controller integration,
  and Qt offscreen Drill-down flows.
* Added periodic Vertical progress checks so cancellation can reach the existing
  cleanup boundary for runtime snapshot artifacts.

### Why

* One condition object prevents future drift between executed source-row predicates
  and user-visible WHERE provenance.
* A frozen effective-value overlay is required because encoding names alone do not
  preserve the mutable decoded values used by a completed run.
* Effective Query-result materialization is required because the current Query Tab
  recompiles and applies the displayed WHERE; copying raw values after selecting
  effective rows would incorrectly remove the rows from the result.

### Status

* Focused PROC MEANS/Vertical/controller/UI regression: **32 passed**.
* Full Viewer unittest suite: **565 passed, 2 skipped**.
* Changed-file Ruff/format/compileall and `git diff --check`: **passed**.
* Repository-wide format check remains blocked by pre-existing unrelated formatting
  differences; no unrelated files were changed.
* Windows 11 manual acceptance, real SAS execution, and large-dataset performance
  validation: **not run**.

## [2026-12-12 luna5.6 high] Rule-Based scope and effective-value execution implementation

### Updated

* Implemented Phase A from the approved Rule-Based plan: added immutable
  `RuleBasedScope` builders and routed Engine treatment resolution,
  missing-treatment validation, numerator/denominator calculation, and
  Drill-down filters through the same row-selection semantics.
* Implemented Phase B: added result-owned runtime effective-value snapshots,
  isolated source/population snapshot handling, effective-value treatment and
  filter execution, and effective-value materialization in selected temporary
  Records/Subjects Drill-down results.
* Preserved Rule-Based statistics, Total/denominator definitions, persisted JSON
  v1, SAS/R code generation, FilterEngine, raw SQLite caches, and the existing
  CategoricalQueryBuilder projection boundary.
* Added regression tests for source Dataset Filter and Row Filter overrides,
  treatment overrides and missing-treatment validation, source/population snapshot
  isolation, frozen post-run values, and Query result materialization.

### Why

* A single `RuleBasedScope` prevents calculation and Drill-down row-selection
  semantics from drifting while keeping Engine aggregation separate from
  Records/Subjects projection.
* A result-owned effective-value snapshot is required because mutable tab
  encoding state and override rows are not sufficient to reproduce a completed
  calculation.
* Materializing effective values in selected Query rows keeps the existing
  executable WHERE behavior consistent with the rows the Rule-Based result used.

### Status

* Rule-Based focused tests: **13 passed**.
* Full Viewer unittest suite: **573 passed, 2 skipped**.
* Changed-file Ruff/format/compileall and `git diff --check`: **passed**.
* Repository-wide `ruff format --check clinical_data_viewer tests run.py` remains
  blocked by pre-existing unrelated formatting differences; no unrelated files
  were changed.
* Production implementation is complete for the approved Phase A / Phase B
  scope; Windows 11 acceptance, real clinical-data validation, and large-dataset
  performance validation were **not run**.

## [2026-12-12 luna5.6 high] Rule-Based implementation audit correction

### Updated

* Tightened the Phase B snapshot boundary so active encoding snapshots fail
  explicitly when the source override table is missing or an override variable is
  not present in target metadata; no empty-overlay/raw fallback is allowed.
* Added regression coverage for the missing-override-table failure and cleanup.

### Status

* Rule-Based focused tests: **14 passed**.
* Full Viewer unittest suite: **574 passed, 2 skipped**.
* Changed-file Ruff/format/compileall and `git diff --check`: **passed**.
* Windows 11 acceptance, real clinical-data validation, and large-dataset
  performance validation: **not run**.

## [2026-12-12 luna5.6 high] Rule-Based Drill-down WHERE provenance implementation

### Updated

* Added `render_scope_display()` and routed Rule-Based Drill-down execution and
  provenance through the same `RuleBasedScope` instance.
* Added read-only Query Tab provenance through
  `DatasetTab.set_materialized_where_description()`; the displayed WHERE is not
  recompiled or reapplied to the materialized Query result.
* Preserved source/population scope separation, Total/no-treatment semantics, and
  Records/Subjects as downstream projection choices.
* Added scope renderer tests, a controller same-scope/no-reapply regression, and an
  offscreen UI read-only/Apply-disabled regression.

### Why

* Users need to see the exact Rule-Based business scope behind a Drill-down without
  confusing it with a second executable filter. Rendering from the execution scope
  prevents the display from drifting from the selected rows, while the read-only
  materialized mechanism avoids filtering the already-built result a second time.

### Status

* Production implementation: **completed for this narrow provenance scope**.
* New focused tests: **passed** (scope, controller, and UI tests).
* Focused Rule-Based, Controller, and Qt offscreen UI tests: **54 passed**.
* Full Viewer unittest suite: **578 passed, 2 skipped**.
* Ruff check, changed-file format check, compileall, and `git diff --check`:
  **passed**.
* Repository-wide Ruff format check still reports pre-existing unrelated
  formatting drift; no unrelated files were changed.
* Windows 11 acceptance, real clinical-data validation, and large-dataset
  performance validation: **not run for this change**.

## [2026-12-12 luna5.6 high] Rule-Based execution consistency follow-up

### Updated

* Added independent regression coverage for Row Filter and Population Filter
  effective-value execution using frozen result snapshots.
* Added snapshot identity-mismatch, post-run override mutation, and retained
  old-result/source-reload coverage; these tests verify explicit failure or
  result-owned reproducibility without using another renderer as an oracle.
* Restricted population execution snapshot creation to population denominator
  runs with active population display encodings. Same-universe and nonmissing
  runs do not retain a population snapshot merely because a population tab is
  selected.
* Removed unused legacy Engine missing helpers while retaining the active
  effective-expression missing-value helpers.

### Why

* Row and population filters must use the same frozen effective values as the
  completed calculation, otherwise Viewer-visible values and Rule-Based counts
  can diverge.
* Snapshot identity and lifecycle tests prevent silent raw fallback and prevent
  a source reload or later mutable override from redirecting an old result.
* Avoiding unnecessary population snapshots preserves source/population
  isolation and avoids retaining runtime artifacts for denominator modes that do
  not use population data.

### Status

* Focused Rule-Based and controller tests: **39 passed**.
* Full Viewer unittest suite: **584 passed, 2 skipped**.
* Changed-file Ruff check/format, compileall, and `git diff --check`: **passed**.
* Windows 11 acceptance, real clinical-data validation, and large-dataset
  performance validation: **not run**.
* Rule-Based Drill-down WHERE/provenance implementation: **not modified**.

## [2026-12-12 luna5.6 high] Table Builder artifact contract planning

### Updated

* Added `docs/plans/table-builder-artifact-contract-plan.md`.
* Defined a shared `TableArtifactBundle`-style persistence/assembly boundary
  for AE (including Worst Grade), Rule-Based, and Categorical.
* Classified current persisted fields into reusable config, concrete input
  metadata, and runtime snapshot state, including source/population isolation,
  AE hierarchy, and resolved treatment levels.
* Defined sibling artifact filenames, envelope versioning, `contract_id`/`run_id`
  linkage, compatibility loading for existing mixed v1 JSON, and preservation
  of the complete in-memory generator contract.

### Why

* The current single JSON mixes reusable business rules with dataset-specific
  metadata and values resolved from one runtime dataset, which makes reuse,
  audit, and compatibility boundaries unclear.
* A shared assembly layer prevents Engines and Generators from developing three
  competing file-reading paths while allowing each Builder to retain its own
  business schema.
* Keeping old mixed v1 files readable and preserving `configuration_path` avoids
  unnecessary migration breakage while the new artifacts become the canonical
  persistence boundary.

### Status

* Documentation/plan changes only: **complete**.
* Production implementation: **not started**.
* New tests: **not written or run**.
* `git diff --check`: **passed**.

## [2026-12-12 luna5.6 high] Table Builder artifact contract refinement

### Updated

* Clarified that normal Python Engines continue to consume typed Config and
  DatasetHandle objects directly; the shared artifact assembler is only for
  persisted-artifact consumers and replay/validation paths.
* Corrected standard AE ownership: `rows.include_any_ae` and
  `rows.any_ae_label` remain config, while `resolved_hierarchy` is the sole
  runtime hierarchy snapshot. AE Worst Grade configured shell/grade definitions
  remain config as well.
* Defined contract-based snapshot presence: required snapshots are persisted
  even when resolved collections are empty; omitted, valid-empty, missing
  required, and malformed/mismatched states are distinct.

### Why

* Keeping Engines outside assembly prevents a persistence refactor from
  becoming a computation architecture refactor.
* Separating configured AE shell flags from runtime hierarchy prevents reusable
  labels/options from being mistaken for data-derived state.
* Explicit empty snapshots preserve the difference between a successful run
  that resolved no values and a run whose runtime artifact was never produced.

### Status

* Documentation/plan changes only: **complete**.
* Production implementation: **not started**.
* New tests: **not written or run**.
* `git diff --check`: **passed**.

## [2026-12-12 luna5.6 high] Table Builder artifact contract implementation

### Updated

* Added the shared `clinical_data_viewer.table_artifacts` bundle model,
  envelope validation, atomic sibling writers, legacy-v1 loader, and runtime
  assembler.
* Updated AE, AE Worst Grade, Rule-Based, and Categorical configuration writers
  and Engines to persist `*_config.json`, `*_input.json`, and required
  `*_snapshot.json` artifacts linked by `contract_id` and per-run `run_id`.
* Preserved configured AE row flags in config and moved only resolved hierarchy
  and resolved treatment levels to snapshots; source and population metadata
  remain isolated in input artifacts.
* Added compatibility and generator round-trip regression coverage, including
  valid empty snapshots and explicit missing/mismatched snapshot failures.
* Added the shared artifact package to the project architecture notes in
  `AGENTS.md`.

### Why

* The first implementation batch now enforces the approved persistence boundary
  without turning Python Engine execution into a file-assembly workflow.
* Shared assembly keeps persisted consumers compatible with the existing v1
  runtime mapping while preventing config, concrete input metadata, and
  runtime-resolved state from being mixed on disk.
* Explicit required-empty snapshots preserve the distinction between a valid
  run that resolved no values and a missing runtime artifact.

### Status

* Production implementation for the approved first batch: **complete**.
* Focused first-batch tests: **41 passed**.
* Full Viewer unittest suite: **591 passed, 6 skipped**.
* Ruff check, compileall, and `git diff --check`: **passed**.
* Repository-wide Ruff format check reports pre-existing formatting drift;
  changed files are formatted except the unchanged baseline drift in
  `ae_table/worst_grade_engine.py`.
* Windows 11 packaging/acceptance, real clinical-data validation, and
  large-dataset performance validation: **not run**.

## [2026-12-14 luna5.6 high] SAS-compatible regex WHERE V1 implementation plan

### Updated

* Added `docs/plans/sas-compatible-regex-where.md` after a read-only review of
  the WHERE lexer/parser, Filter AST, FilterEngine, SQLite access paths,
  display-encoding overlay, SAS/R renderers, DatasetTab/MainWindow behavior,
  exports, statistics, Builder/Drill-down consumers, and existing tests.
* Defined the canonical `RE`/`NOT RE` to literal `PRXMATCH` mapping, numeric
  position semantics, SAS PRX compatibility whitelist, raw backslash handling,
  SQLite UDF registration boundary, SAS renderer contract, R boundary, Copy
  SAS WHERE design, performance/error handling, and staged implementation.
* Recorded fixed-width character, missing-value, Unicode/encoding, and real-SAS
  differential-validation gates instead of treating Python regex behavior as
  proof of SAS compatibility.

### Why

* The existing lexer drops regex backslashes, and `PRXMATCH` is not currently
  represented in the parser or Filter AST.
* SQLite execution is distributed across multiple read-only connections, so a
  single UDF registration and consumer audit are required to avoid route-specific
  failures.
* Viewer display-encoding overrides and analysis execution snapshots must remain
  part of effective-value semantics; a separate raw-column regex path would
  create calculation, export, and Drill-down inconsistencies.

### Status

* Documentation/plan only: **complete**.
* Production implementation: **not started**.
* New implementation tests: **not written or run**.
* Read-only source review and official SAS PRX documentation lookup: **completed**.
* `git diff --check`: **passed**.
* No dependency installation or release performed for this plan. The
  documentation changes are now being committed and pushed as requested.

## [2026-12-13 luna5.6 high] Table Builder artifact persistence correctness follow-up

### Updated

* Made sibling artifact writes bundle-transactional: all files are staged first,
  then committed together with rollback to any previous valid bundle on commit
  failure.
* Added explicit `source` / `population` role fields to input manifests and
  rejected role mismatches and source/population swaps during loading.
* Added failure-injection tests for input/snapshot staging failures, commit
  rollback, unrelated-file preservation, and previous-bundle restoration.
* Added assembled SAS generator equivalence tests for AE Table, AE Worst Grade,
  Rule-Based, and Categorical.
* Renamed the shared artifact filename test to make its mechanics-only scope
  explicit.
* Added duplicate JSON object-key rejection to the shared reader.

### Why

* A multi-file artifact contract must never expose a new partial bundle or
  destroy a previously valid bundle when one sibling write fails.
* Explicit role metadata prevents a structurally valid source/population swap
  from being silently assembled under the wrong dataset semantics.
* Per-Builder generator round-trips prove that persistence separation preserves
  the complete legacy runtime contract without changing SAS templates or output.
* Duplicate-key rejection prevents malformed envelopes from silently changing
  meaning through last-key-wins JSON parsing.

### Status

* Production implementation: **complete for this follow-up**.
* Focused shared/configuration/codegen tests: **95 passed**.
* Full Viewer unittest suite: **602 passed, 6 skipped**.
* Ruff check, changed-file format check, compileall, and `git diff --check`:
  **passed**.
* Windows packaging, Windows 11 acceptance, real clinical-data validation, and
  large-dataset performance validation: **not run**.

## [2026-12-14 luna5.6 high] SAS validation LATIN1 submission compatibility

### Updated

* Removed non-ASCII source-code literals from
  `docs/validation/sas-prxmatch-v1-validation.sas`.
* Represented the synthetic CJK and accented values with explicit UTF-8 hex
  literals so SAS Studio can submit the program from a UTF-8 file in a LATIN1
  session without a source-transcoding error.
* Kept session encoding, source hex, and byte/character length output intact.

### Why

* The first SAS Studio run failed before execution while transcoding UTF-8
  source text to LATIN1; the failure was caused by literal multibyte characters
  in the validation program, not by PRXMATCH execution.

### Status

* Validation-program source encoding fix: **complete**.
* Real SAS execution after the fix: **not run**.
* Production WHERE Engine/Parser/Table Builder execution logic: **not changed**.
* `git diff --check`: **passed**.

## [2026-12-14 luna5.6 high] SAS-compatible regex WHERE V1 plan refinement

### Updated

* Added the pending-versus-committed filter transaction contract, including
  candidate count/page validation, stale-worker protection, failure recovery,
  zero-row success, and preservation of prior state/results/history.
* Added Phase 0 fixed-width SAS7BDAT/XPT probes, explicit missing/blank
  distinctions, Unicode/encoding position gates, and a versioned executable
  `SAS_PRX_V1` capability profile with one validator for RE, PRXMATCH, and SAS
  rendering.
* Defined structured Copy SAS Expression/Statement sources from committed
  manual AST plus `ColumnFilterSpec` adapters; display WHERE text remains
  presentation/history data and is not reparsed as the semantic source.
* Defined parser-safe optional `WHERE ...;` wrapping, query-local timeout and
  cancellation/error mapping, and the independent synthetic SAS differential
  validation program at `docs/validation/sas-prxmatch-v1-validation.sas`.
* Clarified that local development may record SAS differential validation as
  **NOT RUN**, while release compatibility claims require real SAS evidence.

### Why

* Regex execution can otherwise replace a successful filter with an invalid or
  timed-out candidate, leaving the UI and analysis consumers out of sync.
* SAS fixed-width, missing-value, Unicode, and position behavior cannot be
  inferred safely from a Python regex engine or from encoding labels alone.
* Separating committed semantic state from display text prevents Copy SAS output
  from drifting from the executed filter, while explicit release gates prevent
  local tests from being mistaken for SAS compatibility validation.

### Status

* Documentation/plan changes only: **complete**.
* Production implementation: **not started**.
* New regex implementation tests: **not written or run**.
* No dependency installation, SAS execution, or release performed.
* `git diff --check`: **passed**.

## [2026-12-14 luna5.6 high] Phase 0 SAS PRXMATCH validation artifacts

### Updated

* Added the standalone Base SAS validation program
  `docs/validation/sas-prxmatch-v1-validation.sas`.
* Added non-clinical SAS7BDAT/XPT reader fixtures, provenance manifest, and
  `tests/test_prx_reader_fixtures.py` covering local missing, leading/trailing,
  backslash, and encoding observations.
* Added `scripts/compare_sas_prxmatch_validation.py` for stable-key SAS/Viewer
  CSV comparison and independent mismatch reporting.
* Updated the Phase 0 Decision Table with observed local reader behavior while
  keeping SAS padding, missingness, Unicode, and position policy Pending.
* Recorded `regex` as the priority execution-engine candidate and documented
  the query-local deadline/per-match timeout/cancellation design.

### Why

* Phase 0 needs reproducible synthetic artifacts and an independent comparison
  path before any formal WHERE Engine implementation is authorized.
* Local reader behavior is useful evidence for fixture design but cannot replace
  the target SAS version/session-encoding differential run.

### Status

* Phase 0 artifact preparation: **complete**.
* Local reader fixture tests: **2 passed**; existing SAS reader regression suite:
  **16 passed**.
* SAS differential validation: **NOT RUN** (requires a Base SAS environment).
* Production WHERE Engine/Parser/Table Builder execution logic: **not changed**.
* `git diff --check`: **passed**.

## [2026-12-14 luna5.6 high] AE SOC/PT SAS clinical-style refactor plan

### Updated

* Added `docs/plans/ae-soc-pt-sas-codegen-clinical-style-plan.md`.
* Recorded the current AE template structure and the narrow target: improve
  generated SAS readability while preserving the existing AE calculation,
  denominator, Total, missing-policy, sorting, filter, artifact, and output
  contracts.
* Defined staged review gates for concise headers/comments, explicit Any
  AE/SOC/PT distinct-subject summaries, removal of the `dictionary.tables`
  Any-AE trick, long-to-wide simplification, and a proof-based `PROC
  TRANSPOSE` decision.
* Added independent structural regression expectations and a required
  implementation note separating removed complexity from complexity retained
  for correctness.

### Why

* The current generated SAS is functionally strong but exposes several generic
  code-generation artifacts that make standard AE clinical logic harder to
  review, including a configuration-dump header, metadata-table row creation,
  dynamic column macros, and pass-through intermediate members.
* A focused plan keeps the readability work inside the Jinja2 generator and
  prevents style cleanup from changing the frozen Python reference semantics or
  the Table Builder persistence architecture.

### Status

* Plan/documentation only: **complete**.
* Production generator/template implementation: **not started**.
* New style-regression tests: **not written or run**.
* Real SAS execution, Windows acceptance, and clinical-data validation:
  **not run**.
* `git diff --check`: **passed**.

## [2026-12-13 luna5.6 high] Removed stale non-applicable Table Builder snapshots

### Updated

* Extended the shared bundle commit helper so PROC MEANS and Shift Table
  retire only their matching stale `*_snapshot.json` sibling after a
  successful config/input commit.
* Kept stale-snapshot retirement inside the existing backup/rollback
  transaction, so a failed replacement restores the stale file rather than
  deleting recoverable state.
* Added regression tests for PROC MEANS cleanup, Shift cleanup, required
  snapshot preservation, unrelated-file preservation, and failed replacement
  restoration.

### Why

* Reusing a result directory could otherwise leave a stale non-applicable
  snapshot beside a valid no-snapshot bundle, causing the loader to reject the
  result. The cleanup is Builder-specific and does not alter required snapshot
  semantics or unrelated files.

### Status

* Production implementation: **complete for this cleanup**.
* Focused artifact tests: **20 passed**.
* Full Viewer unittest suite: **612 passed, 6 skipped**.
* Ruff check, changed-file format check, compileall, and `git diff --check`:
  **passed**.
* Windows packaging, Windows 11 acceptance, real clinical-data validation, and
  large-dataset performance validation: **not run**.

## [2026-12-13 luna5.6 high] Implemented remaining Table Builder artifact migrations

### Updated

* Migrated ordinary PROC MEANS persistence to `proc_means_config.json` plus
  `proc_means_input.json`; no PROC MEANS snapshot is produced.
* Migrated Baseline Characteristics persistence to config/input artifacts plus
  a required `baseline_characteristics_snapshot.json` containing completed
  `runtime_header_n`.
* Migrated Shift Table persistence to config/input artifacts with no snapshot;
  source and population roles remain explicit even when both identify the same
  fallback dataset.
* Extended the shared loader/assembler with narrow Builder-specific mappings
  for `variable_metadata`, top-level population blocks, Baseline snapshot
  validation, and exact legacy runtime reconstruction.
* Added independent round-trip and generator-parity coverage for PROC MEANS
  (SAS and R), Baseline Characteristics (SAS), and Shift Table (SAS), plus
  Baseline `None`/`0`/missing snapshot and Shift same-dataset role tests.

### Why

* The remaining Builders used mixed single-file contracts with different input
  shapes and snapshot applicability. Narrow adapters separate persistence
  ownership without moving Python Engine execution into the artifact loader or
  changing business/statistical semantics.
* Explicit Baseline completion semantics prevent a missing runtime header from
  being confused with a valid zero, while the no-snapshot contracts avoid
  meaningless structural artifacts for PROC MEANS and Shift.
* Preserving the assembled legacy mapping protects existing generators and
  replay/validation consumers while allowing source/population role validation
  at the persistence boundary.

### Status

* Production implementation: **complete for PROC MEANS, Baseline
  Characteristics, and Shift Table migration**.
* Focused Table Builder/configuration/codegen tests: **at least 43 tests in the
  final migration/codegen run; all passed**.
* Full Viewer unittest suite: **608 passed, 6 skipped**.
* Ruff check, changed-file format check, compileall, and `git diff --check`:
  **passed**.
* Windows packaging, Windows 11 acceptance, real clinical-data validation, and
  large-dataset performance validation: **not run**.

## [2026-12-13 luna5.6 high] Planned remaining Table Builder persistence migration

### Updated

* Added a staged implementation plan for ordinary PROC MEANS, Baseline
  Characteristics, and Shift Table artifact persistence.
* Classified each Builder's reusable config, concrete source/population input,
  and runtime-derived snapshot ownership.
* Defined PROC MEANS and Shift as no-snapshot contracts under the inspected
  behavior, and Baseline as a required `runtime_header_n` snapshot contract.
* Defined narrow Builder-specific adapters, legacy mixed-v1 assembly, generator
  parity, lifecycle, and independent ownership tests.

### Why

* The remaining Builders still persist mixed JSON responsibilities, but their
  input shapes and runtime state differ from the already migrated first batch.
  Explicit per-Builder ownership prevents a structural split from moving
  configured ordering or statistical policy into snapshots.
* Keeping Python Engines on typed Config + DatasetHandle execution preserves the
  approved computation boundary while allowing persisted generators and
  replay/validation consumers to use one assembled runtime contract.

### Status

* Documentation/plan changes only: **complete**.
* Production implementation: **not started**.
* New migration tests: **not written or run**.
* `git diff --check`: **passed**.

## [2026-12-13 luna5.6 high] Refined remaining Table Builder persistence contracts

### Updated

* Clarified Baseline `runtime_header_n` lifecycle: pre-run in-memory `None` is
  valid, completed-run `0` is valid and required in the snapshot, and
  completed-run `None` is an explicit persistence error.
* Required remaining Builder adapters to reconstruct the exact legacy PROC
  MEANS runtime mapping without leaking persistence-only manifest metadata.
* Documented Shift's valid same-dataset source/population role fallback and
  added the corresponding planned regression case.

### Why

* A nullable Baseline value cannot by itself distinguish an in-memory generator
  contract from a completed run, and zero must not be mistaken for missing
  runtime state.
* Artifact manifests need richer role and validation metadata, while existing
  generators must retain their exact legacy input contracts.
* Shift uses a population fallback by business role, so requiring distinct
  physical datasets would incorrectly reject an existing supported behavior.

### Status

* Documentation/plan changes only: **complete**.
* Production implementation: **not started**.
* New migration tests: **not written or run**.
* `git diff --check`: **passed**.

## [2026-12-13 luna5.6 high] Table Builder rollback restoration hardening

### Updated

* Preserved failed rollback backups when restoring a previous artifact fails.
* Raised a clear `ArtifactContractError` naming the affected artifact instead
  of silently swallowing the restoration failure.
* Kept staged-file cleanup and unrelated directory files unchanged.
* Added commit-failure/restore-failure regression coverage.

### Why

* Recovery material must remain available when a previous valid bundle cannot
  be restored automatically; deleting the backup could destroy the only
  recoverable copy.

### Status

* Production implementation: **complete for this follow-up**.
* Focused Table Builder artifact tests: **16 passed**.
* Affected configuration/codegen regression tests: **79 passed**.
* Full Viewer unittest suite: **603 passed, 6 skipped**.
* Ruff check, changed-file format check, compileall, and `git diff --check`:
  **passed**.
* Windows packaging, Windows 11 acceptance, real clinical-data validation, and
  large-dataset performance validation: **not run**.

## [2026-12-14 luna5.6 high] AE SAS plan refinement — differential and transpose gates

### Updated

* Added a separate real-SAS differential acceptance layer to the AE SOC/PT
  code-generation plan; structural generator tests are no longer treated as
  proof of statistical equivalence.
* Defined the required synthetic differential cases and comparison fields,
  including row order, item text, treatment labels/order, `col1...colN`, Total,
  `n (%)`, and SOC/PT tie ordering.
* Tightened the `PROC TRANSPOSE` gate so the final configured dataset must
  contain exactly the existing public `item` and `col1...colN` schema, with no
  helper columns leaking from intermediate WORK members.

### Why

* Generated-code assertions can pass while a real SAS runtime exposes semantic
  differences, so execution evidence must be reported separately.
* `PROC TRANSPOSE` can introduce `_NAME_`, `_LABEL_`, order, or hierarchy helper
  columns; exact Viewer output compatibility is required before adopting it.

### Status

* Documentation-only refinement: **complete**.
* Production generator/template implementation: **not started**.
* Production code and tests changed: **none**.
* Real SAS differential validation: **pending until a SAS runtime executes the
  synthetic fixture**.
* `git diff --check`: **passed**.

## [2026-12-14 luna5.6 high] AE SOC/PT SAS codegen clinical-style implementation

### Updated

* Implemented the approved AE SOC/PT SAS template simplification.
* Replaced the verbose generated header with a concise clinical summary header.
* Consolidated AE count SQL, removed the `dictionary.tables` Any-AE trick, and
  removed the `long1` pass-through dataset.
* Replaced dynamic CASE-column and label macros with `PROC TRANSPOSE` and an
  exact `item` plus `col1...colN` public-schema projection.
* Added focused structural tests for style boundaries, transpose usage,
  treatment labels, and helper-column exclusion.

### Why

* The generated SAS needed to expose Any AE/SOC/PT and denominator logic in a
  conventional clinical-programming shape without changing the frozen AE
  statistical contract.
* The final projection prevents PROC TRANSPOSE implementation columns from
  changing the Viewer result schema.

### Status

* Production implementation: **complete for the approved template scope**.
* Focused AE codegen tests: **16 passed**.
* AE/AE Worst Grade regression set: **46 passed**.
* Full Viewer unittest suite: **616 passed, 6 skipped**.
* Ruff, format, compileall, and `git diff --check`: **passed**.

## [2026-12-17 gpt-5 high] Match RE help button to Apply styling

### Updated

* Changed the compact RE entry point to a blue primary `QPushButton` treatment
  matching Apply, while preserving its location, tooltip, and global Help
  toggle behavior.

### Status

* Focused DatasetTab/MainWindow UI tests: **2 passed**.
* Full Viewer unittest suite: **655 passed, 2 skipped**.
* No Regex execution or WHERE semantics changed.
* Automated generator regression: **passed**.
* Real SAS differential validation: **pending; no SAS runtime available**.
* Python Engine, AE drill-down, artifact persistence, and other Builders:
  **unchanged**.

## [2026-12-14 luna5.6 high] AE SAS differential harness and label-spacing fix

### Updated

* Added `scripts/prepare_ae_sas_differential.py` to generate synthetic ADAE/ADSL
  XPT inputs, Python reference outputs, generated SAS programs, and column-label
  expectations for Same-universe N and Population N.
* Added `scripts/compare_ae_sas_differential.py` to compare SAS output values,
  row/column order, public schema, and treatment labels.
* Changed generated treatment labels to `CATX(' ', _trt, 'n (%)')` so SAS
  trimming cannot collapse the separator in labels such as `Drug A n (%)`.
* Documented the Base SAS execution and comparison steps in
  `docs/validation/README.md`.

### Why

* Structural generator tests cannot establish statistical equivalence with a
  SAS runtime; the plan needs a reproducible hand-off fixture and comparator.
* Explicit CATX spacing protects the existing public treatment-label contract.

### Status

* Local fixture preparation and comparator self-check: **passed**.
* Focused AE codegen tests: **pending rerun after this follow-up**.
* Real SAS differential validation: **pending; no SAS runtime available**.

### Verification correction — 2026-12-14 luna5.6 high

The post-fix verification is now complete: focused AE codegen tests **16
passed**, AE/AE Worst Grade regression tests **46 passed**, and the full Viewer
suite **616 passed, 6 skipped**. Ruff, changed-file format checks, compileall,
and `git diff --check` also passed. Both generated fixture scenarios passed the
comparator self-check with identical expected/actual CSVs. Real SAS execution
and differential validation remain pending because no SAS runtime is available
in this environment.

## [2026-12-15 luna5.6 high] Fix PRXMATCH validation DATALINES syntax

### Updated

* Changed the unsupported-pattern fixture from `DATALINES` to `DATALINES4`.
* Changed its terminator to a standalone `;;;;` line.
* Documented why the `multiple_statement` probe requires this form.

### Why

* The probe intentionally contains semicolons inside a data value. Ordinary
  `DATALINES` ends at the first semicolon, so SAS parsed the remaining text as
  program statements and reported cascading syntax errors.

### Status

* Validation-program source correction: **complete**.
* Real SAS execution after the correction: **not run in this environment**.

## [2026-12-15 luna5.6 high] Use LENGTHC in PRXMATCH validation

### Updated

* Replaced both `LENGTHB(source_value)` calls with `LENGTHC(source_value)`.
* Added a static regression test that prevents `LENGTHB` from returning to the
  standalone validation program.

### Why

* The target SAS environment does not provide `LENGTHB`; `LENGTHC` is the
  supported character-length function for this validation run.

### Status

* Validation-program source correction: **complete**.
* Real SAS execution after this correction: **not run in this environment**.

## [2026-12-16 luna5.6 high] Add PRXMATCH profile version to SAS results

### Updated

* Added a fixed `V1` profile version to `sas_prxmatch_results.csv`.
* Added a regression test for the stable result key contract.

### Why

* The independent comparator keys rows by `case_id`, `source_row_id`, and
  `profile_version`; the previously uploaded CSV omitted the third field.

### Status

* Validator source correction: **complete**.
* Existing uploaded SAS CSV: **must be regenerated**.
* Real SAS execution after this correction: **not run in this environment**.

## [2026-12-16 luna5.6 high] Normalize uploaded PRXMATCH CSV key

### Updated

* Added the fixed `profile_version=V1` column and value to the uploaded
  `docs/validation/sas_prxmatch_results.csv` evidence file.

### Why

* The uploaded results were generated before the validator emitted the stable
  profile key required by the independent comparator.

### Status

* Evidence-file normalization: **complete**.
* SAS-derived values were not changed.

## [2026-12-16 gpt-6-sol unspecified] Compare SAS PRXMATCH with a Phase 0 candidate

### Updated

* Added `scripts/probe_prx_candidate.py` and a focused regression test.
* Documented the candidate comparison and its limits in the validation README
  and regex implementation plan.

### Why

* The uploaded SAS evidence can now be compared with an independently read
  SAS7BDAT fixture before the production Viewer regex engine exists.

### Status

* LATIN1 candidate comparison: **450 valid rows matched; 120 unsupported rows
  excluded and reported as missing**.
* Unsupported-case SAS CSV metadata: **column alignment defect found**.
* Production Viewer differential and UTF-8 SAS validation: **pending**.

## [2026-12-16 undefined model high] Implement SAS-compatible Regex WHERE V1 local path

### Updated

* Added `clinical_data_viewer/prx_compat.py` with the versioned PRX profile,
  slash-literal parsing, modifier/construct validation, bounded matching, and
  the SQLite `sas_prxmatch` UDF.
* Extended the WHERE parser, Filter AST serializer, SAS renderer, and R
  generator boundary. `RE`/`NOT RE` normalize to the same PRXMATCH expression;
  R generation rejects the unapproved profile explicitly.
* Registered the UDF on compiled-filter read-only SQLite paths and preserved
  DataStore display-encoding overlays for regex predicates.
* Added committed SAS expression/statement and Viewer WHERE copy actions.
  Dataset Apply and column-filter changes now query a candidate page before
  committing state; materialized analysis WHERE remains read-only.
* Added focused parser, SQLite/UDF, display-overlay, timeout, and statement
  wrapper regressions, plus the required regex dependency and PyInstaller
  collection metadata.
* Documented the V1 syntax boundary in `README.md` and `README.en.md`.

### Status

* Focused PRX/WHERE/SQLite/UI tests: **53 passed**.
* Full Viewer unittest suite: **631 passed, 6 skipped**.
* Ruff, changed-file format checks, compileall, and `git diff --check`: **passed**.
* Real SAS differential validation, Windows packaging acceptance, and 100k/1m
  performance benchmark: **not run / pending external validation**.
* Production code is implemented locally but has not yet been committed or
  pushed in this worktree.

## [2026-12-16 undefined model high] Add query-local regex deadline/cancellation

### Updated

* Added `RegexQueryContext` with monotonic deadline, worker cancellation,
  per-match remaining-budget calculation, counters, and SQLite progress-handler
  interruption.
* Candidate WHERE count/page queries share one context; DataStore maps SQLite
  interruption back to typed timeout/cancellation errors instead of returning
  zero rows.
* Added focused regressions for typed cancellation, direct SQLite deadline
  interruption, and DataStore deadline mapping.

### Status

* Focused PRX/query-context tests: **13 passed**.
* Full Viewer regression after this follow-up: **pending rerun**.
* Real SAS differential, Windows packaging, and large-cache benchmark remain
  external validation items.

## [2026-12-16 undefined model high] Verify query-context follow-up and commit state

The query-context follow-up was subsequently verified with **19 focused tests**
and the complete implementation was committed and pushed as
`75d1b43 implement SAS-compatible regex WHERE V1`. The earlier “not yet
committed or pushed” wording above is historical and no longer describes the
repository state. A fresh full-suite run is required after this follow-up;
external SAS, Windows, and large-cache validation remain pending.

## [2026-12-16 undefined model high] Close PRXMATCH position-policy boundary

### Updated

* FilterEngine now rejects unverified position-sensitive PRXMATCH comparisons
  and permits only zero/nonzero Boolean tests until the Phase 0 non-ASCII
  position policy is established.
* Added focused regression coverage for accepted and rejected comparison forms.

### Status

* Focused PRX tests: **14 passed**.
* Combined focused PRX/filter-transaction/SQLite tests: **20 passed**.
* Full Viewer unittest suite: **636 passed, 2 skipped**.
* Ruff, changed-file formatting, compileall, and `git diff --check`: **passed**.

## [2026-12-16 undefined model high] Verify local packaging and final regression boundary

### Updated

* Rebuilt the macOS onedir PyInstaller package and confirmed that `regex` and
  its native `_regex` extension are present in the packaged `_internal`
  directory.
* Re-ran the full Viewer unittest suite after the fixture-probe changes.
* Recorded the remaining query-context boundary: interactive DatasetTab
  candidate Apply has a shared deadline/cancellation context; other long
  export/analysis operations still have per-match bounds but no shared
  operation budget.

### Status

* Full Viewer unittest suite: **637 passed, 2 skipped**.
* Local macOS packaging smoke: **passed**.
* Real SAS differential execution, corrected unsupported-case CSV, Windows
  packaging/execution, and representative clinical-cache performance:
  **pending external validation**.
* Production implementation is present; no additional production code was
  changed in this verification step.

## [2026-12-16 undefined model high] Protect regex packaging dependency

### Updated

* Extended `tests/test_packaging.py` to assert both the runtime `regex`
  requirement and the PyInstaller `collect_all("regex")` hook remain present.

### Status

* Packaging configuration tests: **7 passed**.
* Ruff, format check, compileall, and `git diff --check`: **passed**.

## [2026-12-16 undefined model high] Extend query-context coverage beyond candidate Apply

### Updated

* Added per-operation RegexQueryContext handling to DataStore navigation,
  Find, distinct values, row comparison, and statistics paths.
* Added worker deadline/cancellation propagation to CSV export and Excel
  estimate/export while preserving old non-regex call signatures.
* Added regression coverage proving expired contexts surface typed timeout
  errors instead of producing silent zero-row exports or lookups.

### Status

* Focused regex/export/UI tests: **51 passed**.
* Full Viewer unittest suite: **640 passed, 2 skipped**.
* Builder engines outside these paths still have per-match bounds but no
  shared worker-owned operation budget; this remains an explicit boundary.

## [2026-12-16 undefined model high] Harden SAS validator empty-field parsing

### Updated

* Added SAS `DSD` to both pattern DATALINES readers so empty modifier fields
  cannot shift unsupported-case metadata into adjacent CSV columns.
* Updated the validation-program regression to require the corrected input
  contract.
* Ran the local production-engine performance probe: approximately 224,000
  rows/second for a simple PRXMATCH predicate on both 100k and 1m in-memory
  SQLite rows, with zero timeouts.

### Status

* Validator source/test correction: **complete**.
* The uploaded SAS CSV still needs to be regenerated with the corrected
  program before unsupported-case rows can be used as fresh SAS evidence.
* Windows packaging and target SAS differential validation: **pending**.
* Real SAS differential execution, Windows packaging, and large-cache benchmark:
  **pending external validation**.

## [2026-12-16 undefined model high] Compare the production Viewer regex engine

### Updated

* Added a `--engine viewer` mode to the existing Phase 0 fixture probe so the
  committed `prx_compat` implementation can be compared directly with the
  uploaded SAS CSV.
* Added regression coverage for the production-engine comparison path.

### Status

* Production Viewer engine: **450 comparable valid rows matched**.
* Unsupported SAS metadata rows: **120 excluded** because the uploaded columns
  are shifted; no unsupported result was fabricated.
* Fresh SAS execution, UTF-8/position validation, Windows packaging, and the
  large-cache benchmark: **pending external validation**.

## [2026-12-16 undefined model high] Verify production-engine fixture comparison

### Status

* Focused PRX/probe tests: **16 passed**.
* Full Viewer unittest suite: **637 passed, 2 skipped**.
* The production-engine comparison matched all **450 comparable valid rows**;
  the **120 unsupported rows** remain excluded because the uploaded SAS
  metadata columns are shifted.
* Ruff, changed-file formatting, compileall, and `git diff --check`: **passed**.

## [2026-12-16 undefined model high] Propagate regex context through Workers

### Updated

* Worker calls now bind a bounded `RegexQueryContext` with the Worker
  cancellation callback.
* Read-only SQLite connections inherit that context, covering PRXMATCH paths in
  Builder and analysis engines without changing typed Engine inputs.
* Inherited Worker connections avoid installing regex-specific SQLite progress
  callbacks; explicit DataStore contexts retain progress-handler interruption.
* Added a regression proving an inherited expired context surfaces a typed
  timeout instead of a generic SQLite failure.

### Status

* Focused SQLite/PRX/export/Worker tests: **36 passed**.
* Full Viewer regression: **642 passed, 2 skipped**.
* Ruff, changed-file formatting, compileall, and `git diff --check`: **passed**.
* Real SAS differential execution, corrected unsupported-case CSV, Windows
  packaging/boot, and representative clinical-cache performance remain
  external validation items.

## [2026-12-16 undefined model high] Harden unsupported SAS probe rows

### Updated

* Replaced delimiter-based unsupported-pattern input in the standalone SAS
  validator with explicit DATA step assignments.
* Prevented the embedded semicolon probe from shifting unsupported-case error
  metadata into later CSV columns on the next SAS run.
* Updated the validator regression test and README explanation.

### Status

* Validator source tests: **3 passed**.
* Production Viewer code and runtime behavior: **unchanged**.
* A fresh SAS run is still required; the checked-in CSV remains historical
  evidence until regenerated with this validator.

## [2026-12-16 undefined model high] Record Windows CI packaging evidence

### Updated

* GitHub Actions Windows Packages run `49762039526` completed successfully for
  commit `b08084c`.
* Base/P21 builds, checksum generation, retired-resource bundle verification,
  release artifact upload, ETFL artifact upload, and automatic pre-release
  publication all passed.

### Status

* Windows CI packaging: **passed**.
* Manual Windows 11 launch/interactive acceptance: **not run**.
* Real SAS differential execution and refreshed SAS result CSV: **pending**.

## [2026-12-16 undefined model high] Complete corrected SAS PRXMATCH comparison

### Updated

* Fast-forwarded to the uploaded validation commit `8f13004` containing the
  four `_new` SAS artifacts.
* Added `--include-unsupported` to the Phase 0 Viewer probe so profile-rejected
  cases are compared explicitly rather than reported as missing rows.
* Compared the complete new SAS matrix with the production Viewer engine.

### Status

* SAS environment: **9.4 M8, LATIN1, Linux**.
* Differential matrix: **570 SAS rows vs 570 Viewer rows, 0 differences**.
* Synthetic fixture constructs and unsupported classifications: **matched**.
* UTF-8/other maintenance levels, clinical-scale benchmark, and manual Windows
  11 launch acceptance: **still pending**.

## [2026-12-16] Plan Regex Help panel

### Updated

* Added `docs/plans/regex-help-panel-plan.md` for a UI-only, non-modal Regex
  Help panel around the existing `SAS_PRX_V1` contract.
* Defined the compact DatasetTab `RE` entry point, one MainWindow-owned floating
  panel, seven bilingual tabs, fixed `Regex Help / 正则表达式帮助` tooltip,
  English initial language with session-only switching state, global toggle
  behavior across all DatasetTabs, and copy-without-Apply behavior.
* Defined catalog validation through the existing V1 validator and focused
  offscreen UI/regression coverage. Copyable examples use complete Viewer
  expressions as their source of truth; Markdown table escaping is not runtime
  Regex content.

### Status

* Production implementation: **NOT STARTED**.
* New implementation tests: **NOT RUN**.
* Documentation refinement: **complete**; `git diff --check`: **passed**.

## [2026-12-16 gpt-5 high] Implement Regex Help panel

### Updated

* Added the bilingual Regex V1 content catalog and reusable non-modal panel.
* Added the fixed-tooltip `RE` button to DatasetTab and MainWindow's single
  global panel toggle across DatasetTabs.
* Added focused content/parser/UI regression tests without changing Regex V1
  execution semantics.

### Status

* Production implementation: **COMPLETE** for the approved automated scope.
* Focused Regex Help tests: **5 passed**.
* Existing Regex/WHERE/filter regressions: **34 passed**.
* UI smoke tests: **21 passed**.
* Full Viewer unittest suite: **652 passed, 2 skipped**.
* Ruff, compile checks, and `git diff --check`: **passed**.
* Windows 11 native drag/resize/DPI acceptance: **NOT RUN**.

## [2026-12-16 undefined model high] Cover Listing result-connection regex path

### Updated

* Result connections opened by `connect_result_database()` now inherit the
  Worker regex context without installing a progress handler for ordinary
  result writes.
* Added a Listing regression proving a PRXMATCH filter on the result connection
  surfaces the typed timeout rather than bypassing the operation context.
* Updated the plan and decision boundary to include source and result SQLite
  consumers.

### Status

* Focused regex/SQLite/Listing/Worker tests: **42 passed**.
* Full Viewer regression: **644 passed, 2 skipped**.
* Ruff, changed-file formatting, compileall, and `git diff --check`: **passed**.
* Real SAS differential execution, corrected unsupported-case CSV, Windows
  packaging/boot, and representative clinical-cache performance remain
  external validation items.

## [2026-12-16 undefined model high] Enforce post-match query deadline check

### Updated

* PRXMATCH now checks the active query context immediately after the bounded
  regex call as well as before it, enforcing the operation deadline at the
  match boundary.

### Status

* Focused regex/SQLite/Listing/Worker tests: **43 passed**.
* Full Viewer regression: **645 passed, 2 skipped**.
* Ruff, changed-file formatting, compileall, and `git diff --check`: **passed**.
* Real SAS differential execution, corrected unsupported-case CSV, Windows
  packaging/boot, and representative clinical-cache performance remain
  external validation items.

## [2026-12-16 undefined model high] Make the validation probe directly runnable

### Updated

* `scripts/probe_prx_candidate.py` now bootstraps the checkout root when run as
  a standalone script, so the documented command does not require a manually
  configured `PYTHONPATH`.
* Added a subprocess regression that runs the production Viewer comparator from
  outside the repository working directory.

### Status

* Focused validation/probe/PRX tests: **24 passed**.
* Full Viewer regression: **646 passed, 2 skipped**.
* Ruff, changed-file formatting, compileall, and `git diff --check`: **passed**.
* The latest Viewer-vs-uploaded-SAS comparison still matches **450 comparable
  valid rows**; **120 unsupported rows** remain excluded because the uploaded
  SAS metadata columns are shifted.
* Real SAS differential execution, corrected unsupported-case CSV, Windows
  packaging/boot, and representative clinical-cache performance remain
  external validation items.

## [2026-12-17 gpt-5 high] Refine Regex Help reference layout

### Updated

* Refined the Regex Help panel to a three-column Purpose / Viewer RE / SAS
  PRXMATCH reference table with independent copy controls.
* Added stable row-level expansion with selected and not-selected teaching
  examples, section-level Expand all / Collapse all, and session state
  retention across language, tab, and hide/show changes.
* SAS display expressions are generated through the existing production AST
  serializer and SAS renderer; Regex V1 execution semantics and clipboard-only
  behavior are unchanged.

### Status

* Focused Regex Help tests: **7 passed**.
* Affected Regex/WHERE/UI regressions: **62 passed**.
* Full Viewer unittest suite: **654 passed, 2 skipped**.
* Ruff, format, compileall, and `git diff --check`: **passed**.
* Windows native drag/resize/DPI acceptance: **NOT RUN**.

## [2026-12-17 gpt-5 high] Add DatasetTab Copy SAS WHERE action

### Updated

* Added `Copy SAS` immediately after Apply in the DatasetTab WHERE controls.
* Validated the current WHERE editor text through the existing FilterEngine /
  AST path and production SAS renderer so Regex `RE` and `NOT RE` become SAS
  `PRXMATCH` predicates without introducing another conversion path.
* Copy is clipboard-only and does not modify WHERE, Apply state, history, or
  query execution; it is disabled for an empty editor and materialized tabs.

### Status

* Focused Copy SAS / Regex / WHERE / UI tests: **63 passed**.
* Full Viewer unittest suite: **655 passed, 2 skipped**.
* Ruff, format, compileall, and `git diff --check`: **passed**.

## [2026-12-17 undefined model high] Implement SAS WHERE character-function framework

### Updated

* Added the shared `SAS_WHERE_FUNCTION_V1` registry/runtime and central SQLite
  registration for `STRIP`, `SUBSTR`, `SCAN`, `COUNTW`, and `COMPRESS`, while
  preserving the existing `UPCASE`, `LOWCASE`, `INDEX`, `FIND`, and `PRXMATCH`
  paths.
* Added omitted positional argument AST support, SAS renderer slot preservation,
  explicit R-generator unsupported handling, synthetic SAS7BDAT/XPT validation
  output, a Viewer-side SAS7BDAT/XPT probe, and an independent CSV comparison
  script.
* Added focused runtime, AST, renderer, comparator, and R-boundary regression
  coverage. No statistics, Builder semantics, or Regex V1 behavior was changed.

### Status

* Focused WHERE/function/SQLite/R-boundary tests: **passed**.
* Full Viewer unittest suite: **669 passed, 2 skipped**.
* Ruff, changed-file format check, compileall, and `git diff --check`: **passed**.
* Real Base SAS execution of the new character-function fixture and final
  version/maintenance/encoding compatibility freeze: **pending external SAS
  validation**; no SAS executable was available in this environment.

## [2026-12-17 undefined model high] Add Viewer-side SAS function probe

### Updated

* Added `scripts/probe_sas_where_functions.py` to read the SAS-generated
  SAS7BDAT/XPT fixture and case matrix, evaluate each expression through the
  production Function Registry/SQLite path, and produce the Viewer CSV consumed
  by the independent comparator.
* Added an XPT probe regression using synthetic data; the probe remains
  validation-only and does not alter WHERE runtime behavior.

### Status

* Final focused function/probe/R/WHERE/SQLite tests: **58 passed**.
* Final full Viewer unittest suite: **671 passed, 2 skipped**.
* Ruff, changed-file format check, compileall, and `git diff --check`: **passed**.
* Real Base SAS execution remains **pending external validation**.

## [2026-12-18 undefined model high] Review uploaded SAS WHERE function artifacts

### Updated

* Inspected the uploaded SAS 9.4 M8 / LATIN1 environment and character-function
  artifacts from `origin/main`.
* Confirmed the result CSV cannot enter the differential comparator: it omits
  the stable `source_row_id` key and retains stale typed result values between
  cases. The uploaded SAS7BDAT uses `src_row_id`, and the 720-byte XPT is
  unreadable/partially written.
* Corrected the standalone validation program to clear character/numeric result
  columns before every case. The existing XPORT V5 `ROW_ID` alias and stable
  `SOURCE_ROW_ID` SAS7BDAT/CSV contract remain explicit.

### Status

* Uploaded SAS environment metadata: **observed**.
* SAS semantic differential validation: **BLOCKED; uploaded artifacts invalid**.
* Phase 5 compatibility-profile freeze: **not complete**.
* Production WHERE runtime semantics: **unchanged**.
* Next required action: rerun the current validation program and upload all four
  generated artifacts without manual variable renaming.

## [2026-12-18 undefined model high] Refine SAS function differential boundary

### Updated

* Reviewed the second uploaded artifact set: stable `source_row_id` and valid
  SAS7BDAT/XPT readers are now present, but the CSV still contains stale typed
  result values from the pre-reset validator.
* Updated the validation boundary to preserve `result_character_hex`, restore
  fixed-width SAS character padding before Viewer execution, and apply SAS's
  omitted-charlist behavior when SCAN/COUNTW modifiers are present.
* Added focused regression coverage for fixed-width word scanning and the
  validation-program result reset contract.

### Status

* Second-upload transport/reader checks: **passed**.
* Local runtime/probe corrections: **implemented and focused-tested**.
* SAS differential comparison: **pending rerun with the current validator**.
* Compatibility-profile freeze: **not complete**.

## [2026-12-18 undefined model high] Apply fixed-width SAS function corrections

### Updated

* Added the metadata-width fixed-character adapter used by the production
  FilterEngine for the V1 character functions.
* Corrected omitted SCAN/COUNTW charlist handling when modifiers are present.
* Updated the validation probe and SAS program to preserve fixed-width inputs,
  reset typed result fields per case, and emit `result_character_hex`.
* Added focused regression coverage for the runtime and validation contracts.

### Status

* Focused correction tests: **passed**.
* Full Viewer unittest suite: **pending rerun in this update**.
* Clean real-SAS differential comparison and compatibility-profile freeze:
  **pending a rerun of the current validator and a new four-file upload**.

## [2026-12-18 undefined model high] Complete local verification after SAS function corrections

### Status

* Full Viewer unittest suite: **675 passed, 2 skipped**.
* Changed-file Ruff, format check, compileall, and `git diff --check`:
  **passed**.
* Latest uploaded CSV: **still pre-correction** because it lacks
  `result_character_hex`.
* Real SAS differential comparison and compatibility-profile freeze:
  **pending a clean rerun with the current validator**.

## [2026-12-18 undefined model high] Complete SAS WHERE function differential validation

### Updated

* Reviewed the new SAS upload from `origin/main` commit `7fbdf1b`.
* Confirmed SAS 9.4 M8 / maintenance `9.04.01M8P02222023` / `latin1` session
  metadata, 96 result rows, and readable SAS7BDAT/XPT fixtures.
* Corrected `SCAN(...,,'q')` to preserve quotation marks and kept the probe's
  display-column trimming separate from fixed-width `result_character_hex`.

### Status

* SAS7BDAT differential: **96 rows, 0 differences**.
* XPT differential: **96 rows, 0 differences**.
* Full Viewer suite: **675 passed, 2 skipped**.
* Ruff, format, compileall, and `git diff --check`: **passed**.
* SAS 9.4 M8 / LATIN1 V1 compatibility profile: **frozen for the validated
  fixture/signatures**; other versions/encodings remain outside scope.

## [2026-12-18 undefined model high] Continue SAS WHERE V1 release-gate audit

### Updated

* Re-ran focused Regex/reader/SQLite/DataStore/UI coverage: **68 passed**.
* Re-ran Windows bundle verification coverage: **10 passed**.
* Ran the full Viewer suite: **675 passed, 2 skipped**.
* Measured the production FilterEngine/SQLite PRXMATCH path on synthetic
  100k/1m-row caches: **224,104 / 222,744 rows/s**, respectively.

### Status

* SAS 9.4 M8 / LATIN1 synthetic differential: **PASS**, as recorded earlier.
* Synthetic 100k/1m benchmark: **recorded local baseline**.
* UTF-8/other-encoding SAS evidence, representative clinical-cache benchmark,
  and manual Windows 11 launch: **pending external validation**.

## [2026-12-18 undefined model high] Exercise a real ETFL Viewer cache

* Copied and fully cached `validation_data/etfl/adam/ars-vs-t01/advs.xpt`
  through `SasDatasetReader` (32,139 rows).
* Ran the production `FilterEngine` and registered SQLite PRXMATCH UDF for
  `PARAMCD RE '(?i)bp'`: 17,777 matches in 0.146 seconds, approximately
  220,796 rows/second; cache creation took 0.509 seconds.
* This closes the local representative ETFL-cache evidence item without
  claiming customer-scale performance or SAS UTF-8/other-encoding parity.

### Status

* Focused Regex/reader/SQLite/DataStore/UI tests: **68 passed**.
* Windows bundle verification tests: **10 passed**.
* Full Viewer suite: **675 passed, 2 skipped**.
* Remaining external gates: **SAS UTF-8/other-encoding differential evidence
  and manual Windows 11 interactive acceptance**.

## [2026-12-18 undefined model high] Add second ETFL cache benchmark point

* Repeated the production cache/FilterEngine/SQLite UDF benchmark with
  `validation_data/etfl/adam/ars-lb-t01/adlb.xpt` (37,132 rows).
* `PARAMCD RE '(?i)alt'` matched 2,058 rows in 0.165 seconds, approximately
  224,949 rows/second.
* This adds a second real ETFL domain to the local baseline; it does not claim
  SAS UTF-8/other-encoding parity or manual Windows 11 acceptance.

## [2026-12-18 undefined model high] Prepare encoding-specific SAS rerun handoff

* Added explicit README instructions for running the unchanged PRXMATCH
  validator in a separate SAS session encoding and separate output directory.
* The required return set is the matching environment CSV, results CSV,
  SAS7BDAT fixture, and XPT fixture from one run; existing LATIN1 artifacts
  must not be renamed or mixed into the new evidence.
* No production Regex behavior or existing validation artifact was changed.

## [2026-12-18 undefined model high] Consolidate current Phase 0 decision state

* Added a current decision table to the Regex WHERE plan so the original
  pre-evidence Pending table remains historical while the latest LATIN1,
  ETFL-cache, and Windows-CI evidence is summarized separately.
* Kept UTF-8/other-encoding SAS differential validation and manual Windows 11
  interactive acceptance explicitly open.
* No production code or tests were changed.

## [2026-12-18 undefined model high] Complete local WHERE consumer audit

* Re-audited production SQLite connections and confirmed no compiled WHERE
  query bypasses the shared SAS WHERE function registration path.
* Re-ran the full Viewer unittest suite: **675 passed, 2 skipped**.
* No production code or tests were changed; SAS UTF-8/other-encoding and
  manual Windows 11 acceptance remain external validation items.

## [2026-12-18 undefined model high] Annotate WHERE V1 acceptance criteria

* Added evidence-scoped PASS/PARTIAL/PENDING markers to Section 17 of the
  Regex WHERE plan.
* Focused Regex tests: **68 passed**; full Viewer suite: **675 passed, 2
  skipped**; current SAS 9.4 M8 LATIN1 matrix: **570 rows, 0 differences**.
* `ruff check`, relevant Regex-file format checks, compileall, and
  `git diff --check`: **passed**.
* Repository-wide `ruff format --check` reports 24 unrelated pre-existing
  files, so that criterion remains explicitly **PARTIAL**. No production code
  or tests were changed.

## [2026-12-18 undefined model high] Correct Builder coverage acceptance status

* Rechecked Regex references in Builder and Drill-down tests instead of using
  the full-suite result as a proxy.
* Kept the broad Builder/Drill-down acceptance criterion **PARTIAL**: direct
  Regex route evidence exists for shared paths and selected Listing,
  PROC MEANS, and Rule-Based flows, but dedicated AE/Worst Grade, Baseline,
  Shift, Change, and Efficacy route tests are still required.
* No production code or tests were changed in this audit.

## [2026-12-18 undefined model high] Close Builder Regex route coverage gap

* Added independent route regression coverage in
  `tests/test_regex_builder_routes.py` for AE, AE Worst Grade, Baseline,
  Shift, Change from Baseline, Efficacy Continuous, and Efficacy Categorical.
* The tests compile actual `RE` filters and execute the corresponding
  production Builder Engines; focused result: **6 passed**.
* Promoted the Section 17 Builder/Drill-down criterion from PARTIAL to PASS.
* No production runtime behavior or statistics changed. SAS
  UTF-8/other-encoding differential evidence and manual Windows acceptance
  remain pending external validation.

The acceptance evidence is intentionally two-layered: existing
Builder-specific Drill-down tests plus the new direct Regex Engine-route
tests; neither layer is used as a substitute for the other.

## [2026-12-18 undefined model high] Synchronize reviewed Regex Help content

* Updated `clinical_data_viewer/ui/regex_help_content.py` from the reviewed
  four-tab Notion manual: neutral `VARIABLE` expressions, reviewed examples,
  tab-specific teaching values, Quick Start line breaks, and final bilingual
  wording.
* Updated `tests/test_regex_help_panel.py` to validate the reviewed catalog,
  exact tab-level teaching values, four-tab body text, and the absence of
  retired example variable names.
* Focused Regex Help/UI validation: **13 passed**.
* No Regex parser, matcher, SAS conversion logic, or Windows/SAS acceptance
  behavior was changed or claimed by this update.

## [2026-12-22 gpt-6-sol undefined reasoning level] Correct Regex Help row clicks and examples

* Fixed a real mouse click on an example Chevron toggling twice through label
  and parent-row event handling; added a `QTest.mouseClick` regression in
  `tests/test_regex_help_panel.py`.
* Clarified bilingual `?`, `^A{2,4}$`, and `[^0-9]` teaching text in
  `clinical_data_viewer/ui/regex_help_content.py`; added `SAA` and `AAAB` as
  negative anchored repetition examples.
* `clinical_data_viewer/ui/regex_help_panel.py` only changes the click event
  handling. Regex V1 execution and SAS rendering are unchanged. Windows native
  interaction has not been rechecked in this local run.

## [2026-12-22 gpt-6.1-sol high] Plan Core Viewer distribution

* Added `docs/plans/core-viewer-edition-plan.md` after inspecting current UI,
  Controller imports, SAS filter rendering, build scripts, and packaging tests.
* Recorded the confirmed feature boundary: preserve all WHERE functions,
  Compare, Merge, and row comparison; omit simple statistics, Builders,
  Listing/Gallery, table generators, and sidecars from Core.
* Specified phased import/UI isolation, separate Core packaging, frozen-bundle
  verification, and Windows acceptance while preserving Base/P21.
* Planning only: no production code, tests, dependency files, build scripts, or
  workflows changed. No Core executable has been built or validated yet.

## [2026-12-22 gpt-6.1-sol high] Refine Core bootstrap and composition plan

* Reviewed actual app/UI imports, both context-menu paths, and MainWindow
  reload/close/source-refresh/statistics/row-comparison ownership paths.
* Clarified edition-neutral bootstrap, immutable capability propagation,
  action construction, retained row comparison, simple-statistics exclusion,
  shared settings/association identity, and independent frozen/runtime checks.
* Moved the isolated Core MainWindow construction gate into Phase 1 and added
  explicit acceptance criteria and import/resource negative-fixture contracts.
* Only plan/decisions/updates changed; no Core source, spec, requirements,
  workflow or test code created. Implementation and Windows acceptance pending.

## [2026-12-22 gpt-6.1-sol high] Implement Core Phase 1 bootstrap increment

* Added immutable edition capabilities, an edition-neutral `app` bootstrap, and
  the `run_core.py` source entry point.
* Made controller/codegen public exports lazy so Core can use shared WHERE/SAS
  rendering without importing Builder implementations.
* Added capability-aware MainWindow, DatasetTab, and CopyTableView composition;
  Core does not construct removed analysis actions or context-menu routes.
* Added the presentation-only `RowComparisonPanel` while retaining
  `DataStore.compare_view_rows` as the comparison owner.
* Added `tests/test_core_edition.py` for immutable capabilities, neutral app
  import, independent Core construction/module denial, and both context-menu
  action surfaces.
* Focused Core tests: **5 passed**. Affected UI, sidecar, Regex Help, SAS WHERE
  function, workspace, and app-argument tests passed. Ruff, format check for
  changed files, compileall, and `git diff --check` passed.
* Full Core lifecycle, frozen-package/resource verification, Windows build, and
  manual Windows acceptance remain incomplete; no such acceptance is claimed.

## [2026-12-22 gpt-6.1-sol high] Implement Core lifecycle and packaging slices

Core direct analysis routes now return an explicit capability error, while
reload/close/late-worker cleanup and row comparison remain independent of the
removed AnalysisController. Added synthetic Core WHERE/row-comparison coverage
and packaging verifier negatives.

Added the Core requirements/spec/build script and a Windows Core workflow that
runs on the same `main` push boundary as Base/P21 while retaining manual
`workflow_dispatch`. The verifier now inspects directory/ZIP resources and embedded frozen
PYZ module names for table/analysis/P21 residue. Existing Base/P21 build and
main-push workflow were not changed.

Focused evidence: 9 Core tests, packaging tests, Ruff, format, compileall and
diff checks passed; local macOS PyInstaller Core build and isolation verification
passed. Windows packaging/manual acceptance remains pending.

## [2026-12-22 gpt-6.1-sol high] Complete local Core verification

The corrected Core isolation regression now passes. Focused Core and packaging
tests: **18 passed**. Full Viewer unittest suite: **696 passed, 2 skipped**.
Ruff, changed-file format, compileall, `git diff --check`, and Core directory/ZIP
isolation verification passed. The available PyInstaller build was macOS-only;
Windows build, frozen smoke, and Windows 11 manual acceptance remain pending.

## [2026-12-22 gpt-6.1-sol high] Align Core CI trigger with Base/P21

Core workflow now triggers on `main` pushes alongside Base/P21 and retains
`workflow_dispatch` for manual reruns. Core artifacts remain separate from the
Base/P21 automatic release/tag flow. The workflow trigger contract test passed;
the full Viewer suite passed **697 tests with 2 skipped**; Windows package/frozen/
manual acceptance remains pending until the next run.

## [2026-12-23 gpt-6.1-sol high] Apply Regex Help example review

* Updated the bilingual help catalog for the seven authorized review items:
  visible whitespace, `$` final-newline behavior, Week format, substring versus
  word boundaries, dot/newline behavior, unsigned decimals, and `\Bpain`.
* Help value labels now show quoted, escaped values with a localized legend;
  `""` differs from no examples (`—`). README usage notes and the existing
  Regex Help plan record the display convention and validation boundary.
* Added regression tests that failed before the fix; focused Help: **16 passed**.
  Affected Help/PRX/WHERE/transaction/UI/isolation/packaging: **84 passed**.
* Full Viewer suite: **699 run, 697 passed, 2 skipped**. Ruff, changed-file
  formatting, compileall, and diff whitespace checks passed. All 552 rendered
  value occurrences across both languages round-tripped without value loss;
  a local offscreen detail preview was visually checked.
* Confirmed all **62 ordered expression/copy payloads unchanged**. No Regex
  runtime implementation changed. Windows appearance and fresh SAS execution
  were not validated by this update.

## [2026-12-27 gpt-6.1-sol high] Plan Core user guide structure

* Planning only: created `docs/plans/core-viewer-user-guide-outline.md` with 18 chapters, appendices, source/test coverage and later writing acceptance criteria; registered it in `docs/index.md`.
* Based the outline on Core capabilities, menus, packaging exclusions, shared Viewer code and tests. WHERE/filtering receive dedicated chapters; Regex is a separate chapter as requested.
* The guide body and screenshots remain unwritten pending user approval. No production code or tests changed. Documentation links and whitespace are checked for this task; Windows manual behavior is not newly validated.

[2026-12-27 gpt-6.1-sol high] Refined the outline with the implemented WHERE syntax/alias inventory and function signatures, types, omitted arguments and modifier boundaries, checked against where_parser.py, filter_engine.py and sas_where_functions.py. This is documentation planning only; no production or test changes, and no guide-body implementation.

[2026-12-27 gpt-6.1-sol high] Corrected the outline to Core-only user operations: removed the other-edition comparison and non-Core feature list, and tightened the acceptance criterion accordingly. No application or test changes; the guide body remains unwritten.

[2026-12-27 gpt-6.1-sol high] Renamed the outline to `docs/plans/viewer-user-guide-outline.md` and updated its index entry. The title, chapter wording and planned body path now use SASDataViewer without edition branding; the agreed feature scope is unchanged. Earlier path references above are historical. Guide prose remains pending approval.

[2026-12-28 GPT-6 high] Planning only: removed the first two proposed guide chapters and renumbered the remaining outline to 16 chapters, including chapter references and writing order. WHERE, column filtering, Regex and function coverage remain planned. No production code, tests or guide body changed; approval remains pending.

[2026-12-28 GPT-6 high] Wrote the full 16-chapter SASDataViewer user guide and appendices at `docs/viewer-user-guide.md`; registered it in `docs/index.md` and updated the outline's completion status. WHERE syntax/functions, Regex V1, column filters, Copy sources, Compare/Merge scope, export and troubleshooting are documented from current source. Verified 61 distinct inline WHERE examples with parser/compiler, 9 Regex teaching pairs with the V1 matcher, and 4 Viewer/SAS expression pairs with the SAS renderer. Existing focused Viewer tests: 127 passed; package/feature-boundary tests: 19 passed. No production code or tests changed. Windows package/manual appearance and fresh real-SAS execution were not run.

[2026-12-28 gpt-6-sol unspecified] Added a linked 16-chapter table of contents to the user guide and shortened its opening. Core Help now opens the bundled Markdown in a reusable reader with a clickable chapter list. `SASDataViewerCore.spec` includes the guide as a resource; `tests/test_core_edition.py` covers the action and navigation. Windows frozen-package/manual validation remains pending.

[2026-12-28 gpt-6-sol unspecified] Verification: all 22 guide links resolve to distinct anchors; focused Core/packaging/Regex/WHERE tests ran 52 and passed. Full Viewer unittest discovery ran 699, passed 697, skipped 2. Changed Python files passed Ruff check and format check; compileall and `git diff --check` passed. No Windows frozen bundle was built in this environment.

## [2026-12-29 gpt-6-sol unspecified] Rename release editions and publish Base

* Renamed the full Table Builder package to Standard:
  `SASDataViewer-Standard-Windows-x64.zip`; P21 keeps its existing package name.
* Renamed the standalone reduced package to Base:
  `SASDataViewer-Base-Windows-x64.zip`, while retaining internal `core`
  capability identifiers and source paths.
* Updated the main Windows prerelease workflow to build Standard/P21 and Base,
  verify both checksums, and publish all three packages. The standalone Base
  workflow is manual-only to avoid duplicate automatic builds.
* Updated packaging tests, build scripts, README files and Windows acceptance
  references. Windows-native build and manual acceptance remain pending.
