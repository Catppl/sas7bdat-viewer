# SASDataViewer Core 纯净发行版实施计划

[2026-12-22 gpt-6.1-sol high] 状态：计划 / 未实施，供 review。检查基线：`3fd5b73`。

## 1. 目标

新增可独立分发的 Windows x64 Core 包，保留 SAS 数据浏览、全部 WHERE 能力、Dataset Compare、Merge Datasets 和行比较，移除 Table Builder、Listing Generator、Table Shell Gallery、表格代码生成及全部 sidecar。

同一仓库继续维护现有 Base/P21 包，不删除其源码和功能。Core 的“去掉”同时指界面无入口、运行时无相关模块加载、发行包无相关实现与资源；不能只隐藏菜单。

用户已明确：保留 Compare、Merge、行比较；不保留右键数值列的 `PROC MEANS (Simple)`；WHERE 相关功能全部保留。

## 2. 当前行为与检查证据

| 当前位置 | 直接检查到的行为 | 对 Core 的影响 |
| --- | --- | --- |
| `run.py` → `app.py` | app 顶层直接 import MainWindow，早于 `main()` 调用 | 入口传参前必须先消除 app 的完整 UI eager import |
| `ui/copy_table.py` | `_show_context_menu()` 无条件创建统计、Settings、Builder drilldown；`allowProcMeans` 只控制 enabled | Core 必须从构造阶段阻止创建，不能只禁用 |
| `SASDataViewer.spec` | 打包 `run.py`，收集 pandas、pyreadstat、regex、XlsxWriter、statsmodels，以及 SAS/R templates 和 shells | 当前 spec 不能直接产出纯净包 |
| `scripts/build_windows.ps1` | 构建 Base，可选 stage P21；Base 无 sidecar payload | Base 仍包含全部 Builder，不等于 Core |
| `scripts/build_windows_all.ps1`、Windows workflow | 构建、校验、发布 Base/P21；workflow 当前由 main push 触发 | Core 应有独立产物，保持现有触发策略 |
| `ui/main_window.py` | 顶层导入 AnalysisController/AnalysisPanel/P21 adapters，构造全部分析 UI；reload/close/sync 路径调用 analysis controller | 需要构造、导入和生命周期边界 |
| `ui/analysis_panel.py` | 同时构造简单统计、所有 Builder、Listing 和行比较页 | 行比较需脱离 Builder 导入链 |
| `controllers/__init__.py` | 导出 WorkspaceController 时也导入 AnalysisController | 仅保留 Workspace 仍可能加载 Builder |
| `codegen/__init__.py`、`codegen/sas/__init__.py` | 包初始化导入多种 configuration/generator | 导入 `codegen.sas.filter_renderer` 会连带加载表格代码 |
| `ui/main_window.py`、`ui/regex_help_panel.py` | 使用共享 SAS filter renderer 做 WHERE 转换和帮助对照 | Core 必须保留该 renderer 并隔离包初始化副作用 |
| `statistics.py`、`compare_engine/matcher.py` | 分别使用 scipy.stats 与 scipy.optimize | 去掉简单统计不代表可以删 SciPy，Compare 仍需要它 |
| `ui/settings_dialog.py` | 当前 Settings 面板内容为 PROC MEANS 统计设置 | Core 去掉该入口；通用 AppSettings 仍保留 |

以上属于源码检查，不代表已完成 Core 构建或依赖裁剪验证。

## 3. 范围与非范围

### 3.1 功能清单

| 功能 | Core 合同 |
| --- | --- |
| SAS7BDAT / XPT 只读打开、多文件、多 Tab、重载 | 保留 |
| Workspace / Folder、收藏、metadata、变量查找和选择 | 保留 |
| 分页、排序、查找、跳行、复制、手工高亮 | 保留 |
| SAS 日期时间显示、encoding/display override | 保留现有语义 |
| WHERE editor 全部功能 | 保留，详见第 6 节 |
| CSV / Excel / metadata 导出 | 保留过滤、排序、显示列和现有 metadata/highlight 合同 |
| Dataset Compare | 保留当前选择、匹配、差异、结果、定位和导出流程 |
| Merge Datasets | 保留当前连接、结果 Tab、来源保留和生命周期 |
| 行比较 | 保留选择行、结果、差异高亮、变量定位和清除 |
| `PROC MEANS (Simple)` | 去掉菜单入口、运行路径、结果页及其专用设置 |
| 全部 Table Builder | 去掉所有变体，包括 AE Worst Grade、横/纵 PROC MEANS、Baseline、Change、Shift、Rule-Based、Categorical、Efficacy |
| Listing Generator / Table Shell Gallery | 去掉 |
| Builder 配置打开、Long Result、cell drilldown、SAS/R 表格代码生成 | 去掉对应入口和实现；不改变 Base/P21 |
| P21 和其他 sidecar | 不打包、不发现、不加载、不启动 |

