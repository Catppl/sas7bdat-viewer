# AE Preferred Term Only Table 扩展设计与施工计划

本文档依据用户提供的 `Treatment-emergent Adverse Events ... by Preferred Term`
shell，以及 `docs/table-shell-builder-codegen-gallery-execution-playbook.md` 编写。

计划状态：**业务规则已确认；Shell DOCX/PNG 已生成，等待 Shell 验收；程序实施尚未开始**。

当前审阅文件：

- `docs/shells/ae-pt-only-shell.docx`
- `docs/shells/ae-pt-only-shell.png`

本阶段只完成现状分析、业务 contract 草案和施工边界，不修改现有 AE Python Engine、
Builder、JSON、SAS Generator、Gallery 路由或打包资产。用户明确批准后才能进入实施阶段。

## 1. 结论

这张表应作为现有 **Adverse Events** 模块的第三种布局，而不是建立新的顶层 Builder：

```text
AE Table Builder
├── SOC / Preferred Term
├── Preferred Term Only
└── SOC / Preferred Term / Worst Grade
```

理由：新 shell 与现有普通 AE Table 使用相同的 source、Dataset Filter、Treatment、
Population N、distinct `USUBJID`、`n (%)`、Total、Missing PT、drill-down 和 SAS Code
Generator。唯一核心差异是层级由 `SOC → PT` 改为直接按 `PT` 汇总。

施工必须保持以下隔离原则：

- 现有 `SOC / Preferred Term` 是默认布局，结果、JSON 和 SAS 不改变；
- 现有 `SOC / Preferred Term / Worst Grade` 不改变；
- `Preferred Term Only` 使用明确的新 layout/JSON contract，不通过隐藏 SOC 行模拟；
- 不修改 PROC MEANS、Baseline、Categorical、Rule-based、Shift 或其他模块；
- 新 shell 加入现有 AE Gallery 卡片作为第三页，不替换现有两张 shell。

## 2. 参考 shell 的结构转录

参考图包含：

```text
Treatment-emergent Adverse Events ... by Preferred Term

Preferred Term                           [Header 1]
                                         (N = xx)
                                         n (%)

Number of participants reporting
treatment-emergent adverse events        xx (xx.x)

Preferred term 1                         xx (xx.x)
Preferred term 2                         xx (xx.x)
Preferred term n                         xx (xx.x)
```

版式特征：

- 只有 Preferred Term 层级，不显示 SOC；
- 第一行是 `Any TEAE` 汇总行，不是 SOC 行；
- 统计单元格为 distinct participant `n (%)`；
- 表头显示 Population `N`；
- PT 按 Overall frequency 降序，相同频数按字母顺序；
- 图片中的 MTX、具体分析集、MedDRA 版本和日期属于项目级标题/脚注，不应写死到通用
  Engine 或 Gallery shell 中。

## 3. 现有实现差距

当前普通 AE 路径把 SOC 固定为必选合同：

- `AeTableConfig` 要求 `soc_variable` 与 `pt_variable` 都存在；
- Python `_aggregate()` 先建立 SOC，再在 SOC 内建立 PT；
- PT key 当前包含 `(SOC, PT, Treatment)`；
- JSON 固定为 `type=ae_soc_pt_table`、`hierarchy.type=soc_pt`；
- SAS Generator 只接受 `soc_pt`，模板按 SOC 排序后再排 PT；
- drill-down cell map 也把 PT 与 SOC 同时保存；
- Builder 始终显示并校验 SOC variable 和 Missing SOC；
- Gallery 现有 AE 卡片只有普通 SOC/PT 和 Worst Grade 两页。

因此不能只把 SOC 控件或 SOC 结果行隐藏。PT Only 必须直接按 PT 计算，否则同一 PT 在多个
SOC raw value 下可能被拆成多行或重复计数，也会让 Python、SAS 和 drill-down 语义不一致。

## 4. 候选业务 contract

### 4.1 Source 与变量角色

| Role | 推荐约定 |
| --- | --- |
| Analysis Source | 用户选择，通常是 ADAE，但不按 dataset name 写死 |
| Subject ID | 第一版继续固定 `USUBJID` |
| Treatment | 用户选择，沿用现有 AE Treatment variable |
| Preferred Term | 用户选择，常见为 `AEDECOD` |
| SOC | PT Only 模式不选择、不校验、不读取 |
| Dataset Filter | 用户显式输入，例如 `TRTEMFL = 'Y'`，程序不自动追加 |
| Population Dataset | 必选，由用户选择 ADSL，表头大 N 固定从该数据集计算 |
| Population Treatment | 可与 AE source 的 Treatment variable 不同 |
| Population WHERE | 用户显式输入，例如分析集 flag |

### 4.2 行结构

第一版推荐固定为：

