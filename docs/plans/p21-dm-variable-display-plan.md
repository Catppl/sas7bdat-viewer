# P21 Issue Explorer — DM Variable Display Enhancement

状态：施工中（DM1–DM4 已完成，DM5 回归与打包验证中）

## 1. 目标

当 P21 `Issue Details` 中出现 `DM:变量名` 时，P21 Issue Explorer 可以读取用户选择的 DM domain，并在打开 SAS Viewer P21 Result View 时，把对应的 DM 变量显示在结果表中。

DM 变量只用于结果展示和 Excel 导出，不参与 issue matching。

例如：

```text
Variables: USUBJID, AETERM, DM:RCFIDTC
```

表示：

- `USUBJID`、`AETERM` 来自当前验证的 domain；
- `RCFIDTC` 来自 DM domain；
- 当前 issue 仍然只按现有 Value Match 或 Record Match 规则匹配；
- Result View 和 Excel export 使用 `USUBJID` 做 DM 信息补充。

## 2. 已冻结的范围

- 不修改 Value Match 算法。
- 不修改 Record Match 算法。
- 不把 `DM:变量` 加入匹配条件。
- 不改变 Exact、Review、Not Found、Cannot Evaluate 的判断。
- 不改变当前 domain 的匹配计数和不去重规则。
- 不把 DM 条件写入 SAS WHERE。
- DM 只作为结果展示和导出的附加信息。
- 继续使用当前 domain 的 `USUBJID` 与 DM 的 `USUBJID` 进行关联。

## 3. 用户界面

在现有 Domain 选择框旁增加独立的 DM Domain 选择框：

```text
Domain:     AE
DM Domain:  DM
```

### 3.1 DM Domain 选择规则

- 无论当前验证的是 AE、VS、LB 还是 DM，都显示 DM Domain 选择框。
- 用户需要选择一个已经在 SAS Viewer 中打开且可读取的 DM domain。
- 默认优先选择名称为 `DM` 的已打开数据集。
- 如果没有打开 DM，显示清晰提示，不静默使用其他 domain。
- 当前验证 domain 本身是 DM 时，DM Domain 可以复用当前 DM 数据集，不重复加载。
- DM Domain 关闭后，底部状态显示 DM domain unavailable，但 IPC 连接状态仍单独显示。

### 3.2 DM 变量解析

程序从 `Variables` 中识别以下形式：

```text
DM:RCFIDTC
DM:RFICDTC
```

解析结果：

```text
来源 domain = DM
变量名 = RCFIDTC / RFICDTC
```

规则：

- `DM:` 前缀大小写不敏感。
- 变量名去除首尾空格，但不修改变量本身的大小写语义。
- 同一 issue 中重复出现的 DM 变量只保留一次；这里去重的是变量名称，不是 DM 数据记录。
- Rule ID Check 的全部 issue 合并 DM 变量时只保留一列同名变量，并保留第一次出现的顺序。
- DM 数据记录不做去重；每个 DM 变量通过当前 record 的 `USUBJID` 关联到对应 DM record。
- 非 `DM:` 变量继续按当前 domain 变量处理。

## 4. Issue Check 展示

点击单条 issue 时：

- 只提取该 issue 中出现的 DM 变量。
- 当前匹配到的 records 不变。
- Result View 额外显示这些 DM 变量。
- 没有 DM 变量的 issue 不增加额外列。

## 5. Rule ID Check 展示

点击 `Open All Matched Records in SAS Viewer` 时：

- 收集当前 Rule ID 下所有 issue 出现过的 DM 变量；
- 对变量名称去重；
- 使用同一个 DM domain 和 `USUBJID` merge；
- 当前 Rule ID 的所有 matched candidate rows 继续按 issue/candidate 关系保留，不去重；
- 每一个当前 record 只附加对应 USUBJID 的 DM 值，不改变记录数量。

例如当前 Rule 下有：

```text
Issue 1: DM:RCFIDTC
Issue 2: DM:RFICDTC
```

结果视图显示：

