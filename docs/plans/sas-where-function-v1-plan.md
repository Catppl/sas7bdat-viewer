# SAS Viewer WHERE Function V1 实施计划

**状态：** local implementation complete through the Python/SQLite/parser/AST/SAS
renderer/R-boundary stages；real SAS differential validation pending external
execution。Regex V1 behavior and table business semantics remain unchanged。

**日期：** 2026-12-17

**适用范围：** WHERE parser、Filter AST、Python/SQLite execution、SAS WHERE
renderer，以及现有会执行 `CompiledFilter` 的消费者。此计划不包含 Help UI，
也不扩大现有 Regex V1 compatibility profile。

## 1. Goal

在现有 SAS-like WHERE expression 基础上，建立可持续扩展、可验证的
`SAS_WHERE_FUNCTION_V1` framework，并以以下五个 Character Function 验证该
framework：

```text
STRIP()
COMPRESS()
SCAN()
SUBSTR()
COUNTW()
```

当前已经存在并必须保持回归通过的函数为：

```text
UPCASE()
LOWCASE()
INDEX()
FIND()
PRXMATCH()
```

本计划的成功标准不是“再增加五个函数”，而是让以后新增函数遵循：

```text
定义 FunctionSpec
→ 实现已验证的 SAS semantics
→ 注册统一 runtime
→ SAS differential validation
→ parser / AST / execution / renderer tests
```

未经过目标 SAS 环境验证的行为不能进入公开 V1；应缩小支持范围并明确报错。

## 2. Review 结论与当前真实行为

以下结论基于当前 checkout 的真实代码，而不是 README 或旧计划推断。

### 2.1 已有的可复用基础

* `clinical_data_viewer/where_parser.py` 已有 generic `FunctionOperand(name,
  arguments)`；函数左值目前可以参与 Comparison、IN、BETWEEN、LIKE 和
  CONTAINS。
* parser 已支持嵌套 value expression，例如现有测试中的
  `FIND(LOWCASE(ARMCD), "pko")`。
* `clinical_data_viewer/filter_ast.py` 已把 function 序列化为稳定的
  `{"type": "function", "name": ..., "arguments": [...]}` 结构。
* `clinical_data_viewer/sqlite_access.py` 已集中创建 read-only、result 和
  attachment-workspace 连接；这是新增函数注册应接入的最小公共边界。
* `clinical_data_viewer/codegen/sas/filter_renderer.py` 已集中渲染 SAS
  filter AST；因此新增 function 的 SAS 文本不应由各 Builder 自己拼接。

### 2.2 已确认的缺口

* `FilterEngine._expression()` 目前按函数名写死 `if` 分支；函数白名单、arity、
  参数类型、返回类型和错误信息没有独立 registry。
* 当前 FilterEngine 只实现 `UPCASE/LOWCASE/INDEX/FIND/PRXMATCH`。计划中的五个
  函数现在会落入 `Unsupported WHERE function`。
* parser 的函数参数循环在逗号后立即调用 `_operand()`；因此
  `COMPRESS(VALUE,,'kd')` 和 `SCAN(TEXT, 1, , 'q')` 当前无法表达 omitted
  positional argument。
* AST serializer 当前只认识 Literal、Variable、Function；没有 omitted
  argument 节点。
* SAS renderer 当前只允许 `INDEX/FIND/UPCASE/LOWCASE/PRXMATCH`，并把所有参数
  用普通逗号连接，无法保留 omitted argument。
* `sqlite_access` 目前只在公共连接上注册 `sas_prxmatch`，没有统一的五函数
  runtime。仓库仍有不少直接 `sqlite3.connect()`，但其中一部分只读/写结果表，
  不执行 `CompiledFilter`；实现前必须按“执行过滤”而非按文件名逐一改造。
* R renderer 也消费 serialized filter AST，并对函数有独立白名单。新增函数若没有
  明确的 R 等价语义，必须在 R generation 边界清晰拒绝，不能静默产生错误代码。

### 2.3 Review 后的范围判断

本计划可以在现有 generic AST 和公共 SQLite connection 边界上落地，不需要建立
跨 AE/PROC MEANS/Rule-Based 的 universal AST，也不需要重写 FilterEngine 的
predicate 模型。真正需要新增的基础能力是：

1. function registry + 递归类型/arity validation；
2. 独立的 omitted positional argument 表示；
3. 集中的 SAS-compatible runtime 和 connection registration；
4. SAS renderer 对同一 AST 的可逆保留；
5. 真实 SAS differential evidence。

## 3. Scope and non-scope

### 3.1 In scope

* `STRIP`、`COMPRESS`、`SCAN`、`SUBSTR`、`COUNTW` 的 V1 候选实现和验证；
* 现有五个函数迁移到 registry 后保持语义和错误行为兼容；
* parser/AST 对 omitted positional argument 的支持；
* 函数结果参与现有 predicates；
* 所有实际执行 `CompiledFilter` 的 SQLite connection 注册同一 runtime；
* SAS filter AST rendering、Copy SAS WHERE 和 persisted AST 的兼容；
* Python unit/integration tests 与独立真实 SAS differential fixture。

### 3.2 Explicitly out of scope

本次不实现或不扩大：

```text
LENGTH LENGTHN TRANWRD TRANSLATE FINDC COUNTC
CAT CATS CATT CATX LEFT RIGHT
ABS ROUND INT CEIL FLOOR MOD
YEAR MONTH DAY QTR DATEPART TIMEPART INPUT PUT INTNX INTCK PRXCHANGE
```

也不修改：

* Regex V1 parser、validator、timeout/cancellation 或 position contract；
* statistics、denominator、drill-down、Table Builder business semantics；
* persisted filter language 的既有节点和旧 JSON 的解释方式；
* Help UI 或新的 Function Help panel；
* SAS/R template 或其他 unrelated codegen 行为，除非明确需要把新增 AST
  function 拒绝得更清楚。

