# Project Decisions

本文档记录影响项目架构、业务 contract、用户行为或交付方式的决定。它记录“为什么这样做”，不替代具体施工计划，也不代表计划中的代码已经实施。

## AE Drill-down condition source unification

**Date:** 2026-12-12
**Status:** Approved for planning; implementation not started.

### Decision

AE Table Drill-down 后续统一使用一个顶层 `AeDrilldownCondition` 作为唯一业务
条件来源。它明确分离真实行条件和 Worst Grade 派生 subject scope：

```text
AE Cell / Drilldown Context
        ↓
AeDrilldownCondition
        ├── row_predicate → SQLite Renderer → SQL + parameters
        ├── whole condition → Display Renderer → 用户可读 WHERE + scope description
        └── derived_subject_scope → Worst Grade Resolver → eligible_subjects
```

`row_predicate` 是唯一可渲染为 SQLite Boolean 条件的树，节点使用带名称和
类型的 immutable `VariableRef`。最低节点为 `And`、`Or`、`SourceFilter`、
`Missing`、`NotMissing` 和 `Equals`。

`SourceFilter(original_text, compiled_filter)` 复用现有
`CompiledFilter(sql, parameters)` 和原始文本，不重写 FilterEngine、WHERE
parser 或 global Filter AST compiler。`build_cell_filter()` 和
`build_cell_where_text()` 保留为兼容入口，但都委托同一个 condition builder。

Controller 每次 drill-down 只构造一个 condition；SQLite 只消费
`condition.row_predicate`，Display 消费完整 condition，Worst Grade resolver
消费同一 condition 的 `derived_subject_scope`。

### Why

当前实际查询使用 `build_cell_filter()`，Query Tab 的 WHERE 展示使用 `build_cell_where_text()`。两者现在逻辑一致，但属于并行实现。后续只修改其中一套时，可能出现实际筛选条件已经改变，而界面显示或未来 SAS 代码没有同步的风险。

统一条件来源可以让实际查询、用户可读 WHERE 和 Worst Grade subject resolution
使用相同的业务语义，同时避免引入第二套全局 WHERE compiler。

### Required semantic coverage

统一条件对象必须覆盖：

* Dataset Filter 与 Population Filter；
* `USUBJID` 非缺失；
* Treatment 条件；
* SOC/PT 条件；
* `Uncoded` 的 missing-or-literal 逻辑；
* denominator 与 numerator 的不同条件范围；
* Worst Grade 的 row-level hierarchy eligibility；
* `DerivedWorstGradeSubjectScope` 的 resolver specification。

### Boundary

本决定只批准下一阶段的设计和实施方向。本次不修改 AE Engine、Drill-down、
Controller、SAS Generator 或 JSON contract。Phase 1 实现 SQLite renderer、
Display renderer 和 Worst Grade resolver integration；SAS Generator integration
不实现，persisted Configuration JSON v1 不变。AST 不得保存患者级 subject IDs，
resolver 必须直接消费 `condition.derived_subject_scope`，不得从原始 cell 重新推导。
实现必须先遵守对应施工计划，并在 `docs/updates.md` 中记录实际完成状态。

### Implementation record — 2026-12-12

**Status:** Phase 1 implemented; Windows 11 validation pending.

本次按已批准 contract 完成 targeted semantic de-duplication refactor。运行时新增
immutable `AeDrilldownCondition`，明确分离 `row_predicate` 与可选的
`derived_subject_scope`。Controller 每次 drill-down 只构造一个 condition；SQLite
只消费 row predicate，Display 和 Worst Grade resolver 消费同一 condition 的对应
部分。这样保留既有 AE/Worst Grade 业务口径，同时消除执行筛选、WHERE 展示和
derived subject resolution 之间的并行条件来源。

`SourceFilter` 继续复用现有 `CompiledFilter` 与原始文本，没有新增 FilterEngine、
WHERE parser 或全局 compiler。Worst Grade 的实际 subject IDs 仍只在运行时解析，
不进入 AST。SAS Generator、persisted Configuration JSON v1 和统计业务规则均未
改变；这是保持兼容性的必要边界。

验证依据为 focused tests、560 项 Qt offscreen full regression、Ruff check、
targeted format check、compileall 和 `git diff --check`。全仓库 format check 仍受
无关既有文件的格式漂移影响，因此没有为了本次任务重排无关文件。Windows 11
实机验证尚未执行，不能据此宣称 Windows 验收完成。

## Documentation decision log policy

**Date:** 2026-12-12
**Status:** Active.

项目使用两个长期记录文件：

* `docs/decisions.md`：记录为什么作出某项决定，以及业务、架构或验收依据；
* `docs/updates.md`：记录实际更新了什么、修改了哪些文件、执行了哪些测试和仍待完成的验收。

这样可以避免只依赖 Git commit message，也避免把历史施工计划误当成当前实现状态。

## Git push network path

**Date:** 2026-12-12
**Status:** Active.

### Decision

When the user explicitly requests a push, use a network path with direct external
access to GitHub. If the default sandbox cannot resolve or reach `github.com`,
request the required network permission and retry the same push command.

### Why

The previous push attempt failed because the default sandbox could not resolve
`github.com`, while the same commit succeeded after using the permitted external
network path. Recording this rule avoids treating a sandbox DNS limitation as a
repository or Git configuration problem.

The remote URL, TLS/security checks, and repository history must not be weakened or
changed merely to work around the network boundary.

## PROC MEANS Drill-down condition consistency review

**Date:** 2026-12-12
**Status:** Final implementation contract; production implementation not started.

### Decision

普通 PROC MEANS 与 PROC MEANS Table Builder (Vertical) 的 Drill-down 后续按两个
明确阶段处理：

1. **Phase A — semantic de-duplication**：每次点击只构造一个 PROC MEANS-specific
   immutable condition；SQLite execution 与 read-only WHERE display 都消费同一个
   condition。Vertical 的 row/column/Total context 只解析一次。
2. **Phase B — display-encoding execution consistency**：run 时捕获 immutable
   display-encoding snapshot，statistics、Drill-down 和 Vertical source/population
   查询使用同一 effective-value semantics。

推荐复用已经稳定的 AE predicate primitive shape（`VariableRef`、`SourceFilter`、
`Missing`、`NotMissing`、`Equals`、`And`、`Or`），但保留 PROC MEANS 自己的 builder
和 renderer；本次不抽取 global universal analysis AST。

Display encoding 是 execution adapter / runtime snapshot，不是 Boolean AST node，
也不写入 persisted PROC MEANS JSON。`SourceFilter` 继续复用
`CompiledFilter(sql, parameters)` 与 original text，不重写 FilterEngine 或 WHERE
parser。

### Evidence and why

代码审查确认 ordinary PROC MEANS 的 `build_drilldown_filter()` 与
`build_drilldown_where_text()` 独立维护 dataset filter、group/missing、analysis
missingness、`NMISS` 和 `SUBJECT_N` 语义。Vertical 复用这两套实现，却在一次点击
中分别调用 `_drilldown_context()`，因此存在 parallel condition 与 context drift
风险。

此外，`ProcMeansEngine.run()` 使用 `DataStore` display overlay，而当前
Drill-down query 直接比较 raw cache，结果 context 也没有保存 run-time encoding。
通过现有 synthetic fixture 的只读探针确认：overlay 将 `PARAMCD` 显示为 `日本語`
并产生统计结果，但当前 raw-cache Drill-down 返回零行。因此这是 ordinary
PROC MEANS 的 confirmed current correctness gap；Vertical engine/controller 完全
没有接收 display encoding，是独立的 confirmed missing execution-semantics path。

该决定只划定 runtime provenance 和 execution boundary，不改变 N、NMISS、
SUBJECT_N、统计方法、Total、Population N、配置 JSON v3、SAS/R generator 或源数据
只读语义。

### Boundary