不修改统计计算、Compare/Merge 业务逻辑、WHERE/Regex V1、持久化 artifact contract 或源文件。不给 Core 新增分析功能，不全仓库重构，不 fork 第二套 Viewer。

## 4. 现有架构与目标数据流

保留现有 UI → Controller/Worker → Reader/DataStore/Compare/Merge → SQLite → DatasetTab 分层。

```text
固定发行版入口：Core
    ↓
MainWindow + Viewer/Workspace/行比较 UI
    ├── Reader → 临时 SQLite → 分页 DatasetTab
    ├── WHERE parser / AST / functions / Regex → shared SQLite execution
    ├── shared SAS filter renderer → Copy / Regex Help
    ├── Dataset Compare / Merge → 结果 Tab
    └── CSV / Excel / metadata export
```

AppSettings、History、Workspace Favorites、TempManager、Worker 和 DatasetHandle 继续由原有组件管理。后台操作、取消和结果过期保护继续复用现有路径。

## 5. 设计方案

### 5.1 固定发行版与能力边界

新增小型 `clinical_data_viewer/edition.py`（拟定位置），仅描述发行版能力，供入口、UI 和构建校验共享。Core 配置固定 `table_builders=False`、`simple_statistics=False`、`sidecars=False`，Compare/Merge/行比较/WHERE 全部开启。

现有 Base/P21 的默认行为保持兼容；P21 是否安装仍遵守其既有 manifest 合同。源码 `run.py` 默认行为不变。新增薄入口 `run_core.py`（拟定）选择 Core，再调用现有 app 启动流程，不复制 MainWindow 或 app。

冻结包不能通过普通 Settings、环境变量或 CLI 开关切换到完整版本。Core 必须在任何 P21 discovery、分析 import 或 UI 创建前确定能力，不能依靠运行后删控件。

### 5.1.1 Bootstrap 顺序与不可变 composition input

[2026-12-22 gpt-6.1-sol high] Review 补强：原计划的薄入口描述不足以解决
`app.py` 顶层 `from .ui.main_window import MainWindow`。先让 app import
保持 edition-neutral：移除该顶层运行时 import，相关类型仅在 TYPE_CHECKING
下引用。共享 app factory / `main` 接收明确 capability，在内部选定组合后再
lazy import 已隔离的 MainWindow；不 fork app 或 MainWindow。

```text
run_core.py import 安全的 immutable Core capability
    → import edition-neutral app/bootstrap（不导入 MainWindow 完整依赖图）
    → 调用共享 application factory，显式传入 Core capability
    → lazy import 已隔离的 MainWindow
    → MainWindow(capabilities=Core) → child UI 同一 capability
```

`edition.py` 使用 enum + frozen dataclass（所有字段均为不可变值），作为
application composition input 逐层传递，不设置可变的 `CURRENT_EDITION`
或其他 module-global feature state，不在运行中切换。Core 入口固定传入 Core；
旧 `run.py → main()` 的默认完整组合保持兼容。不可变常量可以共享，不能通过
修改默认对象让测试顺序影响后续窗口。P21 discovery 只发生在允许 sidecars 的
组合中。应用和 UI 的父包初始化同样纳入安全 import 检查。

独立进程分三个时间点验证：import Core bootstrap 后、factory 导入 UI 但创建
MainWindow 前、MainWindow 构造后。三个点均不得有 removed implementation；
第一个点还必须没有 MainWindow 的完整依赖图。另用独立受控测试在同一进程中
按 Base→Core 和 Core→Base 创建窗口，验证各实例 capability、actions 和路由
不相互污染；这种测试不以全局 sys.modules 无 Base 模块作为隔离判据。

### 5.2 导入边界

1. `controllers/__init__.py` 改为无 eager analysis import 的导出方式；Workspace 可独立导入，保留旧导入接口。
2. MainWindow 中 Builder/AnalysisController 和 P21 具体类型的运行时导入放到获准的组合入口。纯类型引用采用不引发运行时加载的方式。
3. `codegen`、`codegen.sas` 包初始化避免 eager 导入表格实现，保留现有公开 generator/configuration 导入接口的兼容性，可使用明确名称的 lazy export。
4. Core 继续使用同一 `codegen/sas/filter_renderer.py`。不复制 renderer，不用字符串替换重写 RE，不扩大 Regex 支持范围。
5. 分支中的局部 import 仍可能被冻结分析收集；Core spec 必须显式排除移除模块，并用构建分析和真实包 smoke 验证。

