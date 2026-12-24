# AGENTS.md — SASDataViewer Development Instructions

## 1. 项目定位

本项目是面向临床试验 SAS Programmer 的 Windows 桌面数据浏览、分析、代码生成及 QC 工具。

核心目标：

* 提高临床编程效率。
* 提供准确、可追溯的数据分析结果。
* 在数据集开发阶段提前发现质量问题。
* 保持源数据只读。
* 保持大数据集操作时的界面响应速度。
* 降低新增功能对已有模块的影响。

优先保证正确性、稳定性和可维护性，不追求不必要的技术复杂度。

## 2. 开发工作流程

开始任务前：

* 阅读根目录 `README.md` 和 `README.en.md` 中与当前任务相关的内容。
* 检查现有实现、相关测试及 `docs/plans/` 中的设计文档。
* 每次更新前阅读 `docs/decisions.md` 和 `docs/updates.md`，了解已有决定及最近变更。
* 优先复用现有组件，不重复实现已有功能。
* 确认需求范围、影响范围及验收标准。
* 先检查 `git status`，不得覆盖用户已有的未提交修改。

复杂功能先编写 Markdown 施工计划，经用户确认后再实施。简单 Bug Fix 不需要创建完整施工计划。

不得擅自扩大需求范围、重构无关模块或修改已有业务语义。用户只要求记录或规划时，只更新文档，不实施代码变更。

完成任务时必须区分：代码实现、自动化测试通过、真实 SAS 验证通过、Windows 打包通过和用户实机验收通过。没有实际证据时不得宣称已验收。

### 项目文件索引维护

每次新增受 Git 管理的文件（源码、测试、配置、文档、fixture 或 sidecar 等）时，必须同步在 `docs/index.md` 中登记文件路径并说明其功能；删除或重命名文件时也要同步更新该索引。构建产物、虚拟环境、缓存和其他被 `.gitignore` 排除的本地文件无需登记。

### 文档与业务 Contract 优先级

项目中存在历史施工计划和持续演进的 README。发生冲突时，按以下优先级处理：

```text
用户最新明确确认的业务 contract
> 已批准的当前设计或施工文档
> 当前代码和测试所表达的行为
> 历史施工计划
```

* 代码和测试可以说明当前行为，但不代表业务逻辑已经获得批准。
* 历史文档不得自动恢复已经废弃的设计。
* 文档、代码、测试或用户要求冲突时，必须明确指出冲突，不擅自选择方案。
* 新设计替代旧设计时，应在旧文档中标记 `Superseded`，并链接到当前设计。

## 3. 项目架构

* `MainWindow` 仅负责窗口、菜单、路由及共享 UI 生命周期。
* 模块业务流程放入独立 Controller。
* UI、业务计算、配置、结果存储和 Code Generator 保持分离。
* 不在 UI 层实现统计计算。
* 不在 MainWindow 中堆积模块业务逻辑。
* 优先复用现有 DatasetHandle、SQLite、TempManager、Worker 和 Filter AST 机制。
* 耗时任务在后台执行，不阻塞 Qt 主线程。
* 保持现有分页读取机制，避免无必要地将完整数据集加载到内存。
* 原始数据读取、分析结果和临时结果应通过既有生命周期管理，不在模块中各自发明清理逻辑。

当前主要目录：

```text
clinical_data_viewer/                 # 基础 Viewer、分析模块和 UI
tests/                                # 基础 Viewer unittest 测试
docs/                                 # README、shell、施工计划和验收文档
scripts/                              # Windows 构建和辅助脚本
sidecars/p21-issue-explorer/          # 独立 P21 Issue Explorer side-car
```

### 项目框架与目录职责

项目采用“Qt UI → Controller → Python Reference Engine / Result Store → DatasetTab”的分层结构：

```text
用户操作
  ↓
clinical_data_viewer/ui
  ↓
clinical_data_viewer/controllers
  ↓
分析模块（configuration / engine / result_store / drilldown）
  ↓
SQLite 临时结果 + DatasetTab 分页展示
  ↓
可选的 SAS/R Code Generator（只生成和预览，不执行）
```

