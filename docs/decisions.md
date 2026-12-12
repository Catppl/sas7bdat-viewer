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

验证依据为 focused tests、558 项 Qt offscreen full regression、Ruff check、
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
