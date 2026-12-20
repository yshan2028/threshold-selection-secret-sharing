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
| 表 3、图 3 | `scripts/exact_check.py` | `results/exact_check.txt` |
| 表 4 | `supplementary/revision1/exact_analyses.py` | `supplementary/revision1/exact_results.json` |
| 表 5（平局规则） | `supplementary/p1_variants.py` | `supplementary/p1_results.json` |
| 表 6 | `scripts/fixed_baselines.py`、`heldout_trials.py` | `results/heldout/seed20260928/pooled_nq.csv` |
| 表 7 | `scripts/context_free_baseline.py` | `results/context_free/` |
| 表 8（云端试验） | `scripts/run_cloud_pilot.py` | `runs/cloud-aws-sydney-20261118-{a,b,c}/` |
| 表 9 | `supplementary/revision1/replay.py` | `supplementary/revision1/replay_results.json` |
| 表 10 | `scripts/sensitivity.py` | `results/sensitivity/seed20260928/` |
| 表 11 | `supplementary/revision1/blocks.py` | `supplementary/revision1/blocks_results.json` |
| 算法 1 | `scripts/recommended_rule.py`（`select_threshold`），测试见 `tests/test_recommended_rule.py` | 与 `supplementary/revision1/recommended_results.json` 中的决策相同 |
| 表 2、3、5、6、8 中的推荐设置 | `supplementary/revision1/recommended.py` | `supplementary/revision1/recommended_results.json` |
| 图 2 | `scripts/figures.py` | `results/figures/fig1_heldout_completion.*` |
| 图 4 | `scripts/operating_characteristics.py`、`supplementary/revision1/replay_recommended.py` | `results/operating_characteristics/boundary_stress.csv`、`supplementary/revision1/replay_recommended_results.json` |
| 图 5（请求内相关：精确模型、蒙特卡洛核对） | `supplementary/e2a_exact.py`、`run_e2ab.py` | `supplementary/e2a_exact_results.json`、`e2ab_results.json` |
| 7.1 节，14 个随机种子 | `reproduce_seeds.sh`、`scripts/summarize_seeds.py` | `results/*/seed20261010/`、`results_seeds/summary.csv` |
| 8.2 节，运行时间 | `supplementary/run_timing.py` | `supplementary/timing_results.json`（随机器而变） |

名称对应：论文的基础设置（拆分的 Wilson 下界，t ≤ n）在 `supplementary/revision1/` 中叫 `reference`，在 `scripts/threshold_rule.py` 中叫 `decision_for_context`；推荐设置（不拆分的精确检验，t ≤ n − 1）叫 `recommended`；不加上限的同一检验叫 `unsplit only` 或 `max F, unsplit exact`。`supplementary/` 中的分析只读取 `results/` 里保存的文件，不需要下载数据集；运行步骤见 [`supplementary/revision1/README.md`](supplementary/revision1/README.md)。全部参数和种子公式在 `scripts/threshold_rule.py` 开头。

## 主要结论及核对方法

| 结论（节） | 核对 |
|---|---|
| 45 个单元中 42 个得到门限，且每个都满足两项要求（5.1、5.2） | `reproduce.sh`，或用 `verify_outputs.py` 从保存文件重算 |
| 精确检验把期望拒绝数从 2.86 降到 2.37（5.3） | `exact_analyses.py`、`recommended.py` |
| q = 80% 时错过截止时间的比例不超过 1.03%（5.5） | `recommended.py` |
| 按组选择使覆盖率提高 13.56 个百分点（5.6） | 通过 `reproduce.sh` 运行 `context_free_baseline.py` |
| 三次 AWS 运行的每个决策和结果都相同（6.1） | 对每次运行执行 `check_cloud_pilot.py` |
| 除遗漏率升高十倍的情形外，每个重放场景都完成至少 91.9% 的已接受请求（6.2） | `replay.py` |
| 另外 12 个种子的 502 次选择没有一次违反要求（7.1） | `reproduce_seeds.sh` |
| 请求内相关和跨请求相关（7.3、7.5） | `e2a_exact.py`、`run_e2ab.py`、`blocks.py` |

**怎样算一致。** `reproduce.sh` 要求 CSV 或 JSON 数值的相对差不超过 1e-12，PNG 每个像素相差不超过一个灰度级，文本文件必须完全相同（见 [docs/reproduction.md](docs/reproduction.md)）。所有随机抽样都用固定种子。2026 年 12 月 20 日在 x86_64 Linux 上用 Docker 镜像的软件版本（`requirements-lock.txt`）重跑了 `supplementary/revision1/` 中的全部脚本：所有打印结果和整数完全相同，保存的小数最多在末位相差 5e-14（相对差），论文中的数字不受影响。云端运行因网络时延不同无法完全重复，核对程序会从保存的记录重新计算每个决策和结果。

## 运行时间和硬件

不需要 GPU。快速检查只需几秒，`check_cloud_pilot.py` 每次运行不到 1 秒。在 12 核 arm64、16 GB 的机器上，`reproduce.sh` 约 3 分钟（首次构建镜像另需约 1.5 分钟），`reproduce_seeds.sh` 约 17 分钟。在 4 核 x86_64、16 GB 的机器上，`replay.py` 约 3.5 分钟，`blocks.py` 约 75 秒，`run_e2ab.py` 约 35 秒，`supplementary/` 中其他脚本都不到 10 秒。

## 云端试验记录

`runs/cloud-aws-sydney-20261118-{a,b,c}` 是表 8 的三次 AWS 运行。公网 IP 已替换为文档专用地址（见 `runs/REDACTION.md`）。从记录重新计算每个决策和结果：

```sh
python3 scripts/check_cloud_pilot.py runs/cloud-aws-sydney-20261118-a
```

核对程序（`check_cloud_pilot.py`，以及表 9 十次 TCP 运行用的 `check_local_nodes.py`）还会确认运行时所用的代码和结果文件没有改动。因此云端脚本、`cloud/`、`docs/local_nodes_protocol.md` 和论文未用的两张图（`fig2_fixed_minus_tmin.*`、`figS1_sensitivity.*`）都原样保留。部署步骤见 [cloud/README.md](cloud/README.md)。

## 目录结构

```
scripts/         threshold_rule.py（公共代码、基础设置）、recommended_rule.py（算法 1）和每一步的脚本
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
