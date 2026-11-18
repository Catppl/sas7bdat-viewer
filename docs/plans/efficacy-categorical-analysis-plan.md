# Efficacy Categorical Data Analysis Shell 详细开发计划

计划日期：2026-10-28
计划状态：**待业务确认，未批准实施**
参考资料：

- `docs/table-shell-builder-codegen-gallery-execution-playbook.md`
- 用户提供的 `Photo 1.jpg` 与 `Photo 2.jpg`
- 现有独立 Categorical、Baseline Characteristics、Change from Baseline、AE Table 模块

## 1. 审批边界

本文件只记录图片 shell 的转录、业务问题、推荐 contract、架构、文件清单、实施顺序和验收标准。

在用户明确批准本计划，并回答第 19 节中会改变统计意义的问题之前，不进行以下工作：

- 不创建或修改 Python Engine；
- 不创建 Builder UI、Controller、菜单或 Gallery 卡片；
- 不创建 Configuration JSON 或 SAS Generator；
- 不创建 shell DOCX/PNG；
- 不修改现有 Categorical Table 的统计语义；
- 不增加第三方统计依赖；
- 不提交或推送代码。

当前仓库本地 `main` 位于 `8aa993c`，比 `origin/main` 领先一个已验证但尚未推送的整理提交。本计划文件将在该本地状态上新增；后续实施和推送必须继续遵守用户的明确授权边界。

## 2. 图片 shell 的可见内容转录

### 2.1 标题与列

图片显示的工作标题为：

```text
04-001-G: Efficacy Table – Categorical Data Analysis
```

可见列结构为：

```text
左侧行标签
Header 1 (N = xx)
Header 2 (N = xx)
Treatment Difference
```

图片只展示两个治疗组。因此第一版建议限定为**恰好两个比较组**，并让用户显式指定：

- Header 1：reference treatment；
- Header 2：comparator treatment；
- Treatment Difference 的方向：Header 2 相对 Header 1。

### 2.2 行结构

图片可见的行层级为：

```text
Variable
  Time point/Subgroup

Participant status
  Number of participants
  Level 1 – n (%) [a, b]
    Status 1
    Status 2
    Status n
  Level 2 – n (%)
    Status 1
    Status 2
    Status n
  Level m – n (%)
    Status 1
    Status 2
    Status n

Unstratified odds [d]
  N
  (80% CI)
  (95% CI)
  p-value

Stratified odds [c, d]
  n
  (80% CI)
  (95% CI)
  p-value
  p-value (interaction)
```

图片底部还显示：

```text
<add other analyses as required similar to the format above>
```

因此计划中的 Builder 不把一个 endpoint 写死，而是维护一个**有顺序的 Analysis Block 列表**。每个 block 可以配置自己的 outcome、context、event、stratification 和显示标签。

### 2.3 脚注

图片可辨识的脚注意义为：

- `N = Number of participants in the analysis set`；
- `n = Number of participants with observed data`；
- `CI = Confidence Interval`；
- `a`：Events are `<add text>`；
- `b`：Chi-squared test；
- `c`：Stratification factors are `<add text>`；
- `d`：odds 与 odds ratio 来自 logit link 的 logistic regression；odds ratio `< 1.0` 表示 Header 2 相对 Header 1 事件率更低。

### 2.4 图片不能单独确定的内容

照片是视觉参考，不是完整统计 specification。以下含义不能从占位符唯一推出：

- `Level` 与 `Status` 是一个变量的两层 label，还是两个独立变量；
- `Level n (%)` 的百分比分母是 Header N、observed n，还是其他 denominator；
- `Treatment Difference` 是百分比差、odds ratio、p-value，还是按行变化的复合列；
- Chi-squared test 的 p-value 应放在哪一行、哪一列；
- Unstratified/Stratified odds 每个治疗组列中的值是 odds，还是模型估计的其他量；
- 80%/95% CI 使用 Wald、profile likelihood、exact 或其他方法；
- Stratified model 的 strata、subgroup 和 interaction 的确切模型式；
- zero cell、完全分离、准完全分离和不收敛时的处理；
- 是否要求与某个现有 SAS program 或 SAP 完全一致。

这些问题必须先冻结，不能由 Engine 或 SAS Generator自行猜测。

## 3. 建议的独立模块身份

本 shell 不应改造成现有 `categorical` 模块的一个开关。现有模块负责通用频数百分比；本 shell 增加二组比较、事件定义、logistic model、双置信水平、stratification 与 interaction，业务语义明显不同。

| 字段 | 建议值 |
| --- | --- |
| Module key | `efficacy_categorical` |
| UI title | `Efficacy Categorical Analysis` |
| Gallery title | `Efficacy Categorical Analysis` |
| Gallery category | `Efficacy` |
| Wide result kind | `efficacy_categorical` |
| Long result kind | `efficacy_categorical_long` |
| Model diagnostics kind | `efficacy_categorical_model`（仅在需要单独 Tab 时） |
| Configuration file | `efficacy_categorical_config.json` |
| Python reference engine | `python_efficacy_categorical_v1` |
| SAS wide output | `work.eff_cat_result` |
| SAS long output | `work.eff_cat_long` |
| SAS model output | `work.eff_cat_model` |

## 4. 第一版建议范围