本次仅完成 review 与 focused plan。未修改生产 Python、测试、FilterEngine、
configuration JSON 或 SAS/R codegen。实现前必须先按
`docs/plans/proc-means-drilldown-condition-consistency-plan.md` 完成 Phase A/B
的独立测试和回归验证，并区分 focused tests、full regression、Qt offscreen 与
Windows acceptance 状态。

### Final contract refinement — 2026-12-12

本决定进一步明确：`display_encodings` 的 immutable variable-to-encoding mapping
不是 completed run 的完整 snapshot。因为实际 decoded values 位于可变的
`display_encoding_overrides` SQLite table，结果必须保留 result-owned、runtime-only
的 effective-value overlay（至少绑定 source identity、`_source_row`、variable 和
effective value），并随结果生命周期清理。它不是 condition AST、不是 persisted
PROC MEANS JSON，也不包含 full patient records、subject sets 或 USUBJID lists。

SQLite renderer 只负责 row-predicate Boolean semantics，返回 raw
`CompiledFilter`；execution adapter 随后使用 result-owned overlay 生成 effective
`CompiledFilter`。`SourceFilter(original_text, compiled_filter)` 继续复用现有
FilterEngine 结果，不重新解析 original text。Display renderer 只生成可被当前
Query Tab FilterEngine 接受的 WHERE provenance；encoding 说明必须作为独立 UI
metadata，不得拼进 executable WHERE text。

重新核对 reload lifecycle 后确认：PROC MEANS 与 Vertical result 完成时 retain
当次 DatasetHandle 的临时目录；source Tab reload 只替换 live handle，旧目录会在
result 关闭前保持 retained。因此旧结果应继续使用原 source snapshot，不得静默
跳转到新 handle；effective overlay 还必须防止 retained cache 中的 mutable
encoding table 被后续改写影响旧结果。

PROC MEANS 只拥有自己的小型 predicate model，不直接 import
`ae_table.conditions`，不移动 AE primitive，不建立 global shared AST。Phase A
仍只做 semantic de-duplication；Phase B 才冻结 effective values 并验证普通与
Vertical（source/population 分离）的 reproducibility。

### Query Tab materialization and snapshot ownership refinement — 2026-12-12

The current PROC MEANS Query Tab contract is executable: `MainWindow` compiles the
displayed WHERE through `FilterEngine` and applies it to the materialized Query
result. Therefore Phase B must materialize effective values for variables covered by
the result-owned overlay before that WHERE is applied. Non-overridden columns remain
raw; the source SAS file and raw SQLite cache remain unchanged. This keeps statistics
values, selected source rows, materialized Query values, and executable WHERE
semantics aligned.

`ExecutionSnapshot` belongs to the completed `ProcMeansResultContext`, not to an
individual `ProcMeansDrilldownCondition`. All cells from one result share that
snapshot. The Vertical result context owns isolated source and optional population
snapshots, and a dataset-identity mismatch must fail explicitly.

The snapshot is created before result completion, retained on success, and cleaned
on failure, cancellation, stale/discarded result generation, and result close. It is
runtime-only and never persisted in PROC MEANS JSON; raw source/cache values are
never rewritten and no full source dataset is copied merely for the overlay.

### Implementation record — 2026-12-12

The frozen PROC MEANS contract was implemented in the approved Phase A / Phase B
order. Phase A now uses one module-specific immutable condition per Drill-down click;
ordinary and Vertical SQLite selection and executable Display WHERE rendering consume
that same condition, with Vertical context resolved once. Phase B adds a result-owned
runtime effective-value overlay, isolated source/population snapshots for Vertical,
and effective-value materialization in temporary Query results so the existing
`MainWindow.show_proc_means_query_result()` `FilterEngine.compile()` + `apply_filter()`
path remains executable and consistent.

The implementation deliberately does not change statistics, persisted JSON, SAS/R
code generation, the global FilterEngine/WHERE parser, or AE modules. Snapshot files
remain runtime artifacts and are cleaned with result success/failure/cancellation,
stale/discarded results, and result close. Windows 11, real SAS execution, and
large-dataset performance acceptance remain pending.

## Rule-Based Table Drill-down execution consistency review

**Date:** 2026-12-12
**Status:** Review complete; implementation not started.

### Decision

Rule-Based Table requires a Rule-Based-specific semantic condition source shared by
calculation and Drill-down. The model must cover Dataset Filter, Row Filter,
treatment, same-universe denominator, nonmissing denominator, population
denominator, and Total without changing their existing business definitions.
`CategoricalQueryBuilder` remains a materialization layer, not a second source of
Rule-Based business conditions. Rule-Based must own this small model and must not
import AE/PROC MEANS condition modules or create a global universal AST.

The review also confirms that display encoding is a current runtime correctness
gap, not only a future risk. Viewer browsing can evaluate effective values from
`display_encoding_overrides`, while Rule-Based Engine, treatment resolution,
population calculations, and Drill-down currently read raw cached SQLite columns.
Controlled synthetic probes reproduced Dataset Filter and Row Filter mismatches;
the treatment probe showed raw treatment values in the Rule-Based cell map.

The approved implementation boundary is therefore two phases:

1. **Phase A — semantic condition consistency:** one Rule-Based condition source for
   Engine and Drill-down, with existing statistics and no encoding redesign.
2. **Phase B — effective-value execution consistency:** result-owned runtime
   source/population execution snapshots, effective filtering and treatment
   resolution, and effective-value materialization in selected Drill-down rows.

The Rule-Based result context owns the snapshots; individual cell conditions do
not. Source and population snapshots are separate and bound to their exact
DatasetHandles. Persisted Rule-Based configuration JSON v1, SAS/R code generation,
FilterEngine, statistics, and source raw caches remain unchanged.

### Why

The existing Engine and Drill-down paths independently assemble mostly equivalent
raw SQL conditions. This is a semantic-drift risk, especially for denominator
scope and treatment-level resolution. Separately, applying a Viewer display
encoding in the UI does not currently affect Rule-Based calculations or
Drill-down rows, so users can see a matching effective value while the table
calculates against the corrupted raw value.

The minimal safe design is a module-specific immutable semantic condition plus a
narrow execution adapter. It fixes the two correctness boundaries without
introducing a cross-module framework or changing confirmed clinical/statistical
contracts. Missing `USUBJID` remains a valid-data precondition for this scope,
not a new redesign target.

### Boundary

This entry records review and planning only. No production Python, tests,
configuration JSON, FilterEngine, DataStore, SAS/R generator, or Rule-Based
statistics were modified. The implementation must follow
`docs/plans/rule-based-drilldown-condition-consistency-plan.md`; deviations must
be recorded before scope is expanded.

### Contract refinement — 2026-12-12

The shared Rule-Based abstraction is now explicitly named `RuleBasedScope` and
contains only row-selection semantics: target dataset, compiled source/row
filters, optional treatment equality, and optional analysis nonmissingness. It
does not contain `output_mode` or any Records/Subjects/Denominator projection
choice.

`RuleBasedEngine` owns aggregation (`COUNT(DISTINCT USUBJID)`, treatment grouping,
Total, and percentages). Records and distinct Subjects remain downstream
projection/materialization choices owned by the Drill-down flow and
`CategoricalQueryBuilder`. This removes the remaining ambiguity without changing
the approved Phase A/Phase B architecture or the probe-backed encoding findings.

### Missing-treatment scope refinement — 2026-12-12

The finalized object is `RuleBasedScope`, not a generic condition object. Its
target-neutral filter field is `target_filter`: Dataset Filter for a source
target and Population Filter for a population target. Its `treatment_predicate`
has three explicit states: `None` for treatment-level resolution,
`Equals(VariableRef, value)` for a normal cell, and `Missing(VariableRef)` for
missing-treatment validation. Character blank/NULL and numeric NULL behavior is
rendered through the existing missing-value rules; `Equals(variable, None)` is
not a missingness contract.

The same scope and the same Phase B effective-value adapter are used for source
and population missing-treatment checks. Source and population snapshots remain
separate. Projection/materialization mode remains outside the scope, and Engine
aggregation remains separate from `RuleBasedScope`.

