# P21 Issue Explorer — Previous/Latest Report Comparison 施工计划

状态：功能实现与 macOS 验证完成；Windows IncludeP21 实机验收待执行

本文是独立施工与验收记录；第 17 节推荐项已全部确认并据此实施。

相关文档：

- [P21 Issue Explorer 第一版需求](p21-issue-explorer-requirements.md)
- [Value Match 匹配规范](p21-issue-matching-spec.md)
- [Record Match Mode 计划](p21-record-match-mode-plan.md)
- [DM Variable Display 计划](p21-dm-variable-display-plan.md)

## 1. 功能目标

允许用户同时导入：

1. 本次/latest P21 report；
2. 上一次/previous P21 report。

程序比较两份 report 的 `Issue Details`，给每条 issue 增加独立的变化状态：

- `NEW`
- `EXISTING`
- `REMOVED`

该状态只说明 issue 在两份 P21 report 中的出现情况，不直接说明当前 SDTM 中是否仍存在问题。

用户可以勾选 `Only show new issues`，只浏览和处理新增 issue；取消勾选后恢复显示全部三种变化状态。

Excel 导出增加 `_P21_CHANGE_STATUS`，并通过独立的 `Issue Comparison` worksheet 确保没有当前匹配记录的 `REMOVED` issue 也不会丢失。

## 2. 已确认的产品决策

- [x] 支持导入 Previous P21 Report，与 Latest P21 Report 比较。
- [x] 变化状态必须包含 `NEW`、`EXISTING`、`REMOVED`。
- [x] `REMOVED` 不能从比较结果中删除或忽略。
- [x] `REMOVED` 表示“本次 report 不再报告，可能已解决”，不自动等同于 `Resolved`。
- [x] 增加 `Only show new issues` 复选框。
- [x] 勾选后，页面只显示 `NEW` issues。
- [x] Excel 增加 issue 新旧变化状态字段。
- [x] 没有 Previous Report 时不得影响任何现有功能、结果、计数或导出格式。
- [x] Value Match 和 Record Match 现有算法不因本功能而修改。
- [x] 相同 issue/candidate 对应关系继续保留，不对当前 records 去重。

## 3. 两套状态必须严格分离

### 3.1 Report Change Status

Report comparison 产生：

| Change Status | Latest Report | Previous Report | 含义 |
|---|---:|---:|---|
| `NEW` | 有 | 无 | 本次新出现的 issue |
| `EXISTING` | 有 | 有 | 上次和本次都存在的 issue |
| `REMOVED` | 无 | 有 | 上次存在、本次未再报告，可能已解决 |

### 3.2 Current Data Match Status

现有 matcher 继续产生：

- `Matched – Exact`
- `Review – Partial/Lenient Match`
- `Not Found in Current Data`
- `Cannot Evaluate`

两套状态不能合并成一个字段。

示例：

```text
Change Status: REMOVED
Current Match Status: Matched – Exact
```

表示 P21 本次不再报告该 issue，但之前 issue 所描述的 values 仍能在当前数据中定位。它不代表验证规则一定仍失败，仍需要重新运行对应规则确认。

另一个示例：

```text
Change Status: REMOVED
Current Match Status: Not Found in Current Data
```

表示旧 issue 在本次 report 中消失，并且旧 values 也无法在当前数据中定位；这支持“可能已解决”的判断，但程序仍不能自动标记为 `Resolved`。

## 4. Report 导入范围

Latest 和 Previous report 使用完全相同的读取合同：

- 只读取逻辑名称为 `Issue Details` 的 worksheet。
- 继续使用固定 `B6:J6` 布局。
- 只纳入 `Count` 为空且 `Record` 有值的行级 issue。
- `Count` 有值的行继续忽略。
- `Count` 和 `Record` 都为空的行继续忽略。
- 其他 worksheets 继续忽略。
- worksheet 顺序不参与识别。

第一版只支持一个 Previous Report。重新导入 Previous Report 时替换旧 baseline，并重新计算全部变化状态。

程序不根据文件名、文件时间或 report 内日期自动猜测先后顺序。用户明确通过两个不同入口指定 Latest 和 Previous。

