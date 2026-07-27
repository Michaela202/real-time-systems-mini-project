import csv
from pathlib import Path
import matplotlib.pyplot as plt
import re
import numpy as np


_RC = {
    "font.family": "serif",
    "axes.edgecolor": "0.2",
    "axes.linewidth": 0.8,
    "xtick.direction": "in",
    "ytick.direction": "in",
    "xtick.color": "0.2",
    "ytick.color": "0.2",
}

_PCP_LABEL = {2: "Class A (PCP 2)", 1: "Class B (PCP 1)", 0: "BE (PCP 0)"}


def load_data(csv_path):
    data = []

    with open(csv_path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)

        for row in reader:
            if row["stream_id"] == "SUMMARY":
                continue

            miss_sp = int(row["deadline_miss_sp"])
            miss_cbs = int(row["deadline_miss_cbs"])
            data.append(
                {
                    "id": int(row["stream_id"]),
                    "pcp": int(row["pcp"]),
                    "deadline_ms": float(row["deadline_s"]) * 1000,
                    "analytical_sp": float(row["analytical_sp_s"]) * 1000,
                    "analytical_cbs": float(row["analytical_cbs_s"]) * 1000,
                    "sim_sp": float(row["sim_sp_max_s"]) * 1000,
                    "sim_cbs": float(row["sim_cbs_max_s"]) * 1000,
                    "pess_sp": float(row["pessimism_sp"]),
                    "pess_cbs": float(row["pessimism_cbs"]),
                    "util": float(row["max_link_util"]),
                    "deadline_sp": miss_sp == 0,
                    "deadline_cbs": miss_cbs == 0,
                    "miss_sp": miss_sp,
                    "miss_cbs": miss_cbs,
                }
            )

    return data


def _setup_figure(name):
    figure_dir = Path("report") / "figures"
    figure_dir.mkdir(parents=True, exist_ok=True)
    return figure_dir / name


# 1. Analytical vs Simulation scatter
def plot_scatter_analysis_vs_sim(data):
    path = _setup_figure("scatter_analysis_vs_sim.png")

    with plt.rc_context(_RC):
        fig, ax = plt.subplots(figsize=(6.5, 5))

        sp_x = [d["analytical_sp"] for d in data]
        sp_y = [d["sim_sp"] for d in data]
        cbs_x = [d["analytical_cbs"] for d in data]
        cbs_y = [d["sim_cbs"] for d in data]

        ax.scatter(sp_x, sp_y, marker="D", s=20, label="SP", color="0.2")
        ax.scatter(cbs_x, cbs_y, marker="+", s=40, label="CBS", color="0.5")

        # y = x reference line
        max_val = max(sp_x + sp_y + cbs_x + cbs_y)
        ax.plot([0, max_val], [0, max_val], linestyle="--", linewidth=0.8, color="0.3")

        ax.set_xlabel("Analytical Delay (ms)")
        ax.set_ylabel("Simulated Max Delay (ms)")
        ax.set_title("Analytical vs Simulation")
        ax.legend(frameon=False)
        ax.grid(True, linewidth=0.5, color="0.85")

        fig.tight_layout()
        fig.savefig(path, dpi=300)
        plt.close(fig)


# 2. Pessimism bar chart
def plot_pessimism(data):
    path = _setup_figure("pessimism.png")

    ids = [d["id"] for d in data]
    sp = [d["pess_sp"] for d in data]
    cbs = [d["pess_cbs"] for d in data]
    pcps =[d["pcp"] for d in data]

    with plt.rc_context(_RC):
        fig, ax = plt.subplots(figsize=(7, 4.5))

        width = 0.35
        x = range(len(ids))

        ax.bar([i - width / 2 for i in x], sp, width, label="SP", color="green")
        ax.bar([i + width / 2 for i in x], cbs, width, label="CBS", color="pink")

         # --- LOGIC FOR CLASSES ---
        last_pcp = pcps[0]
        class_starts = [0]
        
        for i in range(1, len(pcps)):
            if pcps[i] != last_pcp:
                ax.axvline(x=i - 0.5, color='black', linestyle='--', linewidth=0.8, alpha=0.3)
                class_starts.append(i)
                last_pcp = pcps[i]

        class_starts.append(len(pcps)) # End of last class

        for i in range(len(class_starts)-1):
            start = class_starts[i]
            end = class_starts[i+1]
            mid = (start + end - 1) / 2
            
            current_pcp = pcps[start]
            if current_pcp >= 2: label = "Class A"
            elif current_pcp >= 1: label = "Class B"
            else: label = "Best Effort"
            ax.text(mid, ax.get_ylim()[1] * 0.95, f"{label}\n(PCP {current_pcp})", 
                    ha='center', fontsize=9, fontweight='bold', color='grey')
        
        if len(ids) <= 30:
            ax.set_xlabel("Stream ID")
            ax.set_xticks(x)
            ax.set_xticklabels(ids, rotation=45, ha="right", fontsize=8)
        else:
            ax.set_xlabel(f"{len(ids)} Streams")
            ax.set_xticks([]) 

        ax.set_ylabel("Pessimism Ratio")
        ax.set_title("Analytical Pessimism")
        ax.legend(frameon=False)
        ax.grid(axis="y", color="0.85", linewidth=0.6)
        ax.set_ylim(0, ax.get_ylim()[1] * 1.15)

        fig.tight_layout()
        fig.savefig(path, dpi=300)
        plt.close(fig)


