"""
Generate report-ready summary statistics and figures.


This script:
1. Ensures batch results exist (runs generate_batch_results.py if needed)
2. Reads report/output/batch_taskset_results.csv
3. Generates summary CSVs (preemption_summary_by_task_count.csv and preemption_summary_by_utilization.csv)
4. Generates figures (edf_vs_dm_preemptions_vs_task_count.png and edf_vs_dm_preemptions_vs_utilization.png)

It does not run simulations directly.
"""

from __future__ import annotations

import csv
import subprocess
import sys
from collections import defaultdict
from pathlib import Path
from typing import Dict, List


def ensure_batch_results_exist() -> None:
    output_dir = Path("report") / "output"
    batch_csv = output_dir / "batch_taskset_results.csv"

    if not batch_csv.exists():
        print("[info] batch results missing — running generate_batch_results.py on all available tasksets")
        subprocess.run(
            [sys.executable, "generate_batch_results.py"],
            check=True,
        )
    else:
        print("[info] batch results found — skipping batch execution")


def read_csv(path: Path) -> List[Dict[str, str]]:
    with path.open("r", newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: List[Dict[str, object]], fieldnames: List[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def generate_summaries(
    batch_rows: List[Dict[str, str]],
):
    by_util: Dict[float, List[Dict[str, str]]] = defaultdict(list)

    for row in batch_rows:
        util_raw = row.get("util_target") if row.get("util_target") is not None else row.get("util_actual")
        try:
            util = float(util_raw)
        except Exception:
            # skip rows without a usable utilization
            continue
        by_util[util].append(row)

    util_summary: List[Dict[str, object]] = []

    for util_target, rows in sorted(by_util.items()):
        total = len(rows)
        util_summary.append(
            {
                "util_target": util_target,
                "tasksets": total,
                "avg_dm_preemptions_sim": sum(float(r["dm_preemptions_sim"]) for r in rows) / total,
                "avg_edf_preemptions_sim": sum(float(r["edf_preemptions_sim"]) for r in rows) / total,
                "avg_dm_deadline_misses": sum(float(r["dm_deadline_misses_sim"]) for r in rows) / total,
                "avg_edf_deadline_misses": sum(float(r["edf_deadline_misses_sim"]) for r in rows) / total,
                "total_dm_deadline_misses": sum(int(r["dm_deadline_misses_sim"]) for r in rows),
                "total_edf_deadline_misses": sum(int(r["edf_deadline_misses_sim"]) for r in rows),
                "dm_sched_ratio": sum(int(r["dm_sched_sim"]) for r in rows) / total,
                "edf_sched_ratio": sum(int(r["edf_sched_sim"]) for r in rows) / total,
            }
        )

    by_tasks: Dict[int, List[Dict[str, str]]] = defaultdict(list)

    for row in batch_rows:
        nt = row.get("num_tasks")
        try:
            n_tasks = int(nt)
        except Exception:
            # skip rows without a valid num_tasks
            continue
        by_tasks[n_tasks].append(row)

    task_summary: List[Dict[str, object]] = []

    for num_tasks, rows in sorted(by_tasks.items()):
        total = len(rows)
        avg_dm_pre = sum(float(r["dm_preemptions_sim"]) for r in rows) / total
        avg_edf_pre = sum(float(r["edf_preemptions_sim"]) for r in rows) / total

        if num_tasks > 0:
            avg_dm_pre_per_task = avg_dm_pre / num_tasks
            avg_edf_pre_per_task = avg_edf_pre / num_tasks
        else:
            avg_dm_pre_per_task = 0.0
            avg_edf_pre_per_task = 0.0

        task_summary.append(
            {
                "num_tasks": num_tasks,
                "tasksets": total,
                "avg_dm_preemptions_sim": avg_dm_pre,
                "avg_edf_preemptions_sim": avg_edf_pre,
                "avg_dm_preemptions_per_task": avg_dm_pre_per_task,
                "avg_edf_preemptions_per_task": avg_edf_pre_per_task,
                "avg_dm_deadline_misses": sum(float(r["dm_deadline_misses_sim"]) for r in rows) / total,
                "avg_edf_deadline_misses": sum(float(r["edf_deadline_misses_sim"]) for r in rows) / total,
                "total_dm_deadline_misses": sum(int(r["dm_deadline_misses_sim"]) for r in rows),
                "total_edf_deadline_misses": sum(int(r["edf_deadline_misses_sim"]) for r in rows),
                "dm_sched_ratio": sum(int(r["dm_sched_sim"]) for r in rows) / total,
                "edf_sched_ratio": sum(int(r["edf_sched_sim"]) for r in rows) / total,
            }
        )

    return task_summary, util_summary


_RC = {
    "font.family": "serif",
    "axes.edgecolor": "0.2",
    "axes.linewidth": 0.8,
    "xtick.direction": "in",
    "ytick.direction": "in",
    "xtick.color": "0.2",
    "ytick.color": "0.2",
}


def _plot_two_series(
    axis,
    x: list,
    y_edf: list,
    y_dm: list,
    xlabel: str,
    ylabel: str,
    title: str,
) -> None:
    axis.plot(x, y_edf, color="0.15", marker="D", markersize=3.5, linewidth=0.9, label="EDF")
    axis.plot(x, y_dm, color="0.4", linestyle="--", marker="+", markersize=5.5, linewidth=0.9, label="DM")
    axis.set_xlabel(xlabel)
    axis.set_ylabel(ylabel)
    axis.set_title(title)
    axis.legend(loc="best", frameon=False)
    axis.grid(axis="y", color="0.85", linewidth=0.6)


def create_figures(
    output_dir: Path,
    summary_by_task_count: List[Dict[str, object]],
    summary_by_utilization: List[Dict[str, object]],
    batch_rows: List[Dict[str, str]],
) -> None:
    try:
        import matplotlib.pyplot as plt
    except ImportError as exc:
        raise RuntimeError(
            "matplotlib is required for figure generation. Install with: pip install matplotlib"
        ) from exc

    figure_dir = output_dir.parent / "figures"
    figure_dir.mkdir(parents=True, exist_ok=True)

    if summary_by_task_count:
        task_counts = [int(r["num_tasks"]) for r in summary_by_task_count]
        avg_dm_preemptions_per_task = [
            float(r.get("avg_dm_preemptions_per_task", 0.0)) for r in summary_by_task_count
        ]
        avg_edf_preemptions_per_task = [
            float(r.get("avg_edf_preemptions_per_task", 0.0)) for r in summary_by_task_count
        ]
        avg_dm_preemptions = [float(r["avg_dm_preemptions_sim"]) for r in summary_by_task_count]
        avg_edf_preemptions = [float(r["avg_edf_preemptions_sim"]) for r in summary_by_task_count]

        with plt.rc_context(_RC):
            fig, axis = plt.subplots(figsize=(7.2, 4.8))
            _plot_two_series(
                axis, task_counts,
                avg_edf_preemptions,
                avg_dm_preemptions,
                "Number of tasks", "Average preemptions", "EDF vs DM — Preemptions vs Task Count",
            )
            fig.tight_layout()
            fig.savefig(figure_dir / "edf_vs_dm_preemptions_vs_task_count.png", dpi=300, bbox_inches="tight")
            plt.close(fig)

        gap_dm_minus_edf = [dm - edf for dm, edf in zip(avg_dm_preemptions, avg_edf_preemptions)]
        with plt.rc_context(
            {
                "font.family": "serif",
                "axes.edgecolor": "0.2",
                "axes.linewidth": 0.8,
                "xtick.direction": "in",
                "ytick.direction": "in",
                "xtick.color": "0.2",
                "ytick.color": "0.2",
            }
        ):
            fig, axis = plt.subplots(figsize=(7.2, 4.8))
            axis.axhline(0.0, color="0.5", linewidth=0.7, linestyle=":")
            axis.plot(
                task_counts,
                gap_dm_minus_edf,
                color="0.2",
                marker="o",
                markersize=4.0,
                linewidth=0.9,
                label="DM - EDF",
            )
            axis.set_xlabel("Number of tasks")
            axis.set_ylabel("Preemption gap")
            axis.set_title("DM minus EDF Preemptions")
            axis.legend(loc="best", frameon=False)
            axis.grid(axis="y", color="0.85", linewidth=0.6)
            fig.tight_layout()
            fig.savefig(figure_dir / "dm_minus_edf_preemption_gap_vs_task_count.png", dpi=300, bbox_inches="tight")
            plt.close(fig)

        with plt.rc_context(
            {
                "font.family": "serif",
                "axes.edgecolor": "0.2",
                "axes.linewidth": 0.8,
                "xtick.direction": "in",
                "ytick.direction": "in",
                "xtick.color": "0.2",
                "ytick.color": "0.2",
            }
        ):
            fig, axis = plt.subplots(figsize=(7.2, 4.8))
            axis.plot(
                task_counts,
                avg_edf_preemptions_per_task,
                color="0.15",
                marker="D",
                markersize=3.5,
                linewidth=0.9,
                label="EDF",
            )
            axis.plot(
                task_counts,
                avg_dm_preemptions_per_task,
                color="0.4",
                linestyle="--",
                marker="+",
                markersize=5.5,
                linewidth=0.9,
                label="DM",
            )
            axis.set_xlabel("Number of tasks")
            axis.set_ylabel("Average preemptions per task")
            axis.set_title("EDF vs DM Preemptions per Task")
            axis.legend(loc="best", frameon=False)
            axis.grid(axis="y", color="0.85", linewidth=0.6)

        with plt.rc_context(_RC):
            fig, axis = plt.subplots(figsize=(7.2, 4.8))
            _plot_two_series(
                axis, task_counts,
                [int(r["total_edf_deadline_misses"]) for r in summary_by_task_count],
                [int(r["total_dm_deadline_misses"]) for r in summary_by_task_count],
                "Number of tasks", "Total deadline misses (all task sets)", "EDF vs DM — Deadline Misses vs Task Count",
            )
            fig.tight_layout()
            fig.savefig(figure_dir / "edf_vs_dm_deadline_misses_vs_task_count.png", dpi=300, bbox_inches="tight")
            plt.close(fig)

    if summary_by_utilization:
        util_targets = [float(r["util_target"]) for r in summary_by_utilization]

        with plt.rc_context(_RC):
            fig, axis = plt.subplots(figsize=(7.2, 4.8))
            _plot_two_series(
                axis, util_targets,
                [float(r["avg_edf_preemptions_sim"]) for r in summary_by_utilization],
                [float(r["avg_dm_preemptions_sim"]) for r in summary_by_utilization],
                "Target utilization", "Average preemptions", "EDF vs DM — Preemptions vs Utilization",
            )
            fig.tight_layout()
            fig.savefig(figure_dir / "edf_vs_dm_preemptions_vs_utilization.png", dpi=300, bbox_inches="tight")
            plt.close(fig)

        with plt.rc_context(_RC):
            fig, axis = plt.subplots(figsize=(7.2, 4.8))
            _plot_two_series(
                axis, util_targets,
                [int(r["total_edf_deadline_misses"]) for r in summary_by_utilization],
                [int(r["total_dm_deadline_misses"]) for r in summary_by_utilization],
                "Target utilization", "Total deadline misses (all task sets)", "EDF vs DM — Deadline Misses vs Utilization",
            )
            fig.tight_layout()
            fig.savefig(figure_dir / "edf_vs_dm_deadline_misses_vs_utilization.png", dpi=300, bbox_inches="tight")
            plt.close(fig)

        with plt.rc_context(_RC):
            fig, axis = plt.subplots(figsize=(7.2, 4.8))
            _plot_two_series(
                axis, util_targets,
                [float(r["edf_sched_ratio"]) for r in summary_by_utilization],
                [float(r["dm_sched_ratio"]) for r in summary_by_utilization],
                "Target utilization", "Fraction of schedulable task sets", "EDF vs DM — Schedulability Ratio vs Utilization",
            )
            axis.set_ylim(-0.05, 1.05)
            fig.tight_layout()
            fig.savefig(figure_dir / "edf_vs_dm_schedulability_ratio_vs_utilization.png", dpi=300, bbox_inches="tight")
            plt.close(fig)

    # Taskset-worst WCRT percentiles using per-job responses CSV (if present)
    responses_csv = output_dir / "batch_taskset_responses.csv"
    response_rows = []
    if responses_csv.exists():
        try:
            response_rows = read_csv(responses_csv)
        except Exception:
            response_rows = []

    if response_rows:
        import numpy as np

        # collect per-task maxima keyed by (util_target, algorithm, taskset_path, task_id)
        per_task_max = {}
        for r in response_rows:
            try:
                util = float(r.get("util_target", 0))
            except Exception:
                continue
            algo = r.get("algorithm")
            if algo not in ("EDF", "DM"):
                continue
            key = (util, algo, r.get("taskset_path"), r.get("task_id"))
            try:
                val = float(r.get("normalized_rt"))
            except Exception:
                continue
            if key not in per_task_max or val > per_task_max[key]:
                per_task_max[key] = val

        # per-taskset worst: compute max over tasks per taskset
        per_taskset_max = {}
        for (util, algo, taskset, _tid), val in per_task_max.items():
            key = (util, algo, taskset)
            if key not in per_taskset_max or val > per_taskset_max[key]:
                per_taskset_max[key] = val

        per_util_taskset_worst = defaultdict(lambda: {"EDF": [], "DM": []})
        for (util, algo, _taskset), val in per_taskset_max.items():
            per_util_taskset_worst[util][algo].append(val)

        def pctile(lst, p):
            return float(np.percentile(lst, p)) if lst else float("nan")

        util_targets = [float(r["util_target"]) for r in summary_by_utilization] if summary_by_utilization else sorted(per_util_taskset_worst.keys())

        med_edf_ts = []
        p95_edf_ts = []
        med_dm_ts = []
        p95_dm_ts = []
        for util in util_targets:
            lst_edf = per_util_taskset_worst.get(util, {}).get("EDF", [])
            lst_dm = per_util_taskset_worst.get(util, {}).get("DM", [])
            med_edf_ts.append(pctile(lst_edf, 50))
            p95_edf_ts.append(pctile(lst_edf, 95))
            med_dm_ts.append(pctile(lst_dm, 50))
            p95_dm_ts.append(pctile(lst_dm, 95))

        def safe_plot(axis, x, y, *args, **kwargs):
            import numpy as _np
            y = _np.array(y)
            mask = ~_np.isnan(y)
            if mask.any():
                axis.plot(_np.array(x)[mask], y[mask], *args, **kwargs)

        with plt.rc_context(_RC):
            fig, axis = plt.subplots(figsize=(7.2, 4.8))
            safe_plot(axis, util_targets, med_edf_ts, color="0.15", marker="D", markersize=4, linewidth=1.0, label="EDF (median)")
            safe_plot(axis, util_targets, p95_edf_ts, color="0.15", linestyle="--", linewidth=1.0, label="EDF (95th)")
            safe_plot(axis, util_targets, med_dm_ts, color="0.4", marker="o", markersize=4, linewidth=1.0, label="DM (median)")
            safe_plot(axis, util_targets, p95_dm_ts, color="0.4", linestyle="--", linewidth=1.0, label="DM (95th)")
            axis.set_xlabel("Target utilization")
            axis.set_ylabel("Taskset worst WCRT (normalized)")
            axis.set_title("EDF vs DM — Taskset Worst WCRT (median & 95th) vs Utilization")
            axis.axhline(1.0, color="red", linestyle="--", label="Deadline (1.0)")
            axis.legend(loc="best", frameon=False)
            axis.grid(axis="y", color="0.85", linewidth=0.6)
            fig.tight_layout()
            fig.savefig(figure_dir / "edf_dm_taskset_worst_median_95th_vs_utilization.png", dpi=300, bbox_inches="tight")
            plt.close(fig)


def main() -> None:
    ensure_batch_results_exist()

    output_dir = Path("report") / "output"
    batch_csv = output_dir / "batch_taskset_results.csv"

    print("[info] reading batch results...")
    batch_rows = read_csv(batch_csv)

    print("[info] generating summaries...")
    task_summary, util_summary = generate_summaries(batch_rows)

    _task_fields = ["num_tasks", "tasksets", "avg_dm_preemptions_sim", "avg_edf_preemptions_sim",
                    "avg_dm_deadline_misses", "avg_edf_deadline_misses", "avg_dm_preemptions_per_task",
                    "avg_edf_preemptions_per_task", "total_dm_deadline_misses", "total_edf_deadline_misses",
                    "dm_sched_ratio", "edf_sched_ratio"]
    _util_fields = ["util_target", "tasksets", "avg_dm_preemptions_sim", "avg_edf_preemptions_sim",
                    "avg_dm_deadline_misses", "avg_edf_deadline_misses",
                    "total_dm_deadline_misses", "total_edf_deadline_misses",
                    "dm_sched_ratio", "edf_sched_ratio"]

    write_csv(output_dir / "preemption_summary_by_task_count.csv", task_summary, _task_fields)
    write_csv(output_dir / "preemption_summary_by_utilization.csv", util_summary, _util_fields)

    print("[info] generating figures...")
    create_figures(output_dir, task_summary, util_summary, batch_rows)

    figure_dir = output_dir.parent / "figures"
    print("[done] report assets ready.")
    print(f"- {output_dir / 'batch_taskset_results.csv'}")
    print(f"- {output_dir / 'preemption_summary_by_task_count.csv'}")
    print(f"- {output_dir / 'preemption_summary_by_utilization.csv'}")
    print(f"- {figure_dir / 'edf_vs_dm_preemptions_vs_task_count.png'}")
    print(f"- {figure_dir / 'edf_vs_dm_deadline_misses_vs_task_count.png'}")
    print(f"- {figure_dir / 'edf_vs_dm_preemptions_vs_utilization.png'}")
    print(f"- {figure_dir / 'edf_vs_dm_deadline_misses_vs_utilization.png'}")
    print(f"- {figure_dir / 'edf_vs_dm_schedulability_ratio_vs_utilization.png'}")
    print(f"- {figure_dir / 'edf_dm_taskset_worst_median_95th_vs_utilization.png'}")


if __name__ == "__main__":
    main()
