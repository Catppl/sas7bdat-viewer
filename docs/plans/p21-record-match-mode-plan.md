# P21 Issue Explorer — Record Match Mode 更新计划

状态：已更新为共享值搜索合同并通过本机回归；干净 Windows 实机验收待完成

日期：2026-11-09

适用范围：P21 Issue Explorer side-car 及其现有 SAS Viewer adapter

## 1. 目标

在现有 `Value Match` 之外保留可选的 `Record Match` 模式。

两种模式都必须使用同一套条件定位当前数据：

```text
P21 Dataset + P21 Variables + P21 Values
            ↓
当前 domain 中满足条件的所有 records
```

P21 `Record` 只作为报告参考信息，不参与当前数据定位，也不映射为 `_source_row`。

现有匹配逻辑继续保留，并明确命名为 `Value Match`。本次更新不改变 Value Match 的 exact、review、宽松字符比较、SEQ 排除、计数和不去重合同；Record Match 复用同一核心逻辑。

## 2. 已确认的技术基础

- SAS Viewer 在读取 SAS 数据时，为原始记录按文件顺序生成连续、唯一、从 1 开始的内部 `_source_row`。
- P21 snapshot 已包含 `_source_row`、当前 domain、总行数和 source fingerprint。
- P21 Result View 和 Domain Excel export 已能根据明确的 `_source_row` 列表回读当前数据。
- 因此 Record Match 不需要在 Viewer 核心增加 P21 业务逻辑；side-car 继续用共享的 Dataset + Variables + Values matcher 产生候选 `_source_row`。

注意：Record 字段不用于当前数据定位；如果用户需要确认 P21 原始行号，只能把它作为参考信息与当前结果人工核对。

## 3. 两种模式的产品合同

| 项目 | Value Match | Record Match |
|---|---|---|
| 定位依据 | Dataset + Variables + Values | Dataset + Variables + Values |
| SEQ | 按现有合同排除 | 不参与 |
| Variables / Values | 用于 exact/review 匹配 | 用于 exact/review 匹配 |
| 成功结果 | Exact 或 Review candidates | Exact 或 Review candidates |
| 黄色 Review | 保留现有逻辑 | 保留现有逻辑 |
| 找不到 | `Not Found in Current Data` | `Not Found in Current Data` |
| 无法计算 | 缺变量、对齐失败等 | 缺变量、对齐失败等 |
| 当前记录定位 | 匹配出的 `_source_row` | 匹配出的 `_source_row` |

模式按当前 Explorer 会话统一生效：Rule ID Check、Issue Check、打开 SAS Viewer 结果和 Domain Excel export 必须使用同一个当前模式。

## 4. Record Match 详细规则

### 4.1 前置校验

对每条 eligible issue 按共享匹配合同处理：

1. P21 `Dataset` 必须与当前 snapshot domain 一致，比较时忽略大小写。
2. Variables 与 Values 按现有对齐、当前数据类型和缺失值规则处理。
3. `SEQ` 和跨域变量按现有合同排除。
4. P21 `Record` 不做格式校验，也不参与定位。

### 4.2 匹配结果

Record Match 直接复用 Value Match 的 exact、review、not found 和 cannot evaluate 结果；唯一差别是结果中的 `match_mode` 标记为 `Record Match`，方便用户比较两种模式的结果。

### 4.3 重复与计数

- 一条 issue 可以产生多个 current candidates。
- 如果多条 P21 issue 指向同一个 Record，仍按 issue/candidate 关系全部保留，不去重。
- Rule ID Check 的 Current Match Count、P21 Result View 和 Excel export 使用完全一致的不去重口径。
- Record Match 下 Review Issue Count 和 Current Review Record Count 与 Value Match 使用相同规则。

## 5. 界面更新

### 5.1 顶部共享控件

在 Domain 与 Rule ID 控件附近增加 `Match Mode`：

- `Value Match`
- `Record Match`

推荐 `Value Match` 为默认值，避免用户在数据已更新或重排时误用 Record。

切换模式后：

1. 取消尚未完成的旧模式后台任务；
2. 清空旧模式详情和选中 candidate；
3. 使用新模式重新匹配当前 Rule ID；
4. Excel 导出也随当前模式切换；
5. 禁止旧任务完成后覆盖新模式结果。

### 5.2 Record Match 说明

选择 Record Match 时，在顶部显示持续可见的浅黄色说明：

> Record Match uses Dataset + Variables + Values to find current records. P21 Record is retained as reference information only.

提示不是一次性弹窗，避免用户切换 report 或 domain 后忘记当前前提。

### 5.3 Issue Check 详情

Record Match 下详情重点显示：

- P21 Record；
- 所有按 Dataset + Variables + Values 找到的 Current Source Rows；
- Match Result；
- Reason；
- 原始 Variables / Values（当前数据搜索条件）。

界面显示根据 P21 Variables/Values 生成的 Expected WHERE 和 Applied WHERE：

```text
P21 Record (reference only): 104
Selection method: Dataset + Variables + Values
Applied WHERE: <generated from the matched candidate(s)>
```