```text
当前 domain 原有变量...
DM_RCFIDTC
DM_RFICDTC
```

## 6. SAS Viewer Result View 设计

### 6.1 建议的职责边界

sidecar 负责：

- 解析 P21 中的 `DM:变量`；
- 根据当前 issue 或 Rule ID 形成 DM 变量列表；
- 把 `dm_domain` 和 `dm_variables` 放入 Result View request。

SAS Viewer 负责：

- 根据 `dm_domain` 找到当前打开的 DM 数据集；
- 读取当前 domain 的 matched source rows；
- 使用 `USUBJID` 将 DM 变量附加到结果视图；
- 保留现有结果视图、颜色、排序和打开新视图行为。

不建议 sidecar 把完整 DM 数据通过 IPC 逐行传给 Viewer，因为这会扩大 IPC 数据量，也会让 sidecar 直接承担 Viewer 数据 materialization 责任。

### 6.2 Result View 字段

DM 变量显示在当前 domain 变量之后，并使用前缀避免重名：

```text
DM_RCFIDTC
DM_RFICDTC
```

当前 domain 已经存在同名变量时，仍保留两个字段，通过 `DM_` 前缀区分。

### 6.3 WHERE 行为

- Expected WHERE 和 Applied WHERE 仍只针对当前 domain 的原有变量。
- DM 变量不会自动写入 WHERE。
- Record Match 仍然使用当前 domain 的 materialized source rows。
- DM 变量只作为结果视图的附加显示列。

## 7. Excel Export 设计

Excel export 复用相同的 DM 变量解析和 USUBJID merge 逻辑。

每个 Rule ID worksheet 追加：

```text
当前 domain 全部变量
DM_RCFIDTC
DM_RFICDTC
_P21_RECORD
_P21_RULE_ID
_P21_MATCH_STATUS
_P21_ISSUE_ID
_P21_SHEET_ROW
_P21_MESSAGE
```

规则：

- 只追加当前 Rule 需要的 DM 变量，不追加整个 DM domain。
- 当前 Rule 下多个 issue 使用的 DM 变量取 union。
- 相同当前 record 被多个 issue 引用时继续输出多行，不去重。
- `_P21_MESSAGE` 仍写入对应 issue 的 message。
- DM merge 不改变导出行数。

## 8. 异常处理

### 8.1 DM domain 未打开

- UI 显示 `DM domain is unavailable`。
- 当前 issue matching 结果不改变。
- Result View 不因 DM 不可用而伪造匹配结果。
- 建议 Result View 仍可打开当前 domain records，同时显示 DM enrichment unavailable 的提示。

### 8.2 DM 变量不存在

- 当前 issue matching 结果不改变。
- 结果视图保留 DM 列，值为空，并显示缺失变量提示；或者在打开前提示用户。
- 第一版推荐采用“保留列并显示空值 + diagnostics”，避免用户误以为程序删除了该字段。

### 8.3 当前 domain 没有 USUBJID

- 当前 issue matching 结果不改变。
- DM enrichment 无法执行。
- Result View 保留当前 domain records，并显示无法通过 USUBJID merge 的诊断。

### 8.4 DM 中 USUBJID 不唯一

DM 通常应为每个 subject 一条记录。第一版推荐：

- 不复制当前 domain records；
- 不静默选择第一条 DM 记录；
- DM enrichment 标记为 ambiguous；
- 当前 domain records 仍正常显示。

## 9. 建议的数据模型变化

### 9.1 sidecar request model

在现有 `IssueOpenRequest` 和 `RuleOpenRequest` 增加：

```text
dm_domain: str
dm_variables: tuple[str, ...]
```

默认值为空，确保没有 DM 变量时与现有行为完全一致。

### 9.2 Viewer result spec

在 `P21ResultSpec` 增加：

```text
dm_domain: str
dm_variables: tuple[str, ...]
```

Viewer host 使用当前打开的数据集 resolver 获取 DM source，再交给 Result Builder 做展示用 merge。

## 10. 施工阶段

