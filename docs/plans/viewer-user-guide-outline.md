# SASDataViewer 用户指南目录与编写框架

状态：目录已获用户批准并用于编写正文；本文件保留规划与核验基线，正文见 `docs/viewer-user-guide.md`。

[2026-12-27 gpt-6.1-sol high] 根据当前仓库实际菜单、Viewer 实现、构建配置和相关测试制定。用户指定 WHERE 与筛选为重点，Regex 在 WHERE 使用场景中独立成章。仅建立目录、内容范围和核验要求；批准后再按此框架撰写正文。指南统一称为 SASDataViewer，不使用发行版称呼，已确认的功能范围保持不变。

[2026-12-28 GPT-6 high] 目录调整：按用户要求删除原第 1 章“认识 SASDataViewer”和原第 2 章“十分钟快速上手”的全部规划内容；余下章节重编号为 1–16。WHERE、筛选和 Regex 的重点范围保持不变，正文仍待目录批准。

[2026-12-28 GPT-6 high] 用户批准按调整后的 16 章目录编写全文。`docs/viewer-user-guide.md` 已覆盖全部章节与附录；WHERE/函数/Regex 的合成示例按当前 parser、validator 与 renderer 核验。Windows 包外观和真实 SAS 执行仍待独立核验。

[2026-12-28 gpt-6-sol unspecified] 后续完善：正文仍位于 `docs/viewer-user-guide.md`，新增可点击目录；Core 的 Help 菜单在应用内打开该指南，并将 Markdown 资源纳入 Core 打包。此前正文路径和 16 章范围不变。

## 一、指南定位与交付方式

- 读者：使用 Windows 应用浏览、筛选和核对 SDTM/ADaM 数据的 SAS Programmer、QC Programmer 及数据审阅人员。
- 正文语言：中文说明，保留界面的真实英文按钮、菜单和字段名称；SAS/Viewer 表达式使用代码块。
- 正文入口：`docs/viewer-user-guide.md`。本次只编写文档，不改应用；未新增截图。
- 正文按用户任务组织，从主界面与数据集管理进入，再重点介绍 WHERE/筛选，最后介绍比较、合并、导出与排错。
- WHERE/筛选是篇幅重点；Regex 是独立一级章节，不能埋在普通 WHERE 的一个小段落里。
- 每个操作小节统一包含：适用场景、前提、入口、操作步骤、预期结果、作用范围、常见错误。
- 表达式示例同时解释选中与未选中值；反例应能说明当前语法的作用，避免由其他条件造成排除。
- 所有教学数据使用合成值。界面截图在正文阶段按实际界面补充。
- 全文只介绍已确认范围内的可用功能，不加入发行版对照。
- 版本基线：当前 checkout `fc2a8cd`。正式编写时复核源码与包版本；源码功能、Windows 打包和实机表现分别核验，不将历史计划当作已实现功能。

## 二、拟定正文目录

以下标题是用户指南的章节框架；条目记录各章应覆盖的内容，具体操作说明见正文。

### 第 1 章：主界面与数据集管理

1.1 菜单、Toolbar、Folder Panel、Variables Panel、数据表、WHERE 和状态栏。
1.2 Open Dataset(s)、多选文件、文件路径启动与 Windows 文件关联。
1.3 多 Tab 切换、Close Dataset 与退出。
1.4 Rows cached 和完整缓存：加载期间能做什么、哪些操作需要等待。
1.5 Reload：何时使用、尝试保留的界面状态、源文件已变化或不存在时的提示。
1.6 临时 Compare/Merge Tab 与原始数据集 Tab 的操作区别。

### 第 2 章：Workspace 与文件浏览

2.1 Open Folder as Workspace、文件搜索、多选与 Open Selected。
2.2 扫描范围：当前目录中的 SAS7BDAT/XPT，不将其描述成递归目录树。
2.3 Refresh、切换 Workspace 与 Close Workspace。
2.4 Favorites：添加、重命名、移除及菜单入口。
2.5 文件右键操作与路径复制。
2.6 Export Workspace Metadata：选中文件与整个 Workspace 的实际范围及输出结构。
2.7 不可访问目录、网络路径失效、文件变化时的处理。
2.8 从 Mini File Manager 通过 `--workspace` 启动（可选使用场景）。

