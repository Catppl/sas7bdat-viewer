# Efficacy Continuous Analysis Shell 施工计划

计划日期：2026-11-18
计划状态：**第一阶段已完成实现与本地自动化测试，等待外部 SAS 软件验证；Adjusted/Repeated Measures 等后续阶段仍待业务确认**
参考资料：

- 用户提供的 `04-005-G: Efficacy Table – Continuous Data` shell 照片；
- `docs/table-shell-builder-codegen-gallery-execution-playbook.md`；
- 现有 PROC MEANS Vertical、Change from Baseline、Baseline Characteristics 模块；
- `docs/plans/efficacy-categorical-analysis-plan.md`（仅参考独立 Efficacy 模块边界，不共享统计语义）。

## 1. 审批边界

### 1.1 第一阶段已冻结 contract（2026-11-18）

第一阶段只实现 **Two-group Unadjusted Continuous Comparison**，用于两个独立治疗组的
连续变量比较。以下定义优先于本文后续仍保留的原始候选方案和待确认问题：

- 每次分析明确选择一个 Control/Reference raw treatment value 和一个
  Treatment/Comparator raw treatment value；只分析这两个组；
- Treatment Difference 固定为 `Treatment - Control`，不能依赖字符排序、formatted
  value 或 `PROC TTEST` 的 class level 顺序；
- 分析变量是用户直接选择的一个 numeric outcome。原始值、`AVAL`、`CHG` 或其他已派生变量
  均由用户明确选择，Engine 不推导 change from baseline；
- 可选择零个或多个 Context Variables，例如 `PARAMCD`、`AVISIT` 或 subgroup；每个 observed
  context combination 独立形成一个比较 section，context variable 顺序按用户选择，level
  默认按 typed raw value 升序；
- 每个 `Subject + Context combination + Treatment` 必须只有一条进入分析的非缺失 outcome
  record；发现重复时阻止运行，不自动选第一条、最后一条、最大值或平均值；
- 小 `n` 是当前 Context × Treatment 下 outcome 非缺失的 distinct subjects；Header `N` 从
  独立 Population Dataset 按 Treatment 计算 distinct subjects；
- 不生成 Total treatment column；
- missing outcome 从统计计算排除；selected universe 中 missing Subject 或 missing Treatment
  阻止运行；missing Context 第一阶段排除并显示排除摘要；
- Treatment 列的 descriptive rows 为 `n`、Mean、SD、SE、80% CI Mean、95% CI Mean、
  Median、Q1/Q3、Min/Max；第一阶段不计算 Median CI；
- `Summary statistics` 与 `Unadjusted analysis` 是两个可独立启用的输出 section，至少启用
  一个；每个启用的 section 内可按 shell 固定顺序选择需要显示的统计项，默认两个 section
  和全部统计项均选中；未选 section 和未选统计项不会进入 Python 或 SAS 最终结果；
- 仅选择 `Summary statistics` 时，生成的 SAS 程序不运行正态性、方差齐性或 t-test；只要
  启用 `Unadjusted analysis`，才运行这些诊断与检验；
- Unadjusted Estimate 定义为 group arithmetic mean；Treatment Difference Estimate 定义为
  两组 arithmetic mean difference；
- 用户明确选择 `Welch t-test` 或 `Pooled Student t-test`，默认 Welch。两种方法都输出
  Treatment Difference、SE、80% CI、95% CI 和 difference = 0 的双侧 p-value；
- Shapiro-Wilk normality 和 equality-of-variance diagnostic 只用于审阅/提示，不自动改变
  用户选择的检验方法；第一阶段不实现 Mann-Whitney U-test；
- 生成的 SAS 程序先运行 Shapiro-Wilk 诊断，再由 `PROC TTEST` 产生 Folded F 方差齐性
  诊断和指定的两组 t-test；任一 Shapiro-Wilk `p <= 0.05` 或 Folded F `p <= 0.05`
  时写入带 Context 的 SAS log `WARNING:`，但不终止程序，也不自动切换方法；
- p-value 只显示在 Treatment Difference 列，两个 Treatment 列不显示 mean-vs-zero p-value；
- value/difference decimals 与 p-value decimals 由 Builder 保存最终显示位数；Python/SAS
  都使用该最终格式，SAS 不重新推导 base decimals；
- Summary cell、Difference cell 和 Header N 都需要 drill-down。Difference drill-down 使用两个
  Treatment 的完整当前 Context analysis universe；
