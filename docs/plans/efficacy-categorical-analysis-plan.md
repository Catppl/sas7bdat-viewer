# Efficacy Categorical Data Analysis Shell 详细开发计划

计划日期：2026-10-28
最近业务确认：2026-11-19
计划状态：**第一版业务 contract 与推荐统计方法已批准；实施已获授权并开始**
参考资料：

- `docs/table-shell-builder-codegen-gallery-execution-playbook.md`
- 用户提供的 `Photo 1.jpg` 与 `Photo 2.jpg`
- 用户提供的 `Comparative Study Design` 方法参考图（two-group nominal categorical 对应
  Chi-square/Fisher；有 covariates 时可使用 model-based analysis）
- 现有独立 Categorical、Baseline Characteristics、Change from Baseline、AE Table 模块

## 1. 审批边界

本文件记录图片 shell 的转录、已批准 contract、架构、文件清单、实施顺序和验收标准。

用户已于 2026-11-19 批准第 1.3 节与第 19 节的推荐实施方案。此前“只写计划、不施工”的
门槛已经解除；本次实施边界为：

- 只新增独立的 Efficacy Categorical 模块，不改现有 Categorical Table 的统计语义；
- 允许新增 Python Engine、Builder、Controller、Gallery、Configuration JSON、SAS Generator
  及 shell assets；
- `statsmodels>=0.14.5,<0.15` 是本模块获批使用的唯一新增统计依赖；
- 未经用户单独要求，不执行 Git commit 或 push；
- Windows/PyInstaller、真实 SAS 和真实临床数据属于外部验收，不以本地单元测试冒充通过。

实施前必须重新检查当时的 `git status`，保留并隔离用户已有改动；不得把其他模块的未提交
工作混入本模块提交。

### 1.1 已确认的第一版业务 contract（2026-11-19）

本节优先级高于后文仍保留的历史推荐方案。后文如出现 nested Status、自动选择检验方法、
CMH 作为 Stratified odds 主方法等冲突描述，以本节为准，并应在施工前继续清理。

#### 数据与显示层级

- 每个 Analysis Block 只选择**一个 categorical outcome variable**；照片中的 `Level` 与
  `Status` 不解释为两个 source variables，也不建立第二个 nested Status role；
- `Participant status` 使用 outcome variable 的显示 label，明细行来自该变量的 runtime raw
  levels；raw value、display label 与排序必须分别保存；
- Header 大写 `N` 来自独立 Population Dataset + Population Filter，按 treatment 计算 distinct
  Subject ID；
- 小写 `n` 是当前 Context × Treatment 下 outcome 非缺失的 observed distinct Subject ID；
- level `n (%)` 的百分比分母固定使用对应 Context × Treatment 的 observed `n`，不是 Header
  Population `N`；
- outcome missing 不进入 observed denominator、event/non-event universe 或模型；missing
  Subject/Treatment 的处理仍按本计划的 validation error 边界执行。

#### Event、风险差与分类检验

- Event 必须由用户从同一个 outcome variable 的 raw levels 中显式选择；禁止根据 `1`、`Y`、
  第一项或显示 label 自动猜测；第一版 JSON 使用 `event_values` raw typed value array，至少一项；
- non-event 是当前 observed universe 中不属于 `event_values` 的其他非缺失 raw levels；
- Control/Reference 为 Header 1，Treatment/Comparator 为 Header 2；
- event risk = `event subject n / observed n`；
- Treatment risk difference 固定为 `100 × (Treatment risk - Control risk)`，单位为 percentage
  points；风险差与显著性检验 p-value 必须使用两个独立结果行，不能把 p-value 塞进名为
  `Treatment Difference` 的 cell；
- Builder 让用户显式选择 `Pearson Chi-square` 或 `Fisher Exact`；程序不自动切换方法；
- 选择 Pearson Chi-square 时仍计算 expected cell diagnostic。若任一 2×2 expected cell `< 5`，
  Builder/运行结果/SAS log 给出建议改用 Fisher 的 warning，但继续执行用户选择的 Chi-square；
