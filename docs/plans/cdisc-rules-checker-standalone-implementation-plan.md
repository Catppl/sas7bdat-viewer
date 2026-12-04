# CDISC-Rules-Checker 独立 App 施工计划

| 项目 | 内容 |
| --- | --- |
| 记录日期 | 2026-12-04 |
| 状态 | 待确认，尚未施工 |
| 目标仓库 | `Catppl/CDISC-Rules-Checker`，按截图命名 |
| 窗口名称 | `CDISC Rules Checker` |
| 首版目标 | Windows 11 x64 桌面应用，独立构建和发包 |
| 调研基线 | SASDataViewer `fd1326d`，另检查了本地工作区尚未提交的相关改动 |

## 1. 首版交付目标

用户在没有安装 SASDataViewer 的 Windows 11 电脑上，解压独立 ZIP，双击 `CDISC-Rules-Checker.exe`，完成一次性 CORE runtime 准备后，选择 SDTM study 文件夹、SDTMIG 版本和可选的 Define-XML，运行真实 CORE 验证，查看结果并导出报告。后续启动复用已校验的 runtime。独立仓库能够单独构建和升级，拥有自己的版本、应用目录、运行数据和验收记录。

建议先并行发布。首版继续保留 SASDataViewer 现有四种包和 CDISC sidecar；需要 `Locate in Viewer` 的用户可以继续走原菜单。独立 App 内保留 Issue Details 的现有定位信息，首版将跨应用跳转操作置为不可用或隐藏，结果查看和导出照常可用。Viewer 改为打开独立 App、跨应用记录定位和停发旧 CDISC 包，留在独立版实机验收后的迁移议题中。

## 2. 当前实现和迁移边界

| 模块 | 当前实现 | 首版处理 |
| --- | --- | --- |
| 验证及结果界面 | `sidecars/cdisc-rules-checker/src/cdisc_rules_checker/` 已有 PySide6 窗口、后台 worker、CORE adapter、暂存和结果模块；可在没有 IPC 的情况下启动 | 按冻结基线迁移现有功能，保留 Python 包名 `cdisc_rules_checker`；将独立发行配置接到同一验证和结果流程 |
| 启动配置 | Viewer 通过 sidecar manifest 注入 CORE 路径、rules revision/hash、catalog 和 runtime 参数；现有入口无 CORE 参数时使用 Fake Engine | 新增独立发行入口，从自身包内加载并校验配置。资源不可用时显示具体错误，禁用真实验证；Fake Engine 仅用于明确标识的开发和测试入口 |
| 应用资源 | `app.py` 和 `CdiscRulesChecker.spec` 引用 Viewer 的 `SASDataViewer.ico`，打包脚本和 CI 位于 Viewer 仓库 | 将图标、版本信息、PyInstaller 规格和构建脚本纳入新仓库，独立构建只需要新仓库 checkout |
| Runtime 和临时目录 | managed-pip 默认使用 `%LOCALAPPDATA%\SASDataViewer\components\cdisc-runtime`；run staging 默认位于 `%TEMP%\sasdataviewer\cdisc-rules-checker` | 为独立版注入单独的目录；并行运行时分别管理安装、缓存和清理 |
| Viewer 集成 | `clinical_data_viewer/integrations/cdisc/` 管理 lazy host、manifest、已认证本机 IPC 和记录定位 | 新仓库只迁移独立流程用到的代码；Viewer 端集成和既有包原地保留，首版兼容性由原有路径验证 |
| 发布 | Viewer 的 Windows Actions 构建四种 ZIP；现有打包 `--smoke-test` 只验证入口返回，真实 CORE 是另外的检查 | 建立独立 Windows 构建、产物校验和发布工作流；分别记录入口检查、真实 CORE 和双击 GUI 验收 |

现有功能以冻结源码和获认可的行为为基线。首版覆盖 SDTMIG 3.2、3.3、3.4，读取 XPT／SAS7BDAT 原路径，保留可选 Define-XML、CT packages、用户提供的本地字典、进度与取消。保留 `Rules Report`、`Issue Summary`、分页 `Issue Details`、`SDTMIG Content`、原生 CORE JSON/XLSX 和 Enhanced XLSX。保留既有列顺序，例如 `Rules Report` 中的 `Domain` 紧邻并位于 `Message` 之前，筛选、分页、状态映射和规则含义按冻结版回归。记录规则跳过或不适用的实际原因，区分发现问题和规则执行失败。