### 4.1 无 Previous Report 的强制兼容合同

只有 Latest 和 Previous 都成功导入后，`comparison_active` 才为 true。

当 Previous Report 未导入、导入失败或被用户清除时：

- 继续使用现有单 report 数据模型和 scope。
- Domain 和 Rule ID 列表与当前版本一致。
- Rule ID Check 和 Issue Check 与当前版本一致。
- Value Match 和 Record Match 输入、缓存 key、状态和计数与当前版本一致。
- Result View request 和展示与当前版本一致。
- Domain Excel export workbook、sheet 顺序、字段和计数与当前版本一致。
- 不生成 `NEW`、`EXISTING`、`REMOVED`。
- 不显示 Change Status 列或 comparison summary。
- `Only show new issues` 禁用，不参与任何筛选。
- 不向 Viewer 发送 comparison-only IPC 字段或 message。

Previous Report 导入失败不得清除 Latest Report、当前匹配结果或当前打开的 SAS Viewer Result View。

用户清除 Previous Report 后，软件立即回到上述现有单 report 路径；该操作只清除 comparison state，不重新解释或修改 Latest Report。

## 5. Issue 身份与比较规则

### 5.1 推荐的 issue identity key

第一版推荐使用：

```text
Dataset + Rule ID + Variables + Values
```

不使用以下字段作为 identity：

- `Record`：数据更新后行号可能变化。
- `Count`：不在第一版 issue 范围内。
- `Message`：P21 文案可能调整，但 issue 本身未变化。
- `Impact`：严重程度文字变化不应自动制造新的 issue。
- `Type`：分类文字变化不应自动制造新的 issue。
- 当前程序生成的 `issue_id`：它可能包含 report 行号或来源 fingerprint，不适合作为跨 report 主键。

### 5.2 Identity 标准化

为避免无意义格式差异，同时避免过度模糊比较：

- `Dataset`：去除首尾空格并忽略大小写。
- `Rule ID`：去除首尾空格并忽略大小写。
- `Variables`：按逗号拆分变量名；每个变量去除首尾空格并忽略大小写；保留变量顺序。
- `Values`：替换不间断空格并去除整个单元格首尾空格。
- `Values` 内部大小写、标点、连字符、逗号和内部空格保持不变。
- Report comparison 不调用 Value Match 的 lenient 规则。
- 不根据当前数据变量类型转换 report values。

该方案偏保守：宁可把格式发生实质变化的 issue 显示为一条 `NEW` 加一条 `REMOVED`，也不自动把两个不同 issue 错配为 `EXISTING`。

### 5.3 重复 identity 的处理

比较按多重集合而不是普通集合执行：

- 不对 P21 issue 去重。
- 同一 identity 在两份 report 中各出现一次：配对为一个 `EXISTING`。
- Previous 出现一次、Latest 出现两次：一个 `EXISTING`，一个 `NEW`。
- Previous 出现两次、Latest 出现一次：一个 `EXISTING`，一个 `REMOVED`。
- 同 key 内按 worksheet 行号稳定配对，结果必须可重复。

## 6. Comparison 数据模型

建议新增纯数据模型：

```text
IssueChangeStatus
  NEW
  EXISTING
  REMOVED

IssueComparisonEntry
  comparison_id
  identity_key
  change_status
  latest_issue: P21Issue | None
  previous_issue: P21Issue | None
  effective_issue: P21Issue

P21ReportComparison
  latest_report_fingerprint
  previous_report_fingerprint
  entries
  new_count
  existing_count
  removed_count
  domains
```

`effective_issue` 的选择规则：

- `NEW`：使用 Latest issue。
- `EXISTING`：使用 Latest issue进行当前数据匹配和展示；Previous issue保留用于对照。
- `REMOVED`：使用 Previous issue进行当前数据定位和详情展示。

Comparison engine 必须是纯 Python 模块：

- 不依赖 Qt。
- 不依赖 SAS Viewer。
- 不读取当前 SDTM。
- 不执行 Value Match 或 Record Match。
- 输入两份已解析的 `P21Report`，输出确定性的 `P21ReportComparison`。