### 4.1 纳入范围

- 一个或多个有顺序的 Analysis Block；
- 每个 block 一个主要 categorical outcome；
- 每个 block 零个或一个可选 nested status/detail variable；
- 每个 block 零个或多个 Time point/Subgroup context variables；
- 恰好两个 treatment levels，并显式设置 reference/comparator；
- 独立 Dataset Filter；
- 可选独立 Population Dataset 与 Population Filter；
- Header N、observed n、level/status n (%)；
- Chi-square comparison（方法待确认）；
- Unstratified logistic model；
- Stratified logistic model；
- 80% 与 95% CI；
- treatment effect p-value；
- 可选 interaction p-value；
- Wide Result、Long Result、model diagnostics 与 cell map；
- Count cell 与 model-universe drill-down；
- Configuration JSON v1；
- Jinja2 SAS Code Generator；
- DOCX shell、PNG preview、Builder Preview、Gallery 卡片；
- 中英文 README 与完整测试。

### 4.2 第一版明确不做

- 不支持三个及以上治疗组的全 pairwise matrix；
- 不支持 repeated-measures GEE、mixed model 或 random effects logistic model；
- 不支持 exact logistic regression、Firth correction 或 Bayesian model，除非用户明确要求；
- 不支持连续 outcome；
- 不生成 R code；
- 不修改现有 Categorical、Rule-based、AE、Baseline 或 PROC MEANS 的业务逻辑；
- 不把照片原图直接用作 Gallery preview；
- 不把真实项目标题、脚注内容或 treatment 名称写死到 Engine。

## 5. 建议的数据与分析 contract

本节是推荐草案，不是已批准结论。

### 5.1 Source 与 Population

建议支持两个彼此独立的数据源：

1. **Analysis Source**
   - 保存 outcome、treatment、context、status、stratification 数据；
   - 使用 Builder 自己的 Dataset Filter；
   - 后续 source Tab WHERE 改动不得静默覆盖 Builder filter。
2. **Population Source（可选）**
   - 通常为 ADSL；
   - 用于 Header `N`；
   - 拥有独立 Population Filter、Treatment Variable 和 Subject ID Variable；
   - 未选择时，可以允许从 Analysis Source 重算 Header N，但必须在 Run 前提示并记录 JSON contract。

推荐默认：生产临床表时使用独立 Population Source；Analysis Source fallback 只作为明确确认后的便利模式。

### 5.2 Subject、Treatment 与比较方向

- Subject ID 默认建议 `USUBJID`，但必须由用户选择；
- Analysis 与 Population 可以选择不同名称的 treatment variable；
- 两侧 treatment storage kind 必须兼容；
- missing Subject ID 建议作为 validation error，而不是静默计入或忽略；
- missing treatment 必须阻止运行；
- Builder 必须从 runtime raw values 中选择恰好两个 treatment levels；
- Header 1 为 reference，Header 2 为 comparator；
- JSON 必须保存 raw typed treatment values，不能只保存显示 label；
- comparison direction 固定写入 JSON，例如 `comparator_vs_reference`。

### 5.3 Analysis Block

建议每个 block 保存：

```text
block label
outcome variable
outcome display label
optional detail/status variable
ordered context variables
event value(s)
outcome level order
status level order
include/exclude missing outcome
stratification variables
interaction variable（如适用）
custom footnote a/c text
```

推荐把图片层级解释为：

```text
Outcome level（Level 1 / Level 2 / ...）
  Optional detail/status level（Status 1 / Status 2 / ...）
```

如果用户确认图片中的 Level 与 Status 实际是同一个变量的不同展示方式，则应在实施前简化模型，不能保留一个没有真实业务含义的 nested variable。

### 5.4 Context：Time point / Subgroup

- context variables 是零个或多个 raw typed variables；
- 完整 context combination 定义一个独立的显示和模型单元；
- numeric context 按 numeric raw value 排序；
- character context 默认大小写不敏感排序；
- missing context 默认建议排在最后并显示 `(Missing)`，是否允许需确认；
- subgroup interaction 不能仅凭变量名称猜测，必须在 block 中显式选择 interaction variable。

### 5.5 Header N

建议定义为：

```text
Population Filter 后，每个 treatment 中 distinct、非 missing Subject ID 数量
```

如果 context-specific Header N 被要求，则必须另外确认 Population Source 是否包含 context，以及 N 是否随 context 改变。默认建议 Header N 只按 treatment 计算，不随 outcome level 改变。

### 5.6 Observed n / Number of participants

建议定义为：

```text
Dataset Filter + 当前 context 后，outcome 非 missing 的 distinct Subject ID 数量
```

如果同一 Subject 在同一 `block + context + treatment` 有多条 outcome 记录：

- 相同 outcome/status 可以折叠为一个 participant；
- 冲突 outcome/status 建议阻止运行并列出冲突 key；
- 不允许静默选择 first/last 或按记录数放大 participant count。

这一规则必须由用户确认，因为它直接决定 `n`、百分比和模型输入。

### 5.7 Level 与 Status n (%)

推荐计数：

- Level row numerator：当前 context/treatment 中 outcome raw value 等于该 level 的 distinct Subject ID；
- Status child numerator：在该 Level universe 内，detail/status raw value 等于该 status 的 distinct Subject ID；
- Level 与 Status 都保存 zero-frequency cell；
- Total 不通过两个 treatment 相加；图片没有 Total column，第一版建议不生成 Total。