- Python reference result、JSON v1 和 Jinja2 SAS Generator 必须使用同一 contract；
- 第一阶段不实现 Adjusted Analysis、ANCOVA/GLM covariates、LSMean、interaction、overall
  p-value、MMRM/GEE、repeated measures、Median CI、U-test 或自动 method selection。

第一阶段最终表形固定为：

```text
Item / Context
Statistic                         Control (N=)   Treatment (N=)   Treatment Difference
Summary statistics
  n
  Mean
  SD
  SE
  80% CI (Mean)
  95% CI (Mean)
  Median
  Q1, Q3
  Min, Max
Unadjusted analysis
  n
  Estimate
  SE
  80% CI
  95% CI
  p-value                                                    x.xxx
```

### 1.2 明确延期内容

原 shell 中的 Adjusted analysis、interaction p-value、Overall p-value 和 Median CI 继续保留在
后续设计章节中，但不是第一阶段验收内容，也不得生成占位结果让用户误以为已经实现。

本文件只记录 shell 转录、推荐业务 contract、待确认问题、模块架构、文件清单、施工顺序和验收标准。

以下限制现在仅适用于第一阶段之外的后续功能；未再次批准前：

- 不实现 Adjusted/Repeated Measures 等延期统计逻辑；
- 不修改 PROC MEANS Vertical、Change from Baseline、Baseline Characteristics 或其他现有模块；
- 不增加第一阶段不需要的新统计依赖；
- 未经用户明确要求，不提交或推送本功能代码。

## 2. Shell 可见内容转录

### 2.1 标题与列

图片标题：

```text
04-005-G: Efficacy Table – Continuous Data
```

列结构：

```text
左侧行标签
Header 1 (N = xx)
Header 2 (N = xx)
Treatment Difference
```

图片只展示两个治疗组。因此推荐第一版限定为恰好两个比较组，并要求用户明确指定：

- Header 1：Reference Treatment；
- Header 2：Comparator Treatment；
- Treatment Difference 方向：默认建议 `Comparator − Reference`。

### 2.2 行层级

图片显示：

```text
Variable
  Time point / Subgroup

Summary statistics (unit)
  N
  Mean
  SE
  80% CI (mean)
  95% CI (mean)
  Median
  80% CI (median)
  95% CI (median)
  Q1, Q3
  Min, Max

Unadjusted analysis
  N
  Estimate
  SE
  (80% CI)
  (95% CI)
  p-value

Adjusted analysis
  N
  Estimate
  SE
  (80% CI)
  (95% CI)
  p-value
  p-value (interaction)

<add other adjusted analysis if required>

Overall p-value
```

### 2.3 可辨识脚注

照片脚注大致表达：

- `N = Number of participants in the analysis set`；
- `n = Number of participants with observed data`；
- `CI = Confidence Interval`；
- `SE = Standard Error`；
- Unadjusted analysis 使用包含 treatment 的 generalized linear model；
- Adjusted analysis 使用 treatment 和一个或多个 covariates；
- Overall p-value 的方法由 shell specification 补充。

### 2.4 图片不能确定的统计含义

照片不能唯一确定：

- Analysis Variable 是原始值、Change from Baseline，还是由 PARAMCD 选择的 AVAL；
- Summary 第一行应显示大写 `N` 还是小写 `n`；
- Mean CI 的计算方法；
- Median CI 的计算方法；
- Unadjusted/Adjusted 的 Estimate 是 group mean、LSMean、regression coefficient 或其他 estimand；
- 每组 Estimate 行的 p-value 是与 0 比较，还是只应在 Treatment Difference 列显示组间 p-value；
- Treatment Difference 是差值、变化差值、比例或其他 effect measure；
- Interaction 是 Treatment × Visit、Treatment × Subgroup 或其他项；
- Overall p-value 的检验对象和方法；
- 多 Visit 的重复测量是否要求 MMRM/GEE；
- 模型不收敛、奇异矩阵或缺失协变量的处理。

这些内容不得由 Python 或 SAS Generator 根据占位符自行猜测。

## 3. 推荐模块身份

本 shell 应建立独立模块，不建议作为 PROC MEANS Vertical 或 Change from Baseline 的开关。