# 3. SP vs CBS delay comparison
def plot_delay_comparison(data):
    path = _setup_figure("delay_comparison.png")

    ids = [d["id"] for d in data]
    sp = [d["sim_sp"] for d in data]
    cbs = [d["sim_cbs"] for d in data]
    pcps = [d["pcp"] for d in data]

    with plt.rc_context(_RC):
        fig_width = max(7.0, len(ids) * 0.05)
        fig, ax = plt.subplots(figsize=(fig_width, 4.5))

        width = 0.35
        x = range(len(ids))

        ax.bar([i - width / 2 for i in x], sp, width, label="SP", color="green")
        ax.bar([i + width / 2 for i in x], cbs, width, label="CBS", color="pink")

         # --- LOGIC FOR CLASSES ---
        last_pcp = pcps[0]
        class_starts = [0]
        
        for i in range(1, len(pcps)):
            if pcps[i] != last_pcp:
                ax.axvline(x=i - 0.5, color='black', linestyle='--', linewidth=0.8, alpha=0.3)
                class_starts.append(i)
                last_pcp = pcps[i]

        class_starts.append(len(pcps)) # End of last class

        for i in range(len(class_starts)-1):
            start = class_starts[i]
            end = class_starts[i+1]
            mid = (start + end - 1) / 2
            
            # Map PCP to human name
            current_pcp = pcps[start]
            if current_pcp >= 2: label = "Class A"
            elif current_pcp >= 1: label = "Class B"
            else: label = "Best Effort"
            ax.text(mid, ax.get_ylim()[1] * 0.95, f"{label}\n(PCP {current_pcp})", 
                    ha='center', fontsize=9, fontweight='bold', color='grey')
        
        
        ax.set_title("SP vs CBS (Simulation)")
        ax.set_ylabel("Delay (ms)")
        ax.set_ylim(0, ax.get_ylim()[1] * 1.15)
        
        if len(ids) <= 30:
            ax.set_xlabel("Stream ID")
            ax.set_xticks(x)
            ax.set_xticklabels(ids, rotation=45, ha="right", fontsize=8)
        else:
            ax.set_xlabel(f"{len(ids)} Streams")
            ax.set_xticks([]) 

        ax.legend(frameon=False)
        ax.grid(axis="y", color="0.85", linewidth=0.6)

        fig.tight_layout()
        fig.savefig(path, dpi=500)
        plt.close(fig)


# 4. Deadline satisfaction
def plot_deadlines(data):
    path = _setup_figure("deadline_satisfaction.png")

    sp_ok = sum(d["deadline_sp"] for d in data)
    cbs_ok = sum(d["deadline_cbs"] for d in data)

    sp_fail = len(data) - sp_ok
    cbs_fail = len(data) - cbs_ok

    with plt.rc_context(_RC):
        fig, ax = plt.subplots(figsize=(5, 4))

        labels = ["SP", "CBS"]
        ok = [sp_ok, cbs_ok]
        fail = [sp_fail, cbs_fail]

        ax.bar(labels, ok, label="Met", color="0.3")
        ax.bar(labels, fail, bottom=ok, label="Missed", color="0.7")

        ax.set_ylabel("Number of Streams")
        ax.set_title("Deadline Satisfaction")
        ax.legend(frameon=False)

        fig.tight_layout()
        fig.savefig(path, dpi=300)
        plt.close(fig)