Python lazy exports 只解决运行时加载，不能推断 PyInstaller 收集结果。Base/P21
既有 `from clinical_data_viewer.codegen ...` 和 `codegen.sas` 的 public imports
须逐项回归；shared renderer 的直接 import 不得触发表格 generator graph。

同时移除 Core 启动链对 `statistics.calculate_statistics` 的顶层导入；简单统计相关函数仅由完整模式入口加载。不能仅移除右键菜单而继续携带简单统计实现。

### 5.3 行比较与 AnalysisPanel

将行比较页及其显示/清除/定位/复制代码提取成不依赖 Builder 的共享组件，拟放 `ui/row_comparison_panel.py`。完整 AnalysisPanel 组合该组件；Core 只创建行比较 dock，不构造 AnalysisPanel 或 AnalysisController。

核心行比较结果仍由现有 DataStore 计算，保留源 Tab 所有权、排序/过滤后的高亮失效、关闭源 Tab 后清理等行为。避免复制行比较算法。

Core 不创建统计页或 PROC MEANS SettingsDialog；AppSettings 中既有统计字段可以继续读写保留，避免打开 Core 后破坏完整版本设置。

### 5.3.1 Row Comparison 的精确保留边界

拆分对象仅为 presentation/component。当前计算由 MainWindow 调用
`DataStore.compare_view_rows()`，不属于待重写的 AnalysisController 算法。
Base 的 AnalysisPanel 和 Core dock 组合同一个 RowComparisonPanel，共享渲染实现。
验收逐项保留：selection → result → highlight、`_comparison_owner`、filter/reload
后的 positional highlight invalidation、sort 后 highlight invalidation、source
tab close cleanup、locate variable、copy/clear，以及迟到 Worker 的 generation /
current-tab guard。Excel export view 中 `comparison_rows` / `comparison_columns`
等高亮 metadata 继续沿既有路径传递，不因移除 AnalysisPanel 丢失。

### 5.4 MainWindow 生命周期

逐项核对 `_sync_active_tab`、数据源列表刷新、DatasetTab 信号连接、filter invalidation、reload success/failure、close、延迟 Worker 回调和退出路径。

Builder 专属刷新/信号/drilldown/来源保留仅在完整模式注册；共享生命周期对可选 analysis controller 做显式存在判断。禁止用广泛 `except AttributeError/ImportError` 掩盖遗漏，也不为 Core 创建假的 Builder controller。

Compare/Merge 自己的输入锁、retained directories、延迟删除、结果来源和后台任务不被 Builder 分支一起跳过。Core 启动时不扫描 P21 manifest，即使用户目录附近有旧 sidecar 文件也忽略。

### 5.4.1 实际生命周期审计清单

实施必须逐项处理当前调用热点，并为 Core 路径明确归属：

* `reload_current()` 的 `analysis_controller.tab_reload_blocker`。
* `source_reload_started` / `source_reload_completed` / `source_reload_failed`。
* `close_tab()` 的 `tab_close_blocker`、`take_result_release_paths`。
* `_sync_active_tab` 及 Builder source/population refresh。
* `_analysis_invalidated` 中的统计过期标记与保留的行比较高亮失效。
* `_statistics_owner` / `_last_statistics_request` 关闭、重载、设置及重算分支。
* Builder retained-result release、延迟删除与退出清理。

在 application composition 和少数明确生命周期分支中隔离 removed-analysis
调用；禁止到处添加 broad `hasattr()`、捕获 AttributeError 或安装 fake/no-op
controller。Compare/Merge 的 blocker、retention、Worker 和行比较的 ownership
独立执行，不得放入“有 AnalysisController 才执行”的总分支。

### 5.4.2 Simple statistics 完整切片

Core 不导入 `clinical_data_viewer.statistics` 或 `ui.settings_dialog`，不构造
SettingsDialog、statistics page 或计算/重算路由，不创建其 QAction/context
action。`_statistics_owner`、`_last_statistics_request` 及其 invalidate/recalculate/
cleanup 逻辑仅属于完整模式的统计组合。通用 AppSettings 继续兼容旧 PROC MEANS
字段，Core 保存通用设置时须原样保留这些值，不清除、不重置、不据此导入统计模块。

### 5.5 依赖与构建产物

新增独立 `SASDataViewerCore.spec`、`scripts/build_windows_core.ps1`，继续用 onedir。拟定产物：

```text
dist/SASDataViewer-Core/SASDataViewer.exe
dist/SASDataViewer-Core-Windows-x64.zip
```

保持 exe 文件名以兼容既有外部路径配置，目录/ZIP/About 区分 Core。`--workspace`、文件启动和文件关联继续遵守现有合同。

