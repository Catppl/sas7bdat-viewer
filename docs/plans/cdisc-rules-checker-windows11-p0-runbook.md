# CDISC Rules Checker Windows 11 P0 验证手册

状态：待在干净 Windows 11 x64 环境执行

日期：2026-12-01

## 1. 验证目标

Windows 11 是唯一目标平台。P0 分成两个不同门槛：

1. **P0-A：源码环境验证**——确认 Verisian CORE SQL Engine 在 Windows 11 上能够运行 XPT、SAS7BDAT、完整规则集、取消和清理。
2. **P0-B：独立 bundle 验证**——确认目标机不安装 Python、PostgreSQL、compiler 或开发工具时，打包后的 CDISC sidecar 仍能完成同样流程。

P0-A 通过只能说明 Engine 可用；只有 P0-B 也通过，才证明最终用户安装方式可行。

## 2. 固定验证版本

不得使用上游 `main` 临时最新代码。固定：

```text
Repository: verisianHQ/cdisc-rules-engine
Release:    v1.0.0
Commit:     4a734105540a83f1df80d061df5049bd4b6bda4d
Python:     3.12.x, Windows x64
Engine:     SQL Engine
Rules:      release bundled core-contributor cache
Standard:   SDTMIG 3.4
```

保存以下追溯信息：

- Engine source archive SHA-256。
- requirements 文件 SHA-256。
- rules/cache 目录清单和 SHA-256。
- Windows 版本与 OS build。
- CPU architecture。
- 测试开始时间和执行人。

PowerShell 示例：

```powershell
Get-ComputerInfo | Select-Object WindowsProductName, WindowsVersion, OsBuildNumber, OsArchitecture
Get-FileHash .\cdisc-rules-engine-v1.0.0.zip -Algorithm SHA256
Get-FileHash .\requirements.txt -Algorithm SHA256
```

## 3. P0-A：源码环境验证

### 3.1 建立隔离环境

P0-A 可以在测试机使用 Python 3.12，但不得写入 SASDataViewer 的现有环境。

```powershell
py -3.12 -m venv .p0-venv
.\.p0-venv\Scripts\python.exe -m pip install --upgrade pip
.\.p0-venv\Scripts\python.exe -m pip install -r .\requirements.txt
.\.p0-venv\Scripts\python.exe -m pip check
New-Item -ItemType Directory -Force .\p0-input, .\p0-output | Out-Null
```

预期：

- `pip check` 输出 `No broken requirements found.`
- 不要求单独安装 PostgreSQL。
- `pgserver`、`psycopg2-binary`、`pyreadstat`、`pyarrow` 均安装为 Windows wheel。

失败含义：

- 找不到 wheel：依赖不能直接打包，需要调整固定版本或打包方案。
- 需要 compiler：不符合最终目标机无开发环境的方向。
- `pip check` 有冲突：不能继续做 Engine 结果验收。

### 3.2 CLI 自检

```powershell
$Python = ".\.p0-venv\Scripts\python.exe"
& $Python .\core.py version
& $Python .\core.py list-rule-sets
& $Python .\core.py list-rules -s sdtmig -v 3-4 | Out-File .\p0-output\sdtmig-3-4-rules.json -Encoding utf8
& $Python .\core.py validate --help
```

预期：

- version 为 `1.0.0`。
- 列出 SDTMIG 3.2、3.3、3.4。
- SDTMIG 3.4 规则 JSON 可解析，数量为 562。
- `validate` 帮助显示 `-dp`、`-mem`、JSON、XLSX 等参数。

### 3.3 XPT 单规则测试

输入文件必须使用 Engine 可识别的规范名称 `dm.xpt`：

```powershell
& $Python .\core.py validate `
  -s sdtmig `
  -v 3-4 `
  -dp .\p0-input\dm.xpt `
  -r CORE-000006 `
  -mem `
  -of JSON `
  -rr `
  -o .\p0-output\dm-xpt-one-rule `
  -p verbose_output `
  -l info
```

预期：

- 退出码 0。
- 生成 `dm-xpt-one-rule.json`，扩展名只出现一次。
- `Conformance_Details.CORE_Engine_Version` 为 `1.0.0`。
- Dataset 为 DM。
- 至少一条 issue 含 dataset、row、USUBJID、variable 和 value。

### 3.4 SAS7BDAT 单规则测试

```powershell
& $Python .\core.py validate `
  -s sdtmig `
  -v 3-4 `
  -dp .\p0-input\dm.sas7bdat `
  -r CORE-000006 `
  -mem `
  -of JSON `
  -rr `
  -o .\p0-output\dm-sas7bdat-one-rule `
  -p disabled `
  -l disabled
```

预期与 XPT 相同。若 XPT 成功而 SAS7BDAT 失败，不能进入第一版施工，因为第一版合同明确支持两种输入。

### 3.5 完整 562 条规则测试

