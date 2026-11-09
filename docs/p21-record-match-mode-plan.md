# P21 Issue Explorer — Record Match Mode 更新计划

状态：已实现并通过本机回归；干净 Windows 实机验收待完成

日期：2026-11-09

适用范围：P21 Issue Explorer side-car 及其现有 SAS Viewer adapter

## 1. 目标

在现有 `Value Match` 之外增加可选的 `Record Match` 模式。

`Record Match` 仅用于以下前提成立的场景：生成 P21 report 时使用的 SDTM，与 SAS Viewer 当前打开的 SDTM 是同一版本、同一行顺序，P21 `Record` 与当前数据的物理记录位置一一对应。此时程序直接用：

```text
P21 Dataset + P21 Record
            ↓
当前 domain + Viewer _source_row
```

定位当前记录，不再使用 `Variables + Values` 搜索。

现有匹配逻辑继续保留，并明确命名为 `Value Match`。本次更新不改变现有 Value Match 的 exact、review、宽松字符比较、SEQ 排除、计数和不去重合同。

## 2. 已确认的技术基础

- SAS Viewer 在读取 SAS 数据时，为原始记录按文件顺序生成连续、唯一、从 1 开始的内部 `_source_row`。
- P21 snapshot 已包含 `_source_row`、当前 domain、总行数和 source fingerprint。
- P21 Result View 和 Domain Excel export 已能根据明确的 `_source_row` 列表回读当前数据。
- 因此 Record Match 不需要在 Viewer 核心增加 P21 业务逻辑，只需由 side-car 把有效的 P21 `Record` 转成候选 `_source_row`。

注意：软件只能验证 Record 是否存在，不能自动证明当前 SDTM 与生成 P21 report 时的 SDTM 版本和行顺序一致。Record Match 界面必须持续显示这一前提。

## 3. 两种模式的产品合同

| 项目 | Value Match | Record Match |
|---|---|---|
| 定位依据 | Dataset + Variables + Values | Dataset + Record |
| SEQ | 按现有合同排除 | 不参与 |
| Variables / Values | 用于 exact/review 匹配 | 只作参考展示，不参与匹配 |
| 成功结果 | Exact 或 Review candidates | 仅 Exact，最多一个 candidate/issue |
| 黄色 Review | 保留现有逻辑 | 不产生 |
| 找不到 | `Not Found in Current Data` | Record 合法但当前行不存在 |
| 无法计算 | 缺变量、对齐失败等 | Record 为空、格式非法或 domain 不一致 |
| 当前记录定位 | 匹配出的 `_source_row` | `_source_row == Record` |

模式按当前 Explorer 会话统一生效：Rule ID Check、Issue Check、打开 SAS Viewer 结果和 Domain Excel export 必须使用同一个当前模式。

## 4. Record Match 详细规则

### 4.1 前置校验

对每条 eligible issue 按以下顺序处理：

1. P21 `Dataset` 必须与当前 snapshot domain 一致，比较时忽略大小写。
2. P21 `Record` 必须可解析为正整数。
3. 允许 Excel 数值单元格和等价整数文本，例如 `104`、`104.0`；不允许 `104.5`、`0`、负数或非数字文本。
4. 解析后的 Record 直接对应当前 snapshot 的 `_source_row`，不做 `+1`、`-1` 或其他偏移。

### 4.2 匹配结果

- `_source_row == Record` 存在：
  - 状态为 `Matched – Exact`；
  - 返回一个 candidate；
  - candidate 的 `source_row` 等于 Record；
  - 行背景为淡绿色。
- Record 合法但 `_source_row` 不存在：
  - 状态为 `Not Found in Current Data`；
  - 不返回 candidate；
  - 行背景为淡红色。
- Record 无效或 domain 不一致：
  - 状态为 `Cannot Evaluate`；
  - 诊断信息写明具体原因；
  - 行背景保持现有灰色合同。

Record Match 不执行 partial、lenient 或 80% 搜索。它也不会用 Variables/Values 对命中的行做二次否决，否则该模式会变成含义不清的 hybrid match。

### 4.3 重复与计数

- 一条 issue 最多产生一个 current candidate。
- 如果多条 P21 issue 指向同一个 Record，仍按 issue/candidate 关系全部保留，不去重。
- Rule ID Check 的 Current Match Count、P21 Result View 和 Excel export 使用完全一致的不去重口径。
- Record Match 下 Review Issue Count 和 Current Review Record Count 固定为 0。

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

### 5.2 Record Match 风险提示

选择 Record Match 时，在顶部显示持续可见的浅黄色提示：

> Record Match assumes this P21 report and the current SDTM are the same version and row order. P21 Record is matched directly to the current source row.

提示不是一次性弹窗，避免用户切换 report 或 domain 后忘记当前前提。

### 5.3 Issue Check 详情

