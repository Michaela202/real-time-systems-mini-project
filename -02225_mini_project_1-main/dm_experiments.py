"""
DM Experiments Runner

Generates the four DM validation experiments requested in the report:
1) Deterministic validation vs analytical RTA
2) Unschedulable high-utilization case
3) Pessimism/tightness analysis (low/medium/high utilization),
   including an estimate of ceiling-function pessimism
4) DM vs EDF preemption/interference comparison

Outputs CSV files under report/output/:
- dm_test1_validation.csv
- dm_test2_unschedulable.csv
- dm_test3_pessimism.csv
- dm_test4_dm_vs_edf.csv
"""

from __future__ import annotations

import argparse
import csv
from collections import defaultdict
import dataclasses
import math
import random
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from dm_scheduler import analyze_dm_schedulability
from simulator import simulate
from task_set_parser import Task, calculate_hyperperiod, calculate_total_utilization, parse_task_set_csv


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run DM report experiments.")
    parser.add_argument("--tasksets-root", type=str, default="task-sets")
    parser.add_argument(
        "--schedulable-taskset",
        type=str,
        default="task-sets/automotive-utilDist/automotive-perDist/1-core/25-task/0-jitter/0.10-util/tasksets/automotive_2.csv",
        help="Taskset for deterministic validation (Test 1).",
    )
    parser.add_argument(
        "--unschedulable-taskset",
        type=str,
        default="task-sets/uunifast-utilDist/uniform-discrete-perDist/1-core/25-task/0-jitter/0.90-util/tasksets/uniform-discrete_71.csv",
        help="Taskset for the unschedulable case (Test 2).",
    )
    parser.add_argument(
        "--util-levels",
        type=str,
        default="0.10,0.50,0.90",
        help="Comma-separated utilization targets for Test 3/4 (e.g., 0.10,0.50,0.90).",
    )
    parser.add_argument("--max-tasksets-per-util", type=int, default=2)
    parser.add_argument("--sim-max-duration", type=float, default=200000.0)
    parser.add_argument("--sim-jobs-per-task", type=float, default=30.0)
    parser.add_argument(
        "--phase-seeds",
        type=str,
        default="0,1,2,3,4,5,6,7,8,9",
        help="Comma-separated seeds for random phase experiments (Test 3b/4b).",
    )
    parser.add_argument(
        "--exec-time-seeds",
        type=str,
        default="10,11,12,13,14,15,16,17,18,19",
        help="Comma-separated seeds for execution-time variability test.",
    )
    parser.add_argument(
        "--stop-on-stable-wcrt",
        action="store_true",
        help="Stop simulation early if no new WCRT is found for a threshold duration."
    )
    return parser.parse_args()