| 字段 | 建议值 |
| --- | --- |
| Module key | `efficacy_continuous` |
| UI title | `Efficacy Continuous Analysis` |
| Gallery title | `Efficacy Continuous Analysis` |
| Gallery category | `Efficacy` |
| Wide result kind | `efficacy_continuous` |
| Long result kind | `efficacy_continuous_long` |
| Model diagnostics kind | `efficacy_continuous_model`（仅需要时） |
| Configuration file | `efficacy_continuous_config.json` |
| Python reference engine | `python_efficacy_continuous_v1` |
| SAS wide output | `work.eff_cont_result` |
| SAS long output | `work.eff_cont_long` |
| SAS model output | `work.eff_cont_model` |

### 3.1 不直接扩展现有模块的原因

- PROC MEANS Vertical 只负责描述性统计，不包含回归模型和 Treatment Difference；
- Change from Baseline 当前负责已有 CHG 的横向描述性汇总，不负责 adjusted model；
- Baseline Characteristics 负责基线 mixed categorical/continuous 汇总，不包含 endpoint model；
- 本 shell 包含多个模型 block、两个置信水平、interaction 和 overall test，业务 contract 明显不同。

### 3.2 可以复用的基础能力

- PROC MEANS Vertical：统计量顺序、小数位、Population N、成对统计行、long result 设计；
- Change from Baseline：Variable/Visit/Subgroup 的纵向显示与 item labels；
- Baseline Characteristics：独立 Population Dataset、Treatment columns、Header N；
- 现有 FilterEngine：Builder WHERE、AST serialization、SAS rendering；
- 现有临时 SQLite、Worker、Result Tab、Query Tab、lifecycle；
- Table Shell Gallery 的多页 preview 和 MainWindow 路由模式。

复用只限技术组件和经过确认的相同语义，不共享不匹配的统计计算。

## 4. 第一版建议范围

### 4.1 建议纳入

- 一个 Analysis Source；
- 一个可选独立 Population Dataset；
- 一个或多个有序 Analysis Items；
- 每个 item 可使用直接数值变量，或 `Parameter Variable + Parameter Value + Analysis Variable`；
- 零个或多个有序 context variables，例如 Visit、Subgroup；
- 恰好两个 treatment levels；
- Summary statistics block；
- 一个 Unadjusted model block；
- 一个或多个有序 Adjusted model blocks；
- 80% 和 95% CI；
- Treatment Difference；
- 可选 Treatment interaction p-value；
- 可选 Overall p-value；
- Wide Result、Long Result、Model Diagnostics；
- Header、Summary、Model universe Drilldown；
- Configuration JSON v1；
- Jinja2 SAS Code Generator；
- Shell DOCX/PNG 和 Gallery 卡片；
- JSON→SAS review fixture；
- 中英文 README 与完整测试。

### 4.2 第一版建议不做

- 三个及以上 treatment 的 pairwise comparison matrix；
- 自动选择统计模型；
- 自动识别 event、estimand 或 interaction；
- 随机效应、GEE、MMRM，除非业务确认第一版必须支持；
- Bootstrap median CI，除非业务明确要求并确认复现方法；
- 多重性调整；
- 缺失值插补；
- R Code Generator；
- 修改现有分析模块的结果语义。

## 5. Source 与 Population Contract

### 5.1 Analysis Source

Analysis Source 保存：

- `USUBJID`；
- treatment；
- Analysis Variable；
- 可选 PARAMCD/parameter selector；
- Visit/Time point；
- Subgroup；
- model covariates；
- interaction variables。

Builder 使用自己的 Dataset Filter。Source Tab 后续 WHERE 修改不得静默覆盖 Builder Filter。

### 5.2 Population Source

Population Source 通常为 ADSL，用于 Header N：

```text
Population Filter 后，每个 treatment 的 distinct、非 missing USUBJID
```

Population Dataset、Population Treatment Variable 和 Population WHERE 由用户选择。

如果未选择 Population Dataset，是否允许使用 Analysis Source fallback 必须由用户确认；如允许，运行前应 warning，并在 JSON 中记录来源。

### 5.3 Subject 和 Treatment

- Subject ID 第一版建议固定为 `USUBJID`；
- missing Subject ID 默认排除还是报错，待确认；
- missing treatment 必须阻止运行；
- Analysis 和 Population treatment variable 名称可以不同；
- storage kind 必须兼容；
- Reference 和 Comparator 必须保存 raw typed value 与用户维护的 label；
- Treatment Difference 的方向必须写入 JSON。

## 6. Analysis Item Contract

建议每个 Analysis Item 保存：

```text
item label
analysis variable
optional parameter variable
optional parameter raw value
optional parameter label
unit
ordered context variables
context level ordering rules
base decimal places
summary statistic order
enabled model blocks
```