## 4. Existing architecture and data flow

当前主路径为：

```text
WHERE text
    ↓
where_parser.parse_where()
    ↓
generic Expression / FunctionOperand
    ↓
FilterEngine.compile()
    ↓
CompiledFilter(sql, parameters)
    ↓
SQLite connection
```

持久化/生成路径为：

```text
WHERE text
    ↓
filter_ast.serialize_filter_ast()
    ↓
language-neutral JSON AST
    ↓
SAS filter renderer / R renderer / Builder artifact
```

实现必须保持以上边界：Engine 仍接收 typed Config + DatasetHandle；artifact
或 Builder 不应自行重新解释 function 字符串。Registry 是 shared WHERE
semantic service，不是新的业务层。

## 5. Proposed design

### 5.1 Function Registry

新增一个小型、无 UI 的 registry 模块（最终文件名可在 Phase 1 确定），概念
contract 为：

```python
SasWhereFunctionSpec(
    name: str,
    min_args: int,
    max_args: int,
    argument_rules: tuple[ArgumentRule, ...],
    return_type: Literal["character", "numeric"],
    omitted_argument_policy: OmittedArgumentPolicy,
    execution_strategy: ExecutionStrategy,
    compatibility_profile: str,
)
```

Registry 统一负责：

* case-insensitive function name 白名单；
* minimum/maximum arity；
* 每个 positional argument 的类型约束；
* character/numeric return type inference；
* omitted argument 是否允许以及只能出现在哪个位置；
* modifiers 的 whitelist、duplicate/unknown 检查；
* Python/SQLite execution implementation 的绑定；
* `SAS_WHERE_FUNCTION_V1` profile；
* 用户可理解的 `WhereValidationError`。

`FilterEngine` 只负责把 AST 交给 registry、组合 SQL 和绑定参数，不再继续增加
function-specific 的长 `if/elif` 链。既有函数迁移时必须先做行为回归，再切换
到 registry；不改变 `UPCASE/LOWCASE/INDEX/FIND/PRXMATCH` 的结果、PRXMATCH
零/非零限制或现有错误边界。

### 5.2 Generic AST 与 omitted argument

继续使用现有 `FunctionOperand`，不为五个函数各建 AST node。新增明确的 operand
类型，例如：

```python
@dataclass(frozen=True, slots=True)
class OmittedArgumentOperand:
    pass

Operand = LiteralOperand | VariableOperand | FunctionOperand | OmittedArgumentOperand
```

序列化形状为：

```json
{"type": "omitted_argument"}
```

其语义只表示“该 positional slot 未提供值”，不能用 Python `None` 混同以下概念：

* omitted argument；
* `''` character literal；
* SAS character missing；
* SQLite `NULL`。

parser 应允许：

```sas
COMPRESS(VALUE,,'kd')
SCAN(TEXT, 1, , 'q')
```

并拒绝非法的首尾/连续 omitted slot，除非对应 FunctionSpec 明确允许。AST
serialize → SAS render 必须保留 positional 空位：

```text
COMPRESS(VALUE,,'kd')
→ COMPRESS(VALUE,,'kd')
```

不允许静默改写成 `COMPRESS(VALUE,'','kd')`。旧 AST（没有 omitted node）必须
继续按原含义读取。

### 5.3 类型与 predicate 组合

Registry 递归验证 nested return type：

```text
UPCASE(STRIP(AETERM)) = 'PAIN'
UPCASE(SCAN(AETERM, 1, ' ')) = 'PAIN'
SUBSTR(UPCASE(PARAMCD), 1, 2) = 'AV'
COUNTW(STRIP(AETERM), ' ') BETWEEN 2 AND 5
```

Function result 必须能够进入现有 generic predicate：

```text
SCAN(USUBJID, 1, '-') = '101'
SCAN(USUBJID, 1, '-') IN ('101', '102')
COUNTW(AETERM, ' ') BETWEEN 2 AND 5
STRIP(AETERM) LIKE 'PAIN%'
STRIP(AETERM) CONTAINS 'PAIN'
```

`IN` 的右侧仍为 literal list；不因本次函数扩展引入新的 predicate 语言。函数
返回 numeric 时，不能接受 character comparison；返回 character 时，不能接受
numeric literal。无明确 SAS WHERE truthiness contract 的 numeric function，
不自动允许裸函数作为 predicate；`COUNTW` 优先要求显式比较。

### 5.4 V1 function contract（候选，SAS 验证后冻结）

下表是 implementation candidate，不是未经 SAS 验证就对用户承诺的全部语法。
每个开放 signature/modifier 必须有对应 differential row 和目标环境记录。

| Function | Candidate signatures | Return | 关键边界 |
|---|---|---|---|
| `STRIP` | `STRIP(character)` | character | 验证 leading/trailing/all blanks、empty/missing、fixed-width cache 行为 |
| `SUBSTR` | `SUBSTR(character,start)`；`SUBSTR(character,start,length)` | character | SAS 1-based；`0`、负数、越界、0/负 length 必须由 SAS 证据决定；只支持 WHERE read expression，不支持 DATA step assignment |
| `SCAN` | `SCAN(source,n)`；`SCAN(source,n,charlist)`；`SCAN(source,n,charlist,modifiers)` | character | 正/负 n、explicit charlist、omitted charlist、默认 delimiter 和公开 modifiers 必须验证；不直接使用 Python `split()` |
| `COUNTW` | `COUNTW(source)`；`COUNTW(source,charlist)`；`COUNTW(source,charlist,modifiers)` | numeric | 与 SCAN 共用 word semantics；默认 delimiter、zero-length word 和 modifiers 必须一致 |
| `COMPRESS` | `COMPRESS(source)`；`COMPRESS(source,characters)`；`COMPRESS(source,characters,modifiers)` | character | `COMPRESS(VALUE,,'kd')` 是 omitted charlist 的核心 case；只开放 differential PASS 的 modifiers |