### Final no-restriction terminology — 2026-12-12

`RuleBasedScope.treatment_predicate=None` means **no treatment restriction**. It
is used by treatment-level resolution and by Total where the corresponding
scope must include all treatment values. It is not a state reserved only for
treatment-level resolution. Normal cells use `Equals`; missing-treatment checks
use explicit `Missing`.

### Implementation record — 2026-12-12

The approved Rule-Based Phase A / Phase B contract is implemented. `RuleBasedScope`
is now the shared row-selection source for Engine and Drill-down, including
explicit `Missing` treatment validation; `CategoricalQueryBuilder` remains only
the downstream records/subjects materializer. `RuleBasedExecutionSnapshot` is a
result-owned runtime overlay, with separate source and population instances,
and is applied to effective filters, treatment resolution, missing-treatment
checks, aggregation inputs, and selected Drill-down materialization.

This implementation does not change Rule-Based statistics, persisted JSON v1,
SAS/R generation, FilterEngine, raw SQLite caches, or source/population business
definitions. The snapshot lifecycle uses existing temporary-directory retention
and release paths; failure and cancellation cleanup are handled before a result
is published. Windows 11, real clinical-data, and large-dataset performance
acceptance remain unverified.

### Rule-Based Drill-down provenance — 2026-12-12

Rule-Based Drill-down WHERE/provenance is rendered from the same `RuleBasedScope`
used for source-row execution. The controller does not rebuild business
conditions for display, and Records versus Subjects remains a downstream
projection choice rather than scope state.

The Query Tab receives the human-readable scope through the existing
`set_materialized_where_description()` mechanism. It is read-only with Apply
disabled, because the Drill-down result has already been materialized from the
scope and recompiling the source scope against that result could remove rows or
reference columns that are not part of the materialized projection. Source and
population filters remain separate, and Total omits treatment equality as before.

This decision is limited to provenance display. It does not change Rule-Based
statistics, effective-value snapshots, persisted JSON v1, SAS/R generation,
FilterEngine, or generic Categorical semantics.

### Table Builder artifact contract implementation — 2026-12-12 luna5.6 high

The approved persistence boundary is now implemented for AE (including Worst
Grade), Rule-Based, and Categorical results. Shared artifact mechanics own
envelope validation, sibling-file naming, run/contract linkage, legacy-v1
assembly, and required-empty snapshot semantics. Builder modules continue to
own their business payloads; normal Python Engines remain outside the
artifact-assembly path and persist artifacts only after calculation.

This preserves the existing in-memory v1 contract for SAS/replay/validation
consumers while separating reusable config, concrete input metadata, and
runtime-resolved state on disk. No statistics, filter language, GUI, SAS/R
output, or deferred Builder was changed. Windows and real clinical-data
acceptance remain unverified.

### Implementation audit correction — 2026-12-12

The effective-value snapshot boundary now rejects an active snapshot when the
source cache lacks `display_encoding_overrides` or when an override references
an unknown target variable. This preserves the no-silent-fallback contract;
normal no-override runs remain unchanged. Focused and full regression results
were re-run after this correction.

### Rule-Based execution follow-up — 2026-12-12

The narrow post-implementation regression boundary now explicitly covers Row
Filter and Population Filter effective-value execution, snapshot identity
rejection, post-run override mutation, and retained-result behavior after source
replacement. Population execution snapshots are created only for population
denominator runs with active population encodings; a selected population tab
does not create one for same-universe or nonmissing denominators. Unused legacy
Engine missing helpers were removed while active effective-expression missing
semantics remain unchanged.

This follow-up does not modify Rule-Based Drill-down WHERE/provenance behavior,
statistics, persisted JSON, SAS/R generation, or generic Categorical semantics.

### Table Builder artifact persistence boundary — 2026-12-12

The first persistence-contract refactor batch will cover AE (including Worst
Grade), Rule-Based, and Categorical only. Each result will separate reusable
business configuration, concrete source/population input metadata, and
meaningful runtime-resolved snapshot state into sibling `*_config.json`,
`*_input.json`, and optional `*_snapshot.json` artifacts.

This is a persistence boundary, not a computation boundary. A neutral shared
bundle/assembly layer will validate artifact envelopes and reconstruct the
existing complete v1 runtime mapping before Python Engines or SAS Generators
consume it. Engines and Generators will not independently open three files, and
the shared layer will not become a universal business schema.

The split artifacts will share a stable `contract_id` and per-run `run_id`.
`DatasetHandle.configuration_path` remains the config locator. A compatibility
loader will continue reading existing mixed single-file v1 artifacts without
rewriting them. Explicit configured ordering remains config; only values
resolved from concrete runtime data move to snapshots. PROC MEANS, Baseline, and
Shift Table are deferred.

### Table Builder artifact contract refinement — 2026-12-12

The artifact split is a persistence boundary, not a Python computation
boundary. Normal AE, Rule-Based, and Categorical Engines continue to consume
typed Config objects and DatasetHandle instances directly, perform calculation
and runtime resolution, and then persist the separated artifacts. The shared
loader/assembler is used only by persisted-artifact consumers such as SAS/R
generation, replay, validation, and artifact readers; it is not inserted into
normal Engine execution.

For standard AE, `rows.include_any_ae` and `rows.any_ae_label` are reusable
business configuration and remain in `*_config.json`. `resolved_hierarchy` is
the runtime-derived hierarchy and belongs in `*_snapshot.json`. AE Worst Grade
keeps configured shell/grade definitions in config and only runtime-resolved
hierarchy/state in snapshot.

Snapshot presence is determined by the builder/run persistence contract, not
by collection length. A required snapshot is written even when its resolved
collection is empty; omission is allowed only when no runtime-derived snapshot
contract applies. The loader distinguishes valid empty, optional omitted,
missing required, and malformed/mismatched snapshot states.

### Table Builder artifact persistence correctness follow-up — 2026-12-13 luna5.6 high

Bundle writes use sibling staging plus rollback so a failed input/snapshot
write or final replacement cannot publish a partial bundle or destroy a
previous valid bundle. Input manifests explicitly bind `source` and
`population` roles; the compatibility loader adds those roles only for new
in-memory bundles derived from legacy v1 files. Source-only denominator modes
remain valid without a population manifest.

The shared artifact reader rejects duplicate JSON object keys. SAS generator
round-trip equivalence is covered for AE, AE Worst Grade, Rule-Based, and
Categorical. These changes are persistence and validation safeguards only; the
approved config/input/snapshot ownership and all calculation/code-generation
semantics remain unchanged.

### Table Builder rollback restoration hardening — 2026-12-13 luna5.6 high

Bundle rollback must not sacrifice the only remaining copy of a previous
artifact. Successful restoration consumes the backup; a failed restoration
retains the affected `.bak` recovery file and raises a clear artifact error
with the original commit failure chained as context. Cleanup remains limited
to files created by the bundle attempt.

### Remaining Table Builder artifact migration boundary — 2026-12-13 luna5.6 high

The remaining persistence migration is split into three independent phases:
ordinary PROC MEANS, Baseline Characteristics, and Shift Table. The frozen
shared artifact layer remains responsible for envelopes, linkage, roles,
transactional writes, and assembly mechanics; Builder-specific adapters own
the differences between their existing mixed v1 mappings.

Snapshot applicability is semantic rather than structural: ordinary PROC MEANS
and Shift have no persisted runtime-derived JSON state under the inspected
contracts, while a completed Baseline run persists `runtime_header_n` in a
required snapshot. Configured decimal inference and Shift ordering remain
config; concrete source/population metadata remains input. Python Engines stay
on typed Config + DatasetHandle execution, and persisted consumers receive the
same complete legacy-compatible mapping after assembly.

### Remaining migration contract refinements — 2026-12-13 luna5.6 high

The Baseline configuration builder may still use `runtime_header_n=None` for a
pre-run, in-memory generator contract. At the completed persisted-result
boundary, `None` is invalid, while `0` is a valid resolved header value that
must be present in the required snapshot. The shared artifact layer does not
infer completion from nullable values; the Baseline adapter/writer enforces
this distinction.

