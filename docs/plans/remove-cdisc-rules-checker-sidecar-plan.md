# SASDataViewer 移除 CDISC Rules Checker Sidecar 施工计划

更新日期 `2026-12-08`。状态为待完成独立 Checker 替代验收，尚未施工。调研基线为 Viewer `6942a77` 和独立 Checker `75e7430`，正式回退基线在替代验收通过后冻结。

## 1. 目标

独立 CDISC Rules Checker 通过完整替代验收后，从 SASDataViewer 退役 CDISC 菜单、host/IPC、专用源码、CORE、规则资源和随包发布流程。Viewer 继续发布 Base 和可选 P21 版，CDISC 验证由独立应用提供。 [独立项目](https://github.com/Catppl/CDISC-Rules-Checker)

## 2. 当前行为

- Viewer 按各自 manifest 显示 CDISC 和 P21 的 Tools 入口，点击时才启动对应进程。CDISC 的 `Locate in Viewer` 通过本机 IPC 打开并定位来源记录。
- 当前 Windows CI 生成 Base、P21-only、CDISC-only 和 P21 + CDISC 四个 ZIP。现行 `-IncludeValidationData` 把 ETFL 放入组合包。ETFL 用于 Table Builder、ARS 和 ARD 验证，包含 ADaM XPT、元数据和参考结果。 [ETFL 来源和许可](../../validation_data/etfl/SOURCE.md)
- `scripts/cdisc_rules_bundle.py` 负责 CDISC 打包和正向校验，也在 Base 打包前检查旧 manifest 和 `cdisc-sidecar` 是否残留。

## 3. 范围

退役范围包括 Viewer CDISC 集成、专用测试、打包脚本及发布引用。保留 P21 的按需启动、协议和业务流程、Viewer 通用来源行定位、数据显示和导出，以及 ETFL 源码、用户数据、旧发布包和 Git 历史。独立 Checker 的源码、规则和发布由其项目维护。 [独立应用施工计划](cdisc-rules-checker-standalone-implementation-plan.md)

## 4. 现有架构与数据流

| 阶段 | 当前责任 |
| --- | --- |
| Viewer 的 `MainWindow` | 发现 manifest、注册 Tools 入口、构造对应 host 并在退出时关闭会话 |
| `integrations/cdisc/` 和 CDISC sidecar | 通过本机 IPC 协调验证与记录定位。sidecar 负责 CORE、runtime、规则、SDTMIG catalog 及报告 |
| Viewer 通用定位 | CDISC 和数据集比较均调用 `_locate_source_observation`。移除 CDISC 时保留数据集比较的调用 |
| `integrations/p21/` 和 P21 sidecar | 使用自身 manifest、SHA-256 和 IPC，负责只读快照、匹配、结果视图、报告比较和导出 |
| Windows 脚本与 GitHub Actions | 先构建 Viewer onedir，再按版型注入扩展。CI 校验 ZIP 后发布预发布资产 |

## 5. 实施设计

### 独立 Checker 替代门槛

以下五项必须全部通过并登记证据，且对应独立 Checker 正式 GitHub Release 中的同一个 Windows x64 ZIP。任一项未通过或证据缺失时，继续保留 Viewer CDISC sidecar、现有入口和四包发布流程。

| 必须通过的项目 | 实测证据 |
| --- | --- |
| Windows x64 实际构建 | 从独立仓库构建 Windows x64 onedir EXE 和完整 ZIP，记录版本、源码完整 SHA、构建记录、ZIP 文件名和 SHA-256 |
| Windows 11 实机启动 | 在没有 SASDataViewer 的 Windows 11 x64 机器上完整解压并启动。使用正式 Release 下载的 ZIP，或用 SHA-256 证明已验收 ZIP 与正式 Release 的 ZIP 相同。按发行模式验证 runtime 初始化，记录系统版本、启动结果和诊断摘要 |
| 真实 CORE study validation | 用合成或已批准的多域 SDTM 数据执行 Full Study，覆盖 XPT 与 SAS7BDAT。记录输入格式、SDTMIG 版本、CORE 版本、rules revision/hash、代表性规则的预期命中与实测结果 |
| 结果与导出 | 核对界面规则状态、问题数和代表性明细。导出并打开原生 JSON、原生 XLSX 和 Enhanced XLSX，核对内容与运行结果，确认增强工作簿含 `SDTMIG Content` |
| 稳定获取方式 | 独立 Checker 必须通过带版本标签的正式 GitHub Release 提供可下载 ZIP，并明确关联源码完整 commit SHA、版本号、ZIP 文件名和 SHA-256。以目标用户权限实际下载，核对发布摘要和 Windows 11 替代验收所用 ZIP 的摘要，并记录下载入口和安装前提。GitHub Actions 临时 Artifact 仅用于构建验证，不能作为退役所需的正式获取渠道 |

通过后冻结移除前最后一个可回退的 Viewer commit，并登记可取得的 CDISC-only／组合 ZIP、其 SHA-256 和回退方法。切换发生回归时可使用冻结 ZIP 或从该 commit 恢复构建。验收记录使用脱敏证据。

### 迁移通用包残留校验

将 `scripts/cdisc_rules_bundle.py` 的 Base 残留检查迁到通用 Windows 包校验器，拟新增 `scripts/verify_windows_bundle.py`。旧版支持 CDISC 的构建仍使用原正向校验，直到对应版型退役。 [原包校验脚本](https://github.com/Catppl/sas7bdat-viewer/blob/6942a77c02d2ca9901047c04c5e18dd45781c93f/scripts/cdisc_rules_bundle.py)

- 按已知旧打包路径和专用文件名检查 `cdisc-rules-checker-manifest.json`、`cdisc-sidecar/`、`CdiscRulesChecker.exe`、CORE 树、rules/cache、`core-rule-catalog.json`、`core-python/`、`cdisc-runtime/` 和专属配套资源。统一处理路径分隔符和大小写，覆盖脱离旧目录单独残留的文件，允许 Viewer/P21 自有的通用目录与依赖。
- 对 Base、P21 的待压缩目录及最终 ZIP 运行同一校验。CI 在上传前复核最终 ZIP。发现残留时报告版型、类别和相对路径，以非零退出码阻止出包或发布。P21 现有 manifest、相对路径、协议和 SHA-256 校验继续执行。

### 删除 Viewer CDISC 集成

替代验收、基线冻结和通用校验迁移完成后，从 `MainWindow` 移除 CDISC 专用导入、manifest 探测、菜单、host 生命周期及 `_handle_cdisc_locate_request`。删除 CDISC 专用目录、runtime 安装器、构建规格、规则及资源、CDISC 构建开关和专用测试。旧脚本删除与引用调整在同一交付中完成。

### Windows 出包与发布

| 命令 | 产物 |
| --- | --- |
| `.\scripts\build_windows.ps1` | `SASDataViewer-Windows-x64.zip` |
| `.\scripts\build_windows.ps1 -IncludeP21` | Base ZIP 和 `SASDataViewer-P21-Windows-x64.zip` |
| `.\scripts\build_windows_all.ps1` | 同时生成 Base 和 P21 |
| `.\scripts\build_windows_all.ps1 -IncludeValidationData` | Base、P21，以及单独的 `dist/validation/SASDataViewer-ETFL-ValidationData.zip` 和同目录的 `SASDataViewer-ETFL-ValidationData.zip.sha256` |

`build_windows_all.ps1` 复用一次主构建并保留 `-RecreateVenv`。两种程序 ZIP 默认和开启验证数据开关时均无 ETFL。独立数据 ZIP 沿用 `validation_data/etfl/` 结构，包含 `adam`、`metadata`、`reference`、`SOURCE.md` 和 `LICENSE.siera`。用户解压数据后可从任一 Viewer 版打开其中的 XPT。

对生成完毕的 ETFL ZIP 计算 SHA-256，将 ZIP 文件名和摘要写入同目录的 `.zip.sha256`。验证记录关联 `SOURCE.md` 中的上游固定版本或 commit、ETFL ZIP SHA-256，以及被验证的 Viewer/Table Builder 源码 commit。corpus 内容变化时，即使 ZIP 名称相同，也须重新生成并登记新摘要。此前的验证记录仍关联当时的摘要。

CI 保留 `main` push、自动 tag、Pre-release 和人工正式发布流程，默认构建 Base/P21。两个程序 ZIP 作为独立下载资产，普通 Release 的 `SHA256SUMS.txt` 只列这两项。构建、上传、校验和发布共用明确的文件名单。显式通过 CI 构建时，ETFL ZIP 和其 `.zip.sha256` 一起归入单独的验证 artifact，并使用自己的校验记录。

### 文档处理

中英文 README 的现行说明统一指向独立 Checker 已通过验收的正式 GitHub Release，并更新两包构建与 ETFL 使用方式。同步 `AGENTS.md` 的目录与测试范围。退役后为旧 sidecar 和 Phase 2 条目追加实际退役日期、版本和 `Retired` 状态，为旧四包发布条目追加 `Superseded`。Windows acceptance 追加新版用例，保留历史事实、测试结果和未完成项。指向已删源码的历史链接固定到确实包含该路径的完整 commit。 [固定旧入口示例](https://github.com/Catppl/sas7bdat-viewer/blob/6942a77c02d2ca9901047c04c5e18dd45781c93f/sidecars/cdisc-rules-checker/src/cdisc_rules_checker/app.py)

## 6. UI 行为

- 切换后，Base 和 P21 都移除 `Tools > CDISC Rules Check`，旧 CDISC manifest 不触发安装或进程启动。CDISC 结果直接跳回 Viewer 的定位随其 IPC 一同退役。
- Base 不含 P21 入口或进程。P21 版继续由有效 manifest 控制 Tools 入口并按需启动。损坏的 P21 manifest 或 EXE 按现有规则阻止 P21 启动。两版均保留 Viewer 浏览、筛选及数据集比较的来源定位。

## 7. 数据与状态

用户源数据、导出的 JSON/XLSX、旧报告、runtime 和本地缓存继续保留。无需迁移配置或数据库。升级说明采用新目录解压，避免叠加旧版 onedir。ETFL 源目录、数据、来源版本和许可证继续随源码保留。P21 会话快照、结果文件和临时清理沿用现有机制。

## 8. 异常与边界

显式生成 ETFL 数据包而 corpus 缺失时，报告 `validation_data/etfl` 路径并使验证数据任务失败。普通两包的构建和发布无需 ETFL。预期 ZIP 缺少、校验值不匹配或出现混包时，阻止新 Pre-release。

## 9. 文件清单

| 操作 | 文件或目录 |
| --- | --- |
| 新增通用包检查 | `scripts/verify_windows_bundle.py` |
| 删除 | `clinical_data_viewer/integrations/cdisc/`、`sidecars/cdisc-rules-checker/`、`scripts/build_windows_cdisc.ps1`、`scripts/cdisc_rules_bundle.py`、`tests/test_cdisc_integration.py`、`tests/test_cdisc_packaging.py` |
| 调整 | `clinical_data_viewer/ui/main_window.py`、`scripts/build_windows.ps1`、`scripts/build_windows_all.ps1`、`.github/workflows/windows-build.yml`、`tests/test_sidecar_isolation.py`、`tests/test_packaging.py` |
| 重点回归 | `SASDataViewer.spec`、`scripts/p21_bundle.py`、`tests/test_p21_packaging.py`、`tests/test_p21_integration.py`、`sidecars/p21-issue-explorer/tests/` |
| 施工时同步 | `README.md`、`README.en.md`、`AGENTS.md`、`docs/windows-acceptance.md` 及相关退役计划的状态和历史链接 |

## 10. 测试策略

1. **打包校验。** 用 Base 和 P21 的合成目录及 ZIP 分别验证干净包通过。单独注入旧 manifest、sidecar、没有 manifest 的 CORE、rules、catalog 或 runtime，逐类断言拦截并指出路径。保留正常的 P21 runtime 与 manifest 完整性用例。
2. **ETFL 与 CI。** 覆盖普通构建、显式数据构建、corpus 缺失和复用输出目录。

   - 读取实际 ETFL ZIP，断言 `validation_data/etfl/` 下包含 `adam`、`metadata`、`reference`、`SOURCE.md` 和 `LICENSE.siera`，并验证两种程序 ZIP 均无 ETFL。
   - 断言生成 `.zip.sha256`，重新计算最终 ZIP 并核对摘要。校验文件缺失或摘要不匹配时，验证数据任务应失败。
   - 修改合成 corpus 后以同名 ZIP 重建，断言 SHA-256 变化。检查新验证记录关联上游固定版本或 commit、新 ZIP 摘要和 Viewer/Table Builder commit。
   - 验证独立 ETFL artifact 同时包含 ZIP 和校验文件。旧 CDISC ZIP、ETFL ZIP、其校验文件和陈旧清单都不得混入普通 Base/P21 Release 或其 `SHA256SUMS.txt`。

3. **Viewer 与 P21。** 验证旧 CDISC manifest 被忽略，有效 P21 包按需启动且损坏包校验失败。回归搜索／筛选、来源定位及 P21 IPC、快照、匹配、结果视图、导出和清理。执行 Viewer/P21 unittest 和项目规定的适用 Ruff、format、compileall、`git diff --check`。

## 11. 验证策略

替代验收时，登记独立 Checker 的正式 GitHub Release 链接、版本号、源码 commit、ZIP 文件名和公布的 SHA-256。实际下载 ZIP 并重新计算摘要，与发布值及 Windows 11 实机所用 ZIP 的摘要一并核对。

从干净检出构建 Windows x64 Base 和 P21，实际核对 ZIP 内容、P21 EXE 摘要与校验清单。验证独立 ETFL ZIP 的必备目录和文件，重新计算 SHA-256 并比对 `.zip.sha256` 文件。将 `SOURCE.md` 中的上游固定版本或 commit、验证所用 ETFL ZIP SHA-256 和 Viewer/Table Builder commit 记入同一份验收记录。同名数据包更新后以新摘要登记验证结果。

在无 Python、无项目源码的 Windows 11 x64 环境分别完整解压启动两包，打开 SAS7BDAT/XPT，验证 P21 报告流程、通用来源定位和独立解压的 ETFL XPT。经明确授权触发 Actions 后，从新 Pre-release 分别下载两包并校验。构建、自动化、实机验收和发布证据分别记录。

## 12. 性能与诊断

一次全量构建执行一次 Viewer 冻结和一次 P21 冻结，ETFL 单独压缩。记录构建时间、两种 ZIP 大小与 SHA-256。包校验失败时保留含版型、路径和错误原因的构建日志。

## 13. 风险与控制

| 风险 | 控制 |
| --- | --- |
| 临时 Artifact 过期，或实测 ZIP 与用户下载件不同，旧入口已消失 | 正式 GitHub Release 提供可校验的同一 ZIP，五项替代证据齐全后才退役，冻结旧包和 commit 供回退 |
| 删除旧脚本后 CDISC 残留重新进入新包 | 先迁移通用校验，再删除脚本，对待打包目录与最终 ZIP 跑回归 |
| 使用 ETFL 必须下载 P21，普通 ZIP 增大 | ETFL 独立分发，Base/P21 都可使用解压后的数据 |
| 同名 ETFL ZIP 的数据变化后误用旧验证结果 | 为最终 ZIP 生成独立 SHA-256，验证记录同时绑定上游固定版本、数据摘要与 Viewer/Table Builder commit |
| 历史验收被误读，源码链接失效 | 记录实际退役日期，保留历史结果并使用固定 commit 链接 |
| P21 或共享来源定位回归，或发布脚本仍找四包 | 保留既有回归，把删除、构建和资产清单调整作为同一交付 |

## 14. 施工顺序

1. **完成独立 Checker 替代验收。** 登记同一发行包的五项通过证据。
2. **冻结旧 Viewer CDISC 基线。** 保存移除前完整 commit、旧 ZIP 和 SHA-256。
3. **迁移包残留校验。** 先在现有构建上接入通用校验并通过 Base/P21 自动化。
4. **移除 Viewer CDISC sidecar。** 删除专用入口、IPC、源码、资源和旧打包工具。
5. **更新两包构建、CI 和文档。** 同步删除后的引用，核对 Base/P21、独立 ETFL 数据包和发布清单，运行完整回归。
6. **完成 Windows 11 实机回归。** 使用实际两包验收 Viewer 和 P21，另行核对经授权触发的 CI 产物和资产清单。

## 15. 验收条件

- [ ] 移除前，独立 Checker 的带版本标签的正式 GitHub Release 提供可下载 ZIP，明确源码 commit、版本号、ZIP 文件名和 SHA-256。实际下载后重算的 SHA-256 与 Release 公布值及 Windows 11 实机验收所载值一致。临时 Actions Artifact 仅计作构建证据。
- [ ] 同一正式 Release ZIP 的 Windows x64 构建、Windows 11 启动、真实 CORE study validation、结果及导出均有通过证据。
- [ ] 移除前冻结的 Viewer CDISC commit 和旧 ZIP 可追溯，回退说明及 SHA-256 齐全。
- [ ] Base 和 P21 的打包目录及最终 ZIP 均通过通用校验，各类残留注入均被拦截。Viewer 已移除 CDISC 集成和专用打包工具。
- [ ] Viewer 和 P21 自动化回归通过。实际 Windows x64 构建生成两个程序包并记录各自的 SHA-256。
- [ ] 两包分别完成 Windows 11 实机验收。Viewer 浏览和定位可用，P21 仍能按需启动、匹配、导出及关闭。
- [ ] 普通及带开关生成的程序 ZIP 均无 ETFL。独立数据 ZIP 含 `adam`、`metadata`、`reference`、`SOURCE.md` 和 `LICENSE.siera`，解压数据可从任一版 Viewer 使用。
- [ ] ETFL ZIP 生成后已计算并记录独立 SHA-256，`.zip.sha256` 与实际 ZIP 一致。验证证据能追溯上游固定版本或 commit、ETFL ZIP SHA-256 和 Viewer/Table Builder commit。corpus 内容发生变化时，同名 ZIP 产生新摘要且验证记录体现该变化。
- [ ] 新 Pre-release 提供两个独立下载的程序 ZIP，与 `SHA256SUMS.txt` 一致。ETFL ZIP 和其校验文件独立管理，均不进入该清单。双语 README 指向已验证的独立 Checker 正式 GitHub Release，历史文档标明退役状态且源码链接可追溯。

## 计划依据

已从本地仓库核对源码边界、P21 的独立接口、旧包校验、四包 CI、ETFL 来源和独立 Checker 的构建入口。替代门槛证据、新包构建和实机验收仍待取得。

## [2026-12-08 luna5.6 high] 当前施工记录

### 独立 Checker 替代门槛核查

- 独立仓库 `Catppl/CDISC-Rules-Checker` 当前本地基线为 `75e7430`。其 `README.md` 仍明确记录 Windows x64 构建、真实 CORE 对照、Windows 目标机验收和正式发布尚未完成。
- 通过 GitHub 仓库接口核查，当前没有任何正式 GitHub Release。现有 `.github/workflows/windows-build.yml` 只构建并上传临时 Actions Artifact `CDISC-Rules-Checker-Windows-x64` 和 `SHA256SUMS.txt`，没有 versioned Release 资产。
- 因此“稳定获取方式”未通过；临时 Artifact 不能替代正式 Release。Windows 11 启动、真实 CORE study validation、结果/导出核对和同一正式 ZIP 的 SHA-256 证据也尚未形成闭环。
- 本次只做了只读核查，没有修改独立 Checker，也没有触发 GitHub Actions、创建 Release 或删除 Viewer sidecar。

### 本次测试与限制

- 尝试在当前 macOS 开发机运行独立 Checker 的完整 unittest。由于当前环境未安装独立项目依赖且未配置其 Python 3.12 虚拟环境，测试加载阶段出现 `ModuleNotFoundError`（包括 `cdisc_rules_checker`、`openpyxl` 和 `pandas`），另有依赖这些模块的编排测试失败；该结果不作为独立 Checker 通过证据。
- macOS 本地构建或 fake-engine smoke test 不能替代 Windows 11 x64、真实 CORE、正式 Release ZIP 或用户实机证据。

### 施工状态与下一步

- 阶段 1“独立 Checker 替代验收”仍为 `[ ]`，阶段 2 至阶段 6 均不得提前施工。
- 在取得正式 versioned GitHub Release、对应 ZIP 的 SHA-256、Windows 11 实机启动、真实 XPT/SAS7BDAT CORE validation、结果与三类导出核对证据后，才冻结 Viewer CDISC 回退基线并进入通用残留校验迁移。
- 在替代门槛满足前，Viewer 的 CDISC sidecar、入口、资源和四包发布流程继续作为可回退基线保留。

### [2026-12-08 luna5.6 high] 独立 Release 渠道施工进展

- 独立 `CDISC-Rules-Checker` 已新增 `.github/workflows/windows-release.yml`，并在本地提交 `6125bf6`。该 workflow 只接受严格的 `vMAJOR.MINOR.PATCH` tag，复用 Windows 3.12 构建，核对 ZIP 与 `SHA256SUMS.txt`，再创建包含版本、源 commit、ZIP 文件名和 SHA-256 的正式 GitHub Release。
- 同步新增独立 workflow 的静态回归测试 `tests/unit/test_release_workflow.py`，当前 focused tests `3/3 PASS`；YAML 解析、Python compileall 和 `git diff --check` 通过。
- 该提交随后已推送并从 GitHub 远程复核可见：`6125bf6d67de26a7e2ca1703f5b0fa095b6025ed`。由于 workflow 只监听严格 `vMAJOR.MINOR.PATCH` tag，普通分支 push 没有产生 workflow run；GitHub Releases 仍为空。正式 Release、Windows 11、真实 CORE、导出和用户实机证据仍未完成，因此替代门槛仍为 `[ ]`，Viewer CDISC sidecar 与四包回退基线继续保留。

### [2026-12-08 luna5.6 high] 独立 Release workflow 远程推送复核

- 独立仓库远程已确认包含提交 `6125bf6d67de26a7e2ca1703f5b0fa095b6025ed`（`add versioned Windows release workflow`），本地独立仓库状态为 `main...origin/main`，没有未推送提交。
- 该 workflow 仅监听严格的 `vMAJOR.MINOR.PATCH` tag；本次普通分支 push 没有产生 workflow run，这是预期行为，不代表 Windows 构建失败。
- 远程 GitHub Releases 当前仍为空，尚未创建正式 versioned Release；因此“稳定获取方式”替代门槛仍未通过。Windows 11 实机、真实 CORE study validation、结果/三类导出和同一正式 ZIP 的 SHA-256 闭环也仍未形成。
- 本次只完成远程状态核对和记录同步，没有创建 tag、触发 Release、删除 Viewer CDISC sidecar 或改变 Viewer 的四包回退基线。

### [2026-12-08 luna5.6 high] 用户确认：Viewer 与独立 Checker 完全解耦

- 用户确认移除完成后，SASDataViewer 不需要实现、启动、安装、调用或关联独立 CDISC Rules Checker。Viewer 不保留 CDISC 菜单、manifest 探测、IPC、记录跳转、运行时资源或任何自动关联；独立 Checker 作为单独 Windows 应用维护和运行。
- 用户进一步确认不等待正式 GitHub Release 才开始 Viewer 施工。本项修订仅取消“正式 Release”作为 sidecar 移除的前置阻塞，不降低 Windows 11、真实 CORE、结果/导出、ZIP SHA-256 和 Viewer/P21 回归等验证要求。
- 在正式 Release 尚未创建时，独立 Checker 的替代证据可绑定到已推送的独立仓库 commit、对应构建产物和 SHA-256；Actions Artifact 仅作为当前施工验证输入，不能被描述为正式用户分发渠道。正式 Release 保留为后续独立应用发布工作，不再阻塞本计划的 Viewer 解耦施工。
- 当前执行顺序调整为：冻结 Viewer 回退基线 → 迁移并验证通用包残留校验 → 删除 Viewer CDISC 集成及资源 → 两包构建/CI/文档更新 → Windows 11/P21 回归；独立 Checker 的正式 Release 继续单独跟踪。
