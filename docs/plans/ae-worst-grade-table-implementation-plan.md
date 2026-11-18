# AE SOC/PT/Worst Grade Table 扩展设计与施工计划

本文档依据 `Treatment-emergent Adverse Events by System Organ Class,
Preferred Term and Worst Grade` shell，以及
`docs/table-shell-builder-codegen-gallery-execution-playbook.md` 编写。

计划状态：**业务逻辑尚未确认，未批准作为正式生产 contract**。

本文档仅记录候选业务规则、技术边界和待确认内容。Worst Grade 推导范围、grade variable
与 level mapping、Fatal、exact/threshold/Missing/零频行、分母及 drill-down universe 均须
重新完成业务确认；现有 shell 或预览仅作为版式参考。明确批准前，不得将该扩展用于正式
分析或把下文候选规则视为已验收 contract。

## 1. 候选目标与边界（待业务确认）

本需求不建立新的顶层 Builder，也不增加独立 Gallery 卡片。它在现有 **Adverse Events**
模块中增加第二种布局：

```text
AE Table Builder
├── SOC / Preferred Term                  原有模式
└── SOC / Preferred Term / Worst Grade    新模式
```

必须满足：

- 原有 SOC/PT AE Table 的业务逻辑、JSON、Python 结果、SAS 输出和 drilldown 不改变；
- 新模式复用现有 AE Source、Treatment、Population N、Total、SOC/PT 排序和百分比设置；
- 新模式增加 Worst Grade、Fatal、threshold rows、Missing、零频补行和对应 drilldown；
- Gallery 的现有 Adverse Events 卡片保留原图，并增加第二张可翻页 shell；
- 用户在第二张 shell 上点击 `Open Builder` 时，同一个 AE Builder 自动预选 Worst Grade
  布局；
- 不修改 PROC MEANS、Categorical、Rule-based、Baseline Characteristics、Shift Table、
  Change from Baseline、Listing 或其他分析模块的业务语义。

## 2. 为什么扩展 AE Table，而不是建立新模块

现有 AE Table 已经提供本 shell 所需的大部分基础能力：

- AE Source 和独立 Dataset Filter；
- `USUBJID` distinct-subject numerator；
- SOC → PT 两层 runtime hierarchy；
- Treatment 横向列；
- ADSL Population N 或 same-universe denominator；
- Total 独立重新计算；
- SOC/PT 按 Total frequency 排序；
- SOC/PT missing policy；
- Python Result、Long Result 和 drilldown；
- JSON configuration 和 Jinja2 SAS Code Generator；
- Gallery 路由和 Analysis Dock 生命周期。

新 shell 的核心新增语义只有：在 Overall、SOC 和 PT scope 内，先为每位受试者推导
Worst Grade，再输出 exact grade、Fatal、threshold 和 Missing 行。因此应保留 AE 模块边界，
在模块内部增加一条隔离的新计算路径。

Shift Table 不适合作为基础，因为 Shift Table 比较 Baseline Grade 与 Post-baseline Grade，
而本表不做 baseline/post shift。Categorical 或 Rule-based 也不能直接复用，因为它们没有
SOC/PT runtime hierarchy 和“每位受试者在每个 scope 先取 worst，再计数”的合同。

## 3. 模块身份

### 3.1 原有模式保持不变

| 字段 | 原有约定 |
| --- | --- |
| Layout key | `soc_pt` |
| Configuration type | `ae_soc_pt_table` |
| Configuration version | `1` |
| Reference engine | `python_ae_soc_pt_v1` |
| SAS output | `work.ae_soc_pt` |
| Gallery preview | `ae_soc_pt.png` |

施工不得把原有 JSON v1 强制升级为新合同，也不得让原有 Generator 依赖 Worst Grade 字段。

### 3.2 新模式

| 字段 | 新约定 |
| --- | --- |
| Layout key | `soc_pt_worst_grade` |
| Configuration type | `ae_soc_pt_worst_grade_table` |
| Configuration version | `1` |
| Reference engine | `python_ae_soc_pt_worst_grade_v1` |
| Result kind | `ae_worst_grade_table` |
| Long result kind | `ae_worst_grade_table_long` |
| Configuration file | `ae_worst_grade_config.json` |
| SAS output | `work.ae_soc_pt_worst_grade` |
| SAS long output | `work.ae_soc_pt_worst_grade_long` |
| Gallery card | 现有 `Adverse Events` |
| Gallery category/tags | `Safety`、`Categorical` |
| Packaged shell | `ae_soc_pt_worst_grade.docx/.png` |