百分比分母必须在以下两个方案中选择：

1. **推荐候选 A：Observed n**
   - `level/status n / 当前 treatment 的 observed n * 100`；
   - 与脚注“小写 n = observed data”较一致。
2. **候选 B：Header N**
   - `level/status n / analysis-set N * 100`；
   - 与部分临床 `n (%)` 表习惯一致。

Engine、JSON、SAS、脚注和 drill-down 必须使用同一选择。

### 5.8 Event contract

Logistic model 必须使用显式 binary event：

- Builder 从 outcome raw values 中选择一个或多个 event values；
- event = selected raw value set；
- non-event = 明确进入模型且不属于 event set 的其他有效值；
- missing outcome 不进入 observed/model universe；
- 如果 nested Status 才是模型 event，则必须明确选择 `event_source=status`；
- 图片脚注 `Events are ...` 由 Builder 根据 event selection 生成可编辑文本，但 JSON 中以 raw values 为准。

禁止仅从显示 label、排序第一项、数值 `1` 或字符 `Y` 自动猜 event。

### 5.9 Treatment Difference / Chi-square

图片中的 `Treatment Difference` 与 footnote `Chi-squared test` 存在歧义。实施前必须选择：

- `risk_difference`：Header 2 event percentage - Header 1 event percentage；
- `chi_square_p_value`：该列实际展示 Pearson chi-square p-value；
- `risk_difference_and_p_value`：同一 block 使用独立行展示 difference 与 p-value；
- 其他 SAP 指定定义。

推荐不要把 p-value 塞进名为 Treatment Difference 的 cell。若业务需要两者，建议结果行明确分开：

```text
Treatment difference (percentage points)
Chi-square p-value
```

还需确认：

- difference 是百分点还是比例；
- 是否需要 difference CI；
- Chi-square 使用 Pearson、continuity-corrected、CMH 或 Fisher fallback；
- 小期望频数时是 warning、Fisher fallback 还是仍运行 Pearson。

### 5.10 Unstratified odds

推荐模型式：

```text
logit(P(event)) = intercept + treatment
```

建议显示：

- Header 1：reference treatment 的 event odds；
- Header 2：comparator treatment 的 event odds；
- Treatment Difference：odds ratio `Header 2 / Header 1`；
- N/n：进入该模型的 observed participant 数；
- 80% CI 与 95% CI：各自 estimate 的置信区间；
- p-value：治疗效应 `H0: OR = 1` 的 p-value。

图片似乎在所有列都画了 p-value 占位符，但统计上每个治疗组自身 odds 的 p-value 是否需要没有明确意义。推荐只在 Treatment Difference 列显示 treatment effect p-value，两个治疗组列留空；需用户确认。

### 5.11 Stratified odds

第一版推荐模型式：

```text
logit(P(event)) = intercept + treatment + stratification main effects
```

其中：

- stratification variables 由用户显式选择；
- character/numeric-coded categorical strata 均作为 categorical fixed effects；
- raw value 与 reference level 必须写入 JSON；
- treatment OR 仍为 Header 2 相对 Header 1；
- 模型使用与 unstratified model 相同的 event 与 observed universe。

Interaction p-value 推荐使用单独模型：

```text
logit(P(event)) = intercept + treatment + subgroup + treatment*subgroup
                  + remaining stratification main effects
```

并对全部 treatment-by-subgroup parameters 做 global interaction test。需要确认 interaction variable 是否就是当前 Subgroup context，还是独立选择。

### 5.12 估计、CI 与 p-value 方法

必须冻结：

- MLE fitting method；
- CI 是 Wald、profile likelihood 或其他；
- treatment p-value 是 Wald、likelihood-ratio 或 score；
- global interaction p-value 的检验方法；
- 收敛阈值与最大迭代次数；
- covariance matrix 类型；
- 是否使用频数权重或每 participant 一行模型数据。

推荐第一版候选：

```text
participant-level binary observations
maximum likelihood logistic regression
Wald CI on log-odds scale, exponentiated for odds/OR
Wald treatment p-value
global Wald interaction p-value
```

如果要求与现有 SAS SAP/程序完全一致，应以该程序的方法为准，而不是采用上述默认。

### 5.13 Zero cells、分离与不收敛

必须定义可审计行为。推荐第一版：

- 任何 treatment 没有 observed participants：该 context/model 显示 `NE`；
- 完全或准完全分离：不自动加 0.5、不静默改用 Firth；显示 `NE` 并记录 warning；
- Hessian 不可逆或模型不收敛：显示 `NE`，保留 diagnostics；
- 单一 event 或单一 non-event：odds/OR/CI/p-value 显示 `NE`；
- Count/percentage 仍可正常显示，不因 model failure 丢失；
- SAS Generator 也必须生成显式 diagnostics/handling，不得与 Python 静默分叉。

如果用户要求 continuity correction、Firth 或 exact logistic，应作为独立 contract 和额外阶段。

## 6. 显示 contract 草案

### 6.1 Wide Result

建议结果列：

```text
ROW_LABEL
HEADER_1
HEADER_2
TREATMENT_DIFFERENCE
```