候选 modifiers 仅包括待验证集合：

* `COMPRESS`：优先 `k/d/a/s/i` 及 `kd/ka/ki`；unknown/duplicate 明确拒绝；
* `SCAN/COUNTW`：优先调查 `m/q/r/i/k/s`；未通过 SAS validation 的不进入 V1。

这意味着 implementation 不能先写“全 modifiers 支持”再用 Python 结果补证据。

### 5.5 SAS-compatible execution

对 SQLite built-in 与 SAS 行为不能证明一致的函数，使用集中 runtime，例如：

```text
sas_strip()
sas_compress()
sas_scan()
sas_substr()
sas_countw()
```

或同等的内部实现。函数实现必须明确：

* SAS character missing 与 blank 的解释；
* fixed-width/trailing blank 的输入边界；
* Unicode/encoding 只在目标证据支持的范围内承诺；
* numeric/character return type；
* invalid arity/modifier 的 typed error。

不能因为 SQLite 已有同名函数就直接宣称 SAS-compatible。

### 5.6 Central connection registration

扩展现有公共 connection path，使 `connect_read_only()`、
`connect_result_database()`、`connect_attachment_workspace()` 以及任何实际
执行 `CompiledFilter` 的 direct connection 都调用同一注册入口，例如：

```python
register_sas_where_functions(connection)
```

需要按实际调用图审计 Dataset View、Listing、AE、PROC MEANS/Vertical、
Rule-Based、Categorical、Baseline、Shift、Export、Statistics 及相关
drill-down。审计结果应将连接分为：

1. 执行 filter SQL，必须注册；
2. 仅创建/读取 result schema，不执行 filter，保持现状；
3. 目前绕开公共 helper 但将来可能执行 filter，需在实现前明确边界。

不为了“所有 sqlite3.connect 都统一”而修改无关 result-store、favorites 或
持久化逻辑；但任何漏掉新函数的 filter execution path 都是 correctness blocker。

### 5.7 SAS rendering and other generators

SAS renderer 必须从同一 serialized AST 保留：函数名、参数顺序、nested
function、quoted string、字符串内逗号、omitted argument、负数和 modifiers。
特别验证：

```text
COMPRESS(VALUE,,'kd')
SCAN(USUBJID,-1,'-')
UPCASE(SCAN(AETERM,1,' '))
SUBSTR(PARAMCD,1,2)
COUNTW(AETERM,' ')
```

Copy SAS WHERE 继续复用 parser → AST → production SAS renderer，不另写转换器。

R renderer 是现有 AST consumer：如果某函数没有已经验证的 R 等价实现，必须
在 R generation 边界用清晰错误拒绝，并在测试中证明没有静默丢失 filter。该边界
不授权本次重写 R generator。

## 6. Function-specific implementation contract

### 6.1 STRIP

支持 `STRIP(character-expression)` 及 nested use，例如：

```text
STRIP(AETERM) = 'PAIN'
UPCASE(STRIP(AETERM)) = 'PAIN'
```

必须由 SAS differential fixture 覆盖普通文本、leading/trailing/all blanks、
empty、missing、fixed-width cache 输入和 nested。不能只用 Python `str.strip()`
的直觉结果作为 compatibility proof。

### 6.2 SUBSTR

只实现 WHERE read expression：

```text
SUBSTR(USUBJID, 1, 3) = '101'
SUBSTR(PARAMCD, 1, 2) = 'AV'
```

明确不支持 DATA step 左值 assignment。`start=0`、负 start、超长 start、
omitted length、0/负 length、missing、blank、trailing blanks 的行为在 SAS
环境中逐项观察；未能稳定重现的 case 不进入公开 contract。不能直接把 SQLite
`substr()` 结果当作 SAS 结果。

### 6.3 SCAN / COUNTW shared word engine

建立单一 `SasWordScanner`（或同等纯函数），由 SCAN 和 COUNTW 共同消费：

* delimiter interpretation；
* positive/negative word index；
* zero-length word semantics；
* quoted text；
* default delimiter policy；
* modifier parsing。

候选表达式包括：

```text
SCAN(USUBJID, 1, '-') = '101'
SCAN(USUBJID, -1, '-') = '001'
COUNTW(AETERM, ' ') >= 3
```

不得分别用 Python `split()` 实现两套逻辑。`m/q/r/i/k/s` 只在差分验证通过后
加入 profile。`SCAN(source,n)` 的默认 delimiter 若无法在目标 SAS runtime
稳定确认，V1 首版要求显式 charlist，而不是猜测。

### 6.4 COMPRESS

先覆盖：

```text
COMPRESS(source)
COMPRESS(source, characters)
COMPRESS(source,,'kd')
```

优先验证 `k/d/a/s/i` 及 `kd/ka/ki`。`source`、charlist、missing/blank/empty、
重复字符、标点、invalid/duplicate modifier 都需要独立 rows。任何不在 frozen
whitelist 的 modifier 均显式拒绝。omitted charlist 与 explicit `''` 的行为和
AST 形状必须分开验证。

## 7. Differential validation contract

Python tests 不是 SAS equivalence 的充分证据。需要一个独立 synthetic SAS
validation program/fixture（目标 SAS version、maintenance level、session
encoding 必须写入结果），并将 SAS 输出导入一个 comparison script。

公共 fixture 至少包含：

```text
ASCII、missing、empty、blank、leading/trailing blanks
punctuation、repeated/leading/trailing/consecutive delimiters
positive/negative SCAN n、越界 position
omitted argument、explicit empty argument
modifier combinations、nested function
invalid arity、invalid modifier、duplicate modifier
```

函数专属最小 rows：

* STRIP：`"PAIN"`、`" PAIN"`、`"PAIN "`、`" PAIN "`、全空格、empty、missing；
* COMPRESS：source-only、charlist、`,'kd'`、`,'ka'`、`'abc','i'`、digits/letters/
  punctuation/mixed/missing；