## 4. Shell 的最终行结构

第一版按下列层级输出：

```text
Number of subjects reporting treatment-emergent adverse events

Any system organ class
    Any preferred term
        Grade = 1
        Grade = 2
        Grade = 3
        Grade = 4
        Fatal
        Grade ≥ 2
        Grade ≥ 3
        Grade ≥ 4
        Missing

System organ class 1
    Any preferred term
        完整 Worst Grade 行

    Preferred term 1.1
        完整 Worst Grade 行

    Preferred term 1.n
        完整 Worst Grade 行
```

对每一个 runtime SOC 重复 SOC block，对每一个 SOC 内的 runtime PT 重复 PT block。

### 4.1 Row type

Long Result 和 drilldown 必须保存明确的 row type，至少包括：

| Row type | 含义 |
| --- | --- |
| `any_ae` | 所有符合 Dataset Filter 的 TEAE 受试者 |
| `any_soc` | 应用 SOC missing policy 后的所有 SOC |
| `any_pt` | 应用 SOC/PT missing policy 后的所有 PT |
| `overall_grade` | Overall/Any PT scope 的 Worst Grade rule |
| `soc` | 一个 SOC 的 distinct subjects |
| `soc_any_pt` | 一个 SOC 内应用 PT missing policy 后的任意 PT |
| `soc_grade` | 一个 SOC scope 的 Worst Grade rule |
| `pt` | 一个 SOC/PT 的 distinct subjects |
| `pt_grade` | 一个 SOC/PT scope 的 Worst Grade rule |

`any_soc` 与 `any_pt` 即使在完整编码数据中人数相同，也不得在 Engine 中合并，因为不同
missing policy 下它们可能不同，而且 shell 明确要求两级展示。

### 4.2 缩进

推荐固定缩进：

| Row | Indent |
| --- | ---: |
| Any AE / Any SOC / SOC | 0 |
| Any PT / PT | 1 |
| Grade/Fatal/Threshold/Missing | 2 |

结果中保存数值 `indent`，由 Result Writer 统一转换成显示空格；Engine 不直接拼接空格。

## 5. Source、变量和筛选合同

### 5.1 Analysis Source

Source 通常为 ADAE，但不得根据 dataset name 写死。用户继续选择已打开且加载完成的 Source。

新模式需要以下角色：

| Role | 常见变量 | 说明 |
| --- | --- | --- |
| Subject ID | `USUBJID` | 第一版继续固定为 `USUBJID` |
| Treatment | `TRTA` | Analysis treatment，横向展开 |
| SOC | `AEBODSYS` | Runtime 第一层 hierarchy |
| PT | `AEDECOD` | Runtime 第二层 hierarchy |
| Grade | `AETOXGR` | 非 Fatal Grade 的 raw value |
| Fatal variable | `AEOUT` | 用于 Fatal condition |
| Fatal value | `FATAL` | 与 Fatal variable 组成 typed equality condition |

第一版 Fatal 使用“变量 + 单个 raw value”，不开放任意 Fatal expression，避免 Fatal AST、
Grade AST 和普通 Dataset Filter 的责任重叠。未来如业务需要多个 Fatal values，再升级合同。

### 5.2 Dataset Filter

继续复用现有 SAS-like Filter Engine，例如：

```text
TRTEMFL = 'Y'
```

固定处理顺序：

```text
Source
    → Dataset Filter
    → nonmissing USUBJID
    → Treatment validation
    → SOC/PT missing policy
    → Fatal/Grade normalization
    → subject-level worst grade
    → counts and display shell
```

Dataset Filter 不得自动追加 `TRTEMFL='Y'`。Builder 可以显示 placeholder，但实际条件由用户
明确输入并保存到 JSON。

### 5.3 Population N

继续复用现有 AE Table denominator：

- `Population N (ADSL)`；或
- `Same-universe N`。

Population 模式继续允许：

- 独立 Population Dataset；
- 独立 Population Treatment Variable；
- 独立 Population WHERE；
- Analysis Treatment 与 Population Treatment 变量名不同；
- 每个 Treatment 的 distinct `USUBJID`；
- Total N 独立 distinct `USUBJID`，不把各组 N 相加。

百分比分母在所有 SOC/PT/Grade 行均使用对应 treatment 的同一 Header N。

## 6. Grade、Fatal 和 Worst Grade 合同

### 6.1 Grade levels

用户从 Grade Variable 的非缺失 raw levels 中选择并维护：

