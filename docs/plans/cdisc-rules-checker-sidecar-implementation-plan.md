# CDISC Rules Checker Lazy Sidecar 施工计划

状态：P0-P5 开发机实现完成；P6 打包流程和组合测试完成，Windows 11 实际构建待执行

更新日期：2026-12-01

## 1. 文档目的

本文规划一个独立于 P21 Issue Explorer 的 `CDISC Rules Checker` lazy sidecar。第一版只使用 Verisian CORE SQL Engine 检查 SASDataViewer 当前打开的单个 SDTM 数据集，查看规则执行状态和问题明细，并在可能时定位回原始数据集记录。

P0-P5 已在开发机完成，P6 的独立打包工具、Windows 构建入口和四种组合测试已经实现。Viewer 仅在独立 manifest 完整性校验通过且明确声明校验可用时显示入口，sidecar 仍按需启动；现有 P21 功能未修改。Windows 11 是唯一最终交付和验收平台，实际 bundle 和干净机运行证据仍待生成。

## 2. 已确认的边界

以下边界已经确认，后续施工不得擅自改变：

1. `P21 Issue Explorer` 和 `CDISC Rules Checker` 是两个分别独立的 lazy sidecar。
2. 两者分别拥有自己的可执行程序、manifest、进程、IPC、UI、测试、打包和升级周期。
3. 安装、启动或关闭其中一个，不得依赖、启动或关闭另一个。
4. 第一版不重构现有 P21 sidecar，不把 CDISC 业务逻辑写入 P21 模块。
5. 第一版固定使用 Verisian CORE SQL Engine v1.0.0 随附、来源于 `core-contributor` 的 SDTM rules；不接入 `cdisc-open-rules`。
6. SASDataViewer 主窗口只保留最薄的 action、host 创建和关闭接入；规则选择、数据 staging、Engine 调用、结果解析等逻辑不得堆入 `main_window.py`。
7. sidecar 必须按需启动，不能增加普通 Viewer 启动和打开数据集的运行负担。
8. 临床数据默认只在本机处理，不得静默上传。
9. 最终目标机只支持 Windows 11；macOS 仅作为开发机预验证环境，不属于交付或验收平台。

## 3. 当前上游事实与施工约束

### 3.1 第一版固定使用 SQL Engine

根据当前上游说明和已确认范围，第一版只保留以下路线：

| 校验范围 | Engine | 规则来源 | 施工含义 |
| --- | --- | --- | --- |
| 当前单个 SDTM 数据集，SDTMIG 3.2/3.3/3.4 | Verisian CORE PostgreSQL/SQL Engine v1.0.0 | Engine 随附的 `core-contributor` rules/cache | 需要独立 Python 3.12 环境和临时 PostgreSQL能力验证 |

参考：