## 7. 用户界面设计

### 7.1 Report 导入区

现有入口调整为：

```text
Import Latest P21 Report…
Import Previous P21 Report…
Clear Previous Report
```

界面显示：

```text
Latest Report:   validation-report-current.xlsx
Previous Report: validation-report-previous.xlsx
```

Previous Report 为可选项。未导入 Previous 时，软件保持现有单 report 行为。

### 7.2 Comparison Summary

Previous 导入成功后显示：

```text
Latest Issues       146
Previous Issues     134
New                  26
Existing            120
Removed              14
```

Latest Issues 与 Previous Issues 是各自 report 的 eligible issue 数；New、Existing、Removed 是配对后的 comparison entry 数。

### 7.3 Only New 复选框

新增：

```text
[ ] Only show new issues
```

规则：

- 没有 Previous Report 时禁用，并显示说明。
- 导入 Previous 后默认不勾选。
- 未勾选时显示 `NEW + EXISTING + REMOVED`。
- 勾选时只显示 `NEW`。
- 取消勾选后恢复全部结果。
- 复选框只改变当前 scope，不删除 comparison 数据。
- 切换复选框不得重新读取 Excel；只基于内存 comparison 重新建立 domain、Rule ID 和 issue scope。

### 7.4 Domain 和 Rule ID scope

Comparison 模式下 Domain 列表是两份 report domain 的并集。

因此只存在于 Previous Report 的 domain 仍可以显示其 `REMOVED` issues。

Rule ID 下拉建议显示：

```text
CT2002 (12 issues: 3 new, 7 existing, 2 removed)
```

勾选 Only New 后：

- 只保留至少有一个 `NEW` issue 的 Rule ID。
- Rule ID 数量只统计当前 new-only scope。
- 没有 `NEW` issue 的 domain 不出现在过滤后的 Domain 列表中。

### 7.5 Issue 列表

Issue table 增加独立列：

```text
Change Status
```

显示 `NEW`、`EXISTING`、`REMOVED`。

Change Status 使用独立 badge/单元格颜色，不覆盖现有 Match Status 行背景：

- `NEW`：浅蓝色。
- `EXISTING`：白色或中性浅灰蓝。
- `REMOVED`：浅紫灰色。

现有绿色、黄色、淡红色、灰色仍只表示当前数据 Match Status。

### 7.6 Selected Issue 详情

详情区增加：

```text
Change Status: REMOVED
Issue Source: Previous Report
Latest Report Row: —
Previous Report Row: 317
```

`EXISTING` 可同时展示 Latest 与 Previous 的 Record、Message、Impact、Type 差异，但这些差异不参与第一版 identity 判定。

Removed issue 显示持续可见提示：

> Removed means the issue is absent from the latest P21 report and may be resolved. Current-data matching does not replace rerunning the validation rule.

## 8. Matching 与 Result View 行为

### 8.1 Matching scope

Comparison 先完成，matching 后执行。

- 默认 scope：`NEW + EXISTING + REMOVED`。
- Only New scope：仅 `NEW`。
- Rule ID Check、Issue Check、匹配计数、Open All Matched Records 和 Excel record sheets 必须使用同一个 active scope。

### 8.2 Value Match

- `NEW`：使用 Latest issue 的 Dataset + Variables + Values。
- `EXISTING`：使用 Latest issue 的 Dataset + Variables + Values。
- `REMOVED`：使用 Previous issue 的 Dataset + Variables + Values，在当前 SDTM 中搜索。
- 现有 exact、80% review、USUBJID、lenient、SEQ、DM 跨域排除和 WHERE 规则不修改。

### 8.3 Record Match

第一版仍遵循当前全局 Match Mode：如果用户选择 Record Match，active scope 中三种状态都使用各自 effective issue 的 Record。

Removed 的 Record 来源于 Previous Report，可能不再对应当前 SDTM。选择 Record Match 且 scope 包含 Removed 时，界面额外显示：

> Removed issues use Record values from the previous report. These row numbers may not match the current SDTM version.