目录和文件职责如下：

#### 根目录

| 路径 | 职责 |
| --- | --- |
| `AGENTS.md` | 长期开发规则、架构边界、测试和交付要求。 |
| `README.md` / `README.en.md` | 当前用户功能、使用方式和已知限制；不替代施工计划。 |
| `run.py` | 源码模式下的应用启动入口。 |
| `pyproject.toml` | Python 项目元数据、Ruff 和测试相关配置。 |
| `requirements.txt` | 运行时 Python 依赖。 |
| `requirements-build.txt` | Windows 构建和打包依赖。 |
| `SASDataViewer.spec` | PyInstaller 的 Base Viewer 打包定义。 |
| `assets/` | 应用图标和顶层打包资源。 |
| `.github/workflows/` | GitHub Actions 自动构建、测试和候选发布流程。 |
| `build/` / `dist/` | 本地构建中间产物和发布包；不可作为源码或业务逻辑的编辑位置。 |
| `.venv/` | 本地 Python 虚拟环境；不提交、不修改其内部文件。 |
| `sas7bdat_viewer.egg-info/`、`__pycache__/`、`.pytest_cache/`、`.ruff_cache/` | 构建、缓存或解释器生成物；不作为实现源文件。 |

#### `clinical_data_viewer/`

基础 Viewer 的 Python 包。除明确标注为 Controller 或 UI 的代码外，优先将业务计算放在对应领域模块中。

| 路径 | 职责 |
| --- | --- |
| `app.py`、`__main__.py` | Qt 应用初始化、设置/临时目录初始化和启动生命周期。 |
| `ui/` | `MainWindow`、DatasetTab、AnalysisPanel、Builder、Dialog、Filter 控件和共享 UI 生命周期。UI 不实现统计计算。 |
| `controllers/` | UI 与领域服务之间的流程协调、后台 Worker 提交、结果 Tab 路由和模块生命周期。`controllers/analysis/` 放置各分析模块 Controller。 |
| `domain.py` | `DatasetHandle`、metadata、分页结果和其他跨模块领域数据结构。 |
| `sas_reader.py` / `xpt_reader.py` | SAS7BDAT 和 XPT 的只读读取、metadata 解析和缓存准备。 |
| `data_store.py` / `sqlite_access.py` | 临时 SQLite 数据集的读写、分页查询和安全访问。 |
| `temp_manager.py` | 会话临时目录、数据副本、分析结果和清理生命周期。 |
| `filter_engine.py` / `where_parser.py` / `filter_ast.py` | WHERE 解析、编译、AST 序列化和跨 Python/SAS 的 Filter contract。 |
| `table_artifacts/` | Table Builder config/input/snapshot artifact envelope、dataset metadata manifest、兼容加载和运行时 assembly；不承载 Builder 业务计算。 |
| `table_model.py` / `column_filters.py` / `filter_history.py` | Qt 表格分页模型、列过滤和过滤历史。 |
| `csv_exporter.py` / `excel_exporter.py` / `workspace_metadata_exporter.py` | CSV、Excel 和 metadata/workspace 导出。 |
| `settings.py` / `resources.py` / `shell_assets.py` | 用户设置、Qt 资源和 Shell Gallery 资源加载。 |
| `sas_value_formatter.py` / `statistics.py` | SAS 值显示格式和共享统计辅助逻辑。 |
| `windows_association.py` | Windows 文件关联检测和设置提示。 |

#### `clinical_data_viewer` 分析模块

每个 Table Builder/分析模块通常按相同边界组织：

```text
models.py          # 配置和结果领域模型
configuration.py   # Configuration JSON contract
engine.py          # Python Reference Engine
result_store.py    # SQLite 结果写入、读取和生命周期
drilldown.py       # 单元格/记录定位条件和 Query Result
```

