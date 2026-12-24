# Clinical SAS Coding Style Guide V1.0

## 1. 目的与适用范围

本规范定义 SASDataViewer Table Builder 生成 SAS 程序的统一可读性、审计性和维护性标准，重点面向临床统计编程和 QC 程序的阅读习惯。

本规范是代码生成层的风格合同，不改变任何统计定义、缺失值规则、分母定义、排序规则、输出数据集合同或 SAS/R 生成语义。Generator 和 Jinja2 Template 的重构必须先遵守本规范，再通过现有 Python reference engine、SAS differential validation 和回归测试证明语义未变。

## 2. 命名规范

### 2.1 原始变量

保留原始 SDTM、ADaM 变量名称，不为了统一内部计算结构而不必要地重命名：

```text
USUBJID  TRT01A  TRT01AN  SAFFL  PARAMCD  AVAL  AVISIT  AEBODSYS  AEDECOD
```

如果通用计算逻辑确实需要标准化变量，可以增加必要的映射层，但最终 SAS 程序应仍能清楚看见原始业务变量。

### 2.2 派生变量

新建变量使用小写、简短且具有明确统计意义的名称：

| 变量 | 含义 |
| --- | --- |
| `n` | 计数 |
| `denom` | 分母 |
| `pct` | 百分比 |
| `mean` / `std` | 均值 / 标准差 |
| `median` | 中位数 |
| `q1` / `q3` | 四分位数 |
| `min` / `max` | 最小值 / 最大值 |
| `trt_ord` | 治疗组顺序 |
| `row_ord` | 行顺序 |
| `soc_ord` / `pt_ord` | SOC / PT 顺序 |
| `item` | 行标签 |
| `result` | 格式化统计结果 |

避免 `value1`、`value2`、`key1`、`key2`、`temp_var`、`internal_result_value` 和 `generated_statistic_value` 等无法表达业务含义的名称。最终输出中的 `col1`、`col2`、`col3` 等位置型字段可以保留。

### 2.3 数据集

数据集名称应反映业务用途，而不是生成顺序：

| 不推荐 | 推荐 |
| --- | --- |
| `adsl0` | `adsl_pop` |
| `adae1` | `adae_flt` |
| `temp1` | `denom` |
| `temp2` | `soc_freq` |
| `temp3` | `pt_freq` |
| `stat1` | `stats` |
| `long0` | `result_long` |
| `out2` | `final` |

同一数据集的连续处理允许使用数字后缀；不应为了避免数字而创造更难理解的名称。所有名称必须符合目标 SAS 环境的命名规则，并处理截断和冲突。

### 2.4 Macro Variable

使用简短且有实际意义的名称，例如 `&n1.`、`&n2.`、`&ntotal.`、`&var.`、`&param.`、`&dec.`、`&pop.`。不使用 `&generated_population_count_1.` 这类过度冗长名称。简单 macro variable 不需要过度描述，但含义必须能从上下文判断。

## 3. 大小写规范

* SAS 关键字和函数使用小写。
* 原始 CDISC 变量保留原始名称，通常为大写。
* 新建变量、数据集和 Macro Variable 使用小写。
* 字符常量保留实际值及大小写。

```sas
data adsl_pop;
    set adam.adsl;
    where SAFFL = 'Y';
    keep USUBJID TRT01A TRT01AN;
run;
```

## 4. 缩进与换行

### 4.1 基本缩进

每一级使用四个空格，不使用 Tab。`data`、`proc`、`run`、`quit` 顶格：

```sas
data adae_flt;
    set adam.adae;
    where TRTEMFL = 'Y';
    if missing(AEBODSYS) then delete;
    if missing(AEDECOD) then delete;
run;
```

### 4.2 IF/THEN

简单的 `if/then` 保持在同一行。只有多个执行语句或确有控制流需要时才使用 `do/end`：

```sas
if missing(AVAL) then delete;
if TRT01AN = 1 then trt_ord = 1;
else if TRT01AN = 2 then trt_ord = 2;
else trt_ord = 3;

if denom > 0 then do;
    pct = n / denom * 100;
    result = cats(put(n, best.), ' (', put(pct, 5.1), ')');
end;
else result = '0 (—)';
```

### 4.3 WHERE 条件

简单条件保持在一行：

```sas
where SAFFL = 'Y' and TRTEMFL = 'Y';
```

复杂条件按逻辑层级换行，并保留影响优先级的括号：

```sas
where SAFFL = 'Y'
    and TRTEMFL = 'Y'
    and (AESER = 'Y' or AEACN = 'DRUG WITHDRAWN');
```

不应为了格式统一而将每个条件单独放在一行，也不得删除必要括号。

### 4.4 KEEP、DROP、LENGTH

相关变量尽量放在同一行：

```sas
keep USUBJID TRT01A TRT01AN AEBODSYS AEDECOD;
drop _TYPE_ _FREQ_;
length item $200 result $40;
```