程序不自动把 Removed 切换为 Value Match，避免同一结果列表隐藏混用两种模式。

### 8.4 Result View

- 单条 issue 打开结果时，在 context notice 中显示 Change Status。
- Rule ID 全部结果继续按 issue/candidate 对应关系保留，不去重。
- Removed 有当前 candidates 时可以打开这些当前 records。
- Removed 没有当前 candidates 时不创建虚假 record；issue 仍保留在 comparison UI 和 Excel `Issue Comparison` sheet。
- DM enrichment 继续使用 effective issue 中的 `DM:` 变量，不参与 comparison identity 之外的匹配。

## 9. 统计口径

Report change 统计与 Current Data match 统计分区展示。

Change Summary：

- New Issue Count
- Existing Issue Count
- Removed Issue Count

Current Data Match Summary：

- P21 Issue Count（active scope）
- Matched Issue Count
- Partial Review Issue Count
- Not Found Issue Count
- Cannot Evaluate Issue Count
- Current Exact Record Count
- Current Review Record Count
- Current Candidate Record Count

`P21 Issue Count` 在 comparison 模式下表示 active scope 的 comparison entries 数，不再只等于 Latest Report 行数。界面必须用 Change Summary 解释其组成。

所有 candidate record 计数继续不去重。

## 10. Excel 导出设计

### 10.1 Comparison 模式 workbook

推荐结构：

```text
Issue Comparison
Export Summary
Export Info
<Rule ID 1> (<matched row count>)
<Rule ID 2> (<matched row count>)
...
```

### 10.2 Issue Comparison sheet

一条 comparison entry 一行，至少包含：

```text
_P21_CHANGE_STATUS
Dataset
Rule ID
Variables
Values
Latest Record
Previous Record
Latest Message
Previous Message
Impact
Type
Current Match Status
Current Match Count
```

规则：

- `NEW` 使用 Latest 的主要字段。
- `EXISTING` 同时保留 Latest 与 Previous 的引用字段。
- `REMOVED` 使用 Previous 的主要字段，Latest 字段留空。
- 没有当前 candidate 的 `REMOVED` 仍必须出现在该 sheet。
- comparison sheet 不把 issue 展开成 candidate records。
- 重复 identity 的 entry 逐条保留，不去重。

### 10.3 Rule ID record sheets

现有 Rule ID sheets 继续只写实际匹配到的当前 SDTM records，并追加：

```text
_P21_CHANGE_STATUS
```

值为：

```text
NEW
EXISTING
REMOVED
```

规则：

- 每个 issue/candidate 关联单独一行，不去重。
- Removed 有当前 candidate 时可以出现在 Rule sheet。
- Removed 无当前 candidate 时只出现在 `Issue Comparison` 和 `Export Summary`，不创建空 SDTM record。
- 现有 `_P21_RECORD`、`_P21_RULE_ID`、`_P21_MATCH_STATUS`、`_P21_ISSUE_ID`、`_P21_SHEET_ROW`、`_P21_MESSAGE` 保持不变。
- `_P21_SHEET_ROW` 对 Removed 使用 Previous Report worksheet 行号。
- `_P21_MESSAGE` 对 Removed 使用 Previous Report message。
- DM 字段和 change status 同时存在时，DM 字段仍位于当前 domain 变量之后、P21 metadata 之前。

### 10.4 Export Summary 和 Export Info

Export Summary 每个 Rule ID 增加：

- New Issue Count
- Existing Issue Count
- Removed Issue Count
- Exact Export Rows
- Review Export Rows
- Total Export Rows
- Worksheets

Export Info 增加：

- Latest P21 Report
- Previous P21 Report
- Comparison Active
- Only New Filter
- Comparison identity rule
- Change status definitions

### 10.5 没有 Previous Report

未导入 Previous Report 时，保持现有 Excel 导出结构和字段不变：

- 不创建 `Issue Comparison`。
- 不增加 `_P21_CHANGE_STATUS`。
- 不改变现有 sheet 顺序、计数和导出结果。

## 11. IPC 与大数据边界