* SCAN：`A-B-C` 的第 1、2、-1 word，`A--C`，`-A-B-`，以及计划公开的 modifiers；
* SUBSTR：`ABCDE` 的 start 1/2/5/越界、omitted/显式 length、0/负 length；
* COUNTW：与 SCAN 使用相同 delimiter/modifier rows，验证 word count 与选出的
  word 定义一致。

比较至少包括：return value/type、missing/blank distinction、error class/message
类别、function signature 和 SAS session metadata。若本机没有 SAS，不得声称
differential PASS；状态必须写为 `pending external SAS execution`。

## 8. Error and edge-case contract

错误必须尽量在 parser/registry validation 阶段给出可操作信息，例如：

```text
COMPRESS() requires 1 to 3 arguments.
SCAN() requires a character source and numeric word index.
Unsupported COMPRESS modifier: x
Duplicate SCAN modifier: q
SUBSTR() start position must be numeric.
Unsupported WHERE function: TRANWRD
```

不要把用户错误降级为 SQLite 的 `user-defined function raised exception` 或
错误的“零行结果”。对 missing/blank/trailing blanks、omitted/empty/NULL、
invalid modifier、nested 类型不匹配和 out-of-range edge 都要有明确 expected
behavior。Regex V1 的 timeout/cancellation error boundary 保持不变。

## 9. Files and modules affected

预计会涉及（实现时按实际调用图收敛）：

* `clinical_data_viewer/where_parser.py`：omitted operand 和通用函数参数解析；
* `clinical_data_viewer/filter_ast.py`：omitted node serialization；
* 新的 WHERE function registry/runtime 模块；
* `clinical_data_viewer/filter_engine.py`：registry dispatch、类型和错误边界；
* `clinical_data_viewer/sqlite_access.py`：统一 registration 入口；
* `clinical_data_viewer/codegen/sas/filter_renderer.py`：五函数和 omitted
  argument 的 canonical SAS rendering；
* 如必要，R renderer 仅增加清晰 unsupported boundary；
* 与实际 `CompiledFilter` execution 有关的连接调用点；
* parser/AST/FilterEngine/SQLite/SAS renderer/R boundary 的 focused tests；
* 独立 SAS validation program、fixture 和 comparison helper。

本计划不预授权修改所有直接 SQLite connection，也不预授权修改 Builder 计算
逻辑；每个改动必须证明是为了 filter execution registration 或兼容性验证。

## 10. Testing strategy

### 10.1 Parser and AST

覆盖：

```text
STRIP(AETERM)
COMPRESS(USUBJID, '-')
COMPRESS(VALUE,,'kd')
SCAN(USUBJID, 1, '-')
SCAN(USUBJID, -1, '-')
SCAN(TEXT, 1, , 'q')
SUBSTR(PARAMCD, 1)
SUBSTR(PARAMCD, 1, 2)
COUNTW(AETERM, ' ')
UPCASE(SCAN(AETERM, 1, ' '))
```

断言 generic FunctionOperand、nested arguments、omitted node serialization 和
AST → SAS rendering 的 argument order；同时确认旧 AST JSON unchanged。

### 10.2 Registry / FilterEngine

独立覆盖 known/unknown function、arity、character/numeric type、return type、
omitted policy、modifier whitelist、duplicate/unknown modifier、nested type
mismatch，并执行：

```text
STRIP(AETERM) = 'PAIN'
SCAN(USUBJID, 1, '-') IN ('101','102')
COUNTW(AETERM, ' ') BETWEEN 2 AND 4
SUBSTR(PARAMCD, 1, 2) = 'AV'
UPCASE(STRIP(AETERM)) = 'PAIN'
```

期望值必须独立构造，不得用 renderer 输出或另一条 execution path 作为 oracle。

### 10.3 Runtime and connection integration

* 每个公共 connection helper 都执行同一 registration；
* 至少一个 source read-only、result、attachment-workspace connection 证明五函数
  可执行；
* 每个主要 consumer path 做“能执行该 AST” smoke coverage，而不是重复所有
  function semantics；
* direct connection audit 测试不能被无关 result-store 连接噪声掩盖；
* 同一 AST 在 Dataset View、Listing、AE、PROC MEANS、Rule-Based、Categorical、
  Baseline、Shift、Export、Statistics 等实际 filter path 不得出现“一个路径
  未注册函数”的回归。

### 10.4 SAS renderer and Copy SAS WHERE

验证函数名、嵌套、quotes、参数中的逗号、negative number、modifiers 和 omitted
slot；特别断言：

```text
COMPRESS(VALUE,,'kd') → COMPRESS(VALUE,,'kd')
```

Copy SAS WHERE 仍只经过现有 AST/renderer；不增加第二个转换器，不修改 Regex
Copy 结果。

### 10.5 Existing regression

至少保持既有 `UPCASE/LOWCASE/INDEX/FIND/PRXMATCH`、普通 WHERE、Regex、AST JSON、
Builder filter、SAS codegen、Copy SAS WHERE 和所有 Viewer tests 回归通过。新增
函数不能改变旧函数的 error message contract，除非测试明确记录兼容性理由。

## 11. Validation and tooling

每个 phase 先运行 focused parser/registry/engine/renderer tests，再进入下一 phase。
最终验证包括：

```text
独立 SAS differential program（若环境可用）
focused WHERE/function/SQLite/SAS renderer tests
affected Builder and Copy SAS WHERE tests
full Viewer unittest suite
ruff check
ruff format --check（changed Python files）
python -m compileall -q clinical_data_viewer tests run.py
git diff --check
```

没有真实 SAS runtime 时必须报告：

```text
Python/Viewer tests: passed
Real SAS differential execution: pending external validation
```

不能把 generated SAS text test 或 Python implementation test 宣称为 SAS
statistical/semantic equivalence。

## 12. Performance and observability