打开结果时继续使用现有 materialized source-row selection，并把 Applied WHERE 放入 SAS Viewer 的 WHERE 输入框。

## 6. 架构设计

### 6.1 side-car 匹配层

新增：

- `MatchMode`：`VALUE` / `RECORD`；
- 独立的 `RecordMatcher`；
- 小型 matcher dispatcher，根据 mode 调用现有 `IssueMatcher` 或新 `RecordMatcher`。

不建议在现有 `IssueMatcher.match()` 内堆叠大量 mode 分支。两个 matcher 共享 `IssueMatchResult`、`CandidateMatch`、Rule summary 和结果请求模型，从而保持 UI 和导出合同一致。

`RecordMatcher` 复用 `IssueMatcher` 的 Dataset + Variables + Values 扫描，不按 P21 Record 定点查询。

### 6.2 Snapshot 与 Viewer adapter

- Dataset Snapshot schema v1 已具备 Record Match 所需字段，原则上不升级 schema。
- side-car snapshot reader 不增加 Record 定点查询；继续按 P21 eligible local variables 读取当前数据。
- Record Match 的 Variables/Values 参与当前数据匹配和 WHERE 生成，P21 Record 只用于展示。
- Viewer 不解析 P21 Record，也不决定匹配状态；它继续只负责生成 snapshot、构建结果视图和导出 Excel。

### 6.3 缓存与并发

缓存键必须增加 `match_mode`，并升级 matcher version，防止相同 report/domain/rule/source 在两种模式间误复用。

后台任务携带不可变的 mode；任务完成时同时校验：

- 当前 report generation；
- 当前 domain；
- 当前 Rule ID；
- 当前 match mode；
- 当前 source fingerprint。

任何一项已经变化，结果都不得写回界面或用于导出。

### 6.4 结果视图与 Excel 导出

- 单条 issue 和整组 Rule 继续传递明确的 `source_rows`。
- Rule 结果保持 P21 issue/candidate 顺序，不去重。
- Domain Excel export 按当前模式重新匹配或复用同模式缓存。
- `Export Info` 增加 `Match Mode`。
- Record Match 导出的 matched rows 按共享 matcher 保留 Exact/Review 状态。
- source fingerprint 的过期检查继续保留，数据 Reload 后旧 Record 结果不得用于新数据。

## 7. 预计修改范围

### side-car

- `models/match.py`：增加 MatchMode 或相邻独立 model。
- `matching/record_matcher.py`：实现 Record 定点匹配。
- `matching/matcher.py`：保留现有 Value Match，不改变其合同。
- `matching/cache.py`：缓存键纳入 match mode。
- `integration/snapshot_reader.py`：继续使用现有按变量读取能力，不增加 Record 定点读取。
- `ui/explorer_page.py`：模式选择、任务隔离、cache/export mode 传递。
- `ui/issue_detail.py`：统一候选详情和 WHERE 展示，保留 P21 Record 参考字段。
- `models/view_request.py`：携带 mode/selection description，保持 materialized selection。

### SAS Viewer adapter

- 原则上不改 snapshot schema。
- Excel export spec/info 增加 match mode 元数据。
- 如 IPC payload 需要显式声明 mode，只增加可验证字段，不把匹配逻辑移入 Viewer。

### 文档

施工时同步更新：

- `p21-issue-explorer-requirements.md`
- `p21-issue-matching-spec.md`
- `p21-issue-explorer-design.md`
- `p21-issue-explorer-implementation-plan.md`

## 8. 分阶段施工计划

### RM0 — 合同固化与测试样本

- 将本计划中已确认选项写入四份主文档。
- 增加含首条、末条、越界、非法 Record 和重复 Record 引用的合成 fixture。
- 固定 Record 与 `_source_row` 直接 1:1、无偏移的合同。

验收：文档与 fixture 能完整表达两种模式，不含真实临床数据。

### RM1 — 共享条件匹配

- 实现 RecordMatcher 对 IssueMatcher 的共享条件适配。
- 覆盖 Record 变化不影响结果、Dataset + Variables + Values 命中、Not Found、domain mismatch 和取消任务等单元测试。
- 保持现有 Value Match 测试不变并全部通过。

验收：无需 Qt、无需 Viewer 即可验证两种模式对同一 issue 产生相同 candidate/status，仅 mode 标记不同。

### RM2 — UI、缓存和后台任务

- 增加 Match Mode 控件和持续风险提示。
- 模式进入 Rule match、Domain export、cache key 和 stale-result guard。
- Issue Check 显示 P21 Record 参考字段和共享 WHERE；Rule ID Check 复用现有汇总。

验收：快速切换模式、Rule 和 domain 时不会混入旧结果；两种模式的 candidate/status 与共享条件一致。

### RM3 — Result View 与 Excel export

- 单 issue、Rule 全部结果和 Domain Excel export 使用当前模式的 source rows。
- Export Info 写入 Match Mode。
- 验证重复 Record 引用不去重，页面与导出计数一致。