## 3. 独立启动、配置与数据目录

### 3.1 首发包和启动顺序

1. 首发建议沿用现有 Thin 模式，使用 PyInstaller `onedir` 生成 `CDISC-Rules-Checker-Windows-x64.zip`。完整解压后运行 EXE。界面随包启动，真实验证需要系统 Python 3.12 x64；首次同意安装依赖时需要可用的包索引网络。安装提示和 README 列明前提。若首发必须在无 Python、无外网的目标机直接完成真实验证，首包改为经过独立 Windows 验收的 Bundled 模式，并把体积、依赖再分发和离线运行纳入验收。
2. EXE 通过自身所在目录找到 `release-manifest.json` 和 `_internal`，解析包内相对路径，与当前工作目录解耦。manifest 记录 App 版本和源 commit、目标架构、CORE 版本、rules revision、runtime 模式、依赖清单和资源摘要。验证 CORE、rules/cache、依赖清单及 catalog 文件，拒绝指向发布目录之外的资源。构建端额外校验 EXE 和最终 ZIP SHA-256，旧 Viewer manifest 和 IPC 协议继续由 Viewer 管理。
3. 用户能打开窗口、查看引擎就绪状态并选择 study。第一次需要真实验证时，经确认建立独立的版本化 runtime，只安装固定依赖，检查 Python 版本和架构，再运行 CORE probe，要求返回 `1.0.0`。成功后启用待执行的验证流程。若 Python 缺失、依赖索引不可达、安装取消或资源不完整，显示失败步骤和重试入口；窗口保持可操作。
4. managed-pip runtime 按 CORE 版本、Python 版本／架构和依赖清单摘要区分。对同一 runtime 安装互斥，写入就绪标记前完成验证；安装失败或退出后，只清理本次安装未完成的内容。并行双击或退出重开时复核 runtime 完整性，已就绪环境无需重复安装。首版没有自动更新 CORE、rules/cache 或 catalog 的流程。

### 3.2 文件位置和生命周期