使用独立 Core 构建环境和 `requirements-core.txt` / `requirements-build-core.txt`（拟定）。保留 PySide6、pyreadstat、pandas、regex、XlsxWriter 和 SciPy；Compare 的 SciPy optimize 必须有实际依赖闭包和执行证据。移除 Jinja2、statsmodels 前，用 Core 全部保留功能的 import/执行检查确认没有依赖。

不硬性承诺包大小或固定百分比缩减；记录压缩前后大小、构建依赖版本和 import inventory。不得手工删除 DLL 来达到目标体积。

Core 排除全部 Builder 领域模块、AnalysisController、完整 AnalysisPanel、Builder UI、Listing、Table artifacts、shell assets、SAS/R 表格 templates/generators 和 P21 集成。`codegen.sas.filter_renderer` 与其父包保留。共享 domain 字段或低层工具若仍被核心使用，不为了名称整包删掉。

在现有 generic bundle verifier 增加 Core 专属校验模式；不把 Core verifier 绑定到必须导入 P21 协议的脚本。同时检查目录、ZIP、冻结模块清单/内部归档，不能只看文件夹不存在。

独立 staging/work/dist 路径避免 Base/P21 → Core 的残留。只在 Core 输出成功校验后发布 ZIP；失败不覆盖既有完整包或前一份成功 Core ZIP。

### 5.6 CI 交付

新增 Core 构建 workflow，复用现有 Windows runner/构建约定，产生 Core ZIP、checksum 和验证报告。Core workflow 与 Base/P21 使用相同的 `main` push 触发边界，同时保留 `workflow_dispatch` 供重跑或单独验证；Core 仍只交付独立 Actions artifact，不加入 Base/P21 的自动 release/tag 版本策略。后续是否加入 Core 自动 release 属于独立批准事项。

## 6. UI 与 WHERE 保留合同

保留现有主窗口、工具栏、Variables/Folder、DatasetTab、状态栏及紧凑风格。标题/About 标识 `SASDataViewer Core`。Tools 保留 Compare/Merge；行比较从原有选择行入口启动，结果 dock 只包含行比较。移除 Builder/Gallery/Listing/统计/P21 和所有结果专属菜单、右键项、快捷键、信号入口，清理空菜单分隔线。

### 6.1 按 capability 创建 actions 和 child UI

MainWindow `_create_actions()` 按能力构造：Core 根本不创建 Builder、Long
Result、Gallery、Listing、统计 Settings、P21 QAction；对应 menu/toolbar/
shortcut/signal binding 也不注册，不允许“创建全部再 hide/disable”。不创建完整
AnalysisController 或 dummy controller。Base/P21 的现有 action object names、
快捷键和行为保持兼容。

capability 由 MainWindow → 每个 DatasetTab → CopyTableView 显式传递（包括
新开、Compare/Merge 结果和 reload 后的 Tab）。实际存在两条右键入口：
`DatasetTab` 的列菜单和 `CopyTableView._show_context_menu()` 的单元格菜单；
二者都必须在创建 QAction 前判断能力。Core 不创建 `PROC MEANS (Simple)`、
其 `Settings…` 或 Builder-result `Drill Down to Source Rows` action；当前
`allowProcMeans` 仅控制 enabled，不足以满足此合同。

Copy、Row Comparison、Select Row、manual highlight 等既有功能继续存在。
DatasetTab/CopyTableView 的 `proc_means_requested`、`settings_requested`、各
Builder drilldown Signal 声明可以为 Base 兼容而保留，但 Core 不注册对应
可触发路由，double-click/header drilldown 也按能力隔离。Signal 声明不应引入
removed implementation。UI 测试必须实际打开这两类菜单检查 action 不存在，
不能只检查其 enabled/visible 状态。

WHERE 全部保留：

* 编辑、行号、高亮、Ctrl+Enter、Apply、Clear、History、错误位置及详细错误。
* 已有 Boolean/比较/IN/LIKE/missing/date-time literal/filter AST 语义。
* UPCASE、LOWCASE、INDEX、FIND、PRXMATCH、STRIP、COMPRESS、SCAN、SUBSTR、COUNTW 等当前已支持函数、nested/omitted arguments。
* RE / NOT RE、literal PRXMATCH、V1 validator、query deadline、per-match timeout、cancellation 和 SQLite 注册入口。
* RE 帮助按钮、四 Tab、双语、展开/收起、Copy 和单一 session panel 行为。
* WHERE 区的 Copy 及 Edit 菜单中的 SAS expression / SAS statement / Viewer WHERE 复制；继续通过 parser/AST/shared renderer。
* 列过滤、distinct candidates、与手写 WHERE 的组合、过滤 history、dirty/applied state。
* Viewer、Compare、Merge、导出中的现有过滤规则、effective display encoding，以及现有只读 materialized provenance 机制（若核心路径使用）。