# 5. Utilization vs delay
def plot_utilization(data):
    path = _setup_figure("utilization_vs_delay.png")

    util = [d["util"] for d in data]
    sp = [d["sim_sp"] for d in data]
    cbs = [d["sim_cbs"] for d in data]

    with plt.rc_context(_RC):
        fig, ax = plt.subplots(figsize=(6.5, 5))

        ax.scatter(util, sp, marker="D", s=20, label="SP", color="0.2")
        ax.scatter(util, cbs, marker="+", s=40, label="CBS", color="0.5")

        ax.set_xlabel("Max Link Utilization")
        ax.set_ylabel("Delay (ms)")
        ax.set_title("Utilization vs Delay")
        ax.legend(frameon=False)
        ax.grid(True, linewidth=0.5, color="0.85")

        fig.tight_layout()
        fig.savefig(path, dpi=300)
        plt.close(fig)


# 6. Per-class average latency across load levels
def plot_per_class_latency_by_load(datasets: list[tuple[str, list]]):
    """3-subplot bar chart: one subplot per traffic class, bars = SP vs CBS per load level."""
    path = _setup_figure("per_class_latency_by_load.png")

    pcps = [2, 1, 0]
    load_labels = [label for label, _ in datasets]
    n = len(datasets)

    sp_avg = {pcp: [] for pcp in pcps}
    cbs_avg = {pcp: [] for pcp in pcps}
    for _label, data in datasets:
        for pcp in pcps:
            cls = [d for d in data if d["pcp"] == pcp]
            sp_avg[pcp].append(sum(d["sim_sp"] for d in cls) / len(cls) if cls else 0.0)
            cbs_avg[pcp].append(sum(d["sim_cbs"] for d in cls) / len(cls) if cls else 0.0)

    with plt.rc_context(_RC):
        fig, axes = plt.subplots(1, 3, figsize=(12, 4))

        x = range(n)
        width = 0.35

        for ax, pcp in zip(axes, pcps):
            ax.bar([i - width / 2 for i in x], sp_avg[pcp], width, label="SP", color="0.2")
            ax.bar([i + width / 2 for i in x], cbs_avg[pcp], width, label="CBS", color="0.6")
            ax.set_title(_PCP_LABEL[pcp])
            ax.set_xticks(list(x))
            ax.set_xticklabels(load_labels)
            ax.set_ylabel("Avg Max Delay (ms)")
            ax.legend(frameon=False, fontsize=8)
            ax.grid(axis="y", color="0.85", linewidth=0.6)

        fig.suptitle("SP vs CBS: Average Latency per Traffic Class across Load Levels")
        fig.tight_layout()
        fig.savefig(path, dpi=300)
        plt.close(fig)

    print(f"Saved {path}")


# 7. Simulation deadline misses by load level and traffic class
def plot_deadline_misses_by_load(datasets: list[tuple[str, list]]):
    """Grouped bar chart of simulation deadline misses across load levels."""
    path = _setup_figure("deadline_misses_by_load.png")

    pcps = [2, 1, 0]
    n_loads = len(datasets)
    n_pcps = len(pcps)

    sp_counts  = {pcp: [] for pcp in pcps}
    cbs_counts = {pcp: [] for pcp in pcps}
    for _label, data in datasets:
        for pcp in pcps:
            cls = [d for d in data if d["pcp"] == pcp]
            sp_counts[pcp].append(sum(1 for d in cls if d["miss_sp"] > 0))
            cbs_counts[pcp].append(sum(1 for d in cls if d["miss_cbs"] > 0))

    load_labels = [label for label, _ in datasets]
    pcp_colors_sp  = ["#1a1a2e", "#16213e", "#0f3460"]
    pcp_colors_cbs = ["#888888", "#aaaaaa", "#cccccc"]

    group_width = 0.7
    bar_width = group_width / (n_pcps * 2)
    x = range(n_loads)

    with plt.rc_context(_RC):
        fig, ax = plt.subplots(figsize=(7, 4.5))

        for i, pcp in enumerate(pcps):
            offset_sp  = (i * 2)     * bar_width - group_width / 2 + bar_width / 2
            offset_cbs = (i * 2 + 1) * bar_width - group_width / 2 + bar_width / 2
            ax.bar([xi + offset_sp  for xi in x], sp_counts[pcp],  width=bar_width,
                   label=f"SP – {_PCP_LABEL[pcp]}",  color=pcp_colors_sp[i])
            ax.bar([xi + offset_cbs for xi in x], cbs_counts[pcp], width=bar_width,
                   label=f"CBS – {_PCP_LABEL[pcp]}", color=pcp_colors_cbs[i])

        ax.set_xticks(list(x))
        ax.set_xticklabels(load_labels)
        ax.set_ylabel("Streams with deadline miss")
        ax.set_title("Simulation Deadline Misses: SP vs CBS by Load Level")
        ax.yaxis.get_major_locator().set_params(integer=True)
        ax.legend(frameon=False, fontsize=7, ncol=2)
        ax.grid(axis="y", color="0.85", linewidth=0.6)

        fig.tight_layout()
        fig.savefig(path, dpi=300)
        plt.close(fig)

    print(f"Saved {path}")


