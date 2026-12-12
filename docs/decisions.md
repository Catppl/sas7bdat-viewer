# Project Decisions

本文档记录影响项目架构、业务 contract、用户行为或交付方式的决定。它记录“为什么这样做”，不替代具体施工计划，也不代表计划中的代码已经实施。

## AE Drill-down condition source unification

**Date:** 2026-12-12
**Status:** Approved for planning; implementation not started.

### Decision

AE Table Drill-down 后续统一使用一个条件 AST/表达式树作为唯一业务条件来源，并由不同 renderer 分别生成：

```text
AE Cell / Drilldown Context
        ↓
统一 Condition AST
        ├── SQLite Renderer → SQL + parameters
        ├── Display Renderer → 用户可读 WHERE
        └── SAS Renderer → SAS WHERE / SAS 条件表达式
```

`build_cell_filter()` 和 `build_cell_where_text()` 保留为兼容入口，但不再分别维护业务条件；两者都必须委托给同一个 condition builder。

### Why

当前实际查询使用 `build_cell_filter()`，Query Tab 的 WHERE 展示使用 `build_cell_where_text()`。两者现在逻辑一致，但属于并行实现。后续只修改其中一套时，可能出现实际筛选条件已经改变，而界面显示或未来 SAS 代码没有同步的风险。

统一条件来源可以让 Python 查询、用户可读 WHERE、未来 SAS code generation 使用相同的业务语义，并让测试直接验证多个 renderer 的一致性。

### Required semantic coverage

统一条件对象必须覆盖：

* Dataset Filter 与 Population Filter；
* `USUBJID` 非缺失；
* Treatment 条件；
* SOC/PT 条件；
* `Uncoded` 的 missing-or-literal 逻辑；
* denominator 与 numerator 的不同条件范围；
* Worst Grade 的派生 subject-scope 条件。

### Boundary

本决定只批准下一阶段的设计和实施方向。本次不修改 AE Engine、Drill-down、Controller、SAS Generator 或 JSON contract。实现必须先遵守对应施工计划，并在 `docs/updates.md` 中记录实际完成状态。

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

## AE Drill-down implementation boundary amendment

**Date:** 2026-12-12
**Status:** Approved for planning; implementation not started.

### Decision

The next AE Drill-down phase is a targeted semantic de-duplication refactor. It
must reuse the existing compiled `FilterEngine` results as opaque `SourceFilter`
leaves, build one immutable condition object per Controller action, and render that
object to SQLite and Display outputs. Phase 1 must not change the global filter
engine, persisted configuration contract, or SAS Generator.

Worst Grade derived subject selection remains a runtime resolver concern. The AST
may contain only a resolver specification and hierarchy eligibility semantics, never
patient-level subject identifiers.

### Why

The risk being addressed is semantic drift between actual query filtering and
displayed WHERE provenance. Reusing the existing compiled filters avoids creating a
second global WHERE implementation, while the one-build-per-click rule guarantees
that SQLite execution and display rendering share the same AE business composition.
Keeping SAS and persisted JSON outside Phase 1 limits the change to the approved
runtime drill-down boundary and protects existing code generation behavior.