打开 Help 或 Copy 不启动查询；出错保留上一次有效过滤结果。Core 数据缓存未完成、任务运行、取消、失败、空结果和过期回调的现有 UI 状态继续有效。

## 7. 数据、状态与兼容性

Core edition 是构建/启动选择，不写入 Builder config 或改变 DatasetHandle。保留用户 Settings、History 和 Favorites 格式，忽略不适用字段而不清除它们；不迁移或删除旧表格 artifact、sidecar 数据和外部配置文件。

纯净包不提供 Builder artifact 的计算/重放入口。Base/P21 继续读取原合同。Core 和其他版不应解压覆盖到同一目录，发行说明明确使用独立目录。

窗口标题/About 的 edition 标识不改变 application organization、用户数据目录、
History 或 Favorites 路径。旧 Builder 设置/artifact 不触发任何 Builder 加载，
Core 不重写这些字段或文件，随后 Base 仍能读取原数据。Windows association
沿用“当前注册 executable path”合同：同名 `SASDataViewer.exe` 从独立目录注册，
以实际注册路径决定启动哪个版本，不新增第二套关联协议或自动相互抢占注册。

## 8. 异常和边界

| 情况 | 预期 |
| --- | --- |
| Core 不带 Builder/P21 模块启动 | 正常打开，无 ImportError、缺失资源对话框 |
| 旧设置引用统计/分析状态 | 继续加载通用配置，无空 dock、无强制加载 |
| 旧 sidecar manifest 出现在旁边 | Core 不发现、不解析、不启动 |
| 直接调用已移除 UI route | 明确的能力拒绝，无隐式 import；正常界面无该入口 |
| 缺少必要 reader/regex/SciPy 依赖 | 构建或 smoke 明确失败，不能发布半功能包 |
| Merge/Compare 后过滤、导出、重载、关闭源 | 保留现有来源锁定、retention 和 cleanup |
| UNC/中文/空格/只读源目录/无 Python Windows | 使用实际 Core 包验证，不写源数据 |
| 源码测试与冻结包的模块收集不同 | 冻结归档和真实包测试作为独立门槛 |

## 9. 预计影响文件

* 组合入口：`app.py`、`ui/main_window.py`、`controllers/__init__.py`；拟新增 edition 模块、Core 薄入口。
* UI 组合：`ui/analysis_panel.py`、拟新增 row comparison 组件；`ui/dataset_tab.py` 和 `ui/copy_table.py` 的 capability 传递、右键入口和信号注册。
* 导入：`codegen/__init__.py`、`codegen/sas/__init__.py`；renderer 本身无语义改动。
* 构建：新 Core spec/requirements/build script/workflow；`scripts/verify_windows_bundle.py` 的 Core 校验。
* 文档：双语 README 增加版本矩阵、独立目录说明，`docs/windows-acceptance.md` 增加 Core 清单；维护本计划、decisions、updates，必要时更新 AGENTS 的发行版说明。
* 测试：新增 Core edition/import/UI/package tests，复用现有 WHERE、Compare、Merge、Workspace、Reader、Export、Settings 与行比较测试；现有完整版本测试继续保留。

## 10. 测试策略

### 10.1 两层独立隔离合同

**A — source/runtime import isolation**：在干净 Python subprocess 中执行
第 5.1.1 节三段 bootstrap/构造检查，并在保留工具实际操作后检查 `sys.modules`。
采用边界匹配的完整 module family（相等或 `name + '.'`），不使用宽泛包含词。
共同 deny 清单为下列 `clinical_data_viewer` 下的实现：

* `controllers.analysis_controller`、`controllers.analysis`、`ui.analysis_panel`。
* `ae_table`、`baseline_characteristics`、`categorical`、`change_from_baseline`、
  `efficacy_categorical`、`efficacy_continuous`、`proc_means`、`proc_means_vertical`、
  `rule_based`、`shift_table`、`listing`、`table_artifacts`。
* `ui` 中这些模块对应的具体 `*_builder`、`table_shell_gallery`，以及
  `statistics`、`ui.settings_dialog`、`shell_assets`。
* `integrations.p21`、`codegen.configuration`、`codegen.r`、`codegen.sas` 下各
  表格 `*_generator` 和 PROC MEANS 的 `generator`；第三方 P21 实现也禁止。

实施时将上述“对应”集合展开成固定精确清单并检查覆盖真实文件，不能泛禁
`codegen.*`、`*comparison*` 或 `*statistics*`。allow 清单明确保留 `codegen`、
`codegen.sas` 安全父包、`codegen.sas.filter_renderer`、domain、WHERE parser/AST/
functions/PRX、Workspace、DataStore、Compare、Merge 与 row comparison 组件及
真实必需依赖；SciPy 不属于被移除的 `clinical_data_viewer.statistics`。