- 选择 Fisher Exact 时直接执行 Fisher；实际使用的方法写入 Configuration JSON、结果诊断与
  生成的 SAS 程序，保证可追溯。

#### Odds、Stratified odds 与 interaction

- Unstratified odds 使用 participant-level binary Logistic regression with logit link：
  `event ~ treatment`；
- Control/Treatment 列显示各自 event odds；Treatment Difference 列显示
  `Treatment odds / Control odds`；OR 方向固定为 Header 2 / Header 1，`OR < 1` 表示
  Treatment event rate 较低；
- Stratified odds 继续使用 Logistic regression with logit link：
  `event ~ treatment + explicitly selected stratification main effects`；不把 CMH/common OR
  作为第一版 Stratified odds 的默认计算方法；
- Stratified odds 普通 `p-value` 是调整 strata 后的 treatment effect test，不是 strata main
  effect p-value；
- 可选 `p-value (interaction)` 来自 `treatment × explicitly selected interaction variable` 的
  global Wald chi-square test；未选择 interaction variable 时不显示该行。

#### 已确认的非自动化边界

- 不根据 expected counts 自动从 Chi-square 切换到 Fisher；
- 不根据模型诊断自动改变 event、reference、strata 或 interaction；
- 不根据字符排序决定 Control/Treatment 或 OR 方向；
- 不在 zero cell、separation 或不收敛时静默使用 correction/Firth/exact logistic；描述性结果
  继续输出，受影响模型结果显示 `NE`，同时保存 diagnostic 并提示 warning。

### 1.2 Comparative Study Design 参考图的适用解释

- 当前 event/non-event × two-treatment 分析属于 two-group nominal categorical 2×2 comparison，
  因此参考图中的 Pearson Chi-square 与 Fisher Exact 适用；
- 参考图中的 Mantel-Haenszel/CMH 是 ordinal/multicenter categorical 的候选方法，但本 shell
  footnote 已明确 odds/OR 来自 logit-link Logistic regression，因此第一版 Stratified odds
  继续使用 Logistic + strata main effects；
- 参考图不决定风险差、OR、CI 或 interaction 的展示位置；这些以本文件已确认的 shell contract
  为准；
- 参考图不授权自动选择检验方法，最终仍由 Builder 用户明确选择 Chi-square 或 Fisher。

### 1.3 已批准的推荐统计实施办法（2026-11-19）

- Analysis Source uniqueness key 固定为 Subject × Context × Treatment；同 key 完全相同的
  outcome raw value 折叠为一个 participant，出现冲突 outcome values 时阻止运行；
- Event 允许用户选择一个或多个 outcome raw levels；所选集合合并为 event，其他 observed
  nonmissing levels 合并为 non-event；
- 分类检验固定使用 treatment × event/non-event 2×2 universe，不对全部 raw levels 做 R×2
  omnibus test；
- Pearson 选择使用普通 Pearson Chi-square，不使用 Yates continuity correction；Fisher
  使用 two-sided Fisher Exact；任一 expected cell `< 5` 只产生 warning；
- Risk Difference 第一版只输出 Treatment − Control percentage-point point estimate，不输出 CI；
- Logistic 使用 participant-level Binomial GLM with logit link、maximum likelihood/IRLS、
  model-based nonrobust covariance；
- odds/OR 的 80% 与 95% CI 使用 log-odds coefficient Wald CI 后 exponentiate；Builder 可分别
  勾选 80% 与 95% CI，默认两者都显示；
- treatment-effect p-value 使用 Wald z test，只显示在 Treatment Difference 列；两个 treatment
  自身 odds 不显示 mean-vs-zero/intercept p-value；
- stratification variables 第一版全部作为 categorical fixed effects，必须显式保存 raw reference
  level；continuous covariate role 延期；
- interaction variable 独立选择并按 categorical fixed effect 处理；interaction p-value 使用
  treatment × interaction variable 全部参数的 global Wald chi-square test；
- stratified block 的 Control/Treatment odds 定义为各 categorical strata 均处于用户显式选择
  reference level 时的模型 odds；Difference OR 是同一 reference profile 下的
  Treatment/Control OR；第一版不静默改为 marginal/standardized odds；
