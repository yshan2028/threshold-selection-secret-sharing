# 面向可用性约束的秘密共享门限选择

本仓库包含论文中每张表和每张图所用的代码、运行记录和输出。英文说明见 [README.md](README.md)。

## 快速开始

需要 Docker，约 5 分钟（首次构建镜像另需约 100 MB 下载）。

```sh
sh data/get_data.sh   # 下载数据集（313 MB）并核对 SHA-256
sh reproduce.sh       # 重跑主实验，并与 results/ 逐项比对
```

最后一行以 `PASS` 开头即为通过；任何数值变化或缺失文件都会打印 `FAIL` 并列出差异。
不用 Docker 时，用 Python 3.12 和 `requirements-lock.txt`，运行 `sh reproduce.sh --native`
（见 [docs/reproduction.md](docs/reproduction.md)）。

## 不重跑也能检查

Python 3.9+，几秒钟，不需要数据集：

```sh
python3 -m unittest discover -s tests   # 单元测试和已知答案测试
python3 scripts/verify_outputs.py       # 从 results/ 重新计算关键数字，最后输出 PASS
```

## 论文条目 → 代码与输出

| 论文条目 | 脚本 | 输出 |
|---|---|---|
| 表 2 | `scripts/primary_run.py`、`heldout_trials.py` | `results/heldout/seed20260928/context_cells.csv` |
| 表 3 | `scripts/exact_check.py` | `results/exact_check.txt` |
| 表 4 | `supplementary/revision1/exact_analyses.py` | `supplementary/revision1/exact_results.json` |
| 表 5 | `supplementary/p1_variants.py` | `supplementary/p1_results.json` |
| 表 6 | `scripts/fixed_baselines.py`、`heldout_trials.py` | `results/heldout/seed20260928/pooled_nq.csv` |
| 表 7 | `scripts/context_free_baseline.py` | `results/context_free/` |
| 表 8（云端试验） | `scripts/run_cloud_pilot.py` | `runs/cloud-aws-sydney-20261118-{a,b,c}/` |
| 表 9 | `supplementary/revision1/replay.py` | `supplementary/revision1/replay_results.json` |
| 表 10 | `scripts/sensitivity.py` | `results/sensitivity/seed20260928/` |
| 表 11 | `supplementary/revision1/blocks.py` | `supplementary/revision1/blocks_results.json` |
| 图 2 | `scripts/figures.py` | `results/figures/fig1_heldout_completion.*` |
| 图 3 | `scripts/exact_check.py` | `results/exact_check.txt` |
| 图 4 | `scripts/operating_characteristics.py`、`supplementary/revision1/replay_recommended.py` | `results/operating_characteristics/boundary_stress.csv`、`supplementary/revision1/replay_recommended_results.json` |
| 图 5 | `supplementary/e2a_exact.py`、`run_e2ab.py` | `supplementary/e2a_exact_results.json`、`e2ab_results.json` |
| 推荐设置（不拆分精确检验，t ≤ n − 1） | `supplementary/revision1/recommended.py` | `supplementary/revision1/recommended_results.json` |
| 7.1 节，14 个随机种子 | `reproduce_seeds.sh`、`scripts/summarize_seeds.py` | `results/*/seed20261010/`、`results_seeds/summary.csv` |
| 8.2 节，运行时间 | `supplementary/run_timing.py` | `supplementary/timing_results.json`（随机器而变） |

`supplementary/` 中的分析只读取 `results/` 里保留的文件，不需要下载数据集；运行步骤见
[`supplementary/revision1/README.md`](supplementary/revision1/README.md)。
全部参数和种子公式在 `scripts/threshold_rule.py` 开头。

## 云端试验记录

`runs/cloud-aws-sydney-20261118-{a,b,c}` 是表 8 的三次 AWS 运行。公网 IP 已替换为文档专用地址（见 `runs/REDACTION.md`）。从记录重新计算每个决策和结果：

```sh
python3 scripts/check_cloud_pilot.py runs/cloud-aws-sydney-20261118-a
```

核对程序（此处为 `check_cloud_pilot.py`，表 9 的十次 TCP 运行为 `check_local_nodes.py`）还会确认运行时已有的代码和结果文件没有改动。因此云端脚本、`cloud/`、`docs/local_nodes_protocol.md` 以及 `figures.py` 额外生成的两张图（`fig2_fixed_minus_tmin.*`、`figS1_sensitivity.*`，论文未用）都按运行时原样保留。部署步骤见 [cloud/README.md](cloud/README.md)。

## 目录结构

```
scripts/         threshold_rule.py（公共代码）和每一步的脚本
supplementary/   首轮之后增加的分析；revision1/ 为修改稿新增分析
results/         两个主种子的保留输出
results_seeds/   另外 12 个种子的保留输出
runs/            云端试验记录
cloud/           云端试验配置和规程
tests/           单元测试和已知答案测试
data/            get_data.sh 和 manifest.json（来源、校验和、日期窗口）
docs/            reproduction.md（比对规则、耗时、字体、网络）
```

## 许可

代码：MIT（见 `LICENSE`）；结果文件和文档：CC BY 4.0。
数据：Open E-Commerce 1.0，Harvard Dataverse，doi:10.7910/DVN/YGLYDY，CC0 1.0；数据文件由 `data/get_data.sh` 下载，不包含在仓库中。
