"""
Run batch taskset simulations and generate report assets for schedulers comparison.

Outputs:
- report/output/batch_taskset_results.csv
- report/output/conservatism_dm_points.csv
"""

from __future__ import annotations

import argparse
import csv
from collections import defaultdict
import re
from pathlib import Path
from typing import Dict, List, Tuple

from dm_scheduler import analyze_dm_schedulability, calculate_liu_layland_bound
from edf_scheduler import processor_demand_criterion
from simulator import simulate
from task_set_parser import (
    Task,
    calculate_hyperperiod,
    calculate_total_utilization,
    parse_task_set_csv,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run batch taskset analysis.")
    parser.add_argument("--tasksets-root", type=str, default="task-sets")
    parser.add_argument("--max-tasksets-per-util", type=int, default=None)
    parser.add_argument("--sim-max-duration", type=float, default=200000.0)
    parser.add_argument("--sim-jobs-per-task", type=float, default=30.0)
    parser.add_argument("--use-jitter", type=bool)
    parser.add_argument("--stress-test", type=bool)
    parser.add_argument("--stop-on-stable-wcrt", action="store_true", default=False)
    parser.add_argument(
        "--filter-out-overutilized-tasksets",
        action="store_true",
        help="Skip tasksets with total utilization > 1.0 (default: enabled)",
    )
    parser.add_argument(
        "--no-filter-out-overutilized-tasksets",
        dest="filter_out_overutilized_tasksets",
        action="store_false",
        help="Do NOT skip overutilized tasksets",
    )
    
    parser.set_defaults(filter_out_overutilized_tasksets=True)
    parser.set_defaults(use_jitter=False)
    parser.set_defaults(stress_test=False)
    return parser.parse_args()


def find_taskset_files(tasksets_root: Path) -> Dict[Tuple[str, float], List[Path]]:
    grouped: Dict[Tuple[str, float], List[Path]] = defaultdict(list)

    for csv_path in tasksets_root.rglob("*.csv"):
        if csv_path.parent.name != "tasksets":
            continue

        util_value = None
        for ancestor in csv_path.parents:
            ancestor_name = ancestor.name
            if ancestor_name.endswith("-util"):
                try:
                    util_value = float(ancestor_name.replace("-util", ""))
                    break
                except ValueError:
                    continue

        if util_value is None:
            match = re.search(r"u(\d+(?:\.\d+)?)", tasksets_root.name)
            if match:
                util_value = float(match.group(1))
                if util_value > 1.0:
                    util_value /= 100.0

        if util_value is None:
            continue

        family = tasksets_root.name

        grouped[(family, util_value)].append(csv_path)

    for paths in grouped.values():
        paths.sort()

    return grouped


def choose_simulation_duration(tasks: List[Task], cap: float, jobs_per_task: float) -> float:
    if not tasks:
        return 0.0

    max_period = max(task.period for task in tasks)
    min_period = min(task.period for task in tasks)
    release_rate = sum(1.0 / task.period for task in tasks)

    target_total_releases = max(1.0, len(tasks) * jobs_per_task)
    release_based = target_total_releases / release_rate if release_rate > 0 else max_period

    hyperperiod = float(calculate_hyperperiod(tasks))
    duration = max(release_based, min_period)

    return min(duration, hyperperiod, cap)


def run_single_taskset(
    tasks: List[Task],
    csv_path: Path,
    sim_cap: float,
    sim_jobs_per_task: float,
    use_jitter: bool,
    stress_test: bool = False,
    stop_on_stable_wcrt: bool = False
) -> Tuple[Dict[str, object], Dict[str, float], Dict[str, float]]:

    utilization = calculate_total_utilization(tasks)

    dm_schedulable, dm_results, _ = analyze_dm_schedulability(tasks, use_jitter=use_jitter)
    edf_schedulable, _ = processor_demand_criterion(tasks, verbose=False, use_jitter=use_jitter)

    sim_duration = choose_simulation_duration(tasks, sim_cap, sim_jobs_per_task)

    use_wcet = stress_test

    dm_sim = simulate(tasks, duration=sim_duration, algorithm="DM", use_wcet=use_wcet, use_jitter=use_jitter, stress_test=stress_test, stop_on_stable_wcrt=stop_on_stable_wcrt)
    edf_sim = simulate(tasks, duration=sim_duration, algorithm="EDF", use_wcet=use_wcet, use_jitter=use_jitter, stress_test=stress_test, stop_on_stable_wcrt=stop_on_stable_wcrt)

    # --- Aggregated metrics ---
    dm_max_sim_rt = max(dm_sim.max_response_times.values()) if dm_sim.max_response_times else 0.0
    edf_max_sim_rt = max(edf_sim.max_response_times.values()) if edf_sim.max_response_times else 0.0

    dm_total_jobs = sum(dm_sim.total_jobs.values())
    edf_total_jobs = sum(edf_sim.total_jobs.values())

    dm_miss_rate = dm_sim.total_deadline_misses / dm_total_jobs if dm_total_jobs > 0 else 0.0
    edf_miss_rate = edf_sim.total_deadline_misses / edf_total_jobs if edf_total_jobs > 0 else 0.0

    task_deadlines = {t.task_id: t.deadline for t in tasks}

    dm_max_rt_over_deadline = max(
        (dm_sim.max_response_times[tid] / task_deadlines[tid])
        for tid in dm_sim.max_response_times
    ) if dm_sim.max_response_times else 0.0

    edf_max_rt_over_deadline = max(
        (edf_sim.max_response_times[tid] / task_deadlines[tid])
        for tid in edf_sim.max_response_times
    ) if edf_sim.max_response_times else 0.0

    result = {
        "taskset_path": str(csv_path),
        "utilization": utilization,
        "num_tasks": len(tasks),
        "dm_sched_analytic": dm_schedulable,
        "edf_sched_analytic": edf_schedulable,
        "dm_deadline_misses_sim": dm_sim.total_deadline_misses,
        "edf_deadline_misses_sim": edf_sim.total_deadline_misses,
        "dm_sched_sim": dm_sim.total_deadline_misses == 0,
        "edf_sched_sim": edf_sim.total_deadline_misses == 0,
        "dm_preemptions_sim": dm_sim.preemptions,
        "edf_preemptions_sim": edf_sim.preemptions,
        "sim_duration": sim_duration,
        "liu_layland_bound": calculate_liu_layland_bound(len(tasks)),
        "dm_miss_rate": dm_miss_rate,
        "edf_miss_rate": edf_miss_rate,
        "dm_max_sim_rt": dm_max_sim_rt,
        "edf_max_sim_rt": edf_max_sim_rt,
        "dm_max_rt_over_deadline": dm_max_rt_over_deadline,
        "edf_max_rt_over_deadline": edf_max_rt_over_deadline,
    }

    # Collect per-job response rows (one row per job) for both algorithms
    per_job_rows: List[Dict[str, object]] = []

    def collect_rows(sim, algorithm_label: str):
        for task_id, rts in sim.all_response_times.items():
            deadline = task_deadlines.get(task_id, None)
            for job_index, rt in enumerate(rts):
                normalized = (rt / deadline) if (deadline and deadline > 0) else None
                per_job_rows.append(
                    {
                        "taskset_path": str(csv_path),
                        "algorithm": algorithm_label,
                        "util_actual": utilization,
                        "task_id": task_id,
                        "job_index": job_index,
                        "response_time": rt,
                        "deadline": deadline,
                        "normalized_rt": normalized,
                        "deadline_met": int(rt <= (deadline if deadline is not None else float('inf'))),
                    }
                )

    collect_rows(dm_sim, "DM")
    collect_rows(edf_sim, "EDF")

    # Return also per-task RTs for conservatism analysis and per-job rows
    return result, dm_sim.max_response_times, {tid: val for tid, (val, _) in dm_results.items()}, per_job_rows


def write_csv(path: Path, rows: List[Dict[str, object]], fieldnames: List[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def run_batch(args: argparse.Namespace) -> None:
    tasksets_root = Path(args.tasksets_root)
    if not tasksets_root.exists():
        raise FileNotFoundError(f"Tasksets root not found: {tasksets_root}")

    grouped_files = find_taskset_files(tasksets_root)
    if not grouped_files:
        raise RuntimeError("No taskset CSV files found.")

    taskset_rows: List[Dict[str, object]] = []
    conservatism_rows: List[Dict[str, object]] = []

    all_per_job_rows: List[Dict[str, object]] = []

    for (family, util_target), csv_paths in grouped_files.items():
        selected = csv_paths[: args.max_tasksets_per_util] if args.max_tasksets_per_util else csv_paths

        for csv_path in selected:
            tasks = parse_task_set_csv(str(csv_path))
            utilization = calculate_total_utilization(tasks)

            if args.filter_out_overutilized_tasksets and utilization > 1.0:
                continue

            result, dm_sim_rts, dm_wcrt, per_job_rows = run_single_taskset(
                tasks,
                csv_path,
                args.sim_max_duration,
                args.sim_jobs_per_task,
                args.use_jitter,
                args.stress_test,
                args.stop_on_stable_wcrt
            )

            row = {
                "family": family,
                "util_target": util_target,
                "taskset_path": result["taskset_path"],
                "num_tasks": result["num_tasks"],
                "util_actual": result["utilization"],
                "dm_sched_analytic": int(result["dm_sched_analytic"]),
                "edf_sched_analytic": int(result["edf_sched_analytic"]),
                "dm_sched_sim": int(result["dm_sched_sim"]),
                "edf_sched_sim": int(result["edf_sched_sim"]),
                "dm_deadline_misses_sim": result["dm_deadline_misses_sim"],
                "edf_deadline_misses_sim": result["edf_deadline_misses_sim"],
                "dm_preemptions_sim": result["dm_preemptions_sim"],
                "edf_preemptions_sim": result["edf_preemptions_sim"],
                "sim_duration": result["sim_duration"],
                "liu_layland_bound": result["liu_layland_bound"],
                "dm_miss_rate": result["dm_miss_rate"],
                "edf_miss_rate": result["edf_miss_rate"],
                "dm_max_sim_rt": result["dm_max_sim_rt"],
                "edf_max_sim_rt": result["edf_max_sim_rt"],
                "dm_max_rt_over_deadline": result["dm_max_rt_over_deadline"],
                "edf_max_rt_over_deadline": result["edf_max_rt_over_deadline"],
            }

            taskset_rows.append(row)
            # per_job_rows currently include 'util_actual' set to the actual utilization
            # For reporting we want 'util_target' (the batch target). Replace field accordingly.
            for pr in per_job_rows:
                if "util_actual" in pr:
                    pr.pop("util_actual", None)
                pr["util_target"] = util_target
            all_per_job_rows.extend(per_job_rows)

            for task_id, sim_max_rt in dm_sim_rts.items():
                wcrt = dm_wcrt.get(task_id)
                if wcrt is not None:
                    conservatism_rows.append(
                        {
                            "family": family,
                            "util_target": util_target,
                            "taskset_path": result["taskset_path"],
                            "task_id": task_id,
                            "dm_wcrt_analytic": wcrt,
                            "dm_max_rt_sim": sim_max_rt,
                            "gap": float(wcrt) - float(sim_max_rt),
                        }
                    )

    output_dir = Path("report") / "output"

    write_csv(
        output_dir / "batch_taskset_results.csv",
        taskset_rows,
        list(taskset_rows[0].keys()) if taskset_rows else [],
    )

    write_csv(
        output_dir / "conservatism_dm_points.csv",
        conservatism_rows,
        list(conservatism_rows[0].keys()) if conservatism_rows else [],
    )

    # Write per-job response times for later distribution analysis
    if all_per_job_rows:
        per_job_fields = list(all_per_job_rows[0].keys())
        write_csv(
            output_dir / "batch_taskset_responses.csv",
            all_per_job_rows,
            per_job_fields,
        )

    print("Batch execution complete.")


def main() -> None:
    args = parse_args()
    run_batch(args)


if __name__ == "__main__":
    main()