| 字段 | 示例 | 说明 |
| --- | --- | --- |
| Raw value | `1` | 与 source 比较的 typed value |
| Display label | `Grade = 1` | Exact Grade 行 label |
| Rank | `1` | Worst Grade 和 threshold 判断使用 |
| Order | `1` | Exact Grade 行显示顺序 |

Grade raw value 可以是 character 或 numeric。Engine 和 SAS 不得通过字符串大小猜 Grade
顺序；必须使用用户保存的 Rank。

第一版要求：

- selected Grade raw values 唯一；
- Rank 为正整数且唯一；
- Order 为正整数且唯一；
- 至少选择一个非 Fatal Grade level；
- 未配置且非缺失的 Grade raw value不能静默忽略，Run 前必须报告并阻止，提示用户补充
  Grade mapping 或调整 Dataset Filter。

### 6.2 Fatal

Fatal 由用户选择的 typed condition 决定：

```text
Fatal Variable = AEOUT
Fatal Value    = FATAL
```

优先级：

```text
if AEOUT = 'FATAL' then normalized grade = Fatal
else if AETOXGR matches configured level then normalized grade = configured rank
else if AETOXGR is missing then normalized grade = Missing candidate
else configuration error
```

明确约定：

- Fatal 不依赖 `AETOXGR=5`；
- 程序不得自动把 Grade raw value `5` 推断为 Fatal；
- 同一 scope 内只要受试者存在一条 Fatal record，Worst Grade 就是 Fatal；
- Fatal 是最高 rank；
- Fatal 进入所有已选择且 threshold 小于等于 Fatal rank 的 `Grade ≥ x` 行；
- Fatal 受试者不再进入任何 exact Grade 1–4 行；
- Fatal record 的 Grade 变量即使缺失，也仍判定为 Fatal。

### 6.3 Subject-level Worst Grade

Engine 必须先按下列三个 scope 推导每位受试者的 Worst Grade：

```text
Overall scope:
    Treatment + USUBJID

SOC scope:
    Treatment + SOC + USUBJID

PT scope:
    Treatment + SOC + PT + USUBJID
```

处理规则：

1. scope 中存在 Fatal record：Worst Grade = Fatal；
2. 否则在所有 configured nonmissing Grade records 中取最大 Rank；
3. 没有 Fatal，且 scope 内所有 Grade 都缺失：Worst Grade = Missing；
4. subject 在同一 scope 有多条相同 Grade records，只保留一次 subject contribution；
5. exact Grade 行在同一 scope 内互斥；
6. threshold 行允许同一 subject 同时进入多个 threshold。

示例：

```text
Subject 001, same PT: Grade 1, Grade 2, Grade 3
    Exact Grade = 3
    Grade ≥ 2   = Yes
    Grade ≥ 3   = Yes
    Grade ≥ 4   = No

Subject 002, same PT: Grade 4, AEOUT=FATAL
    Exact Grade = Fatal
    Grade ≥ 2   = Yes
    Grade ≥ 3   = Yes
    Grade ≥ 4   = Yes

Subject 003, same PT: Grade missing, Grade missing
    Exact Grade = Missing
```

### 6.4 Threshold rows

第一版提供用户可选择的 threshold rows。参考 shell 默认选择：

```text
Grade ≥ 2
Grade ≥ 3
Grade ≥ 4
```

每个 threshold 保存：

- threshold rank；
- display label；
- display order。

threshold 必须引用一个已经配置的 Grade rank。Fatal 作为最高 rank自动包含。不得通过 raw
value 的数值比较实现 threshold。

### 6.5 Missing row

用户确认所有 scope 始终展示 Missing 行。Missing 的定义是：

- subject 在该 scope 有符合分析条件的 AE；
- 没有 Fatal；
- 所有相关 records 的 Grade 均 missing。

如果同时有非缺失 Grade 和 missing Grade，取最高非缺失 Grade，不进入 Missing。

## 7. Count、Total、零频和显示合同

### 7.1 Numerator

所有 cell 使用 distinct `USUBJID`，不是 AE record count：

```text
n = number of distinct subjects whose derived worst grade satisfies the row rule
```

### 7.2 Total

Treatment Total 必须基于所有已选择 treatment records重新推导 subject-level Worst Grade 并
重新 distinct-count，不能把 treatment cells 相加。

虽然常规平行组研究中一个受试者通常只属于一个 Treatment，Engine 和 SAS 仍必须执行独立
Total 合同，不能依赖这一假设。

### 7.3 Zero rows