Viewer 不负责比较 P21 reports。Comparison engine、scope 和变化状态全部由 sidecar 决定。

sidecar 传给 Viewer：

- 当前 record export rows 及其 change status；
- comparison issue rows；
- latest/previous report names 和 fingerprints；
- filter scope 元数据。

不能把所有 comparison rows 放入单个 `begin_domain_export` payload。建议扩展现有分块协议：

```text
begin_domain_export
append_domain_export_comparison_rows
append_domain_export_rows
finish_domain_export
```

每个 chunk 继续限制最大行数，避免本地 socket 单帧过大。

Viewer host 只负责：

- 校验 IPC payload；
- 暂存分块数据；
- 交给 Excel exporter；
- 不重新判断 NEW/EXISTING/REMOVED。

## 12. 建议文件结构

### 12.1 新建文件

```text
sidecars/p21-issue-explorer/src/p21_issue_explorer/comparison/__init__.py
sidecars/p21-issue-explorer/src/p21_issue_explorer/comparison/comparator.py
sidecars/p21-issue-explorer/src/p21_issue_explorer/models/comparison.py
sidecars/p21-issue-explorer/tests/unit/test_report_comparison.py
```

职责：

- `comparator.py`：identity、normalization、多重集合配对、summary。
- `models/comparison.py`：change status 和 comparison entry/report 模型。
- `test_report_comparison.py`：纯 comparison 合同测试。

### 12.2 修改 sidecar 文件

```text
sidecars/p21-issue-explorer/src/p21_issue_explorer/ui/import_page.py
```

- 增加 Latest/Previous 两套导入状态。
- Previous 导入失败不得清除已成功的 Latest report。
- Latest 重新导入后，若 Previous 仍存在则自动重算 comparison。

```text
sidecars/p21-issue-explorer/src/p21_issue_explorer/ui/explorer_page.py
```

- 持有 comparison 和 active scope。
- 增加 Only New filter。
- domain、Rule ID、matching task 和 export task 使用同一个 scope。
- Removed 使用 Previous effective issue。

```text
sidecars/p21-issue-explorer/src/p21_issue_explorer/ui/issue_table.py
sidecars/p21-issue-explorer/src/p21_issue_explorer/ui/issue_detail.py
sidecars/p21-issue-explorer/src/p21_issue_explorer/ui/rule_summary.py
```

- 增加 Change Status 展示、comparison counts 和 Removed 说明。
- 不覆盖现有 Match Status 颜色。

```text
sidecars/p21-issue-explorer/src/p21_issue_explorer/models/view_request.py
sidecars/p21-issue-explorer/src/p21_issue_explorer/ipc_client.py
```

- Result View request 增加 change status/context。
- Export candidate row 增加 change status。
- 新增 comparison row 分块传输。

### 12.3 修改 Viewer 文件

```text
clinical_data_viewer/integrations/p21/host.py
clinical_data_viewer/integrations/p21/excel_export.py
clinical_data_viewer/ui/main_window.py
```

- Host 暂存和校验 comparison chunks。
- Excel exporter 写 `Issue Comparison`、change status 和 summary。
- Result View context notice 显示 Change Status。
- Viewer 不包含 report comparison 算法。

## 13. 分阶段施工计划

### RC0 — 冻结合同与 fixtures

- [x] 确认本文第 17 节所有待确认项。
- [x] 建立 Latest/Previous 合成 P21 report fixtures（现有 xlsx + 测试内存基线）。
- [x] fixture 覆盖 New、Existing、Removed、重复 identity 和字段格式变化。
- [x] 记录施工前 Value Match、Record Match、DM 和 Excel 回归基线。

验收：只增加文档和测试数据，不修改运行逻辑。

### RC1 — 纯 Comparison Engine

- [x] 新增 comparison models。
- [x] 实现 identity normalization。
- [x] 实现稳定的 multiset pairing。
- [x] 输出 domain/rule/change summary。
- [x] 不引入 Qt 或 Viewer 依赖。

验收：纯单元测试可以确定性地产生 NEW、EXISTING、REMOVED。

### RC2 — Previous Import 与 UI Filter