* 无 function filter 时，现有 SQL 和 connection overhead 不应发生可见回退；
* function runtime 不加载整个 dataset 到 Python；按 SQLite row evaluation 执行；
* SCAN/COUNTW/COMPRESS 的复杂 input 不应绕过现有 query cancellation/deadline
  边界；若单次函数需要额外保护，必须有 typed timeout/error；
* registry/unsupported errors 应包含 function、arity/modifier 和必要的 source
  position，便于用户诊断；
* differential fixture 记录 SAS version、maintenance、encoding 和 case id，便于
  重现兼容性差异。

## 13. Risks and mitigations

| 风险 | 证据/影响 | 缓解 |
|---|---|---|
| omitted argument 被当成 empty/NULL | 当前 parser 不接受逗号后的空 slot | 独立 AST node、按 FunctionSpec 限制位置、parse/serialize/render 回归 |
| SQLite built-in 与 SAS edge semantics 漂移 | STRIP/SUBSTR/SCAN/COMPRESS 的 blanks/position/modifier 行为敏感 | 集中 SAS runtime + 真实 SAS differential；无证据不公开 |
| SCAN 与 COUNTW 漂移 | 两函数共享 delimiter/word semantics | 单一 `SasWordScanner` 和共享 fixture |
| 只修改 Dataset View connection | 当前公共 helper 只注册 PRXMATCH，且存在 direct connections | 以 `CompiledFilter` execution call graph 为边界做 connection audit |
| function AST 进入 R generator 后被静默误译 | R renderer 有独立函数映射 | 明确 R mapping 或 typed unsupported error，禁止丢 filter |
| modifier 过度承诺 | SAS modifier 组合和环境有关 | whitelist + duplicate/unknown rejection + profile evidence |
| fixed-width/encoding 差异 | Viewer cache 是 SQLite TEXT，SAS 是 fixed-width character | fixture 同时记录 raw bytes/length/encoding；限制 profile 声明 |
| 破坏旧 filter JSON | 旧 artifacts 使用 generic function AST | 只新增 omitted node，保留旧 node shape；legacy fixtures 回归 |

## 14. Implementation order

### Phase 1 — Freeze architecture and preserve baseline

先完成 registry、omitted operand、generic validation、central runtime registration
设计，并让 `UPCASE/LOWCASE/INDEX/FIND/PRXMATCH` 在新 dispatch 下全部回归通过。
同时完成 `CompiledFilter` connection inventory。没有通过 baseline，不开始新函数。

### Phase 2 — STRIP

实现、unit tests、SAS differential rows、SAS rendering；冻结能公开的 blanks/missing
边界。

### Phase 3 — SUBSTR

实现 SAS 1-based read semantics，完成 start/length edge validation；没有 SAS 证据
的 0/负值行为保持 rejected/pending。

### Phase 4 — SCAN / COUNTW

先完成共享 `SasWordScanner`，再同时加入 SCAN 与 COUNTW，避免两套 word definition。
modifier/default delimiter 仅在 differential PASS 后写入 profile。

### Phase 5 — COMPRESS

实现 source、charlist、omitted charlist + validated modifiers；先以
`COMPRESS(VALUE,,'kd')` 为核心 round-trip case。

### Phase 6 — Differential/profile freeze

整合独立 SAS fixture、comparison output、target SAS metadata 和已公开 signatures/
modifiers；未通过的行为从 V1 whitelist 删除或标记为 pending。

### Phase 7 — Full regression and documentation

运行全套 Viewer tests、Ruff、format、compileall、diff-check，更新 compatibility
profile/decision 文档；不进入 Help UI 或其他 functions。

### Final staged implementation schedule (authoritative)

以下阶段顺序是本计划的最终执行 contract。上面的 Phase 2/3 拆分保留为实现
细节说明；实施时按下面的合并粒度执行，不能把单个函数的局部完成误报为阶段
完成。

#### Phase 1 — Function Framework

先完成通用基础架构：

* 建立统一 Function Registry；
* 保留现有 `FunctionOperand` 通用 AST；
* 增加 omitted positional argument 支持；
* 支持 function return type、argument type 和 arity validation；
* 建立中央 SAS WHERE function runtime 注册入口；
* 将现有 `UPCASE` / `LOWCASE` / `INDEX` / `FIND` / `PRXMATCH` 接入新框架；
* 保证现有函数 regression PASS。

完成标准：现有函数行为不变、Function Registry 可扩展，并且
`COMPRESS(x,,'kd')` 这类语法可以被 AST 表达和 round-trip。

#### Phase 2 — STRIP + SUBSTR

先实现语义相对简单的两个函数：

```text
STRIP()
SUBSTR()
```

重点验证：

* STRIP 的 leading blanks、trailing blanks、all blanks、missing；
* SUBSTR 的 SAS 1-based position、start、length、out-of-range、missing、blank；
* `UPCASE(STRIP(AETERM))` 和 `SUBSTR(UPCASE(PARAMCD),1,2)` 等 nested function。

只有 parser、AST、execution、SAS rendering 和 tests 均闭环，Phase 2 才算完成。

#### Phase 3 — SCAN + COUNTW

先实现共享 word scanner，再实现：

```text
SCAN()
COUNTW()
```

两者必须共用同一套 word parsing semantics。重点验证 explicit delimiter、正/负
`n`、repeated delimiter、leading/trailing delimiter、已验证 modifiers、missing、
blank 和 nested usage，例如：

```text
SCAN(USUBJID,-1,'-') = '001'
COUNTW(USUBJID,'-') = 3
```

不得让 SCAN 和 COUNTW 各自维护一套 word definition。

#### Phase 4 — COMPRESS

实现：

```text
COMPRESS(source)
COMPRESS(source, characters)
COMPRESS(source, characters, modifiers)
```

重点支持并 round-trip 验证：

```text
COMPRESS(VALUE,,'kd')
```

