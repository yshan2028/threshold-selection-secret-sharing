# Availability-constrained threshold selection for secret sharing

本文件为 README.md 的中文版，内容以英文版为准。

本仓库包含论文全部表格、图和稳健性结果所用的代码、运行记录和输出。一条命令即可
重跑整个研究，并检查新输出是否与 `results/` 一致。

## 快速开始

需要 Docker，约 5 分钟（首次构建镜像另需几分钟和约 100 MB 下载）。

```sh
sh data/get_data.sh   # 下载数据集（313 MB）并核对 SHA-256
sh reproduce.sh       # 在固定版本镜像中重跑全部步骤并与 results/ 比对
```

最后一行应以 `PASS` 开头。任何数值变化或文件缺失都会输出 `FAIL` 并列出差异。

## 不重跑的检查

只需 Python 3.9+，几秒钟完成，不需要数据集。

```sh
python3 -m unittest discover -s tests   # 单元测试和已知答案测试
python3 scripts/verify_outputs.py       # 从 results/ 重算关键数字，最后输出 PASS
```

`verify_outputs.py` 只用标准库。它从保留文件重算表 2 的完成次数和 Wilson 区间、
逐格 Newcombe 区间（每个种子 45,000 次留出试验）、表 3、表 S1 背后的精确检查，
以及 12 个种子的汇总；另外重算 `results/context_free/` 中的上下文无关对照。

## 本地多进程预试验

新增测试通过回环 TCP 连接独立托管进程，实际分发、校验并重构 Shamir 份额，
覆盖超时、遗漏、无效份额、错误身份和进程退出后恢复。不需要购买数据集，
也不修改原有 `results/`。使用 Python 3.12 标准库：

```sh
python3 scripts/run_local_nodes.py \
  --config config/local_nodes_preflight.json \
  --output-dir runs/local-nodes-20261116-a
python3 scripts/check_local_nodes.py runs/local-nodes-20261116-a
```

每次运行必须用新的输出目录。实际耗时和完成次数可能随同机调度变化；
检查脚本复算本次保留记录，不要求历史时间值逐次一致。

解释结果前请阅读 [实验协议](docs/local_nodes_protocol.md)。
TrustTrade 对照明确限定为式 (12) 回退规则，使用相同政策最小值和公开声明的
合成风险输入，不是完整 APCS。已保留原文默认权重；完整目标函数缺少部署成本
映射时会报错。该测试不代表真实多机或生产验证，也不授权租云服务器。
原研究复现命令不受影响。

## 多机预试验准备

独立 SSH 运行器固定主机密钥，份额服务仍只监听各主机的回环地址。
默认命令仅检查配置，不连接网络：

```sh
python3 scripts/run_cloud_pilot.py
```

源码部署包、5 容器本地 SSH 演练、部署步骤、预试验配置和预算模板见
[cloud/README.md](cloud/README.md)。本地演练不是云端实验。
远端目标、云厂商、地区、预算和实际执行仍需单独授权；正式实验设计和
完整 APCS 数值比较尚未完成。

## 论文条目 → 输出文件

| 论文条目 | 输出文件 |
|---|---|
| 表 2（所选阈值、留出完成率） | `results/heldout/seed20260928/context_cells.csv` |
| 表 3（精确要求检查） | `results/exact_check.txt` |
| 表 4（匹配完成率） | `results/heldout/seed20260928/pooled_nq.csv`；覆盖率见 `results/primary/seed20260928/summary.csv` |
| 图 1、图 2 | `results/figures/fig1_heldout_completion.*`、`fig2_fixed_minus_tmin.*` |
| 第 5.2 节和第 6 节事后检查（oracle、Clopper-Pearson、q 余量、相关响应、t_min 比例） | `results/independent_checks.txt` |
| 第 6 节，第二种子 | `results/*/seed20261010/`、`results/seed_comparison/` |
| 第 6 节，另外 12 个种子 | `results_seeds/summary.csv`（逐种子：`results_seeds/seed<N>/`） |
| 表 S1、图 S1 | `results/sensitivity/seed20260928/`、`results/figures/figS1_sensitivity.*` |
| 表 S2（参数） | `scripts/threshold_rule.py` 顶部的常量 |
| 以上表格的可读汇总 | `results/tables.md` |
| 补充：重复校准下的精确运行特性；同样校准的上下文无关对照 | `results/operating_characteristics/`、`results/context_free/`（`summary.md`；判定标准事先写在 `docs/preregistered_expectations.md`） |

重跑的图使用 Matplotlib 自带的 STIXGeneral；论文印刷版用 Times New Roman，数据相同。
要画出与论文相同字体的图（需要 Matplotlib 和含 `Times New Roman*.ttf` 的文件夹，
例如 macOS 的 `/System/Library/Fonts/Supplemental`）：

```sh
FIG_FONT="Times New Roman" FONT_DIR=<folder> python3 scripts/figures.py --output-dir figures_tnr \
  --heldout-dir results/heldout/seed20260928 --sensitivity-dir results/sensitivity/seed20260928
```

## 目录结构

```
data/            get_data.sh 和 manifest.json（来源、校验和、日期窗口）
scripts/         threshold_rule.py（共享代码）和每个步骤一个脚本
tests/           单元测试和已知答案测试
results/         两个主种子的保留输出
results_seeds/   另外 12 个种子的保留输出
docs/            reproduction.md：比对规则、耗时、字体、网络问题；
                 preregistered_expectations.md：补充分析的事先判定标准
reproduce.sh     重跑全部并与 results/ 比对
reproduce_seeds.sh   可选：重跑另外 12 个种子（约 20 分钟）
Dockerfile, requirements-lock.txt   固定版本环境
```

`reproduce.sh` 对每个种子依次运行：`primary_run.py`（校准和 30 个留出区块）→
`fixed_baselines.py` → `heldout_trials.py`（1,000 个区块）→ `heldout_tables.py`
→ `sensitivity.py`；随后运行 `figures.py`、`exact_check.py`、
`independent_checks.py`、`compare_seeds.py` 和 `make_tables.py`；
最后运行 `operating_characteristics.py` 和 `context_free_baseline.py`（约 5 秒）。

## 运行要求

Docker。不用 Docker 时，使用 Python 3.12 和 `requirements-lock.txt` 中的包，
运行 `sh reproduce.sh --native`（见 [docs/reproduction.md](docs/reproduction.md)）。

## 许可

代码：MIT（见 `LICENSE`）；结果文件和文档：CC BY 4.0。
数据：Open E-Commerce 1.0，Harvard Dataverse，doi:10.7910/DVN/YGLYDY，CC0 1.0；
数据文件由 `data/get_data.sh` 下载，不随仓库提供。

## 补充分析（`supplementary/`）

论文表 4（同分规则比较）、表 9（跨请求相关）、图 6（请求内相关）和讨论中运行时间所用的脚本与结果。脚本读取 `results/` 中的保留文件并调用 `scripts/`，不需要下载数据集。运行环境与命令见英文版同名小节；`p1_variants.py`、`e2a_exact.py`、`run_e2ab.py` 重跑后与保存的结果完全一致，计时结果随机器不同而变化。
