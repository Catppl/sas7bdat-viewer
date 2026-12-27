# SASDataViewer 项目目录索引

本文件是仓库的统一目录导航。索引范围以 `git ls-files` 为准，覆盖所有纳入版本控制的源码、测试、配置、文档、验证 fixture 和 sidecar 文件；`.venv`、`build`、`dist`、缓存和本地临时文件不属于项目源目录，因此不列入。

## 如何使用

- 先按目录定位职责，再打开具体文件；同一功能通常按 `models / configuration / engine / result_store / drilldown / ui / tests` 分层。
- `docs/plans/` 是设计与实施计划，`docs/decisions.md` 和 `docs/updates.md` 是跨任务决策与变更记录。
- `validation_data/`、`docs/validation/` 和 `tests/fixtures/` 是验证输入/输出，不是运行时业务代码。
- 本索引只做导航，不改变任何 import、构建路径或运行时合同。

## 总体结构

```text
.
├── clinical_data_viewer/   Viewer 核心 Python 包
├── sidecars/               可独立构建的辅助程序
├── tests/                  Viewer 回归与单元测试
├── docs/                   计划、决策、验收、验证和截图
├── scripts/                构建、验证、差分和 fixture 工具
├── validation_data/        ETFL/临床验证数据
├── assets/                 应用图标与界面图片
├── .github/workflows/      GitHub Actions 构建工作流
└── *.spec / requirements*  打包与依赖合同
```

## 文件清单

<!-- FILE_INVENTORY_START -->
## 根目录与构建配置
- [.gitignore](../.gitignore) — Git 忽略规则；排除虚拟环境、构建产物、缓存和本地临时文件。
- [AGENTS.md](../AGENTS.md) — 仓库级协作、计划执行、文档维护和验证要求。
- [LICENSE](../LICENSE) — 项目开源许可文本。
- [README.en.md](../README.en.md) — 英文项目说明、功能入口、运行方式和版本信息。
- [README.md](../README.md) — 中文项目说明、功能入口、运行方式和版本信息。
- [SASDataViewer.spec](../SASDataViewer.spec) — PyInstaller 完整 Viewer/Base 版冻结打包描述。
- [SASDataViewerCore.spec](../SASDataViewerCore.spec) — PyInstaller Core 版冻结打包描述，排除 Builder/P21/表格代码生成模块。
- [pyproject.toml](../pyproject.toml) — Python 项目元数据、依赖/工具配置和测试设置。
- [requirements-build-core.txt](../requirements-build-core.txt) — Core Viewer 构建、PyInstaller 和格式检查依赖。
- [requirements-build.txt](../requirements-build.txt) — 完整 Viewer 构建环境依赖。
- [requirements-core.txt](../requirements-core.txt) — Core Viewer 运行时依赖。
- [requirements.txt](../requirements.txt) — 完整 Viewer 运行时依赖。
- [run.py](../run.py) — 完整 SASDataViewer/Base 版 Python 启动入口。
- [run_core.py](../run_core.py) — 纯净 Core Viewer 启动入口，先选择 Core capability。

## GitHub Actions
- [.github/workflows/core-build.yml](../.github/workflows/core-build.yml) — Core Windows 包构建工作流；在 main push 和手动 dispatch 时运行。
- [.github/workflows/windows-build.yml](../.github/workflows/windows-build.yml) — Base/P21 Windows 包构建与 artifact 发布工作流。

## 顶层资源
- [assets/SASDataViewer.ico](../assets/SASDataViewer.ico) — Windows Viewer 应用图标。
- [assets/SASDataViewer.png](../assets/SASDataViewer.png) — Viewer 应用 PNG 图标。
- [assets/p21-issue-explorer-backup.png](../assets/p21-issue-explorer-backup.png) — P21 Issue Explorer 备用界面资源。
- [assets/p21-issue-explorer.ico](../assets/p21-issue-explorer.ico) — P21 Issue Explorer Windows 图标。
- [assets/p21-issue-explorer.png](../assets/p21-issue-explorer.png) — P21 Issue Explorer PNG 图标。