### 第 3 章：表格浏览、变量与值显示

3.1 分页/滚动与当前结果的行号。
3.2 Variables 搜索、勾选、Clear All、Select All 和变量定位。
3.3 All Variables 中的名称、Label、Type、Length、Format。
3.4 点击表头排序、反向排序与相同值顺序。
3.5 Ctrl+F、Previous/Next、F3/Shift+F3；搜索与筛选的区别。
3.6 Ctrl+G 定位当前结果中的行。
3.7 选区复制、Copy with Headers、行选择和手工高亮。
3.8 Apply SAS Date/Time Formats：显示与底层值的区别。
3.9 Display encoding：Automatic、UTF-8、Shift-JIS、Latin-1 的入口和适用范围。
3.10 原始值、显示编码后的有效值、格式化显示之间的区别；各操作的实际取值规则须按实现逐项核验，不能笼统承诺全部使用同一种值。

### 第 4 章：WHERE 基础——从一条条件到组合条件（重点）

4.1 WHERE 编辑器、语法高亮、Apply、Ctrl+Enter、Clear 和 History。
4.2 表达式与完整 `where ...;` 输入形式；大小写、引号、字符常量及转义。
4.3 数值/字符比较：`=`、不等于、`>`、`>=`、`<`、`<=`；变量类型约束。
4.4 多候选值：IN / NOT IN；范围：BETWEEN / NOT BETWEEN。
4.5 文本包含与通配匹配：CONTAINS、LIKE，以及当前实际支持的否定形式。
4.6 Missing、Not Missing、空字符串、空格及数值缺失；按当前匹配语义给出对照例子。
4.7 AND、OR、NOT、括号和优先级；用合成记录解释容易误筛的组合条件。
4.8 列与列比较，以及当前支持的前缀比较语法与限制。
4.9 SAS date/time/datetime literal：数据类型、metadata 约束、合法和错误示例。
4.10 不合法条件、零条命中、未 Apply 修改和失败后的旧结果状态。

[2026-12-27 gpt-6.1-sol high] 编写重点补充：本章须从当前 `where_parser.py` 和 `filter_engine.py` 反向整理已经实现的语句/表达式，而不是按通用 SAS 教程推定功能。每项写明“支持写法 → 怎么使用 → 命中/未命中示例 → 参数和类型限制”。包含符号与 mnemonic 别名、逻辑运算、前缀比较、缺失判断和完整 WHERE 包装；对源码未支持的写法明确区分，不通过文档扩展支持范围。

### 第 5 章：WHERE 字符函数（重点）

5.1 当前支持的函数与参数/返回类型；强调这是受支持子集。
5.2 UPCASE / LOWCASE：大小写转换与比较。
5.3 INDEX / FIND：查找位置及当前两参数合同；不要描述未实现的 SAS 可选参数。
5.4 STRIP：首尾普通空格、全空格、missing 的例子。
5.5 SUBSTR：1-based 位置、可选长度、越界和非法参数。
5.6 SCAN / COUNTW：共享词定义、显式分隔符、正负序号、连续分隔符和支持的 modifier。
5.7 COMPRESS：删除/保留字符、`COMPRESS(VALUE,,'kd')`、当前支持的 modifier。
5.8 omitted argument 与显式空字符串的区别。
5.9 嵌套函数与筛选组合：例如 `UPCASE(STRIP(AETERM))`。
5.10 字符宽度、尾部空格、ASCII/非 ASCII 的适用范围；仅引用已验证兼容性。

