# CDISC Rules Checker Lazy Sidecar 施工计划

状态：待业务与技术选择确认，未批准实施

更新日期：2026-12-01

## 1. 文档目的

本文规划一个独立于 P21 Issue Explorer 的 `CDISC Rules Checker` lazy sidecar，用于从 SASDataViewer 发起 CDISC 数据标准校验、查看规则执行状态和问题明细，并在可能时定位回原始数据集记录。

本文件当前仅是施工计划，不代表已经批准编码、打包、下载第三方组件或修改现有 P21 功能。必须先完成第 5 节的用户确认，再进入实施。

## 2. 已确认的边界

以下边界已经确认，后续施工不得擅自改变：

1. `P21 Issue Explorer` 和 `CDISC Rules Checker` 是两个分别独立的 lazy sidecar。
2. 两者分别拥有自己的可执行程序、manifest、进程、IPC、UI、测试、打包和升级周期。
3. 安装、启动或关闭其中一个，不得依赖、启动或关闭另一个。
4. 第一版不重构现有 P21 sidecar，不把 CDISC 业务逻辑写入 P21 模块。
5. CDISC Rules Checker 可以配合 `cdisc-open-rules`，但 Engine 与 Rules 必须作为两个层次管理。
6. SASDataViewer 主窗口只保留最薄的 action、host 创建和关闭接入；规则选择、数据 staging、Engine 调用、结果解析等逻辑不得堆入 `main_window.py`。
7. sidecar 必须按需启动，不能增加普通 Viewer 启动和打开数据集的运行负担。
8. 临床数据默认只在本机处理，不得静默上传。

## 3. 当前上游事实与施工约束

### 3.1 当前不是“一套 Engine 覆盖所有标准”

根据当前上游说明，校验执行暂时分成两条路线：

| 校验范围 | 当前建议 Engine | 当前规则来源 | 施工含义 |
| --- | --- | --- | --- |
| SDTMIG、FDA Business Rules | Verisian PostgreSQL/SQL Engine | `core-contributor` | 需要独立 Python 3.12 环境和临时 PostgreSQL 能力验证 |
| TIG、USDM、部分 SEND | CDISC 官方 CORE | `cdisc-open-rules` | 可优先使用官方预构建 executable |
| ADaM | 当前规则仍在开发 | 暂不承诺完整规则 | 第一版建议不作为正式支持范围 |

参考：