每个 Overall、SOC 和 PT block 必须始终输出完整 Grade row shell：

- 所有 configured exact Grade；
- Fatal；
- 所有 selected thresholds；
- Missing。

没有贡献受试者时显示：

```text
0 (0.0)
```

如果 denominator 为 0，则沿用现有 AE Table 的 zero denominator display：

```text
0 (—)
```

### 7.4 Percentage

```text
percentage = 100 × distinct contributing subjects / treatment Population N
```

继续支持 0–4 位百分比小数和 half-up rounding。Python 与 SAS 必须使用同一 JSON display
contract。

## 8. SOC/PT missing 和排序

### 8.1 SOC/PT missing

继续复用原 AE Table 的每层 policy：

- `exclude`；
- `uncoded`。

含义：

- `Any system organ class` 使用应用 SOC policy 后的 records；
- `Any preferred term` 使用应用 SOC 和 PT policy 后的 records；
- SOC block 的 `Any preferred term` 与 SOC Grade rows使用应用 PT policy 后的 records；
- PT block 使用该具体 PT；
- `uncoded` 必须合并真实 missing 和 literal `Uncoded` 的现有语义，并由 drilldown 正确还原。

### 8.2 SOC/PT 排序

继续沿用现有 runtime rule：

```text
SOC: total-frequency descending, alphabetical tie-breaker
PT:  within SOC, total-frequency descending, alphabetical tie-breaker
```

排序频数使用该 SOC/PT 的任意 Grade distinct subjects，不使用某一个 Grade row 的频数。

Grade rows只按用户配置的 `order`，不按频数排序。

JSON 同时保存：

- reusable sort rule；
- 本次 Python run 的 resolved hierarchy snapshot，仅供审计和 review。

SAS Generator 必须在运行时重新计算排序，不能把 snapshot 写死。

## 9. Builder UI 规划

### 9.1 Layout 选择

在 AE Builder Source 区域增加：

```text
Table Layout
    SOC / Preferred Term
    SOC / Preferred Term / Worst Grade
```

默认仍为原有 `SOC / Preferred Term`。选择原模式时，页面和 selection 必须与当前行为一致。

### 9.2 Worst Grade 配置区

仅在新模式显示：

```text
Worst Grade
    Grade Variable          [AETOXGR]
    Load Grade Levels       [button]
    Grade Levels            [raw | label | rank/order]
    Move Up / Move Down

Fatal
    Fatal Variable          [AEOUT]
    Fatal Value             [FATAL]
    Fatal Label             [Fatal]

Threshold Rows
    [x] Grade ≥ 2
    [x] Grade ≥ 3
    [x] Grade ≥ 4

Missing
    [x] Include Missing row   第一版固定选中且不可关闭
    Missing Label            [Missing]
```

Grade levels 必须允许集中编辑 label 和排序。UI 不为 Fatal 自动生成 Grade raw value `5`。

### 9.3 状态保存

以下操作不得静默清空新模式配置：

- Dataset Tab 切换；
- Source refresh；
- Source 暂时不可用；
- Gallery 再次打开同一个 Builder；
- Builder busy/unbusy；
- 生成 Result 后返回 Builder。

只有用户点击 `Clear` 才恢复默认 layout 和 Grade 配置。

### 9.4 Compact layout

继续使用现有可滚动 Analysis Dock。Worst Grade 配置不得把 Builder 撑宽；按钮使用两列或
纵向布局，保证窄 Dock 下 Run、SAS Code 和 Clear 均可到达。

## 10. Python 实现隔离方案

为了保护原逻辑，不把 Worst Grade 判断塞进现有 `AeTableEngine.run()` 的每一个分支。

推荐结构：

```text
clinical_data_viewer/ae_table/
├── models.py
├── engine.py                    原有 AeTableEngine 不改语义
├── worst_grade_models.py        新合同
├── worst_grade_engine.py        新 reference engine
├── worst_grade_result_store.py  新 result/long/cell map
├── worst_grade_configuration.py 新 JSON v1
└── worst_grade_drilldown.py     新 derived-subject drilldown
```

共享纯函数仅限：

- treatment level resolution；
- SOC/PT missing normalization；
- Population denominator；
- display percentage formatting；
- typed raw value helpers。

若抽取共享 helper，会先用原有 AE regression tests 锁住行为；不得为了减少文件数量而修改原
AE Engine 的行结构或 count semantics。

## 11. Python Reference Engine 算法

推荐分成五个明确阶段：

### 11.1 Resolve