- zero event/non-event cell、完全/准完全分离、rank deficiency、Hessian/covariance failure 或
  non-convergence：count、percentage 与 Risk Difference 仍输出；受影响模型结果显示 `NE`，
  保存 diagnostics 并给出 warning；不自动加 0.5、不自动切换 Firth/exact Logistic；
- missing outcome 排除；missing Context 排除并写 exclusion summary；missing Subject 或
  Treatment 阻止运行；
- level/context 默认按 typed raw ascending，Builder 允许显式自定义 raw-value order；
- 不进行 multiplicity adjustment；所有 p-values 标记为 nominal；
- display defaults：count integer，percent/risk difference/odds/OR/CI 1 decimal，p-value 4
  decimals，低于 `0.0001` 显示 `<0.0001`；Builder 保存最终 0–4 decimals，Python/SAS 不再
  自行推导 base decimals；
- Python model fitting 使用受控依赖 `statsmodels>=0.14.5,<0.15`，GLM API 与 joint Wald
  restriction 按当前官方 stable documentation 实现；SAS 使用 `PROC FREQ` 与
  `PROC LOGISTIC`，准确 ODS table/options 在模板施工时依据官方 SAS 文档核对；
- 第一版支持一个 Builder 内一个或多个有顺序的 Analysis Blocks；Gallery 使用中性通用标题，
  实际 event/strata/test footnotes 由 Configuration JSON 生成；
- Drill-down 是必需能力：Header N、observed denominator、level/event numerator、Risk Difference
  2×2 universe、categorical-test universe、unstratified/stratified/interaction model universe 均
  保存 raw typed cell mapping；
- 不生成 Total treatment column；最终列固定为 Control、Treatment 与 Treatment Difference。

### 1.4 当前施工进度（2026-11-19）

- 已完成 shell DOCX、渲染 QA、裁白 PNG 与 packaged assets；
- 已建立独立 models、configuration、Python engine、model fitting、result store 与 drilldown；
- 已接入 Builder、Controller、AnalysisPanel、MainWindow、Tools 菜单与 Table Shell Gallery；
- 已建立可重复使用的 JSON/SAS review fixture；
- SAS 模板已改为每个 Analysis Block 先生成同构 display dataset，再合并最终 long/result；不再
  直接 `SET` 不同结构的 PROC FREQ/PROC LOGISTIC ODS 原始表；
- 已增加表头 Population N 双击下钻，并保留 observed denominator、level/event/model universe
  的单元格下钻；
- statsmodels 已纳入 requirements、project dependencies 与 PyInstaller collection；
- Python reference engine、Builder、drilldown 与 SAS codegen 定向测试已通过；
- 全量回归首次执行 521 tests，只发现 Gallery 预期 key 列表需要同步，已修正并等待最终复跑；
- Windows/PyInstaller 打包、真实 SAS 执行和真实临床数据验收仍为待执行的外部验收项。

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
- 每个 block 只使用一个 categorical outcome variable，不增加 nested status/detail variable；
- 每个 block 零个或多个 Time point/Subgroup context variables；
- 恰好两个 treatment levels，并显式设置 reference/comparator；
- 独立 Dataset Filter；
- 必选独立 Population Dataset 与 Population Filter；
- Header N、observed n、outcome level n (%)；
- 用户手动选择 Pearson Chi-square 或 Fisher Exact，并保留 expected-cell warning；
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
2. **Population Source（必选）**
   - 通常为 ADSL；
   - 用于 Header `N`；
   - 拥有独立 Population Filter、Treatment Variable 和 Subject ID Variable；
   - 第一版不从 Analysis Source fallback 重算 Header N；未选择 Population Source 时阻止运行。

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
ordered context variables
event value(s)
outcome level order
include/exclude missing outcome
stratification variables
interaction variable（如适用）
custom footnote a/c text
```

已确认把图片层级简化为：

```text
Outcome variable label（Participant status）
  Outcome raw level 1
  Outcome raw level 2
  Outcome raw level n
