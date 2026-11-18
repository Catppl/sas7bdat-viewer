# Shift Table SAS Code Generator 可读性整改施工计划

状态：SAS 可读性整改范围已记录，但 **Shift Table 业务逻辑尚未确认**。本文件中的“冻结业务 contract”仅指 Python、JSON、SAS 和 drill-down 对当前实现口径保持一致，不代表该口径已经获得业务批准。正式确认前，整改和测试结果不得被解释为 Shift Table 已通过业务验收。

本文档是 `docs/plans/sas-code-readability-improvement-plan.md` 中 Shift Table 建议的专项施工方案。两者冲突时，本文件仅在 Shift Table SAS 可读性整改范围内优先。

## 1. 目标

在不改变 Shift Table Builder、Python reference engine、JSON v1、结果表、long result、drilldown 和 Gallery 行为的前提下，把生成的 SAS 从“通用矩阵生成器展开代码”整理为临床程序员可以直接 review、复制和局部修改的程序。

本轮目标：

- SAS 与 Python reference engine 的 distinct-subject 口径完全一致；
- 数据来源、Population N、统计、补零矩阵、显示、转置和最终 label 分段明确；
- 删除没有业务价值的 mapping 数据集、重复 JOIN、宏变量自赋值和泛化名称；
- 保留运行时重新计算，不把 Python 本次运行的计数写死到 SAS；
- 保留由 JSON/Jinja2 解析好的变量、level、顺序、label 和显示配置；
- 最终 SAS 仍然生成 `work.shift_table_long` 和 `work.shift_table`。

当前 review fixture 约 344 行，使用约 24 个中间 WORK 数据集。整改后的维护性目标为约 180–230 行、最多约 12 个中间数据集。该数字是人工 review 目标，不作为业务正确性的硬性测试条件。

## 2. 严格施工边界

### 2.1 允许修改

第一阶段只允许修改以下 Shift Table 文件：

- `clinical_data_viewer/codegen/sas/shift_table_generator.py`
- `clinical_data_viewer/codegen/sas/templates/shift_table.sas.j2`
- `tests/fixtures/sas_codegen/shift_table/shift_table_generated.sas`
- `tests/test_shift_table_sas_codegen.py`

只有在发现现有 Shift Table Engine 测试无法覆盖已经冻结的业务 contract 时，才允许最小补充：

- `tests/test_shift_table.py`

测试 JSON `tests/fixtures/sas_codegen/shift_table/shift_table_config.json` 原则上不修改。若必须增加一个专门的边界场景，应新增 Shift Table fixture，不覆盖现有 review fixture。

### 2.2 明确禁止修改

本轮不得修改：

- 其他 Table Builder、SAS Generator、Jinja2 template 或 fixture；
- Shift Table Builder UI、MainWindow、AnalysisController、Gallery 和 shell DOCX/PNG；
- `clinical_data_viewer/shift_table/engine.py` 的计算公式；
- `shift_table_config.json` v1 字段、版本和业务语义；
- Result、long result、drilldown、Population header drilldown；
- 最终输出数据集名、公开列名、列顺序和 label 语义；
- README、打包配置和无关规划文档；
- `docs/plans/efficacy-categorical-analysis-plan.md`。

如果施工中发现必须越过上述边界，立即停止并单独列出原因，不自行扩大范围。

## 3. 冻结的业务 contract

### 3.1 分析计数

所有普通 cell、row total、column total、treatment grand total 和 Overall Total 都使用 distinct Subject：

```sas
count(distinct USUBJID)
```

JSON contract 继续保持：

```text
count            = distinct_subjects
duplicate_policy = warn_and_continue
total_policy     = independent_distinct_subject
```

当前工作区模板中的 `count(*)` 必须在施工时恢复为 distinct-subject 语义。原因是 Builder 允许用户在 duplicate warning 后继续运行；此时 `count(*)` 会与 Python Engine、JSON contract 和 drilldown 口径不一致。

如果未来业务决定使用 `count(*)`，必须另立需求，同时把 duplicate policy 改为阻止运行，并同步 Python、JSON 和测试；不属于本轮可读性整改。

### 3.2 分母

每个 Parameter × Visit × Treatment 的 denominator 是同时具有 nonmissing Baseline Grade、Post-baseline Grade 和 Subject 的 distinct subjects。

百分比公式保持：

```text
100 × subject_n / denominator_n
```

舍入继续使用 JSON 中的 `percent_digits` 和 half-up contract；零分母继续显示 `0 (-)`。

### 3.3 Total

