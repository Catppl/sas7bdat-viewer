# CDISC Rules Checker P0 技术验证记录

状态：开发机预验证通过；唯一目标平台 Windows 11 的正式运行验收待执行

日期：2026-12-01

目标平台说明：本项目最终目标机只有 Windows 11。本文中的 macOS 结果仅用于提前验证 Engine 命令、结果合同和技术风险，不属于产品验收证据，也不要求制作 macOS 发布包。

## 1. 为什么先做 P0

CDISC Rules Checker 不是普通的 Python 表单功能。它包含 Python 3.12、临时 PostgreSQL、数百条规则、大型 metadata/cache、原生 XPT/SAS7BDAT reader，以及 JSON/XLSX 报告。因此先做 P0 的目的不是实现 UI，而是回答以下问题：

1. 固定版本的真实 Engine 能否安装和启动？
2. 用户是否需要额外安装 PostgreSQL？
3. 单个 XPT/SAS7BDAT 是否真的可以运行？
4. 单数据集运行时哪些结果是 issue，哪些只是 skipped？
5. issue 能否定位回 Viewer 的源记录？
6. 取消后是否遗留 Python/PostgreSQL 子进程或半成品报告？
7. Windows 分发所需的 binary wheel 是否齐全？

只有这些问题得到实证，才适合继续设计 sidecar UI 和 Viewer 接口。

## 2. 冻结验证对象

验证对象固定为：

- repository：`verisianHQ/cdisc-rules-engine`
- release：`v1.0.0`
- commit：`4a734105540a83f1df80d061df5049bd4b6bda4d`
- Engine：默认 SQL Engine
- standard：SDTMIG 3.4
- rules：release 随附的 core-contributor rules/cache
- 输入：当前单个 XPT 或 SAS7BDAT

固定 release 和 commit 的意义是保证今天与以后复测使用相同代码和规则，避免 GitHub `main` 更新后结果漂移。

## 3. 建立隔离的 Python 3.12 环境

本机已有的 Python 版本不直接复用。验证使用临时隔离环境：

```bash
conda create -p <p0-temp>/py312 python=3.12 pip -y
<p0-temp>/py312/bin/python -m pip install -r requirements.txt
<p0-temp>/py312/bin/python -m pip check
```

实测：

- Python `3.12.16` 安装成功。
- 上游锁定依赖全部安装成功。
- `pip check` 返回 `No broken requirements found.`

为什么不装进 Viewer `.venv`：P0 失败时可以直接删除临时目录，不污染现有 Viewer，也避免 CORE 的 pandas、Dask、pyarrow、PostgreSQL 依赖改变现有软件行为。

## 4. 确认临时 PostgreSQL 的工作方式

上游 SQL Engine 在使用 `-mem` 时执行以下流程：

1. `DatabaseConfigPGServer` 被选中。
2. Python package `pgserver==0.1.4` 创建系统临时目录。
3. `pgserver` 在该目录初始化并启动一次性 PostgreSQL。
4. Engine 把输入数据和规则所需 metadata 导入 PostgreSQL。
5. SQL rules 执行完成后清理本次生成的表。
6. Python 进程退出时，`pgserver` 结束 PostgreSQL 并按 `cleanup_mode="delete"` 清理数据库内容。

实测结果：

- 开发机 wheel 内含可运行的原生 `postgres`、`initdb` 和 `pg_ctl`，仅用于预验证机制。
- Windows Python 3.12 x64 wheel `pgserver-0.1.4-cp312-cp312-win_amd64.whl` 可获得。
- 用户理论上不需要另行安装 PostgreSQL。
- 正常退出后没有残留 PostgreSQL 进程；观察到一个 0 字节空临时目录，可由 sidecar cleanup 再做兜底删除。

## 5. Engine 自检

```bash
python core.py version
python core.py list-rule-sets
python core.py list-rules -s sdtmig -v 3-4
python core.py validate --help
```

实测：