```

照片中的 `Level` 与 `Status` 已确认为同一个 source variable 的展示，不建立第二个变量角色。
如果业务需要把多个 raw levels 合并为一个显示 row，应以显式 raw-level set 配置实现，而不是
引入虚构的 nested variable。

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

### 5.7 Outcome Level n (%)

已确认计数：

- Level row numerator：当前 context/treatment 中 outcome raw value 等于该 level 的 distinct Subject ID；
- 每个 runtime raw level 都保留 zero-frequency cell，以便两组行结构一致；
- Total 不通过两个 treatment 相加；图片没有 Total column，第一版建议不生成 Total。

百分比分母固定为 observed n：

```text
level percent = level distinct subject n / 当前 Context × Treatment observed n × 100
```

Header Population N 不参与 level 百分比计算。Engine、JSON、SAS、脚注和 drill-down 必须使用
这一相同定义。

### 5.8 Event contract

Logistic model 必须使用同一个 outcome variable 上显式选择的 binary event definition：

- Builder 从 outcome raw values 中选择一个或多个 event values；
- event = selected raw value set；
- non-event = 明确进入模型且不属于 event set 的其他有效值；
- missing outcome 不进入 observed/model universe；
- 图片脚注 `Events are ...` 由 Builder 根据 event selection 生成可编辑文本，但 JSON 中以 raw values 为准。

禁止仅从显示 label、排序第一项、数值 `1` 或字符 `Y` 自动猜 event。

### 5.9 Treatment Difference / Chi-square

已确认同时输出风险差与分类检验 p-value，并使用独立行：

```text
Treatment difference (percentage points)
Categorical comparison p-value
```

定义为：

```text
risk_control   = control event n / control observed n
risk_treatment = treatment event n / treatment observed n
risk_difference_percentage_points = 100 × (risk_treatment - risk_control)
```

分类检验由用户在 Builder 手动选择 Pearson Chi-square 或 Fisher Exact。程序不自动 fallback；
选择 Chi-square 且任一 expected cell `< 5` 时给出 warning，但仍执行 Chi-square。第一版只
输出风险差 point estimate，不输出风险差 CI。

### 5.10 Unstratified odds

已确认模型式：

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

图片似乎在所有列都画了 p-value 占位符，但第一版已确定只在 Treatment Difference 列显示
treatment effect Wald p-value，两个治疗组列留空。

### 5.11 Stratified odds

已确认第一版模型式：

```text
logit(P(event)) = intercept + treatment + stratification main effects
```

其中：

- stratification variables 由用户显式选择；
- character/numeric-coded categorical strata 均作为 categorical fixed effects；
- raw value 与 reference level 必须写入 JSON；
- treatment OR 仍为 Header 2 相对 Header 1；
- 模型使用与 unstratified model 相同的 event 与 observed universe。

Interaction p-value 使用单独模型：

```text
logit(P(event)) = intercept + treatment + subgroup + treatment*subgroup
                  + remaining stratification main effects