```powershell
$Elapsed = Measure-Command {
  & $Python .\core.py validate `
    -s sdtmig `
    -v 3-4 `
    -dp .\p0-input\dm.xpt `
    -mem `
    -of JSON `
    -of XLSX `
    -o .\p0-output\dm-full `
    -p disabled `
    -l disabled
}
$Elapsed | Format-List
```

验收：

- 退出码 0。
- JSON 和 XLSX 都存在并可打开。
- Rules Report 包含 562 条规则。
- 状态只按结构化报告判断，不按 stderr 中是否出现 traceback 判断。
- 缺少其他 domain、Define 或 STF 的规则显示 SKIPPED，并保留 reason。
- 报告中没有无法解释的 EXECUTION ERROR。

### 3.6 Record 映射测试

从 JSON `Issue_Details` 选至少三条：首行、中间行、末行。

逐条核对：

```text
JSON dataset
JSON row
JSON USUBJID
JSON variables/values
原始文件对应 observation
Viewer 原始 source row
```

验收：三条都一致。这里核对的是原始 observation 顺序，不是 Viewer 排序或筛选后的可见行号。

### 3.7 取消与进程清理

测试前记录：

```powershell
Get-Process postgres -ErrorAction SilentlyContinue
```

启动完整校验，在任务管理器或测试 harness 确认临时 `postgres.exe` 已出现后取消 Engine worker。

取消后检查：

```powershell
Start-Sleep -Seconds 2
Get-Process postgres -ErrorAction SilentlyContinue
Get-ChildItem $env:TEMP -Recurse -Filter postmaster.pid -ErrorAction SilentlyContinue
Get-ChildItem .\p0-output\dm-cancelled* -ErrorAction SilentlyContinue
```

验收：

- worker 状态映射成 `Cancelled`。
- 没有残留 `postgres.exe`。
- 没有残留 `postmaster.pid`。
- 不把半成品 JSON/XLSX显示成成功报告。

### 3.8 非规范文件名与 staging

建立包含空格/括号的源文件，例如 `DM final (approved).xpt`。测试分两步：

1. 原名直接传给 Engine，应记录其失败行为。
2. sidecar staging 将它只读链接或复制为 `dm.xpt` 后再运行，应成功。

验收重点不是让 Engine 支持任意文件名，而是证明 staging 不修改源文件且能稳定生成规范文件名。

## 4. P0-B：独立 bundle 验证

P0-B 必须换一台或还原到没有以下软件的干净 Windows 11 x64 环境：

- Python
- Conda
- PostgreSQL
- Visual Studio Build Tools
- Git

### 4.1 bundle 内容

独立 bundle 至少包含：

- sidecar executable/launcher。
- Python 3.12 runtime 或冻结后的 Python modules。
- pgserver 内含的 PostgreSQL binaries 与 libraries。
- SQL Engine code。
- 已批准的 SDTM rules/cache。
- Excel report template。
- LICENSE/NOTICE 与 manifest。

manifest 至少记录：

- bundle version。
- Engine version/commit。
- rules revision。
- 每个关键文件的 SHA-256。
- protocol version。
- 支持的 standard/version/format。

### 4.2 干净机重复测试

不安装任何前置依赖，直接重复 P0-A 的：

- probe/version。
- XPT 单规则。
- SAS7BDAT 单规则。
- 完整 562 条规则与 JSON/XLSX。
- Record 映射。
- 取消与清理。
- 路径含空格、中文、日文和长路径。

### 4.3 lazy sidecar 验证

在 SASDataViewer 中检查：

1. 启动 Viewer 后，任务管理器中没有 CDISC sidecar、Python worker 或 postgres。
2. 仅打开普通数据集时仍没有这些进程。
3. 点击 `CDISC Rules Check` 后只启动 sidecar UI，不启动 postgres。
4. 点击 `Run Validation` 后才启动 Engine worker 和 postgres。
5. 运行完成或取消后 postgres 退出。
6. 关闭 sidecar 后 worker 全部退出。
7. 关闭 Viewer 后 sidecar 和 worker 全部退出。
8. P21 sidecar 行为不受影响。

## 5. 证据包

每次 Windows 11 P0 运行保存：

```text
p0-evidence/<run-id>/
├── environment.txt
├── hashes.txt
├── commands.txt
├── stdout.log
├── stderr.log
├── process-before.txt
├── process-during.txt
├── process-after.txt
├── dm-xpt-one-rule.json
├── dm-sas7bdat-one-rule.json
├── dm-full.json
├── dm-full.xlsx
└── acceptance-checklist.md
```

证据包包含临床记录值时不得提交到 Git。仓库只能保存去标识化 fixture、测试断言和不含患者数据的摘要。

## 6. Windows 11 P0 判定

### GO

同时满足：

- P0-A 全部通过。
- P0-B 在干净 Windows 11 x64 通过。
- XPT 和 SAS7BDAT 均通过。
- JSON/XLSX 结构稳定。
- Record 映射准确。
- cancel/close 后无子进程和数据库残留。
- 用户无需安装 Python/PostgreSQL。

### NO-GO

任一情况发生：

- 依赖用户安装 Python/PostgreSQL 或 compiler。
- Engine 在 Windows 11 无法稳定启动。
- SAS7BDAT 或 XPT 任一种不工作。
- issue row 无法可靠映射回源记录。
- 取消后残留 postgres 或报告被误标为成功。
- bundle 无法固定 Engine/rules revision 或无法验证完整性。

### CONDITIONAL GO

功能可运行，但存在可隔离、可修复且不改变业务范围的问题，例如：

- bundle 体积过大，需要裁剪但不影响规则结果。
- Windows Defender 首次扫描导致冷启动慢，需要明确进度提示。
- 空临时目录残留，可由 sidecar cleanup 安全清除。

CONDITIONAL GO 必须列出整改项和复测门槛，不能直接当作发布通过。