[2026-12-27 gpt-6.1-sol high] 函数目录以 `sas_where_functions.py::FUNCTION_SPECS` 和 parser 的特殊处理为准。当前注册的 10 个函数全部覆盖；其中 9 个普通字符处理/查找函数在本章逐个介绍，PRXMATCH 在独立 Regex 章详述。`MISSING(variable)` 是 parser 单独实现的缺失谓词，也必须介绍，但不能冒充支持任意嵌套参数的普通注册函数。每个函数包括实际签名、参数类型、返回类型、可省略参数、支持的 modifier、完整 WHERE 示例和限制。

### 第 6 章：WHERE 中的 Regex——独立使用指南（重点、独立成章）

6.1 Viewer RE/NOT RE 与 SAS PRXMATCH 的匹配关系及 Regex V1 边界。
6.2 第一个 RE 条件：包含文本、大小写敏感和 `(?i)`。
6.3 NOT RE：未匹配记录与 missing 的实际处理。
6.4 常用场景三列对照：用途、完整 Viewer RE、完整 SAS PRXMATCH；两种 Copy payload 保持可直接使用。
6.5 开头/结尾/整个值：`^`、`$` 及末尾换行的边界。
6.6 多关键词、分组与裸 `|`；`^(ALT|AST)$` 与 `^ALT|AST$` 的区别。
6.7 字符集合与排除集合：`[0-9]`、`[^0-9]`；集合内外 `^` 的区别。
6.8 字符类别与边界：`\d`/`\D`、`\w`/`\W`、`\s`/`\S`、`\b`/`\B`。
6.9 可选与重复：`?`、`*`、`+`、`{n}`、`{n,m}`、`{n,}`；包含中间次数的正例与只因当前规则失败的反例。
6.10 转义：普通点号、括号、反斜杠、引号与 SAS PRX delimiter。
6.11 `i`/`m`/`s`：用真实多行 synthetic value 展示区别；说明无该 modifier 时的对照行为。
6.12 literal PRXMATCH：match/no-match、返回位置及 encoding 验证范围。
6.13 与普通 WHERE 联用：AND/OR、括号和变量类型限制。
6.14 RE Help 的四个 Tab：Quick Start、Common Examples、Syntax、Modifiers；行级展开/收起、Expand All/Collapse All、独立 Copy。
6.15 Help 默认 English、切换中文、非阻塞使用、全 Tab 共享 toggle 和 session 状态。
6.16 不支持的构造与 modifier、拒绝时的提示、复杂 pattern 超时与取消；不承诺任意 Python Regex/SAS PRX 都可运行。
6.17 空白示例读法：`""`、`" "`、`\t`、`\n`、`\r`、`\\` 与“没有示例”的区别。

### 第 7 章：列筛选与交互式条件（重点）

7.1 表头箭头与右键 Filter 的入口；与表头排序点击区域的区别。
7.2 候选值搜索、单值/多值勾选、Missing、字符 Contains、数值 Between。
7.3 同一列多个值与多列条件的组合关系。
7.4 其他列条件如何影响候选值；当前列条件如何处理；加载更多候选值（以现有实现为准）。
7.5 列筛选如何同步到 WHERE、filter chips 与表头标记。
7.6 修改手写 WHERE 后再打开列筛选、清除单列和全部列条件的实际规则。
7.7 区分真实字符值、空字符串、空格及语义 Missing；不将其他项目的 Blank 状态设计带入本产品。

### 第 8 章：组合筛选、历史与结果状态（重点）

8.1 手写 WHERE、列筛选、排序、可见列和文本查找的作用范围对照表。
8.2 从单条件逐步组合到安全集 + 参数 + 访视 + Regex 的完整操作流程。
8.3 编辑器草稿与已应用条件：表格、历史、Copy 与导出各自读取什么。
8.4 History 恢复、再次 Apply、删除、清空及保存位置。
8.5 Clear、Clear Filter、单列 chip 清除和 Reload 的区别。
8.6 Apply 错误/超时、零结果、后台缓存未完成时如何判断当前状态。
8.7 不修改数据的检查方法：原始记录数、命中数、可见列和当前状态核对。

### 第 9 章：Copy——将 WHERE 带回 SAS（重点）