PROC MEANS artifact manifests may be richer than the old runtime input object.
Its adapter must strip persistence-only fields such as role or kind and
reconstruct the exact legacy mapping expected by existing generators and
consumers. This same persistence-versus-runtime boundary applies to the other
remaining Builders.

Shift retains the existing `population or source` fallback. Source and
population remain separate business roles even when both role entries identify
the same physical dataset; role identity is not a requirement for distinct
files.

### Remaining Table Builder artifact migration implementation — 2026-12-13 luna5.6 high

The approved persistence migration is now implemented for ordinary PROC MEANS,
Baseline Characteristics, and Shift Table. Each Builder keeps its existing
typed Engine execution contract while its persisted result is written through
the shared artifact bundle mechanics and reassembled for persisted consumers.

PROC MEANS persists config and input artifacts only: its decimal inference
policy remains reusable config, while resolved decimal bases remain result
SQLite state rather than an invented snapshot. Baseline persists config and
input plus a required snapshot containing the completed runtime `header_n`;
pre-run in-memory `None` remains valid, completed `0` is valid, and completed
`None` is rejected. Shift persists config and input only, while preserving
explicit source/population roles including the supported same-dataset
`population or source` fallback.

Builder-specific assembly restores the exact legacy runtime mapping expected by
existing SAS/R generators and consumers; persistence-only manifest fields do
not leak into that mapping. The implementation does not change calculation,
denominator, filter, drill-down, GUI, or generated-code semantics.

### Non-applicable snapshot cleanup — 2026-12-13 luna5.6 high

PROC MEANS and Shift Table have no snapshot contract. Their bundle commit now
retires only the matching stale `*_snapshot.json` sibling inside the same
transaction as config/input replacement. If the commit fails, the stale file
is restored through the existing rollback path; required-snapshot Builders are
not affected and unrelated directory files are untouched. This prevents a
reused result directory from combining a valid new no-snapshot bundle with an
old snapshot that would make loading fail.

## SAS-compatible regex WHERE V1 planning — 2026-12-14 luna5.6 high

**Status:** Plan only; implementation not started.

### Decision

Treat SAS `PRXMATCH` as the semantic baseline and make Viewer `RE`/`NOT RE`
syntax sugar for one canonical PRXMATCH representation. The plan introduces a
small PRX compatibility boundary rather than a second regex executor. It must
preserve pattern backslashes, validate a SAS-compatible whitelist, return
SAS-style numeric match positions, and reject dynamic PRX functions or
unverified Python-specific syntax.

The planned SQLite execution uses one registered UDF with bound pattern
parameters. Registration must cover every connection that executes a
`CompiledFilter`; display-encoding overlays and existing analysis execution
snapshots remain the effective-value source. SAS rendering emits canonical
`PRXMATCH()` and never the Viewer-only `RE` spelling. R generation must support
the node through a separately verified contract or reject it explicitly.

Copy SAS WHERE and Copy Viewer WHERE are separate planned UI actions. The SAS
copy is generated from the successfully applied canonical AST, while the
Viewer copy preserves applied source text. Materialized provenance remains
read-only and is not recompiled against result rows.

### Why

The current lexer consumes backslashes, the parser has no PRX literal model, and
the runtime's SQLite connections are distributed across DataStore, exports,
statistics, Builders, and Drill-downs. Implementing RE as a separate Python
regex path would create incompatible execution and code-generation semantics.
The compatibility profile, independent SAS differential program, and explicit
fixed-width/encoding gates prevent a locally passing regex from being presented
as SAS-compatible without evidence.

## SAS-compatible regex WHERE V1 plan refinement — 2026-12-14 luna5.6 high

The implementation plan now freezes the remaining correctness boundaries before
any production work begins. DatasetTab filter changes use explicit pending and
committed states: a candidate must pass its initial count/page query before it
can replace the prior filter, pages, column filters, analysis results, or
history. Later page/sort/find/export failures do not roll back committed state.

The V1 compatibility contract is an executable, versioned `SAS_PRX_V1` profile
with capability IDs and one validator shared by Viewer `RE`, native PRXMATCH,
and SAS rendering. Fixed-width character padding, missing-value distinctions,
Unicode/encoding behavior, and position units remain Phase 0 evidence gates;
unverified position-sensitive contexts are rejected. Query-local deadlines,
cancellation, typed timeout/error propagation, and a standalone synthetic SAS
differential program are required before release claims.

Copy SAS Expression/Statement is generated from committed manual AST plus a
structured `ColumnFilterSpec` adapter, not by reparsing display text. The
optional `WHERE ...;` wrapper is parser- and quote-aware and rejects arbitrary
or multiple statements; Copy Viewer WHERE remains presentation/history text.

## SAS-compatible regex WHERE V1 Phase 0 artifacts — 2026-12-14 luna5.6 high

Phase 0 now has a standalone Base SAS validation program at
`docs/validation/sas-prxmatch-v1-validation.sas`. It creates synthetic
SAS7BDAT/XPT fixtures, records SAS version/maintenance/session encoding, and
writes stable structured result and environment CSVs. The Python comparator at
`scripts/compare_sas_prxmatch_validation.py` compares SAS and Viewer output by
`(case_id, source_row_id, profile_version)` and writes independent mismatch
details.

Local pyreadstat/XPT fixture evidence is recorded but does not freeze SAS
compatibility policy: trailing padding is observed as trimmed in the local
fixtures, leading spaces/backslashes are preserved, and the XPT Latin-1 reader
exposes UTF-8 multibyte bytes as mojibake. The SAS7BDAT/XPT fixed-width,
missingness, Unicode, and PRXMATCH position decisions remain pending until the
target SAS program is run.

The priority execution-engine candidate is the third-party `regex` package,
subject to pinned-dependency, Windows/PyInstaller, timeout, cancellation, and
SAS differential evaluation. The planned query contract uses a query-local
monotonic deadline, per-match timeout bounded by remaining budget, a
cancellation event, and a secondary SQLite progress handler; this is a Phase 0
design decision, not production implementation.

## AE SOC/PT SAS code-generation clinical-style refactor plan — 2026-12-14 luna5.6 high

The approved planning boundary is a narrow Jinja2 SAS-generator refactor for
the standard AE SOC/PT Table. The Python AE calculation contract, persisted
configuration/artifacts, AST filter rendering, runtime treatment discovery,
distinct-subject denominators, Total recomputation, hierarchy sorting, missing
policies, and output column contract remain authoritative.

The generated program should become easier for a clinical SAS programmer to
review: concise header, meaningful section comments, explicit Any AE/SOC/PT
`COUNT(DISTINCT ...)` summaries, direct Any-AE row construction without
`dictionary.tables`, and fewer pass-through members where equivalence is
proven. `PROC TRANSPOSE` is a feasibility-gated option, not an unconditional
semantic change; dynamic treatment columns must be retained if it is the only
way to preserve the current `col1...colN` contract.

This decision does not authorize implementation. It deliberately excludes the
Python Engine, AE drill-down, Table Artifact persistence, AE Worst Grade, and
other Builder generators until a separate approval is given.

## AE SAS plan refinement — real differential acceptance and public transpose schema — 2026-12-14 luna5.6 high

The AE SAS readability plan has two distinct validation layers: generated-code
structural/regression tests, and a separate real-SAS differential execution
against the Python reference result. Generated source assertions alone must
not be described as statistical equivalence. The differential layer uses a
synthetic fixture covering duplicate records/subjects, independent filters,
both denominator modes, missing/Uncoded values, Total, zero denominators, and
SOC/PT alphabetical ties; it remains pending when no SAS runtime is available.

`PROC TRANSPOSE` remains feasibility-gated. If adopted, its final configured
output must preserve exactly `item` plus `col1...colN` (Total last) and must not
leak helper columns such as `_NAME_`, `row_order`, `trt_order`, `soc`, or `pt`.
If exact compatibility requires brittle post-processing, dynamic SQL widening
is retained instead.