- 验证 source/population metadata；
- 解析 Dataset Filter 和 Population WHERE；
- resolve Treatment levels；
- 验证 Grade/Fatal storage type 与 typed values；
- 检测未配置的非缺失 Grade values并阻止运行。

### 11.2 Normalize records

将每条 eligible AE record 规范化为：

```text
subject
treatment key/raw/label
normalized SOC
normalized PT
grade state: ranked | fatal | missing
grade rank
source row identifier
```

### 11.3 Derive subject-scope worst

分别生成：

```text
overall_subject_worst
soc_subject_worst
pt_subject_worst
```

每行代表一个 `Treatment + Scope + USUBJID`，而不是一个 AE record。

### 11.4 Aggregate

从 subject-scope worst 生成：

- exact Grade subject sets；
- Fatal subject set；
- threshold subject sets；
- Missing subject set；
- Any AE/SOC/PT subject sets；
- Treatment Total subject sets。

### 11.5 Materialize

- 按 resolved SOC/PT hierarchy 构造完整 row shell；
- 为每行 × Treatment/Total 填入 distinct n、denominator 和 percentage；
- 零频行不得省略；
- 写 wide Result、Long Result、cell map 和 derived subject-scope table；
- 保存 configuration JSON。

## 12. Result、Long Result 和 Drilldown

### 12.1 Wide Result

保持现有 AE 视觉结构：

```text
ITEM | TRT_1 | TRT_2 | ... | TOTAL
```

Header label：

```text
Drug A (N=123) n (%)
```

### 12.2 Long Result

至少保存：

```text
ROW_ORDER
TRT_ORDER
ROW_TYPE
SCOPE_TYPE
SOC
PT
GRADE_RULE_TYPE
GRADE_RAW
GRADE_RANK
THRESHOLD_RANK
ITEM
INDENT
TRT
FREQ
DENOM
PCT
DATASET_FILTER
DENOMINATOR_TYPE
COUNT_TYPE
COUNT_VARIABLE
```

### 12.3 Derived subject-scope table

Worst Grade drilldown 不能只对 source 添加 `AETOXGR=<value>`，因为一个受试者可能同时有
Grade 1、2、3，而其 Worst Grade 只能是 3。

Result SQLite 中应保存一个规范化的 derived table，例如：

```text
ae_worst_grade_subject_scope
    treatment_json
    scope_type
    soc_json
    pt_json
    subject_json
    worst_type
    worst_rank
```

该表是本次 Result snapshot 的组成部分，用来精确定位 contributing subjects。

### 12.4 Cell drilldown

用户确认的行为：

1. 根据 result cell map 找到 treatment、scope 和 Grade rule；
2. 在 derived subject-scope table 中得到满足该 rule 的受试者；
3. 返回这些受试者在对应 Overall/SOC/PT scope 内的全部 eligible AE records；
4. 不只返回 raw Grade 等于显示 Grade 的那一条记录；
5. Total cell 使用独立 Total subject set；
6. Missing row返回所有 Grade missing且没有 Fatal 的 contributing subjects；
7. Denominator drilldown 继续只使用 Population contract，不附加 SOC/PT/Grade 条件。

Drilldown dialog 继续支持 records、subjects、denominator subjects；标题必须说明 scope 和
Grade rule。

## 13. Configuration JSON v1

新模式使用独立 type，不修改 `ae_soc_pt_table` v1。推荐核心结构：

```json
{
  "type": "ae_soc_pt_worst_grade_table",
  "version": 1,
  "input": {},
  "variables": {},
  "dataset_filter": {},
  "hierarchy": {
    "type": "soc_pt_worst_grade",
    "soc_variable": "AEBODSYS",
    "pt_variable": "AEDECOD",
    "missing": {}
  },
  "grade": {
    "variable": "AETOXGR",
    "levels": [
      {"raw": "1", "label": "Grade = 1", "rank": 1, "order": 1}
    ],
    "fatal": {
      "variable": "AEOUT",
      "value": "FATAL",
      "label": "Fatal",
      "precedence": "highest"
    },
    "thresholds": [
      {"rank": 2, "label": "Grade >= 2", "order": 6}
    ],
    "missing": {
      "enabled": true,
      "label": "Missing",
      "definition": "all_grade_values_missing_and_not_fatal"
    }
  },
  "count": {"type": "distinct", "variable": "USUBJID"},
  "treatment": {},
  "denominator": {},
  "rows": {},
  "sort": {},
  "total": {
    "enabled": true,
    "method": "rederive_worst_then_distinct_subjects"
  },
  "calculation": {
    "reference_engine": "python_ae_soc_pt_worst_grade_v1",
    "worst_scope": ["overall", "soc", "pt"],
    "fatal_in_thresholds": true,
    "zero_rows": "complete_grade_shell"
  },
  "display": {},
  "drilldown": {
    "enabled": true,
    "method": "derived_subject_scope"
  },
  "targets": {"sas": {}}
}
```

