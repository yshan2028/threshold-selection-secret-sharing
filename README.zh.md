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
逐格 Newcombe 区间（每个种子 45,000 次留出试验）、表 3、表 10 背后的精确检查，
以及 12 个种子的汇总；另外重算 `results/context_free/` 中的上下文无关对照。

## 云端试验记录（`runs/`）

`runs/cloud-aws-sydney-20261118-{a,b,c}` 是表 8 的三次云端运行，网络地址已脱敏（见 `runs/REDACTION.md`）。

| 文件 | 内容 |
|---|---|
| `calibration.jsonl` | 每个周期、每个场景 128 次校准请求各自收到的有效份额数 |
| `decisions.jsonl` | 每组每种方法的门限或拒绝 |
| `outcomes.jsonl` | 每个请求、每组、每种方法的配对留出结果，完成时间以毫秒计 |
| `node_events.jsonl` | 每个托管方（编号 1 到 5）的响应类别和耗时 |
| `provenance.json`、`run_status.json` | 代码哈希、开始和结束时间（UTC） |

```sh
python3 scripts/check_cloud_pilot.py runs/cloud-aws-sydney-20261118-a   # 重算每个决定和结果
```

## 数据准备与随机种子

`scripts/threshold_rule.py` 包含全部步骤：日期窗口、受访者划分（编号排序，前 70% 用于校准）、
三分位点（线性插值，等于分位点的值归入较低组）和各随机流的种子。

| 随机流 | 种子 |
|---|---|
| 校准日志 | `base + 1,000,000 + 10,000 n + q%` |
| 留出试验 | `base + 2,000,000 + 10,000 n + 100 q% + 10 run + 组序号` |
| Bootstrap | `base + 3,000,000 + 10,000 n + q%` |

基础种子为 20260928（主）、20261010（第二）和 `results_seeds/seeds.txt` 中的 12 个。

## 论文条目 → 输出文件

| 论文条目 | 输出文件 |
|---|---|
| Table 2 (selected thresholds and held-out completions) | `results/heldout/seed20260928/context_cells.csv`；推荐设置见 `supplementary/revision1/recommended_results.json` |
| Table 3 (exact policy check) | `results/exact_check.txt`; recommended setting in `supplementary/revision1/recommended_results.json` |
| Table 4 (calibration rules) | `supplementary/revision1/exact_results.json`; first version in `results/operating_characteristics/` |
| Table 5 (tie-breaking rules) | `supplementary/p1_results.json`; recommended setting in `supplementary/revision1/recommended_results.json` |
| Table 6 (matched completion) | `results/heldout/seed20260928/pooled_nq.csv`; coverage from `results/primary/seed20260928/summary.csv`; recommended setting in `supplementary/revision1/recommended_results.json` |
| Table 7 (context-free baseline) | `results/context_free/` |
| Table 8 (cloud pilot) | `runs/cloud-aws-sydney-20261118-{a,b,c}/` |
| Table 9 (replayed schedules) | `supplementary/revision1/replay_results.json` |
| Table 10 (one-factor sensitivity) | `results/sensitivity/seed20260928/` |
| Table 11 (serial correlation) | `supplementary/revision1/blocks_results.json` |
| Fig. 2, Fig. 5 | `results/figures/fig1_heldout_completion.*`, `fig2_fixed_minus_tmin.*` |
| Fig. 6 (within-request correlation) | `supplementary/e2a_exact_results.json`, `supplementary/e2ab_results.json` |
| Sections 5.2 and 7, exact-model checks | `results/independent_checks.txt` |
| Section 7.1, second seed | `results/*/seed20261010/`, `results/seed_comparison/` |
| Section 7.1, twelve further seeds | `results_seeds/summary.csv` (per seed: `results_seeds/seed<N>/`) |
| Study parameters | constants at the top of `scripts/threshold_rule.py` |
| Simulation tables in one readable file | `results/tables.md` |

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

表 5（同分规则比较）、图 6（请求内相关）以及份额生成和重建耗时的脚本与结果在 `supplementary/`；
表 4（精确检验）、表 11（跨请求相关）、表 9（故障重放）在 `supplementary/revision1/`，
说明见 [supplementary/revision1/README.md](supplementary/revision1/README.md)。不需要下载数据集。
