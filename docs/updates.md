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