- [CDISC Rules Engine README](https://github.com/cdisc-org/cdisc-rules-engine/blob/main/README.md)
- [CDISC Rules Engine CLI Reference](https://github.com/cdisc-org/cdisc-rules-engine/blob/main/docs/cli-reference.md)
- [Verisian SQL Engine README](https://github.com/verisianHQ/cdisc-rules-engine/blob/main/README.md)
- [cdisc-open-rules README](https://github.com/cdisc-org/cdisc-open-rules/blob/main/README.md)

因此第一版必须先定义支持矩阵，不能用同一个命令或同一套 rules 对所有标准做出相同承诺。

### 3.2 cdisc-open-rules 的使用边界

`cdisc-open-rules` 应作为版本固定的规则包，而不是由 Viewer 在运行时直接读取 GitHub `main`：

- 每个发布包固定 repository、commit、规则目录和 SHA-256。
- 默认只加载与所选 Engine/standard 兼容并已批准的规则。
- `Deprecated/` 中的 SDTM rules 默认排除；上游已明确提示这些规则未完成执行与数据验证。
- 当前未完整验证的 SEND rules 必须显示成熟度提示。
- 用户自定义规则可在高级选项中通过本地路径提供，但不得与产品内置规则混淆。
- 每次结果必须记录 Engine 版本和 Rules revision，保证结果可追溯。

### 3.3 输入格式差异

CDISC 官方 CORE 当前公开支持 XPT、Dataset-JSON、NDJSON、XLSX 和测试 CSV；Verisian SQL Engine 明确支持 XPT 与 SAS7BDAT。因此：

- SAS7BDAT 的 SDTM/FDA 校验优先路由到 SQL Engine。
- 不得假设所有 Engine 都能读取 Viewer 当前内部 SQLite cache。
- Engine adapter 必须声明自己的 standards、formats 和 capabilities。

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
├── Study Staging Builder
├── Engine Router
│   ├── SQL Engine Adapter
│   └── CDISC CORE Adapter
├── Versioned Rules Pack
│   ├── core-contributor rules
│   └── cdisc-open-rules rules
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

### 4.3 Study staging

每次运行建立独立临时目录：

```text
<session-temp>/cdisc-rules/<run-id>/
├── input/
│   ├── ae.sas7bdat
│   ├── dm.sas7bdat
│   └── ...
├── supplemental/
│   ├── define.xml
│   └── dictionary-paths.json
├── output/
├── logs/
└── run-manifest.json
```

staging 规则：

- 优先使用只读 hardlink；不支持时再复制。
- 不修改原始数据集。
- 以 domain/split-domain 生成 Engine 能识别的规范文件名。
- 检测同一 dataset 同时出现 XPT 和 SAS7BDAT、重复 domain、非法文件名及无法确认 domain 的情况。
- 记录源路径、文件大小、修改时间和 SHA-256。
- 运行结束后由 sidecar 负责清理；用户选择保留诊断包时除外。
- Viewer 中仅用于显示的列编码覆盖，第一版不自动写回或替换 Engine 输入。

### 4.4 Engine adapter

每个 adapter 统一实现以下能力：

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

不同 Engine 的结果进入 sidecar 后转换为同一模型：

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

## 5. 实施前需要用户确认

下表中的项目必须在开始编码前确认。推荐项只是建议，不代表已经获得批准。

| 编号 | 需要确认的内容 | 推荐选择 | 不同选择的影响 | 用户决定 |
| --- | --- | --- | --- | --- |
| C01 | 第一版正式支持范围 | 先做 SDTMIG 3.2/3.3/3.4 和 FDA rules；其他标准后续追加 | 同时做两套 Engine 会显著扩大首版打包和验收范围 | 待确认 |
| C02 | 是否在第一版接入 `cdisc-open-rules` | 接入规则包框架，但首版只启用已确认兼容的规则 | 可以先完成 SDTM SQL 路线，再启用 open-rules 路线 | 待确认 |
| C03 | ADaM 的产品状态 | 显示 `Not currently supported`，不承诺正式检查 | 若显示 Experimental，需要定义规则来源和风险提示 | 待确认 |
| C04 | 默认检查范围 | `Current workspace` / `Select study folder` | 整 study 才能运行跨域规则 | 待确认 |
| C05 | 是否允许 `Current dataset only` | 允许，但明确显示 `Partial validation` | 大量跨域规则会 SKIPPED，不能解释为 study 通过 | 待确认 |
| C06 | standard/version 的选择方式 | 用户明确选择；sidecar 只提供建议，不自动决定 | 完全自动识别可能在 Define 缺失或目录混合时选错 | 待确认 |
| C07 | 原始文件还是 Viewer 转码后的值 | 第一版只验证原始文件 | 如果需要验证转码副本，必须新增可追溯的标准格式导出合同 | 待确认 |
| C08 | Define-XML 的来源 | 用户选择文件；若 study 目录有唯一 define.xml 可预填 | 自动选择多个 Define 时存在误用风险 | 待确认 |
| C09 | CT package | 显示可用列表，由用户确认 | 自动使用最新 CT 可能与 study 不一致 | 待确认 |
| C10 | MedDRA/WHODrug 等字典 | 用户提供本地路径；软件不内置 | 涉及许可证，缺失字典的规则应 SKIPPED 并说明原因 | 待确认 |
| C11 | Rules 更新方式 | 发布包固定 revision；用户手动检查更新 | 禁止启动时自动拉取 `main`，避免结果不可复现 | 待确认 |
| C12 | CDISC Library API key | 只在显式更新 cache 时使用，存入系统安全凭据 | 不写入 JSON、日志、Git 或 IPC payload | 待确认 |
| C13 | 默认结果展示 | sidecar Result Explorer + 保留原生 JSON/XLSX 导出 | 只打开 Excel 会缺少 Viewer drilldown 体验 | 待确认 |
| C14 | 点击 issue 的行为 | 已打开则定位；未打开则询问是否打开对应文件 | 自动打开大量 domain 可能影响用户当前工作区 | 待确认 |
| C15 | 原生报告保留时间 | 默认保留到用户关闭运行结果；提供 Save As | 永久自动保留会积累患者数据与大文件 | 待确认 |
| C16 | sidecar 分发方式 | 独立可选组件，Viewer 基础包不内置 | 可以形成 Base、P21、CDISC、P21+CDISC 四种组合 | 待确认 |
| C17 | 首版 Engine/rules 更新权限 | 不在应用内自动更新，只随批准的软件发布更新 | 应用内 updater 需要签名、回滚和企业代理设计 | 待确认 |
| C18 | 运行取消与超时 | 允许取消；默认不设总时限，只显示停滞警告 | 大 study 可能运行较久，硬超时容易产生假失败 | 待确认 |

### 5.1 建议优先确认的五项

若希望先做最小可用版本，最先需要确认：

1. C01：首版是否只做 SDTM/FDA。
2. C04/C05：是整 study 为主，是否保留单数据集 partial check。
3. C07：是否明确只检查原始文件。
4. C13/C14：结果是否需要 Viewer drilldown。
5. C16：是否作为独立可选组件发布。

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

### P0：真实 Engine Windows 技术验证

状态：未开始；进入 UI 施工前的 go/no-go 阶段

工作内容：

- 在独立目录验证 SQL Engine 的 Python 3.12 和临时 PostgreSQL启动。
- 分别运行一个合成 XPT 和一个合成 SAS7BDAT study。
- 验证 CDISC 官方 executable 和固定 revision 的 cdisc-open-rules。
- 获取 JSON 输出并确认字段稳定性。
- 验证 Engine 退出、取消、崩溃后的子进程与临时目录清理。
- 验证 CORE `Record` 与 Viewer `_source_row` 的编号关系。
- 测量冷启动、运行内存、磁盘占用和打包体积。

完成门槛：

- 至少一条 SDTM issue 可稳定输出并定位到合成源记录。
- 普通 Viewer 不安装 sidecar 时不受影响。
- Windows 目标机不需要用户手工安装 Python 或 PostgreSQL，或者施工前重新获得用户对安装前置条件的批准。
- 输出明确的 go/no-go 报告；未通过时不进入 P1。

### P1：独立 sidecar 骨架

- 建立独立 package、UI、manifest 和 PyInstaller spec。
- 建立 sidecar 自己的 Engine worker 管理器。
- 建立 fake Engine，用于不依赖真实 CORE 的 UI 与 IPC 测试。
- 建立 setup 页面、run history 和 diagnostics 页面。
- 此阶段仍不接 Viewer。

### P2：Study staging 与 capability routing

- 实现 workspace/folder/current dataset 输入合同。
- 实现规范文件名、重复 domain、混合格式和 split dataset 检查。
- 实现 Engine capability matrix。
- 实现 Define、CT、dictionary 和 rules revision 配置。
- 生成 `run-manifest.json`。

### P3：Engine adapters 与结果标准化

- 接入批准范围内的 Engine。
- 使用参数数组启动进程，不使用 shell 字符串拼接。
- 实现 progress、cancel、日志裁剪和异常隔离。
- 解析 JSON，并保留原生报告。
- 将不同 Engine 输出写入统一 SQLite result store。

### P4：Result Explorer

- 显示 Rules Report、Issue Summary、Issue Details。
- 允许按 status、domain、CORE ID 和文本筛选。
- 明确显示 `SKIPPED` 与 `EXECUTION ERROR` 原因。
- 显示 Engine/rules/standard/CT/Define/run manifest。
- 实现导出 JSON/XLSX 和诊断包。

### P5：Viewer Host 最小接入

- manifest 存在且校验通过时注册 CDISC action。
- 点击 action 后才启动 CDISC sidecar。
- 提供当前 workspace/source file 合同。
- 接收 issue 定位请求并打开或定位源记录。
- Viewer 关闭时安全结束 CDISC sidecar。
- 不修改 P21 host、protocol、snapshot 或 sidecar 代码。

### P6：独立打包与组合验证

- 单独构建 `CdiscRulesChecker` bundle。
- 生成独立 manifest 和 executable hash。
- 验证 Base、P21、CDISC、P21+CDISC 组合中各 action 与进程相互独立。
- 验证 sidecar 文件被篡改时拒绝启动，但 Viewer 仍能正常工作。

### P7：Windows 人工验收

- 在干净 Windows 环境运行完整流程。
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

- XPT、SAS7BDAT、混合格式和 split dataset。
- 同 domain 重复、同 dataset 双格式、非法文件名。
- Unicode、日文、空格和长路径。
- hardlink 不可用时安全复制。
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
- Record 编号基准和 split dataset 映射。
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
2. P0 Windows 技术验证通过。
3. sidecar 未启动时 Viewer 的启动时间和普通打开流程没有可观察退化。
4. 支持范围、Engine、Rules revision 和 partial validation 状态在 UI 与报告中清晰可见。
5. 合成 study 的 issue、SKIPPED 和 execution error 均能正确显示。
6. issue drilldown 不会定位到错误记录。
7. cancel/close/crash 不遗留 Engine 或 PostgreSQL 子进程。
8. Base、P21、CDISC、P21+CDISC 组合验证通过。
9. Viewer、P21 和 CDISC 各自测试通过，且没有改动未授权模块。
10. 干净 Windows 人工验收完成并记录证据。

## 13. 批准门槛

当前状态仍为“计划完成，未批准实施”。

用户回复第 5 节的选择后，应先把最终决定写回本文，再根据用户明确批准决定是否开始 P0。仅回复问题或修订本文，不视为批准下载 Engine、构建 sidecar 或修改产品代码。
