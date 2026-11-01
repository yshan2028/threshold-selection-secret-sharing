#!/usr/bin/env python3
"""Draw Figures 1, 2 and S1 for the primary seed.

Figure 1: held-out completion with 95% Wilson intervals per context cell.
Figure 2: each fixed threshold minus the group minimum t_min, against n.
Figure S1: decisions changed and requirement checks per sensitivity setting.

The font defaults to STIXGeneral, which ships with Matplotlib, so reruns in
the Docker image give identical pixels. Set FIG_FONT (and FONT_DIR for .ttf
files) to draw with another font, e.g. Times New Roman.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402

import threshold_rule as tr  # noqa: E402

# No creation date in the PDF files, so they do not change between runs.
SAVE_PDF = {"metadata": {"CreationDate": None}}
TIFF = {"dpi": 600, "pil_kwargs": {"compression": "tiff_lzw"}}
EDGE = "#374151"
METHODS = [
    ("rule", "Rule (selected $t$)", "#1D4ED8", "o"),
    ("t5", "Fixed $t$ = 5", "#B45309", "s"),
    ("t_ceil06n", r"Fixed $t$ = $\lceil 0.6n \rceil$", "#047857", "^"),
    ("t_ceil08n", r"Fixed $t$ = $\lceil 0.8n \rceil$", "#7C3AED", "D"),
]
TMIN_LABEL = {
    "low": "2",
    "middle": r"$\lceil 0.6n \rceil$",
    "high": r"$\lceil 0.8n \rceil$",
}
NS = tr.COMMITTEE_SIZES
QS = (60, 80, 95)


def setup_fonts() -> None:
    for path in Path(os.environ.get("FONT_DIR", ".")).glob("Times New Roman*.ttf"):
        font_manager.fontManager.addfont(str(path))
    family = os.environ.get("FIG_FONT", "STIXGeneral")
    if not any(f.name == family for f in font_manager.fontManager.ttflist):
        raise SystemExit(f"font {family!r} is not available; set FONT_DIR or FIG_FONT")
    plt.rcParams.update(
        {
            "font.family": family,
            "font.size": 9,
            "axes.titlesize": 9,
            "axes.labelsize": 9,
            "xtick.labelsize": 8,
            "ytick.labelsize": 8,
            "legend.fontsize": 8,
            "pdf.fonttype": 42,
            "axes.linewidth": 0.7,
            "xtick.major.width": 0.7,
            "ytick.major.width": 0.7,
            "lines.markeredgewidth": 0.7,
            "mathtext.fontset": "custom",
            "mathtext.rm": family,
            "mathtext.it": family + ":italic",
            "mathtext.bf": family + ":bold",
            "mathtext.fallback": "stix",
        }
    )


def save(fig, out: Path, stem: str, tiff: bool = True) -> None:
    fig.savefig(out / f"{stem}.pdf", **SAVE_PDF)
    fig.savefig(out / f"{stem}.png")
    if tiff:
        fig.savefig(out / f"{stem}.tiff", **TIFF)
    plt.close(fig)


def figure_1(cells, out):
    fig, axes = plt.subplots(3, 1, figsize=(6.25, 4.9), dpi=300, sharex=True)
    xs = {(n, q): i for i, (n, q) in enumerate((n, q) for n in NS for q in QS)}
    offsets = (-0.27, -0.09, 0.09, 0.27)
    for ax, group in zip(axes, tr.CONTEXT_ORDER):
        rows = [r for r in cells if r["context"] == group]
        p_min = float(rows[0]["p_min"])
        ax.axhline(p_min, color=EDGE, lw=0.8, ls="--", zorder=1)
        ax.text(
            14.6,
            p_min - 0.006,
            f"$p_{{\\min}}$ = {p_min:.2f}",
            ha="right",
            va="top",
            fontsize=8,
        )
        for (key, _, color, marker), offset in zip(METHODS, offsets):
            for r in rows:
                x = xs[(int(r["n"]), int(r["q_pct"]))] + offset
                if key == "rule":
                    if r["decision"] != "select":
                        ax.text(
                            x,
                            0.745,
                            "reject",
                            rotation=90,
                            fontsize=7,
                            ha="center",
                            va="bottom",
                            color=color,
                        )
                        continue
                    rate = float(r["rule_rate"])
                    lo = float(r["rule_wilson_low"])
                    hi = float(r["rule_wilson_high"])
                    filled = True
                else:
                    rate = float(r[f"{key}_rate"])
                    lo = float(r[f"{key}_wilson_low"])
                    hi = float(r[f"{key}_wilson_high"])
                    filled = r[f"{key}_meets_t_min"] == "True"
                ax.errorbar(
                    x,
                    rate,
                    yerr=[[rate - lo], [hi - rate]],
                    fmt=marker,
                    ms=3.2,
                    color=color,
                    mfc=color if filled else "white",
                    mec=color,
                    elinewidth=0.7,
                    capsize=1.2,
                    lw=0,
                    zorder=3,
                )
        ax.set_ylim(0.66, 1.012)
        ax.set_title(
            f"{group.capitalize()} group ($t_{{\\min}}$ = "
            + TMIN_LABEL[group]
            + f", $p_{{\\min}}$ = {p_min:.2f})",
            loc="left",
            pad=3,
        )
        for b in range(1, 5):
            ax.axvline(b * 3 - 0.5, color="#D1D5DB", lw=0.6, zorder=0)
        ax.grid(axis="y", color="#E5E7EB", lw=0.5, zorder=0)
        ax.tick_params(length=2)
    axes[-1].set_xticks(range(15))
    axes[-1].set_xticklabels([f"{q}" for n in NS for q in QS])
    for i, n in enumerate(NS):
        axes[-1].text(
            i * 3 + 1,
            -0.2,
            f"$n$ = {n}",
            ha="center",
            va="top",
            fontsize=8,
            transform=axes[-1].get_xaxis_transform(),
        )
    axes[-1].set_xlabel(
        "Response probability $q$ (%) within committee size $n$", labelpad=24
    )
    handles = [
        plt.Line2D([], [], color=c, marker=m, lw=0, ms=4) for _, _, c, m in METHODS
    ]
    handles.append(plt.Line2D([], [], color=EDGE, marker="s", mfc="white", lw=0, ms=4))
    labels = [label for _, label, _, _ in METHODS]
    labels.append("Open marker: fixed $t$ below $t_{\\min}$")
    fig.legend(
        handles,
        labels,
        loc="upper center",
        ncol=5,
        frameon=False,
        bbox_to_anchor=(0.5, 1.0),
        handletextpad=0.2,
        columnspacing=0.8,
    )
    fig.supylabel("Completion by deadline", x=0.01, fontsize=9)
    fig.subplots_adjust(left=0.075, right=0.995, top=0.905, bottom=0.135, hspace=0.42)
    save(fig, out, "fig1_heldout_completion")


def figure_2(out):
    rows = []
    fig, axes = plt.subplots(1, 2, figsize=(6.25, 2.3), dpi=300, sharey=True)
    for ax, group in zip(axes, ("middle", "high")):
        ax.axhspan(-8, 0, color="#FEE2E2", zorder=0)
        ax.axhline(0, color=EDGE, lw=0.8)
        for key, label, color, marker in METHODS[1:]:
            ys = []
            for n in NS:
                fixed = tr.fixed_threshold(key, n)
                t_min = tr.threshold_minimum(group, n)
                ys.append(fixed - t_min)
                rows.append(
                    {
                        "group": group,
                        "fixed": key,
                        "n": n,
                        "fixed_t": fixed,
                        "t_min": t_min,
                        "difference": fixed - t_min,
                    }
                )
            ax.plot(NS, ys, marker=marker, color=color, ms=4, lw=1.0, label=label)
        ax.set_title(
            f"{group.capitalize()} group ($t_{{\\min}}$ = " + TMIN_LABEL[group] + ")",
            loc="left",
            pad=3,
        )
        ax.set_xticks(NS)
        ax.set_xlabel("Committee size $n$")
        ax.grid(color="#E5E7EB", lw=0.5)
        ax.text(
            15.2,
            -0.35,
            "below the group minimum",
            ha="right",
            va="top",
            fontsize=7.5,
            color="#991B1B",
        )
        ax.set_ylim(-7.5, 3.5)
        ax.tick_params(length=2)
    axes[0].set_ylabel("Fixed $t$ − $t_{\\min}$")
    axes[0].legend(loc="lower left", frameon=False, handletextpad=0.3)
    fig.subplots_adjust(left=0.085, right=0.995, top=0.9, bottom=0.19, wspace=0.06)
    save(fig, out, "fig2_fixed_minus_tmin")
    return rows


def figure_s1(summary, out):
    order = [
        ("primary", "primary", "Primary settings"),
        ("p_min_all", "-0.05", "$p_{\\min}$ −0.05 (all groups)"),
        ("p_min_all", "+0.03", "$p_{\\min}$ +0.03 (all groups)"),
        ("q", "0.50", "q = 0.50"),
        ("q", "0.70", "q = 0.70"),
        ("q", "0.90", "q = 0.90"),
        ("slots", "2", "Deadline 2 slots"),
        ("slots", "4", "Deadline 4 slots"),
        ("m", "250", "m = 250"),
        ("m", "500", "m = 500"),
        ("m", "2000", "m = 2,000"),
        ("alpha", "0.01", "$\\alpha_F$ = 0.01"),
        ("alpha", "0.10", "$\\alpha_F$ = 0.10"),
    ]
    by_setting = {(r["factor"], r["level"]): r for r in summary}
    fig, axes = plt.subplots(
        1,
        2,
        figsize=(5.9, 3.5),
        dpi=300,
        sharey=True,
        gridspec_kw={"width_ratios": [1, 1.25]},
    )
    y = list(range(len(order)))[::-1]
    for yi, (factor, level, _) in zip(y, order):
        r = by_setting[(factor, level)]
        if r["decisions_changed"] == "":
            axes[0].text(
                0.3,
                yi,
                "new q level (15 cells)",
                va="center",
                fontsize=7.5,
                color="#6B7280",
            )
        else:
            v = int(r["decisions_changed"])
            axes[0].barh(yi, v, color="#1D4ED8", height=0.6)
            axes[0].text(v + 0.4, yi, str(v), va="center", fontsize=8)
        sel, met = int(r["selected"]), int(r["selected_meet_p_min_exact"])
        rej, cells = int(r["rejections"]), int(r["cells"])
        axes[1].barh(yi, met / cells, color="#047857", height=0.6)
        axes[1].barh(
            yi, (sel - met) / cells, left=met / cells, color="#DC2626", height=0.6
        )
        axes[1].barh(yi, rej / cells, left=sel / cells, color="#D1D5DB", height=0.6)
        axes[1].text(
            1.02, yi, f"{met}/{sel} met; {rej} rej.", va="center", fontsize=7.5
        )
    axes[0].set_yticks(y)
    axes[0].set_yticklabels([o[2] for o in order])
    axes[0].set_xlabel("Decisions changed vs primary (of 45)")
    axes[0].set_xlim(0, 30)
    axes[0].set_xticks([0, 10, 20])
    axes[1].set_xlim(0, 1.0)
    axes[1].set_xlabel("Share of cells")
    axes[1].legend(
        handles=[
            plt.Rectangle((0, 0), 1, 1, color=c)
            for c in ("#047857", "#DC2626", "#D1D5DB")
        ],
        labels=[
            "selected, meets $t_{\\min}$ and exact $p_{\\min}$",
            "selected, misses",
            "rejected",
        ],
        loc="upper center",
        bbox_to_anchor=(0.5, -0.17),
        ncol=2,
        frameon=False,
        handlelength=1,
        columnspacing=0.8,
    )
    for ax in axes:
        ax.tick_params(length=2)
        ax.grid(axis="x", color="#E5E7EB", lw=0.5)
        ax.set_axisbelow(True)
    fig.subplots_adjust(left=0.22, right=0.86, top=0.97, bottom=0.25, wspace=0.08)
    save(fig, out, "figS1_sensitivity", tiff=False)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--heldout-dir",
        type=Path,
        required=True,
        help="folder with context_cells.csv (primary seed)",
    )
    parser.add_argument(
        "--sensitivity-dir",
        type=Path,
        required=True,
        help="folder with sensitivity_summary.csv (primary seed)",
    )
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    setup_fonts()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    cells = tr.read_csv(args.heldout_dir / "context_cells.csv")
    summary = tr.read_csv(args.sensitivity_dir / "sensitivity_summary.csv")
    figure_1(cells, args.output_dir)
    rows = figure_2(args.output_dir)
    figure_s1(summary, args.output_dir)
    tr.write_csv(args.output_dir / "fig2_data.csv", rows)
    print("figures written; font:", plt.rcParams["font.family"][0])


if __name__ == "__main__":
    main()