9.1 Apply 后面的 Copy 按钮：读取当前编辑器文本，验证后复制 SAS expression，不自动 Apply。
9.2 Edit 菜单的 Copy SAS WHERE Expression、Copy SAS WHERE Statement、Copy Viewer WHERE。
9.3 按钮文本/菜单名、复制来源、`where` 前缀与分号的差异对照表。
9.4 RE 与 NOT RE 自动渲染为 canonical PRXMATCH 的正反例。
9.5 组合条件、字符函数、引号与括号在 SAS 复制中的表现。
9.6 无效草稿、空条件、按钮禁用及 clipboard-only 行为。
9.7 将条件粘贴回 SAS 的注意事项：数据变量、源数据版本与编码环境；复制不等于运行 SAS。

### 第 10 章：比较选中的行

10.1 Ctrl 选择多行与 Compare Selected Rows。
10.2 差异变量列表、表格高亮、定位与复制。
10.3 Clear Row Comparison、切换 Tab、改变 WHERE/排序和 Reload 后的失效规则。
10.4 与 Dataset Compare 的选择场景区别。

### 第 11 章：Dataset Compare

11.1 Main/QC 选择与 Browse，完整缓存前提；输入 Tab 的 WHERE、隐藏列、排序不限制比较范围。
11.2 Group、Match、Key 三类变量的不同职责。
11.3 推荐 Group、Weight、Tolerance、Match threshold、Ambiguity margin 的含义与小型示例。
11.4 Compare 操作、进度、分组过大等提示与错误处理。
11.5 Different、Main only、QC only、Unmatched、Ambiguous 状态及 Main/QC 行对。
11.6 差异高亮、单边变量、来源记录定位和 Advanced details。
11.7 对 Compare Result 再做 WHERE/列筛选、排序、复制和导出；过滤结果不会重跑匹配。
11.8 关闭源/结果 Tab、Reload 限制和临时结果生命周期。
11.9 方法边界：结果不是对 SAS PROC COMPARE 的全功能等价声明。

### 第 12 章：Merge Datasets

12.1 Left/Right 来源与完整缓存前提；输入 Tab 的 WHERE 不限制合并范围。
12.2 BY 变量、复合键、类型一致性和 missing key 不匹配。
12.3 Left、Right、Inner、Full Join 的合成数据对照。
12.4 重复键、many-to-many 提示和确认后的记录扩增。
12.5 重名列后缀、Sort by 的添加/方向/顺序/删除。
12.6 `_MERGE_STATUS` 与左右来源行标识的读法。
12.7 对 Merge Result 使用 WHERE、列筛选、排序、复制、导出和后续 Merge。
12.8 来源/结果关闭与 Reload 限制；与 SAS DATA step MERGE 的区别。

### 第 13 章：复制、导出与 Metadata

13.1 表格 Copy 与 WHERE Copy 的区别。
13.2 Export CSV：已应用筛选、可见列、排序、编码与特殊字符。
13.3 Export Excel：Data、Metadata、Export Info、显示值/日期、手工/比较高亮及行列限制。
13.4 Export Metadata 与 Export Workspace Metadata 的范围、工作表和区别。
13.5 Compare/Merge 内部追踪列的导出规则；按输出类型核验，避免以 CSV 行为推断 Excel。
13.6 未 Apply 草稿不改变已应用视图的导出；输入权限、目标文件被占用、大导出提示和失败后的处理。

### 第 14 章：设置、临时文件与只读使用

14.1 通用视图设置及 session 状态。
14.2 Windows 设置、History、Favorites、临时目录的位置及用途。
14.3 原始文件更新/被 SAS 重建时，旧 Tab、Reload 和临时结果的关系。
14.4 关闭 Tab、退出和异常退出后的临时清理。
14.5 Workspace 收藏不等于完整工作会话保存；敏感数据导出和共享注意事项。

### 第 15 章：常见问题与排错