- Row Total、Column Total 和 grand Total 必须独立统计 distinct subjects，不能由 cell 相加。
- 可选 Overall Total 必须忽略 Treatment 后独立重新统计，不能把各 Treatment count 相加。
- Overall Total 不采用复制 source records、`TRT=99` sentinel 或宏循环替代现有独立 SQL 语义。

### 3.4 零频矩阵

所有用户配置的 Grade level 必须出现在矩阵中。某个 Grade 组合没有记录时，仍生成 cell 并显示 `0 (0.0)` 或当前 digits 对应的零值。

因此完整 shell/grid 必须保留，但只建立一次；不得继续用八段高度重复的 CROSS JOIN/LEFT JOIN 分别生成 detail、row total、column total、grand total 和 Overall 对应数据集。

### 3.5 其他保持不变

- Parameter 和 Visit 继续纵向输出，并使用用户顺序；
- Treatment 继续横向展开，并使用用户顺序；
- 只输出存在分析数据的 Parameter × Visit section；
- Missing Subject、Missing Grade、未配置 Grade 和 duplicate warning 行为保持 Python contract；
- Population N 继续来自独立 Population Dataset/WHERE，按 treatment 使用 distinct subjects；
- `work.shift_table_long` 继续是权威长表；
- `work.shift_table` 继续由 long result 转置得到；
- Viewer 只生成/保存 SAS，不执行 SAS。

## 4. 目标 SAS 程序结构

生成程序固定整理为以下九个业务步骤。

### 4.1 Population N

程序最前面保留一个 `proc sql noprint`：

```sas
proc sql noprint;
    select count(distinct USUBJID) into :n1 trimmed from adam.adsl where SAFFL = 'Y' and TRT01A = 'A';
    select count(distinct USUBJID) into :n2 trimmed from adam.adsl where SAFFL = 'Y' and TRT01A = 'B';
    select count(distinct USUBJID) into :nt trimmed from adam.adsl where SAFFL = 'Y' and TRT01A in ('A', 'B');
quit;
```

删除以下无意义包装：

```sas
%let n1=&n1;
%let n2=&n2;
%let nt=&nt;
```

`SELECT INTO ... TRIMMED` 已经产生可直接用于最终 label 的宏变量。

### 4.2 Prepare analysis source

删除 `parm_ord`、`visit_ord`、`trt_ord`、`grade_ord` 四个 mapping 数据集，以及 `raw → src` 的五表 JOIN。

使用一个来源派生的短 WORK 名，例如 fixture 中使用 `adlb`：

```sas
data adlb;
    set adam.adlb;
    where SAFFL = 'Y' and ANL01FL = 'Y';
    if missing(USUBJID) then delete;

    if PARAMCD = 'AST' then parm_ord = 1;
    else if PARAMCD = 'ALT' then parm_ord = 2;
    else delete;

    if AVISIT = 'Week 4' then visit_ord = 1;
    else if AVISIT = 'Week 8' then visit_ord = 2;
    else delete;

    if TRTA = 'A' then trt_ord = 1;
    else if TRTA = 'B' then trt_ord = 2;
    else delete;
run;
```

要求：

- WORK 名由 generator 从 source member 生成合法、稳定的短名称；
- Filter 仍从已校验 AST 渲染，不直接使用未经校验的原始文本；
- numeric/character raw level 继续通过 generator 的 SAS literal renderer 输出；
- label 不在多个中间表散落，集中到 shell/final output；
- Baseline/Post Grade 的 raw value 到 order 映射在统一 count-normalization DATA step 中完成。

### 4.3 PROC SQL counts

保留人工可 review 的统计表：

```text
cell_n
row_n
col_n
denom
```

勾选 Overall Total 时，继续独立生成：

```text
cell_all
row_all
col_all
den_all
```

全部 subject count 使用 `count(distinct <subject>)`。简单 `SELECT`、`FROM`、`WHERE` 在长度允许时保持一行；较长 `GROUP BY` 可按业务 key 换行，但不拆成机器化的一词一行。

### 4.4 Normalize counts once

用一个 DATA step 将普通 treatment 和 Overall 的 count 数据集纵向整理成统一的 `shift_cnt`：

```sas
data shift_cnt;
    length cell_role $20;
    set cell_n(in=cell)
        row_n(in=row)
        col_n(in=col)
        denom(in=grand)
        cell_all(in=cell_all)
        row_all(in=row_all)
        col_all(in=col_all)
        den_all(in=grand_all);

    /* Assign trt_ord, base_ord, post_ord and cell_role once. */
run;
```

Jinja 可以展开具体 `if/else`，但不得生成运行时宏循环、动态 SQL、hash object 或难以 review 的通用解释器。

### 4.5 Build one complete shell