| 路径 | 用途 |
| --- | --- |
| `CDISC-Rules-Checker\CDISC-Rules-Checker.exe` | 用户双击入口 |
| `CDISC-Rules-Checker\release-manifest.json`、`_internal\` | 发行配置及程序、CORE、rules/cache、catalog 资源 |
| `%LOCALAPPDATA%\CDISC-Rules-Checker\components\cdisc-runtime\<runtime-id>\` | 每用户的 Thin runtime，按版本复用 |
| `%TEMP%\CDISC-Rules-Checker\runs\<run-id>\` | 运行中的日志、run manifest、结果 SQLite 和原生临时报告 |
| 用户在保存对话框选择的目录 | 原生 JSON/XLSX、Enhanced XLSX、诊断归档，供用户在退出后继续使用 |

- 保留会话内运行列表和显式导出。首版沿用会话结束清理临时结果的行为，退出时提示临时结果需要先导出。清理需等对应 worker 和子进程结束，且仅处理本 App 的已结束 run；异常退出遗留目录按可验证的进程归属和保留规则清理。首版无需复制 Viewer 的 runtime、历史或临床路径。
- 源 study、Define-XML 和用户提供的字典按原路径只读，继续校验输入来源一致性；验证工作文件写入独立 run 目录。测试源路径带空格、中文及长文件名，源目录只读。对混合格式、同域多候选、无有效输入和路径不可读，先取得基线行为证据，遇到不明确的归属提供清楚的文件或字段提示。
- 诊断归档默认只包含脱敏的阶段、版本、摘要、状态和错误类别。现有归档会写入绝对数据路径，并可能收录带路径的 run manifest 和 engine-run 元数据，独立版需改为生成脱敏副本并检查归档内容。原生报告由用户选择保存；临床值、源绝对路径、原生报告、SQLite、原始命令行及凭证不进入可分享诊断包或 CI。
- Windows 文件关联首版继续由用户现有设置管理。支持窗口选择文件夹，可沿用 `--source <study-folder>` 作为可选预填入口；由用户确认再运行。后续可评估 Viewer 菜单传递文件夹和用户授权的受控定位。暂不规划单文件右键关联或报表导入协议。

## 4. 施工阶段

### 阶段 0 · 冻结迁移基线

- [ ] 确认来源 commit 和迁移清单。`fd1326d` 是调研锚点，实际从批准的 clean commit 抽取。当前工作区的 Enhanced XLSX、相关用例和文档有未提交改动，先核实其最终提交和验收状态，明确是否随首版迁入。保留原工作区改动。
- [ ] 先在同一 Windows 11 x64 环境用现有 Viewer CDISC 包运行合成 study 基线。记录包 SHA-256、CORE 版本、rules revision/hash、catalog hash、依赖摘要和诊断结果。用于迁移后的对比基线应覆盖 XPT、SAS7BDAT 和有／无 Define-XML。
- [ ] 按允许清单迁移源码、必要脚本、合成 fixture、CORE 和可分发资源，记录来源 commit 和上游版权。核对 Viewer 根仓库的 AGPL-3.0 文件、vendored CORE 的 MIT notice、Qt／Python 运行时以及 rules/cache、catalog、测试数据和字典的分发来源与许可。ETFL 或专有字典的使用与分发需单独确认。首版仓库采用可追溯的初次导入，完整 Viewer 历史是否需要保留由用户确认。

### 阶段 1 · 建立独立应用和构建入口

- [ ] 在 `Catppl/CDISC-Rules-Checker` 建立独立项目结构。迁移 `src/cdisc_rules_checker`、适用测试、资源和 `vendor` 相关内容，按用途分开开发和发行入口。去除发行流程中的 Viewer 路径和 IPC 参数依赖。将应用名、图标、运行根目录、版本和 README 归属到独立仓库。
- [ ] 实现包内配置定位、资源完整性失败提示及 Thin runtime 安装、重试、复用。加入在不同工作目录启动、资源被篡改或缺失、安装并发和取消的回归测试。
- [ ] 增加独立 Windows 构建脚本，复用现有打包完整性校验思路。CI 执行 Ruff、格式检查、compileall、unittest 和 EXE 入口检查；Windows 构建产出一个独立 ZIP 和 `SHA256SUMS.txt`，记录 App、commit、CORE、rules 和 runtime 信息。PR／开发构建留 CI artifact，经实机验收后的明确发布操作再创建正式 Release。静态入口检查无法替代实际 GUI 和 CORE 验收。

### 阶段 2 · 结果对照及 Windows 故障回归

- [ ] 同一输入与同一 CORE/rules/依赖对照 Viewer 基线和独立版。按 CORE ID、domain、状态、跳过原因和 issue 明细比较，区分时间戳、run ID、环境绝对路径等运行差异。核对源文件哈希、原生报告和独立导出文件。
- [ ] 复测 XPT 的 `Save Enhanced XLSX...`。重新打开输出文件，确认 `SDTMIG Content`、匹配条目和内部 CORE ID 链接存在，无匹配显示 `NOT MAPPED`，原生工作簿哈希不变。验证无原生 XLSX 和目标文件写入失败时，界面能说明原因且可继续导出已有的原生报告。SAS7BDAT 路径执行同样检查。
- [ ] 复测另一台 Windows 上 SAS7BDAT 验证疑似卡住的问题。按输入扫描／摘要、CORE 数据加载／规则执行、报告解析和结果渲染区分阶段，记录最后可见进度、进程状态和取消结果。用合成数据验证运行时窗口可重绘，能取消，大结果可分页；可复现时先建立回归用例再修复，规则执行口径继续沿用基线。
- [ ] 验证独立版与 Viewer 并行运行，配置、runtime 和临时清理互相隔离。复查 Viewer 四种包的 CDISC/P21 入口和现有记录定位路径；若在阶段 0 后引入 Viewer 侧改动，再按原仓库完整构建和实机要求复测。

### 阶段 3 · 独立发布、升级与回退

- [ ] 用最终 ZIP 在无 SASDataViewer、无项目源码的 Windows 11 x64 用户环境完整验收。Thin 测试首次安装、取消、重试、重开复用及缺 Python／网络时的提示；若选 Bundled，额外在无 Python、无外网的机器执行完整真实验证。
- [ ] 提供中英文安装／使用说明、版本记录和用户验收单。说明首次启动前提、临时结果和显式导出、报告包含的内容、ZIP 校验和取证方法。
- [ ] 每版本单独解压，升级先验证新版，保留上一版可用 ZIP、校验值及用户已保存报告。回退时关闭新版，运行旧版 EXE 并让旧版选择匹配的 runtime；验证旧版仍能执行真实 CORE 和另存报告。若独立版未通过门槛，Viewer 的既有 CDISC 入口继续可用。

## 5. 验收矩阵

| 验收项 | 通过条件 | 当前状态 |
| --- | --- | --- |
| 独立构建 | 干净 checkout 可复现构建；没有 Viewer 工程路径；单元测试、构建和校验均有日志 | 待实施 |
| Windows 双击和 runtime | 干净机成功启动；真实验证就绪与错误状态清晰；安装失败可重试，复用时无重复安装 | 待 Windows 实测 |
| 真实 CORE | 以冻结包的同一 CORE/rules/依赖运行合成多域 study（例如 DM、AE、SUPPAE）；覆盖两种格式、三个 SDTMIG 版本和 Define-XML 有／无；有可溯源的预期命中和规则状态记录 | 待真实运行 |
| 结果与导出 | Rules Report、Summary、明细分页、SDTMIG Content、原生 JSON/XLSX、Enhanced XLSX 和诊断归档均逐项验证；目录不可写或缺报告时可恢复 | 待 Windows 实测 |
| 响应、取消及清理 | 大数据和 SAS7BDAT 验证能查看状态、取消、再次运行；确认无残留子进程，清理不会影响其他实例或 Viewer | 待 Windows 实测 |
| 并行及回退 | 按说明可并行使用和回退；原 Viewer CDISC 仍可按既有流程打开；源输入和已导出文件可继续使用 | 待 Windows 实测 |
| 用户实机验收 | 用户在另一台 Windows 11 x64 机器上实跑指定 ZIP，保存一份原生和一份增强报告并打开核对 | 待用户验收 |

每次验收保存 App 版本、源 commit、ZIP SHA-256、Windows 环境、CORE 版本、rules revision/hash、catalog hash、runtime 模式、用例结果和脱敏证据。SASDataViewer 之前的 Windows CDISC ZIP 已有启动和使用冒烟记录；独立包、真实 CORE 结果对照和上述完整验收分别建账。

## 6. 开工前确认项

1. **首发包。** 建议 Thin，需目标机 Python 3.12 x64 和首次依赖安装网络；如果用户希望解压后在无 Python、无网的机器直接验证，选择 Bundled。
2. **Viewer 过渡。** 建议独立版和原有四种包并行，Viewer 菜单保留现状。独立版稳定后，再决定菜单是否链接独立 App，以及是否继续发行带 CDISC 的 Viewer 包。
3. **Issue Details 与历史。** 建议独立版首发保留问题定位信息、只提供会话内结果和显式导出；跨应用记录跳转与跨重启历史如需首发交付，要先确认对应交互和数据保留要求。
4. **迁移起点。** 建议从确认过的 clean commit 初次导入，纳入通过 Windows 复测的 Enhanced XLSX 版本；先完成许可清单再把相应资源纳入发布产物。

## 7. 源码与验收依据

- [CDISC 第二阶段设计与现有 Viewer 定位契约](cdisc-rules-checker-phase-2-plan.md)
- [SDTMIG Content、Enhanced XLSX 和待复测事项](cdisc-sdtmig-content-tab-implementation-plan.md)
- [Viewer 的 Windows 验收记录](../windows-acceptance.md)
- [现有 Checker 入口](../../sidecars/cdisc-rules-checker/src/cdisc_rules_checker/app.py)、[现有打包配置](../../sidecars/cdisc-rules-checker/CdiscRulesChecker.spec)、[Viewer 打包校验](../../scripts/cdisc_rules_bundle.py)、[现有 Windows 工作流](../../.github/workflows/windows-build.yml)