Record Match 下详情重点显示：

- P21 Record；
- Current Source Row；
- Match Result；
- Reason；
- 原始 Variables / Values（参考信息，不参与匹配）。

SAS `WHERE` 不能可靠表达“数据集第 N 条物理记录”，因此不生成假的 Record WHERE。界面同时显示定位说明和根据 P21 Variables/Values 生成的参考 WHERE：

```text
Record locator: P21 Record 104 → Current Source Row 104
Selection method: Materialized source-row selection
Reference WHERE: <generated from P21 Variables / Values; not used for matching>
```

打开结果时继续使用现有 materialized source-row selection，不把内部 `_source_row` 伪装成 SAS 变量。参考 WHERE 放入 SAS Viewer 的 WHERE 输入框供用户手动核查，但不自动应用；参考 WHERE 无法生成时只显示诊断原因，不改变 Record Match 结果。

## 6. 架构设计

### 6.1 side-car 匹配层

新增：

- `MatchMode`：`VALUE` / `RECORD`；
- 独立的 `RecordMatcher`；
- 小型 matcher dispatcher，根据 mode 调用现有 `IssueMatcher` 或新 `RecordMatcher`。

不建议在现有 `IssueMatcher.match()` 内堆叠大量 mode 分支。两个 matcher 共享 `IssueMatchResult`、`CandidateMatch`、Rule summary 和结果请求模型，从而保持 UI 和导出合同一致。

`RecordMatcher` 通过 snapshot reader 的定点查询接口查找 `_source_row`，不扫描整个 domain，也不建立 Variables/Values 索引。

### 6.2 Snapshot 与 Viewer adapter

- Dataset Snapshot schema v1 已具备 Record Match 所需字段，原则上不升级 schema。
- side-car snapshot reader 增加只读的 `record_by_source_row()` 或 `has_source_row()` 定点查询。
- Record Match 为生成参考 WHERE 请求 P21 eligible local variables；这些变量只用于参考表达式，不参与 Record 命中或状态判定。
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
- Record Match 导出的所有 matched rows 都属于 Exact；Review Export Rows 为 0。
- source fingerprint 的过期检查继续保留，数据 Reload 后旧 Record 结果不得用于新数据。

## 7. 预计修改范围

### side-car

- `models/match.py`：增加 MatchMode 或相邻独立 model。
- `matching/record_matcher.py`：实现 Record 定点匹配。
- `matching/matcher.py`：保留现有 Value Match，不改变其合同。
- `matching/cache.py`：缓存键纳入 match mode。
- `integration/snapshot_reader.py`：增加 source-row 定点读取。
- `ui/explorer_page.py`：模式选择、任务隔离、cache/export mode 传递。
- `ui/issue_detail.py`：Record locator 详情和 WHERE 区切换。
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

### RM1 — 纯 Record Matcher

- 实现 MatchMode、Record 解析、snapshot 定点查询和 RecordMatcher。
- 覆盖成功、越界、非法格式、domain mismatch、取消任务等单元测试。
- 保持现有 Value Match 测试不变并全部通过。

验收：无需 Qt、无需 Viewer 即可验证全部 Record Match 状态和计数。

### RM2 — UI、缓存和后台任务

- 增加 Match Mode 控件和持续风险提示。
- 模式进入 Rule match、Domain export、cache key 和 stale-result guard。
- Issue Check 显示 Record locator；Rule ID Check 复用现有汇总。

验收：快速切换模式、Rule 和 domain 时不会混入旧结果；Record 模式不出现 Review candidates。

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
| Record 模式导出 | Export Info 标记 Record Match，Review 为 0 |
| Value 模式回归 | 原有 exact/review/WHERE/导出结果不变 |

## 10. 风险与控制

| 风险 | 控制 |
|---|---|
| 当前 SDTM 与 P21 版本或顺序不一致，Record 命中错误行 | Record Match 非默认；持续警告；由用户明确选择 |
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

- [ ] A（推荐）：不生成假的 SAS WHERE，改为显示 `P21 Record → Current Source Row` locator 和 materialized selection 说明。
- [x] B：仍显示根据 Variables/Values 生成的参考 WHERE，但明确标注它未参与匹配。

### Q5. 是否用 Variables/Values 二次核对 Record 命中

- [x] A（推荐）：不二次否决；Record 存在即为 Exact，Variables/Values 仅供人工参考。
- [ ] B：Record 命中后再比较 Variables/Values，不一致时标黄。

### Q6. 模式作用范围

- [x] A（推荐）：一个 Explorer 会话只有一个当前模式，同时作用于两个 tab、结果视图和 Domain Excel export。
- [ ] B：每个 Rule ID 单独选择模式。

### Q7. Record Match 风险提示

- [x] A（推荐）：只要选择 Record Match，就持续显示同版本、同行顺序警告。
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