### DM1 — UI 与 report 变量解析

- [x] 增加 DM Domain selector。
- [x] 默认识别已打开的 `DM` 数据集。
- [x] 解析 `DM:变量` 并保留顺序；相同变量只生成一列，不对 DM records 去重。
- [x] 不改变现有 matching inputs 和 matching outputs。

验收：含 DM 变量和不含 DM 变量的 report 都能正常选择 domain；Value Match 和 Record Match 结果与施工前一致。

### DM2 — Result View request 扩展

- [x] 扩展单 issue 和 Rule ID Result request。
- [x] 单 issue 传递该 issue 的 DM 变量。
- [x] Rule ID 传递该 Rule 下 DM 变量 union。
- [x] 无 DM 变量时保持现有 request 结构语义。

验收：单 issue 和 `Open All Matched Records` 的请求都能携带正确 DM domain 和变量列表。

### DM3 — Viewer USUBJID merge

- [x] Viewer host 解析 DM domain。
- [x] Result Builder 读取当前 domain 和 DM 的必要字段。
- [x] 使用 `USUBJID` 做展示用 merge。
- [x] 追加 `DM_` 前缀字段。
- [x] 处理 DM domain 缺失、变量缺失、USUBJID 缺失和重复。

验收：Result View 中可以看到 DM 变量，当前 domain records 数量、颜色和排序不改变。

### DM4 — Excel Export 复用

- [x] 导出请求携带 DM domain 和 DM 变量 union。
- [x] Excel exporter 复用 DM merge 逻辑。
- [x] Rule sheet 追加 DM 字段。
- [x] 验证不去重和 message/record metadata 仍正确。

验收：每个 Rule ID sheet 显示所需 DM 字段，并且导出行数与当前匹配结果一致。

### DM5 — 回归与打包

- [x] Value Match 回归测试。
- [x] Record Match 回归测试。
- [x] 单 issue DM 变量测试。
- [x] Rule union DM 变量测试。
- [x] DM domain 缺失和 duplicate USUBJID 测试。
- [x] Result View 真实集成测试。
- [x] Excel export 真实 workbook 测试。
- [ ] Windows sidecar/package smoke test。

## 14. 本次施工记录

已完成的代码边界：

- 新增 `sidecars/p21-issue-explorer/src/p21_issue_explorer/report/dm_variables.py`，只负责解析 `DM:` 变量。
- 新增 `clinical_data_viewer/integrations/p21/dm_enrichment.py`，由 Result View 和 Excel Export 共同复用。
- sidecar 通过 workspace context 获得已打开 domain，并把 `dm_domain`、`dm_variables` 放入请求；matching snapshot 不读取 DM 字段。
- Viewer 使用临时只读 SQLite attachment，以 `USUBJID` 左连接 DM；异常时保留当前 domain records，DM 字段为空并显示诊断。
- Result View 和 Excel Export 都保留重复的当前候选行，不做去重。

当前验证结果：

- sidecar 全量测试：82 tests OK。
- Viewer 全量测试：479 tests OK，2 skipped（既有环境条件）。
- Windows sidecar/package smoke test 尚未执行。

## 11. 验收标准

- 不包含 `DM:` 的 issue 与当前版本行为完全一致。
- 包含 `DM:` 的 issue 不会因为 DM 字段而改变匹配状态或计数。
- 单条 issue 结果只显示该 issue 引用的 DM 字段。
- Rule ID 全部结果显示该 Rule 引用 DM 字段的 union。
- DM 字段通过 `USUBJID` 正确附加到当前 records。
- 当前 record 不因 DM merge 被重复或去重。
- Result View 和 Excel Export 使用一致的 DM 字段和 merge 语义。
- DM 关闭或不可用时，界面明确提示，不静默产生错误数据。

## 12. 待确认项

以下为推荐方案：