实际 JSON 必须保存 typed raw values，不能把 numeric Grade 转为 character。Filter 和 Fatal
value 的 storage type 必须来自 metadata。

## 14. SAS Code Generator 规划

### 14.1 隔离

新增：

```text
clinical_data_viewer/codegen/sas/ae_worst_grade_generator.py
clinical_data_viewer/codegen/sas/templates/ae_worst_grade.sas.j2
```

现有 `ae_table_generator.py` 和 `ae_table.sas.j2` 不改计算结构。共享 SAS-safe name/literal 和
Filter AST renderer，但不把新模式实现成原模板中的大量 `{% if worst_grade %}`。

### 14.2 推荐 SAS 流程

```text
1. Population N
2. Prepare filtered ADAE source
3. Map Grade raw values to grade_rank; AEOUT=FATAL overrides Grade
4. Derive subject-level worst for Overall, SOC and PT
5. Expand exact/Fatal/threshold/Missing contribution rows
6. Count distinct USUBJID by Treatment and independent Total
7. Resolve SOC/PT frequency order
8. Build complete SOC/PT/Grade shell and left join counts once
9. Format n (%) once
10. Produce long and final wide datasets
11. Apply final labels and clean intermediate work datasets
```

### 14.3 SAS 语义要求

- `AEOUT='FATAL'` 判断在 Grade mapping 之前；
- 不推断 `AETOXGR=5` 为 Fatal；
- `PROC SQL max(grade_rank)` 只可用于 nonfatal ranked records；Fatal 必须有明确 override；
- all-missing scope 必须保留为 Missing，不能被 SQL `max()` 静默丢失；
- thresholds 基于 configured rank，不比较 raw Grade；
- Total 独立重新推导 Worst Grade；
- SOC/PT sorting 在 runtime 根据新数据重算；
- 零频 Grade 行通过完整 shell补齐；
- Population N 使用现有 distinct-subject contract；
- generated variable 和 work dataset 名保持简短、可读；
- source-derived work dataset 使用实际 source member 名；
- 最终 label 集中在最后数据集；
- SAS Generator 不执行 SAS，只提供可审阅程序。

### 14.4 Review fixture

建立独立 fixture：

```text
tests/fixtures/sas_codegen/ae_worst_grade/
├── ae_worst_grade_config.json
└── ae_worst_grade_generated.sas
```

必须由固定 JSON 通过生产 Generator 实际生成，不手工维护一份与模板脱节的伪程序。

## 15. Gallery 与 shell 资源

### 15.1 资源文件

原 shell 保留：

```text
clinical_data_viewer/assets/shells/ae_soc_pt.docx
clinical_data_viewer/assets/shells/ae_soc_pt.png
```

新增：

```text
docs/shells/ae-soc-pt-worst-grade-shell.docx
clinical_data_viewer/assets/shells/ae_soc_pt_worst_grade.docx
clinical_data_viewer/assets/shells/ae_soc_pt_worst_grade.png
```

执行顺序：

1. 依据用户参考图制作黑白三线表 DOCX；
2. 将干净版本发给用户 review；
3. 用户批准后渲染 PNG；
4. 裁掉表格下方无内容空白，但不降低源图清晰度；
5. 同步 packaged DOCX/PNG；
6. 通过 shell asset tests 验证。

### 15.2 同一卡片多页

Adverse Events 卡片配置：

```text
preview_paths = (
    ae_soc_pt.png,
    ae_soc_pt_worst_grade.png,
)
```

页序固定：

1. SOC/PT 原表；
2. SOC/PT/Worst Grade 新表。

上一页/下一页、页码、Fit to Window 和清晰度行为复用现有 Preview Dialog。

### 15.3 Preview 对应 Builder layout

不能继续只把统一 `ae_table` key 发给 Controller，否则第二页无法自动预选 Worst Grade。

采用向后兼容的 page route：

```text
Page 1 route key: ae_table
Page 2 route key: ae_table_worst_grade
```

`TableShell` 增加可选的 per-preview route tuple；没有配置时所有页面继续使用原 card key，
因此 PROC MEANS Vertical 等现有多页卡片不受影响。