根据实际存在的 Parameter × Visit，加上 JSON 已确定的 Treatment order、Grade order 和 Total order，只建立一次 `shift_shell`。

推荐使用简单 nested `DO`：

```sas
data shift_shell;
    set parm_visit;
    do trt_ord = 1 to <treatment count + optional total>;
        do base_ord = 1 to <grade count + total>;
            do post_ord = 1 to <grade count + total>;
                output;
            end;
        end;
    end;
run;
```

该 shell 同时覆盖 detail、row total、column total、grand total 和 Overall Total，不再分别建立八张 presentation 数据集。

### 4.6 Merge and format once

对 `shift_shell`、`shift_cnt` 和 denominator 只做一次排序/merge，缺失 count 统一赋 0，再集中计算：

- `subject_n`；
- `denominator_n`；
- `percent_value`；
- `display_value`；
- `cell_role`；
- `column_name`；
- parameter/visit/grade display label。

显示表达式保持一条人工常写的语句，不拆成多段机器式字符串拼接。整数建议使用 `BEST.`；百分比继续使用 generator 已解析的固定 format。

### 4.7 Sort and transpose

保留：

```sas
proc sort data=work.shift_table_long;
    by parm_ord visit_ord base_ord trt_ord post_ord;
run;

proc transpose ...;
```

`PROC TRANSPOSE` 是当前动态 treatment/grade 宽表最直观的 SAS 实现，不属于过度自动化。

### 4.8 Final output and labels

最终 DATA step 继续明确写出：

- `set`；
- `length`；
- display variables；
- `keep`；
- concrete column labels with `&n1`, `&n2`, `&nt`。

Label 只在最终输出集中维护，不建立运行时 label lookup 数据集。

### 4.9 Cleanup

只删除本模板生成的中间 WORK 数据集。不得删除：

- `work.shift_table_long`；
- `work.shift_table`；
- 用户源数据集；
- Population 数据集。

整改后 cleanup 应能一眼核对，不再出现二十多个 member 的长清单。

## 5. Generator 整改

`shift_table_generator.py` 的职责继续是校验 JSON contract 并准备静态 Jinja context，不承担统计计算。

允许增加的 context：

- source-derived WORK prefix；
- parameter/visit/treatment/grade 的 concrete `if/else` specs；
- treatment/grade/Total 数量和 order；
- 最终 column name/label specs；
- character/numeric missing literal；
- 固定 percent `PUT()` format 和 round unit。

不得增加：

- 从本次 Python result 读取的 cell count；
- 已解析好的 Population N 数值；
- 运行时数据内容决定的静态 Parameter × Visit rows；
- 通用 SAS macro renderer 或跨模块业务 helper；
- 对其他 Generator 的共享重构。

模板应以业务步骤为主，Jinja 只展开配置好的 concrete SAS；不得把复杂业务判断隐藏在多层 Jinja condition/loop 中。

## 6. 实施顺序

### Phase 0：保护当前工作区

1. 记录当前 Shift Table 三个未提交文件的 diff。
2. 确认只在本计划允许文件中继续施工。
3. 不暂存、不覆盖无关未跟踪文档。

### Phase 1：先恢复计算 contract

1. 将普通和 Overall 分析 count 恢复为 distinct Subject。
2. 保持 Population N distinct Subject。
3. 删除冗余 `%let n=&n`。
4. 更新 codegen assertions，明确禁止 subject/denominator 使用 `count(*)`。

### Phase 2：简化 source 和 ordering

1. generator 生成合法 source-derived WORK prefix。
2. 删除四个 mapping 数据集。
3. 将 source Filter、Analysis Flag、selected levels、missing Subject 和 order assignment 合并到一个 DATA step。
4. label 延迟到统一 shell/final step。

### Phase 3：简化矩阵 assembly

1. 保留八个明确的 count queries（四个 treatment + 四个 optional Overall）。
2. 新建统一 `shift_cnt`。
3. 新建一次性 `shift_shell`。
4. 用一次 merge 完成补零、denominator 和 cell role。
5. 删除八个重复 presentation SQL 数据集。

### Phase 4：整理显示和最终输出

1. 集中 percentage/display formatting。
2. 保留 sort/transpose。
3. 集中最终 label。
4. 缩短 cleanup。
5. 生成新的 review fixture。

### Phase 5：验证后交付人工 review

1. 运行 focused Shift Table codegen tests。
2. 运行 Shift Table Engine/Result/Drilldown tests。
3. 运行全量 unittest、Ruff、compileall 和 `git diff --check`。
4. 将由 fixture JSON 实际生成的完整 SAS 文件提供给用户 review。
5. 用户确认程序风格后再 commit；未明确要求时不 push。

