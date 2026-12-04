# Windows acceptance checklist

在 64 位 Windows 10/11 和最终发布的 `SASDataViewer.exe` 上执行。

## Recorded acceptance results

### 2026-12-04 — GitHub automatic CDISC package

- **Package:** GitHub Actions 自动生成的 CDISC 压缩包。
- **Action:** 在 Windows 上下载并完整解压后直接使用。
- **Result:** CDISC 版本可以正常启动和使用，当前未发现阻塞问题。
- **Scope:** 这是 CDISC 包的实际用户验收记录；不代表 Base、P21-only、组合包或完整真实 CORE/Windows 验收已经完成。

1. 打开一个代表性的 SDTM/ADaM `.sas7bdat`，核对 row count、变量名、label、type、length、format 和若干日期/特殊 missing 显示。
2. 加载完成后，在 SAS 中覆盖源文件；随后删除并重新生成源文件。两项操作都必须成功，旧 Tab 仍显示其临时快照。
3. 同时打开至少三个数据集，切换/关闭 Tab，并确认关闭后对应 `%LOCALAPPDATA%\ClinicalDataViewer\temp` 子目录消失。
4. 在 100,000 行以上数据集上确认首批 20,000 行先显示、后台缓存计数持续增加；缓存期间窗口可响应，完成前全量筛选/排序/查找/跳转/导出禁用，完成后自动启用。
5. 取消 Select All 后再次点击，确认全部变量恢复；再测试逐列隐藏、隐藏全部列和重新全选。
6. 滚到底部并正反排序；按 `Ctrl+G` 直接跳到远端中间行，确认无需先载入全部前置页面。
7. 执行列对常量和列对列 WHERE，包括 `AESTDTC <= AEENDTC`、`IN/NOT IN`、`CONTAINS`/`?`、`AND`/`&`、`OR`/`|`、`BETWEEN`、`LIKE`、`IS NULL/MISSING`；核对筛选行数。故意输入未闭合引号、未知变量和类型不匹配，确认输入保留且错误清晰。
8. 按 `Ctrl+F` 查找当前显示文本，使用 `F3`/`Shift+F3` 前后查找，确认只搜索当前筛选结果和当前显示列。
9. 退出并重启，确认 Filter History 可恢复；测试当前数据集/全局、回填、删除和清空。列头筛选成功后，历史应保存手写条件与列头条件合成的完整 WHERE；恢复后 Apply 应得到相同结果。
10. 筛选后隐藏部分列并排序，导出 CSV；确认 BOM、表头、列集合、行集合、行数和顺序与当前视图一致。
11. 修改源文件后 Reload，确认显示列和有效 WHERE 得到保留，并显示新数据。
12. 在打开、Reload 和导出大文件期间持续拖动窗口、切换已有 Tab，确认主线程不冻结。
13. 强制结束进程，等待配置的遗留阈值后重启，确认旧 `cde-*` 会话被清理；近期其他实例的会话不得被删除。
14. 点击表头文字区域确认仍排序；点击右侧 `▼` 确认只打开筛选。验证 Values 搜索、Select All、Missing、数值 Between、字符 Contains 和蓝色筛选标签。只选 `PARAMCD=ALB` 时 WHERE 必须是 `PARAMCD in ("ALB")`，没有多余外层括号且不得自动包含 missing；明确勾选 Missing 后才加入小写的 `or missing(PARAMCD)`。其他自动生成关键词也应使用小写。
15. 同时应用手写 WHERE 与两个列头筛选，确认状态行数、Ctrl+F、PROC MEANS、CSV 和 Filter History 都使用相同的最终结果。直接按 Apply 不应重复叠加条件；手工修改生成的 WHERE 后 Apply，应清除旧蓝色筛选标签并以编辑框整体为准。
16. 非数值列右键 PROC MEANS 应禁用；数值列应在后台计算。核对固定 `USUBJID` 的 n、观测 N、NMISS、Mean、SD、SE、QNTLDEF=5 分位数、Min/Max 和 Student-t 均值 CI。
17. 分别设置 PROC MEANS 的 Mean=2、SD=3、Median=1、Min/Max=0 位小数，同时修改置信水平和显示统计量；重启后确认每项设置恢复。n/N/NMISS 保持整数，显示四舍五入但计算值和源值不变。
18. 在行号上按 Ctrl 非连续选择 2–20 行并比较；浅黄色只能出现在所选行与差异列的交叉单元格，并应在蓝色整行选中状态下仍清晰可见；所选行的相同值列保持蓝色，未选中的其他行不得高亮，隐藏变量差异仍在 Analysis 面板列出。
19. 改变筛选、排序、Reload 或关闭 Tab，确认旧行比较和高亮被清除。
20. 从 PowerShell 运行 `SASDataViewer.exe "C:\clinical test\中文\adae.sas7bdat"`，确认含空格/中文的传入文件自动打开。再用 Windows“始终使用此应用”关联 `.sas7bdat` 后双击文件，确认新 Viewer 窗口自动打开该数据集；加载后源文件仍可覆盖和删除。
21. 从 Filter History 回填包含列头筛选的完整 WHERE 并 Apply，确认结果一致。当前版本不要求恢复原来的列头复选框/蓝色标签，只要求条件语义与结果一致。
22. 在表头筛选 Search loaded values 中粘贴一个已加载的完整值，确认优先显示精确匹配，Apply 后 WHERE 为该值的 `in` 条件，而不是 `not missing(...)`。再测试多个部分匹配、无匹配、Missing 和超过 2,000 个候选值的截断列表；搜索有效时 Select All Matching 只能影响当前可见匹配值。
23. 使用构建脚本生成 `SASDataViewer-Windows-x64.zip`，将 ZIP 复制到没有 Python 的干净 Windows 机器并完整解压。确认 `SASDataViewer\SASDataViewer.exe` 与 `_internal` 同时存在，程序可启动、可打开数据，并且不能只复制 EXE 单独运行。核对脚本输出的 ZIP SHA256。
24. 打开 `Tools > Compare Datasets`，分别从现有 Tab 和 Browse 选择 Main/QC。Browse 的文件应作为普通 Tab 打开，缓存完成前 Compare 禁用；完成后原始 Main/QC 文件仍可由 SAS 覆盖或删除。
25. 使用包含重复 Group、顺序交换、错误 `AVISITN/ASEQ`、数值 tolerance 范围内/外差异、Main/QC 独有记录和近似候选的数据验证 Dataset Compare。确认 Hungarian 匹配不重复使用 observation，threshold 产生 Unmatched，近似候选产生 Ambiguous，状态使用 Main/QC 而不是 A/B 代码。
26. Compare Result 只保留差异或匹配异常 observation；正常匹配按 Main 后 QC 相邻显示，差异变量的两侧单元格均为浅黄色。指定 Key Variables 后，key 不同时只正式标记 key；key 相同时再标记其余差异。
27. 在 Compare Result 使用 Variables、手写 WHERE、表头筛选、排序、Ctrl+F、Ctrl+G、复制和 CSV。任一侧命中筛选应保留整个匹配对，排序后 Main/QC 不得拆散；CSV 行、列和顺序与当前结果一致。Reload、PROC MEANS 和把 Compare Result 再作为 Compare 输入应禁用。关闭结果 Tab 后对应临时 SQLite 目录应删除。
28. 不带参数运行 `scripts\build_windows.ps1`，解压 `SASDataViewer-Windows-x64.zip`；确认 `_internal` 中没有 `p21-sidecar-manifest.json` 和 `p21-sidecar`，`Tools` 菜单不显示 P21 Issue Explorer。
29. 运行 `scripts\build_windows.ps1 -IncludeP21`，确认同时生成基础 ZIP 和 `SASDataViewer-P21-Windows-x64.zip`；P21 包包含 `_internal\p21-sidecar-manifest.json`、`_internal\p21-sidecar\P21IssueExplorer.exe` 及其 `_internal` runtime，manifest SHA256 与 executable 一致。
30. 将两个 ZIP 分别复制到没有 Python、没有项目源码且断开外网的干净 Windows 10/11 x64 机器，完整解压；确认两版 Viewer 都能打开 SAS 数据，基础版隐藏 P21 菜单，P21 版显示菜单并可启动/关闭 side-car。
31. 在 P21 版打开对应 domain 的当前数据，导入 worksheet 名为 `Issue Details` 的最新 report；验证 Rule ID 汇总、issue 数与当前候选数、绿色 exact、黄色 review、红色 Not Found、单 issue 新结果视图、Rule 全部候选视图和可见 WHERE。多条候选必须全部保留。
32. P21 Explorer 运行时强制结束 `P21IssueExplorer.exe`，确认 Viewer 和已打开的数据仍可使用；重新从 Tools 启动后应恢复。正常退出 Viewer 后，P21 snapshot/result 临时目录应清理。
33. 在构建机运行 `scripts\build_windows_all.ps1`，确认一次构建生成四个唯一 ZIP：`SASDataViewer-Windows-x64.zip`、`SASDataViewer-P21-Windows-x64.zip`、`SASDataViewer-CDISC-Windows-x64.zip` 和 `SASDataViewer-P21-CDISC-Windows-x64.zip`。分别解压检查 Base 不含任何 side-car，P21-only 只含 P21，CDISC-only 只含 CDISC，组合包同时含两者；核对四个 ZIP 的 SHA256。CDISC 目标机验收仍需按前述 Python 3.12、runtime 安装和 CORE probe 流程执行。