优先验证 `k`、`d`、`a`、`s`、`i`；只有通过 SAS validation 的 modifier 才能进入
V1，其他 modifier 必须明确拒绝。

#### Phase 5 — SAS Differential Validation

建立真实 SAS 对照 fixture，针对五个函数覆盖：

```text
normal value
missing
blank
leading/trailing blanks
omitted argument
explicit empty argument
nested function
edge cases
modifier combinations
invalid argument
```

目标是对同一 synthetic input 得到：

```text
Viewer result == SAS result
```

只对实际通过验证的 behavior 宣称兼容；没有真实 SAS 执行证据时保持
`pending external SAS validation`，不能用 Python tests 代替。

#### Phase 6 — Full-chain integration

确认带 function 的 WHERE 可以在所有实际 Filter consumer 中执行，至少覆盖：

```text
Dataset View
Listing
AE
PROC MEANS
Rule-Based
Categorical
Baseline
Shift
Export
Statistics
```

重点验证所有执行 `CompiledFilter` 的 SQLite connection 都经由统一入口注册
SAS WHERE functions；不修改这些模块本身的统计或业务逻辑。

#### Phase 7 — Regression and release

最终运行：

```text
function focused tests
parser / AST tests
SAS renderer tests
Regex regression
WHERE regression
UI smoke
full Viewer test suite
Ruff
format
compileall
git diff --check
```

最终 V1 只公开：

```text
STRIP
COMPRESS
SCAN
SUBSTR
COUNTW
```

其他函数继续保持 unsupported。最终目标仍然是：

```text
定义 FunctionSpec
→ 实现 semantics
→ 注册 runtime
→ SAS validation
→ tests
```

以后新增 SAS WHERE function 不需要再次修改整个 WHERE architecture。

## 15. Acceptance criteria

* [ ] 有单一 `SAS_WHERE_FUNCTION_V1` registry/profile；不再继续堆叠
      FilterEngine function-specific `if/elif`。
* [ ] 保留 generic `FunctionOperand`；旧 function AST shape 不变。
* [ ] parser/AST 能表达 omitted positional argument，并与 empty string、missing、
      SQLite NULL 分离。
* [ ] `COMPRESS(VALUE,,'kd')` 能 parse、serialize、execute 和 render，且不变成
      explicit empty charlist。
* [ ] STRIP、SUBSTR、SCAN、COUNTW、COMPRESS 的每个公开 signature 都有独立 SAS
      differential evidence；未经验证的 modifier/signature 被拒绝或保留 pending。
* [ ] SCAN 和 COUNTW 共用 word parser；positive/negative n、delimiter、quoted
      text 和 zero-length behavior 不会两套漂移。
* [ ] nested functions 和现有 Comparison/IN/BETWEEN/LIKE/CONTAINS 组合有 type
      validation 和独立 expected-value tests。
* [ ] 所有执行 `CompiledFilter` 的 SQLite contexts 注册相同 runtime；无漏注册的
      Dataset View/Builder/analysis/export path。
* [ ] SAS renderer 与 Copy SAS WHERE 保留 argument order、quotes、nested、negative
      numeric、modifiers 和 omitted slots；R renderer 不会静默丢失新增 function。
* [ ] 现有 UPCASE/LOWCASE/INDEX/FIND/PRXMATCH、普通 WHERE、Regex、AST JSON、Builder
      和 codegen regression PASS。
* [ ] 不修改 Regex V1 execution semantics，不新增 Help UI。
* [ ] Python focused/full tests、Ruff、format、compileall、`git diff --check` 通过；
      real SAS execution 的状态单独报告，不以结构测试替代。

## 16. Open questions and blockers

当前没有阻止 Phase 1 设计工作的架构 blocker；但以下项目在实现或 profile freeze
前必须用真实证据关闭：

1. 目标 SAS 版本/maintenance/session encoding，以及 fixed-width/trailing blank
   的比较边界；
2. `SUBSTR` 的 0/负 start、0/负 length 在目标 SAS 中的确切结果和错误级别；
3. SCAN/COUNTW 默认 delimiter 与 `m/q/r/i/k/s` 的最终 whitelist；
4. COMPRESS `k/d/a/s/i` 及组合 modifier 的目标环境结果；
5. 所有 direct SQLite connection 中哪些实际执行 `CompiledFilter`；
6. 新增 function 是否需要 R 等价实现，还是所有 R consumer 都按 unsupported
   boundary 拒绝；
7. 本地无 SAS 时，differential acceptance 只能保持 pending，不能在计划阶段标记
   PASS。

以上是 compatibility evidence blocker，不是对现有 Regex/WHERE 的紧急 correctness
回归。若发现某个行为无法稳定验证，默认动作是从 V1 公开 contract 中移除，而不是
猜测实现。

## 17. Review record and implementation boundary

`2026-12-17 undefined model high`：已完成当前 parser、AST、FilterEngine、SQLite
access、SAS/R renderer、现有 WHERE tests 的只读核对，并将 pasted proposal 整理为
本计划。当前仅创建/更新文档；未修改 production code、tests、Regex V1、SAS/R
generator 或 Builder 行为。计划在真实 SAS differential 环境和 connection inventory
结论明确后进入 implementation review。

`2026-12-17 undefined model high`：根据后续确认加入最终分阶段实施顺序。Phase 2
明确合并为 `STRIP + SUBSTR`，Phase 3 合并为 `SCAN + COUNTW`，并把 SAS differential
validation、全链路 Filter consumer integration、最终 regression/release 单独列为
Phase 5–7。该 staged schedule 是实施时的权威顺序；本次仍未开始 production
implementation 或新增 tests。

**Plan confidence:** 直接核对项为当前函数白名单、generic AST、函数 predicate
组合、omitted argument 缺口、SAS renderer 白名单和公共 SQLite registration 现状；
SAS edge semantics、最终 modifier whitelist、direct connection 完整执行图和 R
consumer 策略仍是显式 open questions，不以假设代替证据。

