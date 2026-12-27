# SASDataViewer 用户指南

本指南介绍数据浏览、筛选、比较、合并和导出。示例均为合成数据，请把变量名换成当前数据集中的名称。

先记住：WHERE 输入在 Apply 成功前只是草稿；表格和导出使用已应用的筛选；Dataset Compare 与 Merge 读取完整输入数据。原始 SAS7BDAT/XPT 文件不会被修改。

## 目录

1. [主界面与数据集管理](#chapter-1)
2. [Workspace 与文件浏览](#chapter-2)
3. [表格浏览、变量与值显示](#chapter-3)
4. [WHERE 基础：当前实现了哪些语句](#chapter-4)
5. [WHERE 字符函数](#chapter-5)
6. [WHERE 中的 Regex](#chapter-6)
7. [列筛选与交互式条件](#chapter-7)
8. [组合筛选、历史与结果状态](#chapter-8)
9. [Copy：将 WHERE 带回 SAS](#chapter-9)
10. [比较选中的行](#chapter-10)
11. [Dataset Compare](#chapter-11)
12. [Merge Datasets](#chapter-12)
13. [复制、导出与 Metadata](#chapter-13)
14. [设置、临时文件与只读使用](#chapter-14)
15. [常见问题与排错](#chapter-15)
16. [完整操作练习](#chapter-16)

附录：[快捷键](#appendix-a) · [WHERE 速查](#appendix-b) · [Regex 对照](#appendix-c) · [数据范围](#appendix-d) · [术语](#appendix-e) · [核验范围](#appendix-f)

<a id="chapter-1"></a>
## 1. 主界面与数据集管理

窗口包含菜单和工具栏、可切换的 Dataset Tabs、Folder Panel、Variables Panel、数据表、底部 WHERE 编辑区及状态栏。`File` 管理文件与导出；`Edit` 管理条件、历史和复制；`View` 控制侧边面板与日期时间显示；`Tools` 提供 Dataset Compare 和 Merge；`Help > User Guide…` 打开本指南，左侧目录可直接跳到章节。当前 Tab 决定表格、WHERE、导出等操作的目标。

### 打开与关闭

1. 选 `File > Open Dataset(s)…`，或按 `Ctrl+O`；可一次选择多个 `.sas7bdat`/`.xpt` 文件。工具栏 Open 按钮也有文件与 Workspace 入口。
2. 等待数据加载。状态中的 `Rows cached` 表示缓存进度；某些需要完整数据集的操作会在缓存完成前不可用。不要把当前已显示的第一页当成完整数据。
3. 在上方 Tab 切换数据集。用 `File > Close Dataset`、`Ctrl+W` 或 Tab 的关闭按钮关闭当前数据集；退出用 `File > Exit`。

Windows 文件路径启动和文件关联取决于安装/解压方式与系统配置；如果双击文件没有打开应用，使用 `Open Dataset(s)…` 选择文件即可。应用不会把筛选结果写回原文件。

### Reload 与临时结果

原始文件在外部被替换后，用 `File > Reload` 重新读取。Reload 会重建该 Tab 的会话缓存，尝试保留可见列和原先已应用的 WHERE；如果新文件缺少变量或条件不再合法，会提示无法重新应用。未 Apply 的编辑器文字可能仍保留，但应重新检查当前行数和条件状态。Compare/Merge 正在使用输入 Tab 时，关闭或 Reload 可能暂时被阻止。

Compare/Merge 生成的结果也是独立的临时 Dataset Tab。可在结果中再次浏览、筛选或导出；关闭其 Tab 会释放对应会话资源。结果 Tab 不等于原始文件，Reload 入口的适用范围也不同。

<a id="chapter-2"></a>
## 2. Workspace 与文件浏览

Workspace 用于浏览一个文件夹中的数据文件。选 `File > Open Folder as Workspace…` 或按 `Ctrl+Shift+O`，Folder Panel 会显示该目录的 SAS7BDAT/XPT 文件。扫描当前目录，**不递归扫描子目录**；目录树中的其他文件不会自动成为候选数据集。

在 Folder Panel 搜索文件名，选中一个或多个文件后点 `Open Selected`。这会打开或定位对应 Dataset Tab；Workspace 搜索只改变文件列表，不会筛选已打开数据集的记录。目录内容变化时使用 Folder Panel 的 Refresh；切换到其他 Workspace 后，已打开的 Dataset Tabs 仍可单独使用。`Close Workspace` 关闭文件列表，不等于关闭每个数据集 Tab。

常用文件夹可加入 `Favorite Workspaces`，以后从 File 菜单或工具栏 Open 下拉菜单重开。Folder Panel 的更多菜单可重命名或移除收藏，也可执行 `Export Workspace Metadata…`。文件列表右键菜单提供打开和复制路径等操作。网络目录不可访问或文件被移走时，先确认路径权限，再 Refresh；收藏保存的是路径，不保存文件副本。

如果从其他程序用 `--workspace` 参数打开，Viewer 会尝试显示对应目录；这只是一个可选入口，使用指南中的所有文件浏览操作也可从 `Open Folder as Workspace…` 完成。

<a id="chapter-3"></a>
## 3. 表格浏览、变量与值显示

### 分页、变量和排序

数据表按页读取会话缓存。状态栏的总行数、当前筛选行数与当前页位置是不同概念。Variables Panel 可按名称搜索、勾选要显示的列，用 `Select All`/`Clear All` 批量调整；隐藏列不会从数据集中删除，也不会使该列的值不再参与 WHERE。变量信息包括 Name、Label、Type、Length 和 Format。工具栏 `Search Variable` 用来定位变量，不是搜索记录内容。

点击表头可按该列排序，再次点击可切换方向；排序只改变显示/导出顺序，不增减筛选行。表头右侧的小箭头用于列筛选，注意与排序点击区域区分。长数据集可用 `Ctrl+G` 跳到**当前结果**中的行号；行号不一定等于源文件观察号。

`Ctrl+F` 打开表格查找；可用 Next/Previous 和 `F3`/`Shift+F3` 在当前结果中定位命中值。查找不会减少记录数。选择单元格或行后可从表格菜单复制，`Copy with Headers` 会附上列名。手工高亮用于人工核对，不改变数据或 WHERE。

### 原始值、显示值与编码

`View > Apply SAS Date/Time Formats` 使用变量的 SAS Format 显示日期/时间，但底层数值仍用于 WHERE 和排序。例：一个数值变量可以显示为日期；若用 WHERE 筛选，仍应使用与 metadata 匹配的 SAS 日期 literal（见第 4 章），不要把显示文本当作普通字符变量。

字符列可从表头菜单选择 `Display Encoding`（Automatic、UTF-8、Shift-JIS、Latin-1）。它用于核对读取/显示的字符，部分 Viewer 操作会使用显示编码后的有效值；不能推断所有来源和输出都自动按同一种字符形式处理。出现乱码时先记录原始读取结果、所选编码和实际筛选/导出结果，再判断是否需要切换。显示格式、编码选择与原文件字节是不同层次，切换不会改写原始文件。

<a id="chapter-4"></a>
## 4. WHERE 基础：当前实现了哪些语句

WHERE 编辑器接受**一条条件表达式**，也接受一层 `WHERE ...` 或 `WHERE ...;` 包装。不接受多条 SAS 语句。输入后点 `Apply` 或按 `Ctrl+Enter`；成功后表格才变为新结果。`Clear`/`Edit > Clear Filter` 清除已应用条件。无效输入会显示错误，保留编辑器文字供修改；不要仅凭编辑器内容判断当前表格已按新条件过滤。

以下示例假定 `USUBJID`、`SAFFL`、`PARAMCD`、`AETERM` 是字符变量，`AVAL`、`AVALC_NUM` 是数值变量。变量名和类型必须与打开的数据集一致。

### 比较、列表和范围

| 写法 | 示例 | 作用及限制 |
| --- | --- | --- |
| `=`, `!=`, `^=`, `~=`, `<>` | `SAFFL = 'Y'`、`PARAMCD ^= 'ALT'` | 不等号的四种写法含义相同；字符常量要加引号。 |
| `>`, `>=`, `<`, `<=` | `AVAL >= 40` | 数值不加引号；字符/数值类型不能随意混用。 |
| `EQ`, `NE`, `GT`, `GE`, `LT`, `LE` | `AVAL GE 40` | 对应上述比较的助记词写法。 |
| `IN`, `NOT IN` | `PARAMCD IN ('ALT', 'AST')`；`PARAMCD NOT IN ('ALT', 'AST')` | 列表元素为 literal，不是子查询；前者命中 ALT/AST，后者排除 ALT/AST。 |
| `BETWEEN`, `NOT BETWEEN` | `AVAL BETWEEN 10 AND 20`；`AVAL NOT BETWEEN 10 AND 20` | 两端都包含；前者命中 10、20，后者排除 10 到 20 的值。 |
| 同类型列比较 | `AVAL >= AVALC_NUM` | 右侧可为变量；两列类型必须兼容。 |

字符前缀比较在比较运算符后加 `:`，如 `PARAMCD =: 'AL'`。它比较开头，`ALT`/`ALP` 命中，`BAL` 不命中；只适用于字符表达式，空字符串不能作前缀。`EQ:` 等助记词也可使用。不要把 `=:` 理解成 Regex 的 `^`，两者入口与表达能力不同。

### 包含与通配

`AETERM CONTAINS 'pain'` 与 `AETERM ? 'pain'` 都用于字符包含查找；`AETERM NOT CONTAINS 'pain'`、`AETERM NOT ? 'pain'` 是否定形式。大小写敏感示例中，`Chest pain` 命中，`Chest Pain` 不命中。若需要忽略大小写，可写 `UPCASE(AETERM) CONTAINS 'PAIN'`，或使用第 6 章的 `(?i)` Regex。

`LIKE` 使用 `%` 表示任意长度字符，`_` 表示单个字符：

```text
PARAMCD LIKE 'AL%'
PARAMCD NOT LIKE 'AL%'
```

第一条可匹配 `ALT`、`ALP`，不匹配 `AST`。如果要匹配文字中的 `%` 或 `_`，变量左侧的 LIKE 可带一个字符的 `ESCAPE`，例如 `AETERM LIKE 'A!_%' ESCAPE '!'`。当前函数左侧的 LIKE 不解析 `ESCAPE`，不要把普通 SAS 的所有 LIKE 用法直接套用到此编辑器。

### 缺失、逻辑组合和常量

`MISSING(AVAL)`、`AVAL IS MISSING`、`AVAL IS NULL` 都表示缺失判断；可用 `NOT MISSING(AVAL)`、`AVAL IS NOT MISSING`、`AVAL IS NOT NULL` 排除缺失。`MISSING()` 的参数必须是变量，不能把任意函数调用塞进去。字符缺失在执行层按空值/空字符串处理；纯空格值、SAS 特殊数值缺失等边界必须结合实际读取的缓存值检查，不应仅凭显示为“空白”判断。`AVAL = .` 不是本版数值缺失写法，请使用 `MISSING(AVAL)`。

逻辑优先级是 **NOT → AND → OR**，括号可显式改变分组：

```text
SAFFL = 'Y' AND (PARAMCD = 'ALT' OR PARAMCD = 'AST')
NOT (SAFFL = 'Y' AND PARAMCD = 'ALT')
```

上例第 1 条只保留安全集中的 ALT/AST。可用 `&` 代替 AND、单个 `|` 或 `!` 代替 OR、`^` 或 `~` 代替前置 NOT。为了便于复制到 SAS 和人工复核，正文示例优先写完整单词与括号。普通条件中的 `^` 是逻辑否定；Regex 的 `^` 见第 6 章。`||`、`!!` 不是这里的字符串连接语法。

字符常量可用单引号或双引号，值中与外层相同的引号应成对写入，例如 `AETERM = 'Patient''s pain'`。数值可写正负号或科学计数法，例如 `AVAL >= -1.5E2`。SAS 日期/时间 literal 只与具有对应 SAS Format metadata 的数值列比较：

```text
ADT = '2026-08-03'd
ADTM >= '2026-08-03T12:30:00'dt
ATM = '12:30:00't
```

如果变量不是匹配的 date/datetime/time 数值列，条件会被拒绝。这里不支持把任意 DATA step、PROC SQL、算术表达式或字符串连接直接粘到 WHERE 框。结果为零行是合法筛选结果；语法或类型错误则应修正条件后重新 Apply。

<a id="chapter-5"></a>
## 5. WHERE 字符函数

Viewer 只开放下表中的函数子集。函数名不区分大小写，参数类型和数量由编辑器验证；除 `INDEX`、`FIND`、`PRXMATCH` 的特定直接搜索用法外，函数结果应放进比较、IN、BETWEEN、LIKE 或 CONTAINS 条件。`PRXMATCH` 与 RE 在第 6 章单独介绍。

| 函数 | 完整 WHERE 示例 | 用法与边界 |
| --- | --- | --- |
| `UPCASE(source)` | `UPCASE(AETERM) = 'PAIN'` | 字符转大写后比较。 |
| `LOWCASE(source)` | `LOWCASE(AETERM) = 'pain'` | 字符转小写后比较。 |
| `INDEX(source, substring)` | `INDEX(AETERM, 'pain') > 0` | 返回首次出现的位置；0 表示未找到。只支持两个字符参数。 |
| `FIND(source, substring)` | `FIND(AETERM, 'pain') = 0` | 同样用于字符查找；当前只支持两个参数，不含 SAS 的额外起点/修饰参数。 |
| `STRIP(source)` | `STRIP(AETERM) = 'pain'` | 去掉首尾**普通空格**；不会声称清除所有 whitespace。 |
| `SUBSTR(source,start[,length])` | `SUBSTR(PARAMCD, 1, 2) = 'AL'` | 位置从 1 起；start/length 必须为正整数；省略 length 表示从 start 到末尾。 |
| `SCAN(source,n[,charlist[,modifiers]])` | `SCAN(USUBJID, -1, '-') = '001'` | 按词取值，负数从尾部数；n 必须是非零整数。 |
| `COUNTW(source[,charlist[,modifiers]])` | `COUNTW(USUBJID, '-') = 3` | 与 SCAN 共用分词规则，返回词数。 |
| `COMPRESS(source[,characters[,modifiers]])` | `COMPRESS(AETERM, ' ') = 'Chestpain'` | 删除指定字符；省略后两个参数时删除普通空格。 |

`INDEX(AETERM,'pain')`、`FIND(AETERM,'pain')` 也可直接作搜索谓词：查到的位置非零即为真。`COUNTW(...)` 返回数值，通常写 `= 3` 等明确比较。`SUBSTR` 超出源长度时返回空字符；不要把 `0`、负数或小数当作有效位置/长度。函数可嵌套，例如 `UPCASE(STRIP(AETERM)) = 'PAIN'`、`SUBSTR(UPCASE(PARAMCD), 1, 2) = 'AL'`。源变量的固定长度及尾部空格可能影响字符函数的结果；需按变量 metadata 和实际值核对。

### SCAN / COUNTW 的分隔符与修饰符

`SCAN(USUBJID, 1, '-')` 取第一个以 `-` 分隔的词；`SCAN(USUBJID, -1, '-')` 取末词。`COUNTW(USUBJID, '-')` 计算同一词列表的长度。显式空 charlist `''` 与省略 charlist 不同；省略 charlist 且同时给 modifier，也不能假定仍使用默认分隔符。

当前允许的 modifier 是 `m q r i k s`：`m` 使连续/边缘分隔符产生空词，`q` 让引号中的分隔符不切词，`r` 去掉返回词的首尾普通空格，`i` 忽略分隔符大小写，`k` 反转 charlist 的分隔符选择，`s` 加入空白字符类。示例：`SCAN(USUBJID, 2, '-', 'm') = ''` 可区分 `A--B` 中的空词；不加 `m` 时连续分隔符不会生成该空词。modifier 必须是引用的 literal；重复或未知字母会被拒绝。

### COMPRESS 的省略位置

`COMPRESS(AETERM, ' ')` 删除普通空格；`COMPRESS(AETERM,,'kd')` 中第二个参数**有意留空**，`k` 表示保留选中的字符，`d` 选择数字，因此可用 `COMPRESS(VALUE,,'kd') = '123'` 检查某字符值提取出的数字。当前 modifier 子集为 `k` 保留、`d` 数字、`a` ASCII 字母、`s` 空白字符、`i` 忽略字符大小写。不要把第二参数省略和传入 `''` 当成无条件相同；组合效果应按目标值核验。未知/重复 modifier 不会自动忽略。

<a id="chapter-6"></a>
## 6. WHERE 中的 Regex

Viewer 的 `RE` / `NOT RE` 是正则匹配的简写；同一 Regex V1 合同也用于 literal `PRXMATCH`。在 WHERE 中写 RE，使用底部 `Copy` 可将它转成 SAS PRXMATCH 表达式复制。`RE` 与 `NOT RE` 都要求左侧为字符变量，pattern 为带引号的 literal；它们不是全部 Python Regex 或全部 SAS PRX 的开放入口。

| 用途 | Viewer WHERE | Copy 后的 SAS 条件 |
| --- | --- | --- |
| 包含文本 | `AETERM RE 'pain'` | `PRXMATCH('/pain/', AETERM) > 0` |
| 忽略大小写 | `AETERM RE '(?i)headache'` | `PRXMATCH('/headache/i', AETERM) > 0` |
| 排除匹配 | `AETERM NOT RE '(?i)headache'` | `PRXMATCH('/headache/i', AETERM) = 0` |
| 完整值 | `PARAMCD RE '^(ALT\|AST)$'` | `PRXMATCH('/^(ALT\|AST)$/', PARAMCD) > 0` |

表中 alternation 使用真正的 `|`。这些对照表示当前 renderer 的语义；在 SAS 中执行还取决于实际变量值、SAS 版本和 session encoding。`PRXMATCH` 命中时返回首个匹配位置，未命中返回 0；Viewer V1 的筛选比较只接受针对 0 的 match/no-match 检查，例如 `PRXMATCH('/pain/i', AETERM) > 0` 或 `= 0`，不开放任意位置阈值。来源必须是字符变量，pattern 必须是 slash-delimited literal。`NOT RE` 对没有匹配的位置为真；如果源值在执行中为缺失且 PRXMATCH 返回 0，也会落在未匹配一侧，需要按实际数据检查。

### 常用语法与正反例

Regex 默认搜索**包含**，不会自动要求整个字段完全相等。下表的未选中值只因该行规则不满足而排除；字符大小写按所示 pattern 处理。

| 规则 | 选中 | 未选中 | 说明 |
| --- | --- | --- | --- |
| `AETERM RE '(?i)^head'` | `Headache` | `My headache` | `^` 要求在值的开头。 |
| `AETERM RE '(?i)pain$'` | `Chest pain` | `Chest painful` | `$` 要求在末尾，部分 Regex 引擎也允许位于末尾换行前。 |
| `PARAMCD RE '^(ALT\|AST)$'` | `ALT`、`AST` | `ALP`、`XALT` | 括号把两个候选值放在同一完整值范围内；`^ALT\|AST$` 不等价。 |
| `AETERM RE '(?i)\bpain\b'` | `Chest pain` | `painful` | `\b` 是单词边界，不是空格。 |
| `VALUE RE '^\d{4}$'` | `2024` | `24`、`20245` | `\d` 数字，`{4}` 恰好四位。 |
| `TEXT RE '^A{2,4}$'` | `AA`、`AAA`、`AAAA` | `A`、`AAAAA` | `{2,4}` 包含中间次数；`^`/`$` 限定整个值。 |
| `TEXT RE 'colou?r'` | `color`、`colour` | `colouur` | `?` 使紧邻的 `u` 出现零次或一次。 |
| `VALUE RE '[^0-9]'` | `A1` | `123` | 方括号内开头的 `^` 是排除数字字符；它找**任意一个非数字**，不是“以非数字开头”。 |

`^` 在字符集合**外**表示开头，如 `^[0-9]`；集合内开头的 `^` 表示取反，如 `[^0-9]`。`\D` 是非数字字符类，`\d` 是数字字符类。`.` 表示任意单个字符（默认不跨换行），普通点号写 `\.`；`\w`/`\W` 是 word/non-word 类，`\s`/`\S` 是空白/非空白类，`\B` 是非单词边界。`*` 是零次或多次、`+` 是一次或多次、`{n}` 是恰好 n 次、`{n,}` 是至少 n 次。`|` 是候选分支；用括号明确范围。

### 修饰符、换行和转义

开头的 `(?i)` 忽略大小写；`(?m)` 让 `^`/`$` 按多行边界工作；`(?s)` 让 `.` 匹配换行。例：`TEXT RE '(?m)^ERROR'` 对含有真实换行的 `INFO` + 换行 + `ERROR: failed` 命中，而没有 `(?m)` 的 `^ERROR` 不命中；`INFO ERROR: failed`（同一行）也不满足 `(?m)^ERROR`。`TEXT RE '(?s)start.*end'` 可跨实际换行。可组合已支持的 `i/m/s`，但未知或重复修饰符会拒绝。

Regex 中的反斜杠有自己的语法：`\d`、`\b`、`\(`、`\.` 等应作为 pattern 原样理解，不按普通 WHERE 字符串的转义规则推断。SAS literal 使用 `/pattern/修饰符`，pattern 中的 `/` 需正确转义。复杂表达式可能受到单次匹配超时、整次查询 deadline 和取消控制；被中止时请简化 pattern。

V1 明确拒绝非捕获组 `(?:...)`、前后向断言 `(?=...)`/`(?!...)`/`(?<=...)`/`(?<!...)`、反向引用 `\1` 等、命名组 `(?P<name>...)`、`\p{...}`、`\P{...}`、`\X`、`\G`、动态 PRX pattern、Perl code execution、`/g`、`/e`、`/c` 及未验证的本地 modifier/Unicode 构造。底层 Regex 库能执行某写法，不代表 Viewer 允许。非 ASCII 返回**位置**的完整 SAS 兼容声明仍有验证边界；本指南的用法集中在匹配/未匹配。

### RE Help 面板

WHERE 输入框旁的 `RE` 按钮打开可移动、可调整大小的非模态帮助面板；WHERE 仍可输入与 Apply。面板有 `Quick Start`、`Common Examples`、`Syntax`、`Modifiers` 四个 Tab，默认显示 Common Examples。点击示例行/左侧展开控件查看选中与未选中值，可多行展开，也可 `Expand All` / `Collapse All`。每行 Viewer 与 SAS 表达式各有 Copy；它只写剪贴板，不改当前 WHERE、不启动查询。面板内可切换 `中文`/`English`；会话内保留语言、当前 Tab、展开状态和位置，重启后回到默认 English 与折叠状态。多个 Dataset Tab 的 `RE` 按钮控制同一个面板：可见时点击会隐藏，隐藏时点击会重新显示。

帮助中的 `""` 表示真正空字符串，`" "` 表示一个空格；`\t`、`\n`、`\r` 分别表示制表符、换行和回车，`\\` 表示字面反斜杠。显示为 `—` 表示该行没有示例，不代表空字符串。

<a id="chapter-7"></a>
## 7. 列筛选与交互式条件

当数据集缓存完成后，点列名右侧筛选箭头，或从表头右键菜单选择该列的 Filter。弹窗的 `Values` 页适合选择当前出现的值；`Condition` 页适合输入比较、`Between` 或字符 `Contains`。列筛选通过同一 WHERE/查询状态生效，表头标记与底部 filter chip 会提示哪些列已有交互式条件。

### Values：单值、多值与 Missing

1. 选择 `PARAMCD` 的筛选箭头。首次打开 `Values` 时通常默认全选；先取消 `Select All`，再勾选 `ALT`、`AST`，确认后该列按两值取并集；若另有 `SAFFL = 'Y'`，两列条件取交集。
2. `(Missing)` 是语义缺失项，与来源中真正的字符值 `"(Missing)"` 不是同一概念。可与普通值同时选择；例如 ALT **或** Missing。若源数据恰好也含字面值 `(Missing)`，两个列表项可能看起来相似，应复核实际值和筛选结果。
3. 列表上方 `Search loaded values` 只搜索已加载到弹窗的候选项，不能保证遍历全数据集的所有不同值。搜索匹配项时优先精确匹配，再用包含匹配。`Select All Matching` 作用于当前搜索可见项。
4. 候选过多时弹窗提示仅显示前若干不同值；要过滤列表外的值，改用 `Condition` 页或手写 WHERE。不要把“列表没出现”解释成数据集中绝对不存在。

候选值查询会保留其他已应用条件，但排除**当前列自身**的列筛选；因此打开同一列时仍可看到可供调整的候选范围。如果 WHERE 编辑器中有未 Apply 的修改，打开列筛选前会先验证这段文字；无效时弹窗不会继续。有效草稿参与候选查询，确认列筛选后会一并成为新的组合条件。操作前留意是否无意中把未 Apply 草稿提交了。

### Condition 与清除

`Condition` 对 numeric 列提供比较与 `Between`，对 character 列还提供 `Contains`。数值列输入合法数值；`Between` 的上下界均包含。例如在 `AVAL` 设 `Between 10 and 20`，可留下 10、20，排除 9 和 21。字符 `Contains` 是普通子串检查，不是 Regex。

在弹窗中点 `Clear Column Filter` 只移除该列条件；底部相应 `变量 ×` chip 也可清除该列。`Clear`/`Clear Filter` 则清除当前 Tab 的整体筛选。取消弹窗不会改动已应用结果。手写 WHERE 与列筛选最终会作为组合条件显示在编辑器中；手动改写这段组合文字再 Apply，可能把原来的列筛选状态转换成单纯手写条件，表头标记也会相应变化。需要保留列筛选控件状态时，优先在弹窗中调整。

<a id="chapter-8"></a>
## 8. 组合筛选、历史与结果状态

**先分清对象再操作：**

| 对象 | 是否减少当前表格记录 | 主要作用 |
| --- | --- | --- |
| 未 Apply 的 WHERE 草稿 | 否 | 等待验证和应用；底部 Copy 按钮可单独验证并复制它。 |
| 已应用的手写 WHERE | 是 | 当前 Tab 的查询范围。 |
| 已确认的列筛选 | 是 | 与手写 WHERE、其他列条件相与；同列勾选值相或。 |
| 表头排序 | 否 | 改变当前结果顺序。 |
| 隐藏变量 | 否 | 改变显示/导出列，不改查询记录。 |
| Ctrl+F 查找 | 否 | 在当前结果定位文本。 |
| Workspace 文件搜索 | 否 | 仅改变文件列表。 |

例如先 Apply `SAFFL = 'Y'`，再把 `PARAMCD` 列选为 ALT/AST，最后输入 `AETERM RE '(?i)pain'` 时，请先确认编辑器中哪些条件已成为组合的一部分。更可靠的手写表达式是一次性写出并 Apply：

```text
SAFFL = 'Y' AND PARAMCD IN ('ALT', 'AST') AND AETERM RE '(?i)pain'
```

只有同时满足三项的记录会显示。若某临床变量不存在于当前数据集，验证会失败，不会自动跳过该条件。

`History` 保存成功应用过的非空条件及源路径、文件名、时间；在对话框选择历史项会把文字恢复到编辑器，**仍需再次 Apply** 才改变表格。可删除单条或清空历史。History 不保存完整数据行或整个工作会话。`Clear` 重置当前 Tab 的筛选；单列 chip 仅去掉对应列；Reload 重新读取源文件并尝试重用之前条件，它们不互为同义操作。

遇到零行结果，先检查条件是否确实已 Apply、行数是否变为 0，再逐项删减条件定位原因。遇到语法错误或 Regex 超时，编辑器草稿可修正；不要把尚在表格中的旧结果当成失败条件的结果。缓存未完成时等待状态栏不再显示 `Rows cached`，再做需要完整缓存的操作。

<a id="chapter-9"></a>
## 9. Copy：将 WHERE 带回 SAS

底部 `Apply` 后的 `Copy` 读取**当前编辑器文字**，验证后复制 SAS WHERE **表达式**。它不会 Apply，也不会启动查询。因此可在不改变表格的情况下检查和复制一个合法草稿；粘贴前仍应确认草稿是否与你想复现的已应用范围一致。

| 入口 | 读取来源 | 剪贴板内容 |
| --- | --- | --- |
| 底部 `Copy` | 当前编辑器草稿 | SAS 表达式，无 `where` 前缀与分号 |
| `Edit > Copy SAS WHERE Expression` | 当前 Tab 已提交的筛选条件 | SAS 表达式 |
| `Edit > Copy SAS WHERE Statement` | 当前 Tab 已提交的筛选条件 | `where 表达式;` |
| `Edit > Copy Viewer WHERE` | 当前 Tab 已提交条件的 Viewer 表示 | 原 Viewer WHERE 文本 |

例：编辑器中是 `AETERM RE '(?i)headache'`，底部 `Copy` 会把 RE 渲染成 `PRXMATCH('/headache/i', AETERM) > 0`；`NOT RE` 则对应 `= 0`。输入 `SAFFL = 'Y' AND AETERM RE '(?i)headache'` 时，复制的是组合条件，Renderer 会保留必要括号。`Copy SAS WHERE Statement` 适合直接放入相应 SAS DATA/PROC 步骤中；`Copy Viewer WHERE` 适合在 Viewer 内复用。

无效草稿会提示错误，空筛选没有可复制的 SAS 条件；只读的 materialized WHERE 描述不能当作可再次执行的条件复制。复制仅写系统剪贴板，不会替你在 SAS 中运行。复制后的代码也必须用于具有相同变量、类型、数据版本与合适 session encoding 的 SAS 数据集。

<a id="chapter-10"></a>
## 10. 比较选中的行

行比较适合在**同一个当前结果**中检查少量观察值。按住 `Ctrl` 选择两行或多行的行号，再从表格右键菜单执行 `Compare Selected Rows`。比较面板列出有差异的变量，可点击变量定位到表中对应列；不同单元格会高亮，可复制需要的内容。它不会修改原记录。

如果 WHERE 改变、Reload 或排序，先前按屏幕行位置保存的高亮可能被清除，以免错误地标在另一行。比较面板内容与来源 Tab 相关；必要时重新选择记录再比较。`Clear Row Comparison` 清除当前行比较显示。要核对两个独立数据集、重复键和无法配对的记录，用第 11 章的 Dataset Compare。

<a id="chapter-11"></a>
## 11. Dataset Compare

选 `Tools > Compare Datasets`，在面板选 `Main Dataset` 和 `QC Dataset`；也可点各侧 `Browse…` 打开文件。两侧都要完成缓存。**输入 Tab 已有的 WHERE、排序和隐藏列不会限制 Compare 的输入范围**；需要仅比较某一人群时，应先准备实际只有该人群的数据源，而不是依赖输入 Tab 的显示筛选。

### 配对配置

面板列出双方共有变量，并区分三种用途：

| 角色 | 用法 |
| --- | --- |
| Group | 把记录分组，限定候选配对范围；至少选择一个。 |
| Match | 在组内计算候选记录的相似度；至少选择一个。可配置正权重，数值变量可配置非负 Tolerance。 |
| Key | 作为核对和输出差异的关键字段；不要把它误解为单独强制一一匹配的开关。 |

`Match threshold` 是配对门槛，`Ambiguity margin` 用于识别接近的候选；两者都有 0–1 范围。面板可能提供 Group 推荐，仍应人工确认组变量是否符合 QC 目的。分组太大、缓存未完成或配置不合法时会给出错误/状态提示；先缩小组范围或修正变量。

点 `Compare` 后产生临时 Compare Result Tab。常见状态有 `Different`（配对但值不同）、`Main only`、`QC only`、`Unmatched`、`Ambiguous`；**完全相同的配对不写入差异结果**。先看状态，再看 Main/QC 两侧行值和高亮的差异列。`Advanced details` 可显示配对成本等审阅字段；内部高级字段不会导出为 CSV。结果中可定位来源记录，若来源 Tab 当前 WHERE 隐藏该记录，应用可能询问是否清除来源筛选再定位。

对 Compare Result 自己使用 WHERE、列筛选、排序和导出，只过滤**现有比较结果**，不会重新计算配对。关闭或 Reload 来源 Tab、关闭结果 Tab 时要留意任务与临时结果生命周期。这里的 Compare 有自己的配对算法，不是对 SAS `PROC COMPARE` 全功能等价的承诺。

<a id="chapter-12"></a>
## 12. Merge Datasets

从 `Tools > Merge Datasets` 选 `Left Dataset`、`Right Dataset`，勾选至少一个双方共有且类型兼容的 `BY Variables`，选择 `Join Type` 后点 `Run Merge`。两侧要完成缓存。Merge 同样读取完整输入缓存；输入 Tab 的 WHERE/排序/可见列不会改变合并范围。缺失的 BY key 不互相匹配，字符空值与数值缺失应在合并前核查。

| Join Type | 保留范围（以 BY 匹配为准） |
| --- | --- |
| Left Join | 左侧全部，附上匹配的右侧；无匹配者右侧为空。 |
| Right Join | 右侧全部，附上匹配的左侧。 |
| Inner Join | 仅保留匹配组合。 |
| Full Join | 保留两侧全部，匹配的组合合并，未匹配的独立保留。 |

例如左侧有 `USUBJID=S01,S02`，右侧有 `S02,S03`：Inner 只保留 S02；Left 保留 S01 与 S02；Right 保留 S02 与 S03；Full 保留 S01、S02、S03。若任一侧同一 BY key 有多条记录，结果可能扩增；两侧都重复时构成 many-to-many，应用会提示确认，不能把结果当作一对一合并。

`Sort by` 可选结果变量、ASC/DESC，添加后可移动顺序或移除；它控制输出顺序，不决定匹配资格。左右同名非 BY 变量会有重名处理（例如右侧后缀）；结果的 `_MERGE_STATUS` 与来源行标识帮助核对 `MATCHED`、`LEFT_ONLY`、`RIGHT_ONLY`。Merge Result 可继续做 WHERE、列筛选、排序、复制、导出，亦可作为后续 Merge 输入。关闭来源或结果 Tab 时注意临时目录与正在运行的任务。此 Join 是按当前实现的关系型匹配行为，不要把重复键结果直接等同于 SAS DATA step 的 `MERGE ... BY`。

<a id="chapter-13"></a>
## 13. 复制、导出与 Metadata

表格中的 Copy 复制所选单元格/行的**数据值**，与第 9 章的 WHERE Copy 不同。导出读取当前 Tab **已应用**的筛选、可见列和排序；编辑器里尚未 Apply 的文字不会改变导出范围。导出前先核对状态栏行数、表头可见列和排序方向。

### CSV 与 Excel

`File > Export CSV`（`Ctrl+Shift+S`）输出 UTF-8 BOM CSV。包含当前视图的行和列；如有手工行高亮，会追加 `HIGHLIGHT` 列记录标记，因为 CSV 不能保存背景色。字符值按当前显示编码选项取有效值；数值列与特定结果格式按各自导出逻辑处理。导出使用临时文件写入后再替换目标；失败时应查看错误提示并确认目标文件是否被其他程序占用。

`File > Export Excel` 生成 `Data`、`Metadata`、`Export Info` 三张工作表。`Data` 是当前行/列及排序，适用时保留日期时间单元格格式、手工/比较高亮；`Metadata` 提供导出变量的信息；`Export Info` 记录数据集、来源、导出时间、已应用条件、排序、行数和列名。Excel 的单张 Data sheet 限制为最多 **1,048,575 条数据行**（另有标题行）、**16,384 列**；单元格字符长度也有限制，超出会报错，不会自动分成多个文件。Compare 高级内部字段依结果 metadata 的导出排除规则处理，不能以屏幕可见推定一定能导出。

`File > Export Metadata` 只输出当前数据集的 metadata 工作表，不输出当前数据记录。Folder Panel 的 `Export Workspace Metadata…` 面向当前 Workspace 快照中的文件，逐个读取 metadata 并写入工作簿；它与当前 Dataset Tab 的筛选/排序无关。Workspace 中单个文件读取失败时，导出结果会报告对应文件的失败信息；导出后应检查完成提示和工作簿内容。

<a id="chapter-14"></a>
## 14. 设置、临时文件与只读使用

Viewer 的通用显示设置和部分界面状态保存在当前用户目录。Windows 上应用数据目录是 `%LOCALAPPDATA%\ClinicalDataViewer`：`settings.json` 保存设置，`filter_history.sqlite` 保存筛选历史，`workspace_favorites.sqlite` 保存 Workspace 收藏；会话临时目录在其中的 `temp` 下。Filter History 保存源路径、文件名、条件文本和时间，收藏保存目录引用。不要把收藏或 History 当成完整的会话备份，也不要假定未导出的 Compare/Merge 结果会跨重启保留。

打开 SAS 文件时应用会使用会话副本/SQLite 缓存供读取。原始文件保持只读；Reload 才重新获取外部更新。正常关闭 Tab 或退出会清理相应会话资源，异常退出遗留的旧会话目录会在后续启动时按清理规则处理。需要长期保存核对结果时，应显式导出，并在共享之前检查路径、受试者信息、临床敏感字段与导出权限。

`Apply SAS Date/Time Formats` 是显示选项；Regex Help 的语言、Tab、位置和展开状态是本次应用会话内状态，不是重启后自动恢复的设置。

<a id="chapter-15"></a>
## 15. 常见问题与排错

| 现象 | 先检查什么 |
| --- | --- |
| Apply、排序、导出或 Compare/Merge 暂不可用 | 当前是否有数据集、缓存是否完成、是否选择了可见列、是否存在正在运行的任务。 |
| WHERE 文本改了，表格没变 | 是否点了 Apply；草稿与已应用条件可能不同。 |
| 导出的行数还是旧值 | 导出使用已应用视图；确认 Apply 完成、状态栏行数和导出来源 Tab。 |
| 搜索到值但行数不变 | Ctrl+F/Workspace 搜索是定位，不是 WHERE 筛选。 |
| Regex 没找到预期值 | 检查大小写、是否只做子串搜索、`^`/`$`、反斜杠、末尾换行和实际字符编码。 |
| Regex 被拒绝或超时 | 检查 V1 不支持构造、重复/未知 modifier、复杂重复嵌套；简化 pattern。 |
| 函数条件报错 | 检查函数是否在第 5 章清单、参数数量/类型、正整数位置、modifier 是否为支持的 literal。 |
| 日期 literal 被拒绝 | 对应列是否 numeric，是否有匹配的 SAS Date/Datetime/Time Format metadata。 |
| Compare/Merge 看到了被 WHERE 隐藏的源记录 | 两者读取输入完整缓存，不使用输入 Tab 的当前筛选。 |
| 中文或日文乱码 | 检查源文件编码、表头 Display Encoding、当前筛选/导出是否按期望有效值工作。 |
| 网络路径、源文件或导出失败 | 检查文件是否仍存在、访问权限、目标目录可写、目标工作簿是否被占用。 |

提交问题时请提供应用版本（`Help > About`）、操作步骤、完整错误文本、数据文件类型、脱敏的最小合成示例及相关截图。不要上传含真实受试者标识的原文件或未脱敏导出。

<a id="chapter-16"></a>
## 16. 完整操作练习

以下是**彼此独立的合成练习**；示例行只用于解释预期结果，不是应用自带文件。每次练习前确认打开的是对应数据集，结束后用 Clear 或关闭练习 Tab 恢复状态。

### 16.1 ADSL：安全集与 Metadata

假设 ADSL 有 `S01/Y`、`S02/N`、`S03/Y` 三行（字段依次为 `USUBJID/SAFFL`）。打开 ADSL，选择显示 `USUBJID`、`SAFFL`，输入并 Apply `SAFFL = 'Y'`。预期显示 S01、S03 两行。`Export Metadata` 输出变量信息，不输出这两行数据；若需要两行记录，用 Export CSV/Excel。用 Clear 恢复三行。

### 16.2 ADLB：参数、访视和函数

假设三行 `PARAMCD/AVISIT/AVAL` 为 `ALT/Week 1/12`、`ALT/Week 2/缺失`、`AST/Week 1/14`。Apply `PARAMCD = 'ALT' AND AVISIT = 'Week 1' AND NOT MISSING(AVAL)`，预期只剩第一行。再试 `UPCASE(PARAMCD) = 'ALT'` 可留下两个 ALT 行；函数条件不会自动排除 AVAL 缺失。需要导出第一行时，先重新 Apply 三条件，再导出。

### 16.3 ADAE：Regex 与 Copy

假设 `AETERM` 为 `Headache`、`Migraine`、`Chest pain`。Apply `AETERM RE '(?i)headache|migraine'`，预期留下前两行。改为 `AETERM NOT RE '(?i)headache|migraine'` 并 Apply，预期只剩 Chest pain。点击底部 Copy，剪贴板是当前草稿对应的 SAS PRXMATCH 条件；若想复制**已应用**的条件，用 Edit 菜单。Copy 本身不会改变三行中的筛选状态。

### 16.4 Main/QC：比较来源与结果

准备两个含共同 Group/Match 变量的合成数据集，选 Main/QC、至少一个 Group 和 Match，运行 Compare。先记下未筛选的结果状态和数量；再在 Compare Result 的 WHERE 输入一个状态条件并 Apply。预期结果 Tab 行数可能减少，但原有配对结果不会重算；返回来源 Tab 仍能查看完整输入。需要复核差异时定位对应来源行。

### 16.5 两数据集合并

使用第 12 章的 S01/S02 与 S02/S03 两侧数据，BY 选择 `USUBJID`，分别运行 Inner 和 Full Join。Inner 预期只有 S02；Full 预期为 S01、S02、S03。再在 Full 结果上筛选 `_MERGE_STATUS`，这只过滤结果 Tab，不会重新合并输入。完成后关闭临时结果 Tab。

<a id="appendix-a"></a>
## 附录 A：菜单与快捷键速查

| 操作 | 入口 |
| --- | --- |
| 打开数据集 | `File > Open Dataset(s)…`、`Ctrl+O` |
| 打开 Workspace | `File > Open Folder as Workspace…`、`Ctrl+Shift+O` |
| 关闭当前数据集 | `File > Close Dataset`、`Ctrl+W` |
| 导出 CSV | `File > Export CSV`、`Ctrl+Shift+S` |
| 清除当前筛选 | `Edit > Clear Filter`、`Ctrl+Shift+L` |
| 应用 WHERE | 底部 `Apply`、`Ctrl+Enter` |
| 查找/下一条/上一条 | `Ctrl+F`、`F3`、`Shift+F3` |
| 定位当前结果行 | `Ctrl+G` |
| Regex Help | WHERE 旁 `RE` |
| 用户指南 | `Help > User Guide…` |
| Dataset Compare / Merge | `Tools > Compare Datasets` / `Tools > Merge Datasets` |

<a id="appendix-b"></a>
## 附录 B：WHERE 速查

| 类别 | 已实现写法 |
| --- | --- |
| 包装 | 单表达式、`WHERE 表达式`、`WHERE 表达式;` |
| 比较 | `= != ^= ~= <> > >= < <=`；`EQ NE GT GE LT LE`；字符前缀 `=:` 等 |
| 列表/范围 | `IN`、`NOT IN`、`BETWEEN`、`NOT BETWEEN` |
| 字符 | `CONTAINS`、`?`、否定形式；`LIKE`、`NOT LIKE`、变量左侧的 `ESCAPE` |
| 缺失 | `MISSING(variable)`、`NOT MISSING(variable)`、`IS [NOT] MISSING/NULL` |
| 逻辑 | `NOT`、`AND`、`OR`、括号及支持的符号别名 |
| 字符函数 | `UPCASE`、`LOWCASE`、`INDEX`、`FIND`、`STRIP`、`SUBSTR`、`SCAN`、`COUNTW`、`COMPRESS` |
| Regex | `RE`、`NOT RE`、literal `PRXMATCH`（只用于 V1 match/no-match） |

函数返回类型：`INDEX`、`FIND`、`COUNTW`、`PRXMATCH` 为 numeric；其余列出的函数为 character。`MISSING(variable)` 是独立谓词，不是可任意嵌套调用的字符函数。比较时字符 literal 用引号，numeric literal 不加引号。遇到未知函数或动态 PRX pattern，应以当前验证器错误为准。

<a id="appendix-c"></a>
## 附录 C：Regex Viewer/SAS 对照

| 用途 | Viewer RE | SAS PRXMATCH |
| --- | --- | --- |
| 子串 | `AETERM RE 'pain'` | `PRXMATCH('/pain/', AETERM) > 0` |
| 忽略大小写 | `AETERM RE '(?i)pain'` | `PRXMATCH('/pain/i', AETERM) > 0` |
| 排除 | `AETERM NOT RE '(?i)pain'` | `PRXMATCH('/pain/i', AETERM) = 0` |
| 多候选完整值 | `PARAMCD RE '^(ALT\|AST)$'` | `PRXMATCH('/^(ALT\|AST)$/', PARAMCD) > 0` |

复制时使用代码中的裸 `|`，不要把 Markdown 表格排版所需的转义反斜杠当作 Regex 内容。对复杂 pattern，优先在 Help 面板查看独立的选中/未选中示例，再在自己的数据集中小范围验证。

<a id="appendix-d"></a>
## 附录 D：各操作的数据范围

| 操作 | 使用哪一层数据 |
| --- | --- |
| 当前表格、Ctrl+F、排序、表格复制 | 当前 Tab 已应用 WHERE/列筛选后的视图；排序改变顺序，搜索不改变行数。 |
| 底部 Copy | 当前 WHERE 编辑器草稿，经验证后渲染为 SAS 条件。 |
| Edit 菜单的 WHERE Copy | 当前 Tab 已提交的筛选条件。 |
| CSV/Excel 数据导出 | 当前 Tab 已应用视图、可见列、排序；不使用未 Apply 草稿。 |
| Dataset Compare / Merge 输入 | 输入数据集完整缓存，忽略输入 Tab 的 WHERE、排序和隐藏列。 |
| Compare/Merge 结果中的 WHERE | 仅筛选已生成结果，不重新执行配对或合并。 |
| Workspace 搜索/Metadata | Workspace 文件列表或文件 metadata，不受 Dataset Tab WHERE 影响。 |

<a id="appendix-e"></a>
## 附录 E：术语

| 术语 | 读法 |
| --- | --- |
| Source / 原始文件 | 用户选择的 SAS7BDAT/XPT 文件路径；Viewer 不回写。 |
| Cache / 会话缓存 | 为分页和查询建立的临时读取副本与 SQLite 数据。 |
| Draft / 草稿 | WHERE 框当前文字，可能尚未 Apply。 |
| Applied filter / 已应用条件 | 成功提交并控制当前表格与导出的条件。 |
| Result Tab / 结果 Tab | Compare/Merge 创建的会话临时数据集。 |
| Missing / 缺失 | 按变量类型、读取后的值及当前谓词实现判断；不要只看显示空白。 |
| Effective display encoding / 显示编码 | 对字符列进行当前会话中的显示解释，不改写源文件。 |

<a id="appendix-f"></a>
## 附录 F：版本与核验范围

本指南依据当前仓库的菜单、Parser、FilterEngine、函数 Registry、Regex Help、列筛选、比较、合并、导出实现与相关自动化测试整理。正文示例使用合成数据，实际命中行仍取决于用户的数据、变量类型、SAS Format 和编码。文中的 SAS PRXMATCH 是复制输出的语义对照；Viewer 不负责执行 SAS 程序。

**尚待实机核验：**本次编写未重新执行 Windows 发布包、真实临床数据或真实 SAS runtime。窗口外观、系统快捷键/文件关联、网络文件权限以及 SAS session encoding 相关边界，请在目标 Windows/SAS 环境核对。发现指南与当前界面版本不一致时，以实际错误信息与数据复核结果为准，并记录应用版本和最小复现步骤。