| 路径 | 职责 |
| --- | --- |
| `ae_table/` | AE SOC/PT、Preferred Term 和 Worst Grade 表、distinct subject 统计、钻取和结果存储。 |
| `baseline_characteristics/` | Baseline Characteristics 表、分类/连续变量统计和钻取。 |
| `categorical/` | 通用 Categorical Table、Item/Level、分母策略和钻取。 |
| `change_from_baseline/` | Change from Baseline 横向表及统计结果。 |
| `efficacy_categorical/` | Efficacy Categorical Table 和分类分析模型。 |
| `efficacy_continuous/` | Efficacy Continuous Table、summary/analysis 结果和模型计算。 |
| `listing/` | Record-level Listing、表达式解析、可选 ADSL merge 和 PROC REPORT 代码生成输入。 |
| `proc_means/` | Simple PROC MEANS Builder、统计量和横向结果。 |
| `proc_means_vertical/` | 纵向 PROC MEANS Table Builder、long result 和 drill-down。 |
| `rule_based/` | Rule-based Table、固定规则行和分母/百分比计算。 |
| `shift_table/` | Shift from Baseline 一维/Two-Way 表、increase/decrease flag、矩阵和钻取。 |
| `compare_engine/` | 两个数据集的比较、匹配、差异分组和比较结果。 |
| `merge_datasets/` | Viewer 内 Merge Result 的数据模型、合并计算和结果存储。 |
| `workspace/` | 工作区目录扫描、收藏夹和 workspace metadata。 |

#### Code generation 与资源

| 路径 | 职责 |
| --- | --- |
| `clinical_data_viewer/codegen/` | SAS/R Generator 的共享入口、配置适配和模板渲染。 |
| `clinical_data_viewer/codegen/sas/` | Jinja2 SAS 模板和各 Table Builder 的 SAS 生成器。 |
| `clinical_data_viewer/codegen/r/` | R 代码生成器及其模板（仅限已实现的模块）。 |
| `clinical_data_viewer/assets/shells/` | 随应用打包的 Shell DOCX/PNG 同步资源；不是手工编辑源。 |
| `docs/shells/` | Shell DOCX 的唯一手工编辑源，以及对应预览资源。 |

#### P21 与其他集成

| 路径 | 职责 |
| --- | --- |
| `clinical_data_viewer/integrations/p21/` | Base Viewer 与独立 P21 Issue Explorer 之间的 manifest、IPC、快照、结果定位和导出适配；保持 lazy loading。 |
| `sidecars/p21-issue-explorer/` | 独立 P21 side-car 的源码、运行入口、协议和测试。它不是 Table Builder 业务模块。 |

CDISC Rules Checker 已从当前 SASDataViewer 产品架构中退役，不应在当前源码、构建、运行时或现行 README 中重新加入 CDISC 功能依赖。历史 CDISC 施工文档只用于审计和迁移背景，不能作为当前实现入口。

#### 测试、文档和验证数据

| 路径 | 职责 |
| --- | --- |
| `tests/` | 基础 Viewer 的 unittest，包括领域 Engine、Configuration JSON、Controller、Qt UI smoke、Code Generator 和生命周期测试。 |
| `tests/fixtures/` | 合成 fixture、SAS codegen JSON 和测试资源；不得放入真实临床数据。 |
| `sidecars/p21-issue-explorer/tests/` | P21 side-car 的独立测试和 fixture。 |
| `docs/table-shell-builder-codegen-gallery-execution-playbook.md` | Table Builder、JSON contract、Code Generator、Gallery 和验收的专项手册。 |
| `docs/plans/` | 施工计划、设计决策、Bug 修复记录和迁移记录；历史文档必须按当前状态标记。 |
| `docs/screenshots/` | README 和文档使用的 UI 截图。 |
| `docs/windows-acceptance.md` | Windows 11 打包和人工验收标准。 |
| `validation_data/etfl/` | ETFL validation corpus，包括 `adam/`、`metadata/` 和 `reference/`；用于验证，不是普通源数据目录。 |

#### 构建与发布脚本