```

interaction variable 必须由用户独立显式选择；未选择时不显示 interaction 行。对全部
treatment-by-interaction-variable parameters 做 global Wald chi-square test。

### 5.12 估计、CI 与 p-value 方法

第一版冻结为：

```text
participant-level binary observations
maximum likelihood logistic regression
IRLS fitting with library default convergence controls
model-based nonrobust covariance
Wald CI on log-odds scale, exponentiated for odds/OR
Wald treatment p-value
global Wald interaction p-value
```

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
6. Treatment risk difference 与 categorical comparison p-value rows；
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
- Percentage denominator：当前 Context × Treatment 的 observed outcome subjects；
- Risk difference：同时打开 Control 与 Treatment 的 event/non-event analysis rows；
- Chi-square/Fisher p-value：打开同一个 2×2 analysis universe，并显示用户选择的方法与
  expected cell diagnostic。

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
- outcome/context/strata/interaction variables；
- event raw values；
- count、denominator、missing、duplicate policy；
- comparison/test/model/CI/p-value method；
- sorting and formatting；
- Python reference engine ID；
- SAS target names。

### 8.2 Runtime snapshot

可保存但不得当成未来 SAS runtime 规则：

- resolved context combinations；
- resolved outcome levels；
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
calculate Header N / observed n / outcome-level counts
    ↓
calculate risk difference + user-selected Chi-square/Fisher + expected-cell diagnostic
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
   - Population Treatment Variable。
3. **Analysis Blocks**
   - Add/Remove/Up/Down；
   - Block label；
   - Outcome Variable；
   - Context Variables；
   - Event Values；
   - Outcome level ordering；
   - missing policy。
4. **Comparison**
   - fixed observed-n percentage denominator；
   - fixed Treatment − Control risk-difference direction；
   - user-selected Pearson Chi-square or Fisher Exact；
   - expected-cell warning policy（warning only, no automatic switch）。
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
Resolve contexts and outcome levels
Participant-level deduplication and conflict checks
Counts and percentages
Treatment risk difference
User-selected Chi-square or Fisher Exact + expected-cell warning
Unstratified logistic regression
Stratified logistic regression
Interaction test
Assemble long result
Assemble wide result
Diagnostics
Cleanup
```

实现候选通常会涉及 `PROC SQL`、`PROC FREQ`、`PROC LOGISTIC` 与 `ODS OUTPUT`：

- Pearson Chi-square/Fisher Exact 从同一个 treatment × binary-event 2×2 universe 产生；
- 只有 JSON 中用户选择 Fisher 时才生成 Fisher statement；选择 Chi-square 时输出 expected cells
  并根据 `< 5` 规则写 log warning，但不自动执行 Fisher；
- Unstratified/Stratified odds 与 OR 使用 `PROC LOGISTIC`，reference、event、strata 和 OR 方向
  必须显式生成；
- interaction 使用 treatment × categorical interaction terms 的 global Wald chi-square；SAS
  statement/options 在模板内显式生成并通过 fixture review。

不得先写一份看似合理但方法不一致的 SAS。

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
- 保留两治疗组 + difference、单一 outcome level rows、odds blocks 与脚注层级；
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
- context/strata 变量重复；
- interaction 未包含有效 subgroup；
- unsupported CI/test/model method；
- unsupported source kind / Merge codegen rejection；
- decimals/CI levels 越界。

### 17.2 Count / Percentage

- Header N 独立 Population Filter；
- observed n；
- Level distinct subject count；
- duplicate identical record折叠；
- conflicting participant outcome error；
- zero-frequency treatment cell；
- denominator zero；
- missing outcome/context；
- raw numeric/character levels；
- context组合；
- ordering；
- observed-n percentage denominator；
- Treatment − Control risk difference；
- user-selected Chi-square/Fisher and expected-cell warning without fallback；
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

## 19. 已冻结的实施决定

以下决定已经按用户批准的推荐方案冻结；施工时不得重新猜测或静默替换方法。

1. **Level/Status**：只使用一个 outcome variable；不建立 nested Status variable。
2. **Analysis Source uniqueness**：Subject × Context × Treatment 同 key 同 outcome 折叠；
   冲突 outcome values 报错。
3. **Header N**：来自必选独立 Population Dataset/Filter，按 treatment 计算 distinct subjects。
4. **百分比分母**：使用当前 Context × Treatment 的 observed nonmissing outcome n。
5. **Event source**：event 从同一个 outcome variable 的一个或多个 raw levels 显式选择；禁止
   自动猜测；JSON 使用至少一个 raw `event_values`。
6. **Treatment Difference**：输出 `100 × (Treatment risk - Control risk)` percentage points；
   与 categorical-test p-value 分成独立行；第一版不输出 Risk Difference CI。
7. **Categorical test**：用户手动选择无 Yates correction 的 Pearson Chi-square 或 two-sided
   Fisher Exact；不自动 fallback；Chi-square 任一 expected cell `< 5` 时 warning。
8. **Unstratified odds**：event/(non-event)；Header 1/2 显示各组 odds；Difference 显示
   Treatment/Control OR。