def write_csv(path: Path, rows: List[Dict[str, object]], fieldnames: List[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def find_taskset_files(tasksets_root: Path) -> Dict[Tuple[str, float], List[Path]]:
    grouped: Dict[Tuple[str, float], List[Path]] = defaultdict(list)

    for csv_path in tasksets_root.rglob("*.csv"):
        if csv_path.parent.name != "tasksets":
            continue

        util_dir = csv_path.parent.parent.name
        if not util_dir.endswith("-util"):
            continue

        util_value = float(util_dir.replace("-util", ""))
        rel_parts = csv_path.relative_to(tasksets_root).parts
        family = rel_parts[0] if rel_parts else "unknown"

        grouped[(family, util_value)].append(csv_path)

    for paths in grouped.values():
        paths.sort()

    return grouped


def infer_util_target(csv_path: Path) -> Optional[float]:
    try:
        util_dir = csv_path.parent.parent.name
        if util_dir.endswith("-util"):
            return float(util_dir.replace("-util", ""))
    except (AttributeError, ValueError):
        return None
    return None


def choose_simulation_duration(
    tasks: List[Task],
    cap: Optional[float],
    jobs_per_task: float,
    min_hyperperiod: bool = False,
) -> float:
    if not tasks:
        return 0.0

    hyperperiod = float(calculate_hyperperiod(tasks))
    if min_hyperperiod:
        duration = hyperperiod
    else:
        max_period = max(task.period for task in tasks)
        min_period = min(task.period for task in tasks)
        release_rate = sum(1.0 / task.period for task in tasks)
        target_total_releases = max(1.0, len(tasks) * jobs_per_task)
        release_based = target_total_releases / release_rate if release_rate > 0 else max_period
        duration = max(release_based, min_period)
        if hyperperiod > 0:
            duration = min(duration, hyperperiod)

    if cap is not None:
        duration = min(duration, cap)

    return duration


def randomize_task_phases(tasks: List[Task], rng: random.Random) -> List[Task]:
    randomized: List[Task] = []
    for task in tasks:
        phase = rng.uniform(0.0, task.period)
        randomized.append(dataclasses.replace(task, phase=phase, jitter=0.0))
    return randomized

  
def estimate_ceiling_excess(
    analytical_wcrt: float,
    higher_priority_tasks: List[Task],
) -> float:
    """
    Estimate how much interference is introduced by the discrete ceil() terms.

    This compares the exact RTA interference count against a fractional
    continuous approximation evaluated at the same response-time window.
    It is an indicator for ceiling-function pessimism, not a full causal
    decomposition of the gap to simulation.
    """
    ceiling_excess = 0.0
    for hp_task in higher_priority_tasks:
        jobs_by_ceil = math.ceil(analytical_wcrt / hp_task.period)
        jobs_by_fraction = analytical_wcrt / hp_task.period
        ceiling_excess += (jobs_by_ceil - jobs_by_fraction) * hp_task.wcet
    return ceiling_excess


def build_dm_sorted_task_view(tasks: List[Task]) -> List[Task]:
    return sorted(tasks, key=lambda task: (task.deadline, task.period, task.task_id))

  
def run_dm_validation(taskset_path: str, stop_on_stable_wcrt: bool = False) -> Tuple[List[Dict[str, object]], float]:
    tasks = parse_task_set_csv(taskset_path)
    hyperperiod = float(calculate_hyperperiod(tasks))
    duration = choose_simulation_duration(tasks, cap=None, jobs_per_task=1.0, min_hyperperiod=True)

    _, dm_results, _ = analyze_dm_schedulability(tasks, use_jitter=False)
    sim = simulate(tasks, duration=duration, algorithm="DM", use_wcet=True, use_jitter=False, stop_on_stable_wcrt=stop_on_stable_wcrt)

    rows: List[Dict[str, object]] = []
    for task in sorted(tasks, key=lambda t: t.task_id):
        wcrt, _ = dm_results.get(task.task_id, (None, False))
        sim_max = sim.max_response_times.get(task.task_id, 0.0)
        slack = None if wcrt is None else float(wcrt) - float(sim_max)
        status = "PASS" if (wcrt is not None and slack is not None and slack >= -1e-6) else "CHECK"
        rows.append(
            {
                "task_id": task.task_id,
                "analytical_wcrt": wcrt if wcrt is not None else "N/A",
                "simulated_max_rt": sim_max,
                "slack": slack if slack is not None else "N/A",
                "misses": sim.deadline_misses.get(task.task_id, 0),
                "status": status,
            }
        )

    return rows, hyperperiod


def run_dm_unschedulable(taskset_path: str, sim_duration: float, stop_on_stable_wcrt: bool = False) -> List[Dict[str, object]]:
    tasks = parse_task_set_csv(taskset_path)
    _, dm_results, _ = analyze_dm_schedulability(tasks, use_jitter=False)
    sim = simulate(tasks, duration=sim_duration, algorithm="DM", use_wcet=True, use_jitter=False, stop_on_stable_wcrt=stop_on_stable_wcrt)

    rows: List[Dict[str, object]] = []
    for task in sorted(tasks, key=lambda t: t.task_id):
        wcrt, _ = dm_results.get(task.task_id, (None, False))
        sim_max = sim.max_response_times.get(task.task_id, 0.0)
        misses = sim.deadline_misses.get(task.task_id, 0)
        sched_by_analysis = wcrt is not None and wcrt <= task.deadline
        sched_by_sim = misses == 0 and sim_max <= task.deadline + 1e-6
        rows.append(
            {
                "task_id": task.task_id,
                "analytical_wcrt": wcrt if wcrt is not None else "N/A",
                "deadline": task.deadline,
                "simulated_max_rt": sim_max,
                "misses": misses,
                "sched_by_analysis": int(sched_by_analysis),
                "sched_by_sim": int(sched_by_sim),
            }
        )

    return rows


def select_schedulable_tasksets(
    grouped_files: Dict[Tuple[str, float], List[Path]],
    util_targets: List[float],
    max_per_util: int,
) -> List[Path]:
    selected: List[Path] = []
    for util_target in util_targets:
        matches: List[Path] = []
        for (family, util_value), csv_paths in grouped_files.items():
            if abs(util_value - util_target) > 1e-6:
                continue
            matches.extend(csv_paths)
        matches.sort()

        count = 0
        for csv_path in matches:
            tasks = parse_task_set_csv(str(csv_path))
            schedulable, _, _ = analyze_dm_schedulability(tasks, use_jitter=False)
            if schedulable:
                selected.append(csv_path)
                count += 1
            if count >= max_per_util:
                break

    return selected


def select_schedulable_tasksets_by_util(
    grouped_files: Dict[Tuple[str, float], List[Path]],
    util_targets: List[float],
    max_per_util: int,
) -> List[Path]:
    return select_schedulable_tasksets(grouped_files, util_targets, max_per_util)


def run_dm_pessimism(
    taskset_paths: List[Path],
    sim_duration_cap: Optional[float],
    jobs_per_task: float,
    stop_on_stable_wcrt: bool = False,
) -> List[Dict[str, object]]:
    rows: List[Dict[str, object]] = []
    for csv_path in taskset_paths:
        tasks = parse_task_set_csv(str(csv_path))
        util_target = infer_util_target(csv_path)
        util_actual = calculate_total_utilization(tasks)
        _, dm_results, _ = analyze_dm_schedulability(tasks, use_jitter=False)
        dm_sorted_tasks = build_dm_sorted_task_view(tasks)
        hp_map = {
            task.task_id: dm_sorted_tasks[:idx]
            for idx, task in enumerate(dm_sorted_tasks)
        }
        duration = choose_simulation_duration(tasks, cap=sim_duration_cap, jobs_per_task=jobs_per_task)
        sim = simulate(tasks, duration=duration, algorithm="DM", use_wcet=True, use_jitter=False, stop_on_stable_wcrt=stop_on_stable_wcrt)

        for task in tasks:
            wcrt, _ = dm_results.get(task.task_id, (None, False))
            if wcrt is None:
                continue
            sim_max = sim.max_response_times.get(task.task_id, 0.0)
            slack = float(wcrt) - float(sim_max)
            pessimism_pct = (slack / float(wcrt)) * 100.0 if float(wcrt) > 0 else 0.0
            ceiling_excess = estimate_ceiling_excess(float(wcrt), hp_map.get(task.task_id, []))
            rows.append(
                {
                    "taskset_path": str(csv_path),
                    "util_target": util_target if util_target is not None else "N/A",
                    "util_actual": util_actual,
                    "task_id": task.task_id,
                    "analytical_wcrt": wcrt,
                    "simulated_max_rt": sim_max,
                    "slack": slack,
                    "pessimism_pct": pessimism_pct,
                    "ceiling_excess_est": ceiling_excess,
                    "ceiling_to_slack_ratio": (ceiling_excess / slack) if slack > 1e-9 else "N/A",
                }
            )

    return rows


def run_dm_exec_time_variability(
    taskset_paths: List[Path],
    sim_duration_cap: Optional[float],
    jobs_per_task: float,
    seeds: List[int],
    stop_on_stable_wcrt: bool = False,
) -> List[Dict[str, object]]:
    rows: List[Dict[str, object]] = []
    for csv_path in taskset_paths:
        tasks = parse_task_set_csv(str(csv_path))
        util_target = infer_util_target(csv_path)
        util_actual = calculate_total_utilization(tasks)
        _, dm_results, _ = analyze_dm_schedulability(tasks, use_jitter=False)
        dm_sorted_tasks = build_dm_sorted_task_view(tasks)
        hp_map = {
            task.task_id: dm_sorted_tasks[:idx]
            for idx, task in enumerate(dm_sorted_tasks)
        }
        duration = choose_simulation_duration(tasks, cap=sim_duration_cap, jobs_per_task=jobs_per_task)

        per_task_sim_max: Dict[str, List[float]] = {t.task_id: [] for t in tasks}

        for seed in seeds:
            random.seed(seed)
            sim = simulate(
                tasks,
                duration=duration,
                algorithm="DM",
                use_wcet=False,
                use_jitter=False,
                stop_on_stable_wcrt=stop_on_stable_wcrt,
            )
            for task_id, sim_max in sim.max_response_times.items():
                per_task_sim_max[task_id].append(sim_max)

        for task in tasks:
            wcrt, _ = dm_results.get(task.task_id, (None, False))
            if wcrt is None:
                continue
            samples = per_task_sim_max.get(task.task_id, [])
            if not samples:
                continue
            mean_sim = sum(samples) / len(samples)
            max_sim = max(samples)
            slack_mean = float(wcrt) - mean_sim
            slack_min = float(wcrt) - max_sim
            ceiling_excess = estimate_ceiling_excess(float(wcrt), hp_map.get(task.task_id, []))
            rows.append(
                {
                    "taskset_path": str(csv_path),
                    "util_target": util_target if util_target is not None else "N/A",
                    "util_actual": util_actual,
                    "task_id": task.task_id,
                    "analytical_wcrt": wcrt,
                    "mean_simulated_max_rt": mean_sim,
                    "max_simulated_max_rt": max_sim,
                    "slack_mean": slack_mean,
                    "slack_min": slack_min,
                    "pessimism_pct_mean": (slack_mean / float(wcrt)) * 100.0 if float(wcrt) > 0 else 0.0,
                    "ceiling_excess_est": ceiling_excess,
                    "ceiling_to_slack_ratio_mean": (ceiling_excess / slack_mean) if slack_mean > 1e-9 else "N/A",
                    "ceiling_to_slack_ratio_min": (ceiling_excess / slack_min) if slack_min > 1e-9 else "N/A",
                    "num_seeds": len(samples),
                }
            )

    return rows


def run_dm_pessimism_random_phases(
    taskset_paths: List[Path],
    sim_duration_cap: Optional[float],
    jobs_per_task: float,
    seeds: List[int],
    stop_on_stable_wcrt: bool = False,
) -> List[Dict[str, object]]:
    rows: List[Dict[str, object]] = []
    for csv_path in taskset_paths:
        tasks = parse_task_set_csv(str(csv_path))
        util_target = infer_util_target(csv_path)
        util_actual = calculate_total_utilization(tasks)
        _, dm_results, _ = analyze_dm_schedulability(tasks, use_jitter=False)
        dm_sorted_tasks = build_dm_sorted_task_view(tasks)
        hp_map = {
            task.task_id: dm_sorted_tasks[:idx]
            for idx, task in enumerate(dm_sorted_tasks)
        }
        duration = choose_simulation_duration(tasks, cap=sim_duration_cap, jobs_per_task=jobs_per_task)

        per_task_sim_max: Dict[str, List[float]] = {t.task_id: [] for t in tasks}

        for seed in seeds:
            rng = random.Random(seed)
            randomized_tasks = randomize_task_phases(tasks, rng)
            sim = simulate(
                randomized_tasks,
                duration=duration,
                algorithm="DM",
                use_wcet=True,
                use_jitter=False,
                stop_on_stable_wcrt=stop_on_stable_wcrt,
            )
            for task_id, sim_max in sim.max_response_times.items():
                per_task_sim_max[task_id].append(sim_max)

        for task in tasks:
            wcrt, _ = dm_results.get(task.task_id, (None, False))
            if wcrt is None:
                continue
            samples = per_task_sim_max.get(task.task_id, [])
            if not samples:
                continue
            mean_sim = sum(samples) / len(samples)
            max_sim = max(samples)
            slack_mean = float(wcrt) - mean_sim
            slack_min = float(wcrt) - max_sim
            ceiling_excess = estimate_ceiling_excess(float(wcrt), hp_map.get(task.task_id, []))
            rows.append(
                {
                    "taskset_path": str(csv_path),
                    "util_target": util_target if util_target is not None else "N/A",
                    "util_actual": util_actual,
                    "task_id": task.task_id,
                    "analytical_wcrt": wcrt,
                    "mean_simulated_max_rt": mean_sim,
                    "max_simulated_max_rt": max_sim,
                    "slack_mean": slack_mean,
                    "slack_min": slack_min,
                    "pessimism_pct_mean": (slack_mean / float(wcrt)) * 100.0 if float(wcrt) > 0 else 0.0,
                    "pessimism_pct_min": (slack_min / float(wcrt)) * 100.0 if float(wcrt) > 0 else 0.0,
                    "ceiling_excess_est": ceiling_excess,
                    "ceiling_to_slack_ratio_mean": (ceiling_excess / slack_mean) if slack_mean > 1e-9 else "N/A",
                    "ceiling_to_slack_ratio_min": (ceiling_excess / slack_min) if slack_min > 1e-9 else "N/A",
                    "num_seeds": len(samples),
                }
            )

    return rows


def run_dm_vs_edf(
    taskset_paths: List[Path],
    sim_duration_cap: Optional[float],
    jobs_per_task: float,
    stop_on_stable_wcrt: bool = False,
) -> List[Dict[str, object]]:
    rows: List[Dict[str, object]] = []
    for csv_path in taskset_paths:
        tasks = parse_task_set_csv(str(csv_path))
        util_target = infer_util_target(csv_path)
        util_actual = calculate_total_utilization(tasks)
        duration = choose_simulation_duration(tasks, cap=sim_duration_cap, jobs_per_task=jobs_per_task)

        dm_sim = simulate(tasks, duration=duration, algorithm="DM", use_wcet=True, use_jitter=False, stop_on_stable_wcrt=stop_on_stable_wcrt)
        edf_sim = simulate(tasks, duration=duration, algorithm="EDF", use_wcet=True, use_jitter=False, stop_on_stable_wcrt=stop_on_stable_wcrt)

        dm_max_overall = max(dm_sim.max_response_times.values()) if dm_sim.max_response_times else 0.0
        edf_max_overall = max(edf_sim.max_response_times.values()) if edf_sim.max_response_times else 0.0

        rows.append(
            {
                "taskset_path": str(csv_path),
                "num_tasks": len(tasks),
                "util_target": util_target if util_target is not None else "N/A",
                "util_actual": util_actual,
                "dm_preemptions": dm_sim.preemptions,
                "edf_preemptions": edf_sim.preemptions,
                "dm_deadline_misses": dm_sim.total_deadline_misses,
                "edf_deadline_misses": edf_sim.total_deadline_misses,
                "dm_max_rt_overall": dm_max_overall,
                "edf_max_rt_overall": edf_max_overall,
            }
        )

    return rows


def run_dm_vs_edf_random_phases(
    taskset_paths: List[Path],
    sim_duration_cap: Optional[float],
    jobs_per_task: float,
    seeds: List[int],
    stop_on_stable_wcrt: bool = False,
) -> List[Dict[str, object]]:
    rows: List[Dict[str, object]] = []
    for csv_path in taskset_paths:
        tasks = parse_task_set_csv(str(csv_path))
        util_target = infer_util_target(csv_path)
        util_actual = calculate_total_utilization(tasks)
        duration = choose_simulation_duration(tasks, cap=sim_duration_cap, jobs_per_task=jobs_per_task)

        dm_preemptions = []
        edf_preemptions = []
        dm_misses = []
        edf_misses = []
        dm_max_rt = []
        edf_max_rt = []

        for seed in seeds:
            rng = random.Random(seed)
            randomized_tasks = randomize_task_phases(tasks, rng)
            dm_sim = simulate(
                randomized_tasks,
                duration=duration,
                algorithm="DM",
                use_wcet=True,
                use_jitter=False,
                stop_on_stable_wcrt=stop_on_stable_wcrt,
            )
            edf_sim = simulate(
                randomized_tasks,
                duration=duration,
                algorithm="EDF",
                use_wcet=True,
                use_jitter=False,
                stop_on_stable_wcrt=stop_on_stable_wcrt,
            )

            dm_preemptions.append(dm_sim.preemptions)
            edf_preemptions.append(edf_sim.preemptions)
            dm_misses.append(dm_sim.total_deadline_misses)
            edf_misses.append(edf_sim.total_deadline_misses)
            dm_max_rt.append(max(dm_sim.max_response_times.values()) if dm_sim.max_response_times else 0.0)
            edf_max_rt.append(max(edf_sim.max_response_times.values()) if edf_sim.max_response_times else 0.0)

        def mean(values: List[float]) -> float:
            return sum(values) / len(values) if values else 0.0

        rows.append(
            {
                "taskset_path": str(csv_path),
                "num_tasks": len(tasks),
                "util_target": util_target if util_target is not None else "N/A",
                "util_actual": util_actual,
                "dm_preemptions_mean": mean(dm_preemptions),
                "edf_preemptions_mean": mean(edf_preemptions),
                "dm_deadline_misses_mean": mean(dm_misses),
                "edf_deadline_misses_mean": mean(edf_misses),
                "dm_max_rt_overall_mean": mean(dm_max_rt),
                "edf_max_rt_overall_mean": mean(edf_max_rt),
                "num_seeds": len(dm_preemptions),
            }
        )

    return rows


def ensure_taskset_exists(path: str, fallback_paths: List[str]) -> str:
    if Path(path).exists():
        return path
    for candidate in fallback_paths:
        if Path(candidate).exists():
            return candidate
    raise FileNotFoundError(
        f"No taskset found. Tried primary: {path} and fallbacks: {fallback_paths}"
    )


def main() -> None:
    args = parse_args()
    tasksets_root = Path(args.tasksets_root)
    if not tasksets_root.exists():
        raise FileNotFoundError(f"Tasksets root not found: {tasksets_root}")

    output_dir = Path("report") / "output"
    output_dir.mkdir(parents=True, exist_ok=True)

    schedulable_taskset = ensure_taskset_exists(
        args.schedulable_taskset,
        [
            "task-sets/automotive-utilDist/automotive-perDist/1-core/25-task/0-jitter/0.10-util/tasksets/automotive_2.csv",
        ],
    )

    unschedulable_taskset = ensure_taskset_exists(
        args.unschedulable_taskset,
        [
            "task-sets/uunifast-utilDist/uniform-discrete-perDist/1-core/25-task/0-jitter/0.90-util/tasksets/uniform-discrete_71.csv",
        ],
    )

    util_targets = [float(x.strip()) for x in args.util_levels.split(",") if x.strip()]
    seeds = [int(x.strip()) for x in args.phase_seeds.split(",") if x.strip()]
    exec_time_seeds = [int(x.strip()) for x in args.exec_time_seeds.split(",") if x.strip()]

    print("[info] DM Test 1: Deterministic validation")
    test1_rows, hyperperiod = run_dm_validation(schedulable_taskset, stop_on_stable_wcrt=args.stop_on_stable_wcrt)
    write_csv(
        output_dir / "dm_test1_validation.csv",
        test1_rows,
        ["task_id", "analytical_wcrt", "simulated_max_rt", "slack", "misses", "status"],
    )
    print(f"[info] Test 1 hyperperiod: {hyperperiod:.2f}")

    print("[info] DM Test 2: Unschedulable case")
    unsched_tasks = parse_task_set_csv(unschedulable_taskset)
    sim_duration = choose_simulation_duration(
        unsched_tasks, cap=args.sim_max_duration, jobs_per_task=args.sim_jobs_per_task
    )
    test2_rows = run_dm_unschedulable(unschedulable_taskset, sim_duration, stop_on_stable_wcrt=args.stop_on_stable_wcrt)
    write_csv(
        output_dir / "dm_test2_unschedulable.csv",
        test2_rows,
        [
            "task_id",
            "analytical_wcrt",
            "deadline",
            "simulated_max_rt",
            "misses",
            "sched_by_analysis",
            "sched_by_sim",
        ],
    )

    grouped = find_taskset_files(tasksets_root)
    selected_tasksets = select_schedulable_tasksets(
        grouped, util_targets, args.max_tasksets_per_util
    )
    low_med_utils = [u for u in util_targets if u <= 0.5]
    if not low_med_utils:
        low_med_utils = [0.10, 0.50]
    selected_low_med = select_schedulable_tasksets_by_util(
        grouped, low_med_utils, args.max_tasksets_per_util
    )

    print("[info] DM Test 3: Pessimism/tightness")
    test3_rows = run_dm_pessimism(
        selected_tasksets, args.sim_max_duration, args.sim_jobs_per_task, stop_on_stable_wcrt=args.stop_on_stable_wcrt
    )
    write_csv(
        output_dir / "dm_test3_pessimism.csv",
        test3_rows,
        [
            "taskset_path",
            "util_target",
            "util_actual",
            "task_id",
            "analytical_wcrt",
            "simulated_max_rt",
            "slack",
            "pessimism_pct",
            "ceiling_excess_est",
            "ceiling_to_slack_ratio",
        ],
    )

    print("[info] DM Test 4: DM vs EDF preemptions/misses")
    test4_rows = run_dm_vs_edf(
        selected_tasksets, args.sim_max_duration, args.sim_jobs_per_task, stop_on_stable_wcrt=args.stop_on_stable_wcrt
    )
    write_csv(
        output_dir / "dm_test4_dm_vs_edf.csv",
        test4_rows,
        [
            "taskset_path",
            "num_tasks",
            "util_target",
            "util_actual",
            "dm_preemptions",
            "edf_preemptions",
            "dm_deadline_misses",
            "edf_deadline_misses",
            "dm_max_rt_overall",
            "edf_max_rt_overall",
        ],
    )

    print("[info] DM Test 5: Execution time variability (BCET..WCET)")
    test5_rows = run_dm_exec_time_variability(
        selected_low_med, args.sim_max_duration, args.sim_jobs_per_task, exec_time_seeds, stop_on_stable_wcrt=args.stop_on_stable_wcrt
    )
    write_csv(
        output_dir / "dm_test5_exec_time_variability.csv",
        test5_rows,
        [
            "taskset_path",
            "util_target",
            "util_actual",
            "task_id",
            "analytical_wcrt",
            "mean_simulated_max_rt",
            "max_simulated_max_rt",
            "slack_mean",
            "slack_min",
            "pessimism_pct_mean",
            "ceiling_excess_est",
            "ceiling_to_slack_ratio_mean",
            "ceiling_to_slack_ratio_min",
            "num_seeds",
        ],
    )

    print("[info] DM Test 3b: Pessimism with random phases")
    test3b_rows = run_dm_pessimism_random_phases(
        selected_tasksets, args.sim_max_duration, args.sim_jobs_per_task, seeds, stop_on_stable_wcrt=args.stop_on_stable_wcrt
    )
    write_csv(
        output_dir / "dm_test3b_pessimism_random_phases.csv",
        test3b_rows,
        [
            "taskset_path",
            "util_target",
            "util_actual",
            "task_id",
            "analytical_wcrt",
            "mean_simulated_max_rt",
            "max_simulated_max_rt",
            "slack_mean",
            "slack_min",
            "pessimism_pct_mean",
            "pessimism_pct_min",
            "ceiling_excess_est",
            "ceiling_to_slack_ratio_mean",
            "ceiling_to_slack_ratio_min",
            "num_seeds",
        ],
    )

    print("[info] DM Test 4b: DM vs EDF with random phases")
    test4b_rows = run_dm_vs_edf_random_phases(
        selected_tasksets, args.sim_max_duration, args.sim_jobs_per_task, seeds, stop_on_stable_wcrt=args.stop_on_stable_wcrt
    )
    write_csv(
        output_dir / "dm_test4b_dm_vs_edf_random_phases.csv",
        test4b_rows,
        [
            "taskset_path",
            "num_tasks",
            "util_target",
            "util_actual",
            "dm_preemptions_mean",
            "edf_preemptions_mean",
            "dm_deadline_misses_mean",
            "edf_deadline_misses_mean",
            "dm_max_rt_overall_mean",
            "edf_max_rt_overall_mean",
            "num_seeds",
        ],
    )

    print("[done] DM experiment assets ready:")
    print(f"- {output_dir / 'dm_test1_validation.csv'}")
    print(f"- {output_dir / 'dm_test2_unschedulable.csv'}")
    print(f"- {output_dir / 'dm_test3_pessimism.csv'}")
    print(f"- {output_dir / 'dm_test4_dm_vs_edf.csv'}")
    print(f"- {output_dir / 'dm_test5_exec_time_variability.csv'}")
    print(f"- {output_dir / 'dm_test3b_pessimism_random_phases.csv'}")
    print(f"- {output_dir / 'dm_test4b_dm_vs_edf_random_phases.csv'}")


if __name__ == "__main__":
    main()