```text
Any TEAE（可选，默认显示）
Preferred Term 1
Preferred Term 2
...
Preferred Term n
```

继续复用现有 `Include Any AE row`，并允许用户设置 Any TEAE row label。PT 是否缩进由用户
在 Builder 中选择，而不是由 Engine 固定：

- 不缩进：Long Result 保存 `indent=0`；
- 缩进：Long Result 保存约定的 PT indent，并由 Result Writer 转换成显示空格。

参考 shell 默认建议不缩进，但用户选择必须写入 JSON，Python Result、Long Result 和 SAS
输出使用同一个设置。PT row 保存 `row_type=pt` 和 `pt`，`soc` 为 `null` 或不进入新 contract。

### 4.3 Numerator

**业务已确认：PT 是事件分类层级，但 PT 行的统计单位仍是受试者，不是 AE record 数。**

- Any TEAE：当前 Dataset Filter × Treatment 下至少有一条记录的 distinct `USUBJID`；
- PT：当前 Dataset Filter × Treatment × PT 下的 distinct `USUBJID`；
- 同一受试者同一 PT 有多条事件记录时只计 1 次；
- 同一受试者有多个不同 PT 时，可在每个对应 PT 行各计 1 次；
- Total treatment（若启用）：跨治疗组重新计算 distinct `USUBJID`，不能把各组人数相加；
- 缺失 `USUBJID` 沿用现有 AE contract 排除；
- PT 必须直接由 source 按 PT 分组，不能把 SOC/PT 结果跨 SOC 求和。

### 4.4 Denominator 与百分比

**业务已确认：PT Only 的表头大 N 和百分比分母固定来自用户选择的 ADSL Population
Dataset。**

- 按 Population WHERE × Population Treatment 计算 distinct `USUBJID`；
- Population Treatment variable 可以与 AE source 的 Treatment variable 不同；
- Total N 必须跨 treatment 重新计算 distinct `USUBJID`，不能把各组 N 相加；
- PT Only 不提供 `Same-universe N`，也不使用 ADAE 中有 AE 记录的受试者人数作为大 N；
- 未选择可用的 ADSL Population Dataset 时，Run 和 SAS Code Generator 均应阻止并提示用户。

每个 PT 的显示值为：

```text
100 × PT distinct subject n / 当前列 denominator N
```

`N=0` 时继续显示 `0 (—)`；百分比位数继续使用 Builder 的 0–4 位设置。

### 4.5 Treatment 与 Total

**业务已确认：PT Only 继续保留现有 AE 的通用 Treatment/Total 能力。**

- Treatment levels 横向展开；
- 可选 `Include Total column`；
- 如果数据和筛选后只有一个 treatment/analysis group，结果自然只有一个组列；
- 参考 shell 的单列版式不应把 Engine 限制为只能单组。

这里的 `Any TEAE` 是第一条汇总行，`Total` 是可选的跨治疗组列，两者不能混淆。

### 4.6 Missing PT

复用现有 Missing PT policy，并由用户在 Builder 中明确选择：

- `Exclude`：缺失 PT 不进入 PT rows，但仍可进入 Any TEAE；
- `Show as "Uncoded"`：缺失 PT 形成 `Uncoded` 行。

默认选择 `Show as "Uncoded"`。程序不得因为 PT 缺失而在后台自动删除记录；只有用户明确选择
`Exclude` 时，缺失 PT 才不进入 PT rows。无论选择哪一种策略，符合 Dataset Filter 的记录仍可
进入 Any TEAE 统计。

PT Only 模式不显示 Missing SOC 设置，SOC 缺失不影响任何行。

### 4.7 排序

**业务已确认：PT 按 Overall frequency 降序，频数相同时按字母顺序。**

推荐合同：

1. 为排序单独计算跨所有 treatment 的 PT distinct-subject frequency；
2. 即使用户未显示 Total 列，也仍使用这个隐藏的 Overall sort key；
3. 频数降序；
4. 同频按 PT display value 不区分大小写升序；
5. Python 与 SAS 都在当前 runtime source 上重新计算，不把一次 Python preview 的顺序固化进
   JSON。

Builder 在排序相关区域显示常驻提示，不使用每次运行都弹出的 modal warning：

```text
Preferred Terms are sorted by overall distinct-subject frequency, even when the Total column is hidden.
Ties are sorted alphabetically.
```

该提示只说明已确定的排序规则，不要求用户再次确认，也不改变计算逻辑。

### 4.8 Drill-down

沿用现有三种 drill-down：

- Numerator Records；
- Numerator Subjects；
- Denominator Subjects。

PT cell 的 numerator filter 只包含 Dataset Filter、Treatment 和 PT，不包含 SOC。Any TEAE
cell 不包含 PT 条件。Total cell 不包含 Treatment 条件，但必须重新 distinct subject。