## 18. Implementation record

`2026-12-17 undefined model high`：已按最终 staged schedule 完成本地
Phase 1–4 的 implementation increment：新增统一 `SAS_WHERE_FUNCTION_V1`
registry/runtime，保留 generic `FunctionOperand`，增加独立
`OmittedArgumentOperand` 及 AST serialization，迁移现有
`UPCASE/LOWCASE/INDEX/FIND/PRXMATCH` dispatch，并接入
`STRIP/SUBSTR/SCAN/COUNTW/COMPRESS` 的候选 SQLite runtime。所有公共
SQLite filter connection helper 现在从同一注册入口安装该 runtime；Builder、统计、
导出业务逻辑和 Regex V1 execution semantics 未重写。

`2026-12-17 undefined model high`：已完成 SAS renderer 的 omitted-slot 保留、R
renderer 对未映射新函数的明确 unsupported boundary，并新增独立 synthetic SAS
validation program、SAS7BDAT/XPT fixture 生成、Viewer-side production probe、CSV
differential comparator 和 comparator/probe regression tests。explicit empty
argument 与 omitted argument 的本地语义也有独立测试；SAS fixture 尚未在真实
Base SAS 中执行。

`2026-12-17 undefined model high`：本地验证结果：新增 WHERE function / comparator /
R boundary focused tests 通过；完整 Viewer unittest suite **669 passed, 2 skipped**；
Ruff check、changed-file format check、compileall 和 `git diff --check` 通过。
由于当前环境未发现 SAS executable，Phase 5 的真实 SAS differential execution、
目标版本/maintenance/encoding 下的最终 modifier/signature freeze 仍为
**pending external SAS validation**，不能以 Python 或生成文本测试替代。Phase 6 的
公共 connection registration 已完成审计边界：实际执行 `CompiledFilter` 的路径使用
共享 helper，直接 result/map/cache 连接未执行 filter，因此未扩大到无关连接。

**Current implementation boundary:** Python/SQLite/parser/AST/SAS-renderer/R-boundary
implementation is locally ready for the external SAS validation gate; the overall V1
compatibility profile is not declared frozen until that gate supplies evidence.

`2026-12-17 undefined model high`：完成审计期间新增 validation-only
`scripts/probe_sas_where_functions.py`，可从真实 SAS 结果 CSV 和生成的 SAS7BDAT/XPT
fixture 生成 production Viewer CSV；XPT synthetic probe test 已通过。最终全套
Viewer unittest suite 为 **671 passed, 2 skipped**，Ruff、format、compileall 和
`git diff --check` 仍全部通过。真实 Base SAS execution 仍未发生，因此该项继续保持
external pending，而不是标记为 PASS。

### Acceptance audit

| 项目 | 状态 | 证据/边界 |
|---|---|---|
| 单一 Registry、generic FunctionOperand、类型/arity validation | PASS | `sas_where_functions.py`、FilterEngine focused tests |
| omitted positional argument 与 empty/missing/NULL 分离 | PASS | parser/AST/explicit-empty tests |
| `COMPRESS(VALUE,,'kd')` parse/serialize/execute/render | PASS（本地） | parser、SQLite runtime、SAS renderer tests；真实 SAS 等价仍待外部证据 |
| STRIP/SUBSTR/SCAN/COUNTW/COMPRESS local candidate runtime | PASS（本地） | 58 个 focused tests 与 probe test |
| 每个公开 signature/modifier 的 SAS differential evidence | BLOCKED | 当前环境无 SAS executable，fixture 尚未在 Base SAS 执行 |
| SCAN/COUNTW 共享 word scanner | PASS（本地） | `_word_values` shared implementation 与 consistency test |
| 所有实际 `CompiledFilter` connection 使用统一注册 | PASS | `sqlite_access` central registration、consumer audit、full suite |
| SAS renderer slot/quotes/nesting 与 R unsupported boundary | PASS（本地） | renderer/R tests |
| 既有 WHERE/Regex/Builder/codegen regression | PASS | full suite **671 passed, 2 skipped** |
| Ruff、format、compileall、diff-check | PASS | final static checks |
| 目标 SAS version/maintenance/encoding profile freeze | BLOCKED | 必须使用真实 SAS 输出；不能由 Python 测试替代 |

## 19. External SAS artifact review — 2026-12-18 undefined model high

The uploaded commit `9e03ecc` was fetched from `origin/main` and inspected as
the claimed Phase 5 evidence. The environment CSV is useful metadata evidence:
it reports SAS 9.4 M8 (`9.04.01M8P02222023`) in a `latin1` session. It does not,
however, make the function compatibility profile pass.

The uploaded result CSV is not compatible with the committed comparison
contract. It contains 96 rows (12 cases × 8 source rows), but it has no
`source_row_id` column, so the required stable `(case_id, source_row_id)` key
cannot be established. Its typed result columns also retain values from the
previous case: character cases after `COUNTW` contain a stale numeric result,
and numeric cases retain a stale character result. The uploaded SAS7BDAT uses
`src_row_id` rather than the required `source_row_id`, which confirms that a
manually modified or older validator copy was run rather than the current
program in this checkout.

The uploaded XPT is only 720 bytes. Both `pyreadstat.read_xport()` and the
Viewer sequential XPT reader reject it (`Unable to allocate memory` / zero
record length), consistent with the SAS log stating that the XPT was only
partially opened and was not saved. It is therefore not a valid XPT fixture for
reader or differential acceptance.

The current validation program has been corrected before the next run: every
case now clears `result_character` and `result_numeric` with `CALL MISSING`,
and the XPORT V5 output renames only its fixture key to the eight-character-safe
`ROW_ID`. The SAS7BDAT fixture and result CSV continue to use
`SOURCE_ROW_ID`. The probe deliberately does not accept `src_row_id` or infer
row IDs from row order, because doing so would weaken the independent stable-key
contract.