### 6.1 两种 Item 模式

模式 A：直接变量

```text
Analysis Variable = CHG
Item Label = Change in score
```

模式 B：ADaM parameter

```text
Parameter Variable = PARAMCD
Parameter Value = SCORE1
Analysis Variable = AVAL or CHG
Item Label = Score 1
```

推荐同时支持两种模式，但第一版也可以只支持模式 B；需要用户决定。

### 6.2 多个 PARAMCD

若允许一次选择多个 PARAMCD：

- 每个 parameter 生成一个纵向 item block；
- item order 使用用户选择顺序；
- 每个 parameter 内按 context order 展开；
- 每个 parameter 可以有独立 unit 和 base decimals；
- 模型使用相同 block 定义，或允许 item-level override，待确认。

## 7. Context：Time Point 与 Subgroup

Context variables 是有顺序的零个或多个 raw typed variables。

建议显示层级：

```text
Item
  Time point
    Subgroup
```

默认排序建议：

- 用户显式顺序优先；
- numeric raw value ascending；
- character case-insensitive ascending；
- missing context 默认排除或放最后显示 `(Missing)`，待确认。

每个完整 context combination 定义独立 Summary 和模型单元。

如果同一受试者在一个 `item + context + treatment` 下有多条记录：

- 完全相同重复记录可以 distinct collapse；
- 不同 Analysis Value 的冲突记录建议阻止运行并报告 key；
- 不允许默认 first/last；
- 若业务数据本身是重复测量结构，则必须改用明确的 repeated-measures model contract。

## 8. Header N 与 Summary n

### 8.1 Header N

推荐：

```text
Population Filter + Treatment
count(distinct USUBJID)
```

Header N 不随 Item、Visit、Subgroup 或 Analysis Variable missing 改变。

### 8.2 Summary n

推荐：

```text
Dataset Filter + 当前 Item + 当前 Context + Treatment
Analysis Variable 非 missing的 distinct USUBJID
```

Shell 的统计行写成大写 `N`，脚注却把 observed participants 定义为小写 `n`。推荐最终统一为小写 `n`，但需用户确认。

### 8.3 Total

照片没有 Total column。推荐第一版不提供 Total。

如果以后增加 Total：

- Header N 必须重新 distinct USUBJID；
- Summary n 与统计量必须在合并后的 Total universe 重新计算；
- 模型 Treatment Difference 不适用于 Total；
- 不允许将两个 treatment 的值相加或平均。

## 9. Summary Statistics Contract

推荐默认顺序：

```text
n
Mean
SE
80% CI (mean)
95% CI (mean)
Median
80% CI (median)
95% CI (median)
Q1, Q3
Min, Max
```

### 9.1 基础统计量

- `n`：distinct observed subjects；
- Mean：arithmetic mean；
- SE：sample SD / sqrt(n)；
- Median、Q1、Q3、Min、Max：具体 quantile definition 必须在 JSON 中固定；
- Q1/Q3 合并显示；
- Min/Max 合并显示。

### 9.2 Mean CI

推荐候选：

```text
Mean ± t_(1-alpha/2, n-1) × SE
```

80% 和 95% CI 都使用相同方法，只改变 alpha。需用户确认是否使用 t-based CI。

### 9.3 Median CI

必须明确选择方法，例如：

- distribution-free order-statistic CI；
- bootstrap percentile CI；
- project-defined SAS procedure/macro；
- 第一版不输出 Median CI。

在方法确认前不得实现或假设。

## 10. 小数位与显示

建议复用 PROC MEANS Vertical 的集中 decimal 配置模式：

- 每个 Analysis Item 一个 base decimal places；
- 每个 statistic/model row 配置相对加位；
- 后台先解析出最终 0–4 位；
- Python 与 JSON 保存最终 display decimals；
- SAS 程序直接使用最终 `put` 格式，不重新计算 base decimals；
- ROUND_HALF_UP 仅作用于 display，不修改 raw numeric result。

建议默认：

| 行 | 相对 base decimals |
| --- | ---: |
| n | integer |
| Mean | +1 |
| SE | +1 或 +2，待确认 |
| CI bounds | 与对应 Estimate 相同 |
| Median | +1 |
| Q1/Q3 | +1 |
| Min/Max | +0 或用户配置 |
| p-value | 独立固定 3 位或 4 位 |

零值、缺失统计量和模型失败显示建议分别配置为 `0`、`—` 或 `NE`，需确认。