## AE SOC/PT SAS clinical-style implementation — 2026-12-14 luna5.6 high

The approved AE SAS generator refactor is implemented within the existing
Jinja2 boundary. The template now uses concise clinical sections, direct Any AE
row construction, grouped distinct-subject summaries, and `PROC TRANSPOSE`
with an explicit final `keep item col:` public-schema gate. Canonical raw-value
variables and runtime treatment/hierarchy resolution remain intentionally in
place for correctness.

Automated structural/regression evidence passed, but no real SAS runtime was
available. Real SAS differential validation and statistical-equivalence claims
remain pending and are not implied by the Python test results.

The validation-only AE differential harness now prepares XPT inputs, Python
reference outputs, generated SAS programs, and a result/column-label comparator
for Same-universe N and Population N. It remains an evidence-generation tool,
not a production execution path; real SAS output is still required before
statistical equivalence is claimed. Treatment labels use explicit CATX spacing
to preserve the existing `Treatment n (%)` contract under SAS trimming rules.

## SAS PRXMATCH validation submission encoding fix — 2026-12-14 luna5.6 high

The standalone SAS validation source must remain ASCII-only so SAS Studio can
submit it in LATIN1 sessions. Multibyte test values are now represented by
explicit hex literals containing their UTF-8 bytes, while the program still
records the actual SAS session encoding and emits source hex for comparison.
This changes only validation-fixture construction; it does not decide the
final SAS character or position compatibility policy.

## SAS PRXMATCH validation DATALINES4 correction — 2026-12-15 luna5.6 high

The unsupported-pattern fixture contains an intentional semicolon inside the
`multiple_statement` data value. The standalone validator therefore uses
`DATALINES4` and a `;;;;` terminator for that block. This is a validation
program syntax correction only; it does not change the PRX compatibility
profile or production WHERE behavior.

## SAS PRXMATCH validation character-length compatibility — 2026-12-15 luna5.6 high

The standalone SAS validator uses `LENGTHC` for both emitted source-length
fields because the target SAS environment does not provide `LENGTHB`. This is
limited to the validation program and does not change production WHERE or
regex behavior.

## SAS PRXMATCH result profile key — 2026-12-16 luna5.6 high

The standalone SAS validator now emits `profile_version=V1` in
`sas_prxmatch_results.csv`. This makes the uploaded SAS result conform to the
stable comparison key `(case_id, source_row_id, profile_version)` used by the
independent comparator. Existing output files must be regenerated after this
change; the program does not modify previously uploaded CSV files.

The uploaded synthetic CSV was subsequently normalized in-repository by
prepending the fixed `profile_version=V1` value to its header and every data
row. This is a mechanical evidence-file correction; it does not change the
SAS-calculated fields.

## SAS-compatible PRXMATCH WHERE implementation boundary — 2026-12-16 undefined model high

The approved V1 implementation uses one canonical `PrxPattern`/PRXMATCH AST
for Viewer `RE`, `NOT RE`, and native literal `PRXMATCH`. A bounded third-party
`regex` runtime is used behind a compatibility whitelist and a per-match
timeout; all compiled-filter SQLite connections register the same UDF. The
DataStore display-encoding overlay is applied before matching so corrected
effective values are not bypassed. SAS rendering uses the canonical literal,
while R generation rejects PRXMATCH explicitly until a separate R contract is
approved.

Filter Apply and column-filter changes are transactional: a candidate is
queried first, and only a successful initial result commits the filter, AST,
chips, history, and analysis invalidation. Materialized analysis WHERE text is
provenance-only and is never recompiled against the result dataset. Local tests
are evidence for the implementation path only; SAS 9.4 differential execution,
Windows packaging, and large-cache performance remain pending external
validation.

## SAS PRXMATCH query-local deadline and cancellation — 2026-12-16 undefined model high

Regex candidate queries now use a connection-local `RegexQueryContext` when a
PRXMATCH filter is applied from the DatasetTab. The same context covers the
initial count and page query, combines a monotonic query deadline with the
bounded per-match timeout, and exposes worker cancellation through SQLite's
progress handler. SQLite's generic interruption/UDF error is mapped back to a
typed timeout or cancellation error at the DataStore boundary; no failure is
treated as zero matches. Ordinary non-regex queries do not install the
regex-specific progress handler.

## SAS PRXMATCH Phase 0 candidate comparison — 2026-12-16 gpt-6-sol unspecified

The uploaded LATIN1 SAS7BDAT fixture is the source of the candidate probe's
character values. The uploaded SAS CSV provides case metadata and remains the
reference for positions and Boolean results. Python `re` is used only for
this validation-only probe; selecting the production regex engine still
requires the planned compatibility, timeout, and packaging evaluation.
Unsupported-case CSV columns are shifted and are excluded from the candidate
comparison until corrected evidence exists. The 450 comparable valid cases
do not establish Viewer or UTF-8 compatibility.

## SAS PRXMATCH position comparison boundary — 2026-12-16 undefined model high

Until Phase 0 establishes the target SAS/Viewer position unit for non-ASCII
effective values, FilterEngine accepts only PRXMATCH comparisons that express
Boolean match semantics (`> 0`, `= 0`, and `!= 0`). Explicit position tests such
as `PRXMATCH(...) = 3` are rejected with a validation error. This is a narrow
compatibility guard, not a change to the SAS PRXMATCH return contract; the
release gate still requires real SAS differential evidence before advertising
position-sensitive non-ASCII comparisons.

## SAS PRXMATCH production-engine fixture comparison — 2026-12-16 undefined model high

The production `prx_compat` engine now has an explicit comparator mode for the
uploaded LATIN1 SAS7BDAT fixture. It matched all 450 comparable valid rows in
the existing SAS CSV; 120 unsupported rows remain excluded because the
uploaded unsupported-case metadata is column-shifted. This is local fixture
evidence only and does not replace a fresh SAS differential run or establish
UTF-8/non-ASCII position compatibility.

## SAS PRXMATCH local packaging and validation boundary — 2026-12-16 undefined model high

The macOS PyInstaller onedir smoke build confirms that the `regex` runtime and
native extension are collected by `SASDataViewer.spec`. This is packaging
evidence for the local platform only; Windows packaging and executable
acceptance remain separate gates. The full Viewer suite passes locally, but
the uploaded SAS fixture still contains shifted metadata for unsupported rows,
so only the 450 comparable valid rows are counted as local differential
evidence. A fresh SAS run with the corrected `DSD` validator is required before
claiming unsupported-case or target-session compatibility.

The query-context contract is currently implemented for interactive
DatasetTab candidate Apply, where count and first-page work share one deadline
and cancellation callback. Other long-running export/analysis paths continue
to receive bounded per-match execution but are not represented as having a
shared operation-level cancellation budget until that propagation is designed
and tested explicitly.

## SAS PRXMATCH query-context coverage extension — 2026-12-16 undefined model high

Regex-bearing DataStore operations now create a per-operation query context by
default, and DatasetTab workers pass a shared deadline/cancellation context to
pagination, Find, distinct values, navigation/comparison, statistics, CSV
export, and Excel estimate/export. Existing non-regex call signatures remain
compatible. Builder engines outside these paths still rely on per-match bounds
until an operation-specific cancellation budget is added and tested.

This entry supersedes the earlier narrower statement that export and analysis
paths had no operation-level context; the remaining exception is the Builder
engine boundary described above.

## SAS PRXMATCH Worker query-context propagation — 2026-12-16 undefined model high

Builder and analysis Workers bind one operation-local `RegexQueryContext` while
their callable runs. Source/read-only connections and Listing/result
connections opened through the shared SQLite access helpers inherit that
context, so PRXMATCH evaluation in Builder and Listing engines receives the
worker cancellation callback and operation deadline. The inherited connection
registration does not install a progress handler for ordinary Worker
connections; per-match checks provide the regex boundary, while DataStore's
explicit contexts retain progress-handler interruption where its candidate/page
contract requires it.