## 5. JSON contract 草案

推荐为新布局建立独立、显式的 v1 contract，避免让旧 `ae_soc_pt_table` 出现可选 SOC 的隐式
分支：

```json
{
  "type": "ae_pt_table",
  "version": 1,
  "hierarchy": {
    "type": "pt_only",
    "pt_variable": "AEDECOD",
    "missing": {
      "pt_policy": "uncoded",
      "label": "Uncoded"
    }
  },
  "count": {
    "type": "distinct",
    "variable": "USUBJID"
  },
  "rows": {
    "include_any_ae": true,
    "any_ae_label": "Number of participants reporting treatment-emergent adverse events",
    "indent_pt": false
  },
  "sort": {
    "pt": {
      "by": "overall_frequency",
      "direction": "desc",
      "tie_breaker": "alphabetical"
    }
  },
  "total": {
    "enabled": true,
    "method": "recompute_distinct_subjects"
  },
  "calculation": {
    "reference_engine": "python_ae_pt_v1"
  }
}
```

Input、variables、filters、treatment、display 和 SAS targets 继续使用现有 AE contract 的字段
结构；`denominator.type` 在 PT Only 中固定为 `population`，并保存 ADSL input、Population
Treatment variable 与 Population WHERE。`resolved_hierarchy` 只用于审计当前 Python run，
不作为 SAS runtime 排序输入。

## 6. 获批后的最小施工范围

### 6.1 Model、Engine 和 Result

- `clinical_data_viewer/ae_table/models.py`
  - 为普通 AE config 增加显式 layout，或增加轻量 PT-only config；
  - PT Only validation 不要求 SOC variable；
  - 旧调用默认仍为 `soc_pt`。
- `clinical_data_viewer/ae_table/engine.py`
  - 将 Any、SOC/PT、PT-only 聚合分成可读的隔离路径；
  - PT-only key 固定为 `(PT, Treatment)`；
  - Overall 排序与 Total numerator 均重新 distinct subject。
- `clinical_data_viewer/ae_table/result_store.py`
  - cell map 与 long result 支持 `soc=null` 的 PT row；
  - 保持现有结果 kind 和列展示习惯，避免影响主窗口其他功能。
- `clinical_data_viewer/ae_table/drilldown.py`
  - PT Only filter 不添加 SOC 条件。

### 6.2 Builder 与 Controller

- `clinical_data_viewer/ui/ae_table_builder.py`
  - Layout 增加 `Preferred Term Only`；
  - 该模式隐藏/禁用 SOC variable 与 Missing SOC；
  - 保留 PT、Dataset Filter、ADSL Population、Any AE、Total 和 Percent digits；
  - PT Only 固定使用 Population N，隐藏或锁定 Same-universe denominator 选项；
  - Any AE label 继续允许用户编辑，并增加 PT rows 是否缩进的选项；
  - PT Only 显示 Overall frequency 排序提示，包括 Total 隐藏时仍按 Overall 排序；
  - 切回 SOC/PT 时恢复现有状态，不清空用户选择。
- `clinical_data_viewer/controllers/analysis/ae_table.py`
  - 增加 `show_ae_pt_only_builder()` 路由；
  - 根据 layout 构造 PT-only config；
  - Run、SAS Code、Long Result、drill-down 均走明确分支；
  - 输出文件名建议为 `<source>_ae_pt.sas`。
- `clinical_data_viewer/controllers/analysis_controller.py`
  - Gallery preview route 增加 `ae_table_pt_only`；
  - 不新增顶层 Tools 菜单项，继续进入同一 AE Builder。

### 6.3 SAS Code Generator

推荐新增独立模板 `ae_pt_table.sas.j2` 或在普通 AE Generator 内选择两个清晰模板，不在一份
SOC/PT 模板中堆叠大量 Jinja 条件。

PT-only SAS 程序应按人类常见顺序生成：

1. 准备 AE source 和 Population source；
2. 用 `select ... into :n1 ... trimmed` 计算 Header N；
3. 建立 treatment order；
4. 计算 Any TEAE distinct subject count；
5. 直接按 PT/Treatment 计算 distinct subject count；
6. 单独计算 PT Overall frequency 并排序；
7. 计算 `n (%)` display value；
8. transpose 为宽表；
9. 在最终数据集给 Header N label；
10. 清理中间 WORK datasets。

不得在 SAS 中先按 SOC/PT 计算再删除 SOC，也不得消费 Python 已解析的固定 PT 顺序。

### 6.4 Gallery 与 shell 保留

获批实施后必须创建并保留：

- 可编辑 shell：`docs/shells/ae-pt-only-shell.docx`；
- Gallery PNG：`clinical_data_viewer/assets/shells/ae_pt_only.png`；
- 打包 DOCX：`clinical_data_viewer/assets/shells/ae_pt_only.docx`。