9. **Stratified odds**：Binomial Logistic GLM with logit link，包含 treatment 与用户显式选择的
   categorical strata fixed main effects；第一版不用 CMH/common OR 替代。
10. **Interaction**：interaction variable 独立显式选择并按 categorical 处理；输出
    treatment × variable 的 global Wald chi-square p-value。
11. **CI 与 p-value**：odds/OR 使用 exponentiated log-scale Wald CI；treatment 使用 Wald z
    p-value；80% 与 95% CI 可分别勾选，默认都显示。
12. **Reference**：Header 1 为 Control/Reference；OR 固定 Header 2/Header 1。
13. **Zero cell / separation**：受影响模型结果显示 `NE` + warning；不 continuity correction、
    Firth 或 exact Logistic；描述性结果继续输出。
14. **Missing**：missing outcome/Context 排除并汇总；missing Subject/Treatment 报错。
15. **排序**：typed raw ascending 为默认；允许用户自定义 raw-value 顺序。
16. **精度**：count integer；percent、risk difference、odds、OR、CI 默认 1 decimal；p-value
    默认 4 decimals，低于 `0.0001` 显示 `<0.0001`；Builder 可设置最终 0–4 decimals。
17. **Python 模型依赖**：使用受控 `statsmodels>=0.14.5,<0.15`，并纳入 Windows/PyInstaller
    验证。
18. **SAS 对照**：建立可手算 Python fixtures 和正式 JSON→SAS review fixture；无真实 SAS
    runtime 时标记 external SAS validation pending。
19. **Shell 与脚注**：Gallery 使用通用标题；event、test、strata、OR direction 脚注由 config
    动态生成。
20. **Analysis Blocks**：第一版允许一个 Builder 配置多个有顺序的 blocks。
21. **Multiplicity**：不自动调整 p-values；结果与 JSON 标记为 nominal。
22. **Drill-down**：Header N、observed denominator、level/event numerator、2×2 comparison、
    unstratified/stratified/interaction model universe 全部需要 raw typed mapping。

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

## 21. 每个实际项目仍需由 SAP/业务提供的统计细节

下列内容不再阻塞通用模块施工，但不能由软件自动猜测。用户在 Builder 配置真实 table 时仍需
逐项确认：

1. 每个 Analysis Block 的 outcome variable、显示标题和 Context（visit/subgroup）顺序；
2. 每个 outcome 哪些 raw levels 合并为 event，以及 raw level 的最终显示顺序；
3. Analysis Filter 与 Population Filter 使用哪个 population/analysis flag；
4. Control/Treatment 的 raw values、显示 label 和比较方向；
5. 每张表选择 Pearson Chi-square 还是 two-sided Fisher Exact；软件只提示 expected count，
   不代替 SAP 改方法；
6. 是否需要 Unstratified odds、Stratified odds，具体 strata variables 及每个 raw reference value；
7. 是否需要 interaction；若需要，明确 categorical interaction variable、reference value，以及
   SAP 是否确实要求 global Wald treatment-by-factor interaction test；
8. SAP 是否接受 reference-profile conditional odds，还是实际项目要求 marginal/standardized
   odds；后者不属于第一版；
9. 是否存在项目特定的 sparse-strata pooling、level pooling、center pooling 或 model fallback
   规则；第一版不会自动执行；
10. 是否需要 Risk Difference CI、CMH/common OR、Firth/exact Logistic、multiplicity adjustment
    或第三组以上 treatment；这些均不属于已批准的第一版；
11. 真实 SAS 版本下 `PROC FREQ`/`PROC LOGISTIC` 与 Python fixture 的数值容差及 ODS 字段是否
    符合项目环境；必须以真实 SAS 运行结果验收；
12. zero cell、separation、rank deficiency 或 non-convergence 时，项目交付物是否接受 `NE` +
    warning，或 SAP 另有预先指定的方法。

这份清单的目的，是把“通用模块已实现的方法”与“具体研究必须由统计师决定的参数”分开，
避免后续把项目选择误写成软件默认逻辑。