This closes the local Builder context-propagation gap without changing Engine
configuration contracts, filter semantics, or the external SAS/Windows
validation gates.

The UDF checks the inherited context before and after each bounded match, so a
match that returns at the deadline boundary cannot be accepted as a completed
operation.

## SAS PRXMATCH unsupported-probe row construction — 2026-12-16 undefined model high

The standalone SAS validator now creates its fixed unsupported-pattern rows
with explicit DATA step assignments instead of delimiter-based DATALINES4
input. This keeps embedded semicolons in the multiple-statement probe from
shifting error metadata into later CSV columns. This changes only validation
fixture construction; it does not change the Viewer regex contract or the
production WHERE engine.

## SAS PRXMATCH Windows CI packaging evidence — 2026-12-16 undefined model high

The Windows Packages workflow for commit `b08084c` completed successfully,
including Base/P21 packaging, bundle residue verification, checksums, and
artifact publication. This upgrades Windows packaging from unverified local
status to CI-build evidence. Manual Windows 11 launch/use acceptance remains
unverified, as does real SAS differential execution.

## SAS PRXMATCH corrected differential result — 2026-12-16 undefined model high

The uploaded `_new` SAS artifacts are authoritative for the refreshed Phase 0
run: SAS 9.4 M8 in a LATIN1 Linux session, with 570 rows (450 valid and 120
explicit unsupported). The production Viewer comparator, including the local
V1 rejection map for unsupported constructs, matched all 570 rows with zero
differences. This evidence is limited to the synthetic fixture and does not
extend to UTF-8, other SAS versions, clinical-scale performance, or manual
Windows launch acceptance.

## Regex Help panel boundary — 2026-12-16

The Regex Help feature is planned as UI-only documentation for the existing
`SAS_PRX_V1` contract. A compact DatasetTab `RE` button will route to one
reusable non-modal `Qt.Tool` panel owned by `MainWindow`; the panel has its own
bilingual content catalog, tab/language/geometry session state, and clipboard
copy behavior. Each copyable catalog entry stores one complete Viewer
expression as its source of truth, including `RE`/`NOT RE` and bare alternation
`|`. It must not call the parser, FilterEngine, DataStore, Workers, or query
path. Supported expressions are checked in tests through the existing parser
and `prx_compat` validator, rather than by introducing a second UI validator.

The repository has no global translation framework, so the plan deliberately
keeps language state local to the panel. The first panel instance always starts
in English, regardless of system locale; the user may switch to Chinese inside
the panel, and the selection lasts for that session only. A full restart resets
it to English. The RE button uses a fixed tooltip `Regex Help / 正则表达式帮助`;
panel language changes do not propagate to DatasetTab or MainWindow UI. The
single MainWindow-owned panel is a global toggle across every DatasetTab: any
button shows/raises/activates it when hidden and hides it when visible. No
DatasetTab source is tracked, and no persisted settings, WHERE mutation, Regex
profile change, or global translation refactor is part of this feature.

The approved panel is now implemented in the planned modules: the content
catalog remains the sole source of copyable expressions, and the panel remains
documentation-only. Automated focused, UI-smoke, Regex/WHERE regression, and
full-suite checks passed; Windows native drag/resize/DPI acceptance remains a
manual validation boundary and has not been claimed.

## Regex Help paired reference table — 2026-12-17

The Regex Help panel uses one always-visible paired row for each catalog
example: Purpose, complete Viewer RE, and the corresponding SAS PRXMATCH WHERE
expression. The SAS column is generated through the existing parser, AST
serializer, and SAS renderer, so the panel does not introduce a second
conversion or validation path. Each row has independent clipboard controls.

Rows expand in place to show teaching detail and synthetic selected /
not-selected values. Expansion is keyed by the catalog's stable row ID and is
session state: multiple rows may be open, section-level Expand all / Collapse
all is available, and language/tab/hide-show operations retain the state.
Highlighting is display-only; copy payloads remain the complete catalog
expressions and no WHERE or query state is changed. Windows native visual
drag/resize/DPI acceptance remains unrun.

## Copy SAS WHERE from DatasetTab — 2026-12-17

DatasetTab now exposes a small `Copy SAS` action beside Apply. The action
validates the current WHERE editor text through the existing FilterEngine/AST
path and SAS filter renderer, including the canonical `PRXMATCH(... ) > 0` /
`= 0` conversion for Regex `RE` / `NOT RE`. It writes only to the clipboard
and never changes the Viewer WHERE, applies a query, or starts a worker. It is
disabled for an empty editor and materialized read-only result tabs. Existing
Edit-menu copy actions continue to use the committed filter AST.

The compact RE help button uses the same blue primary visual treatment as
Apply, while remaining in the WHERE header and retaining the fixed bilingual
tooltip and global panel-toggle behavior.

## SAS WHERE character-function framework — 2026-12-17 undefined model high

The WHERE implementation now uses one `SAS_WHERE_FUNCTION_V1` registry and one
SQLite registration entry point for the existing functions plus the local
candidate runtime for `STRIP`, `SUBSTR`, `SCAN`, `COUNTW`, and `COMPRESS`.
Omitted positional arguments are represented by a dedicated AST operand and are
kept distinct from explicit empty strings, missing values, and SQLite `NULL`.
The SAS renderer preserves those argument slots, while the R generator rejects
new functions without an established R mapping instead of silently changing the
filter.

This is an execution/framework change only: Regex V1, statistics, Builder
business semantics, and persisted legacy AST shapes remain unchanged. Local
Python/SQLite and Viewer regression evidence is complete, but the new function
compatibility profile is not frozen until the standalone synthetic program is
executed in the target Base SAS version/maintenance/session encoding and its
CSV is compared independently. Real SAS differential validation therefore
remains an explicit external gate.

## SAS WHERE character-function uploaded artifact review — 2026-12-18 undefined model high

The uploaded SAS 9.4 M8 / LATIN1 environment metadata was recorded, but the
associated character-function artifacts do not satisfy the frozen differential
contract. The result CSV has 96 rows but omits the required `source_row_id`
stable key, and its character/numeric result columns retain values from the
previous case. The SAS7BDAT uses `src_row_id`, while the XPT is only 720 bytes
and cannot be opened by either `pyreadstat` or the Viewer XPT reader. The SAS
log's partial-XPT error is therefore confirmed by independent reader checks.

The validation-only SAS program was corrected to clear typed result columns
before every case and to emit an XPORT V5-safe `ROW_ID` only in the XPT copy;
SAS7BDAT and CSV continue to use `SOURCE_ROW_ID`. The probe does not infer IDs
or accept the manually shortened `src_row_id` alias. Phase 5 differential
validation and compatibility-profile freeze remain blocked until the current
program is rerun and all four valid artifacts are uploaded. No production WHERE
runtime semantics were changed by this correction.

## SAS WHERE character-function second upload review — 2026-12-18 undefined model high

The second upload fixes the artifact transport boundary: `source_row_id` is
present in the CSV and SAS7BDAT, the XPT contains the eight-character-safe
`ROW_ID`, and both local readers open it successfully. It is still not a clean
run of the current validator because typed result columns retain previous-case
values, creating 56 false comparison differences.

The remaining diagnostic differences exposed two implementation corrections:
the Viewer probe must restore declared SAS fixed-width character padding before
execution, and an omitted SCAN/COUNTW charlist with a modifier must not activate
the platform default delimiter list. Both corrections are now implemented.
The validator also emits a fixed-width `result_character_hex` field so CSV
serialization cannot erase meaningful character padding. The second upload was
generated before these corrections; compatibility-profile freeze remains
blocked until it is rerun with the current validator.

## SAS WHERE fixed-width function runtime correction — 2026-12-18 undefined model high