- Engine 版本返回 `1.0.0`。
- SDTMIG 3.2、3.3、3.4 均可列出。
- SDTMIG 3.4 共读取 562 条规则。
- `validate` 默认使用 SQL Engine；只有显式添加 `--cdisc` 才切换到旧 pandas/CDISC engine。

冷启动首次 import 约 15 秒，后续 CLI 自检约 1 秒。因此 UI 应显示明确的 `Starting engine...` 状态，不能把首次启动表现为无响应。

## 6. 单规则 XPT 端到端验证

使用上游 fixture `dm.xpt` 和适用于 DM 的 `CORE-000006`：

```bash
python core.py validate \
  -s sdtmig \
  -v 3-4 \
  -dp <fixture>/dm.xpt \
  -r CORE-000006 \
  -mem \
  -of JSON \
  -rr \
  -o <output-base> \
  -p verbose_output
```

实测：

- 进程退出码为 0。
- 首次完整命令约 9.8 秒，其中主要时间用于临时 PostgreSQL 初始化。
- JSON 保留 Engine 版本、standard/version、输入文件路径和 60 条记录级问题。
- 每条问题含 `dataset`、`row`、`USUBJID`、变量名和值。
- 第一条问题指向 `dm.xpt` 第 1 行、`USUBJID=UNI101`、`DTHFL=N`。

包装层注意事项：`-o` 需要传不带扩展名的 base path；若传入 `report.json`，CORE 会生成 `report.json.json`。

## 7. SAS7BDAT 输入验证

将同一条规则改为读取 `dm.sas7bdat`：

```bash
python core.py validate \
  -s sdtmig \
  -v 3-4 \
  -dp <fixture>/dm.sas7bdat \
  -r CORE-000006 \
  -mem \
  -of JSON \
  -rr \
  -o <output-base>
```

实测同样成功：60 条记录级问题，第一条仍是第 1 行 `UNI101`。这证明第一版不需要把 SAS7BDAT 先转换成 XPT。

## 8. 完整单数据集规则集验证

```bash
python core.py validate \
  -s sdtmig \
  -v 3-4 \
  -dp <fixture>/dm.xpt \
  -mem \
  -of JSON \
  -of XLSX \
  -o <output-base> \
  -p disabled
```

562 条规则的实测状态：

| 状态 | 数量 |
| --- | ---: |
| SUCCESS | 155 |
| ISSUE REPORTED | 12 |
| SKIPPED | 395 |
| EXECUTION ERROR | 0 |

SKIPPED 的主要原因：

| 原因 | 数量 |
| --- | ---: |
| 不适用于 DM class | 294 |
| 不适用于 DM domain | 56 |
| 缺少 Define-XML | 28 |
| 缺少关联数据集 | 12 |
| 缺少关联数据集中的变量 | 4 |
| 缺少 STF | 1 |

这说明单数据集结果必须标为 `Single-dataset partial validation`。395 条 SKIPPED 不能解释为失败，也不能把 155 条 SUCCESS 解释为整个 study 合规。

日志会为部分缺失关联域打印 traceback，但最终 Rules Report 正确归类为 SKIPPED。正式 sidecar 应解析结构化报告，不直接把原始 stderr 当成崩溃弹窗。

## 9. 报告合同

非 raw JSON 包含：

- `Conformance_Details`
- `Dataset_Details`
- `Issue_Summary`
- `Issue_Details`
- `Rules_Report`

XLSX 同样包含五张对应工作表。实测 Issue Details 为 385 条，Rules Report 为 562 条。

Viewer 结果页应主要使用：

- `Rules_Report`：展示每条 rule 的 SUCCESS/SKIPPED/ISSUE/ERROR。
- `Issue_Summary`：按 dataset、CORE ID 汇总问题数量。
- `Issue_Details`：记录级 drilldown。
- `Conformance_Details`：追溯 Engine、standard、version 和运行信息。

## 10. Record 与 Viewer 行号