## 核心 Python 包：clinical_data_viewer
### clinical_data_viewer/__init__.py
- [clinical_data_viewer/__init__.py](../clinical_data_viewer/__init__.py) — 核心 Viewer Python 模块。
### clinical_data_viewer/__main__.py
- [clinical_data_viewer/__main__.py](../clinical_data_viewer/__main__.py) — 核心 Viewer Python 模块。
### clinical_data_viewer/ae_table
- [clinical_data_viewer/ae_table/__init__.py](../clinical_data_viewer/ae_table/__init__.py) — AE SOC/PT 与 Worst Grade：包初始化/公共导出。
- [clinical_data_viewer/ae_table/conditions.py](../clinical_data_viewer/ae_table/conditions.py) — AE SOC/PT 与 Worst Grade：业务条件/过滤谓词定义。
- [clinical_data_viewer/ae_table/configuration.py](../clinical_data_viewer/ae_table/configuration.py) — AE SOC/PT 与 Worst Grade：业务配置合同与序列化。
- [clinical_data_viewer/ae_table/drilldown.py](../clinical_data_viewer/ae_table/drilldown.py) — AE SOC/PT 与 Worst Grade：结果 Drill-down 条件与源行查询。
- [clinical_data_viewer/ae_table/engine.py](../clinical_data_viewer/ae_table/engine.py) — AE SOC/PT 与 Worst Grade：Python 计算/执行引擎。
- [clinical_data_viewer/ae_table/models.py](../clinical_data_viewer/ae_table/models.py) — AE SOC/PT 与 Worst Grade：typed 数据模型与结果结构。
- [clinical_data_viewer/ae_table/result_store.py](../clinical_data_viewer/ae_table/result_store.py) — AE SOC/PT 与 Worst Grade：SQLite 结果存储与查询。
- [clinical_data_viewer/ae_table/worst_grade_configuration.py](../clinical_data_viewer/ae_table/worst_grade_configuration.py) — AE SOC/PT 与 Worst Grade：worst_grade_configuration 模块。
- [clinical_data_viewer/ae_table/worst_grade_drilldown.py](../clinical_data_viewer/ae_table/worst_grade_drilldown.py) — AE SOC/PT 与 Worst Grade：worst_grade_drilldown 模块。
- [clinical_data_viewer/ae_table/worst_grade_engine.py](../clinical_data_viewer/ae_table/worst_grade_engine.py) — AE SOC/PT 与 Worst Grade：worst_grade_engine 模块。
- [clinical_data_viewer/ae_table/worst_grade_models.py](../clinical_data_viewer/ae_table/worst_grade_models.py) — AE SOC/PT 与 Worst Grade：worst_grade_models 模块。
- [clinical_data_viewer/ae_table/worst_grade_result_store.py](../clinical_data_viewer/ae_table/worst_grade_result_store.py) — AE SOC/PT 与 Worst Grade：worst_grade_result_store 模块。
### clinical_data_viewer/app.py
- [clinical_data_viewer/app.py](../clinical_data_viewer/app.py) — 应用 Qt bootstrap、样式和 lazy UI import。
### clinical_data_viewer/assets
- [clinical_data_viewer/assets/__init__.py](../clinical_data_viewer/assets/__init__.py) — Viewer 运行时资源或 Table Shell 资源。
- [clinical_data_viewer/assets/shells/__init__.py](../clinical_data_viewer/assets/shells/__init__.py) — Viewer 运行时资源或 Table Shell 资源。
- [clinical_data_viewer/assets/shells/ae_soc_pt.docx](../clinical_data_viewer/assets/shells/ae_soc_pt.docx) — Viewer 运行时资源或 Table Shell 资源。
- [clinical_data_viewer/assets/shells/ae_soc_pt.png](../clinical_data_viewer/assets/shells/ae_soc_pt.png) — Viewer 运行时资源或 Table Shell 资源。
- [clinical_data_viewer/assets/shells/ae_soc_pt_worst_grade.docx](../clinical_data_viewer/assets/shells/ae_soc_pt_worst_grade.docx) — Viewer 运行时资源或 Table Shell 资源。
- [clinical_data_viewer/assets/shells/ae_soc_pt_worst_grade.png](../clinical_data_viewer/assets/shells/ae_soc_pt_worst_grade.png) — Viewer 运行时资源或 Table Shell 资源。
- [clinical_data_viewer/assets/shells/baseline_characteristics.docx](../clinical_data_viewer/assets/shells/baseline_characteristics.docx) — Viewer 运行时资源或 Table Shell 资源。
- [clinical_data_viewer/assets/shells/baseline_characteristics.png](../clinical_data_viewer/assets/shells/baseline_characteristics.png) — Viewer 运行时资源或 Table Shell 资源。
- [clinical_data_viewer/assets/shells/categorical_adsl.docx](../clinical_data_viewer/assets/shells/categorical_adsl.docx) — Viewer 运行时资源或 Table Shell 资源。
- [clinical_data_viewer/assets/shells/categorical_adsl.png](../clinical_data_viewer/assets/shells/categorical_adsl.png) — Viewer 运行时资源或 Table Shell 资源。
- [clinical_data_viewer/assets/shells/change_from_baseline_horizontal.docx](../clinical_data_viewer/assets/shells/change_from_baseline_horizontal.docx) — Viewer 运行时资源或 Table Shell 资源。
- [clinical_data_viewer/assets/shells/change_from_baseline_horizontal.png](../clinical_data_viewer/assets/shells/change_from_baseline_horizontal.png) — Viewer 运行时资源或 Table Shell 资源。
- [clinical_data_viewer/assets/shells/efficacy_categorical.docx](../clinical_data_viewer/assets/shells/efficacy_categorical.docx) — Viewer 运行时资源或 Table Shell 资源。
- [clinical_data_viewer/assets/shells/efficacy_categorical.png](../clinical_data_viewer/assets/shells/efficacy_categorical.png) — Viewer 运行时资源或 Table Shell 资源。
- [clinical_data_viewer/assets/shells/efficacy_continuous.docx](../clinical_data_viewer/assets/shells/efficacy_continuous.docx) — Viewer 运行时资源或 Table Shell 资源。
- [clinical_data_viewer/assets/shells/efficacy_continuous.png](../clinical_data_viewer/assets/shells/efficacy_continuous.png) — Viewer 运行时资源或 Table Shell 资源。
- [clinical_data_viewer/assets/shells/proc_means_rows.docx](../clinical_data_viewer/assets/shells/proc_means_rows.docx) — Viewer 运行时资源或 Table Shell 资源。
- [clinical_data_viewer/assets/shells/proc_means_rows.png](../clinical_data_viewer/assets/shells/proc_means_rows.png) — Viewer 运行时资源或 Table Shell 资源。
- [clinical_data_viewer/assets/shells/proc_means_vertical.docx](../clinical_data_viewer/assets/shells/proc_means_vertical.docx) — Viewer 运行时资源或 Table Shell 资源。
- [clinical_data_viewer/assets/shells/proc_means_vertical.png](../clinical_data_viewer/assets/shells/proc_means_vertical.png) — Viewer 运行时资源或 Table Shell 资源。
- [clinical_data_viewer/assets/shells/rule_based_safety.docx](../clinical_data_viewer/assets/shells/rule_based_safety.docx) — Viewer 运行时资源或 Table Shell 资源。
- [clinical_data_viewer/assets/shells/rule_based_safety.png](../clinical_data_viewer/assets/shells/rule_based_safety.png) — Viewer 运行时资源或 Table Shell 资源。
- [clinical_data_viewer/assets/shells/shift_table.docx](../clinical_data_viewer/assets/shells/shift_table.docx) — Viewer 运行时资源或 Table Shell 资源。
- [clinical_data_viewer/assets/shells/shift_table.png](../clinical_data_viewer/assets/shells/shift_table.png) — Viewer 运行时资源或 Table Shell 资源。
- [clinical_data_viewer/assets/shells/shift_table_two_way_overall.docx](../clinical_data_viewer/assets/shells/shift_table_two_way_overall.docx) — Viewer 运行时资源或 Table Shell 资源。
- [clinical_data_viewer/assets/shells/shift_table_two_way_overall.png](../clinical_data_viewer/assets/shells/shift_table_two_way_overall.png) — Viewer 运行时资源或 Table Shell 资源。
### clinical_data_viewer/baseline_characteristics
- [clinical_data_viewer/baseline_characteristics/__init__.py](../clinical_data_viewer/baseline_characteristics/__init__.py) — Baseline Characteristics：包初始化/公共导出。
- [clinical_data_viewer/baseline_characteristics/configuration.py](../clinical_data_viewer/baseline_characteristics/configuration.py) — Baseline Characteristics：业务配置合同与序列化。
- [clinical_data_viewer/baseline_characteristics/drilldown.py](../clinical_data_viewer/baseline_characteristics/drilldown.py) — Baseline Characteristics：结果 Drill-down 条件与源行查询。
- [clinical_data_viewer/baseline_characteristics/engine.py](../clinical_data_viewer/baseline_characteristics/engine.py) — Baseline Characteristics：Python 计算/执行引擎。
- [clinical_data_viewer/baseline_characteristics/models.py](../clinical_data_viewer/baseline_characteristics/models.py) — Baseline Characteristics：typed 数据模型与结果结构。
- [clinical_data_viewer/baseline_characteristics/result_store.py](../clinical_data_viewer/baseline_characteristics/result_store.py) — Baseline Characteristics：SQLite 结果存储与查询。
### clinical_data_viewer/categorical
- [clinical_data_viewer/categorical/__init__.py](../clinical_data_viewer/categorical/__init__.py) — Categorical Table：包初始化/公共导出。
- [clinical_data_viewer/categorical/configuration.py](../clinical_data_viewer/categorical/configuration.py) — Categorical Table：业务配置合同与序列化。
- [clinical_data_viewer/categorical/drilldown.py](../clinical_data_viewer/categorical/drilldown.py) — Categorical Table：结果 Drill-down 条件与源行查询。
- [clinical_data_viewer/categorical/engine.py](../clinical_data_viewer/categorical/engine.py) — Categorical Table：Python 计算/执行引擎。
- [clinical_data_viewer/categorical/models.py](../clinical_data_viewer/categorical/models.py) — Categorical Table：typed 数据模型与结果结构。
- [clinical_data_viewer/categorical/result_store.py](../clinical_data_viewer/categorical/result_store.py) — Categorical Table：SQLite 结果存储与查询。
### clinical_data_viewer/change_from_baseline
- [clinical_data_viewer/change_from_baseline/__init__.py](../clinical_data_viewer/change_from_baseline/__init__.py) — Change from Baseline：包初始化/公共导出。
- [clinical_data_viewer/change_from_baseline/configuration.py](../clinical_data_viewer/change_from_baseline/configuration.py) — Change from Baseline：业务配置合同与序列化。
- [clinical_data_viewer/change_from_baseline/drilldown.py](../clinical_data_viewer/change_from_baseline/drilldown.py) — Change from Baseline：结果 Drill-down 条件与源行查询。
- [clinical_data_viewer/change_from_baseline/engine.py](../clinical_data_viewer/change_from_baseline/engine.py) — Change from Baseline：Python 计算/执行引擎。
- [clinical_data_viewer/change_from_baseline/models.py](../clinical_data_viewer/change_from_baseline/models.py) — Change from Baseline：typed 数据模型与结果结构。
- [clinical_data_viewer/change_from_baseline/result_store.py](../clinical_data_viewer/change_from_baseline/result_store.py) — Change from Baseline：SQLite 结果存储与查询。
### clinical_data_viewer/codegen
- [clinical_data_viewer/codegen/__init__.py](../clinical_data_viewer/codegen/__init__.py) — 代码生成器/公共生成逻辑。
- [clinical_data_viewer/codegen/configuration.py](../clinical_data_viewer/codegen/configuration.py) — 代码生成器/公共生成逻辑。
- [clinical_data_viewer/codegen/r/__init__.py](../clinical_data_viewer/codegen/r/__init__.py) — 代码生成器/公共生成逻辑。
- [clinical_data_viewer/codegen/r/generator.py](../clinical_data_viewer/codegen/r/generator.py) — 代码生成器/公共生成逻辑。
- [clinical_data_viewer/codegen/r/templates/proc_means.R.j2](../clinical_data_viewer/codegen/r/templates/proc_means.R.j2) — Jinja2 SAS/R 代码模板。
- [clinical_data_viewer/codegen/sas/__init__.py](../clinical_data_viewer/codegen/sas/__init__.py) — 代码生成器/公共生成逻辑。
- [clinical_data_viewer/codegen/sas/ae_table_generator.py](../clinical_data_viewer/codegen/sas/ae_table_generator.py) — 代码生成器/公共生成逻辑。
- [clinical_data_viewer/codegen/sas/ae_worst_grade_generator.py](../clinical_data_viewer/codegen/sas/ae_worst_grade_generator.py) — 代码生成器/公共生成逻辑。
- [clinical_data_viewer/codegen/sas/baseline_characteristics_generator.py](../clinical_data_viewer/codegen/sas/baseline_characteristics_generator.py) — 代码生成器/公共生成逻辑。
- [clinical_data_viewer/codegen/sas/categorical_generator.py](../clinical_data_viewer/codegen/sas/categorical_generator.py) — 代码生成器/公共生成逻辑。
- [clinical_data_viewer/codegen/sas/change_from_baseline_generator.py](../clinical_data_viewer/codegen/sas/change_from_baseline_generator.py) — 代码生成器/公共生成逻辑。
- [clinical_data_viewer/codegen/sas/efficacy_categorical_generator.py](../clinical_data_viewer/codegen/sas/efficacy_categorical_generator.py) — 代码生成器/公共生成逻辑。
- [clinical_data_viewer/codegen/sas/efficacy_continuous_generator.py](../clinical_data_viewer/codegen/sas/efficacy_continuous_generator.py) — 代码生成器/公共生成逻辑。
- [clinical_data_viewer/codegen/sas/filter_renderer.py](../clinical_data_viewer/codegen/sas/filter_renderer.py) — 共享 SAS WHERE AST renderer；Core Copy 路径保留。
- [clinical_data_viewer/codegen/sas/generator.py](../clinical_data_viewer/codegen/sas/generator.py) — 代码生成器/公共生成逻辑。
- [clinical_data_viewer/codegen/sas/listing_generator.py](../clinical_data_viewer/codegen/sas/listing_generator.py) — 代码生成器/公共生成逻辑。
- [clinical_data_viewer/codegen/sas/proc_means_vertical_generator.py](../clinical_data_viewer/codegen/sas/proc_means_vertical_generator.py) — 代码生成器/公共生成逻辑。
- [clinical_data_viewer/codegen/sas/rule_based_generator.py](../clinical_data_viewer/codegen/sas/rule_based_generator.py) — 代码生成器/公共生成逻辑。
- [clinical_data_viewer/codegen/sas/shift_table_generator.py](../clinical_data_viewer/codegen/sas/shift_table_generator.py) — 代码生成器/公共生成逻辑。
- [clinical_data_viewer/codegen/sas/templates/ae_table.sas.j2](../clinical_data_viewer/codegen/sas/templates/ae_table.sas.j2) — Jinja2 SAS/R 代码模板。
- [clinical_data_viewer/codegen/sas/templates/ae_worst_grade.sas.j2](../clinical_data_viewer/codegen/sas/templates/ae_worst_grade.sas.j2) — Jinja2 SAS/R 代码模板。
- [clinical_data_viewer/codegen/sas/templates/baseline_characteristics.sas.j2](../clinical_data_viewer/codegen/sas/templates/baseline_characteristics.sas.j2) — Jinja2 SAS/R 代码模板。
- [clinical_data_viewer/codegen/sas/templates/baseline_characteristics_grouped.sas.j2](../clinical_data_viewer/codegen/sas/templates/baseline_characteristics_grouped.sas.j2) — Jinja2 SAS/R 代码模板。
- [clinical_data_viewer/codegen/sas/templates/categorical_table.sas.j2](../clinical_data_viewer/codegen/sas/templates/categorical_table.sas.j2) — Jinja2 SAS/R 代码模板。
- [clinical_data_viewer/codegen/sas/templates/change_from_baseline.sas.j2](../clinical_data_viewer/codegen/sas/templates/change_from_baseline.sas.j2) — Jinja2 SAS/R 代码模板。
- [clinical_data_viewer/codegen/sas/templates/efficacy_categorical.sas.j2](../clinical_data_viewer/codegen/sas/templates/efficacy_categorical.sas.j2) — Jinja2 SAS/R 代码模板。
- [clinical_data_viewer/codegen/sas/templates/efficacy_continuous.sas.j2](../clinical_data_viewer/codegen/sas/templates/efficacy_continuous.sas.j2) — Jinja2 SAS/R 代码模板。
- [clinical_data_viewer/codegen/sas/templates/listing.sas.j2](../clinical_data_viewer/codegen/sas/templates/listing.sas.j2) — Jinja2 SAS/R 代码模板。
- [clinical_data_viewer/codegen/sas/templates/long_result.sas.j2](../clinical_data_viewer/codegen/sas/templates/long_result.sas.j2) — Jinja2 SAS/R 代码模板。
- [clinical_data_viewer/codegen/sas/templates/proc_means.sas.j2](../clinical_data_viewer/codegen/sas/templates/proc_means.sas.j2) — Jinja2 SAS/R 代码模板。
- [clinical_data_viewer/codegen/sas/templates/proc_means_vertical.sas.j2](../clinical_data_viewer/codegen/sas/templates/proc_means_vertical.sas.j2) — Jinja2 SAS/R 代码模板。
- [clinical_data_viewer/codegen/sas/templates/proc_means_vertical_rows.sas.j2](../clinical_data_viewer/codegen/sas/templates/proc_means_vertical_rows.sas.j2) — Jinja2 SAS/R 代码模板。
- [clinical_data_viewer/codegen/sas/templates/rule_based.sas.j2](../clinical_data_viewer/codegen/sas/templates/rule_based.sas.j2) — Jinja2 SAS/R 代码模板。
- [clinical_data_viewer/codegen/sas/templates/runtime_decimals.sas.j2](../clinical_data_viewer/codegen/sas/templates/runtime_decimals.sas.j2) — Jinja2 SAS/R 代码模板。
- [clinical_data_viewer/codegen/sas/templates/shift_table.sas.j2](../clinical_data_viewer/codegen/sas/templates/shift_table.sas.j2) — Jinja2 SAS/R 代码模板。
- [clinical_data_viewer/codegen/sas/templates/shift_table_two_way.sas.j2](../clinical_data_viewer/codegen/sas/templates/shift_table_two_way.sas.j2) — Jinja2 SAS/R 代码模板。
- [clinical_data_viewer/codegen/sas/templates/subject_count.sas.j2](../clinical_data_viewer/codegen/sas/templates/subject_count.sas.j2) — Jinja2 SAS/R 代码模板。
### clinical_data_viewer/column_filters.py
- [clinical_data_viewer/column_filters.py](../clinical_data_viewer/column_filters.py) — 列过滤状态和候选值逻辑。
### clinical_data_viewer/compare_engine
- [clinical_data_viewer/compare_engine/__init__.py](../clinical_data_viewer/compare_engine/__init__.py) — Dataset Compare：包初始化/公共导出。
- [clinical_data_viewer/compare_engine/comparator.py](../clinical_data_viewer/compare_engine/comparator.py) — Dataset Compare：comparator 模块。
- [clinical_data_viewer/compare_engine/engine.py](../clinical_data_viewer/compare_engine/engine.py) — Dataset Compare：Python 计算/执行引擎。
- [clinical_data_viewer/compare_engine/group_recommender.py](../clinical_data_viewer/compare_engine/group_recommender.py) — Dataset Compare：group_recommender 模块。
- [clinical_data_viewer/compare_engine/matcher.py](../clinical_data_viewer/compare_engine/matcher.py) — Dataset Compare：matcher 模块。
- [clinical_data_viewer/compare_engine/models.py](../clinical_data_viewer/compare_engine/models.py) — Dataset Compare：typed 数据模型与结果结构。
- [clinical_data_viewer/compare_engine/normalize.py](../clinical_data_viewer/compare_engine/normalize.py) — Dataset Compare：normalize 模块。
- [clinical_data_viewer/compare_engine/result_store.py](../clinical_data_viewer/compare_engine/result_store.py) — Dataset Compare：SQLite 结果存储与查询。
### clinical_data_viewer/controllers
- [clinical_data_viewer/controllers/__init__.py](../clinical_data_viewer/controllers/__init__.py) — 应用 Controller 路由。
- [clinical_data_viewer/controllers/analysis/__init__.py](../clinical_data_viewer/controllers/analysis/__init__.py) — 分析 Controller 路由。
- [clinical_data_viewer/controllers/analysis/_base.py](../clinical_data_viewer/controllers/analysis/_base.py) — 分析 Controller 路由。
- [clinical_data_viewer/controllers/analysis/ae_table.py](../clinical_data_viewer/controllers/analysis/ae_table.py) — 分析 Controller 路由。
- [clinical_data_viewer/controllers/analysis/baseline_characteristics.py](../clinical_data_viewer/controllers/analysis/baseline_characteristics.py) — 分析 Controller 路由。
- [clinical_data_viewer/controllers/analysis/categorical.py](../clinical_data_viewer/controllers/analysis/categorical.py) — 分析 Controller 路由。
- [clinical_data_viewer/controllers/analysis/change_from_baseline.py](../clinical_data_viewer/controllers/analysis/change_from_baseline.py) — 分析 Controller 路由。
- [clinical_data_viewer/controllers/analysis/efficacy_categorical.py](../clinical_data_viewer/controllers/analysis/efficacy_categorical.py) — 分析 Controller 路由。
- [clinical_data_viewer/controllers/analysis/efficacy_continuous.py](../clinical_data_viewer/controllers/analysis/efficacy_continuous.py) — 分析 Controller 路由。
- [clinical_data_viewer/controllers/analysis/listing.py](../clinical_data_viewer/controllers/analysis/listing.py) — 分析 Controller 路由。
- [clinical_data_viewer/controllers/analysis/proc_means.py](../clinical_data_viewer/controllers/analysis/proc_means.py) — 分析 Controller 路由。
- [clinical_data_viewer/controllers/analysis/proc_means_vertical.py](../clinical_data_viewer/controllers/analysis/proc_means_vertical.py) — 分析 Controller 路由。
- [clinical_data_viewer/controllers/analysis/rule_based.py](../clinical_data_viewer/controllers/analysis/rule_based.py) — 分析 Controller 路由。
- [clinical_data_viewer/controllers/analysis/shift_table.py](../clinical_data_viewer/controllers/analysis/shift_table.py) — 分析 Controller 路由。
- [clinical_data_viewer/controllers/analysis_controller.py](../clinical_data_viewer/controllers/analysis_controller.py) — 应用 Controller 路由。
- [clinical_data_viewer/controllers/workspace_controller.py](../clinical_data_viewer/controllers/workspace_controller.py) — 应用 Controller 路由。
### clinical_data_viewer/csv_exporter.py
- [clinical_data_viewer/csv_exporter.py](../clinical_data_viewer/csv_exporter.py) — CSV 导出。
### clinical_data_viewer/data_store.py
- [clinical_data_viewer/data_store.py](../clinical_data_viewer/data_store.py) — SQLite 数据缓存、分页、过滤、排序、比较和导出访问层。
### clinical_data_viewer/dataset_utils.py
- [clinical_data_viewer/dataset_utils.py](../clinical_data_viewer/dataset_utils.py) — 核心 Viewer Python 模块。
### clinical_data_viewer/domain.py
- [clinical_data_viewer/domain.py](../clinical_data_viewer/domain.py) — 共享领域类型、DatasetHandle 和 metadata。
### clinical_data_viewer/edition.py
- [clinical_data_viewer/edition.py](../clinical_data_viewer/edition.py) — Base/Core immutable capability 合同。
### clinical_data_viewer/efficacy_categorical
- [clinical_data_viewer/efficacy_categorical/__init__.py](../clinical_data_viewer/efficacy_categorical/__init__.py) — Efficacy Categorical：包初始化/公共导出。
- [clinical_data_viewer/efficacy_categorical/configuration.py](../clinical_data_viewer/efficacy_categorical/configuration.py) — Efficacy Categorical：业务配置合同与序列化。
- [clinical_data_viewer/efficacy_categorical/drilldown.py](../clinical_data_viewer/efficacy_categorical/drilldown.py) — Efficacy Categorical：结果 Drill-down 条件与源行查询。
- [clinical_data_viewer/efficacy_categorical/engine.py](../clinical_data_viewer/efficacy_categorical/engine.py) — Efficacy Categorical：Python 计算/执行引擎。
- [clinical_data_viewer/efficacy_categorical/model_fitting.py](../clinical_data_viewer/efficacy_categorical/model_fitting.py) — Efficacy Categorical：model_fitting 模块。
- [clinical_data_viewer/efficacy_categorical/models.py](../clinical_data_viewer/efficacy_categorical/models.py) — Efficacy Categorical：typed 数据模型与结果结构。
- [clinical_data_viewer/efficacy_categorical/result_store.py](../clinical_data_viewer/efficacy_categorical/result_store.py) — Efficacy Categorical：SQLite 结果存储与查询。
### clinical_data_viewer/efficacy_continuous
- [clinical_data_viewer/efficacy_continuous/__init__.py](../clinical_data_viewer/efficacy_continuous/__init__.py) — Efficacy Continuous：包初始化/公共导出。
- [clinical_data_viewer/efficacy_continuous/configuration.py](../clinical_data_viewer/efficacy_continuous/configuration.py) — Efficacy Continuous：业务配置合同与序列化。
- [clinical_data_viewer/efficacy_continuous/drilldown.py](../clinical_data_viewer/efficacy_continuous/drilldown.py) — Efficacy Continuous：结果 Drill-down 条件与源行查询。
- [clinical_data_viewer/efficacy_continuous/engine.py](../clinical_data_viewer/efficacy_continuous/engine.py) — Efficacy Continuous：Python 计算/执行引擎。
- [clinical_data_viewer/efficacy_continuous/models.py](../clinical_data_viewer/efficacy_continuous/models.py) — Efficacy Continuous：typed 数据模型与结果结构。
- [clinical_data_viewer/efficacy_continuous/result_store.py](../clinical_data_viewer/efficacy_continuous/result_store.py) — Efficacy Continuous：SQLite 结果存储与查询。
### clinical_data_viewer/excel_exporter.py
- [clinical_data_viewer/excel_exporter.py](../clinical_data_viewer/excel_exporter.py) — Excel/XLSX 导出。
### clinical_data_viewer/filter_ast.py
- [clinical_data_viewer/filter_ast.py](../clinical_data_viewer/filter_ast.py) — WHERE AST 节点结构。
### clinical_data_viewer/filter_engine.py
- [clinical_data_viewer/filter_engine.py](../clinical_data_viewer/filter_engine.py) — WHERE AST 的执行编译器。
### clinical_data_viewer/filter_history.py
- [clinical_data_viewer/filter_history.py](../clinical_data_viewer/filter_history.py) — WHERE/过滤历史本地存储。
### clinical_data_viewer/integrations
- [clinical_data_viewer/integrations/__init__.py](../clinical_data_viewer/integrations/__init__.py) — P21/外部集成模块。
- [clinical_data_viewer/integrations/p21/__init__.py](../clinical_data_viewer/integrations/p21/__init__.py) — P21/外部集成模块。
- [clinical_data_viewer/integrations/p21/dm_enrichment.py](../clinical_data_viewer/integrations/p21/dm_enrichment.py) — P21/外部集成模块。
- [clinical_data_viewer/integrations/p21/excel_export.py](../clinical_data_viewer/integrations/p21/excel_export.py) — P21/外部集成模块。
- [clinical_data_viewer/integrations/p21/host.py](../clinical_data_viewer/integrations/p21/host.py) — P21/外部集成模块。
- [clinical_data_viewer/integrations/p21/manifest.py](../clinical_data_viewer/integrations/p21/manifest.py) — P21/外部集成模块。
- [clinical_data_viewer/integrations/p21/protocol.py](../clinical_data_viewer/integrations/p21/protocol.py) — P21/外部集成模块。
- [clinical_data_viewer/integrations/p21/result_view.py](../clinical_data_viewer/integrations/p21/result_view.py) — P21/外部集成模块。
- [clinical_data_viewer/integrations/p21/snapshot.py](../clinical_data_viewer/integrations/p21/snapshot.py) — P21/外部集成模块。
### clinical_data_viewer/listing
- [clinical_data_viewer/listing/__init__.py](../clinical_data_viewer/listing/__init__.py) — Listing：包初始化/公共导出。
- [clinical_data_viewer/listing/configuration.py](../clinical_data_viewer/listing/configuration.py) — Listing：业务配置合同与序列化。
- [clinical_data_viewer/listing/engine.py](../clinical_data_viewer/listing/engine.py) — Listing：Python 计算/执行引擎。
- [clinical_data_viewer/listing/expressions.py](../clinical_data_viewer/listing/expressions.py) — Listing：expressions 模块。
- [clinical_data_viewer/listing/models.py](../clinical_data_viewer/listing/models.py) — Listing：typed 数据模型与结果结构。
- [clinical_data_viewer/listing/result_store.py](../clinical_data_viewer/listing/result_store.py) — Listing：SQLite 结果存储与查询。
### clinical_data_viewer/merge_datasets
- [clinical_data_viewer/merge_datasets/__init__.py](../clinical_data_viewer/merge_datasets/__init__.py) — Dataset Merge：包初始化/公共导出。
- [clinical_data_viewer/merge_datasets/engine.py](../clinical_data_viewer/merge_datasets/engine.py) — Dataset Merge：Python 计算/执行引擎。
- [clinical_data_viewer/merge_datasets/models.py](../clinical_data_viewer/merge_datasets/models.py) — Dataset Merge：typed 数据模型与结果结构。
- [clinical_data_viewer/merge_datasets/result_store.py](../clinical_data_viewer/merge_datasets/result_store.py) — Dataset Merge：SQLite 结果存储与查询。
### clinical_data_viewer/proc_means
- [clinical_data_viewer/proc_means/__init__.py](../clinical_data_viewer/proc_means/__init__.py) — PROC MEANS：包初始化/公共导出。
- [clinical_data_viewer/proc_means/conditions.py](../clinical_data_viewer/proc_means/conditions.py) — PROC MEANS：业务条件/过滤谓词定义。
- [clinical_data_viewer/proc_means/configuration.py](../clinical_data_viewer/proc_means/configuration.py) — PROC MEANS：业务配置合同与序列化。
- [clinical_data_viewer/proc_means/drilldown.py](../clinical_data_viewer/proc_means/drilldown.py) — PROC MEANS：结果 Drill-down 条件与源行查询。
- [clinical_data_viewer/proc_means/engine.py](../clinical_data_viewer/proc_means/engine.py) — PROC MEANS：Python 计算/执行引擎。
- [clinical_data_viewer/proc_means/execution.py](../clinical_data_viewer/proc_means/execution.py) — PROC MEANS：运行时执行快照/适配层。
- [clinical_data_viewer/proc_means/models.py](../clinical_data_viewer/proc_means/models.py) — PROC MEANS：typed 数据模型与结果结构。
- [clinical_data_viewer/proc_means/result_store.py](../clinical_data_viewer/proc_means/result_store.py) — PROC MEANS：SQLite 结果存储与查询。
### clinical_data_viewer/proc_means_vertical
- [clinical_data_viewer/proc_means_vertical/__init__.py](../clinical_data_viewer/proc_means_vertical/__init__.py) — Vertical PROC MEANS：包初始化/公共导出。
- [clinical_data_viewer/proc_means_vertical/configuration.py](../clinical_data_viewer/proc_means_vertical/configuration.py) — Vertical PROC MEANS：业务配置合同与序列化。
- [clinical_data_viewer/proc_means_vertical/drilldown.py](../clinical_data_viewer/proc_means_vertical/drilldown.py) — Vertical PROC MEANS：结果 Drill-down 条件与源行查询。
- [clinical_data_viewer/proc_means_vertical/engine.py](../clinical_data_viewer/proc_means_vertical/engine.py) — Vertical PROC MEANS：Python 计算/执行引擎。
- [clinical_data_viewer/proc_means_vertical/models.py](../clinical_data_viewer/proc_means_vertical/models.py) — Vertical PROC MEANS：typed 数据模型与结果结构。
- [clinical_data_viewer/proc_means_vertical/result_store.py](../clinical_data_viewer/proc_means_vertical/result_store.py) — Vertical PROC MEANS：SQLite 结果存储与查询。
### clinical_data_viewer/prx_compat.py
- [clinical_data_viewer/prx_compat.py](../clinical_data_viewer/prx_compat.py) — SAS-compatible Regex V1 validator 和匹配兼容层。
### clinical_data_viewer/resources.py
- [clinical_data_viewer/resources.py](../clinical_data_viewer/resources.py) — 源码/冻结包资源路径解析。
### clinical_data_viewer/rule_based
- [clinical_data_viewer/rule_based/__init__.py](../clinical_data_viewer/rule_based/__init__.py) — Rule-Based：包初始化/公共导出。
- [clinical_data_viewer/rule_based/configuration.py](../clinical_data_viewer/rule_based/configuration.py) — Rule-Based：业务配置合同与序列化。
- [clinical_data_viewer/rule_based/drilldown.py](../clinical_data_viewer/rule_based/drilldown.py) — Rule-Based：结果 Drill-down 条件与源行查询。
- [clinical_data_viewer/rule_based/engine.py](../clinical_data_viewer/rule_based/engine.py) — Rule-Based：Python 计算/执行引擎。
- [clinical_data_viewer/rule_based/execution.py](../clinical_data_viewer/rule_based/execution.py) — Rule-Based：运行时执行快照/适配层。
- [clinical_data_viewer/rule_based/models.py](../clinical_data_viewer/rule_based/models.py) — Rule-Based：typed 数据模型与结果结构。
- [clinical_data_viewer/rule_based/result_store.py](../clinical_data_viewer/rule_based/result_store.py) — Rule-Based：SQLite 结果存储与查询。
- [clinical_data_viewer/rule_based/scope.py](../clinical_data_viewer/rule_based/scope.py) — Rule-Based：scope 模块。
### clinical_data_viewer/sas_reader.py
- [clinical_data_viewer/sas_reader.py](../clinical_data_viewer/sas_reader.py) — SAS7BDAT reader 和缓存读取。
### clinical_data_viewer/sas_value_formatter.py
- [clinical_data_viewer/sas_value_formatter.py](../clinical_data_viewer/sas_value_formatter.py) — SAS 值、格式、日期和 encoding 格式化。
### clinical_data_viewer/sas_where_functions.py
- [clinical_data_viewer/sas_where_functions.py](../clinical_data_viewer/sas_where_functions.py) — SAS WHERE function runtime 注册与实现。
### clinical_data_viewer/settings.py
- [clinical_data_viewer/settings.py](../clinical_data_viewer/settings.py) — Viewer Settings 和应用目录配置。
### clinical_data_viewer/shell_assets.py
- [clinical_data_viewer/shell_assets.py](../clinical_data_viewer/shell_assets.py) — Table Shell 资源发现和预览。
### clinical_data_viewer/shift_table
- [clinical_data_viewer/shift_table/__init__.py](../clinical_data_viewer/shift_table/__init__.py) — Shift Table：包初始化/公共导出。
- [clinical_data_viewer/shift_table/configuration.py](../clinical_data_viewer/shift_table/configuration.py) — Shift Table：业务配置合同与序列化。
- [clinical_data_viewer/shift_table/drilldown.py](../clinical_data_viewer/shift_table/drilldown.py) — Shift Table：结果 Drill-down 条件与源行查询。
- [clinical_data_viewer/shift_table/engine.py](../clinical_data_viewer/shift_table/engine.py) — Shift Table：Python 计算/执行引擎。
- [clinical_data_viewer/shift_table/models.py](../clinical_data_viewer/shift_table/models.py) — Shift Table：typed 数据模型与结果结构。
- [clinical_data_viewer/shift_table/result_store.py](../clinical_data_viewer/shift_table/result_store.py) — Shift Table：SQLite 结果存储与查询。
### clinical_data_viewer/sqlite_access.py
- [clinical_data_viewer/sqlite_access.py](../clinical_data_viewer/sqlite_access.py) — SQLite 连接、UDF 注册和查询上下文。
### clinical_data_viewer/statistics.py
- [clinical_data_viewer/statistics.py](../clinical_data_viewer/statistics.py) — 核心 Viewer Python 模块。
### clinical_data_viewer/table_artifacts
- [clinical_data_viewer/table_artifacts/__init__.py](../clinical_data_viewer/table_artifacts/__init__.py) — Table artifact 持久化：包初始化/公共导出。
- [clinical_data_viewer/table_artifacts/assembly.py](../clinical_data_viewer/table_artifacts/assembly.py) — Table artifact 持久化：assembly 模块。
- [clinical_data_viewer/table_artifacts/models.py](../clinical_data_viewer/table_artifacts/models.py) — Table artifact 持久化：typed 数据模型与结果结构。
### clinical_data_viewer/table_model.py
- [clinical_data_viewer/table_model.py](../clinical_data_viewer/table_model.py) — Qt 表格 model、分页和排序适配。
### clinical_data_viewer/temp_manager.py
- [clinical_data_viewer/temp_manager.py](../clinical_data_viewer/temp_manager.py) — 缓存/临时目录及 retained result 生命周期。
### clinical_data_viewer/ui
- [clinical_data_viewer/ui/__init__.py](../clinical_data_viewer/ui/__init__.py) — Viewer UI 组件：__init__。
- [clinical_data_viewer/ui/ae_table_builder.py](../clinical_data_viewer/ui/ae_table_builder.py) — Viewer UI 组件：ae_table_builder。
- [clinical_data_viewer/ui/analysis_panel.py](../clinical_data_viewer/ui/analysis_panel.py) — 分析 Builder 公共侧栏面板。
- [clinical_data_viewer/ui/analysis_source_selector.py](../clinical_data_viewer/ui/analysis_source_selector.py) — Viewer UI 组件：analysis_source_selector。
- [clinical_data_viewer/ui/baseline_characteristics_builder.py](../clinical_data_viewer/ui/baseline_characteristics_builder.py) — Viewer UI 组件：baseline_characteristics_builder。
- [clinical_data_viewer/ui/categorical_builder.py](../clinical_data_viewer/ui/categorical_builder.py) — Viewer UI 组件：categorical_builder。
- [clinical_data_viewer/ui/change_from_baseline_builder.py](../clinical_data_viewer/ui/change_from_baseline_builder.py) — Viewer UI 组件：change_from_baseline_builder。
- [clinical_data_viewer/ui/column_filter_dialog.py](../clinical_data_viewer/ui/column_filter_dialog.py) — 列过滤编辑对话框。
- [clinical_data_viewer/ui/copy_table.py](../clinical_data_viewer/ui/copy_table.py) — 可复制表格视图与右键菜单。
- [clinical_data_viewer/ui/dataset_compare_panel.py](../clinical_data_viewer/ui/dataset_compare_panel.py) — Viewer UI 组件：dataset_compare_panel。
- [clinical_data_viewer/ui/dataset_merge_panel.py](../clinical_data_viewer/ui/dataset_merge_panel.py) — Viewer UI 组件：dataset_merge_panel。
- [clinical_data_viewer/ui/dataset_tab.py](../clinical_data_viewer/ui/dataset_tab.py) — 数据集 Tab：WHERE、分页、排序、导出和生命周期。
- [clinical_data_viewer/ui/efficacy_categorical_builder.py](../clinical_data_viewer/ui/efficacy_categorical_builder.py) — Viewer UI 组件：efficacy_categorical_builder。
- [clinical_data_viewer/ui/efficacy_continuous_builder.py](../clinical_data_viewer/ui/efficacy_continuous_builder.py) — Viewer UI 组件：efficacy_continuous_builder。
- [clinical_data_viewer/ui/filter_header.py](../clinical_data_viewer/ui/filter_header.py) — 列过滤按钮、候选值和筛选状态 UI。
- [clinical_data_viewer/ui/history_dialog.py](../clinical_data_viewer/ui/history_dialog.py) — WHERE 历史查看与恢复对话框。
- [clinical_data_viewer/ui/listing_builder.py](../clinical_data_viewer/ui/listing_builder.py) — Viewer UI 组件：listing_builder。
- [clinical_data_viewer/ui/main_window.py](../clinical_data_viewer/ui/main_window.py) — 主窗口、菜单、Tab 宿主和 edition capability 组合。
- [clinical_data_viewer/ui/proc_means_builder.py](../clinical_data_viewer/ui/proc_means_builder.py) — Viewer UI 组件：proc_means_builder。
- [clinical_data_viewer/ui/proc_means_vertical_builder.py](../clinical_data_viewer/ui/proc_means_vertical_builder.py) — Viewer UI 组件：proc_means_vertical_builder。
- [clinical_data_viewer/ui/regex_help_content.py](../clinical_data_viewer/ui/regex_help_content.py) — Regex Help 双语 catalog 和示例内容。
- [clinical_data_viewer/ui/regex_help_panel.py](../clinical_data_viewer/ui/regex_help_panel.py) — 非阻塞 Regex Help 面板、Tab、展开/复制和语言切换。
- [clinical_data_viewer/ui/row_comparison_panel.py](../clinical_data_viewer/ui/row_comparison_panel.py) — Viewer UI 组件：row_comparison_panel。
- [clinical_data_viewer/ui/rule_based_builder.py](../clinical_data_viewer/ui/rule_based_builder.py) — Viewer UI 组件：rule_based_builder。
- [clinical_data_viewer/ui/sas_code_dialog.py](../clinical_data_viewer/ui/sas_code_dialog.py) — Viewer UI 组件：sas_code_dialog。
- [clinical_data_viewer/ui/settings_dialog.py](../clinical_data_viewer/ui/settings_dialog.py) — Viewer UI 组件：settings_dialog。
- [clinical_data_viewer/ui/shell_preview_dialog.py](../clinical_data_viewer/ui/shell_preview_dialog.py) — Viewer UI 组件：shell_preview_dialog。
- [clinical_data_viewer/ui/shift_table_builder.py](../clinical_data_viewer/ui/shift_table_builder.py) — Viewer UI 组件：shift_table_builder。
- [clinical_data_viewer/ui/table_shell_gallery.py](../clinical_data_viewer/ui/table_shell_gallery.py) — Viewer UI 组件：table_shell_gallery。
- [clinical_data_viewer/ui/variables_panel.py](../clinical_data_viewer/ui/variables_panel.py) — Viewer UI 组件：variables_panel。
- [clinical_data_viewer/ui/widgets.py](../clinical_data_viewer/ui/widgets.py) — Viewer UI 组件：widgets。
- [clinical_data_viewer/ui/workspace_panel.py](../clinical_data_viewer/ui/workspace_panel.py) — Viewer UI 组件：workspace_panel。
### clinical_data_viewer/where_parser.py
- [clinical_data_viewer/where_parser.py](../clinical_data_viewer/where_parser.py) — SAS-like WHERE parser 和 AST 构造。
### clinical_data_viewer/windows_association.py
- [clinical_data_viewer/windows_association.py](../clinical_data_viewer/windows_association.py) — Windows 文件关联和启动参数处理。
### clinical_data_viewer/workers.py
- [clinical_data_viewer/workers.py](../clinical_data_viewer/workers.py) — 后台 Worker、取消、进度和过期回调。
### clinical_data_viewer/workspace
- [clinical_data_viewer/workspace/__init__.py](../clinical_data_viewer/workspace/__init__.py) — Workspace：包初始化/公共导出。
- [clinical_data_viewer/workspace/favorites_store.py](../clinical_data_viewer/workspace/favorites_store.py) — Workspace：favorites_store 模块。
- [clinical_data_viewer/workspace/models.py](../clinical_data_viewer/workspace/models.py) — Workspace：typed 数据模型与结果结构。
- [clinical_data_viewer/workspace/scanner.py](../clinical_data_viewer/workspace/scanner.py) — Workspace：scanner 模块。
### clinical_data_viewer/workspace_metadata_exporter.py
- [clinical_data_viewer/workspace_metadata_exporter.py](../clinical_data_viewer/workspace_metadata_exporter.py) — Workspace metadata 汇总导出。
### clinical_data_viewer/xpt_reader.py
- [clinical_data_viewer/xpt_reader.py](../clinical_data_viewer/xpt_reader.py) — SAS XPT reader 适配。
- [clinical_data_viewer/ui/user_guide_dialog.py](../clinical_data_viewer/ui/user_guide_dialog.py) — Core Help 菜单中的用户指南阅读窗口与章节跳转。