| 路径 | 职责 |
| --- | --- |
| `scripts/build_windows.ps1` | 按 edition 构建单个 Windows 包并执行相应检查。 |
| `scripts/build_windows_all.ps1` | 复用单包逻辑，一次构建 Base 和 P21 发行包。 |
| `scripts/p21_bundle.py` | P21 bundle 的准备和完整性处理。 |
| `scripts/verify_windows_bundle.py` | 通用 Windows bundle 卫生检查，阻止退役资源或错误 side-car 内容混入发行包。 |
| `scripts/create_*_shell.py` | 从 Shell DOCX/模板生成预览资源；不应直接编辑生成的 PNG。 |

修改某个目录前，先检查它所属的层级和生命周期。尤其不要把统计计算写入 UI，不要把结果写入源数据目录，也不要把构建产物当作源码修改。

## 4. Table Builder 开发

涉及新增或修改以下功能时，必须先阅读：

`docs/table-shell-builder-codegen-gallery-execution-playbook.md`

包括：

* Table Builder
* Python Reference Engine
* Configuration JSON
* SAS Code Generator
* Table Shell Gallery
* Cell Drilldown
* Shell DOCX / PNG

必须遵守手册规定的模块结构、业务 contract、资源同步和验收流程。

JSON 是 Python Reference Engine 与 SAS Code Generator 之间的共同业务 contract。

SAS 代码通过 Jinja2 模板生成，不在 Python Generator 中大量拼接 SAS 程序。

Shell 资源遵守以下规则：

* `docs/shells/` 下的 DOCX 是唯一手工编辑源文件。
* `clinical_data_viewer/assets/shells/` 下的 DOCX/PNG 是随应用打包的同步资源。
* 更新 DOCX 后必须重新生成并检查 PNG，不能手工维护不一致的副本。
* Gallery、Builder Preview 复用现有 preview 控件和资源加载机制。

## 5. 临床业务逻辑

不得自行猜测或修改以下业务定义：

* Population 与 Analysis Universe
* Record Count 与 Distinct Subject Count
* Denominator
* Missing Value Policy
* Total 的计算方式
* Baseline 与 Postbaseline
* Treatment、Visit、Parameter 顺序
* Worst Grade 与其他衍生逻辑
* Statistical Method
* Rounding 与 Display Precision
* Drilldown 记录范围

Table Shell 仅代表展示布局，不代表统计业务逻辑已经确认。

涉及统计意义或结果变化的不明确需求，必须提交用户确认。尚未批准的统计逻辑不得标记为正式生产可用。

Python Reference Engine、SAS Generator、Long Result 和 Drilldown 必须使用一致的业务定义。修改其中一个时，必须检查其他结果消费者和回归测试。

## 6. 数据安全与生命周期

* 不修改原始 SAS7BDAT、XPT 或其他源数据文件。
* Viewer 完成源文件复制后，不长期占用源文件句柄。
* 临时文件和分析结果使用既有生命周期管理机制。
* 不将运行时产物写入源数据目录。
* 测试仅使用合成数据或明确批准的测试数据。
* 不将真实临床数据、凭证或公司内部路径提交至 GitHub。
* 不将临床数据发送至外部 API 或 AI 服务。
* 显示格式的变化不得改变底层原始数据值。
* 日志、诊断 ZIP、测试 fixture 和 Git diff 不得包含患者值、认证信息或未脱敏业务路径。
* 对外分享诊断 ZIP、开发日志或测试资料前，必须先脱敏并由用户确认。

## 7. Sidecar 开发

P21 Issue Explorer is the only optional side-car maintained by SASDataViewer.

* 不因新增扩展而改变基础版本的启动行为。
* 保持 Lazy Loading，仅在用户使用功能时启动对应进程。
* 保留 manifest、SHA-256 和本机 IPC 安全验证。
* 源文件发生变化或记录定位存在歧义时，不强制跳转。
* 不擅自升级 P21 Runtime Dependencies。
* 保留 P21 原生报告和导出语义，不因 UI 修改改变原始结果。
* 区分真实匹配、模拟测试、Skipped 和 Execution Error。