## 11. Unadjusted Analysis Contract

推荐候选模型：

```text
outcome = treatment
```

若采用 normal identity-link GLM/OLS：

- Header 1 Estimate：reference group model mean；
- Header 2 Estimate：comparator group model mean；
- Treatment Difference Estimate：Comparator − Reference；
- 各自 SE、80% CI、95% CI；
- Treatment Difference p-value：difference = 0 的双侧检验。

必须确认：

- Estimate 是否确实为 model mean/LSMean；
- treatment columns 是否需要各自 estimate-vs-zero p-value；
- variance 使用 pooled、model-based、robust/sandwich 或其他；
- degrees-of-freedom 和 CI 方法。

## 12. Adjusted Analysis Contract

建议每个 Adjusted Block 保存：

```text
block label
covariates
class variables
reference levels
continuous covariates
interaction variable
model method
CI levels
display rows
custom footnote
```

候选模型：

```text
outcome = treatment + covariates
```

有 subgroup interaction 时：

```text
outcome = treatment + subgroup + treatment*subgroup + covariates
```

调整后 Treatment 列建议显示 LSMean/adjusted mean；Difference 列显示 LSMean contrast。

用户可以：

- 启用/禁用默认 Adjusted Block；
- 增加多个 Adjusted Block；
- Up/Down 调整显示顺序；
- 集中维护 block label 和 footnote。

## 13. Interaction 与 Overall p-value

### 13.1 Interaction

Interaction 不得从变量名称自动推断。Builder 必须明确选择：

- None；
- Treatment × Subgroup；
- Treatment × Visit；
- Treatment × 其他指定变量。

`p-value (interaction)` 只在配置 interaction 后输出，否则该行隐藏或显示 `—`，待确认。

### 13.2 Overall p-value

必须明确其对象，例如：

- treatment 的 Type III/global test；
- treatment × subgroup interaction global test；
- treatment × visit interaction global test；
- subgroup levels across treatment differences；
- project-specified model comparison。

照片不足以确定。第一版在未确认时不得输出虚构的 Overall p-value。

## 14. Missing、冲突和模型失败

建议默认：

- missing outcome：不进入 Summary observed n 或模型；
- missing treatment：阻止运行；
- missing subject：阻止运行或排除，待确认；
- missing covariate：complete-case exclusion，并在 diagnostics 中报告；
- missing context：默认排除，或按配置显示 `(Missing)`；
- 同一 subject/context 冲突 value：阻止运行；
- n=0：保留 shell 行并显示 `—`；
- n=1：Mean/Median 可显示，SE/CI 显示 `—`；
- rank deficiency、singular model、non-estimable contrast：显示 `NE` 并输出 warning；
- model convergence/fit warning：不静默吞掉，保存 diagnostics。

## 15. Drilldown 计划

推荐第一版实现 Drilldown。

### 15.1 Header N

打开 Population Source 中对应 treatment 和 Population Filter 的 distinct subjects。

### 15.2 Summary statistic

打开：

```text
Dataset Filter
+ 当前 Item/Parameter
+ 当前 Context
+ 当前 Treatment
+ Analysis Variable 非 missing
```

不通过显示后的 Mean、Median 或 CI 反查 source。

### 15.3 Model Estimate/SE/CI/p-value

打开该模型真实 analysis universe：

- 当前 Item/Context；
- outcome 非 missing；
- treatment 非 missing；
- 模型 required covariates 非 missing；
- interaction/class variables 满足模型配置。

Treatment Difference cell 打开两个 treatment 的完整 model universe。

### 15.4 Result 映射

Result Store 必须保存 raw typed cell map：

```text
result_row
column_key
item_key
context_json
block_key
statistic_key
treatment_json
comparison_direction
model_universe_key
```

filtered/sorted result 必须通过真实 `_source_row` 查 cell map。

## 16. Python Reference Engine 设计

建议分层：

```text
Source resolver
  -> Analysis item/context resolver
  -> Duplicate/conflict validation
  -> Population N
  -> Summary statistics
  -> Model preparation
  -> Unadjusted/Adjusted fits
  -> Contrasts and global tests
  -> Runtime row ordering
  -> Result writer
```

### 16.1 统计实现依赖

在施工前必须确认当前项目可接受的依赖：

- Summary statistics 可使用 Python 标准库/现有实现；
- OLS/GLM、LSMeans、contrast、Type III test 需要稳定统计库；
- 候选为 `statsmodels`，但不能在未评估 Windows/PyInstaller 体积和兼容性前直接加入；
- 如果不增加 Python 统计依赖，则第一阶段只能完成 Summary reference，模型部分不能只依赖 SAS 实现，否则失去 Python reference contract。