Controller：

- `ae_table` → 通过现有 `MainWindow.show_ae_table_builder()` 打开并保留默认布局；
- `ae_table_worst_grade` → 仍通过 MainWindow 的公开入口显示 Dock，然后要求 AE module
  controller将 Layout 切换为 `soc_pt_worst_grade`；
- 不从 Gallery 直接调用内部 Builder widget；
- 不复制 Dock 宽度、显示或 raise 逻辑。

## 16. Controller 与生命周期

`MainWindow` 只负责：

- 显示 Analysis Dock；
- 激活 AE Builder tab；
- 接收可选 layout request并转发给 AnalysisController。

AE module controller 负责：

- 根据 selection.layout 选择原 Engine 或 Worst Grade Engine；
- 保存独立 result context；
- 构造 JSON；
- 路由到对应 SAS Generator；
- cell/header drilldown；
- source/population close blocker；
- busy state 和错误提示。

从 Gallery 第二页打开 Builder 时只切换 layout，不清空用户已经维护的 Grade 配置。若 Builder
正在运行，应保持 busy protection，不能中途切换。

## 17. 测试矩阵

### 17.1 原 AE Table 防回归

必须先运行并保持：

- 现有 `tests/test_ae_table.py`；
- 现有 `tests/test_ae_table_sas_codegen.py`；
- 现有 AE Builder/UI tests；
- 原 `ae_soc_pt` Gallery preview 和 route tests。

任何原有断言变化都必须解释；不得通过删除或放宽旧测试来让新模式通过。

### 17.2 Worst Grade Engine

至少覆盖：

1. 同一 subject 同一 PT 有 Grade 1/2/3，exact 只进入 Grade 3；
2. 上述 subject 同时进入 ≥2 和 ≥3，不进入 ≥4；
3. `AEOUT='FATAL'` 覆盖 Grade 4；
4. Fatal 进入 ≥2、≥3、≥4；
5. raw Grade `5` 在没有 Fatal condition 时不自动成为 Fatal；
6. 全部 Grade missing且没有 Fatal进入 Missing；
7. 同时有 nonmissing 和 missing Grade 时不进入 Missing；
8. Overall、SOC、PT 三个 scope 分别取 worst；
9. 一个 subject 在不同 SOC/PT 可有不同 Worst Grade；
10. 重复 AE records 不重复计 subject；
11. zero exact/Fatal/threshold/Missing rows仍输出；
12. SOC/PT `exclude` 和 `uncoded`；
13. Treatment Total 独立重新推导；
14. Population Treatment Variable 与 Analysis Treatment Variable 名称不同；
15. character Grade；
16. numeric Grade；
17. 未配置 nonmissing Grade value 阻止运行；
18. 0–4 位百分比格式；
19. frequency sort 和 alphabetical tie-breaker；
20. source/population incomplete 时阻止运行。

### 17.3 Drilldown

至少覆盖：

- exact Grade cell返回 derived worst 满足 exact rule 的 subjects；
- threshold cell返回所有满足阈值的 subjects；
- Fatal cell返回 `AEOUT=FATAL` 贡献 subjects；
- Missing cell不混入存在 nonmissing Grade 的 subject；
- drilldown records包含 contributing subject 在对应 scope 的全部 eligible AE records；
- SOC、PT、Overall scope正确；
- Treatment Total正确；
- denominator drilldown不带 SOC/PT/Grade 条件；
- source/filter snapshot lifecycle正确。

### 17.4 JSON 和 SAS Codegen

至少覆盖：

- type/version/reference engine；
- typed Grade/Fatal raw values；
- Filter AST；
- fatal precedence；
- threshold rank；
- complete zero shell；
- runtime SOC/PT sort；
- independent Total；
- Population N；
- long/final output names；
- fixture JSON 与实际 Generator 输出完全一致；
- merged source 在未支持时明确拒绝；
- 无硬编码 `AETOXGR`、`AEOUT`、`TRTA`、SOC/PT values。

### 17.5 Builder 和 Gallery

至少覆盖：

- 默认仍为原 SOC/PT layout；
- 选择 Worst Grade 才显示新配置；
- compact dock 可滚动且所有按钮可达；
- source refresh 保留合法配置；
- source close不静默清空；
- Clear 恢复默认；
- Gallery 原 AE shell 保留；
- 第二张 shell 可翻页；
- 第二页 `Open Builder` 预选 Worst Grade；
- 第一页 `Open Builder` 保持原模式；
- Analysis Dock 原本隐藏时仍真正显示；
- DOCX/PNG 均打包且 PNG 可加载；
- 其他多页 Gallery 卡片 route 不受影响。

