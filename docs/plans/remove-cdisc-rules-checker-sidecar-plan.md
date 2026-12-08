# SASDataViewer 移除 CDISC Rules Checker Sidecar 施工计划

记录日期 `2026-12-08`。状态为待确认，尚未施工。调研基线为 Viewer `6942a77` 和独立 Checker `75e7430`。

## 1. 目标

CDISC Rules Checker 已有独立项目。将其从 SASDataViewer 的源码、菜单、打包和自动发布流程中退役，减少两边都要维护 CORE、规则和 runtime 的成本。完成后，SASDataViewer 保留基础 Viewer 和可选的 P21 Issue Explorer。用户从独立项目运行 CDISC 检查。 [独立项目](https://github.com/Catppl/CDISC-Rules-Checker)

## 2. 当前行为

- Viewer 启动时查找 CDISC 与 P21 各自的 manifest。CDISC manifest 有效时，`Tools > CDISC Rules Check` 可见，点击后才启动 sidecar。CDISC 的 `Locate in Viewer` 通过本机 IPC 请求 Viewer 打开来源数据并定位记录。
- Windows 构建有 Base、P21-only、CDISC-only 和 P21 + CDISC 四种 ZIP。`build_windows_all.ps1` 从 CDISC 构建入口生成组合，并派生 CDISC-only。Actions 对 `main` 的 push 自动构建，在候选发布中逐个上传四个 ZIP。
- Actions 传入 `-IncludeValidationData`，目前只有 P21 + CDISC 包含 `validation_data/etfl`。这批数据用于 Viewer 的统计表验证，包含 ADaM XPT、ARS metadata 和 ARD reference。 [ETFL 来源和许可](../../validation_data/etfl/SOURCE.md)
- Viewer 的 `sidecars/cdisc-rules-checker/` 在当前基线有 730 个受 Git 跟踪的文件，约 568 MiB 的文件内容，主体是随包携带的 CORE、规则和配套资源。该数字用于说明源码清理量，发布 ZIP 的体积以构建实测为准。

## 3. 范围

- **本次施工**覆盖 Viewer 内的 CDISC 入口、host/IPC、sidecar 源码及 vendored 资源、专用测试和构建工具，以及受影响的发布流程和双语说明。
- **保留范围**包括 P21 的业务与协议、Viewer 通用定位与数据显示、分析和导出、ETFL 验证数据、已发布旧包及 Git 历史。独立 Checker 仓库及其发版、规则、报表和性能议题由独立项目维护。
- 旧独立施工计划中的并行发布属于迁移历史。Viewer 退役后的行为以本计划为准，待用户确认后在旧计划对应条目追加引用。 [原独立应用施工计划](cdisc-rules-checker-standalone-implementation-plan.md)

## 4. 现有架构与数据流

| 入口或阶段 | 当前责任 |
| --- | --- |
| `MainWindow` | 发现 manifest，设置两个 Tools 入口，构造各自 host，退出时结束各自的会话 |
| `integrations/cdisc/` → `sidecars/cdisc-rules-checker/` | 核验 CDISC 包并按需启动进程，传递本机 IPC 请求。sidecar 负责 CORE、runtime、规则目录、SDTMIG catalog、检查和报告 |
| `_handle_cdisc_locate_request` → Viewer 已有定位方法 | 核对来源并打开或复用数据 tab，然后调用 Viewer 通用的 `_locate_source_observation`。数据集比较的来源定位也调用该方法 |
| `integrations/p21/` → `sidecars/p21-issue-explorer/` | 使用 P21 自己的 manifest、SHA-256、协议和会话，负责只读快照、匹配结果、报告比较及 Excel 导出 |
| Windows 脚本 → GitHub Actions | Base `onedir` 先出包，再按选项注入扩展。构建 job 生成 ZIP 和校验清单，发布 job 校验后创建自动 Pre-release |

## 5. 实施设计

### Viewer 与源码

- 从 `MainWindow` 删除 CDISC 专用 import、构造参数、manifest 探测、菜单 action、host 生命周期及 `_handle_cdisc_locate_request`。保留 P21 和 `_locate_source_observation` 等被其他功能调用的路径。
- 移除 `clinical_data_viewer/integrations/cdisc/` 和 `sidecars/cdisc-rules-checker/` 的已跟踪实现。删除范围包括 runtime 安装器、冻结规格、manifest 模板、CORE 源码、rules/cache、SDTMIG catalog、CDISC 独享资源和测试 fixture。已有两份实现的位置收敛为独立 Checker 项目。
- 移除 `scripts/build_windows_cdisc.ps1`、`scripts/cdisc_rules_bundle.py` 与 `build_windows.ps1` 中的 CDISC 参数、Python 3.12 专用断言、依赖安装、测试／打包、managed-pip 与 portable 分支。保留 Viewer 和 P21 的构建依赖。`SASDataViewer.spec` 与根依赖目前没有直接引用 CDISC，实施时验证冻结结果即可。

### Windows 出包与发布

| 调用方式 | 预期产物 |
| --- | --- |
| `.\scripts\build_windows.ps1` | `SASDataViewer-Windows-x64.zip` |
| `.\scripts\build_windows.ps1 -IncludeP21` | Base ZIP 和 `SASDataViewer-P21-Windows-x64.zip` |
| `.\scripts\build_windows_all.ps1` | 同上。保留一条命令出齐所有现行版本的入口 |
| `.\scripts\build_windows_all.ps1 -IncludeValidationData` | 同上，ETFL 验证数据只进入 P21 ZIP。自动构建沿用这一调用 |

- `build_windows_all.ps1` 改为薄包装，调用一次主脚本，保留 `-RecreateVenv`。主脚本接收包装器转发的 `-IncludeValidationData`，此开关须与 `-IncludeP21` 一起使用。仅在 Base 成包之后、P21 压缩之前复制 ETFL。普通构建默认不带 ETFL。用户按原路径查看 `validation_data\etfl`。
- CI 保留 `main` push、自动 tag、Pre-release 与人工正式发布流程。同步调整构建 job、上传清单、下载后的校验和发布命令。用明确的两个 ZIP 名称生成 `SHA256SUMS.txt`，逐项检查存在性和 SHA-256，并分别作为可下载的 Release assets 附加。复用构建工作目录时，旧 ZIP 不参与本次清单和发布。
- 保留 Base/P21 的构建验证与 P21 冻结 exe 冒烟检查。发布校验继续覆盖 Base 无 sidecar，以及 P21 的相对路径、协议版本和 SHA-256。两种产物都检查旧 CDISC manifest、进程目录、CORE/rules/catalog 和 runtime 的残留，发现任一项即报出对应路径。

## 6. UI 行为

| 情形 | 验收行为 |
| --- | --- |
| 启动 Base | `Tools` 无扩展入口，正常打开 `.sas7bdat` 和 `.xpt` |
| 启动 P21 版 | `Tools` 显示已通过 manifest 校验的 `P21 Issue Explorer`，点击时才启动。菜单、状态、报错与关闭流程沿用现行行为 |
| 机器保留旧 CDISC 安装或在测试目录放入旧 manifest | Viewer 正常打开。CDISC 入口、安装提示和进程均不出现 |
| 用户需要 CDISC 验证 | 中英文 README 提供独立项目入口和使用提示。在独立 Checker 中选择 study。旧版 CDISC 结果跳转到 Viewer 行的功能随 Viewer IPC 退役 |

## 7. 数据与状态

- 用户源数据、已导出的 JSON/XLSX 和现有报告继续可用。无需迁移配置、数据库或历史。升级过程保留旧 Viewer 与独立 Checker 的 runtime、缓存和本地运行目录。升级说明建议将新 ZIP 解压到新目录，避免与旧 onedir 叠加。
- `validation_data/etfl` 的内容、目录、上游固定版本和许可证继续随 Viewer 源码保留。仅调整随哪个构建包分发。P21 快照、结果文件和清理由现有生命周期管理。

## 8. 异常与边界

- 旧 CDISC manifest 缺失、存在或内容异常都不影响 Viewer 启动。缺失或损坏的 P21 manifest/EXE 继续按现有规则阻止启动 P21，Viewer 本身仍可使用。
- 指定 `-IncludeValidationData` 而 ETFL 缺失时，构建须报出 `validation_data\etfl` 路径并失败。两个预期 ZIP 或校验和有任何缺失、内容混包或不匹配时，CI 阻止新 Pre-release。
- 已发布的旧 CDISC-only 和组合包作为历史版本保留，可用于回退。新的 Viewer 候选发布提供现行两种 ZIP。README 指向独立项目页面并写明已确认的获取方式。

## 9. 文件清单

| 操作 | 文件或目录 |
| --- | --- |
| 删除 | `clinical_data_viewer/integrations/cdisc/`、`sidecars/cdisc-rules-checker/`、`scripts/build_windows_cdisc.ps1`、`scripts/cdisc_rules_bundle.py`、`tests/test_cdisc_integration.py`、`tests/test_cdisc_packaging.py` |
| 调整 | `clinical_data_viewer/ui/main_window.py`、`scripts/build_windows.ps1`、`scripts/build_windows_all.ps1`、`.github/workflows/windows-build.yml`、`tests/test_sidecar_isolation.py`、`tests/test_packaging.py` |
| 重点回归 | `scripts/p21_bundle.py`、`tests/test_p21_packaging.py`、`tests/test_p21_integration.py`、`sidecars/p21-issue-explorer/tests/`、`SASDataViewer.spec` |
| 施工时同步 | `README.md`、`README.en.md`、`AGENTS.md` 和 `docs/windows-acceptance.md`。更新出包命令、下载方式、测试边界和目录图。在关联的 CDISC 与自动发布旧计划对应条目追加带日期的状态说明，保留原记录。为指向已退役源码的历史说明补充移除前的基线链接 |

## 10. 测试策略

1. **窗口与进程**。将四版隔离测试改成 Base/P21，观察实际 Tools action。用临时目录中的旧 CDISC manifest 和占位 exe 验证旧资源被忽略。用有效和损坏的 P21 包验证菜单、按需启动以及完整性失败行为。沿用 P21 的 Token/IPC、快照、匹配、结果视图、导出和进程关闭回归。
2. **打包与发布**。保留 onedir、P21 manifest、协议与 hash 的既有断言，用小型合成包验证 Base/P21、旧 CDISC 文件残留、ETFL 开关和缺失输入。将依赖四包的 CI/bundle 断言更新为两包。核对上传、校验清单与发布步骤均使用这两个 ZIP 名称，覆盖旧 ZIP 残留和带 ETFL 构建之后再运行普通构建的情况。
3. **完整回归**。执行 Viewer unittest、P21 sidecar unittest，以及项目规定的适用 Ruff、format、compileall、`git diff --check`。移除与被删除行为绑定的 CDISC 专用测试，保留公共行为覆盖。使用现有合成数据、已批准公开验证数据和本机脱敏日志。

## 11. 验证策略

1. 从干净检出构建 Windows x64 Base 和 P21，覆盖默认构建和 `-IncludeValidationData`。解压核对内容、P21 manifest 与 EXE 摘要、两个 release ZIP 及 `SHA256SUMS.txt` 的对应关系。检查源码与构建产物，确认 Viewer 不依赖独立 Checker 或 CORE runtime。
2. 在无 Python、无项目源码的 Windows 11 x64 环境分别完整解压两包，双击 Viewer EXE。打开合成 SAS7BDAT 与 XPT，验证基础浏览和筛选。P21 版从 Tools 启动、导入报告，检查候选记录、Excel 导出和关闭后再次启动。带 ETFL 的版本直接打开其中一个 XPT。
3. 经明确授权触发 Actions 后，核对新 Pre-release 可以独立下载 Base 和 P21 ZIP，校验清单一致。分别记录自动化、Windows 构建、目标机验收和 Actions 发布证据。独立 Checker 的真实 CORE 验收沿用其自身记录。

## 12. 性能与诊断

清理后保留一次 Viewer 冻结和一次 P21 冻结，验证数据随 P21 首次压缩写入。供验收记录的指标包括两种包的构建时间、ZIP 大小和 SHA-256。构建错误应能指出缺少的包、异常的目录或不匹配的校验值。

## 13. 风险与回退

| 风险 | 处理方式 |
| --- | --- |
| 删掉共用定位或 P21 会话逻辑 | 按调用关系清理 CDISC 专用路径，运行定位及 P21 IPC、导出和清理回归 |
| 构建通过但上传或发布仍找四个 ZIP | 同一改动同步主脚本、包装脚本、构建／发布 job 和测试，失败时停止创建候选发布 |
| 旧包残留或 ETFL 被误放进 Base | 以当前构建产物的显式名单生成校验清单，从实际 ZIP 验证内容，使用新目录验收升级 |
| 用户仍需要旧的跨应用定位 | 交付时说明变更，保留上一版 Viewer ZIP 和源码历史作为回退。出现 P21 或构建回归时可回退本次 scoped commit 或使用上一版 ZIP |

## 14. 施工顺序

1. 确认计划后，锁定待删 Git 路径和共享入口清单，核对独立项目入口，并保护工作区已有的独立施工记录。
2. 先用 Base/P21 启动和 P21 校验用例定义目标，再移除 Viewer 的 CDISC 路由、专用源码、资源和测试。
3. 同步修改构建、发包和发布校验，补足两版包、ETFL 和陈旧文件的回归。
4. 同步双语 README、`AGENTS.md` 与 Windows 验收说明中的扩展和发包条款，在对应计划中记录改动、原因和验证状态。执行本地检查后按项目约定提交，用户明确授权时再推送。

## 15. 验收条件

- [ ] Viewer 的当前源码和两个新包均不再包含可运行的 CDISC sidecar、CORE、rules/cache、SDTMIG catalog 或旧 runtime 安装逻辑。旧 CDISC 文件存在时 Viewer 不发现或启动它。
- [ ] Base 能打开 SAS7BDAT 和 XPT，并在数据集比较中定位来源记录。P21 继续按需启动，通过 manifest/hash/IPC 校验，能导入报告、匹配和查看结果、导出 Excel 并关闭会话。
- [ ] 单包命令仍可构建 Base。一条命令构建 Base 和 P21。ETFL 仅进入显式启用验证数据的 P21 ZIP。
- [ ] 新自动 Pre-release 为两个独立可下载的 Viewer ZIP 提供匹配的 SHA-256 清单。双语 README 给出相同的 Windows 命令和独立 Checker 入口。
- [ ] Viewer 和 P21 自动化回归分别通过并记录结果。
- [ ] Windows x64 两种 ZIP 实际构建通过，记录文件、SHA-256 和验证结果。
- [ ] Windows 11 目标机完成两包的解压、启动和功能验收，保存独立记录。

## 计划可信度

源码边界、P21 独立接口、四包发布、ETFL 当前归属和独立项目的构建入口均已从本地仓库核对。本计划采用的交付选择是保留 Base/P21 两个包、把 ETFL 留在最完整的 Viewer 候选包、只在文档指引独立 App。施工时仍需核对目标机上的独立包获取方式，并用实际 Windows 产物验证这次精简的结果。