**B — frozen-package isolation**：Core spec 显式 exclusions 使用同一准确模块
清单，独立核对 Analysis collected modules、PYZ 内部成员和实际 bundle/ZIP
resources。资源 deny 包括 SAS/R 表格 templates、shell assets、P21 manifest/
exe/runtime directory，以及移除实现。路径按目录边界和归档格式规范化后匹配。
allow shared renderer 及其必要依赖不能被整个 codegen 目录的粗略 deny 覆盖。

verifier negative fixtures 分别注入一个禁止模块（包括藏在 PYZ 的情况）和
一个禁止 resource，要求明确失败并报告名称；另有只含保留 renderer 的正例。
运行时未 import 不代表冻结包未 collect；dist 里没有 `.py` 文件也不代表 PYZ
没有实现。两层分别出具结果，互不替代。

### 自动化

1. 独立进程从 Core 入口启动，屏蔽 Builder/P21 模块导入；完成窗口构造和关闭，检查 `sys.modules` 无移除模块。不能在已导入完整 MainWindow/Builder 的测试进程中假装隔离成立。
2. 构造 Core 后所有 Builder/Listing/Gallery/P21/简单统计菜单、右键、快捷键均不可达；真实点击行比较、Compare、Merge 可用。
3. 对两份小型独立预期的 synthetic 数据：打开/过滤/排序/列过滤、Compare 差异、Merge 行数和值、行比较高亮、过滤失效、导出再读、关闭/reload cleanup。
4. WHERE/Regex Help 与 Copy 跑现有回归；Core 入口下实际执行字符函数、RE/NOT RE/PRXMATCH，检查 clipboard 是 canonical SAS，错误/取消不覆盖既有结果。
5. 对 settings/history/favorites 含旧分析字段进行兼容加载；关闭重开并验证不会破坏完整版本信息。
6. 构建校验故意混入 Builder、template、shell 或 P21 payload 时必须失败；单纯存在保留的 `codegen/sas/filter_renderer` 必须通过。分别检验目录、ZIP、冻结模块清单。
7. 全部现有 Base/Builder/P21 集成及包装测试继续通过，确认 lazy exports 保留现有公开导入 API 和 generator output。

重点复用 `test_where_filter.py`、`test_filter_transaction.py`、`test_sas_where_functions.py`、`test_regex_help_panel.py`、`test_analysis_and_column_filters.py`、`test_dataset_compare.py`、`test_merge_datasets.py`、`test_ui_smoke.py`、`test_settings.py`、Reader/Export/Workspace tests 和 `test_sidecar_isolation.py` / `test_packaging.py`。Core 新回归文件名在实施时确定。

## 11. 验证方法

每阶段先跑受影响 focused tests；提交前完成项目要求：全 Viewer unittest、sidecar isolation/packaging、Ruff、format、compileall、`git diff --check`。涉及 P21 自身代码时按 AGENTS 补齐 P21 suite。

Windows CI 必须在干净 Core 构建依赖环境生成冻结包，检查内部模块与资源、重开 ZIP、校验 checksum，并用冻结可执行程序运行可自动结束的 Core smoke（作为验证入口，不增加普通用户操作）。缺少依赖或能力不符时返回非零；报告只含版本、功能结果与模块清单，不含源数据内容。

Windows 11 无 Python 用户环境人工确认：双击、文件关联、`--workspace`、SAS7BDAT/XPT、中文路径、encoding、WHERE/函数/Regex、Help、Copy、列过滤、Compare、Merge、行比较、导出、取消/关闭及重新打开。记录 bundle SHA256，自动化/打包/人工结果分别标记。

## 12. 性能和可诊断性

记录同机同 fixture 的现版/Core 冷启动、包大小和基本内存；不以未经测量的缩减比例验收。保持大数据分页与 Worker，不引入启动时全量数据加载。

构建报告列 edition、commit、依赖版本、包/ZIP size、checksum、排除/包含模块及 smoke 结果。异常指出失败阶段和模块/资源路径。日志不记录患者值或内部未脱敏路径。

## 13. 风险与缓解

* 共享包初始化连带引入 Builder：先隔离 package exports，再作 Core imports deny 测试和冻结检查。
* 简单统计和行比较共用面板：只提取展示组件，保留行比较计算和 Base 行为回归。
* 错删 SciPy 导致 Compare 路径失败：保留 dependency，执行触发 `linear_sum_assignment` 的非平凡匹配 fixture。
* 省略 analysis controller 引发 reload/close 回调错误：覆盖完整生命周期与迟到 Worker；保留 Compare/Merge retention。
* 删除整个 codegen 破坏 Copy：保留 renderer，测试函数/Regex/日期 literal 转换。
* 旧构建残留或不同 edition 互相覆盖：独立环境、输出路径及发布前完整验证。