### 4.5 行宽

100–120 个字符是参考范围而不是硬性限制。如果稍微超出行宽但保持单行更容易阅读，可以保留单行。

## 5. PROC SQL 组织规范

### 5.1 基本结构

`select`、`from`、`where`、`group by` 和 `order by` 应有清晰的起始位置；分组变量可以放在同一行，统计表达式适当单独成行：

```sas
proc sql;
    create table soc_freq as
    select TRT01AN, AEBODSYS,
           count(distinct USUBJID) as n
    from adae_flt
    group by TRT01AN, AEBODSYS;
quit;
```

### 5.2 JOIN

使用简短表别名：

```sas
proc sql;
    create table result as
    select a.*, b.denom
    from soc_freq as a
    left join denom as b
        on a.TRT01AN = b.TRT01AN;
quit;
```

多条件 JOIN 按逻辑层级换行：

```sas
left join stats as b
    on a.TRT01AN = b.TRT01AN
    and a.PARAMCD = b.PARAMCD
    and a.AVISITN = b.AVISITN
```

### 5.3 CASE WHEN

简单表达式可以保持一行：

```sas
sum(case when TRT01AN = 1 then 1 else 0 end) as n1
```

复杂表达式根据实际逻辑换行：

```sas
count(distinct case
    when TRT01AN = 1 and AESER = 'Y' then USUBJID
    else ''
end) as n1
```

### 5.4 多个 SQL 查询

相关查询放在同一个 `proc sql` 中，不要每创建一个数据集就重复开启和关闭：

```sas
proc sql;
    create table denom as
    select TRT01AN, count(distinct USUBJID) as denom
    from adsl_pop
    group by TRT01AN;

    create table soc_freq as
    select TRT01AN, AEBODSYS,
           count(distinct USUBJID) as n
    from adae_flt
    group by TRT01AN, AEBODSYS;
quit;
```

只有在步骤无关或边界更清晰时，才保留多个 SQL phase。

## 6. 程序整体组织

程序按统计业务流程组织，而不是按 Generator 内部执行结构组织。推荐以下逻辑阶段：

1. **Program Header**：分析目的、输入数据、必要配置。
2. **Prepare Population**：分析集、治疗组和受试者范围。
3. **Prepare Analysis Data**：分析条件、参数、访视和必要派生变量。
4. **Calculate Denominators**：各治疗组及 Total 分母。
5. **Calculate Statistics**：Frequency、PROC MEANS 和其他统计量。
6. **Assemble and Format Results**：补零、百分比、标签、排序和格式化。
7. **Final Output**：Transpose、最终列结构和输出数据集。

这七个阶段是逻辑组织规范，不要求每个 Builder 生成七个独立 SAS step；不需要的阶段可以省略。

## 7. 注释规范

### 7.1 程序头部

保留必要的业务信息，不输出大段 JSON、内部 AST、Python class 名称、Generator 参数或调试信息。独立运行和复现结果所需的配置可以保留。

```sas
/**************************************************************************
Program:    ae_summary.sas
Purpose:    Summary of Treatment-Emergent Adverse Events
Input:      ADAM.ADSL, ADAM.ADAE
Population: Safety Analysis Set
Output:     WORK.FINAL
**************************************************************************/
```

### 7.2 业务步骤注释

每个业务阶段使用一条简洁的英文注释：

```sas
/* Prepare analysis population */
/* Prepare analysis data */
/* Calculate denominators */
/* Calculate SOC and PT frequencies */
/* Format results */
/* Create final table */
```

不要注释显而易见的语句，例如 `if missing(n) then n = 0;` 不需要配套解释性注释。

### 7.3 特殊统计逻辑

容易被误解的逻辑应增加解释：

```sas
/* Recalculate overall counts across all treatment groups
   to avoid double-counting subjects. */
```

## 8. 中间数据集使用规范

保留具有统计意义、可独立检查的中间数据集，例如：

| 数据集 | 保留原因 |
| --- | --- |
| `adsl_pop` | 可独立检查分析集 |
| `adae_flt` | 可检查分析记录 |
| `denom` | 可独立验证分母 |
| `soc_freq` | 可检查 SOC 计数 |
| `pt_freq` | 可检查 PT 计数 |
| `stats` | 可检查原始统计量 |
| `final` | 最终结果 |

只有技术转换意义的 pass-through 数据集应在语义等价时合并。例如：

```sas
data result;
    set stats(rename=(count=n));
    if missing(n) then n = 0;
    if denom > 0 then pct = n / denom * 100;
run;
```

不应为了减少数据集，把所有统计逻辑塞进一个 `proc sql`；QC 程序中间结果的可验证性也是可读性的一部分。

## 9. 统计量表达规范