- [CDISC Rules Engine README](https://github.com/cdisc-org/cdisc-rules-engine/blob/main/README.md)
- [CDISC Rules Engine CLI Reference](https://github.com/cdisc-org/cdisc-rules-engine/blob/main/docs/cli-reference.md)
- [Verisian SQL Engine README](https://github.com/verisianHQ/cdisc-rules-engine/blob/main/README.md)
- [cdisc-open-rules README](https://github.com/cdisc-org/cdisc-open-rules/blob/main/README.md)

ADaM、TIG、USDM、SEND、CDISC 官方 pandas/Dask Engine 和 `cdisc-open-rules` 均不属于第一版范围。

### 3.2 Rules 的使用边界

第一版使用 SQL Engine release 随附的 rules/cache：

- Engine 和 rules/cache 固定为批准的 release/revision，并记录 SHA-256。
- 不在运行时拉取 GitHub `main`。
- 不加载 `cdisc-open-rules/Deprecated` 中的 SDTM rules。
- 第一版不提供用户自定义 rule YAML。
- 每次结果必须记录 Engine 版本和 Rules revision，保证结果可追溯。

### 3.3 输入格式差异

Verisian SQL Engine 明确支持 XPT 与 SAS7BDAT。因此：

- 第一版当前活动数据集必须是 XPT 或 SAS7BDAT。
- 不使用 Viewer 当前内部 SQLite cache 作为 Engine 输入。
- 单个数据集检查必须标注为 partial validation；依赖其他 domain、Define 或字典的 rules 可以显示 `SKIPPED`。

## 4. 推荐总体设计

```text
SASDataViewer 主进程
├── Tools → CDISC Rules Check
├── CDISC Host Adapter
│   ├── manifest / SHA-256 validation
│   ├── QProcess lifecycle
│   ├── authenticated QLocalSocket IPC
│   ├── workspace/source-file provider
│   └── result-view/navigation adapter
│
│   独立本机 IPC
▼
CDISC Rules Checker sidecar
├── Validation Setup UI
├── Single-Dataset Staging Builder
├── Verisian CORE SQL Engine Adapter
├── Versioned core-contributor Rules/Cache
├── Engine Worker Process
├── Normalized Result Store
└── Result Explorer UI
```

### 4.1 两层 lazy 启动

1. Viewer 启动时只发现和校验 CDISC sidecar manifest，不启动 sidecar。
2. 用户点击 `Tools → CDISC Rules Check` 时才启动 sidecar UI。
3. 用户在 sidecar 中点击 `Run Validation` 时才启动实际 CORE Engine worker。
4. sidecar 关闭时结束其 Engine worker；Viewer 退出时确保 sidecar 及其子进程全部退出。
5. P21 sidecar 生命周期不受上述操作影响。

### 4.2 为什么不直接复用 P21 SQLite Snapshot

P21 snapshot 是用于 issue 与 Viewer 当前记录匹配的中立 SQLite 合同。CDISC conformance validation 还依赖：

- 原始数据格式与文件名；
- dataset/variable label、type、length 等元数据；
- 多 domain 之间的关系；
- Define-XML、CT 和外部字典；
- Engine 对 split dataset 和 domain 名称的识别规则。

因此 CDISC sidecar 应使用独立的 study staging 目录，不应把 P21 snapshot 当作 Engine 输入。

### 4.3 Single-dataset staging

每次运行建立独立临时目录：

```text
<session-temp>/cdisc-rules/<run-id>/
├── input/
│   └── ae.sas7bdat
├── supplemental/
│   ├── define.xml
│   └── dictionary-paths.json
├── output/
├── logs/
└── run-manifest.json
```

staging 规则：

- 始终使用隔离的流式复制，不使用 hardlink，避免 staging 中的写操作通过 inode 影响源文件。
- 不修改原始数据集。
- 以 domain/split-domain 生成 Engine 能识别的规范文件名。
- 检测不支持的格式、非法文件名及无法确认 domain 的情况。
- 记录源路径、文件大小、修改时间和 SHA-256。
- 运行结束后由 sidecar 负责清理；用户选择保留诊断包时除外。
- Viewer 中仅用于显示的列编码覆盖，第一版不自动写回或替换 Engine 输入。

### 4.4 Engine adapter

SQL Engine adapter 实现以下能力：

- `probe()`：返回 Engine 版本、规则版本和可用能力。
- `supports(standard, version, format)`：判断是否可运行。
- `build_command(job)`：构造命令，但不得通过 shell 拼接用户输入。
- `start(job)`：启动独立 worker process。
- `cancel(job)`：结束 worker 及其子进程。
- `parse_progress()`：将 Engine 输出转成稳定进度事件。
- `parse_result()`：转成统一结果模型。
- `collect_diagnostics()`：只收集必要日志，不记录 API key 或完整患者值。

不建议第一版把 CORE 作为 Python library import 到 Viewer 或 sidecar UI 进程。CLI/worker process 边界更容易隔离 Python 版本、依赖、PostgreSQL、内存和崩溃。

### 4.5 统一结果模型

SQL Engine 的结果进入 sidecar 后转换为以下稳定模型：

```text
run_id
engine_id
engine_version
rules_source
rules_revision
standard
standard_version
dataset_file
domain
core_id
rule_status
message
USUBJID
record
SEQ
variables
values
source_path
```

至少保留四种 rule status：

- `SUCCESS`
- `SKIPPED`
- `ISSUE REPORTED`
- `EXECUTION ERROR`

`SKIPPED` 和 `EXECUTION ERROR` 必须保留原因，不能只显示 issue 数量。

## 5. 已确认的第一版选择

以下选择已经根据用户确认和批准的工作流程冻结。超出这些选择的内容需要重新确认。

| 编号 | 内容 | 第一版决定 | 说明 | 状态 |
| --- | --- | --- | --- | --- |
| C01 | 正式支持范围 | SDTMIG 3.2、3.3、3.4 | 其他标准均不属于第一版 | 已确认 |
| C02 | Engine | Verisian CORE SQL Engine v1.0.0 | 不提供 Engine 选择器 | 已确认 |
| C03 | Rules | release 随附的 core-contributor rules/cache | 第一版不接入 cdisc-open-rules | 已确认 |
| C04 | 检查范围 | Viewer 当前活动的单个数据集 | 不扫描整个 workspace/study | 已确认 |
| C05 | 覆盖说明 | 显示 `Single-dataset partial validation` | 跨 domain/study-level rules 可以 SKIPPED | 已确认 |
| C06 | Standard version | 用户选择 3.2、3.3 或 3.4 | 不从数据内容静默推断 | 已确认 |
| C07 | 检查数据 | 原始 XPT/SAS7BDAT 文件 | Viewer 显示编码覆盖不改写输入 | 已确认 |
| C08 | Define-XML | 可选，由用户选择 | 缺少时相关 rules 显示 SKIPPED | 已确认 |
| C09 | CT package | 可选，由用户从 Engine cache 中选择 | 不静默使用在线最新 CT | 已确认 |
| C10 | 外部字典 | 可选，由用户提供本地路径 | 软件不内置受许可字典 | 已确认 |
| C11 | Rules 更新 | 固定 release/revision | 第一版不在应用内自动更新 | 已确认 |
| C12 | API key | 第一版不需要 | release 已包含 rules、CT 和 metadata | 已确认 |
| C13 | 结果 | sidecar Result Explorer，并可保存原生 XLSX/JSON | 保留 rule status 和 skip reason | 已确认 |
| C14 | Issue 定位 | 尝试定位回当前 Viewer 数据集 | P0 必须先验证 Record 映射 | 已确认 |
| C15 | 报告保留 | 临时保留，用户可 Save As | 不默认永久保存患者数据 | 已确认 |
| C16 | 分发 | 独立可选 CDISC sidecar | 与 P21 sidecar 分别打包和运行 | 已确认 |
| C17 | 自动更新 | 无 | Engine/rules 随批准的软件发布更新 | 已确认 |
| C18 | 取消与超时 | 可取消，无硬性总超时 | 显示进度和停滞警告 | 已确认 |

## 6. 计划新增目录和文件

```text
clinical_data_viewer/
└── integrations/cdisc_rules/
    ├── __init__.py
    ├── manifest.py
    ├── host.py
    ├── protocol.py
    ├── workspace.py
    └── result_view.py

sidecars/
└── cdisc-rules-checker/
    ├── pyproject.toml
    ├── CdiscRulesChecker.spec
    ├── src/cdisc_rules_checker/
    │   ├── app.py
    │   ├── protocol.py
    │   ├── staging.py
    │   ├── models/
    │   ├── engines/
    │   │   ├── base.py
    │   │   ├── sql_engine.py
    │   │   └── cdisc_core.py
    │   ├── rules/
    │   ├── results/
    │   └── ui/
    └── tests/

scripts/
└── cdisc_rules_bundle.py

tests/
└── integration/cdisc_rules/
```

实际施工可以合并过小文件，但不得把 Engine 调用、规则逻辑或结果解析移动到 `main_window.py`。

## 7. IPC 合同草案

沿用已经验证的本机 `QLocalServer/QLocalSocket`、随机 server name、session token、protocol version 和 length-prefixed UTF-8 JSON 方案，但 CDISC 使用独立协议与独立版本号。

建议消息：

sidecar → Viewer：

- `hello`
- `request_workspace_context`
- `request_source_files`
- `open_issue_source`
- `open_result_view`
- `release_run`
- `shutdown_ack`
- `error`

Viewer → sidecar：

- `hello_ack`
- `workspace_context`
- `source_files`
- `source_opened`
- `result_view_opened`
- `shutdown`
- `error`

Engine progress 不需要经过 Viewer；由 CDISC sidecar 自己展示。IPC 不发送整 study 数据，只传本地文件合同、运行状态和用户选择的定位请求。

## 8. 分阶段施工计划

### P0：真实 Engine Windows 11 技术验证

状态：开发机预验证已通过；Windows 11 x64 wheel 可获得；干净 Windows 11 运行验收待执行

工作内容：

- 在独立目录验证 SQL Engine v1.0.0、Python 3.12 和临时 PostgreSQL 启动。
- 分别运行一个 XPT 和一个 SAS7BDAT 单数据集 fixture。
- 验证 release 随附的 core-contributor rules/cache，不接入 cdisc-open-rules。
- 获取 JSON/XLSX 输出并确认字段与状态分布。
- 验证 Engine 正常退出和取消后的子进程与报告清理。
- 验证 CORE `row` 与 Viewer `_source_row` 的编号关系。
- 测量冷启动、热运行内存、磁盘占用和依赖 wheel 可获得性。

开发机已完成的预验证证据（不能替代 Windows 11 验收）：

- 固定 Engine：Verisian CORE `v1.0.0`，commit `4a734105540a83f1df80d061df5049bd4b6bda4d`。
- Python `3.12.16` 隔离环境安装成功，`pip check` 无依赖冲突。
- `pgserver 0.1.4` 在开发机正常启动一次性 PostgreSQL；Windows 11 x64 Python 3.12 wheel 可下载。
- 所有锁定依赖均可获得 Windows x64 Python 3.12 binary wheel。
- XPT 与 SAS7BDAT 均能用 SQL Engine 产生 JSON issue，并保留 `dataset`、`row`、`USUBJID`、variables 和 values。
- 单个 DM 数据集运行 SDTMIG 3.4 的 562 条规则：155 `SUCCESS`、12 `ISSUE REPORTED`、395 `SKIPPED`、0 `EXECUTION ERROR`。
- JSON 和 XLSX 均成功生成；XLSX 包含 Conformance、Dataset、Issue Summary、Issue Details、Rules Report 五类工作表。
- 完整热运行约 2.8 秒，最大 resident set size 约 346 MB；首次冷运行约 10 秒。
- PostgreSQL 启动前及启动后取消均以 143 退出，无 postgres 进程和半成品报告残留。
- 非规范文件名 `dm (1).xpt` 会造成 SQL 表名语法错误，确认必须由 staging 生成规范文件名。
- 详细命令和解释见 [CDISC Rules Checker P0 技术验证记录](cdisc-rules-checker-p0-validation-log.md)。
- Windows 11 正式验收步骤见 [CDISC Rules Checker Windows 11 P0 验证手册](cdisc-rules-checker-windows11-p0-runbook.md)。

完成门槛：

- 至少一条 SDTM issue 可稳定输出并定位到合成源记录。
- 普通 Viewer 不安装 sidecar 时不受影响。
- Windows 11 目标机不需要用户手工安装 Python 或 PostgreSQL；当前 wheel 预检已通过，仍需在干净 Windows 11 机器运行验收。
- 输出明确的 go/no-go 报告；未通过时不进入 P1。

### P1：独立 sidecar 骨架

状态：开发机实现与离屏测试已完成；Windows 11 PyInstaller 构建和人工 UI 验收待执行

- 建立独立 package、UI、manifest 和 PyInstaller spec。
- 建立 sidecar 自己的 Engine worker 管理器。
- 建立 fake Engine，用于不依赖真实 CORE 的 UI 与 IPC 测试。
- 建立 setup 页面、run history 和 diagnostics 页面。
- 此阶段仍不接 Viewer。

已完成证据：

- 新建独立 `sidecars/cdisc-rules-checker` package，未导入 Viewer 或 P21 package。
- 新建 Windows 11 x64 manifest template 和独立 PyInstaller onedir spec。
- `--smoke-test` 和 `--probe-json` 可在不启动 Engine 的情况下运行。
- probe 明确返回 `engine_mode=fake`、`validation_available=false`，不会把 P1 模拟结果伪装为真实校验。
- setup 页面只接受一个 XPT/SAS7BDAT、SDTMIG 3.2/3.3/3.4，并显示 `Single-dataset partial validation`。
- 建立后台 worker、线程安全 cancellation token、session run history 和最小化 diagnostics。
- fake Engine 覆盖 SUCCESS、ISSUE REPORTED 和 SKIPPED UI 状态，但明确使用 `FAKE-*` rule ID 和假 subject/value。
- CDISC sidecar 单元/离屏 UI 测试 15 项全部通过；其中 Qt-free core/engine/manifest/architecture 的 8 项另在隔离 Python 3.12.16 环境通过。
- Viewer 主项目回归运行 535 项：533 项通过；2 项既有 Excel Export UI fixture 因缺少 `display_encodings` 属性失败。本阶段未修改该模块，不越界整改。

仍待 Windows 11 验证：

- 在 Windows 11 使用现有 spec 完成 onedir build 和 packaged `--smoke-test`/`--probe-json`。
- 在 Windows 11 人工确认窗口尺寸、字体、文件选择和取消流程。
- 未打包真实 Engine 的 release manifest 仍不得显示真实校验可用。

### P2：Single-dataset staging 与 capability routing

状态：开发机实现完成；Viewer 提供当前活动数据集的 host 接线属于 P5

- 实现 Viewer 当前活动数据集的 source-file 输入合同。
- 实现规范文件名、domain 确认和只读 staging。
- 实现 SDTMIG 3.2/3.3/3.4 与 XPT/SAS7BDAT capability matrix。
- 实现 Define、CT、dictionary 和 rules revision 配置。
- 生成 `run-manifest.json`。

已完成证据：

- 每次运行创建独立目录，并将任意源文件名规范化为 domain 文件名。
- 流式复制同时计算 SHA-256；取消或异常会清理半成品和运行目录。
- request、Engine 和 probe 均限制 SDTMIG 3.2/3.3/3.4 与 XPT/SAS7BDAT。
- Define-XML、CT package、dictionary path、rules revision 和 rules SHA-256 均进入可追溯合同。
- `run-manifest.json` 记录源文件指纹、staging 路径、配置和 Engine/rules 元数据。

### P3：Engine adapters 与结果标准化

状态：开发机实现完成；Windows 11 子进程树终止行为待实机验收

- 接入批准范围内的 Engine。
- 使用参数数组启动进程，不使用 shell 字符串拼接。
- 实现 progress、cancel、日志裁剪和异常隔离。
- 解析 JSON，并保留原生报告。
- 将不同 Engine 输出写入统一 SQLite result store。

已完成证据：

- CORE 仅通过 argv 数组和 `shell=False` 启动，输入路径不能注入额外命令。
- 实现粗粒度 progress、取消、Windows/Unix 进程树终止、2 MB 日志裁剪和 worker 异常隔离。
- 保留原生 JSON/XLSX，并标准化 Rules、Issues、variable/value 对和运行元数据到 SQLite。
- 真实 CORE v1.0.0 DM fixture 回归得到 155 SUCCESS、12 ISSUE REPORTED、395 SKIPPED 和 385 条 issue details。

### P4：Result Explorer

状态：开发机第一版实现完成；Windows 11 UI 人工验收待执行

- 显示 Rules Report、Issue Summary、Issue Details。
- 允许按 status、domain、CORE ID 和文本筛选。
- 明确显示 `SKIPPED` 与 `EXECUTION ERROR` 原因。
- 显示 Engine/rules/standard/CT/Define/run manifest。
- 实现导出 JSON/XLSX 和诊断包。

已完成证据：

- Rules Report、Issue Summary 和 Issue Details 分页页面已接入 sidecar。
- 支持 status、domain、CORE ID 和全文筛选，并显示 skip reason。
- 显示 Engine、rules revision/SHA-256、standard、CT 和 Define 配置。
- 原生 JSON/XLSX 由用户明确选择位置后复制；默认诊断 ZIP 排除原生报告、SQLite 结果库和 CORE 日志，避免携带记录级值。
- Issue Details 每页最多 500 条，不一次加载全部明细到 table widget。

### P5：Viewer Host 最小接入

状态：开发机实现完成；Windows 11 进程、IPC 和人工定位验收待执行

- manifest 存在且校验通过时注册 CDISC action。
- 点击 action 后才启动 CDISC sidecar。
- 提供当前活动数据集的 source-file 合同。
- 接收 issue 定位请求并打开或定位源记录。
- Viewer 关闭时安全结束 CDISC sidecar。
- 不修改 P21 host、protocol、snapshot 或 sidecar 代码。

已完成证据：

- 新增独立 `clinical_data_viewer.integrations.cdisc` host、manifest 和 protocol；该 package 不导入 P21。
- manifest 同时校验 protocol、`validation_available`、可执行文件 SHA-256、rules revision 和 rules SHA-256；缺失、不可用或被篡改时不注册 action。
- Viewer 只把当前已打开数据集的原始 XPT/SAS7BDAT 路径和 domain 发送给 sidecar，不发送 Viewer SQLite cache。
- host 使用带随机 session token 的本机 `QLocalServer`；协议支持拆包与粘包，未认证请求不能定位数据。
- Issue Details 双击后由 sidecar 请求 Viewer 定位；Viewer 在定位前异步复核源文件 SHA-256，源文件变化时拒绝定位。
- Viewer 关闭时通知并结束 CDISC sidecar；sidecar shutdown 与 socket 生命周期已有离屏测试。
- CDISC/P21 接入保持独立；P5 未修改任何 P21 文件。
- CDISC host 定向测试 8 项中 7 项常规通过，1 项真实本机 socket 往返因 macOS sandbox 限制默认跳过；该项在授权环境单独运行通过。
- sidecar 自动化共 36 项：35 项通过，1 项真实 CORE 环境测试按条件跳过；真实 CORE DM fixture 另行验证通过。
- Viewer 完整回归运行 543 项：538 项通过、3 项按条件跳过、2 项既有 Excel Export UI fixture 因缺少 `display_encodings` 属性失败；错误合同已存在于当前 `HEAD`，P5 未修改 Excel 导出模块，本阶段不越界整改。

### P6：独立打包与组合验证

状态：构建工具与开发机模拟组合验证完成；Windows 11 bundle、packaged CORE probe 和人工组合验证待执行

- 单独构建 `CdiscRulesChecker` bundle。
- 生成独立 manifest 和 executable hash。
- 验证 Base、P21、CDISC、P21+CDISC 组合中各 action 与进程相互独立。
- 验证 sidecar 文件被篡改时拒绝启动，但 Viewer 仍能正常工作。

已完成证据：

- 新增独立 `scripts/cdisc_rules_bundle.py`，不复用或修改 P21 bundle 工具。
- staging 强制要求完整 sidecar onedir、含 `core.py` 与固定 `requirements.txt` 的 CORE 根目录、位于 CORE 根目录中的 rules/cache 和非空 rules revision；仅完整 portable 模式额外要求根目录含 `python.exe` 的 runtime。
- 生成 manifest 时从打包后的文件计算 sidecar executable 和 rules tree SHA-256；Viewer discovery 会再次验证两者，任一内容被修改时不注册 CDISC action。
- Windows 构建脚本新增显式 `-IncludeCdisc`，CDISC 扩展要求 Python 3.12；缺少 CORE/rules 或对应 runtime mode 的必要输入即停止，不生成降级为 fake Engine 的发布包。
- 打包流程会对冻结 sidecar 做 smoke test 并验证 bundle；portable 模式在构建机运行 packaged CORE probe，Thin 模式在目标机首次安装后运行同一版本门槛。
- Base、P21-only、CDISC-only、P21+CDISC 四种目录组合已用独立 manifest/目录模拟验证；两种 sidecar 的 verifier 互不替代。
- executable 或 rules 内容被修改后 bundle verifier 均拒绝通过；基础包无 CDISC manifest 时仍通过并隐藏入口。
- P6 原定向测试 20 项中 19 项通过、1 项真实本机 socket 条件跳过；加入 Thin 模式后 sidecar 41 项中 40 项通过、1 项真实 CORE 条件跳过，打包定向测试 10 项全部通过。
- Viewer 全量回归运行 549 项：544 项通过、3 项按条件跳过、2 项既有 Excel Export UI fixture 因缺少 `display_encodings` 属性失败；P6 未修改 Excel 导出模块。

Thin 现场安装扩展：

- 新增 `managed-pip` runtime mode；默认简化打包脚本不再复制约数百 MB 的 Python runtime，完整 `bundled` 模式仍保留。
- 首次使用时只在 `%LOCALAPPDATA%\SASDataViewer\components\cdisc-runtime\<runtime-id>` 创建专用 venv，不修改系统 Python site-packages。
- pip 安装固定 CORE `requirements.txt`，显式使用 `--trusted-host pypi.org` 与 `--trusted-host files.pythonhosted.org`。
- runtime ID 和完成标记绑定 requirements SHA-256、Python 3.12 与 CORE 1.0.0；依赖未变化时跨 Viewer 更新复用。
- 安装后必须运行 `core.py version` 并严格返回 `1.0.0`；失败或取消时不写完成标记并清理不完整 runtime。
- Thin bundle manifest 记录 runtime mode、requirements SHA-256、trusted hosts 与固定安装参数；bundle verifier 检查该合同且确认包内没有 `core-python`。

仍待 Windows 11：

- 使用批准的 CORE v1.0.0 和固定 rules/cache 实际执行 `build_windows_cdisc.ps1`。
- 在目标机验证 Python 3.12 检测、trusted-host pip 安装、CORE 1.0.0 probe、第二次启动不重复安装，以及 requirements 改变后不误复用旧 runtime。
- 保存 EXE、rules tree、ZIP SHA-256 和 packaged probe 输出。
- 分别运行 CDISC-only 与 `-IncludeP21 -IncludeCdisc`，确认菜单、进程树和关闭行为。

### P7：Windows 11 人工验收

- 在干净 Windows 11 环境运行完整流程。
- 验证企业代理、无网络和没有 CDISC API key 的行为。
- 验证日文/Unicode 数据、长路径、空格路径和只读网络盘。
- 验证大 study、取消、Viewer 关闭和系统重启后的清理。
- 验证原有 Viewer、P21、Batch Run、Table Builder 等不受影响。

## 9. 测试要求

### 9.1 Viewer 回归

- 没有 CDISC manifest 时不创建 host、不启动进程。
- 有 manifest 但用户未点击时不启动进程。
- CDISC sidecar 启动失败不导致 Viewer 退出。
- P21 action 与 P21 进程行为保持不变。
- 正常 SAS7BDAT/XPT 打开、筛选和编码显示不受影响。

### 9.2 Manifest 与安全

- 协议版本不匹配时拒绝启动。
- executable path 逃逸 sidecar 目录时拒绝启动。
- SHA-256 不匹配时拒绝启动。
- session token 错误时断开 IPC。
- 日志和 diagnostics 中不得出现 API key。

### 9.3 Staging

- XPT、SAS7BDAT、不支持的格式和非法文件名。
- Unicode、日文、空格和长路径。
- 隔离流式复制不能修改源文件，并能处理 Unicode、空格和长文件名。
- 源文件变化时运行指纹变化。
- 取消和异常后清理临时目录。

### 9.4 Engine adapters

- fake Engine 的成功、SKIPPED、issue、execution error、hang 和 crash。
- 真实 Engine 的合成 study 回归 fixture。
- 命令参数保持数组边界，特殊字符不能注入额外命令。
- cancel 能结束子进程树。
- 不支持的 standard/format 在运行前阻止，并给出明确原因。

### 9.5 结果与 drilldown

- 同一 issue 多 variable/value 的保留方式。
- Record 编号基准和当前源文件映射。
- 已打开与未打开数据集的定位流程。
- 找不到源文件或源文件已变化时不错误定位。
- 大量 issue 使用分页/虚拟化，不能一次把全部值塞进 IPC。

## 10. 安全、隐私与许可证

- 校验默认完全在本机运行。
- 只有用户明确执行 rules/cache 更新时才允许访问 CDISC 服务。
- CDISC Library API key 使用系统安全凭据，不写入配置 JSON、日志、Git 或 IPC。
- sidecar 不记录完整患者数据；诊断包默认对患者值做最小化处理。
- MedDRA、WHODrug 等受许可字典由用户提供路径，软件不复制、不上传、不随安装包分发。
- Engine 和 open-rules 当前使用 MIT license，但构建时仍需保留对应版权和许可证文件。

## 11. 非目标

第一版不包含：

- 替代统计编程 QC 或人工临床 review。
- 宣称等价于商业 Pinnacle 21 Enterprise/Community。
- 自动修复 CDISC issue。
- 自动修改原始数据集或 Define-XML。
- 启动时自动更新 Engine/rules。
- 将 P21 report 解析和 CDISC rules execution 合并成同一 sidecar。
- 对上游尚未成熟的 ADaM/SEND 规则做完整性承诺。

## 12. 完成定义

只有同时满足以下条件，第一版才可标记完成：

1. 第 5 节已完成用户确认并写回最终选择。
2. P0 开发机预验证与干净 Windows 11 运行验收通过。
3. sidecar 未启动时 Viewer 的启动时间和普通打开流程没有可观察退化。
4. 支持范围、Engine、Rules revision 和 partial validation 状态在 UI 与报告中清晰可见。
5. 合成 study 的 issue、SKIPPED 和 execution error 均能正确显示。
6. issue drilldown 不会定位到错误记录。
7. cancel/close/crash 不遗留 Engine 或 PostgreSQL 子进程。
8. Base、P21、CDISC、P21+CDISC 组合验证通过。
9. Viewer、P21 和 CDISC 各自测试通过，且没有改动未授权模块。
10. 干净 Windows 11 人工验收完成并记录证据。

## 13. 批准门槛

第一版范围已经确认，P0-P5 已在开发机实施。开发机预验证用于提前发现 Engine 合同问题，不构成目标平台通过；P6 独立打包、组合验证、发布或宣称 Windows 11 验收完成，仍必须分别提供 Windows 11 的直接证据。