必须先制作一个小型固定 fixture，与经确认的 SAS reference values 对齐。

### 16.2 性能

- SQLite 负责 filter、context/group resolve 和基础 aggregation；
- 不一次性把整份 source 加载为 pandas DataFrame；
- 每个 item/context 的 model dataset 分批读取；
- denominator 每张表计算一次；
- resolved treatment/context levels 缓存一次；
- worker 定期报告进度并支持失败清理。

## 17. Result Store 与输出结构

### 17.1 Wide Result

建议列：

```text
ITEM
REFERENCE
COMPARATOR
DIFFERENCE
```

实际列名可以为 `COL1`、`COL2`、`DIFF`，display label 保存真实 treatment label 和 N。

### 17.2 Long Result

建议至少包含：

```text
ROW_ORDER
ITEM_ORDER
CONTEXT_ORDER
BLOCK_ORDER
STAT_ORDER
ITEM_KEY
CONTEXT_JSON
BLOCK_KEY
STATISTIC_KEY
COLUMN_KEY
TREATMENT_VALUE
ESTIMATE
STDERR
LCL
UCL
PVALUE
DISPLAY_VALUE
ANALYSIS_N
HEADER_N
MODEL_STATUS
```

### 17.3 Model Diagnostics

如需独立 Tab：

```text
ITEM
CONTEXT
BLOCK
MODEL_FORMULA
INPUT_N
USED_N
EXCLUDED_MISSING_N
DF
CONVERGED
WARNING
```

## 18. Configuration JSON v1

建议顶层：

```json
{
  "type": "efficacy_continuous",
  "version": 1,
  "input": {},
  "variables": {},
  "dataset_filter": {},
  "population": {},
  "subject": {},
  "treatment": {},
  "items": [],
  "summary": {},
  "analysis_blocks": [],
  "comparison": {},
  "missing": {},
  "decimals": {},
  "display": {},
  "calculation": {},
  "drilldown": {},
  "targets": {}
}
```

必须明确保存：

- raw typed treatment values；
- reference/comparator direction；
- Population N contract；
- item/parameter/context definitions；
- summary statistic methods；
- quantile definition；
- mean/median CI method；
- model method、formula terms、class references；
- LSMean/contrast definition；
- interaction/global-test method；
- missing/duplicate policy；
- final display decimals；
- reusable runtime sort rules；
- Python reference engine version。

SAS Generator 只能消费该 JSON，不接收 Builder widget、DatasetTab 或 SQLite SQL。

## 19. Builder UI 规划

### 19.1 Source

- Analysis Dataset；
- Dataset Filter；
- Subject ID；
- Treatment Variable；
- Reference Treatment；
- Comparator Treatment。

### 19.2 Population N

- Population Dataset；
- Population WHERE；
- Population Treatment Variable；
- fallback warning（如允许）。

### 19.3 Analysis Items

- 有序 item list；
- Add Direct Variable；
- Add Parameter；
- Remove、Up、Down；
- Item Label、Unit、Base decimals；
- Analysis Variable；
- Parameter Variable/Value；
- Context Variables 和顺序。

### 19.4 Summary Statistics

- 自由选择；
- Up/Down 排序；
- statistic label；
- final decimals；
- CI levels 和方法。

### 19.5 Analysis Blocks

- Unadjusted block；
- Adjusted block；
- Add Adjusted Analysis；
- Remove、Up、Down；
- Covariates；
- Class/Continuous role；
- Reference levels；
- Interaction；
- CI levels；
- rows to display；
- Footnote label。

### 19.6 底部按钮

保持窄 Dock 可用：

```text
第一排：Settings / Clear
第二排：SAS Code Generator / Run
```

主内容必须支持横向和纵向滚动，背景沿用蓝白样式。

## 20. 开工前必须确认的问题

以下任何一项未确认时，不开始 Engine 或 SAS Generator：