Generic package residue validation may reject stale files from retired integrations. This is a packaging hygiene check only; it must not discover, launch, or otherwise integrate another application.

## 8. UI 规范

* 沿用现有紧凑的 Windows 桌面界面风格。
* 复用现有控件、Dialog、Panel、主题和交互模式。
* 不擅自改变现有菜单、快捷键及用户操作习惯。
* 考虑长变量名、多语言字符、空数据和大数据集。
* 错误信息应明确指出原因和可采取的操作，尽量指出具体输入字段、文件或配置项。
* 不能用无边界的自动加载、全量转换或阻塞式计算破坏界面响应。
* 新增 Tab、Filter 或跳转逻辑时，必须检查现有筛选状态、分页状态、排序状态和双击行为是否回归。

## 9. 自动化测试

新增功能或修复 Bug 必须补充相应测试。

重点覆盖：

* 正常场景
* 边界条件
* Missing Value
* 空数据集
* 重复记录
* 错误输入
* 配置 JSON 兼容性
* 临时文件清理
* 已有功能回归

测试预期结果应依据已确认的业务定义，而不是从当前实现反推。

保留现有 unittest 测试体系，不擅自迁移或删除测试。不得通过删除断言、跳过失败测试或降低验收标准来获得 PASS。

### Bug Fix Regression Policy

* 修复 Bug 前，应尽可能构造能够稳定复现问题的自动化测试；在可复现且环境允许时，确认测试在修复前失败、修复后通过。
* 测试应验证实际行为及业务结果，而不只是检查函数、控件或文件是否存在。
* 用户人工验收发现的问题，应优先转化为可重复执行的永久回归测试。
* 无法自动化验证的场景（例如需要 Windows、真实 SAS 或特定本机编码）必须补充人工验收用例，并记录无法自动化的原因。

基础 Viewer 提交前按适用范围执行：

```bash
.venv/bin/ruff check clinical_data_viewer tests run.py
.venv/bin/ruff format --check clinical_data_viewer tests run.py
.venv/bin/python -m compileall -q clinical_data_viewer tests run.py
.venv/bin/python -m unittest discover -s tests -v
```

涉及 Sidecar 时额外执行：

```bash
PYTHONPATH=sidecars/p21-issue-explorer/src \
QT_QPA_PLATFORM=offscreen \
.venv/bin/python -m unittest discover \
  -s sidecars/p21-issue-explorer/tests -v

.venv/bin/ruff check \
  sidecars/p21-issue-explorer/src \
  sidecars/p21-issue-explorer/tests \
  sidecars/p21-issue-explorer/run_p21.py

.venv/bin/ruff format --check \
  sidecars/p21-issue-explorer/src \
  sidecars/p21-issue-explorer/tests \
  sidecars/p21-issue-explorer/run_p21.py

.venv/bin/python -m compileall -q \
  sidecars/p21-issue-explorer/src \
  sidecars/p21-issue-explorer/tests \
  sidecars/p21-issue-explorer/run_p21.py
```

基础 Viewer 的日常修改至少运行 side-car 隔离回归：

```bash
QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest \
  tests.test_sidecar_isolation tests.test_packaging -v
```

该回归必须确认 Base 不加载或启动任何 side-car，P21 只从自己的入口启动，并验证 Base 与 P21-only 两种 bundle contract。涉及发布脚本或 P21 side-car 本身时，仍须执行完整的基础及对应 side-car 测试。

Windows 环境以 `scripts/build_windows.ps1` 为准执行对应的 Ruff、format、compileall、unittest 和 side-car smoke test；不得用 macOS/Linux 命令替代 Windows 打包验收。

## 10. Windows 打包及验收

阅读：`docs/windows-acceptance.md`。

使用现有 Windows 构建脚本，不绕过打包及完整性检查。

涉及打包时，确认以下版本不发生非预期变化：

* Base
* P21-only

macOS 开发环境测试通过，不代表 Windows 实机验收通过。未经实际执行，不得宣称 Windows 打包或用户实机验收通过。

## 11. 文档与交付