- [x] DM 字段只用于展示和导出，不参与 issue matching。
- [x] 单条 issue 只显示该 issue 引用的 DM 变量。
- [x] Rule ID Check 使用该 Rule 下所有 issue 的 DM 变量 union。
- [x] DM 变量在结果中使用 `DM_` 前缀，例如 `DM_RCFIDTC`。
- [x] DM merge 使用当前 domain.USUBJID = DM.USUBJID。
- [x] DM `USUBJID` 重复时不复制当前 records，显示 ambiguous 提示。
- [x] DM domain 不可用时不改变 matching 结果，但 Result View/Export 明确报告 enrichment unavailable。

确认后再开始 DM1–DM5 施工。

## 13. 文件变更清单

本功能不新建独立应用，也不把 DM matching 逻辑加入现有 matcher。建议采用“两个新辅助模块 + 修改现有边界文件”的方式。

### 13.1 建议新建文件

#### sidecar：DM 变量解析

```text
sidecars/p21-issue-explorer/src/p21_issue_explorer/report/dm_variables.py
```

职责：

- 解析 `DM:RCFIDTC` 形式的 report 变量；
- 返回 DM domain、原始变量名和用于展示的 `DM_` 列名；
- 只做变量解析，不执行 matching，也不处理 DM records。

#### Viewer：DM 展示 merge

```text
clinical_data_viewer/integrations/p21/dm_enrichment.py
```

职责：

- 接收当前 domain source、DM source、USUBJID 和 DM 变量列表；
- 检查 DM 变量和 USUBJID；
- 按 `USUBJID` 附加 DM 展示字段；
- 处理缺失变量、缺失 USUBJID 和重复 USUBJID；
- 被 Result View 和 Excel Export 共同复用。

### 13.2 sidecar 需要修改的现有文件

```text
sidecars/p21-issue-explorer/src/p21_issue_explorer/models/view_request.py
```

在单条 issue 和 Rule ID result request 中增加 `dm_domain`、`dm_variables`。

```text
sidecars/p21-issue-explorer/src/p21_issue_explorer/ui/explorer_page.py
```

增加 DM Domain 选择框，并在单条 issue、Rule ID 全部 records、Excel export 中生成需要的 DM 变量列表。

```text
sidecars/p21-issue-explorer/src/p21_issue_explorer/ipc_client.py
```

复用已有 workspace context 能力，获取当前 SAS Viewer 已打开的 dataset 列表，并传递带 DM 信息的 request。

```text
sidecars/p21-issue-explorer/src/p21_issue_explorer/ui/main_window.py
```

接收/刷新 workspace context，显示 DM domain unavailable、DM enrichment unavailable 等状态。

### 13.3 SAS Viewer 需要修改的现有文件

```text
clinical_data_viewer/integrations/p21/result_view.py
```

扩展 `P21ResultSpec` 和 `P21ResultBuilder`，在生成 P21 Result View 时调用 DM enrichment，追加 DM 列。

```text
clinical_data_viewer/integrations/p21/excel_export.py
```

读取 DM domain 和 DM 变量列表，调用同一个 DM enrichment 逻辑，并把 DM 列写入对应 Rule sheet。

```text
clinical_data_viewer/integrations/p21/host.py
```

在 result request 和 export request 边界解析 `dm_domain`、`dm_variables`，通过现有 dataset resolver 获取 DM source。

```text
clinical_data_viewer/ui/main_window.py
```

原则上只复用现有 workspace context 和 dataset resolver；除非现有 Result View 入口需要额外传递字段，不新增 P21 业务逻辑到主窗口。

### 13.4 测试文件

建议新增：

```text
sidecars/p21-issue-explorer/tests/unit/test_dm_variables.py
tests/test_p21_dm_enrichment.py
```

并修改：

```text
sidecars/p21-issue-explorer/tests/unit/test_ui_models.py
sidecars/p21-issue-explorer/tests/unit/test_explorer_ui.py
sidecars/p21-issue-explorer/tests/unit/test_ipc_client.py
tests/test_p21_integration.py
tests/test_p21_excel_export.py
```

现有 matching 测试和 matcher 文件不修改，确保 Value Match / Record Match 逻辑边界清晰。