### 17.6 全量验证

完成后运行：

```text
focused AE/Worst Grade tests
related controller/UI/Gallery tests
full unittest discovery
Ruff
compileall
git diff --check
```

自动测试不能替代真实 SAS。最终生成的 fixture SAS 必须先发给用户 review，再在可用 SAS 环境
运行并与 Python reference result逐 cell 核对。

## 18. 分阶段施工顺序

### Phase 0：Shell 和合同冻结

1. 根据参考图制作干净 DOCX；
2. 用户 review shell；
3. 冻结行层级、Grade mapping、Fatal、threshold、Missing 和 denominator；
4. 暂不接入 Gallery。

### Phase 1：Domain Config 和 JSON

1. 新增 Worst Grade domain config；
2. 实现 metadata/type validation；
3. 实现独立 JSON v1；
4. 添加 JSON roundtrip/contract tests；
5. 不修改原 AE JSON v1。

### Phase 2：Python Reference Engine

1. normalize AE records；
2. 推导 Overall/SOC/PT subject-level worst；
3. 构造 exact/Fatal/threshold/Missing subject sets；
4. 构造完整 zero-row shell；
5. 实现 independent Total；
6. 完成 focused engine tests。

### Phase 3：Result、Long Result 和 Drilldown

1. 写 wide/long result；
2. 保存 derived subject-scope table；
3. 保存 cell/header maps；
4. 实现 records/subjects/denominator drilldown；
5. 完成 snapshot/lifecycle tests。

### Phase 4：Builder 和 Controller

1. 增加 Layout selector；
2. 增加 Worst Grade 条件式 UI；
3. Controller 分发两种 Engine；
4. 保持原模式默认和现有状态；
5. 完成 compact/source refresh/busy/clear tests。

### Phase 5：SAS Code Generator

1. 新建独立 Generator/Jinja template；
2. 建立固定 JSON fixture；
3. 实际生成 review SAS；
4. 完成 codegen structure/contract tests；
5. 发给用户逐段 review；
6. 用户批准后再做 SAS 实机验证。

### Phase 6：Gallery 和 packaged shell

1. 渲染批准后的 DOCX/PNG；
2. 增加 AE card 第二页；
3. 增加 per-preview route；
4. 第二页预选 Worst Grade layout；
5. 完成 asset/preview/route/Dock tests。

### Phase 7：全量回归与独立提交

1. 运行 focused、related 和 full tests；
2. Ruff、compileall、diff check；
3. 检查仅包含 AE Worst Grade范围内文件；
4. 报告真实测试状态；
5. 用户明确要求后再 commit/push。

## 19. 停止条件

出现下列任一情况必须停止并请求用户确认，不得自行扩大范围：

- 必须改变原 `ae_soc_pt_table` v1 才能实现；
- 必须改变原 AE Engine 的 SOC/PT count、sort、Total 或 missing semantics；
- Fatal 需要多个变量或任意复杂表达式；
- Grade raw value 与 Rank 无法由用户明确映射；
- 用户希望 Fatal 不进入某些 threshold；
- 用户希望 exact Grade 统计“发生过该 Grade”而不是 subject-level Worst Grade；
- Missing 定义改成“存在任意 missing record”；
- Treatment 需要 Down Rows；
- 需要 inferential statistics、p-value 或 confidence interval；
- drilldown 需要只显示决定 Worst Grade 的单条 record，而不是相关 scope 的全部 records；
- 需要修改其他 Builder 或共享业务 contract；
- Python 与真实 SAS 结果不一致。

## 20. 交付物

最终交付应包括：

- 经用户批准的三线表 DOCX 和裁剪 PNG；
- 同一 AE Gallery 卡片的第二张 preview；
- Gallery page-to-layout route；
- AE Builder Worst Grade layout；
- 独立 Worst Grade domain config；
- Python reference engine；
- wide/long result；
- derived subject-scope drilldown；
- JSON v1；
- 独立 Jinja2 SAS Generator；
- 固定 review JSON 和实际生成的 SAS；
- 原 AE 防回归测试与新模式完整测试；
- focused/full test、Ruff、compileall、diff-check 证据；
- 一个范围仅限 AE Worst Grade扩展的独立 commit。

在用户明确批准本计划并要求开始前，不进入 Phase 0 或任何代码施工。