## 项目文档与验证资源：docs
- [docs/viewer-user-guide.md](../docs/viewer-user-guide.md) — SASDataViewer 用户指南全文；详细说明浏览、WHERE/函数/Regex、列筛选、比较、合并与导出。
- [docs/plans/viewer-user-guide-outline.md](../docs/plans/viewer-user-guide-outline.md) — SASDataViewer 用户指南已批准的 16 章目录与核验基线；WHERE、筛选和 Regex 独立章节为重点。
- [docs/decisions.md](../docs/decisions.md) — 跨任务架构决策、合同冻结和重要取舍记录。
- [docs/index.md](../docs/index.md) — 本文件：项目全量目录索引和文件职责导航。
- [docs/standards/clinical-sas-coding-style.md](../docs/standards/clinical-sas-coding-style.md) — 所有 Table Builder 生成 SAS 代码统一遵循的 Clinical SAS Coding Style Guide V1.0。
- [docs/plans/ae-drilldown-condition-ast-plan.md](../docs/plans/ae-drilldown-condition-ast-plan.md) — 设计/实施计划：AE Drill-down Condition AST Unification Plan。
- [docs/plans/ae-preferred-term-only-implementation-plan.md](../docs/plans/ae-preferred-term-only-implementation-plan.md) — 设计/实施计划：AE Preferred Term Only Table 扩展设计与施工计划。
- [docs/plans/ae-soc-pt-sas-codegen-clinical-style-plan.md](../docs/plans/ae-soc-pt-sas-codegen-clinical-style-plan.md) — 设计/实施计划：AE SOC/PT SAS Code Generation — Clinical-Style Refactor Plan。
- [docs/plans/ae-worst-grade-table-implementation-plan.md](../docs/plans/ae-worst-grade-table-implementation-plan.md) — 设计/实施计划：AE SOC/PT/Worst Grade Table 扩展设计与施工计划。
- [docs/plans/baseline-characteristics-design.md](../docs/plans/baseline-characteristics-design.md) — 设计/实施计划：Baseline Characteristics Builder Design。
- [docs/plans/categorical-module-review-and-plan.md](../docs/plans/categorical-module-review-and-plan.md) — 设计/实施计划：Categorical Table 模块审查与实施计划。
- [docs/plans/categorical-sas-codegen-json-v1-design.md](../docs/plans/categorical-sas-codegen-json-v1-design.md) — 设计/实施计划：Categorical Table JSON v1 与 SAS Code Generator 设计。
- [docs/plans/cdisc-rules-checker-p0-validation-log.md](../docs/plans/cdisc-rules-checker-p0-validation-log.md) — 设计/实施计划：CDISC Rules Checker P0 技术验证记录。
- [docs/plans/cdisc-rules-checker-phase-2-plan.md](../docs/plans/cdisc-rules-checker-phase-2-plan.md) — 设计/实施计划：CDISC Rules Checker 第二阶段更新计划。
- [docs/plans/cdisc-rules-checker-sidecar-implementation-plan.md](../docs/plans/cdisc-rules-checker-sidecar-implementation-plan.md) — 设计/实施计划：CDISC Rules Checker Lazy Sidecar 施工计划。
- [docs/plans/cdisc-rules-checker-windows11-p0-runbook.md](../docs/plans/cdisc-rules-checker-windows11-p0-runbook.md) — 设计/实施计划：CDISC Rules Checker Windows 11 P0 验证手册。
- [docs/plans/cdisc-sdtmig-content-tab-implementation-plan.md](../docs/plans/cdisc-sdtmig-content-tab-implementation-plan.md) — 设计/实施计划：CDISC CORE ID / SDTMIG Content Tab Implementation Plan。
- [docs/plans/change-from-baseline-horizontal-design.md](../docs/plans/change-from-baseline-horizontal-design.md) — 设计/实施计划：Change from Baseline（Horizontal）施工方案。
- [docs/plans/core-viewer-edition-plan.md](../docs/plans/core-viewer-edition-plan.md) — 设计/实施计划：SASDataViewer Core 纯净发行版实施计划。
- [docs/plans/efficacy-categorical-analysis-plan.md](../docs/plans/efficacy-categorical-analysis-plan.md) — 设计/实施计划：Efficacy Categorical Data Analysis Shell 详细开发计划。
- [docs/plans/efficacy-continuous-analysis-plan.md](../docs/plans/efficacy-continuous-analysis-plan.md) — 设计/实施计划：Efficacy Continuous Analysis Shell 施工计划。
- [docs/plans/filter-history-local-time-issue.md](../docs/plans/filter-history-local-time-issue.md) — 设计/实施计划：Filter History 本地系统时间显示 Issue。
- [docs/plans/github-actions-auto-release-plan.md](../docs/plans/github-actions-auto-release-plan.md) — 设计/实施计划：GitHub Actions 自动构建与 Pre-release 施工计划。
- [docs/plans/listing-generator-unable-to-open-database-issue.md](../docs/plans/listing-generator-unable-to-open-database-issue.md) — 设计/实施计划：Listing Generator 无法打开 SQLite database issue。
- [docs/plans/listing-generator-variable-metadata-disappears-issue.md](../docs/plans/listing-generator-variable-metadata-disappears-issue.md) — 设计/实施计划：Listing Generator 变量与 metadata 消失 issue。
- [docs/plans/listing-module-review-and-plan.md](../docs/plans/listing-module-review-and-plan.md) — 设计/实施计划：Listing Generator 模块审查与实施计划。
- [docs/plans/p21-dm-variable-display-plan.md](../docs/plans/p21-dm-variable-display-plan.md) — 设计/实施计划：P21 Issue Explorer — DM Variable Display Enhancement。
- [docs/plans/p21-issue-explorer-design.md](../docs/plans/p21-issue-explorer-design.md) — 设计/实施计划：P21 Issue Explorer 架构设计。
- [docs/plans/p21-issue-explorer-implementation-plan.md](../docs/plans/p21-issue-explorer-implementation-plan.md) — 设计/实施计划：P21 Issue Explorer 具体施工计划。
- [docs/plans/p21-issue-explorer-requirements.md](../docs/plans/p21-issue-explorer-requirements.md) — 设计/实施计划：P21 Issue Explorer 第一版需求。
- [docs/plans/p21-issue-matching-spec.md](../docs/plans/p21-issue-matching-spec.md) — 设计/实施计划：P21 Issue 匹配规范。
- [docs/plans/p21-record-match-mode-plan.md](../docs/plans/p21-record-match-mode-plan.md) — 设计/实施计划：P21 Issue Explorer — Record Match Mode 更新计划。
- [docs/plans/p21-report-comparison-implementation-plan.md](../docs/plans/p21-report-comparison-implementation-plan.md) — 设计/实施计划：P21 Issue Explorer — Previous/Latest Report Comparison 施工计划。
- [docs/plans/proc-means-builder-variable-width-issue.md](../docs/plans/proc-means-builder-variable-width-issue.md) — 设计/实施计划：PROC MEANS Builder Variable Controls Width Issue。
- [docs/plans/proc-means-drilldown-condition-consistency-plan.md](../docs/plans/proc-means-drilldown-condition-consistency-plan.md) — 设计/实施计划：PROC MEANS Drill-down Condition Consistency Plan。
- [docs/plans/proc-means-drilldown-root-cause-and-fix-plan.md](../docs/plans/proc-means-drilldown-root-cause-and-fix-plan.md) — 设计/实施计划：PROC MEANS Builder Drill-down 失效：根因与修复施工说明。
- [docs/plans/proc-means-filter-follow-up.md](../docs/plans/proc-means-filter-follow-up.md) — 设计/实施计划：PROC MEANS Builder Filter 更新审查与后续事项。
- [docs/plans/proc-means-vertical-ci-display-issue.md](../docs/plans/proc-means-vertical-ci-display-issue.md) — 设计/实施计划：PROC MEANS Vertical CI display issue。
- [docs/plans/regex-help-panel-plan.md](../docs/plans/regex-help-panel-plan.md) — 设计/实施计划：Regex Help Panel — Implementation Plan。
- [docs/plans/remove-cdisc-rules-checker-sidecar-plan.md](../docs/plans/remove-cdisc-rules-checker-sidecar-plan.md) — 设计/实施计划：SASDataViewer CDISC Rules Checker Sidecar Retirement Plan。
- [docs/plans/rule-based-drilldown-condition-consistency-plan.md](../docs/plans/rule-based-drilldown-condition-consistency-plan.md) — 设计/实施计划：Rule-Based Table Drill-down Scope Consistency Plan。
- [docs/plans/sas-code-readability-improvement-plan.md](../docs/plans/sas-code-readability-improvement-plan.md) — 设计/实施计划：SAS Code Generator 可读性整改计划。
- [docs/plans/sas-compatible-regex-where.md](../docs/plans/sas-compatible-regex-where.md) — 设计/实施计划：SAS-Compatible Regex WHERE Filtering V1 — Implementation Plan。
- [docs/plans/sas-where-function-v1-plan.md](../docs/plans/sas-where-function-v1-plan.md) — 设计/实施计划：SAS Viewer WHERE Function V1 实施计划。
- [docs/plans/shift-table-design.md](../docs/plans/shift-table-design.md) — 设计/实施计划：Shift Table Builder 设计与施工方案。
- [docs/plans/shift-table-sas-readability-remediation-plan.md](../docs/plans/shift-table-sas-readability-remediation-plan.md) — 设计/实施计划：Shift Table SAS Code Generator 可读性整改施工计划。
- [docs/plans/table-builder-artifact-contract-plan.md](../docs/plans/table-builder-artifact-contract-plan.md) — 设计/实施计划：Table Builder Artifact Contract Refactor Plan。
- [docs/plans/workspace-folder-view-design.md](../docs/plans/workspace-folder-view-design.md) — 设计/实施计划：Workspace Folder Panel 更新设计。
- [docs/screenshots/R-Python-PROC-MEANS-validation.png](../docs/screenshots/R-Python-PROC-MEANS-validation.png) — 产品或验收截图资源。
- [docs/screenshots/SASDataViewer-analysis.png](../docs/screenshots/SASDataViewer-analysis.png) — 产品或验收截图资源。
- [docs/screenshots/SASDataViewer-blue-theme.png](../docs/screenshots/SASDataViewer-blue-theme.png) — 产品或验收截图资源。
- [docs/screenshots/SASDataViewer-compare-update.png](../docs/screenshots/SASDataViewer-compare-update.png) — 产品或验收截图资源。
- [docs/screenshots/SASDataViewer-proc-means-builder.png](../docs/screenshots/SASDataViewer-proc-means-builder.png) — 产品或验收截图资源。
- [docs/screenshots/SASDataViewer-proc-means-query.png](../docs/screenshots/SASDataViewer-proc-means-query.png) — 产品或验收截图资源。
- [docs/screenshots/SASDataViewer-proc-means-result.png](../docs/screenshots/SASDataViewer-proc-means-result.png) — 产品或验收截图资源。
- [docs/screenshots/SASDataViewer-rule-based-result.png](../docs/screenshots/SASDataViewer-rule-based-result.png) — 产品或验收截图资源。
- [docs/screenshots/SASDataViewer-sas-code-generator.png](../docs/screenshots/SASDataViewer-sas-code-generator.png) — 产品或验收截图资源。
- [docs/shells/ae-pt-only-shell.docx](../docs/shells/ae-pt-only-shell.docx) — Table Shell 原型/模板或预览图片。
- [docs/shells/ae-pt-only-shell.png](../docs/shells/ae-pt-only-shell.png) — Table Shell 原型/模板或预览图片。
- [docs/shells/ae-soc-pt-shell.docx](../docs/shells/ae-soc-pt-shell.docx) — Table Shell 原型/模板或预览图片。
- [docs/shells/ae-soc-pt-worst-grade-shell.docx](../docs/shells/ae-soc-pt-worst-grade-shell.docx) — Table Shell 原型/模板或预览图片。
- [docs/shells/baseline-characteristics-shell.docx](../docs/shells/baseline-characteristics-shell.docx) — Table Shell 原型/模板或预览图片。
- [docs/shells/categorical-adsl-shell.docx](../docs/shells/categorical-adsl-shell.docx) — Table Shell 原型/模板或预览图片。
- [docs/shells/change-from-baseline-horizontal-shell.docx](../docs/shells/change-from-baseline-horizontal-shell.docx) — Table Shell 原型/模板或预览图片。
- [docs/shells/efficacy-categorical-analysis-shell.docx](../docs/shells/efficacy-categorical-analysis-shell.docx) — Table Shell 原型/模板或预览图片。
- [docs/shells/efficacy-continuous-shell.docx](../docs/shells/efficacy-continuous-shell.docx) — Table Shell 原型/模板或预览图片。
- [docs/shells/proc-means-rows-shell.docx](../docs/shells/proc-means-rows-shell.docx) — Table Shell 原型/模板或预览图片。
- [docs/shells/proc-means-vertical-shell.docx](../docs/shells/proc-means-vertical-shell.docx) — Table Shell 原型/模板或预览图片。
- [docs/shells/rule-based-safety-shell.docx](../docs/shells/rule-based-safety-shell.docx) — Table Shell 原型/模板或预览图片。
- [docs/shells/rule-based-safety-shell.png](../docs/shells/rule-based-safety-shell.png) — Table Shell 原型/模板或预览图片。
- [docs/shells/shift-table-shell.docx](../docs/shells/shift-table-shell.docx) — Table Shell 原型/模板或预览图片。
- [docs/shells/shift-table-two-way-overall-shell.docx](../docs/shells/shift-table-two-way-overall-shell.docx) — Table Shell 原型/模板或预览图片。
- [docs/table-shell-builder-codegen-gallery-execution-playbook.md](../docs/table-shell-builder-codegen-gallery-execution-playbook.md) — 项目文件。
- [docs/updates.md](../docs/updates.md) — 按日期记录项目实现、验证和待办状态。
- [docs/validation/README.md](../docs/validation/README.md) — SAS validation 说明或 fixture manifest。
- [docs/validation/fixtures/MANIFEST.txt](../docs/validation/fixtures/MANIFEST.txt) — SAS validation 说明或 fixture manifest。
- [docs/validation/fixtures/sas_prxmatch_fixture.sas7bdat](../docs/validation/fixtures/sas_prxmatch_fixture.sas7bdat) — SAS PRXMATCH/WHERE function validation fixture。
- [docs/validation/fixtures/sas_prxmatch_fixture.xpt](../docs/validation/fixtures/sas_prxmatch_fixture.xpt) — SAS PRXMATCH/WHERE function validation fixture。
- [docs/validation/sas-prxmatch-v1-validation.sas](../docs/validation/sas-prxmatch-v1-validation.sas) — 独立 Base SAS validation program。
- [docs/validation/sas-where-functions-v1-validation.sas](../docs/validation/sas-where-functions-v1-validation.sas) — 独立 Base SAS validation program。
- [docs/validation/sas_prxmatch_environment.csv](../docs/validation/sas_prxmatch_environment.csv) — SAS validation 环境/结果 CSV。
- [docs/validation/sas_prxmatch_environment_new.csv](../docs/validation/sas_prxmatch_environment_new.csv) — SAS validation 环境/结果 CSV。
- [docs/validation/sas_prxmatch_fixture.sas7bdat](../docs/validation/sas_prxmatch_fixture.sas7bdat) — SAS PRXMATCH/WHERE function validation fixture。
- [docs/validation/sas_prxmatch_fixture.xpt](../docs/validation/sas_prxmatch_fixture.xpt) — SAS PRXMATCH/WHERE function validation fixture。
- [docs/validation/sas_prxmatch_fixture_new.sas7bdat](../docs/validation/sas_prxmatch_fixture_new.sas7bdat) — SAS PRXMATCH/WHERE function validation fixture。
- [docs/validation/sas_prxmatch_fixture_new.xpt](../docs/validation/sas_prxmatch_fixture_new.xpt) — SAS PRXMATCH/WHERE function validation fixture。
- [docs/validation/sas_prxmatch_results.csv](../docs/validation/sas_prxmatch_results.csv) — SAS validation 环境/结果 CSV。
- [docs/validation/sas_prxmatch_results_new.csv](../docs/validation/sas_prxmatch_results_new.csv) — SAS validation 环境/结果 CSV。
- [docs/validation/sas_where_function_environment.csv](../docs/validation/sas_where_function_environment.csv) — SAS validation 环境/结果 CSV。
- [docs/validation/sas_where_function_fixture.sas7bdat](../docs/validation/sas_where_function_fixture.sas7bdat) — SAS PRXMATCH/WHERE function validation fixture。
- [docs/validation/sas_where_function_fixture.xpt](../docs/validation/sas_where_function_fixture.xpt) — SAS PRXMATCH/WHERE function validation fixture。
- [docs/validation/sas_where_function_results.csv](../docs/validation/sas_where_function_results.csv) — SAS validation 环境/结果 CSV。
- [docs/windows-acceptance.md](../docs/windows-acceptance.md) — Windows/冻结包人工验收清单。