1. Source 使用直接变量，还是 `PARAMCD + AVAL/CHG`？是否两种都支持？
2. 是否允许一次选择多个 PARAMCD？内部顺序是否完全按用户选择？
3. Time point 和 Subgroup 是独立 context variables 吗？允许几个？
4. 每个 `USUBJID + Item + Context + Treatment` 是否保证唯一记录？冲突时是否报错？
5. Header 是否固定恰好两个 treatment？
6. Treatment Difference 是否固定为 `Header 2 − Header 1`？
7. Summary 第一行显示 `n` 还是 `N`？
8. Header N 是否由独立 Population Dataset 按 treatment distinct USUBJID 计算？
9. 未选择 Population Dataset 时，是否允许使用 Analysis Source fallback 并 warning？
10. Mean 的 80%/95% CI 是否使用 t-based CI？
11. Median 的 80%/95% CI 使用什么方法，或第一版是否删除？
12. Quantile definition 使用哪一种？是否要求与 SAS `QNTLDEF=5` 一致？
13. Unadjusted Estimate 是 raw/model mean、LSMean 还是 coefficient？
14. Adjusted Estimate 是否为 LSMean？
15. 模型是 OLS/normal identity GLM、其他 GLM，还是项目自定义？
16. model SE/CI 使用 model-based 还是 robust/sandwich variance？
17. treatment columns 的 p-value 是否显示 estimate-vs-zero，还是只在 Difference 列显示组间 p-value？
18. Interaction 是 Treatment × Subgroup、Treatment × Visit，还是由用户选择任意变量？
19. Overall p-value 的具体检验对象和方法是什么？
20. 多 Visit 同一受试者是否按 Visit 分别独立建模，还是需要 repeated-measures model？
21. Missing Subject ID 是排除还是阻止运行？
22. Missing context 是排除还是显示 `(Missing)`？
23. Missing covariate 是否 complete-case 排除？
24. n=0、n=1、non-estimable 和 model failure 分别显示什么？
25. 是否确认不需要 Total column？
26. Drilldown 是否按第 15 节实现 Header、Summary、Model universe 三类入口？
27. 是否允许增加 `statsmodels` 等统计依赖，还是有现有 Python/SAS reference 可复用？

## 21. SAS Code Generator 规划

### 21.1 Generator 边界

```text
Builder -> Domain Config -> JSON v1 -> SasEfficacyContinuousGenerator -> Jinja2
```

Generator 只负责：

- JSON validation；
- Filter AST 转 SAS；
- SAS name/literal；
- model term 和 class reference 的安全渲染；
- 最终 decimal formats；
- Jinja2 context。

### 21.2 SAS 模板建议结构

```text
Prepare analysis source
Prepare population source
Population N
Resolve treatment/context/item order
Summary statistics
Unadjusted analysis
Adjusted analysis blocks
Contrasts and global tests
Long result
Final wide result and labels
Cleanup
```

生成程序要求：

- dataset/variable 名简短可读；
- 不生成大型通用宏框架；
- set/keep/length 能集中时只写一次；
- 人工常改的 label、decimals、covariates 集中；
- Treatment Difference 方向在注释和代码中明确；
- 最终 dataset 不在 cleanup 中删除；
- JSON→SAS fixture 放在 `tests/fixtures/sas_codegen/efficacy_continuous/`。

## 22. Shell 与 Gallery

批准 shell 内容后创建：

```text
docs/shells/efficacy-continuous-shell.docx
clinical_data_viewer/assets/shells/efficacy_continuous.docx
clinical_data_viewer/assets/shells/efficacy_continuous.png
```

要求：

- 重新制作黑白三线表，不直接使用照片；
- 三条横线完整、等粗；
- PNG 从最终 DOCX 渲染；
- 裁掉内容下方空白；
- Gallery title 为 `Efficacy Continuous Analysis`；
- tags 建议为 `Efficacy`、`Continuous`；
- 点击 Preview 后确认再进入 Builder；
- Gallery 路由经过 `MainWindow.show_efficacy_continuous_builder()`。

## 23. 建议文件结构

```text
clinical_data_viewer/
├── efficacy_continuous/
│   ├── __init__.py
│   ├── models.py
│   ├── engine.py
│   ├── result_store.py
│   ├── configuration.py
│   └── drilldown.py
├── ui/
│   └── efficacy_continuous_builder.py
├── controllers/analysis/
│   └── efficacy_continuous.py
├── codegen/sas/
│   ├── efficacy_continuous_generator.py
│   └── templates/
│       └── efficacy_continuous.sas.j2
└── assets/shells/
    ├── efficacy_continuous.docx
    └── efficacy_continuous.png

docs/
├── efficacy-continuous-analysis-plan.md
└── efficacy-continuous-shell.docx

tests/
├── test_efficacy_continuous.py
├── test_efficacy_continuous_configuration.py
├── test_efficacy_continuous_drilldown.py
├── test_efficacy_continuous_sas_codegen.py
├── test_efficacy_continuous_builder_ui.py
└── test_efficacy_continuous_shell.py

tests/fixtures/sas_codegen/efficacy_continuous/
├── efficacy_continuous_config.json
└── efficacy_continuous_generated.sas
```