metadata label 保存实际 treatment display label，SQLite column name 保持稳定。结果按以下顺序写入：

1. Block label；
2. Context label；
3. Outcome label；
4. Number of participants；
5. Level rows；
6. Status child rows；
7. Unstratified odds block；
8. Stratified odds block；
9. Interaction row（如启用）。

### 6.2 数值格式

图片占位符暗示但没有冻结精度。建议 Builder/JSON 明确保存：

| 内容 | 推荐默认 |
| --- | --- |
| Counts | integer |
| Percent | 1 decimal |
| Treatment difference | 3 decimals或按百分点精度确认 |
| Odds | 1 decimal（图片暗示） |
| Odds ratio | 1 decimal或 3 decimals，需确认 |
| CI limits | 1 decimal（图片暗示） |
| p-value | 4 decimals，低于阈值显示 `<0.0001` |
| Rounding | `ROUND_HALF_UP` 用于 display；模型估计保留 full precision |

这些默认必须经确认，不能直接从 `xx.x`/`x.xxx` 占位符推断为业务规范。

### 6.3 Footnote

Shell DOCX 使用泛化占位脚注；实际 Result 需要由 config 生成：

- Header N / observed n 定义；
- CI 全称；
- event raw values 的显示文本；
- test method；
- stratification factors；
- OR direction。

第一版 Viewer wide table不必把长脚注写入每一行，但 Configuration JSON、SAS output metadata 与 shell preview 必须可追溯。

## 7. Drill-down contract

本模块的 Drill-down 定义为**需要**。

### 7.1 Count cell

- Header N：Population universe subjects；
- Number of participants：observed outcome subjects；
- Level n (%)：该 raw level 的 participant source rows；
- Status n (%)：该 Level + Status 的 participant source rows；
- Percentage denominator：按已批准的 observed n 或 Header N universe。

右键菜单建议提供：

```text
Drill Down to Numerator Participants
Drill Down to Denominator Participants
```

### 7.2 Model cell

Odds、OR、CI、p-value 不是单个 source value，不能反向搜索显示数字。建议这些 cell 打开：

```text
Open Model Analysis Rows
```

- Header 1/2 odds cell：可限定对应 treatment；
- Treatment Difference OR/CI/p-value：使用两个 treatment 的完整模型 universe；
- Stratified/interaction cell：使用完整模型 universe并保留 strata/subgroup columns；
- Query Tab 显示基础 SAS-like filter，同时标题明确 `Model Universe`；
- 如果 participant-level collapsing 不能用一个 WHERE 完整表达，Query snapshot 仍按实际模型输入构造，并在 status 中说明去重 key。

### 7.3 Cell map

`result_store.py` 必须保存 raw typed mapping，至少包含：

```text
result_row
column_name
block_id
row_type
context_json
outcome_level_json
status_level_json
treatment_json
model_key
numerator_universe_key
denominator_universe_key
```

不得从 `ROW_LABEL`、格式化 odds、CI 文本或 column label 反向解析。

## 8. Configuration JSON v1 草案

建议顶层：

```json
{
  "type": "efficacy_categorical_analysis",
  "version": 1,
  "input": {},
  "variables": {},
  "dataset_filter": {},
  "population": {},
  "subject": {},
  "treatment": {},
  "analyses": [],
  "counts": {},
  "comparison": {},
  "models": {},
  "missing": {},
  "sort": {},
  "display": {},
  "drilldown": {},
  "calculation": {},
  "output": {},
  "targets": {}
}
```

### 8.1 必须保存的 reusable contract

- input kind/format/source path/dataset；
- source variable metadata；
- Dataset Filter text + AST；
- Population input、metadata、filter text + AST；
- Subject/Treatment variable mappings；
- raw typed reference/comparator treatment values；
- ordered Analysis Blocks；
- outcome/detail/context/strata/interaction variables；
- event raw values；
- count、denominator、missing、duplicate policy；
- comparison/test/model/CI/p-value method；
- sorting and formatting；
- Python reference engine ID；
- SAS target names。

### 8.2 Runtime snapshot

可保存但不得当成未来 SAS runtime 规则：

- resolved context combinations；
- resolved outcome/status levels；
- runtime display labels；
- fit diagnostics；
- resolved model design columns；
- warnings。

SAS Generator 必须从 reusable rule 在新数据上重新发现 levels、构建设计矩阵并拟合模型，不能硬编码本次 Python snapshot。

## 9. Python Reference Engine 规划

### 9.1 模块文件

```text
clinical_data_viewer/efficacy_categorical/
├── __init__.py
├── models.py
├── engine.py
├── model_fitting.py
├── result_store.py
├── configuration.py
└── drilldown.py
```

将 model fitting 单独放入 `model_fitting.py`，避免 `engine.py` 同时承担数据聚合、logistic 数值算法、显示和 SQLite schema。

### 9.2 Engine pipeline

```text
validate source/population/config
    ↓
compile independent filters
    ↓
resolve raw treatment values and ordered analysis blocks
    ↓
build participant-level analysis universe per block/context
    ↓
validate duplicates/conflicting outcomes
    ↓
calculate Header N / observed n / Level / Status counts
    ↓
calculate chi-square or approved comparison
    ↓
fit unstratified model
    ↓
fit stratified and optional interaction model
    ↓
write wide rows + long rows + model diagnostics + cell map
    ↓
write configuration JSON in the same temp result directory
```