- [x] 增加 Previous Report 导入和清除入口。
- [x] 增加 Comparison Summary。
- [x] 增加 Only New checkbox。
- [x] domain 和 Rule ID 使用 comparison scope。
- [x] Issue table/detail 显示 Change Status。
- [x] Removed 保留并显示 Previous 来源。

验收：切换 Only New 不重新读文件、不丢失 Removed，取消勾选后全部恢复。

### RC3 — Matching 与 Result View

- [x] active scope 驱动现有后台 matching tasks。
- [x] New/Existing 使用 Latest effective issue。
- [x] Removed 使用 Previous effective issue。
- [x] 保持 Value Match 和 Record Match 算法不变。
- [x] Result View 显示 Change Status。
- [x] 验证 Rule、Issue、Result View 计数和不去重合同。

验收：Removed 可使用旧 values 检查当前数据；comparison status 不因匹配结果改变。

### RC4 — Excel 与 IPC

- [x] 扩展分块 IPC 协议。
- [x] 写入 Issue Comparison sheet。
- [x] Rule sheets 增加 `_P21_CHANGE_STATUS`。
- [x] Export Summary/Info 增加 comparison 元数据。
- [x] Removed 无当前 match 时仍出现在 Issue Comparison。
- [x] 保持 DM、Record、Message 和重复 candidate 现有合同。

验收：comparison workbook 中三种状态均可追溯；没有 current record 的 Removed 不丢失。

### RC5 — 回归、性能与打包

- [x] Sidecar 全量测试。
- [x] Viewer 全量测试。
- [x] Value Match fixture 对比施工前结果。
- [x] Record Match fixture 对比施工前结果。
- [x] DM enrichment 回归。
- [x] 大 issue 数 comparison 和 IPC chunk 测试。
- [x] Excel workbook XML/内容测试。
- [x] macOS packaged sidecar smoke test。
- [ ] Windows IncludeP21 package smoke test。

验收：无 Previous Report 时行为与当前版本一致；有 comparison 时所有 acceptance criteria 通过。

### 13.1 当前验证结果（2026-11-11）

- Sidecar：92 tests passed。
- Viewer：482 tests passed，2 skipped（沙箱内 local-socket 限制）。
- macOS PyInstaller onedir build 与 `--smoke-test` 通过。
- 沙箱外 packaged executable QLocalSocket 启动、认证和退出测试通过。
- Windows IncludeP21 仍需在 Windows 10/11 x64 环境按现有验收清单执行；macOS 不交叉声明 Windows EXE 已验收。

## 14. 测试矩阵

至少覆盖：

| 场景 | 预期 |
|---|---|
| Latest only | 现有单 report 行为不变 |
| 同一 issue 两边各一次 | `EXISTING` |
| 只在 Latest | `NEW` |
| 只在 Previous | `REMOVED` |
| 同 key Previous 1 / Latest 2 | 1 Existing + 1 New |
| 同 key Previous 2 / Latest 1 | 1 Existing + 1 Removed |
| Record 不同，其他 identity 相同 | Existing |
| Message 不同，其他 identity 相同 | Existing |
| Values 大小写或内部字符不同 | New + Removed |
| Only New 勾选/取消 | scope 可逆，Removed 不丢失 |
| Removed + Value exact | Removed + Matched Exact |
| Removed + Value not found | Removed + Not Found |
| Removed + Record mode | 使用 Previous Record并显示额外警告 |
| Removed 无 current candidate | Comparison sheet 有，record sheet 无 |
| Rule sheet 重复 source row | 每个 issue/candidate 独立保留 |
| Previous import 失败 | Latest report 和现有结果不被清除 |
| Latest 重导入 | comparison 自动重算，旧 matching task 不能覆盖新结果 |
| source fingerprint 改变 | 导出拒绝旧 candidate rows并要求重匹配 |
| DM:变量 | comparison、Result View、Excel 均保持现有 DM 语义 |

## 15. 性能、隐私与错误处理