## 24. 施工顺序

1. 用户回答第 20 节问题，冻结 statistical contract；
2. 更新本计划为 `已批准实施`；
3. 制作 DOCX shell，渲染并审核 PNG；
4. 建立 models/config validation；
5. 建立固定 Python/SAS expected-value fixture；
6. 实现 Population N、Summary reference engine；
7. 实现 Unadjusted model；
8. 实现 Adjusted blocks、contrast、interaction/global tests；
9. 实现 result store、long result、diagnostics；
10. 实现完整 drilldown/cell map；
11. 实现 configuration JSON v1；
12. 实现 Builder 和独立 Controller；
13. 接入 AnalysisPanel、AnalysisController、MainWindow；
14. 运行 Python/UI 定向回归；
15. 实现 SAS Generator 和 Jinja2 template；
16. 生成并人工 review JSON→SAS fixture；
17. 接入 Gallery 和隐藏 Dock smoke test；
18. 更新 README 和 README.en；
19. 运行定向、相关回归和全量测试；
20. 检查 `git diff --check`、Ruff、compileall 和工作区；
21. 用户明确要求后再 commit/push。

## 25. 测试矩阵

### 25.1 Domain/Engine

- direct variable 与 parameter mode；
- 多 item/context 顺序；
- character/numeric treatment；
- source/population treatment 名称不同；
- Population N；
- observed n；
- duplicate/conflict；
- missing outcome/context/covariate；
- n=0/n=1；
- Mean/SE/CI；
- Median/quantiles/CI；
- Unadjusted/Adjusted estimates；
- contrast direction；
- interaction/global p-value；
- non-estimable/model warning；
- decimals/rounding。

### 25.2 Result/Drilldown

- explicit row order；
- wide/long parity；
- diagnostics；
- raw typed cell map；
- Header N subjects；
- Summary records/subjects；
- group Estimate universe；
- Difference/p-value model universe；
- filtered/sorted result mapping；
- source/result close lifecycle；
- stale async cleanup。

### 25.3 UI/Gallery

- source/population selectors；
- item/block Add/Remove/Up/Down；
- variable roles；
- click-only selectors；
- horizontal/vertical scroll；
- compact Dock buttons；
- busy state；
- Merge source codegen disabled；
- Gallery preview；
- hidden Dock -> Gallery -> Builder；
- Clear only resets configuration。

### 25.4 SAS Generator

- JSON validation；
- Filter AST；
- source/population separation；
- reference/comparator raw values；
- summary/model methods；
- LSMeans/contrast direction；
- interaction/global tests；
- decimal formats；
- readable section structure；
- final schema；
- cleanup preservation；
- Merge rejection；
- fixture exact regeneration。

## 26. 验收标准

只有以下全部满足才算完成：

1. 第 20 节 statistical contract 已明确批准；
2. DOCX/PNG 一致并经过目视检查；
3. Builder state 只在 Clear 时清除；
4. Python reference 与批准的 expected values 一致；
5. JSON 完整表达 Summary、Model、Contrast、Missing 和 Display contract；
6. SAS Generator 只消费 JSON 并使用 Jinja2；
7. Python 与 SAS 对固定 fixture 结果一致；
8. Drilldown 使用真实分析 universe；
9. Gallery 路由经过 MainWindow 并恢复 Dock；
10. 原 PROC MEANS、Change from Baseline、Baseline Characteristics 等模块回归通过；
11. 定向、相关回归和全量测试状态如实记录；
12. 生成 SAS 已完成人工 review；如本机无 SAS runtime，明确标记外部 SAS 验证仍待完成；
13. 用户明确要求后才 commit/push。

## 27. 当前结论

当前只批准了“编写施工计划”，没有批准功能实施。

推荐下一步按第 20 节逐项确认，优先冻结以下五个阻塞项：

1. Analysis Item 数据结构；
2. Median CI 方法；
3. Unadjusted/Adjusted Estimate 定义；
4. Interaction 与 Overall p-value；
5. 普通 GLM 与 repeated-measures model 的边界。

这些问题确认后，再把本文件状态更新为 `已批准实施` 并开始施工。