优先直接使用具有统计意义的变量，不先转换成 `key1`、`key2`、`value1` 等抽象键值对再通过另一套逻辑识别：

```sas
data result_long;
    set stats;
    length item $100 result $40;
    row_ord = 1;
    item = 'n';
    result = strip(put(n, best.));
    output;
    row_ord = 2;
    item = 'Mean (SD)';
    result = catx(' ', strip(put(mean, 8.1)),
                      cats('(', put(std, 8.2), ')'));
    output;
    row_ord = 3;
    item = 'Median';
    result = strip(put(median, 8.1));
    output;
    keep TRT01AN row_ord item result;
run;
```

实际生成仍必须保留现有 missing、decimal precision 和 rounding 规则。

## 10. Macro 使用规范

### 10.1 适合使用 Macro

当多个分析变量需要重复执行相同统计过程时，可以使用参数化 Macro：

```sas
%macro summary(var=, out=);
    proc means data=adsl_pop noprint;
        class TRT01AN;
        var &var.;
        output out=&out. n=n mean=mean std=std;
    run;
%mend summary;

%summary(var=AGE, out=age_stats);
%summary(var=WEIGHT, out=weight_stats);
%summary(var=HEIGHT, out=height_stats);
```

### 10.2 不适合使用 Macro

仅执行一次、没有复用价值的简单统计步骤不应包装成 Macro。不要为了让 Python Generator 更容易生成代码，就在最终 SAS 程序中引入大量 Macro、Macro Variable 或动态数据集名称。Python 层可以高度抽象，SAS 输出层不必高度抽象。

## 11. 完整代码风格示例

以下简化版 AE SOC Summary 仅用于展示组织风格；它假设分析数据已有一致的治疗组变量，暂不包含 Total、完整 shell 和零频数补齐：

```sas
/**************************************************************************
Program:    ae_soc_summary.sas
Purpose:    Summary of TEAEs by System Organ Class
Input:      ADAM.ADSL, ADAM.ADAE
Population: Safety Analysis Set
Output:     WORK.FINAL
**************************************************************************/

/* Prepare analysis population */
data adsl_pop;
    set adam.adsl;
    where SAFFL = 'Y';
    keep USUBJID TRT01AN;
run;

/* Prepare analysis data */
data adae_flt;
    set adam.adae;
    where SAFFL = 'Y' and TRTEMFL = 'Y';
    keep USUBJID TRT01AN AEBODSYS;
run;

/* Calculate denominators and SOC frequencies */
proc sql;
    create table denom as
    select TRT01AN, count(distinct USUBJID) as denom
    from adsl_pop
    group by TRT01AN;

    create table soc_freq as
    select TRT01AN, AEBODSYS,
           count(distinct USUBJID) as n
    from adae_flt
    group by TRT01AN, AEBODSYS;

    create table result as
    select a.*, b.denom
    from soc_freq as a
    left join denom as b
        on a.TRT01AN = b.TRT01AN;
quit;

/* Calculate percentages and format results */
data result_long;
    set result;
    length item $200 result $40;
    item = AEBODSYS;
    if denom > 0 then do;
        pct = n / denom * 100;
        result = cats(put(n, best.), ' (', put(pct, 5.1), ')');
    end;
    else result = '—';
    keep item TRT01AN result;
run;

/* Create final table */
proc sort data=result_long;
    by item TRT01AN;
run;

proc transpose data=result_long out=final(drop=_NAME_) prefix=col;
    by item;
    id TRT01AN;
    var result;
run;
```

## 12. 代码生成优先级

当规范之间存在冲突时，按以下优先级处理：

1. **Statistical Correctness**：统计结果正确。
2. **Reproducibility**：程序可以独立运行并复现结果。
3. **Auditability**：关键统计步骤可以独立验证。
4. **Readability**：程序员能够快速理解业务逻辑。
5. **Maintainability**：便于人工修改和后续维护。
6. **Conciseness**：减少不必要的代码。

风格简化不得牺牲统计正确性、可复现性、审计性或当前输出合同。必要的 canonical variable、运行时 treatment discovery、Total 重算和中间验证数据集可以保留，并应在实现说明中解释保留原因。

## 13. 后续 Generator 重构边界

本规范批准后，AE Table、PROC MEANS、Rule-Based Table 及后续 Table Builder 的 SAS Generator/Template 可以按本规范逐个重构。每个 Builder 应单独验证：

* Python reference result 与生成 SAS 结果保持一致；
* 输入过滤、分母、Total、missing、排序、治疗组顺序和显示格式不变；
* 生成程序使用真实业务名称和有意义的中间数据集；
* 现有 persisted configuration、artifact assembly、drill-down 和 GUI contract 不被改变；
* 结构性风格测试与真实 SAS differential validation 分开报告。

本文件是风格标准，不授权立即修改生产 Generator 或 Template；实施必须另行按照已批准的 Builder 计划推进。