The second upload exposed a validation-boundary issue: pyreadstat-trimmed
character values cannot be used as the execution input for SAS fixed-width
functions. The approved correction is narrow and centralized. The production
FilterEngine restores declared character width before evaluating the five V1
character functions through `sas_fixed_character`; it does not copy complete
datasets or alter ordinary column storage. SCAN/COUNTW with an omitted
charlist and modifiers use no implicit default delimiters, matching the SAS
function contract.

The validation probe pads fixture inputs before execution, and both the SAS
program and probe expose `result_character_hex` so trailing blanks remain
observable. The SAS case matrix clears typed result fields before each output.
These corrections are locally tested, but the external SAS differential gate
remains open until the updated program is executed and its four artifacts are
uploaded.

## SAS WHERE function correction verification — 2026-12-18 undefined model high

The corrected local implementation passes **675 tests with 2 skipped**, plus
changed-file Ruff, format, compileall, and `git diff --check`. This is local
evidence only. The latest uploaded CSV still predates `result_character_hex`
and therefore cannot close the real-SAS differential gate. A clean SAS rerun
using the current validation program remains required before freezing the V1
compatibility profile.

## SAS WHERE character-function compatibility profile frozen — 2026-12-18 undefined model high

The clean SAS upload at `origin/main` commit `7fbdf1b` supplies the required
independent evidence. The environment is SAS 9.4 M8 (`9.04.01M8P022223`,
maintenance `9.04.01M8P02222023`) with `latin1` session encoding. The results
CSV has 96 rows and `result_character_hex`; both the SAS7BDAT and XPT fixtures
open successfully.

Using the production Viewer probe and independent comparator, both fixture
formats produce **96/96 rows with 0 differences**. The q-modifier behavior was
corrected to preserve quotation marks, while the raw fixed-width result remains
independently checked through the hex column. The V1 compatibility profile is
therefore frozen for this SAS 9.4 M8 / LATIN1 fixture and the validated
`STRIP`, `SUBSTR`, `SCAN`, `COUNTW`, and `COMPRESS` signatures/modifiers. No
claim is made for untested SAS versions or encodings.

## SAS WHERE V1 release-gate audit — 2026-12-18 undefined model high

The current Regex/WHERE implementation was rechecked against its remaining
acceptance gates. Focused Regex/reader/SQLite/DataStore/UI tests pass (68),
Windows bundle verification tests pass (10), and the full Viewer suite passes
with 675 tests and 2 skips. A production-path synthetic SQLite benchmark
reported 224,104 rows/s at 100,000 rows and 222,744 rows/s at 1,000,000 rows
for a non-matching PRXMATCH predicate.

The benchmark is local synthetic evidence only. UTF-8/other-encoding SAS
differential results, representative clinical-cache performance, and manual
Windows 11 launch remain release-gate items; the existing SAS 9.4 M8 / LATIN1
profile and Windows CI packaging evidence are not generalized beyond their
tested environments.

## SAS WHERE V1 representative cache benchmark — 2026-12-18 undefined model high

The release-gate audit additionally exercised the production cache path with
the repository ETFL fixture `validation_data/etfl/adam/ars-vs-t01/advs.xpt`.
`SasDatasetReader` created a complete temporary SQLite cache for 32,139 rows;
`FilterEngine` compiled `PARAMCD RE '(?i)bp'` and the registered PRXMATCH UDF
returned 17,777 matches in 0.146 seconds (about 220,796 rows/second), after a
0.509-second cache load. This is evidence for a representative real Viewer
cache, not a guarantee for every clinical dataset or a customer-scale latency
SLA. UTF-8/other-encoding SAS differential evidence and manual Windows 11
interactive acceptance remain external gates.

## SAS WHERE V1 second ETFL cache data point — 2026-12-18 undefined model high

The production cache benchmark was repeated with
`validation_data/etfl/adam/ars-lb-t01/adlb.xpt` (37,132 rows). The complete
cache handled `PARAMCD RE '(?i)alt'` in 0.165 seconds with 2,058 matches
(approximately 224,949 rows/second). Together with the ADVS result recorded
above, this is a two-domain local baseline rather than a production-scale SLA.

## SAS WHERE V1 consolidated Phase 0 state — 2026-12-18 undefined model high

The current approved evidence is limited to the uploaded SAS 9.4 M8 LATIN1
run: the complete 570-row matrix has zero differences, including 450 valid and
120 explicitly unsupported rows. Two repository ETFL XPT datasets have also
been copied into real Viewer caches and queried through the production
PRXMATCH UDF. This supports the local implementation and cache baseline, but
does not generalize to UTF-8/other SAS encodings or manual Windows 11
interaction. Those remain open release gates until their own evidence is
uploaded and independently compared.

## SAS WHERE V1 final local consumer audit — 2026-12-18 undefined model high

The SQLite connection inventory found no new Regex execution bypass. Compiled
WHERE consumers use the shared registered connection helpers; direct
connections are limited to result metadata lookups or writers. The full
Viewer suite was rerun with **675 passed and 2 skipped**. This confirms the
local checkout only and leaves SAS UTF-8/other-encoding and manual Windows 11
acceptance as external gates.

## SAS WHERE V1 acceptance-criteria status audit — 2026-12-18 undefined model high

Section 17 of the implementation plan is now annotated criterion by criterion.
The focused Regex/reader/SQLite/DataStore/UI set passed 68 tests, the complete
Viewer suite passed 675 tests with 2 skips, and the current 570-row LATIN1
production-engine comparison remains 0 differences. Ruff check and compileall
passed; the relevant 18 Regex implementation/test files are formatted. The
repository-wide Ruff format check still reports 24 unrelated pre-existing
files, so the final formatting criterion is explicitly `PARTIAL`, not PASS.
UTF-8/other-encoding SAS evidence and manual Windows 11 acceptance remain
pending.

The same audit found that the broad Builder/Drill-down regression criterion is
not yet fully evidenced: generic routes and selected Listing/PROC MEANS/
Rule-Based paths have direct Regex coverage, while AE/Worst Grade, Baseline,
Shift, Change, and Efficacy still need dedicated route tests. The plan marks
that criterion `PARTIAL` rather than inferring coverage from the green full
suite.

## SAS WHERE V1 Builder route coverage promoted — 2026-12-18 undefined model high

Added `tests/test_regex_builder_routes.py` with independent production-Engine
route checks for AE, AE Worst Grade, Baseline Characteristics, Shift Table,
Change from Baseline, Efficacy Continuous, and Efficacy Categorical. Each test
compiles a Regex filter through `FilterEngine`, runs the real Builder Engine,
and asserts the filtered result rather than treating the full-suite result as
a proxy. The focused module passes 6 tests, so Section 17's Builder/Drill-down
criterion is now **PASS**. This does not change the remaining SAS
UTF-8/other-encoding or manual Windows acceptance gates.

The PASS combines two separate evidence layers: the existing Builder-specific
Drill-down tests remain green, and the new six tests prove Regex execution
through each production Builder Engine. Engine-only results are not used as a
substitute for Drill-down coverage.

## Regex Help reviewed manual synchronization — 2026-12-18 undefined model high

The four-tab Regex Help catalog was synchronized with the reviewed Notion
manual. Copyable examples now use the neutral `VARIABLE` placeholder, the
reviewed case-sensitivity patterns and teaching values are preserved, and the
Quick Start, Common Examples, Syntax, and Modifiers wording matches the latest
review decisions. Duplicate expressions that intentionally use different
teaching values keep tab-specific overrides.

This is a documentation/catalog change only. The WHERE parser, Regex V1
matcher, SAS PRXMATCH renderer, and runtime Regex behavior were not changed.

## Regex Help row click and syntax teaching clarification — 2026-12-22

[2026-12-22 gpt-6-sol undefined reasoning level] The Chevron and other
clickable example labels handle a left-click once and stop its propagation to
the parent row. This preserves the approved row-level expansion interaction
while avoiding a double toggle. The help catalog explains the existing V1
meaning of optional characters, full-value anchors, and a negated character
set. These are UI and teaching-content corrections, not Regex language changes.
Native Windows interaction remains for user confirmation.