### 9.3 数据访问

- 使用 SQLite 只读 source cache；
- 每个 block 只选择实际所需列；
- count/denominator 优先使用 SQL `GROUP BY` 与 `COUNT(DISTINCT ...)`；
- 模型只把当前 block/context 所需的 participant-level columns 载入内存；
- 不把整张大型 source 一次性载入 pandas；
- Population N 在相同 treatment/filter contract 下缓存一次；
- worker 定期 report progress，并检查取消/关闭状态。

### 9.4 Logistic 实现依赖选择

当前项目没有 logistic regression 实现，也没有 `statsmodels` 依赖。实施前建议二选一：

1. **推荐：增加受控版本的 `statsmodels`**
   - 使用成熟 GLM/Logit fitting、covariance、Wald inference；
   - 需要验证 Windows wheel、PyInstaller 体积和隐藏依赖；
   - 仍需用固定 fixture 与 SAS 结果验证。
2. **不推荐：仅用 SciPy 自行实现 MLE/Hessian/Wald**
   - 可避免新依赖；
   - 但 separation、rank deficiency、categorical encoding、global tests 和 diagnostics 风险更高；
   - 临床统计维护成本明显更大。

计划推荐方案 1，但只有用户批准依赖与模型方法后才执行。若采用任何统计库，实施前按项目 AGENTS 规则读取当前官方文档。

### 9.5 Python/SAS 一致性

- Python Engine 是 reference engine；
- 准备至少 6 组小型可手算 fixture；
- 保存期望 count、odds、OR、CI、p-value；
- 另准备一组 SAS PROC LOGISTIC 对照结果；
- 对估计值与 CI 使用明确 tolerance；
- p-value 只在同一检验方法下比较；
- 任何 Python/SAS 方法差异必须修改 contract 或明确记录，不能只放宽 tolerance。

## 10. Result Store 规划

临时目录：

```text
TempManager/current-session/<result-id>/
├── dataset.sqlite
└── efficacy_categorical_config.json
```

`dataset.sqlite` 建议包含：

- `dataset`：默认 wide result；
- `efficacy_categorical_long`：权威 long rows；
- `efficacy_categorical_model`：模型 estimate/SE/CI/p-value/diagnostics；
- `efficacy_categorical_cell_map`：cell 到 universe 的 raw mapping；
- `cache_info`：普通 Viewer cache contract。

Long result 建议字段：

```text
block_order
context_order
row_order
column_order
block_id
row_type
row_label
context_json
outcome_level_json
status_level_json
treatment_json
statistic_key
count_value
denominator_value
estimate
standard_error
confidence_level
lower_limit
upper_limit
p_value
display_value
model_key
warning_code
```

排序必须使用显式 order fields，不依赖 SQLite `rowid` 或插入偶然顺序。

## 11. Builder UI 规划

### 11.1 Builder Selection

`EfficacyCategoricalBuilderSelection` 只保存不可变用户输入，不保存 `DatasetTab`、Qt widget 或 runtime fit result。

### 11.2 页面结构

建议使用可滚动的分区 UI：

1. **Source**
   - Analysis Dataset；
   - Dataset Filter；
   - Subject ID；
   - Treatment Variable；
   - Reference/Comparator raw values。
2. **Population / Header N**
   - Population Dataset；
   - Population Filter；
   - Population Subject ID；
   - Population Treatment Variable；
   - fallback policy。
3. **Analysis Blocks**
   - Add/Remove/Up/Down；
   - Block label；
   - Outcome Variable；
   - Optional Status Variable；
   - Context Variables；
   - Event Values；
   - Level/Status ordering；
   - missing policy。
4. **Comparison**
   - percentage denominator；
   - Treatment Difference definition；
   - chi-square/test method；
   - small-cell policy。
5. **Models**
   - unstratified enabled；
   - stratified enabled；
   - strata variables；
   - interaction variable；
   - CI levels；
   - CI/p-value method；
   - convergence policy（只显示已批准选项）。
6. **Display**
   - labels；
   - decimals；
   - p-value threshold；
   - footnote text。
7. **Actions**
   - Shell Preview；
   - Run；
   - SAS Code Generator；
   - Clear。

### 11.3 UI 生命周期

- Source 第一次选择时可继承当前 Dataset WHERE；以后 Builder filter authoritative；
- Source tab 关闭前警告并阻止，直到 Clear/切换 source；
- Source Reload 时禁用 Run，完成后刷新 metadata并裁剪无效 selection；
- Result close 不清空 Builder；
- 只有 Clear 清除 Builder 配置并释放固定 source；
- busy 时禁用 Run、source change 与 codegen；
- Merge source 如果 Python 支持但 SAS 不支持，SAS 按钮保持 disabled；
- ComboBox/SpinBox 禁用鼠标滚轮误改；
- 窄 Dock 下按钮与错误信息仍可见。

## 12. Controller 与主窗口接入

新增：

```text
clinical_data_viewer/controllers/analysis/efficacy_categorical.py
```

该 Controller 独立拥有：