Current disposition:

* SAS version/maintenance/session metadata: **observed, not sufficient for PASS**;
* SAS semantic differential comparison: **BLOCKED** by invalid result schema;
* SAS7BDAT fixture comparison: **BLOCKED** by missing stable key in the CSV;
* XPT reader validation: **BLOCKED** by the partially written XPT;
* Phase 5 profile freeze: **not complete**;
* Python/SQLite/parser/AST/SAS-renderer implementation: **unchanged and locally
  passing**.

The required next run is the current repository program
`docs/validation/sas-where-functions-v1-validation.sas`, without manual
variable renaming. Upload all four outputs together:
`sas_where_function_results.csv`, `sas_where_function_environment.csv`,
`sas_where_function_fixture.sas7bdat`, and `sas_where_function_fixture.xpt`.
The next review may then run the committed probe against both fixtures and the
independent comparator. No compatibility claim is made from the rejected
upload.

## 20. Second external SAS artifact review — 2026-12-18 undefined model high

The second upload from `origin/main` (`fb8fad2`) corrected the transport and
stable-key defects: the results CSV contains `source_row_id`, the SAS7BDAT has
the same key, and both `pyreadstat` and the Viewer XPT reader can open the
approximately 2.5 KB XPT with its XPORT-safe `ROW_ID` column. The environment
again reports SAS 9.4 M8 / LATIN1.

It still does not represent a clean run of the current validator. The CSV
retains stale typed result values, producing 56 comparison differences before
normalization. After removing only those serialization residues for diagnosis,
12 differences remain. They identify two local validation-boundary defects,
not unexplained SAS function behavior:

* the probe inserted pyreadstat-trimmed character values instead of the
  declared fixed-width SAS values, changing SCAN/COUNTW behavior around
  leading/trailing blanks;
* the runtime treated an omitted SCAN/COUNTW charlist with a modifier as if the
  platform default delimiters were still active, whereas SAS starts that form
  with no delimiters and lets modifiers add delimiter classes.

The probe now inserts fixed-width values before execution, and the production
FilterEngine wraps source-variable arguments to these functions with the
metadata-width fixed-character adapter before SQLite evaluation. The runtime
also applies the omitted-charlist rule, and the SAS fixture/result contract
includes `result_character_hex` so CSV whitespace trimming cannot hide leading
or trailing character semantics. These changes are local implementation
changes; the second upload was generated before them and has not been rerun
through the new contract.

Current disposition:

* artifact transport and reader opening: **PASS for the second upload**;
* SAS metadata: **observed**;
* differential result comparison: **BLOCKED until rerun with the current
  validator**;
* `STRIP/SUBSTR/SCAN/COUNTW/COMPRESS` compatibility freeze: **not complete**;
* no production Builder/statistics/Regex behavior was changed.

## 21. Local corrections after second-upload diagnostics — 2026-12-18 undefined model high

The second-upload comparison established that the uploaded files were readable,
but they were generated before the latest validation-boundary corrections. The
current checkout now applies SAS fixed-width character semantics at the
function boundary: character arguments to `STRIP`, `SUBSTR`, `SCAN`, `COUNTW`,
and `COMPRESS` are restored to their declared metadata width before SQLite
evaluation through the central `sas_fixed_character` UDF. The SCAN/COUNTW
omitted-charlist rule is also explicit: when modifiers are present, omitted
charlist starts with no default delimiters.

The validation probe now pads fixture inputs before execution and emits a
fixed-width `result_character_hex` field. The SAS program resets both typed
result fields before every case, so stale values cannot cross case boundaries.
Focused local tests cover the fixed-width and omitted-charlist behavior, the
probe output contract, and the SAS program reset contract.

Current disposition:

* local correction tests: **passed**;
* full Viewer regression: **pending rerun in this update**;
* clean real-SAS differential comparison: **pending** until the current SAS
  program is rerun and all four artifacts are uploaded again;
* compatibility-profile freeze: **not complete**.

## 22. Local verification after corrections — 2026-12-18 undefined model high

The corrected checkout passes the complete local Viewer suite: **675 tests
passed, 2 skipped**. Changed-file Ruff checks, format checks, compileall, and
`git diff --check` also pass. This verifies the local fixed-width execution,
omitted-charlist semantics, probe output, and validation-program contracts.

The GitHub-uploaded CSV currently still has the pre-correction schema (it does
not contain `result_character_hex`), so the real SAS differential gate remains
open. No compatibility profile or SAS semantic-equivalence claim is made until
the current validation program is rerun and the four updated artifacts are
reviewed together.

## 23. Real SAS differential validation complete — 2026-12-18 undefined model high

The next upload (`origin/main` commit `7fbdf1b`) is a clean run of the current
validator. Its environment artifact records SAS `9.04.01M8P022223`, maintenance
`9.04.01M8P02222023`, and `latin1` session encoding. The results CSV contains
the required `result_character_hex` column and 96 rows; the SAS7BDAT and XPT
fixtures are both readable by the independent local readers.

The production Viewer probe and independent comparator now report **96 SAS
rows, 96 Viewer rows, 0 differences** for both the SAS7BDAT fixture and the
XPT fixture. The only implementation correction exposed by this run was that
SAS `SCAN(...,,'q')` preserves quotation marks in the returned word; the
Viewer scanner now preserves them. The probe compares SAS CSV's trimmed
display column while retaining fixed-width leading/trailing blanks in
`result_character_hex`.

Final Phase 5 disposition:

* SAS7BDAT differential: **PASS**;
* XPT differential: **PASS**;
* SAS 9.4 M8 / LATIN1 compatibility evidence: **PASS for the validated V1
  fixture and signatures**;
* full Viewer regression: **675 passed, 2 skipped**;
* compatibility profile: **frozen for the validated fixture/profile**.

This evidence does not generalize the profile to other SAS maintenance levels
or encodings; those remain outside this run's claim boundary.