- Comparison 使用 O(n) key buckets 和稳定队列配对，不执行 O(n²) 全表模糊搜索。
- comparison fingerprints 必须进入缓存 key，避免复用另一对 reports 的结果。
- 导入和 comparison 在后台执行，UI 不阻塞。
- 切换 Only New 只重建 scope；可以复用同 report pair、同 source fingerprint、同 Match Mode 的缓存。
- 日志只记录 report fingerprints、状态计数、domain/rule 和耗时，不记录 Values、USUBJID 或其他患者值。
- Previous 读取失败时显示明确错误，不清除 Latest。
- 两份 report 指向同一文件时显示警告，但可允许用户继续用于验证 comparison 结果全部为 Existing。
- Removed 不得自动写为 Resolved、Closed 或 Fixed。

## 16. 回滚边界

本功能应保持可选：

- 不导入 Previous Report 时完全走现有单 report 路径。
- Comparison engine 与 matcher 分离。
- Only New filter 可以隐藏而不影响单 report 功能。
- Excel comparison sheet 和 change status 仅在 comparison active 时启用。
- 若新功能出现问题，可以禁用 Previous Report 入口，不回退 Value Match、Record Match、DM enrichment 或现有 Excel export。

## 17. 待用户确认项

已确认项已在第 2 节勾选。以下问题会影响具体实现，请选择；推荐项放在第一项。

### Q1. Issue identity

- [x] A（已确认）：`Dataset + Rule ID + Variables + Values`，不使用 Record、Message、Impact、Type。
- [ ] B：把 Message 也加入 identity。

### Q2. Values 变化

- [x] A（已确认）：第一版不猜测 Changed；显示一条 `NEW` 和一条 `REMOVED`。
- [ ] B：增加第四种 `CHANGED`，用启发式规则尝试配对。

### Q3. Removed 在 Record Match 下的行为

- [x] A（已确认）：遵循用户当前选择的 Match Mode；Record Match 时使用 Previous Record，并显示额外风险提示。
- [ ] B：Removed 始终强制使用 Value Match。
- [ ] C：Record Match 下 Removed 只展示，不运行 current-data matching。

### Q4. Only New 模式的 Excel scope

- [x] A（已确认）：Rule record sheets 只导出 NEW；`Issue Comparison` 始终保留全部 NEW/EXISTING/REMOVED，确保 Removed 不丢失。
- [ ] B：整个 workbook 都只包含 NEW；取消勾选后才能导出 Removed。
- [ ] C：Only New 只影响页面，Excel 永远导出全部三种状态。

### Q5. 单 report Excel 兼容性

- [x] A（已确认）：没有 Previous Report 时保持现有 workbook 完全不变，不增加空 status 列。
- [ ] B：始终增加 `_P21_CHANGE_STATUS`，没有 comparison 时写空值或 `NOT_COMPARED`。

### Q6. Previous baseline 数量

- [x] A（已确认）：第一版只允许一个 Previous Report。
- [ ] B：第一版支持多个历史 reports 和趋势时间线。

### Q7. Comparison 默认视图

- [x] A（已确认）：默认显示 NEW、EXISTING、REMOVED 全部状态，Only New 默认不勾选。
- [ ] B：导入 Previous 后默认只显示 NEW。

### Q8. Removed 的产品文案

- [x] A（已确认）：显示 `Removed from latest report — possibly resolved; rerun the validation rule to confirm.`
- [ ] B：显示 `Resolved`。

## 18. Definition of Done

只有同时满足以下条件才能宣布完成：

- 两份 report 可独立导入、替换和清除。
- NEW、EXISTING、REMOVED 比较结果确定、可重复、可追溯。
- Removed 在 UI 和 Excel 中不会因为没有当前 record 而消失。
- Only New scope 可逆，并与 Rule/Issue/Result/Export 合同一致。
- Report Change Status 与 Current Data Match Status 清晰分离。
- Value Match、Record Match、DM enrichment 和不去重规则未被改变。
- 没有 Previous Report 时，当前单 report 行为和 Excel 输出保持兼容。
- Sidecar 和 Viewer 全量测试通过。
- macOS smoke test 完成。
- Windows IncludeP21 package smoke test 完成，或明确记录为待 Windows 环境验收。
