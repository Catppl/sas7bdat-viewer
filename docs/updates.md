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