## 14. 分阶段实施与提交

1. **Phase 1 — Bootstrap 与可构造的隔离组合**：immutable capability、app lazy UI bootstrap、package lazy exports，以及 Core MainWindow 构造所必需的最小 action/child UI/lifecycle 分支与共享行比较组件边界。独立进程必须证明 bootstrap import 后、窗口创建前后均无 removed modules，Workspace/renderer 可独立使用，Base `run.py` 和 public imports 兼容。不能将窗口构造隔离拖到 Phase 2。独立 commit；必要时拆成小提交，但整个 Phase 1 gate 全部满足后才进入下一阶段。
2. **Phase 2 — UI 与生命周期全流程验收**：在 Phase 1 已可隔离构造的窗口上补齐真实 context menu/shortcut 行为、Compare/Merge/WHERE/行比较、reload/close/retention/export 回归。不得在此阶段重新开放被禁止的模块加载。独立 commit。
3. **Phase 3 — Core 打包与校验**：spec、requirements、build script、目录/ZIP/冻结归档校验、真实冻结 smoke。独立 commit。
4. **Phase 4 — Windows CI、回归与文档**：与 Base/P21 同步 `main` push 的 Core workflow（并保留手动 dispatch）、完整回归、README/验收文档、包证据。独立 commit。

每阶段验收后进入下一阶段。若实际共享依赖无法在这些小范围边界隔离，记录具体 import 链和最小计划修订，不借机重构全部 MainWindow。回退以独立 commit 为单位，不覆盖用户数据或完整版本产物。

## 15. 验收标准

- [ ] Core capability 在第一条 application import 链生效；bootstrap import、窗口创建前后分别通过独立进程的 deny 验证。
- [ ] capability 不可变且显式传递；同进程不同 edition 的窗口不受执行顺序影响。
- [ ] MainWindow、DatasetTab 和 CopyTableView 不创建 removed-feature actions 或绑定；实际菜单检查通过。
- [ ] Phase 1 已证明 Core 可隔离构造、Workspace/renderer 独立工作和 Base public imports 兼容。
- [ ] runtime deny 与冻结 PYZ/collected modules/resources deny 分别通过，禁止模块/资源注入负例分别失败。

- [ ] Core 无 sidecar、Builder、Listing、Gallery、表格代码生成、简单统计的 UI 入口、模块加载与发行资源。
- [ ] WHERE 全部既有功能保留，包括函数、Regex、Help、Copy、列过滤、History、超时和取消。
- [ ] Dataset Compare、Merge、行比较用独立 synthetic 预期验证通过，生命周期正确。
- [ ] 快速统计已移除，专用设置不出现，旧通用配置仍兼容。
- [ ] shared SAS renderer 保留，Core 不需要 Jinja2/表格 Generator 来完成 Copy 和帮助显示（以闭包测试证明）。
- [ ] 新 Core 包与现有 Base/P21 并存，后两者源码、功能、API 和构建回归通过。
- [ ] Core ZIP/目录/冻结模块检查、checksum 和 packaged smoke 通过。
- [ ] 全 Viewer、隔离和相关 generator 回归、Ruff、format、compileall、diff check 通过。
- [ ] Windows 实际 Core 构建通过，手工验收独立记录；未执行时保持 Pending。
- [ ] 更新了中英文版本说明、能力矩阵、下载包名和验收记录。

## Plan confidence

已直接检查 UI/Controller eager imports、AnalysisPanel 组合、shared filter renderer 的 parent-package 链、现有 spec/requirements/PowerShell/workflow、基础校验和相关回归入口。用户的保留/移除清单已在本次对话确认，没有业务范围阻塞。

实施时仍需证明：冻结依赖闭包、Jinja2/statsmodels 可移除、所有 Core 生命周期回调均已隔离、Windows 包实际体积和无 Python 机器运行结果。它们是实施与验收任务，当前不宣称已完成。

## Review refinement record — 2026-12-22

[2026-12-22 gpt-6.1-sol high] 基于 `53560b3` 重新检查 app、MainWindow、
CopyTableView、DatasetTab、AnalysisPanel 和 codegen/controller 包初始化，
补强 bootstrap、immutable capabilities、action composition、统计完整切片、
行比较 presentation、生命周期和双层 deny 验收，并调整 Phase 1 gate。
此前仅“薄入口传 core”不足的歧义已由第 5.1.1 节修正。