验收：同一 Record 被两条 issue 引用时，Rule view 和 Excel 中均保留两行；Record 越界不导出数据行但保留 summary 统计。

### RM4 — 回归与发布验收

- side-car 单元/UI 测试；Viewer integration/export 测试。
- scoped Ruff、format check、compileall、`git diff --check`。
- Windows 扩展包真实 P21 report + SDTM 手工验收。
- 基础版无 side-car 打包流程保持不变。

验收：Value Match 原有结果不变；Record Match、结果视图和导出端到端一致。

## 9. 测试矩阵

| 场景 | 预期 |
|---|---|
| Record = 1 | 命中第一条 `_source_row` |
| Record = 当前总行数 | 命中最后一条 |
| Record > 当前总行数 | Not Found |
| Record = `104.0` | 按整数 104 处理 |
| Record = `104.5` | Cannot Evaluate |
| Record = 0 / 负数 / 文本 | Cannot Evaluate |
| Domain 不一致 | Cannot Evaluate |
| Variables/Values 与当前行不同 | 仍按 Record Exact 命中，值仅供参考 |
| 两条 issue 指向同一 Record | 两条关联均保留，不去重 |
| 切换 Value → Record | 不复用 Value cache，不显示旧结果 |
| 匹配后 Reload 当前数据 | fingerprint 变化，旧结果不能打开或导出 |
| Record 模式导出 | Export Info 标记 Record Match，rows 与共享 matcher 状态一致 |
| Value 模式回归 | 原有 exact/review/WHERE/导出结果不变 |

## 10. 风险与控制

| 风险 | 控制 |
|---|---|
| P21 Record 与当前 source row 顺序不同 | 不影响匹配；Record 仅作为参考信息展示 |
| 两种模式共用缓存导致结果串用 | cache key 纳入 mode，matcher version 升级 |
| 切换模式时后台旧任务覆盖界面 | generation + mode + fingerprint 联合校验 |
| 用 `_source_row` 生成不可执行 SAS WHERE | Record 模式显示 locator，不伪造 WHERE |
| 页面与导出模式不一致 | 导出显式使用当前 mode，并写入 Export Info |
| 多条 issue 指向同一 Record 被误去重 | 继续按 issue/candidate 关联保留，增加合同测试 |

## 11. 回退策略

- Match Mode 控件和 RecordMatcher 均位于 side-car，可独立禁用。
- Value Match 保持原代码路径和数据合同。
- Snapshot schema 尽量不升级，避免影响旧 side-car/Viewer 组合。
- 若 Record Match 发布后发现问题，可隐藏该模式而不影响 SAS Viewer 或 Value Match。

## 12. 用户确认结果

以下选项已经由用户确认，施工时以勾选项为准。

### Q1. 默认模式

- [x] A（推荐）：默认 `Value Match`，用户主动切换到 `Record Match`。
- [ ] B：默认 `Record Match`。

### Q2. Record 整数格式

- [x] A（推荐）：接受 `104`、Excel 数值 104 和 `104.0`，拒绝非整数、0 和负数。
- [ ] B：只接受纯数字文本 `104`。

### Q3. 合法但超出当前行数的 Record

- [x] A（推荐）：标记 `Not Found in Current Data`。
- [ ] B：标记 `Cannot Evaluate`。

### Q4. Record Match 的 WHERE 区域

- [x] A：使用根据 Variables/Values 生成的 Expected/Applied WHERE，并通过 materialized candidates 打开结果。
- [ ] B：只显示 Record locator，不生成 WHERE。

### Q5. Record Match 的定位条件

- [x] A：Value Match 和 Record Match 都直接使用 Dataset + Variables + Values 搜索。
- [ ] B：Record Match 只使用 P21 Record 行号。

### Q6. 模式作用范围

- [x] A（推荐）：一个 Explorer 会话只有一个当前模式，同时作用于两个 tab、结果视图和 Domain Excel export。
- [ ] B：每个 Rule ID 单独选择模式。

### Q7. Record Match 说明

- [x] A：只要选择 Record Match，就持续显示“Dataset + Variables + Values 搜索；Record 仅供参考”的说明。
- [ ] B：首次切换时弹窗提醒一次。

## 13. 授权边界

用户已于 2026-11-09 明确同意开始施工。实施仍限于本文档定义的 Record Match Mode，不扩大到其他功能或未相关的工作区修改。

## 14. 实施结果

- RM0–RM3 已完成：文档合同、独立 RecordMatcher、UI/缓存/后台任务隔离、结果视图和 Excel export mode 传递均已实现。
- Value Match 的 `matching/matcher.py` 未修改；既有 Value Match fixtures 和全套回归保持通过。
- side-car 全套 75 项测试通过。
- Viewer 全套 476 项测试通过，其中 2 项按既有本地 socket 条件跳过。
- Ruff check、compileall 和 `git diff --check` 通过。
- Ruff format 检查仅报告 `clinical_data_viewer/ui/main_window.py` 第 301 行的既有格式差异；该行不属于本次功能 diff，未擅自修改。
- RM4 的干净 Windows 扩展包真实 report + SDTM 验收尚未执行。