def plot_wcrt_validation(data):
    path = _setup_figure("wcrt_validation.png")

    data_filtered = [d for d in data if d["pcp"] in [1, 2]]
    
    path = _setup_figure("wcrt_validation.png")
    ids = [str(d["id"]) for d in data_filtered]
    wcrt = [d["analytical_cbs"] for d in data_filtered]
    sim_max = [d["sim_cbs"] for d in data_filtered]

    with plt.rc_context(_RC):
        fig, ax = plt.subplots(figsize=(10, 5))

        x = range(len(ids))
        width = 0.4

        # Plot WCRT (The "Ceiling")
        ax.bar(x, wcrt, width, label="Analytical WCRT (Math)", color="#ffcccc", edgecolor="#cc0000", hatch='//', alpha=0.7)
        # Plot Sim Max (The "Reality")
        ax.bar(x, sim_max, width, label="Simulated Max Delay", color="#006600", alpha=0.9)

        if len(ids) <= 30:
            ax.set_xlabel("Stream ID")
            ax.set_xticks(x)
            ax.set_xticklabels(ids, rotation=45, ha="right", fontsize=8)
        else:
            ax.set_xlabel(f"{len(ids)} Streams")
            ax.set_xticks([]) 
        
        ax.set_ylabel("Delay (ms)")
        ax.legend(frameon=False)
        ax.grid(axis='y', linestyle='--', alpha=0.5)

        plt.tight_layout()
        plt.savefig(path, dpi=300)
        plt.close(fig)


def load_experiment_series(base_dir):
    """
    Loads:
        generated_cases/figure6/nh_*/
        generated_cases/figure7/nm_*/
        generated_cases/figure8/nm_*/

    Assumes each directory contains:
        comparison.csv
    """

    experiments = []

    for case_dir in sorted(base_dir.iterdir()):
        if not case_dir.is_dir():
            continue

        csv_path = case_dir / "comparison.csv"

        if not csv_path.exists():
            print(f"Missing: {csv_path}")
            continue

        data = load_data(csv_path)

        experiments.append((case_dir.name, data))

    return experiments


def extract_numeric_suffix(name):
    m = re.search(r"_(\d+)", name)
    return int(m.group(1)) if m else 0


def get_medium_stream(data):
    """
    In paper:
        PCP 1 == medium priority stream(s)
    """
    mediums = [d for d in data if d["pcp"] == 1]

    if not mediums:
        return None

    # For fig7/8 there may be many M streams.
    # We use the worst-case one.
    return max(mediums, key=lambda x: x["analytical_cbs"])


# ============================================================
# Figure 6 recreation
#
# x-axis: n_H
# y-axis: medium priority WCRT
#
# ============================================================

def plot_paper_figure6(base_dir):

    path = _setup_figure("paper_figure6.png")
    experiments = load_experiment_series(base_dir)

    x, analytical, simulation, sp = [], [], [], []

    for name, data in experiments:
        nh = extract_numeric_suffix(name)
        m = get_medium_stream(data)
        if not m:
            continue

        x.append(nh)
        analytical.append(m["analytical_cbs"])
        simulation.append(m["sim_cbs"])
        sp.append(m["analytical_sp"])

    order = np.argsort(x)
    x = np.array(x)[order]
    analytical = np.array(analytical)[order]

    with plt.rc_context(_RC):
        fig, ax = plt.subplots(figsize=(7, 4.5))

        ax.plot(x, analytical, marker="o", markersize=5,
                linewidth=1.5, color="0.2", label="CBS Analysis")

        ax.set_xlabel(r"Number of High Priority Streams ($n_H$)")
        ax.set_ylabel("Medium Priority Delay (ms)")

        ax.grid(True, linewidth=0.5, color="0.85")
        ax.legend(frameon=False)

        fig.tight_layout()
        fig.savefig(path, dpi=300)
        plt.close(fig)