Gallery 的 `Adverse Events` 卡片调整为三页：

```text
1. SOC / Preferred Term
2. Preferred Term Only
3. SOC / Preferred Term / Worst Grade
```

每一页有独立 route：

```text
ae_table
ae_table_pt_only
ae_table_worst_grade
```

点击 PT Only 页的 `Open Builder` 必须打开同一个 AE Builder 并预选 `Preferred Term Only`。
新增 shell 使用通用占位标题、Header 和 PT，保留参考图的三线表结构和紧凑裁切；不复制 MTX
项目名、具体项目 footnote 或真实数据。现有两张 PNG/DOCX 不替换、不改名。

## 7. 测试与验收

### 7.1 Python Engine

- 同一 PT 出现在多个 SOC 时只输出一个 PT row；
- 同一 subject 同一 PT 多条记录只计一次；
- 同一 subject 可进入多个不同 PT；
- Any TEAE、PT、各 treatment 和 Total 均 distinct `USUBJID`；
- ADSL Population N、Population Treatment 与 Population WHERE；
- 未选择 ADSL 时阻止 Run/SAS Generator；
- Missing PT 默认显示为 `Uncoded`，并覆盖用户明确选择 Exclude 的分支；
- PT Overall frequency 降序与字母 tie-break；
- Total 隐藏时排序仍使用 Overall frequency；
- 单 treatment 和多 treatment；
- SOC 缺失或没有 SOC variable 时 PT Only 可正常运行；
- 原有 SOC/PT 与 Worst Grade 回归测试全部通过。

### 7.2 JSON 与 SAS

- JSON 明确写出 `ae_pt_table` / `pt_only`；
- JSON round-trip 不依赖 SOC；
- SAS Generator 拒绝错误 hierarchy/type；
- SAS 程序不引用 SOC variable；
- Python 与 SAS 对 Any/PT/Total、排序、Missing、N 和百分比输出一致；
- 生成一份 fixture JSON 和对应 SAS review artifact；
- 在真实 SAS 软件上运行并与 Python reference result 比对后，才能标记 SAS 验收通过。

### 7.3 UI、Gallery 和打包

- 三种 layout 切换不会丢失无关设置；
- PT Only 下 SOC 控件不可参与校验；
- Any AE label 与 PT indent 选择写入 JSON，并在 Python/SAS 输出中一致生效；
- PT Only Builder 显示 Overall 排序提示，且不使用重复弹窗阻断 Run；
- Gallery 三页翻页、页码和 route 一一对应；
- 第三页新增且旧两页仍存在；
- DOCX/PNG 打包资源均可打开；
- Windows/PyInstaller smoke test；
- Builder 紧凑宽度与滚动仍可用。

## 8. 实施阶段与停止点

1. **业务确认**：确认第 9 节问题并更新本文档为批准 contract；
2. **Shell 阶段**：先生成 DOCX/PNG 供用户查看，确认后才接入 Gallery；
3. **Core 阶段**：Model、Python Engine、Result、Drill-down、JSON；
4. **SAS 阶段**：fixture JSON、Jinja template、review SAS、Python/SAS parity；
5. **UI/Gallery 阶段**：Builder mode、route、三页 Gallery、打包资产；
6. **验证阶段**：定向测试、全量测试、offscreen smoke、真实 SAS 和 Windows 验收；
7. **Git 阶段**：只有用户明确要求时才 commit/push。

每一阶段只在上一阶段得到明确同意后继续。本文档本身不代表实施许可。

## 9. 已确认的业务规则

1. **Treatment 列（已确认）**：PT Only 复用现有 AE 的多 treatment 横向列和可选 Total，
   不固定为参考图中的单列。
2. **Any TEAE（已确认）**：继续作为可选但默认显示的第一行，label 允许用户设置。
3. **百分比分母（已确认）**：表头大 N 和 PT 百分比分母固定来自用户选择的 ADSL Population
   Dataset；不提供 Same-universe N。
4. **PT 排序（已确认）**：即使 Total 列未显示，仍按跨 treatment 的 Overall
   distinct-subject frequency 排序；Builder 显示常驻说明，同频按字母顺序。
5. **Missing PT（已确认）**：由用户选择 Exclude / `Uncoded`，默认显示为 `Uncoded`；程序不得
   未经用户选择直接排除缺失 PT。
6. **PT 缩进（已确认）**：是否缩进由用户选择并保存到 JSON；参考 shell 默认不缩进。
7. **Shell 文案（已确认）**：Gallery shell 使用通用标题和通用 footnote，不保留 MTX 项目
   专属文字；保留表结构、排序 note 和 `N`/`n (%)` 说明。