## 辅助脚本：scripts
- [scripts/build_windows.ps1](../scripts/build_windows.ps1) — 构建 Base/P21 Windows 包。
- [scripts/build_windows_all.ps1](../scripts/build_windows_all.ps1) — 协调 Base/P21/validation data Windows 构建。
- [scripts/build_windows_core.ps1](../scripts/build_windows_core.ps1) — 创建 Core 独立 venv、构建和验证 Core ZIP。
- [scripts/compare_ae_sas_differential.py](../scripts/compare_ae_sas_differential.py) — 比较 Python AE reference 与 SAS 输出。
- [scripts/compare_sas_prxmatch_validation.py](../scripts/compare_sas_prxmatch_validation.py) — 比较 PRXMATCH validation CSV 与 Viewer 结果。
- [scripts/compare_sas_where_functions.py](../scripts/compare_sas_where_functions.py) — 比较 SAS WHERE function fixture 结果。
- [scripts/create_efficacy_categorical_shell.py](../scripts/create_efficacy_categorical_shell.py) — 生成 Efficacy Categorical shell。
- [scripts/create_efficacy_continuous_shell.py](../scripts/create_efficacy_continuous_shell.py) — 生成 Efficacy Continuous shell。
- [scripts/p21_bundle.py](../scripts/p21_bundle.py) — 构建/校验 P21 sidecar bundle。
- [scripts/prepare_ae_sas_differential.py](../scripts/prepare_ae_sas_differential.py) — 准备 AE SAS differential fixture。
- [scripts/probe_prx_candidate.py](../scripts/probe_prx_candidate.py) — 探测 Regex compatibility 行为。
- [scripts/probe_sas_where_functions.py](../scripts/probe_sas_where_functions.py) — 探测 SAS WHERE function 兼容性。
- [scripts/verify_windows_bundle.py](../scripts/verify_windows_bundle.py) — 检查 Windows bundle 的禁止文件、资源和模块。