一致性结论：Core 必须在任何 P21 discovery、analysis import 或 removed-feature
UI 创建之前确定 edition/capabilities；通过 edition-neutral app import、factory
内 lazy UI import、实例 capability 传递和三段独立检查落实，而非依赖 main 调用
之后补救。当前没有需先由用户裁决的 implementation blocker；实际隔离与冻结
验证仍是待实施门槛。此次仅改规划文档，未运行 production/Windows 验收。

## Implementation progress — Phase 1 bootstrap increment — 2026-12-22

[2026-12-22 gpt-6.1-sol high] Implemented the first approved Phase 1 slice:

* `ViewerCapabilities` is a frozen, explicit composition input with separate
  Base and Core values; no mutable edition global was introduced.
* `clinical_data_viewer.app` is edition-neutral at import time and imports the
  UI graph only after the selected capabilities are known. `run_core.py` selects
  Core before constructing the window.
* `controllers`, `codegen`, and `codegen.sas` retain their public names through
  lazy exports, so Base imports remain compatible without pulling Builder
  modules into Core.
* `MainWindow`, `DatasetTab`, and `CopyTableView` receive capabilities
  explicitly. Core constructs only its allowed actions and both context-menu
  paths omit Simple PROC MEANS, Settings, and Builder drill-down actions.
* Row comparison presentation was extracted to `RowComparisonPanel`; Core has
  a dedicated result dock while `DataStore.compare_view_rows` remains the
  calculation owner.

Focused evidence: `tests.test_core_edition` passed 5 tests; the affected UI,
sidecar, Regex Help, SAS WHERE function, workspace, and app-argument tests also
passed. Ruff check, changed-file format check, compileall, and `git diff --check`
passed. Frozen-package/resource isolation, full Core lifecycle coverage, and
Windows build/manual acceptance remain pending and are not claimed here.

## Implementation progress — Phase 2/3 increment — 2026-12-22

[2026-12-22 gpt-6.1-sol high] Completed the approved Core lifecycle and initial
packaging slices without changing the Base/P21 composition:

* Core-only direct calls to removed analysis/settings routes now fail explicitly
  with a capability error instead of relying on a missing controller. Reload,
  close, late-worker cleanup and row-comparison paths remain available without
  `AnalysisController`.
* Added focused Core lifecycle and synthetic WHERE/row-comparison regression
  coverage. The Core row-comparison dock still renders the shared
  `DataStore.compare_view_rows()` result; it does not duplicate calculation.
* Added `requirements-core.txt`, `requirements-build-core.txt`,
  `SASDataViewerCore.spec`, and `scripts/build_windows_core.ps1`. The Core spec
  uses a separate `.venv-core`, keeps reader/WHERE/Compare/Merge/export
  dependencies, and explicitly excludes table/analysis/P21 implementation,
  Jinja2 and statsmodels.
* Extended `scripts/verify_windows_bundle.py` with explicit Core resource and
  frozen-PYZ/CArchive module checks. Added a manual-only Core Windows workflow;
  the existing main-push Base/P21 workflow is unchanged.

Evidence: 9 Core tests passed; packaging configuration and verifier tests passed;
Ruff and changed-file format checks passed; a local macOS PyInstaller Core build
completed and the resulting onedir bundle passed Core isolation checks. Windows
build, Windows frozen smoke, and Windows 11 manual acceptance remain pending.

## Implementation verification — Phase 4 increment — 2026-12-22

[2026-12-22 gpt-6.1-sol high] Completed the available local implementation
gates. The focused Core and packaging set passed 18 tests. The full Viewer suite
passed 696 tests with 2 skips. Ruff check, changed-file format check, compileall,
`git diff --check`, and Core directory/ZIP isolation verification all passed.

The local PyInstaller bundle was built and inspected on macOS only. The
Windows-native build, frozen Windows smoke run, and manual Windows 11 no-Python
acceptance still require a Windows runner and are the only remaining external
validation items; they are not claimed as complete here.

## Implementation trigger refinement — 2026-12-22

[2026-12-22 gpt-6.1-sol high] The Core workflow trigger is now aligned with the
Base/P21 workflow: pushes to `main` start both workflows, and
`workflow_dispatch` remains available for an isolated rerun. Core output stays
an independent Actions artifact and does not participate in Base/P21 automatic
release/tag creation. Earlier progress notes describing the workflow as
manual-only are superseded by this trigger decision.

## User-facing package naming refinement — 2026-12-29

[2026-12-29 gpt-6-sol unspecified] The standalone reduced edition is named
**Base** for users and now produces `SASDataViewer-Base-Windows-x64.zip`.
Internal capability identifiers remain `core`; this naming change does not
alter the Core feature boundary or runtime implementation. The full package is
named **Standard**, while P21 keeps its existing name. This note supersedes the
older artifact-name examples above without rewriting the historical plan
record.
