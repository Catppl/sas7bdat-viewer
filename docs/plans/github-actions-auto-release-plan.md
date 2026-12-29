# GitHub Actions 自动构建与 Pre-release 施工计划

状态：已确认，实施中；GitHub Actions 实跑、验证数据包和 Windows 11 验收待执行

## 1. 目标

在现有 Windows 自动构建 workflow 的基础上，形成可追溯的候选发布流程：

1. GitHub Actions 在 Windows runner 上执行完整测试和四版本打包。
2. 构建成功后自动创建 GitHub Pre-release。
3. 四个 Windows ZIP 作为独立 Release assets 上传，用户可以分别下载。
4. 人工在 Windows 11 上验收通过后，再创建对应的正式 Release。
5. 保留现有单个构建脚本、四版本隔离逻辑和手工打包能力。

本计划只涉及 CI/CD 和发布物管理，不修改 Viewer、P21 或 CDISC 的业务逻辑。

## 2. 当前状态

当前已有：

- `.github/workflows/windows-build.yml`；
- push 到 `main` 后自动构建并准备候选发布；
- 自动读取最新正式 tag，生成带日期和 run number 的 `-auto` 版本；
- 自动 Release 目标为 `main` push 触发，不提供单独的手动候选发布入口；
- 使用 Python 3.12 和 `scripts/build_windows_all.ps1`；
- 自动执行 Ruff、compileall、unittest、PyInstaller、sidecar manifest/hash 校验；
- 生成四个 ZIP 和 `SHA256SUMS.txt`；
- 自动发布构建使用 `-IncludeValidationData`，只有最完整的 P21 + CDISC Release asset 包含 ETFL 验证数据；
- 通过 Actions Artifact 在 build job 和 release job 之间传递明确的 ZIP 和 checksum 文件；
- 在发布 job 中将四个 ZIP 作为独立 GitHub Release assets 上传。

当前限制：

- GitHub Actions 实跑尚未完成；
- Windows 11 实机验收尚未完成；
- 正式版本仍由用户手动创建，不增加 promotion workflow。

## 3. 版本号规则

自动候选版本采用基础版本、`auto` 标识、日期和 Actions run number：

```text
v1.0.1-auto.20261203.42
```

含义：

| 部分 | 含义 |
| --- | --- |
| `v1.0.1` | 本次计划发布的目标正式版本 |
| `auto` | GitHub Actions 自动构建候选 |
| `20261203` | 构建日期 |
| `42` | GitHub Actions run number |

正式版本使用不带 `auto` 的 tag：

```text
v1.0.1
```

基础版本不从任意 Git commit message 猜测，而是从 GitHub 仓库中读取最新的正式版本 tag。实施时使用完整 tags checkout，过滤掉带 `-auto` 的候选 tag，按正式 SemVer 选择最高版本。例如最新正式 tag 为 `v1.0.0`，下一次自动候选使用 `v1.0.1-auto.日期.run`；正式发布 `v1.0.1` 后，再下一次候选使用 `v1.0.2-auto.日期.run`。

当前远程仓库最高的正式版本基线为 `v0.90.02`。如果将来仓库尚无正式版本 tag，workflow 必须停止并提示先创建初始正式 tag，不自动猜测初始版本。

## 4. 目标工作流程

```text
push main
    ↓
Windows runner
    ↓
Ruff / compileall / unittest / PyInstaller / sidecar 校验
    ↓
生成四个 ZIP + SHA256SUMS.txt
    ↓
读取最新正式 tag，生成 v1.0.1-auto.日期.run
    ↓
创建 Pre-release
    ↓
四个 ZIP 分别作为 Release assets
    ↓
人工 Windows 11 验收
    ↓
创建 v1.0.1 正式 Release，复用同一 commit 和已验证 assets
```

测试失败、打包失败或 manifest/hash 校验失败时，不得创建 Pre-release。

## 5. Release assets 设计

最终 Release 页面应直接显示以下独立文件：

```text
SASDataViewer-Windows-x64.zip
SASDataViewer-P21-Windows-x64.zip
SASDataViewer-CDISC-Windows-x64.zip
SASDataViewer-P21-CDISC-Windows-x64.zip
SHA256SUMS.txt
```

不把整个 `dist` 目录作为用户下载入口。Actions Artifact 可以保留用于开发调试，但不作为正式分发入口。

每个 ZIP 必须保持现有四版本边界：

- Base 不包含 P21 或 CDISC sidecar；
- P21-only 只包含 P21；
- CDISC-only 只包含 CDISC；
- P21 + CDISC 同时包含两个独立 sidecar；
- 各自 manifest、协议版本、可执行文件和 SHA-256 不得混用。

## 6. 正式 Release 提升方式

自动候选 tag 含有 `-auto`，正式版本不保留 `-auto` 作为正式版本标识。因此正式发布需要：