## Viewer 测试：tests
- [tests/__init__.py](../tests/__init__.py) — 自动化回归测试：覆盖   init  。
- [tests/fixtures/sas_codegen/ae_worst_grade/ae_worst_grade_config.json](../tests/fixtures/sas_codegen/ae_worst_grade/ae_worst_grade_config.json) — 测试 fixture：ae_worst_grade_config.json。
- [tests/fixtures/sas_codegen/ae_worst_grade/ae_worst_grade_generated.sas](../tests/fixtures/sas_codegen/ae_worst_grade/ae_worst_grade_generated.sas) — 测试 fixture：ae_worst_grade_generated.sas。
- [tests/fixtures/sas_codegen/baseline_characteristics/baseline_characteristics_config.json](../tests/fixtures/sas_codegen/baseline_characteristics/baseline_characteristics_config.json) — 测试 fixture：baseline_characteristics_config.json。
- [tests/fixtures/sas_codegen/baseline_characteristics/baseline_characteristics_generated.sas](../tests/fixtures/sas_codegen/baseline_characteristics/baseline_characteristics_generated.sas) — 测试 fixture：baseline_characteristics_generated.sas。
- [tests/fixtures/sas_codegen/efficacy_categorical/efficacy_categorical_config.json](../tests/fixtures/sas_codegen/efficacy_categorical/efficacy_categorical_config.json) — 测试 fixture：efficacy_categorical_config.json。
- [tests/fixtures/sas_codegen/efficacy_categorical/efficacy_categorical_generated.sas](../tests/fixtures/sas_codegen/efficacy_categorical/efficacy_categorical_generated.sas) — 测试 fixture：efficacy_categorical_generated.sas。
- [tests/fixtures/sas_codegen/efficacy_continuous/efficacy_continuous_config.json](../tests/fixtures/sas_codegen/efficacy_continuous/efficacy_continuous_config.json) — 测试 fixture：efficacy_continuous_config.json。
- [tests/fixtures/sas_codegen/efficacy_continuous/efficacy_continuous_generated.sas](../tests/fixtures/sas_codegen/efficacy_continuous/efficacy_continuous_generated.sas) — 测试 fixture：efficacy_continuous_generated.sas。
- [tests/fixtures/sas_codegen/proc_means_vertical/proc_means_vertical_config.json](../tests/fixtures/sas_codegen/proc_means_vertical/proc_means_vertical_config.json) — 测试 fixture：proc_means_vertical_config.json。
- [tests/fixtures/sas_codegen/proc_means_vertical/proc_means_vertical_generated.sas](../tests/fixtures/sas_codegen/proc_means_vertical/proc_means_vertical_generated.sas) — 测试 fixture：proc_means_vertical_generated.sas。
- [tests/fixtures/sas_codegen/rule_based/rule_based_config.json](../tests/fixtures/sas_codegen/rule_based/rule_based_config.json) — 测试 fixture：rule_based_config.json。
- [tests/fixtures/sas_codegen/rule_based/rule_based_generated.sas](../tests/fixtures/sas_codegen/rule_based/rule_based_generated.sas) — 测试 fixture：rule_based_generated.sas。
- [tests/fixtures/sas_codegen/shift_table/shift_table_config.json](../tests/fixtures/sas_codegen/shift_table/shift_table_config.json) — 测试 fixture：shift_table_config.json。
- [tests/fixtures/sas_codegen/shift_table/shift_table_generated.sas](../tests/fixtures/sas_codegen/shift_table/shift_table_generated.sas) — 测试 fixture：shift_table_generated.sas。
- [tests/fixtures/sas_codegen/shift_table_two_way/shift_table_two_way_config.json](../tests/fixtures/sas_codegen/shift_table_two_way/shift_table_two_way_config.json) — 测试 fixture：shift_table_two_way_config.json。
- [tests/fixtures/sas_codegen/shift_table_two_way/shift_table_two_way_generated.sas](../tests/fixtures/sas_codegen/shift_table_two_way/shift_table_two_way_generated.sas) — 测试 fixture：shift_table_two_way_generated.sas。
- [tests/test_ae_drilldown_conditions.py](../tests/test_ae_drilldown_conditions.py) — 自动化回归测试：覆盖 ae drilldown conditions。
- [tests/test_ae_table.py](../tests/test_ae_table.py) — 自动化回归测试：覆盖 ae table。
- [tests/test_ae_table_builder_ui.py](../tests/test_ae_table_builder_ui.py) — 自动化回归测试：覆盖 ae table builder ui。
- [tests/test_ae_table_sas_codegen.py](../tests/test_ae_table_sas_codegen.py) — 自动化回归测试：覆盖 ae table sas codegen。
- [tests/test_ae_worst_grade.py](../tests/test_ae_worst_grade.py) — 自动化回归测试：覆盖 ae worst grade。
- [tests/test_analysis_and_column_filters.py](../tests/test_analysis_and_column_filters.py) — 自动化回归测试：覆盖 analysis and column filters。
- [tests/test_analysis_controller.py](../tests/test_analysis_controller.py) — 自动化回归测试：覆盖 analysis controller。
- [tests/test_analysis_source_selector.py](../tests/test_analysis_source_selector.py) — 自动化回归测试：覆盖 analysis source selector。
- [tests/test_app_arguments.py](../tests/test_app_arguments.py) — 自动化回归测试：覆盖 app arguments。
- [tests/test_baseline_characteristics.py](../tests/test_baseline_characteristics.py) — 自动化回归测试：覆盖 baseline characteristics。
- [tests/test_baseline_characteristics_builder.py](../tests/test_baseline_characteristics_builder.py) — 自动化回归测试：覆盖 baseline characteristics builder。
- [tests/test_baseline_characteristics_sas_codegen.py](../tests/test_baseline_characteristics_sas_codegen.py) — 自动化回归测试：覆盖 baseline characteristics sas codegen。
- [tests/test_categorical_builder_state.py](../tests/test_categorical_builder_state.py) — 自动化回归测试：覆盖 categorical builder state。
- [tests/test_categorical_configuration.py](../tests/test_categorical_configuration.py) — 自动化回归测试：覆盖 categorical configuration。
- [tests/test_categorical_engine.py](../tests/test_categorical_engine.py) — 自动化回归测试：覆盖 categorical engine。
- [tests/test_categorical_sas_codegen.py](../tests/test_categorical_sas_codegen.py) — 自动化回归测试：覆盖 categorical sas codegen。
- [tests/test_change_from_baseline.py](../tests/test_change_from_baseline.py) — 自动化回归测试：覆盖 change from baseline。
- [tests/test_change_from_baseline_sas_codegen.py](../tests/test_change_from_baseline_sas_codegen.py) — 自动化回归测试：覆盖 change from baseline sas codegen。
- [tests/test_change_from_baseline_shell.py](../tests/test_change_from_baseline_shell.py) — 自动化回归测试：覆盖 change from baseline shell。
- [tests/test_core_edition.py](../tests/test_core_edition.py) — 自动化回归测试：覆盖 core edition。
- [tests/test_data_store_export.py](../tests/test_data_store_export.py) — 自动化回归测试：覆盖 data store export。
- [tests/test_dataset_compare.py](../tests/test_dataset_compare.py) — 自动化回归测试：覆盖 dataset compare。
- [tests/test_efficacy_categorical.py](../tests/test_efficacy_categorical.py) — 自动化回归测试：覆盖 efficacy categorical。
- [tests/test_efficacy_categorical_builder.py](../tests/test_efficacy_categorical_builder.py) — 自动化回归测试：覆盖 efficacy categorical builder。
- [tests/test_efficacy_categorical_sas_codegen.py](../tests/test_efficacy_categorical_sas_codegen.py) — 自动化回归测试：覆盖 efficacy categorical sas codegen。
- [tests/test_efficacy_continuous.py](../tests/test_efficacy_continuous.py) — 自动化回归测试：覆盖 efficacy continuous。
- [tests/test_efficacy_continuous_builder.py](../tests/test_efficacy_continuous_builder.py) — 自动化回归测试：覆盖 efficacy continuous builder。
- [tests/test_efficacy_continuous_sas_codegen.py](../tests/test_efficacy_continuous_sas_codegen.py) — 自动化回归测试：覆盖 efficacy continuous sas codegen。
- [tests/test_excel_export_ui.py](../tests/test_excel_export_ui.py) — 自动化回归测试：覆盖 excel export ui。
- [tests/test_excel_exporter.py](../tests/test_excel_exporter.py) — 自动化回归测试：覆盖 excel exporter。
- [tests/test_filter_transaction.py](../tests/test_filter_transaction.py) — 自动化回归测试：覆盖 filter transaction。
- [tests/test_history.py](../tests/test_history.py) — 自动化回归测试：覆盖 history。
- [tests/test_history_dialog.py](../tests/test_history_dialog.py) — 自动化回归测试：覆盖 history dialog。
- [tests/test_listing.py](../tests/test_listing.py) — 自动化回归测试：覆盖 listing。
- [tests/test_listing_builder_state.py](../tests/test_listing_builder_state.py) — 自动化回归测试：覆盖 listing builder state。
- [tests/test_listing_sas_codegen.py](../tests/test_listing_sas_codegen.py) — 自动化回归测试：覆盖 listing sas codegen。
- [tests/test_merge_datasets.py](../tests/test_merge_datasets.py) — 自动化回归测试：覆盖 merge datasets。
- [tests/test_p21_dm_enrichment.py](../tests/test_p21_dm_enrichment.py) — 自动化回归测试：覆盖 p21 dm enrichment。
- [tests/test_p21_excel_export.py](../tests/test_p21_excel_export.py) — 自动化回归测试：覆盖 p21 excel export。
- [tests/test_p21_integration.py](../tests/test_p21_integration.py) — 自动化回归测试：覆盖 p21 integration。
- [tests/test_p21_packaging.py](../tests/test_p21_packaging.py) — 自动化回归测试：覆盖 p21 packaging。
- [tests/test_packaging.py](../tests/test_packaging.py) — 自动化回归测试：覆盖 packaging。
- [tests/test_proc_means_builder.py](../tests/test_proc_means_builder.py) — 自动化回归测试：覆盖 proc means builder。
- [tests/test_proc_means_builder_filter.py](../tests/test_proc_means_builder_filter.py) — 自动化回归测试：覆盖 proc means builder filter。
- [tests/test_proc_means_vertical.py](../tests/test_proc_means_vertical.py) — 自动化回归测试：覆盖 proc means vertical。
- [tests/test_proc_means_vertical_codegen.py](../tests/test_proc_means_vertical_codegen.py) — 自动化回归测试：覆盖 proc means vertical codegen。
- [tests/test_proc_means_vertical_shell.py](../tests/test_proc_means_vertical_shell.py) — 自动化回归测试：覆盖 proc means vertical shell。
- [tests/test_prx_candidate_probe.py](../tests/test_prx_candidate_probe.py) — 自动化回归测试：覆盖 prx candidate probe。
- [tests/test_prx_compat.py](../tests/test_prx_compat.py) — 自动化回归测试：覆盖 prx compat。
- [tests/test_prx_reader_fixtures.py](../tests/test_prx_reader_fixtures.py) — 自动化回归测试：覆盖 prx reader fixtures。
- [tests/test_prx_validation_program.py](../tests/test_prx_validation_program.py) — 自动化回归测试：覆盖 prx validation program。
- [tests/test_r_codegen.py](../tests/test_r_codegen.py) — 自动化回归测试：覆盖 r codegen。
- [tests/test_regex_builder_routes.py](../tests/test_regex_builder_routes.py) — 自动化回归测试：覆盖 regex builder routes。
- [tests/test_regex_help_panel.py](../tests/test_regex_help_panel.py) — 自动化回归测试：覆盖 regex help panel。
- [tests/test_rule_based.py](../tests/test_rule_based.py) — 自动化回归测试：覆盖 rule based。
- [tests/test_rule_based_configuration.py](../tests/test_rule_based_configuration.py) — 自动化回归测试：覆盖 rule based configuration。
- [tests/test_rule_based_sas_codegen.py](../tests/test_rule_based_sas_codegen.py) — 自动化回归测试：覆盖 rule based sas codegen。
- [tests/test_sas_codegen.py](../tests/test_sas_codegen.py) — 自动化回归测试：覆盖 sas codegen。
- [tests/test_sas_reader.py](../tests/test_sas_reader.py) — 自动化回归测试：覆盖 sas reader。
- [tests/test_sas_value_formatter.py](../tests/test_sas_value_formatter.py) — 自动化回归测试：覆盖 sas value formatter。
- [tests/test_sas_where_function_probe.py](../tests/test_sas_where_function_probe.py) — 自动化回归测试：覆盖 sas where function probe。
- [tests/test_sas_where_function_validation.py](../tests/test_sas_where_function_validation.py) — 自动化回归测试：覆盖 sas where function validation。
- [tests/test_sas_where_functions.py](../tests/test_sas_where_functions.py) — 自动化回归测试：覆盖 sas where functions。
- [tests/test_settings.py](../tests/test_settings.py) — 自动化回归测试：覆盖 settings。
- [tests/test_shell_assets.py](../tests/test_shell_assets.py) — 自动化回归测试：覆盖 shell assets。
- [tests/test_shift_table.py](../tests/test_shift_table.py) — 自动化回归测试：覆盖 shift table。
- [tests/test_shift_table_builder.py](../tests/test_shift_table_builder.py) — 自动化回归测试：覆盖 shift table builder。
- [tests/test_shift_table_sas_codegen.py](../tests/test_shift_table_sas_codegen.py) — 自动化回归测试：覆盖 shift table sas codegen。
- [tests/test_sidecar_isolation.py](../tests/test_sidecar_isolation.py) — 自动化回归测试：覆盖 sidecar isolation。
- [tests/test_sqlite_access.py](../tests/test_sqlite_access.py) — 自动化回归测试：覆盖 sqlite access。
- [tests/test_table_artifacts.py](../tests/test_table_artifacts.py) — 自动化回归测试：覆盖 table artifacts。
- [tests/test_table_model.py](../tests/test_table_model.py) — 自动化回归测试：覆盖 table model。
- [tests/test_table_shell_gallery.py](../tests/test_table_shell_gallery.py) — 自动化回归测试：覆盖 table shell gallery。
- [tests/test_temp_manager.py](../tests/test_temp_manager.py) — 自动化回归测试：覆盖 temp manager。
- [tests/test_ui_smoke.py](../tests/test_ui_smoke.py) — 自动化回归测试：覆盖 ui smoke。
- [tests/test_ui_widgets.py](../tests/test_ui_widgets.py) — 自动化回归测试：覆盖 ui widgets。
- [tests/test_validation_data.py](../tests/test_validation_data.py) — 自动化回归测试：覆盖 validation data。
- [tests/test_variables_panel.py](../tests/test_variables_panel.py) — 自动化回归测试：覆盖 variables panel。
- [tests/test_viewer_architecture.py](../tests/test_viewer_architecture.py) — 自动化回归测试：覆盖 viewer architecture。
- [tests/test_where_filter.py](../tests/test_where_filter.py) — 自动化回归测试：覆盖 where filter。
- [tests/test_where_highlighter.py](../tests/test_where_highlighter.py) — 自动化回归测试：覆盖 where highlighter。
- [tests/test_windows_association.py](../tests/test_windows_association.py) — 自动化回归测试：覆盖 windows association。
- [tests/test_windows_bundle_verifier.py](../tests/test_windows_bundle_verifier.py) — 自动化回归测试：覆盖 windows bundle verifier。
- [tests/test_workers.py](../tests/test_workers.py) — 自动化回归测试：覆盖 workers。
- [tests/test_workspace.py](../tests/test_workspace.py) — 自动化回归测试：覆盖 workspace。
- [tests/test_workspace_metadata_exporter.py](../tests/test_workspace_metadata_exporter.py) — 自动化回归测试：覆盖 workspace metadata exporter。