15.1 为什么 Apply、排序、导出或 Compare/Merge 暂时不可用。
15.2 为什么搜索没有减少记录数，隐藏列没有排除记录。
15.3 为什么更改 WHERE 文本后结果/导出仍是旧范围。
15.4 为什么 Regex 不匹配：大小写、substring/whole-value、空格、换行、转义、unsupported/timeout。
15.5 为什么字符函数参数或日期 literal 被拒绝。
15.6 为什么 Compare/Merge 包含输入 Tab 已经筛掉的记录。
15.7 为什么中文/日文显示异常，编码切换如何核对和恢复。
15.8 网络路径、源文件缺失、输出文件被占用、空结果和 Excel 限制。
15.9 提交问题所需信息：应用版本、操作步骤、错误文本、脱敏合成示例和截图。

### 第 16 章：完整操作练习

16.1 ADSL：安全集筛选、选择变量、导出 Metadata。
16.2 ADLB：参数 + 访视 + 非缺失值筛选、函数处理与导出。
16.3 ADAE：Regex 查找、NOT RE、修改条件与 Copy 到 SAS。
16.4 Main/QC：比较、解释差异、定位来源、结果再筛选与导出。
16.5 两个数据集：合并、解释状态、结果再筛选与导出。
16.6 每个练习提供输入数据、操作、预期命中行/输出和恢复初始状态的方法。

### 附录

A. 菜单、按钮与快捷键速查（按 Windows 实际映射核验）。
B. WHERE 运算符与函数签名速查。
C. Regex 独立速查：Viewer/SAS 三列对照及支持边界。
D. 各操作数据范围矩阵：当前视图、完整源缓存、Compare/Merge 结果。
E. 文件类型、临时结果类型、状态术语及中英文 UI 名称表。
F. 指南版本、截图环境、已验证行为与适用限制。

## 三、覆盖来源与正文核验清单

| 文档范围 | 主要实现证据 | 相关核验依据 |
| --- | --- | --- |
| 主界面菜单与数据集入口 | `ui/main_window.py`、`ui/dataset_tab.py` | UI、数据集打开与生命周期测试 |
| 打开、缓存、关闭和 Reload | `sas_reader.py`、`xpt_reader.py`、`data_store.py`、`temp_manager.py`、`ui/dataset_tab.py` | Reader、DataStore、UI、生命周期测试 |
| Workspace、Favorites、metadata | `workspace/`、`controllers/workspace_controller.py`、`ui/workspace_panel.py`、`workspace_metadata_exporter.py` | `tests/test_workspace.py`、`tests/test_workspace_metadata_exporter.py` |
| 浏览、变量、搜索、显示编码、行比较 | `ui/variables_panel.py`、`ui/copy_table.py`、`ui/row_comparison_panel.py`、`table_model.py`、`sas_value_formatter.py` | UI、DataStore、发行包功能范围和日期格式测试 |
| WHERE、列筛选、历史和 Copy | `where_parser.py`、`filter_engine.py`、`column_filters.py`、`filter_history.py`、`ui/column_filter_dialog.py`、`codegen/sas/filter_renderer.py` | WHERE、column filter、History、renderer、Copy UI 测试 |
| 字符函数 | `sas_where_functions.py`、`filter_engine.py` | `tests/test_sas_where_functions.py`、独立 SAS function validation 记录 |
| Regex 与 Help | `prx_compat.py`、`ui/regex_help_content.py`、`ui/regex_help_panel.py` | PRX/Help/reader fixture 测试及实际 SAS differential 记录；验证范围按版本/编码说明 |
| Compare | `compare_engine/`、`ui/dataset_compare_panel.py`、MainWindow Compare 流程 | `tests/test_dataset_compare.py`、发行包功能范围测试 |
| Merge | `merge_datasets/`、`ui/dataset_merge_panel.py`、MainWindow Merge 流程 | `tests/test_merge_datasets.py`、发行包功能范围测试 |
| 导出 | `csv_exporter.py`、`excel_exporter.py`、MainWindow export 流程 | `tests/test_data_store_export.py`、`tests/test_excel_exporter.py`、`tests/test_excel_export_ui.py` |