- source/population bindings；
- Engine 与 model fitter；
- result contexts；
- worker run/completed/failed；
- JSON path；
- wide/long/model Tab lifecycle；
- drill-down；
- SAS code dialog；
- retained temp directories；
- Reload lifecycle。

`AnalysisController` 只注册 controller、连接 signals 和 Gallery route。`MainWindow` 只增加：

- Tools action；
- `show_efficacy_categorical_builder()`；
- Analysis Dock 显示/宽度；
- 通用 result signal 路由；
- browse population host surface（如需要）。

任何 count、model、filter、JSON、drill-down 条件不得进入 `MainWindow`。

## 13. SAS Code Generator 规划

### 13.1 文件

```text
clinical_data_viewer/codegen/sas/efficacy_categorical_generator.py
clinical_data_viewer/codegen/sas/templates/efficacy_categorical.sas.j2
```

Generator 只接收 JSON-compatible dict，并验证：

- type/version/reference engine；
- source/population format；
- event/raw treatment/reference contract；
- count/denominator/missing/duplicate contract；
- comparison/test method；
- unstratified/stratified/interaction method；
- CI levels、CI method、p-value method；
- display precision；
- Merge rejection。

### 13.2 SAS 程序结构

模板建议分段：

```text
Configuration and labels
Prepare analysis source
Prepare population/Header N
Resolve contexts and outcome/status levels
Participant-level deduplication and conflict checks
Counts and percentages
Treatment comparison / chi-square
Unstratified logistic regression
Stratified logistic regression
Interaction test
Assemble long result
Assemble wide result
Diagnostics
Cleanup
```

实现候选通常会涉及 `PROC SQL`、`PROC FREQ`、`PROC LOGISTIC` 与 `ODS OUTPUT`，但准确 statement/options 必须在统计 contract 冻结后依据当前官方 SAS 文档确定。不得先写一份看似合理但方法不一致的 SAS。

### 13.3 Codegen 约束

- Filter 使用现有 AST serializer 与 SAS renderer；
- source/population 使用动态 lowercase library/member；
- 非标准 SAS identifier 使用 name literal；
- character/numeric event 和 treatment 使用 raw typed literal；
- CLASS reference 与 treatment comparison direction 显式生成；
- runtime 重新发现 context/level；
- 不依赖项目私有宏；
- 最终 output 不在 cleanup 删除；
- 生成代码集中提供 label、event text、strata text 编辑区；
- Python 不用 `lines.append()` 拼大段 SAS。

## 14. Shell DOCX 与 PNG 规划

审批后创建：

```text
docs/shells/efficacy-categorical-analysis-shell.docx
clinical_data_viewer/assets/shells/efficacy_categorical.docx
clinical_data_viewer/assets/shells/efficacy_categorical.png
```

规则：

- `docs/*.docx` 是唯一可编辑来源；
- packaged DOCX 与 source DOCX byte-identical；
- PNG 从最终 DOCX 渲染；
- 不用带透视、反光和桌面的照片作为产品 preview；
- 采用 landscape clinical three-line layout；
- 保留两治疗组 + difference、Level/Status 缩进、odds blocks 与脚注层级；
- 标题、Header、事件、strata 与 shell note 使用中性占位符；
- 如果内容无法在一页无裁切展示，允许两页 PNG preview，并通过 Gallery `preview_paths` 注册；
- 每页目视检查线条、分页、脚注、CI、上标和缩进。

## 15. Gallery 与文档接入

Gallery 卡片建议：

```python
TableShell(
    "efficacy_categorical",
    "Efficacy Categorical Analysis",
    "Categorical response, treatment comparison, and logistic odds analysis",
    "Efficacy",
    "clinical_data_viewer/assets/shells/efficacy_categorical.png",
    ("Categorical", "Odds Ratio", "Logistic"),
)
```

路由必须：

```text
Gallery
  -> MainWindow.show_efficacy_categorical_builder()
  -> AnalysisController
  -> independent module Controller
```

同步更新：

- `README.md`；
- `README.en.md`；
- 项目结构说明；
- 功能限制；
- Python/SAS 已验证范围；
- Windows 手工验收状态。

## 16. 预计文件清单

### 16.1 新增文件

```text
docs/plans/efficacy-categorical-analysis-plan.md
docs/shells/efficacy-categorical-analysis-shell.docx
clinical_data_viewer/assets/shells/efficacy_categorical.docx
clinical_data_viewer/assets/shells/efficacy_categorical.png
clinical_data_viewer/efficacy_categorical/__init__.py
clinical_data_viewer/efficacy_categorical/models.py
clinical_data_viewer/efficacy_categorical/model_fitting.py
clinical_data_viewer/efficacy_categorical/engine.py
clinical_data_viewer/efficacy_categorical/result_store.py
clinical_data_viewer/efficacy_categorical/configuration.py
clinical_data_viewer/efficacy_categorical/drilldown.py
clinical_data_viewer/ui/efficacy_categorical_builder.py
clinical_data_viewer/controllers/analysis/efficacy_categorical.py
clinical_data_viewer/codegen/sas/efficacy_categorical_generator.py
clinical_data_viewer/codegen/sas/templates/efficacy_categorical.sas.j2
tests/test_efficacy_categorical.py
tests/test_efficacy_categorical_configuration.py
tests/test_efficacy_categorical_model_fitting.py
tests/test_efficacy_categorical_result_store.py
tests/test_efficacy_categorical_drilldown.py
tests/test_efficacy_categorical_builder.py
tests/test_efficacy_categorical_sas_codegen.py
tests/test_efficacy_categorical_shell.py
```

