# Per-transaction threshold selection with explicit rejection for secret sharing: a matched simulation study against fixed thresholds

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