## Sidecar：sidecars
- [sidecars/p21-issue-explorer/P21IssueExplorer.spec](../sidecars/p21-issue-explorer/P21IssueExplorer.spec) — P21 Issue Explorer PyInstaller 打包描述。
- [sidecars/p21-issue-explorer/README.md](../sidecars/p21-issue-explorer/README.md) — P21 Issue Explorer 文档。
- [sidecars/p21-issue-explorer/pyproject.toml](../sidecars/p21-issue-explorer/pyproject.toml) — P21 Issue Explorer 项目/依赖配置。
- [sidecars/p21-issue-explorer/run_p21.py](../sidecars/p21-issue-explorer/run_p21.py) — P21 Issue Explorer 模块或资源。
- [sidecars/p21-issue-explorer/src/p21_issue_explorer/__init__.py](../sidecars/p21-issue-explorer/src/p21_issue_explorer/__init__.py) — P21 Issue Explorer 模块或资源。
- [sidecars/p21-issue-explorer/src/p21_issue_explorer/__main__.py](../sidecars/p21-issue-explorer/src/p21_issue_explorer/__main__.py) — P21 Issue Explorer 模块或资源。
- [sidecars/p21-issue-explorer/src/p21_issue_explorer/app.py](../sidecars/p21-issue-explorer/src/p21_issue_explorer/app.py) — P21 Issue Explorer 模块或资源。
- [sidecars/p21-issue-explorer/src/p21_issue_explorer/comparison/__init__.py](../sidecars/p21-issue-explorer/src/p21_issue_explorer/comparison/__init__.py) — P21 Issue Explorer 模块或资源。
- [sidecars/p21-issue-explorer/src/p21_issue_explorer/comparison/comparator.py](../sidecars/p21-issue-explorer/src/p21_issue_explorer/comparison/comparator.py) — P21 Issue Explorer 模块或资源。
- [sidecars/p21-issue-explorer/src/p21_issue_explorer/diagnostics.py](../sidecars/p21-issue-explorer/src/p21_issue_explorer/diagnostics.py) — P21 Issue Explorer 模块或资源。
- [sidecars/p21-issue-explorer/src/p21_issue_explorer/integration/__init__.py](../sidecars/p21-issue-explorer/src/p21_issue_explorer/integration/__init__.py) — Viewer/P21 integration。
- [sidecars/p21-issue-explorer/src/p21_issue_explorer/integration/protocol.py](../sidecars/p21-issue-explorer/src/p21_issue_explorer/integration/protocol.py) — Viewer/P21 integration。
- [sidecars/p21-issue-explorer/src/p21_issue_explorer/integration/snapshot_contract.py](../sidecars/p21-issue-explorer/src/p21_issue_explorer/integration/snapshot_contract.py) — Viewer/P21 integration。
- [sidecars/p21-issue-explorer/src/p21_issue_explorer/integration/snapshot_provider.py](../sidecars/p21-issue-explorer/src/p21_issue_explorer/integration/snapshot_provider.py) — Viewer/P21 integration。
- [sidecars/p21-issue-explorer/src/p21_issue_explorer/integration/snapshot_reader.py](../sidecars/p21-issue-explorer/src/p21_issue_explorer/integration/snapshot_reader.py) — Viewer/P21 integration。
- [sidecars/p21-issue-explorer/src/p21_issue_explorer/ipc_client.py](../sidecars/p21-issue-explorer/src/p21_issue_explorer/ipc_client.py) — P21 Issue Explorer 模块或资源。
- [sidecars/p21-issue-explorer/src/p21_issue_explorer/matching/__init__.py](../sidecars/p21-issue-explorer/src/p21_issue_explorer/matching/__init__.py) — P21 issue matching 逻辑。
- [sidecars/p21-issue-explorer/src/p21_issue_explorer/matching/cache.py](../sidecars/p21-issue-explorer/src/p21_issue_explorer/matching/cache.py) — P21 issue matching 逻辑。
- [sidecars/p21-issue-explorer/src/p21_issue_explorer/matching/matcher.py](../sidecars/p21-issue-explorer/src/p21_issue_explorer/matching/matcher.py) — P21 issue matching 逻辑。
- [sidecars/p21-issue-explorer/src/p21_issue_explorer/matching/normalization.py](../sidecars/p21-issue-explorer/src/p21_issue_explorer/matching/normalization.py) — P21 issue matching 逻辑。
- [sidecars/p21-issue-explorer/src/p21_issue_explorer/matching/record_matcher.py](../sidecars/p21-issue-explorer/src/p21_issue_explorer/matching/record_matcher.py) — P21 issue matching 逻辑。
- [sidecars/p21-issue-explorer/src/p21_issue_explorer/matching/value_alignment.py](../sidecars/p21-issue-explorer/src/p21_issue_explorer/matching/value_alignment.py) — P21 issue matching 逻辑。
- [sidecars/p21-issue-explorer/src/p21_issue_explorer/matching/where_builder.py](../sidecars/p21-issue-explorer/src/p21_issue_explorer/matching/where_builder.py) — P21 issue matching 逻辑。
- [sidecars/p21-issue-explorer/src/p21_issue_explorer/models/__init__.py](../sidecars/p21-issue-explorer/src/p21_issue_explorer/models/__init__.py) — P21 typed model。
- [sidecars/p21-issue-explorer/src/p21_issue_explorer/models/comparison.py](../sidecars/p21-issue-explorer/src/p21_issue_explorer/models/comparison.py) — P21 typed model。
- [sidecars/p21-issue-explorer/src/p21_issue_explorer/models/issue.py](../sidecars/p21-issue-explorer/src/p21_issue_explorer/models/issue.py) — P21 typed model。
- [sidecars/p21-issue-explorer/src/p21_issue_explorer/models/match.py](../sidecars/p21-issue-explorer/src/p21_issue_explorer/models/match.py) — P21 typed model。
- [sidecars/p21-issue-explorer/src/p21_issue_explorer/models/view_request.py](../sidecars/p21-issue-explorer/src/p21_issue_explorer/models/view_request.py) — P21 typed model。
- [sidecars/p21-issue-explorer/src/p21_issue_explorer/report/__init__.py](../sidecars/p21-issue-explorer/src/p21_issue_explorer/report/__init__.py) — P21 report reader/解析。
- [sidecars/p21-issue-explorer/src/p21_issue_explorer/report/dm_variables.py](../sidecars/p21-issue-explorer/src/p21_issue_explorer/report/dm_variables.py) — P21 report reader/解析。
- [sidecars/p21-issue-explorer/src/p21_issue_explorer/report/header_detection.py](../sidecars/p21-issue-explorer/src/p21_issue_explorer/report/header_detection.py) — P21 report reader/解析。
- [sidecars/p21-issue-explorer/src/p21_issue_explorer/report/reader.py](../sidecars/p21-issue-explorer/src/p21_issue_explorer/report/reader.py) — P21 report reader/解析。
- [sidecars/p21-issue-explorer/src/p21_issue_explorer/ui/__init__.py](../sidecars/p21-issue-explorer/src/p21_issue_explorer/ui/__init__.py) — P21 Issue Explorer UI 组件。
- [sidecars/p21-issue-explorer/src/p21_issue_explorer/ui/candidate_table.py](../sidecars/p21-issue-explorer/src/p21_issue_explorer/ui/candidate_table.py) — P21 Issue Explorer UI 组件。
- [sidecars/p21-issue-explorer/src/p21_issue_explorer/ui/explorer_page.py](../sidecars/p21-issue-explorer/src/p21_issue_explorer/ui/explorer_page.py) — P21 Issue Explorer UI 组件。
- [sidecars/p21-issue-explorer/src/p21_issue_explorer/ui/import_page.py](../sidecars/p21-issue-explorer/src/p21_issue_explorer/ui/import_page.py) — P21 Issue Explorer UI 组件。
- [sidecars/p21-issue-explorer/src/p21_issue_explorer/ui/issue_detail.py](../sidecars/p21-issue-explorer/src/p21_issue_explorer/ui/issue_detail.py) — P21 Issue Explorer UI 组件。
- [sidecars/p21-issue-explorer/src/p21_issue_explorer/ui/issue_table.py](../sidecars/p21-issue-explorer/src/p21_issue_explorer/ui/issue_table.py) — P21 Issue Explorer UI 组件。
- [sidecars/p21-issue-explorer/src/p21_issue_explorer/ui/main_window.py](../sidecars/p21-issue-explorer/src/p21_issue_explorer/ui/main_window.py) — P21 Issue Explorer UI 组件。
- [sidecars/p21-issue-explorer/src/p21_issue_explorer/ui/rule_summary.py](../sidecars/p21-issue-explorer/src/p21_issue_explorer/ui/rule_summary.py) — P21 Issue Explorer UI 组件。
- [sidecars/p21-issue-explorer/src/p21_issue_explorer/ui/theme.py](../sidecars/p21-issue-explorer/src/p21_issue_explorer/ui/theme.py) — P21 Issue Explorer UI 组件。
- [sidecars/p21-issue-explorer/tests/__init__.py](../sidecars/p21-issue-explorer/tests/__init__.py) — P21 Issue Explorer 自动化测试。
- [sidecars/p21-issue-explorer/tests/fixtures/README.md](../sidecars/p21-issue-explorer/tests/fixtures/README.md) — P21 Issue Explorer 测试输入/预期 fixture。
- [sidecars/p21-issue-explorer/tests/fixtures/expected_matches.json](../sidecars/p21-issue-explorer/tests/fixtures/expected_matches.json) — P21 Issue Explorer 测试输入/预期 fixture。
- [sidecars/p21-issue-explorer/tests/fixtures/p21_duplicate_column.xlsx](../sidecars/p21-issue-explorer/tests/fixtures/p21_duplicate_column.xlsx) — P21 Issue Explorer 测试输入/预期 fixture。
- [sidecars/p21-issue-explorer/tests/fixtures/p21_missing_column.xlsx](../sidecars/p21-issue-explorer/tests/fixtures/p21_missing_column.xlsx) — P21 Issue Explorer 测试输入/预期 fixture。
- [sidecars/p21-issue-explorer/tests/fixtures/p21_missing_issue_details.xlsx](../sidecars/p21-issue-explorer/tests/fixtures/p21_missing_issue_details.xlsx) — P21 Issue Explorer 测试输入/预期 fixture。
- [sidecars/p21-issue-explorer/tests/fixtures/p21_synthetic_report.xlsx](../sidecars/p21-issue-explorer/tests/fixtures/p21_synthetic_report.xlsx) — P21 Issue Explorer 测试输入/预期 fixture。
- [sidecars/p21-issue-explorer/tests/fixtures/synthetic_current_ae.csv](../sidecars/p21-issue-explorer/tests/fixtures/synthetic_current_ae.csv) — P21 Issue Explorer 测试输入/预期 fixture。
- [sidecars/p21-issue-explorer/tests/fixtures/synthetic_current_lb.csv](../sidecars/p21-issue-explorer/tests/fixtures/synthetic_current_lb.csv) — P21 Issue Explorer 测试输入/预期 fixture。
- [sidecars/p21-issue-explorer/tests/fixtures/synthetic_current_metadata.json](../sidecars/p21-issue-explorer/tests/fixtures/synthetic_current_metadata.json) — P21 Issue Explorer 测试输入/预期 fixture。
- [sidecars/p21-issue-explorer/tests/snapshot_factory.py](../sidecars/p21-issue-explorer/tests/snapshot_factory.py) — P21 Issue Explorer 自动化测试。
- [sidecars/p21-issue-explorer/tests/unit/__init__.py](../sidecars/p21-issue-explorer/tests/unit/__init__.py) — P21 Issue Explorer 自动化测试。
- [sidecars/p21-issue-explorer/tests/unit/test_app_arguments.py](../sidecars/p21-issue-explorer/tests/unit/test_app_arguments.py) — P21 Issue Explorer 自动化测试。
- [sidecars/p21-issue-explorer/tests/unit/test_architecture.py](../sidecars/p21-issue-explorer/tests/unit/test_architecture.py) — P21 Issue Explorer 自动化测试。
- [sidecars/p21-issue-explorer/tests/unit/test_cache_and_stability.py](../sidecars/p21-issue-explorer/tests/unit/test_cache_and_stability.py) — P21 Issue Explorer 自动化测试。
- [sidecars/p21-issue-explorer/tests/unit/test_dm_variables.py](../sidecars/p21-issue-explorer/tests/unit/test_dm_variables.py) — P21 Issue Explorer 自动化测试。
- [sidecars/p21-issue-explorer/tests/unit/test_explorer_ui.py](../sidecars/p21-issue-explorer/tests/unit/test_explorer_ui.py) — P21 Issue Explorer 自动化测试。
- [sidecars/p21-issue-explorer/tests/unit/test_fixture_contract.py](../sidecars/p21-issue-explorer/tests/unit/test_fixture_contract.py) — P21 Issue Explorer 自动化测试。
- [sidecars/p21-issue-explorer/tests/unit/test_header_detection.py](../sidecars/p21-issue-explorer/tests/unit/test_header_detection.py) — P21 Issue Explorer 自动化测试。
- [sidecars/p21-issue-explorer/tests/unit/test_ipc_client.py](../sidecars/p21-issue-explorer/tests/unit/test_ipc_client.py) — P21 Issue Explorer 自动化测试。
- [sidecars/p21-issue-explorer/tests/unit/test_matching_fixture.py](../sidecars/p21-issue-explorer/tests/unit/test_matching_fixture.py) — P21 Issue Explorer 自动化测试。
- [sidecars/p21-issue-explorer/tests/unit/test_matching_rules.py](../sidecars/p21-issue-explorer/tests/unit/test_matching_rules.py) — P21 Issue Explorer 自动化测试。
- [sidecars/p21-issue-explorer/tests/unit/test_record_matcher.py](../sidecars/p21-issue-explorer/tests/unit/test_record_matcher.py) — P21 Issue Explorer 自动化测试。
- [sidecars/p21-issue-explorer/tests/unit/test_report_comparison.py](../sidecars/p21-issue-explorer/tests/unit/test_report_comparison.py) — P21 Issue Explorer 自动化测试。
- [sidecars/p21-issue-explorer/tests/unit/test_report_reader.py](../sidecars/p21-issue-explorer/tests/unit/test_report_reader.py) — P21 Issue Explorer 自动化测试。
- [sidecars/p21-issue-explorer/tests/unit/test_snapshot_reader.py](../sidecars/p21-issue-explorer/tests/unit/test_snapshot_reader.py) — P21 Issue Explorer 自动化测试。
- [sidecars/p21-issue-explorer/tests/unit/test_ui_models.py](../sidecars/p21-issue-explorer/tests/unit/test_ui_models.py) — P21 Issue Explorer 自动化测试。
- [sidecars/p21-issue-explorer/tests/unit/test_ui_smoke.py](../sidecars/p21-issue-explorer/tests/unit/test_ui_smoke.py) — P21 Issue Explorer 自动化测试。
- [sidecars/p21-issue-explorer/tests/unit/test_where_builder.py](../sidecars/p21-issue-explorer/tests/unit/test_where_builder.py) — P21 Issue Explorer 自动化测试。