涉及用户功能、架构或业务逻辑变化时，同步更新相关文档，包括：

* `README.md`
* `README.en.md`
* 对应设计或施工文档
* 验收说明

每次功能、Bug、UI、构建或文档更新，都必须同时记录：

* **更新了什么**：实际修改的行为、文件或界面；
* **为什么更新**：用户需求、已确认的业务规则、错误证据或设计决策依据；
* **影响与限制**：受影响的模块、保持不变的行为，以及尚未验证的部分。

项目级记录文件：

* `docs/decisions.md` 记录每次决定的原因、依据、适用范围和未决问题；新增或修正决定时追加带日期的记录，不删除历史决定。
* `docs/updates.md` 记录每次实际更新的内容、修改文件、测试结果和未完成验收；只记录已经发生的变更，不把计划写成已完成。
* 每次实现或文档更新完成后，必须同步维护这两个文件；如果本次只有计划，必须明确标记为“计划/未实施”。

涉及设计选择时，优先在对应施工计划或设计文档中保留这三项记录，避免
后续开发者只看到最终实现而丢失决策背景。没有施工文档的简单 Bug Fix，
至少在交付汇报或提交说明中记录更新原因。

程序更新完成后，必须同步维护对应施工计划的实施状态：

* 已实现并有自动化检查覆盖的步骤标记为 `[x]`；
* 尚未实现的步骤保持未勾选，并写明当前状态；
* Windows 打包、真实 SAS 执行和用户实机验收必须单独列为验收门槛，
  不得因为代码或自动化测试完成就标记为已验收；
* 每次交付都要说明本次解决了哪些计划问题，以及哪些问题仍待处理。

施工计划、shell 资源和实现代码分开管理。用户只要求“记录”或“写计划”时，不提前修改代码、生成生产报告或推送 Git。

### 默认 Git 交付规则

对于用户已经批准实施的代码、测试、构建或施工文档更新，完成适用检查后默认自动执行：

1. 只暂存本次任务涉及的文件，不把用户已有的无关未提交修改带入提交；
2. 执行 `git diff --check`，并运行与变更范围匹配的测试；
3. 创建清晰的 Git commit，说明实际更新内容；
4. 默认只保留本地 commit，不自动 push，避免无意触发 GitHub Actions；
5. 只有用户明确要求时，才将指定 commit push 到对应远程分支；
6. 用户明确要求 push 时，直接使用可访问 GitHub 的外网访问方式执行 `git push`；如果默认沙箱无法解析或访问 `github.com`，申请网络权限后重试同一推送，不修改远程地址、不绕过安全校验；
7. 在交付汇报中说明 commit、是否 push、测试和未完成验收状态。

以下情况不自动 commit：

* 用户明确要求只记录、只规划、暂不提交或暂不推送；
* 发现文件包含不属于当前任务的用户修改，且无法安全分离；
* `git diff --check` 或适用测试失败，需要先报告问题；
* 需要用户决定提交范围或 commit 信息。

除非用户明确要求，任何任务都不得自动 push。用户要求 push 但因网络、权限或远程冲突失败时，可以保留本地 commit，但不得宣称已经推送成功，并必须报告准确错误。

任务完成后汇报：

1. 实际实现的功能。
2. 修改的主要文件。
3. 执行的测试及结果。
4. 尚未验证的内容。
5. 已知风险及限制。
6. 用户需要进行的验收操作。

自动 Git 交付不得覆盖用户已有的未提交修改。提交前确认 `git diff --check`，提交后说明 commit、push 状态和未完成的验收项；用户明确要求只在本地保留时，以用户最新要求为准。

## 12. 默认模型记录

项目开发任务默认使用 `luna5.6` 模型和 `high` 推理级别。用户明确指定其他模型或推理级别时，以用户的最新指定为准。

施工计划或实施记录中的模型字段必须使用实际适用的模型标识；不得根据可选模型列表猜测当前模型。若当前执行上下文没有提供模型标识，使用 `未定义模型`，除非用户已明确指定默认模型。