代码路径均相对于 `clinical_data_viewer/`，以 `tests/` 开头的除外。项目目录和各模块职责已结合 `docs/index.md`、中英文 README 及当前入口盘点；正文只取已确认功能范围内的实现。此表中的真实源码路径用于编写核验，不作为用户指南中的发行版介绍。

### 当前 WHERE 实现清单（作为目录覆盖基线）

以下是从源码盘点得到的覆盖基线。正文按此清单介绍当前能力，并注明需要继续核验的执行与 SAS 复制边界。

| 已实现类别 | 当前支持写法与必须解释的限制 |
| --- | --- |
| 输入形式 | 单条条件表达式、`WHERE expression`、`WHERE expression;`；不支持输入多条 SAS 语句 |
| 基础比较 | `=`、`!=`、`^=`、`~=`、`<>`、`>`、`>=`、`<`、`<=`；mnemonic `EQ/NE/GT/GE/LT/LE` |
| 前缀比较 | 字符比较运算符后加 `:`，例如 `=:`、`EQ:`；字符值/表达式才可用，不能用空字符串前缀 |
| 比较对象 | 变量与常量、同类型变量之间、受支持函数结果之间的比较；不自动将字符数值与 numeric 混用 |
| 候选值 | `IN (...)`、`NOT IN (...)`；当前列表项是 literal，不能描述成子查询或变量列表 |
| 范围 | `BETWEEN ... AND ...`、`NOT BETWEEN ... AND ...` |
| 包含 | `CONTAINS`、`?` 及 `NOT CONTAINS`、`NOT ?` |
| 通配匹配 | `LIKE`、`NOT LIKE`；变量左侧可用单字符 `ESCAPE`，函数左侧当前不解析 `ESCAPE`，正文须分清 |
| 缺失判断 | `MISSING(variable)`、`NOT MISSING(variable)`、`IS MISSING`、`IS NOT MISSING`、`IS NULL`、`IS NOT NULL`；必须根据实际缓存/执行语义解释，不能默认空格或 SAS 特殊数值缺失 literal 都受支持 |
| 逻辑组合 | `AND`/`&`、`OR`/单个竖线或 `!`、`NOT`/`^`/`~`、括号；NOT → AND → OR 的优先级 |
| 常量 | 单/双引号字符、数值（含符号/科学计数法）、metadata 校验的 `d/dt/t` 时间 literal；普通字符串与 Regex pattern 的转义分别说明 |
| 函数调用 | 下表 10 个已注册函数、合法嵌套及 permitted omitted positional argument；并非任意 SAS function |
| 函数谓词 | 函数结果可以参与支持的比较、IN、BETWEEN、LIKE、CONTAINS；只有 INDEX/FIND/PRXMATCH 当前支持特定无显式比较的搜索谓词写法，不能泛化到全部 numeric function |
| Regex | `variable RE 'pattern'`、`variable NOT RE 'pattern'` 和 literal PRXMATCH；独立第 6 章介绍 |
| 明确边界 | 不把 DATA step、PROC SQL、算术表达式、字符串连接或动态 PRX pattern 当作 WHERE 编辑器已实现语法 |