raw JSON 和非 raw `Issue_Details` 中的 `row` 都从 1 开始。当前 fixture 的第 1 条问题对应原文件第一条 observation。

第一版可采用以下定位合同：

```text
CORE row 1  <->  Viewer source row 1
```

但正式实现仍需保护条件：

- Viewer 必须定位原始 source order，不能使用筛选/排序后的当前显示序号。
- 运行前后源文件大小、mtime 或 SHA-256 发生变化时禁止直接定位。
- split dataset、压缩数据或以后增加的转换 staging 需要分别复测。

## 11. 取消与清理

做了两次取消测试：

1. PostgreSQL 启动前发送 `SIGTERM`。
2. 检测到 `postgres` 已启动后发送 `SIGTERM`。

两次结果均为：

- Engine 退出码 143，即 `128 + SIGTERM(15)`。
- 没有残留名为 `postgres` 的子进程。
- 没有生成半成品 JSON/XLSX。

因此 sidecar 可以先使用正常 terminate，并在宽限时间后才升级为 kill；同时必须把 143 映射成 `Cancelled`，不能显示成普通 validation failure。

## 12. 文件名失败用例

把有效 DM fixture 复制为 `dm (1).xpt` 后直接交给 Engine，PostgreSQL 报 SQL syntax error，因为文件名被用于生成表名。

结论：

- 用户原文件可以有任意合法操作系统文件名。
- sidecar 不修改原文件。
- staging 必须根据确认的 domain/split-domain 生成规范名称，例如 `dm.xpt`。
- Engine 命令只接收 staging 路径。
- run manifest 同时记录源路径和 staging 路径，保持可追溯。

## 13. 性能与体积

开发环境实测：

| 项目 | 数值 |
| --- | ---: |
| Engine checkout | 约 846 MB |
| rules/cache | 约 559 MB |
| 临时 Python 环境 | 约 472 MB |
| 完整规则热运行 | 约 2.8 秒 |
| 首次冷运行 | 约 10 秒 |
| 最大 resident set size | 约 346 MB |

这些是未裁剪开发环境数值，不是最终安装包大小。后续打包必须测量：

- 移除 `.git`、tests 和未使用 standard resources 后的体积。
- PyInstaller 或嵌入式 Python 的实际体积。
- rules/cache 是否能按第一版 SDTM 范围安全裁剪。
- Windows Defender/企业杀毒软件对临时 PostgreSQL 启动时间的影响。

## 14. Windows 11 wheel 预检

使用 `pip download --platform win_amd64 --python-version 312 --only-binary=:all:` 对完整 requirements 做预检。

结果：全部直接依赖和解析出的间接依赖都有 binary wheel，包括：

- numpy、pandas、pyarrow、pyreadstat、fastparquet
- psycopg2-binary
- pgserver
- psutil

这表示 Windows 11 打包不要求用户机器安装 C/C++ compiler 或 PostgreSQL。但 wheel 可下载不等于 Windows 11 运行验收完成，仍需在干净 Windows 11 x64 环境实际运行。

## 15. P0 结论

当前结论按唯一目标平台 Windows 11 判断：

- 开发机机制与结果合同预验证：通过，但不计作产品验收。
- Windows 11 x64 依赖可获得性：通过。
- Windows 11 x64 实际 Engine 运行：PENDING。
- Windows 11 x64 PyInstaller/独立 bundle：PENDING。
- Windows 11 取消、进程树和临时目录清理：PENDING。
- 独立 sidecar 骨架与 fake Engine：需以 Windows 11 验证路径为设计基准。
- Viewer 接入、发布与生产完成声明：尚未开始。

因此下一步应先准备可复现的 Windows 11 P0 验证包和命令，在干净 Windows 11 x64 环境重跑本文的 Engine、XPT、SAS7BDAT、完整规则、取消和清理测试。该验收通过前不能把 P0 标记为 GO，也不能宣称功能可发布。