### 16.2 预期窄修改文件

```text
clinical_data_viewer/ui/analysis_panel.py
clinical_data_viewer/ui/table_shell_gallery.py
clinical_data_viewer/controllers/analysis/__init__.py
clinical_data_viewer/controllers/analysis_controller.py
clinical_data_viewer/codegen/sas/__init__.py
clinical_data_viewer/ui/main_window.py
pyproject.toml / requirements.txt（仅在批准统计依赖后）
SASDataViewer.spec（仅检查资源收集方式；不逐文件硬编码）
README.md
README.en.md
tests/test_analysis_controller.py
tests/test_shell_assets.py 或独立 shell test
tests/test_ui_smoke.py
```

## 17. 测试计划

### 17.1 Models / Validation

- 未选择 source/population；
- variable 不存在或 kind 不兼容；
- missing subject/treatment；
- treatment 不是恰好两个 levels；
- reference 与 comparator 相同；
- event values 为空、重复或不存在；
- context/status/strata 变量重复；
- interaction 未包含有效 subgroup；
- unsupported CI/test/model method；
- unsupported source kind / Merge codegen rejection；
- decimals/CI levels 越界。

### 17.2 Count / Percentage

- Header N 独立 Population Filter；
- observed n；
- Level distinct subject count；
- Status nested count；
- duplicate identical record折叠；
- conflicting participant outcome error；
- zero-frequency treatment cell；
- denominator zero；
- missing outcome/status/context；
- raw numeric/character levels；
- context组合；
- ordering；
- candidate A/B percentage denominator；
- no Total；
- display rounding 与 full-precision storage。

### 17.3 Comparison / Chi-square

- 2x2 与 Rx2 table；
- approved difference direction；
- approved chi-square method；
- small expected count policy；
- all-zero row；
- p-value formatting；
- difference/CI（如批准）；
- fixed expected numeric fixtures。

### 17.4 Logistic model

- balanced binary example；
- reference/comparator direction；
- per-treatment odds；
- OR；
- 80%/95% CI；
- treatment p-value；
- one/multiple stratification variables；
- categorical reference levels；
- interaction global p-value；
- numeric-coded categorical strata；
- zero event/non-event；
- complete/quasi separation；
- collinearity/rank deficiency；
- non-convergence；
- missing model covariates；
- Python vs approved SAS fixture tolerance。

### 17.5 Result / Drill-down / Lifecycle

- wide row hierarchy；
- long explicit order；
- model diagnostics；
- raw cell map；
- numerator/denominator/model universe drill-down；
- result WHERE/sort/page 后仍能定位 cell；
- Total/difference 不错误附加单 treatment 条件；
- stale callback、closed source/result；
- JSON 与 result 同生命周期；
- source/population retain/release；
- result close 不清 Builder；
- Clear 才释放 fixed source。

### 17.6 UI / Gallery

- Add/Remove/Up/Down Analysis Blocks；
- invalid selection message；
- source Reload；
- busy/failure recovery；
- click-only combo/spinbox；
- 窄 Dock 可滚动；
- Preview；
- hidden Dock -> Gallery -> Preview -> Open Builder；
- Tools menu route；
- Long/Model result actions 只在正确 result kind enabled；
- Merge source SAS button disabled。

### 17.7 SAS Generator

- JSON validation；
- independent source/population Filter AST；
- typed raw literals；
- reference/comparator；
- counts/denominator；
- approved comparison/test method；
- unstratified/stratified/interaction model；
- CI/p-value method；
- runtime levels；
- nonstandard SAS names；
- Jinja template加载；
- readable sections；
- diagnostics；
- cleanup 不删除 final；
- Merge rejection。

### 17.8 Shell assets

- source/package DOCX byte-identical；
- PNG signature；
- resource_path 可读取；
- Gallery preview 非空；
- 一页或多页 preview 顺序；
- 目视无裁切、断线、重叠或缺字。

## 18. 实施阶段与停点

### Phase 0：冻结业务 contract

1. 用户回答第 19 节问题；
2. 将答案写回本文件为 Approved Contract；
3. 确认是否有 SAP、现有 SAS program 或可核对结果；
4. 再次获得开始实施授权。

停点：任何统计问题仍不清楚时不进入 Phase 1。

### Phase 1：Shell 资源

1. 创建中性 DOCX；
2. 渲染 PNG；
3. 目视检查；
4. 同步 packaged assets；
5. shell tests。

停点：用户确认 shell 视觉结构后进入 Engine。

### Phase 2：Models 与 Python fixtures

1. models/validation；
2. count/model fixture；
3. 先写失败测试；
4. 冻结 Python expected results。

### Phase 3：Python Engine / Result / Drill-down

1. count/percentage；
2. comparison；
3. logistic fitting；
4. wide/long/model/cell map；
5. drill-down；
6. lifecycle tests。

停点：Python reference engine 全部通过后才开始 JSON/SAS。

### Phase 4：Configuration JSON v1