| 函数/特殊谓词 | 实际签名范围 | 指南需解释的用法与关键限制 |
| --- | --- | --- |
| UPCASE | `UPCASE(source)` | 字符 → 字符；转换后比较，例如 `UPCASE(AETERM) = 'PAIN'` |
| LOWCASE | `LOWCASE(source)` | 字符 → 字符；例如 `LOWCASE(AETERM) = 'pain'` |
| INDEX | `INDEX(source, substring)` | 字符查找 → numeric；`> 0` 与 `= 0`，以及直接作搜索谓词 |
| FIND | `FIND(source, substring)` | 当前只有两个字符参数；不介绍 SAS 的 start position/modifier 扩展 |
| STRIP | `STRIP(source)` | 字符 → 字符；去除首尾普通空格，区别于删除所有 whitespace |
| SUBSTR | `SUBSTR(source, start[, length])` | 字符 → 字符；start/length 为正整数，length 可以不提供或省略；解释越界 |
| SCAN | `SCAN(source, n[, charlist[, modifiers]])` | 字符 → 字符；n 是非零整数，正/负取词；modifier 子集 `m/q/r/i/k/s` |
| COUNTW | `COUNTW(source[, charlist[, modifiers]])` | 字符 → numeric；共享 SCAN 的词定义及 `m/q/r/i/k/s` 子集；通常需与数值比较 |
| COMPRESS | `COMPRESS(source[, characters[, modifiers]])` | 字符 → 字符；modifier 子集 `k/d/a/s/i`，重点解释 `COMPRESS(VALUE,,'kd')` |
| PRXMATCH | `PRXMATCH('literal PRX pattern', character_variable)` | numeric 匹配结果；来源当前必须为变量，pattern 必须 literal；当前比较限制为与零的 `= / != / >` 检查，非任意 position 比较；细节见独立 Regex 章 |
| MISSING（特殊谓词） | `MISSING(variable)` | 布尔缺失判断；不在上述 10 个 FUNCTION_SPECS 中，参数须为变量；详见第 4 章 |

函数 modifier 必须按当前 validator 支持集合编写，重复或未知 modifier 的错误也要说明。函数用法要给完整筛选条件，不能只列一个函数名或孤立调用。正式正文中用法示例还须展示输入值和预期结果。

## 四、批准后的编写顺序与验收标准

1. 用户批准本目录；如需调整章节，只改本框架，不提前写正文。
2. 先写第 4–9 章及附录 B/C/D，以当前 parser/runtime/renderer 检查示例与筛选作用域。
3. 再写界面、Workspace、显示与行比较。
4. 写 Compare/Merge 和导出，逐一核实输入筛选与结果筛选的差异。
5. 最后补生命周期、排错、完整练习和索引链接。
6. 正文阶段复核每个 UI 名称、快捷键、Copy 来源、导出范围；需要截图时记录实际环境。

- [x] 本目录获得用户批准。
- [x] 已确认范围内的实际可用入口有对应章节；指南统一使用 SASDataViewer 名称，不包含发行版对照。
- [x] WHERE/筛选为重点，Regex 独立成章，函数与列筛选分别解释。
- [x] 当前实现清单中的语句/运算符/别名、10 个注册函数及特殊 MISSING 谓词均有对应的实际用法、类型/参数限制和完整示例；未实现的 SAS 能力未混入支持列表。
- [x] 完整可复制示例已通过当前 parser/validator；Regex 正反例以独立预期值核验。
- [x] Copy 按钮的草稿来源与菜单的已应用来源、expression/statement 差异准确。
- [x] Compare/Merge 使用完整缓存、结果再筛选、导出使用已应用视图的边界清楚。
- [x] 空白、missing、类型、encoding 和 Regex 兼容范围不超出已有证据。
- [ ] Windows 截图、快捷键及包实际操作仅在真实核验后标记完成。
- [x] 新文档登记到 `docs/index.md`；链接、目录覆盖和 `git diff --check` 通过。

目录阶段仅核对结构、源码依据与链接。正文已按此框架编写；本次未修改生产代码或新增测试，运行了适用的现有回归。Windows 实机截图、发布包操作和真实 SAS 执行仍待独立核验。若发现代码、旧 README 和用户合同冲突，应在对应章节记录并明确说明当前行为。

[2026-12-28 GPT-6 high] 正文完成记录：`docs/viewer-user-guide.md` 已包含 16 章及附录 A–F。61 个不同的内联完整 Viewer WHERE 表达式通过现有 parser/compiler，9 组 Regex 教学值通过现有 matcher，4 组 Viewer/SAS 对照与 renderer 相符；相关现有回归 127 + 19 项通过。未重新运行 Windows 发布包或真实 SAS runtime，故不将其标记为已验收。