1. 人工完成 Windows 11 验收；
2. 校验候选 Release 中的 `SHA256SUMS.txt`；
3. 确认正式版本指向候选版本的同一个 commit；
4. 创建 `v1.0.1` 正式 Release；
5. 复用候选 Release 的四个 ZIP 和 checksum，不重新构建；
6. 候选 Pre-release 可以保留为审计记录；项目不自动清理旧的自动候选版本。

正式版本提升暂时由用户在 GitHub UI 手动完成，不增加 promotion workflow。用户应从候选版本对应的同一个 commit 创建正式 tag 和 Release，并重新上传已经验证过的四个 ZIP 与 checksum；不重新构建、不修改构建文件。候选 Pre-release 是否保留不影响正式版本，正式版本页面只使用不带 `-auto` 的 tag。

## 7. Workflow 权限与安全

### 构建 job

- 使用 `windows-latest` 或项目批准的 Windows runner；
- 使用 Python 3.12 x64；
- 权限保持 `contents: read`；
- 继续调用现有 `scripts/build_windows_all.ps1`；
- 不在 workflow 中写入临床数据、路径、凭证或 API Key。

### Release job

- 只在构建和测试成功后运行；
- 单独授予 `contents: write`；
- 只上传 `dist` 中明确的 ZIP 和 `SHA256SUMS.txt`；
- 不把整个 workspace、`.venv` 或临时目录上传；
- Release 名称、tag 和 assets 名称必须来自受控变量；
- 保留 GitHub Actions 日志和 Release asset 的可追溯关系。

## 8. 实施阶段

### P1：Release 版本和资产流程

- 从 GitHub 最新正式 tag 读取基础版本；
- 生成唯一的 `v<version>-auto.<date>.<run>` tag；
- 构建成功后创建 Pre-release；
- 将四个 ZIP 和 checksum 作为独立 Release assets；
- 保留当前 Actions Artifact 供调试。

### P2：正式版本提升

- 人工在 GitHub UI 验收候选 Pre-release；
- 从候选版本对应的同一个 commit 创建正式版本 tag；
- 将已验证的四个 ZIP 和 checksum 上传到正式 Release；
- 不重新构建；
- 记录候选版本与正式版本的 commit、assets 和 checksum 映射。

### P3：发布清理与文档

- 在中英文 README 中写明自动候选版本和正式发布流程；
- 更新 Windows 验收清单；
- 说明 Actions Artifact 与 Release assets 的区别；
- 约定旧 Pre-release 的保留和清理方式。

## 9. 自动化测试与验收

### Workflow 验证

- push 到测试分支时不会创建正式 Release；
- push 到 `main` 时能完成四版本构建；
- 任一步骤失败时不会生成 Release；
- 四个 ZIP 在 Release 页面分别显示；
- `SHA256SUMS.txt` 与实际 ZIP 一致；
- 自动 tag 唯一，不覆盖已有候选版本；
- 重复运行能生成新的日期/run 组合。

### Sidecar 隔离验证

- Base 不加载或启动任何 sidecar；
- P21-only 不包含 CDISC；
- CDISC-only 不包含 P21；
- 组合包包含两个独立 sidecar；
- manifest、协议版本、路径和 hash 不交叉引用。

### Windows 11 人工验收

- 四个 ZIP 分别完整解压并启动；
- CDISC runtime 安装、复用和 CORE 验证正常；
- P21 sidecar 启动、关闭和报告导出正常；
- 文件关联、Unicode 数据和临床数据只读行为正常；
- 只有人工验收通过后才创建正式 Release。

## 10. 已确认决策

已确认：

1. 基础版本从 GitHub 最新正式 tag 自动读取，排除 `-auto` 候选 tag；
2. 正常 `main` push 自动构建并创建候选 Pre-release；
3. 自动 Release 流程不要求用户手动触发；失败运行只使用 GitHub 的重新运行功能排查或恢复；
4. 正式版本使用不带 `-auto` 的 tag；
5. 旧自动 Pre-release 不自动清理；
6. 正式版本提升目前由用户在 GitHub UI 手动完成，不增加 promotion workflow。

自动触发方式：每次 `main` 成功 push 后按同一版本规则创建新的 Pre-release。用户不需要打开 Actions 页面或填写版本号。正式版本提升仍保留人工操作。

上述决策已确认并进入实施；正式版本提升仍保留人工操作，自动候选版本不提供单独的手动发布入口。

## Release artifact naming and scope refinement — 2026-12-29

[2026-12-29 gpt-6-sol unspecified] The current release workflow no longer uses
the historical four-package terminology recorded above. The user-facing
artifacts are Standard (`SASDataViewer-Standard-Windows-x64.zip`), P21
(`SASDataViewer-P21-Windows-x64.zip`), and standalone Base
(`SASDataViewer-Base-Windows-x64.zip`). The main workflow builds and publishes
all three; the independent Base workflow is manual-only. Earlier artifact names
and four-package acceptance wording remain historical records and are not the
current release contract.