## 外部验证数据：validation_data
- [validation_data/etfl/LICENSE.siera](../validation_data/etfl/LICENSE.siera) — ETFL validation 许可文件。
- [validation_data/etfl/SOURCE.md](../validation_data/etfl/SOURCE.md) — ETFL validation 数据说明。
- [validation_data/etfl/adam/ars-lb-t01/adlb.xpt](../validation_data/etfl/adam/ars-lb-t01/adlb.xpt) — ETFL validation SAS XPT 数据集。
- [validation_data/etfl/adam/ars-lb-t01/adsl.xpt](../validation_data/etfl/adam/ars-lb-t01/adsl.xpt) — ETFL validation SAS XPT 数据集。
- [validation_data/etfl/adam/ars-lb-t02/adlb.xpt](../validation_data/etfl/adam/ars-lb-t02/adlb.xpt) — ETFL validation SAS XPT 数据集。
- [validation_data/etfl/adam/ars-lb-t02/adsl.xpt](../validation_data/etfl/adam/ars-lb-t02/adsl.xpt) — ETFL validation SAS XPT 数据集。
- [validation_data/etfl/adam/ars-vs-t01/adsl.xpt](../validation_data/etfl/adam/ars-vs-t01/adsl.xpt) — ETFL validation SAS XPT 数据集。
- [validation_data/etfl/adam/ars-vs-t01/advs.xpt](../validation_data/etfl/adam/ars-vs-t01/advs.xpt) — ETFL validation SAS XPT 数据集。
- [validation_data/etfl/adam/fda-ae-t06/adae.xpt](../validation_data/etfl/adam/fda-ae-t06/adae.xpt) — ETFL validation SAS XPT 数据集。
- [validation_data/etfl/adam/fda-ae-t06/adsl.xpt](../validation_data/etfl/adam/fda-ae-t06/adsl.xpt) — ETFL validation SAS XPT 数据集。
- [validation_data/etfl/adam/fda-ae-t07/adsl.xpt](../validation_data/etfl/adam/fda-ae-t07/adsl.xpt) — ETFL validation SAS XPT 数据集。
- [validation_data/etfl/adam/fda-ae-t09/adae.xpt](../validation_data/etfl/adam/fda-ae-t09/adae.xpt) — ETFL validation SAS XPT 数据集。
- [validation_data/etfl/adam/fda-ae-t09/adsl.xpt](../validation_data/etfl/adam/fda-ae-t09/adsl.xpt) — ETFL validation SAS XPT 数据集。
- [validation_data/etfl/adam/fda-ae-t12/adae.xpt](../validation_data/etfl/adam/fda-ae-t12/adae.xpt) — ETFL validation SAS XPT 数据集。
- [validation_data/etfl/adam/fda-ae-t12/adsl.xpt](../validation_data/etfl/adam/fda-ae-t12/adsl.xpt) — ETFL validation SAS XPT 数据集。
- [validation_data/etfl/adam/fda-ae-t13/adae.xpt](../validation_data/etfl/adam/fda-ae-t13/adae.xpt) — ETFL validation SAS XPT 数据集。
- [validation_data/etfl/adam/fda-ae-t13/adsl.xpt](../validation_data/etfl/adam/fda-ae-t13/adsl.xpt) — ETFL validation SAS XPT 数据集。
- [validation_data/etfl/adam/fda-ae-t36/adae.xpt](../validation_data/etfl/adam/fda-ae-t36/adae.xpt) — ETFL validation SAS XPT 数据集。
- [validation_data/etfl/adam/fda-ae-t36/adsl.xpt](../validation_data/etfl/adam/fda-ae-t36/adsl.xpt) — ETFL validation SAS XPT 数据集。
- [validation_data/etfl/adam/fda-dm-t02/adsl.xpt](../validation_data/etfl/adam/fda-dm-t02/adsl.xpt) — ETFL validation SAS XPT 数据集。
- [validation_data/etfl/adam/fda-ds-t04/adsl.xpt](../validation_data/etfl/adam/fda-ds-t04/adsl.xpt) — ETFL validation SAS XPT 数据集。
- [validation_data/etfl/adam/fda-ex-t05/adsl.xpt](../validation_data/etfl/adam/fda-ex-t05/adsl.xpt) — ETFL validation SAS XPT 数据集。
- [validation_data/etfl/metadata/ars-lb-t01-siera.json](../validation_data/etfl/metadata/ars-lb-t01-siera.json) — ETFL validation metadata 或 ARD reference。
- [validation_data/etfl/metadata/ars-lb-t02-siera.json](../validation_data/etfl/metadata/ars-lb-t02-siera.json) — ETFL validation metadata 或 ARD reference。
- [validation_data/etfl/metadata/ars-vs-t01-siera.json](../validation_data/etfl/metadata/ars-vs-t01-siera.json) — ETFL validation metadata 或 ARD reference。
- [validation_data/etfl/metadata/fda-ae-t06-siera.json](../validation_data/etfl/metadata/fda-ae-t06-siera.json) — ETFL validation metadata 或 ARD reference。
- [validation_data/etfl/metadata/fda-ae-t07-siera.json](../validation_data/etfl/metadata/fda-ae-t07-siera.json) — ETFL validation metadata 或 ARD reference。
- [validation_data/etfl/metadata/fda-ae-t09-siera.json](../validation_data/etfl/metadata/fda-ae-t09-siera.json) — ETFL validation metadata 或 ARD reference。
- [validation_data/etfl/metadata/fda-ae-t12-siera.json](../validation_data/etfl/metadata/fda-ae-t12-siera.json) — ETFL validation metadata 或 ARD reference。
- [validation_data/etfl/metadata/fda-ae-t13-siera.json](../validation_data/etfl/metadata/fda-ae-t13-siera.json) — ETFL validation metadata 或 ARD reference。
- [validation_data/etfl/metadata/fda-ae-t36-siera.json](../validation_data/etfl/metadata/fda-ae-t36-siera.json) — ETFL validation metadata 或 ARD reference。
- [validation_data/etfl/metadata/fda-dm-t02-siera.json](../validation_data/etfl/metadata/fda-dm-t02-siera.json) — ETFL validation metadata 或 ARD reference。
- [validation_data/etfl/metadata/fda-ds-t04-siera.json](../validation_data/etfl/metadata/fda-ds-t04-siera.json) — ETFL validation metadata 或 ARD reference。
- [validation_data/etfl/metadata/fda-ex-t05-siera.json](../validation_data/etfl/metadata/fda-ex-t05-siera.json) — ETFL validation metadata 或 ARD reference。
- [validation_data/etfl/reference/ars-lb-t01-ard.json](../validation_data/etfl/reference/ars-lb-t01-ard.json) — ETFL validation metadata 或 ARD reference。
- [validation_data/etfl/reference/ars-lb-t02-ard.json](../validation_data/etfl/reference/ars-lb-t02-ard.json) — ETFL validation metadata 或 ARD reference。
- [validation_data/etfl/reference/ars-vs-t01-ard.json](../validation_data/etfl/reference/ars-vs-t01-ard.json) — ETFL validation metadata 或 ARD reference。
- [validation_data/etfl/reference/fda-ae-t06-ard.json](../validation_data/etfl/reference/fda-ae-t06-ard.json) — ETFL validation metadata 或 ARD reference。
- [validation_data/etfl/reference/fda-ae-t07-ard.json](../validation_data/etfl/reference/fda-ae-t07-ard.json) — ETFL validation metadata 或 ARD reference。
- [validation_data/etfl/reference/fda-ae-t09-ard.json](../validation_data/etfl/reference/fda-ae-t09-ard.json) — ETFL validation metadata 或 ARD reference。
- [validation_data/etfl/reference/fda-ae-t12-ard.json](../validation_data/etfl/reference/fda-ae-t12-ard.json) — ETFL validation metadata 或 ARD reference。
- [validation_data/etfl/reference/fda-ae-t13-ard.json](../validation_data/etfl/reference/fda-ae-t13-ard.json) — ETFL validation metadata 或 ARD reference。
- [validation_data/etfl/reference/fda-ae-t36-ard.json](../validation_data/etfl/reference/fda-ae-t36-ard.json) — ETFL validation metadata 或 ARD reference。
- [validation_data/etfl/reference/fda-dm-t02-ard.json](../validation_data/etfl/reference/fda-dm-t02-ard.json) — ETFL validation metadata 或 ARD reference。
- [validation_data/etfl/reference/fda-ds-t04-ard.json](../validation_data/etfl/reference/fda-ds-t04-ard.json) — ETFL validation metadata 或 ARD reference。
- [validation_data/etfl/reference/fda-ex-t05-ard.json](../validation_data/etfl/reference/fda-ex-t05-ard.json) — ETFL validation metadata 或 ARD reference。
## 索引维护
- 新增或删除受版本控制的文件时，同步更新本索引；描述应说明职责而不是实现细节。
- 构建目录、虚拟环境、缓存和本地运行输出继续由 `.gitignore` 管理，不把它们写入项目索引。
<!-- FILE_INVENTORY_END -->