## 7. 测试与验收矩阵

### 7.1 Codegen structure

必须断言：

- 使用 `shift_table.sas.j2`；
- Filter 继续从 AST 渲染；
- 不生成 `parm_ord`、`visit_ord`、`trt_ord`、`grade_ord` mapping 数据集；
- 不生成泛化的 `data raw;` / `create table src as`；
- 不生成 `%let n1=&n1;`、`%let nt=&nt;`；
- subject/denominator count 使用 `count(distinct <subject>)`；
- 不生成 `detail`、`row_total`、`column_total`、`grand_total` 及四个 Overall presentation 数据集；
- 只建立一次完整 shell；
- 仍生成 long output、transpose 和 final output；
- cleanup 不删除两个最终输出。

### 7.2 Calculation parity

至少覆盖：

1. 两个 Parameter × 两个 Visit × 两个 Treatment；
2. 某个 Grade combination 为零但仍出现在结果中；
3. duplicate subject 经确认后继续，cell 可分别计 1，但 row/denominator 仍按 distinct subject 计 1；
4. missing Subject 不进入 numerator/denominator；
5. missing Baseline/Post Grade 被排除；
6. Overall Total 独立去重，不等于 treatment count 简单相加；
7. Population Treatment Variable 与 Analysis Treatment Variable 名称不同；
8. numeric Grade；
9. character Grade；
10. `include_overall_total=False` 时不生成 Overall counts/columns/macros；
11. 0–4 位 percentage format；
12. parameter、visit、treatment、grade 自定义顺序和 label。

### 7.3 Public output contract

整改前后必须保持：

- `work.shift_table_long` 和 `work.shift_table` 名称；
- final column names：`T1_G1`、`T1_TOTAL`、`TOTAL_G1`、`TOTAL_ALL` 等动态结构；
- header Population N label；
- parameter/visit/baseline grade 行顺序；
- `display_value`、`subject_n`、`denominator_n` 和 `percent_value` 语义；
- JSON v1 内容；
- Builder、Result 和 drilldown 行为。

### 7.4 人工 SAS 验收

自动测试只能验证生成文本和 Python reference contract，不能替代真实 SAS 运行。最终至少在一个 SAS 环境执行 review fixture，并核对：

- log 无 ERROR/WARNING（预期提示除外）；
- long/wide 数据集成功生成；
- 每个 cell 与 Python reference result 一致；
- zero cell、duplicate subject、Overall Total 和 Population N 正确；
- label 中 `N1/N2/NT` 无多余空格；
- 关闭 Overall Total 后程序仍能独立运行。

## 8. 停止条件

出现以下任一情况必须停止施工并请求确认：

- 必须修改 Python Engine 才能让 SAS 结果一致；
- 必须改变 JSON v1 或公开输出列；
- 发现当前 Python 的 distinct-subject contract 不符合业务预期；
- 用户希望改回 `count(*)` 但仍保留 duplicate warning-and-continue；
- 一次性 shell 无法保持当前零频矩阵或 Parameter × Visit section 规则；
- 需要修改其他 Table Builder 或共享 Generator；
- 真实 SAS 结果与 Python reference result 不一致。

## 9. 预期交付物

- 简化后的 `shift_table_generator.py`；
- 简化后的 `shift_table.sas.j2`；
- 由固定 JSON 实际生成的 `shift_table_generated.sas`；
- 更新后的 Shift Table codegen regression tests；
- focused/full test、Ruff、compileall、diff check 结果；
- 一份供用户人工 review 的完整 SAS 程序；
- 一个仅包含 Shift Table SAS 可读性整改的独立 commit。

## 10. 本轮实施状态（待 SAS 人工验收）

截至 2026-11-17，Phase 1–5 的代码与自动化验证已经完成：

- 生成模板由 380 余行降至 218 行；固定 review SAS 由 340 余行降至 245 行；
- 已移除四个映射数据集、泛化 `raw/src` 两层来源数据集、冗余 `%let` 和八个重复 presentation 数据集；
- 已保留八组独立 distinct-subject counts、零频 shell、Overall Total、Population N、long/wide 输出和最终 label；
- 新增 `include_overall_total=False` 与 `WORK` source name collision 回归测试；
- Shift Table focused tests：12 项通过；
- 项目全量 unittest：487 项通过，2 项因环境条件 skipped；
- 全量 Ruff、compileall 与 `git diff --check`：通过。

当前尚未完成的唯一验收项是真实 SAS 环境执行。用户 review 本次生成的
`tests/fixtures/sas_codegen/shift_table/shift_table_generated.sas` 后，再决定是否进入
SAS 实机验证与独立 commit。