## Core Viewer edition planning — 2026-12-22

[2026-12-22 gpt-6.1-sol high] Planned a separate Core distribution in
`docs/plans/core-viewer-edition-plan.md`. The user confirmed retaining Dataset
Compare, Merge, row comparison, and every existing WHERE capability, while
removing PROC MEANS (Simple), all Builders, Listing/Gallery, table generators,
and sidecars. Existing Base/P21 distributions remain available. Core requires
import and bundle isolation as well as UI composition changes, particularly
for the shared analysis panel and SAS filter-renderer package initializers.
This is a plan only; implementation and Windows packaging remain pending.

## Core bootstrap and isolation review — 2026-12-22

[2026-12-22 gpt-6.1-sol high] Refined the plan after confirming app's eager
MainWindow import and unconditional CopyTableView context actions. Capabilities
are immutable composition inputs, selected before lazy UI imports and passed
to child widgets. Phase 1 now includes proving isolated Core window
construction. Runtime import denial and frozen archive/resource denial are
separate gates. Row comparison reuses its existing DataStore calculation and
shared presentation; the simple-statistics vertical slice is excluded. This
is a planning decision only, with no production changes or validation claims.

## Core Phase 1 bootstrap implementation — 2026-12-22

[2026-12-22 gpt-6.1-sol high] Began the approved Core implementation without
changing the existing Base/P21 business contracts. The application entry point
now selects an immutable capability value before importing the MainWindow graph;
Core construction uses explicit capability propagation and lazy public exports.
The Core window omits removed actions in both DatasetTab and CopyTableView
context-menu construction, while row-comparison calculation remains in
`DataStore.compare_view_rows` and only its presentation is separated.

The independent Core bootstrap/window-construction tests passed, as did the
affected Base/P21, WHERE, Regex Help, workspace, and UI regressions. Frozen
archive/resource isolation, complete lifecycle coverage, Windows packaging, and
manual acceptance are still pending.

## Core Phase 2/3 lifecycle and packaging implementation — 2026-12-22

[2026-12-22 gpt-6.1-sol high] Continued the approved Core plan. Removed-feature
host routes now reject explicitly when called under Core; they do not import a
dummy analysis controller. Core reload/close and delayed cleanup remain on the
shared lifecycle, and row comparison uses the extracted presentation panel with
the existing DataStore calculation.

The first Core package contract is now represented by an independent requirements
set, onedir spec, PowerShell build script, and GitHub workflow triggered by the
same `main` push boundary as Base/P21 while retaining `workflow_dispatch` for
manual reruns. The bundle verifier checks both denied resources and embedded
PyInstaller PYZ/CArchive module names. Jinja2, statsmodels, table implementations,
and P21 are excluded from the Core spec; the shared SAS filter renderer remains
allowed. This does not change the existing Base/P21 spec or push workflow.

Status: lifecycle and local packaging checks passed. Windows build/frozen smoke
and no-Python Windows manual acceptance are still pending evidence.

## Core implementation verification — 2026-12-22

[2026-12-22 gpt-6.1-sol high] Local verification completed: 18 focused Core and
packaging tests passed; the full Viewer suite passed 696 tests with 2 skips;
Ruff, changed-file format, compileall, `git diff --check`, and Core directory/ZIP
isolation checks passed. The local PyInstaller build was macOS-only. Windows
build/frozen smoke and Windows 11 no-Python manual acceptance remain external
validation gates.

## Core workflow trigger refinement — 2026-12-22

[2026-12-22 gpt-6.1-sol high] Core packaging now runs automatically on pushes to
`main`, in parallel with Base/P21, while retaining `workflow_dispatch` for
manual reruns. The Core artifact remains separate and does not create automatic
release tags.

## Regex Help example review and whitespace display — 2026-12-23

[2026-12-23 gpt-6.1-sol high] The approved review is implemented within Regex
Help content and presentation. Teaching values use quoted, escaped strings so
empty values, spaces, trailing spaces, control characters, and literal
backslashes are distinguishable. Display escaping is applied only while
building the help labels; source values and expression copy payloads remain
unchanged. Empty collections use `—`; an actual empty string uses `""`.

The guide now distinguishes substring/word-boundary matching, Week format,
unsigned decimals, default dot/newline behavior, and the preceding-position
constraint in `\Bpain`. `$` descriptions acknowledge the existing final-newline
behavior instead of promising strict end-of-string matching. All 62 ordered
expression payloads are unchanged. Runtime Regex/SAS logic is outside this
change. Native Windows appearance and fresh real-SAS execution remain untested.

## Core user guide outline — 2026-12-27

[2026-12-27 gpt-6.1-sol high] Plan only; not implemented. The Core user guide will use a task-based Chinese structure with actual English UI labels. WHERE and filtering are the primary teaching areas; Regex in WHERE receives its own chapter, separate from basic WHERE, character functions and column filters. The outline is recorded in `docs/plans/core-viewer-user-guide-outline.md` for user approval before prose or screenshots are authored. Feature claims must follow current Core capabilities and source behavior; Compare/Merge input scope, applied filters versus editor drafts, and the retained SAS WHERE Copy renderer require explicit coverage. No application, parser, runtime, test or packaging behavior changes in this documentation task.

[2026-12-27 gpt-6.1-sol high] Outline refinement only: WHERE documentation must inventory the actual parser/compiler syntax and all ten registered functions, plus the special MISSING predicate, then teach usage and restrictions for each. Added a source-derived coverage baseline rather than relying on a generic SAS tutorial. Regex remains a separate chapter. Guide prose remains subject to outline approval.

[2026-12-27 gpt-6.1-sol high] Scope correction: the user guide outline now covers only usable Core features. Removed the other-edition comparison and non-Core feature list from the outline. Earlier references to documenting edition boundaries do not authorize those sections in this guide. Prose remains pending outline approval.

[2026-12-27 gpt-6.1-sol high] Naming refinement: use “SASDataViewer User Guide” throughout user-facing documentation without edition branding. The agreed feature scope is unchanged. The current outline is now `docs/plans/viewer-user-guide-outline.md`, superseding the outline path named in the earlier entries; the planned body is `docs/viewer-user-guide.md`.

[2026-12-28 GPT-6 high] Outline refinement only: remove the introductory “认识 SASDataViewer” and “十分钟快速上手” chapters at the user's request. The remaining 16 chapters are renumbered, with WHERE, filtering and standalone Regex coverage unchanged. Guide prose and screenshots remain pending outline approval; no application or test behavior changes.

[2026-12-28 GPT-6 high] User approved writing the full SASDataViewer guide from the 16-chapter outline. The new `docs/viewer-user-guide.md` follows the current Viewer menus and source behavior, with WHERE, functions, Regex, column filtering, draft/applied state and SAS Copy as the main teaching sections. Compare and Merge input scope is documented separately from result filtering. The guide uses synthetic examples and explicitly leaves Windows package appearance and new real-SAS execution unclaimed. This decision affects documentation only; no application behavior or test contract changed.

[2026-12-28 gpt-6-sol unspecified] The user clarified that “help” means the application's Help menu. Keep the guide at `docs/viewer-user-guide.md`, add an in-app Core Help menu reader with chapter navigation, and bundle that Markdown in the Core package. The guide remains scoped to available Viewer functions. The Base menu and Viewer execution contracts are unchanged.

## Release package naming refinement — 2026-12-29

[2026-12-29 gpt-6-sol unspecified] The user-facing full Viewer package that
contains Table Builder is now named **Standard** and is published as
`SASDataViewer-Standard-Windows-x64.zip`. The existing P21 package name remains
`SASDataViewer-P21-Windows-x64.zip`. The standalone reduced Viewer package is
now user-facing **Base** and is published as
`SASDataViewer-Base-Windows-x64.zip`; internal capability and source identifiers
remain `core` to avoid changing runtime contracts. The automatic prerelease
workflow builds and publishes all three packages, while the standalone Base
workflow remains available through manual dispatch.