# ============================================================
# Figure 7 recreation
#
# x-axis: n_M
#
# ============================================================

def plot_paper_figure7(base_dir):

    path = _setup_figure("paper_figure7.png")
    experiments = load_experiment_series(base_dir)

    x, analytical, simulation, sp = [], [], [], []

    for name, data in experiments:
        nm = extract_numeric_suffix(name)
        m = get_medium_stream(data)
        if not m:
            continue

        x.append(nm)
        analytical.append(m["analytical_cbs"])
        simulation.append(m["sim_cbs"])
        sp.append(m["analytical_sp"])

    order = np.argsort(x)
    x = np.array(x)[order]
    analytical = np.array(analytical)[order]

    with plt.rc_context(_RC):
        fig, ax = plt.subplots(figsize=(7, 4.5))

        ax.plot(x, analytical, marker="o", markersize=5,
                linewidth=1.5, color="0.2", label="CBS Analysis")

        ax.set_xlabel(r"Number of Medium Priority Streams ($n_M$)")
        ax.set_ylabel("Medium Priority Delay (ms)")

        ax.grid(True, linewidth=0.5, color="0.85")
        ax.legend(frameon=False)

        fig.tight_layout()
        fig.savefig(path, dpi=300)
        plt.close(fig)

def plot_paper_figure8(base_dir):

    path = _setup_figure("paper_figure8.png")
    experiments = load_experiment_series(base_dir)

    x, analytical, simulation, sp = [], [], [], []

    for name, data in experiments:
        nm = extract_numeric_suffix(name)
        m = get_medium_stream(data)
        if not m:
            continue

        x.append(nm)
        analytical.append(m["analytical_cbs"])
        simulation.append(m["sim_cbs"])
        sp.append(m["analytical_sp"])

    order = np.argsort(x)
    x = np.array(x)[order]
    analytical = np.array(analytical)[order]

    with plt.rc_context(_RC):
        fig, ax = plt.subplots(figsize=(7, 4.5))

        ax.plot(x, analytical, marker="o", markersize=5,
                linewidth=1.5, color="0.2", label="CBS Analysis")

        ax.set_xlabel(r"Number of Medium Priority Streams ($n_M$)")
        ax.set_ylabel("Medium Priority Delay (ms)")

        ax.grid(True, linewidth=0.5, color="0.85")
        ax.legend(frameon=False)

        fig.tight_layout()
        fig.savefig(path, dpi=300)
        plt.close(fig)

        
def main():
    # Single test-case plots (vendor baseline)
    csv_path = Path("results/test_case_1/comparison.csv")
    data = load_data(csv_path)

    plot_scatter_analysis_vs_sim(data)
    plot_wcrt_validation(data)
    plot_pessimism(data)
    plot_delay_comparison(data)
    plot_deadlines(data)
    plot_utilization(data)

    generated_root = Path(
        "results/paper_reproduction"
    )

    fig6_dir = generated_root / "figure6"
    fig7_dir = generated_root / "figure7"
    fig8_dir = generated_root / "figure8"

    if fig6_dir.exists():
        plot_paper_figure6(fig6_dir)

    if fig7_dir.exists():
        plot_paper_figure7(fig7_dir)

    if fig8_dir.exists():
        plot_paper_figure8(fig8_dir)
   

    # Multi-load plots — require results/load_comparison/{low,medium,high}_load.csv
    # Generate with: python3 scripts/run_comparisons.py --case-dir <dir> then copy CSV.
    load_csvs = [
        ("Low load",    Path("results/load_comparison/low_load.csv")),
        ("Medium load", Path("results/load_comparison/medium_load.csv")),
        ("High load",   Path("results/load_comparison/high_load.csv")),
    ]
    available = [(label, p) for label, p in load_csvs if p.exists()]
    if available:
        datasets = [(label, load_data(p)) for label, p in available]
        plot_per_class_latency_by_load(datasets)
        plot_deadline_misses_by_load(datasets)
    else:
        print("No load_comparison CSVs found — skipping multi-load plots.")
        print("Copy results to results/load_comparison/low_load.csv etc.")


if __name__ == "__main__":
    main()