1. reusable contract；
2. runtime snapshot；
3. Filter AST；
4. temp lifecycle；
5. JSON tests。

### Phase 5：Builder / Controller / MainWindow route

1. Builder UI；
2. independent Controller；
3. AnalysisPanel；
4. MainWindow narrow route；
5. Reload/busy/close lifecycle；
6. UI tests。

### Phase 6：SAS Generator

1. 查阅批准方法对应的当前 SAS 官方文档；
2. JSON validation；
3. Jinja2 template；
4. codegen tests；
5. 与 SAS fixture 对照；
6. 记录无真实 SAS 环境时的未验证边界。

### Phase 7：Gallery / README / Packaging

1. Gallery card；
2. MainWindow route smoke test；
3. README 中英文；
4. package data/PyInstaller检查；
5. Windows manual checklist。

### Phase 8：最终验证

建议执行：

```bash
.venv/bin/ruff check clinical_data_viewer tests run.py
.venv/bin/ruff format --check clinical_data_viewer tests run.py
.venv/bin/python -m compileall -q clinical_data_viewer tests run.py
QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest discover -s tests
git diff --check
```

并额外报告：

- 模块定向测试；
- 全量测试；
- shell视觉验收；
- Windows/PyInstaller；
- 真实 SAS code run；
- 真实临床数据验收；
- 所有仍 pending 的项目。

## 19. 实施前必须确认的问题

以下问题必须有明确答案；括号内为本计划的推荐起点，不代表已经批准。

1. **Level 与 Status 的关系**：是两个变量的父子层级，还是同一个变量的不同展示？（推荐：Outcome Level + optional Status detail variable）
2. **Analysis Source**：一行一受试者，还是可能每受试者每 timepoint 多行？冲突重复记录如何处理？（推荐：同 key 同值折叠，冲突值报错）
3. **Header N 来源**：独立 ADSL/Population Filter，还是 Analysis Source？（推荐：独立 Population，允许明确 fallback）
4. **Level/Status 百分比分母**：Header N 还是 observed n？（图片不足以判断；需 SAP 确认）
5. **Event 定义**：由 Outcome Level 还是 Status Level 产生？是否允许多个 event values？
6. **Treatment Difference**：风险差、p-value、OR，还是其他？方向和单位是什么？
7. **Chi-square**：Pearson、continuity correction、CMH，还是小样本时 Fisher？p-value 放在哪一行？
8. **Unstratified odds**：是否按 `event/(non-event)`；Header 1/2 显示各自 odds，Difference 显示 OR？
9. **Stratified odds**：是 logistic treatment + strata fixed effects，还是 CMH/common OR 或其他 SAP 模型？
10. **Interaction p-value**：interaction variable 是 Subgroup，还是独立选择？使用 global Wald、LR 还是其他检验？
11. **CI 与 p-value 方法**：Wald/profile/exact；Wald/LR/score？80% 和 95% 是否都必须？
12. **模型 reference**：Header 1 为 reference，OR 固定 Header 2/Header 1，是否确认？
13. **Zero cell / separation**：显示 `NE` 并 warning，还是使用 continuity correction/Firth/exact？（推荐第一版 `NE`）
14. **Missing**：missing outcome 排除；missing context 是否保留 `(Missing)` block；missing Subject/Treatment 是否报错？
15. **排序**：context、Level、Status 使用 runtime raw ascending，还是需要自定义顺序？
16. **精度**：percent、difference、odds、OR、CI、p-value 的 decimals 与 `<0.0001` 规则？
17. **模型依赖**：是否批准加入受控版本 `statsmodels`，并接受 Windows/PyInstaller 验证工作？（推荐批准）
18. **SAS 对照**：是否有 SAP、现有 SAS code、mock data 或期望 output 可用于 parity validation？
19. **Shell 标题/表号/脚注**：保留 `04-001-G` 与原英文脚注，还是制作通用无项目编号版本？（推荐 Gallery 资源使用通用标题）
20. **多 Analysis Blocks**：第一版是否需要一个 Builder 同时配置多个 blocks？（图片明确暗示可添加其他 analyses，推荐支持）

## 20. 完成定义

只有同时满足以下条件，模块才可称为完成：

1. 第 19 节全部影响统计意义的问题已确认并写入 Approved Contract；
2. 不修改现有分析模块业务语义；
3. Shell DOCX/PNG 一致并目视通过；
4. Python reference counts 与 model fixtures 通过；
5. Header N、observed n、percentage denominator、event 和 difference 均可从 JSON 直接读懂；
6. Wide、Long、Model diagnostics 和 drill-down 使用同一 universe；
7. JSON 是 Python 与 SAS 的唯一业务 contract；
8. SAS Generator 只消费 JSON，并由 Jinja2 渲染；
9. Python 与 SAS 对批准的模型方法有可解释的 parity evidence；
10. zero cell、separation、missing、duplicate、non-convergence 都有确定行为；
11. Gallery 经过 MainWindow route 并恢复 Analysis Dock；
12. Builder 配置只由 Clear 清除；
13. 运行时结果和 JSON 使用 session temporary lifecycle；
14. 定向、相关回归、全量测试结果如实报告；
15. Windows package、真实 SAS 和真实数据中未验证的内容明确标记为 pending；
16. 用户明确要求后才 commit/push。
