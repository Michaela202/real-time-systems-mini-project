import sys
import json
import math
from typing import List, Dict, Optional, Tuple, Callable
from task_set_parser import Task

def load_streams_from_json(json_path: str) -> List[Task]:
    """
    Load streams from a JSON file and convert to Task objects for SP analysis.
    Only uses fields present in the data: id, PCP, size, period, deadline.
    """
    with open(json_path, 'r') as f:
        data = json.load(f)
    tasks = []
    for stream in data["streams"]:
        deadline = stream["destinations"][0]["deadline"] if stream["destinations"] else stream["period"]
        task = Task(
            task_id=str(stream["id"]),
            wcet=stream["size"],
            period=stream["period"],
            deadline=deadline,
            pcp=stream["PCP"]
        )
        tasks.append(task)
    return tasks

def assign_sp_priorities(tasks: List[Task]) -> List[Task]:
    """
    Assign static priorities to tasks using PCP (lower PCP = higher priority).
    """
    sorted_tasks = sorted(tasks, key=lambda t: t.pcp)
    for idx, task in enumerate(sorted_tasks, start=1):
        task.priority = idx
    return sorted_tasks

def calculate_wcrt_sp(
    task: Task,
    higher_priority_tasks: List[Task],
    max_iterations: int = 1000,
    convergence_threshold: float = 0.001,
) -> Optional[float]:
    w = task.wcet
    for _ in range(max_iterations):
        interference = 0.0
        for hp_task in higher_priority_tasks:
            num_preemptions = math.ceil(w / hp_task.period)
            interference += num_preemptions * hp_task.wcet
        new_w = task.wcet + interference
        if abs(new_w - w) < convergence_threshold:
            final_response_time = new_w
            if final_response_time <= task.deadline:
                return final_response_time
            else:
                return None
        w = new_w
        if w > task.deadline:
            return None
    raise ValueError(
        f"Response time calculation for task {task.task_id} did not converge "
        f"after {max_iterations} iterations"
    )

def analyze_sp_schedulability(
    tasks: List[Task],
) -> Tuple[bool, Dict[str, Tuple[Optional[float], bool]], List[Task]]:
    """
    Run SP schedulability analysis using exact RTA.
    Priorities are always assigned by PCP (lower PCP = higher priority).
    """
    sorted_tasks = assign_sp_priorities(tasks.copy())
    results = {}
    all_schedulable = True
    for idx, task in enumerate(sorted_tasks):
        higher_priority_tasks = sorted_tasks[:idx]
        try:
            wcrt = calculate_wcrt_sp(task, higher_priority_tasks)
            is_schedulable = wcrt is not None and wcrt <= task.deadline
            results[task.task_id] = (wcrt, is_schedulable)
            if not is_schedulable:
                all_schedulable = False
        except ValueError:
            results[task.task_id] = (None, False)
            all_schedulable = False
    return all_schedulable, results, sorted_tasks

def print_sp_analysis(
    tasks: List[Task],
    results: Dict[str, Tuple[Optional[float], bool]],
    sorted_tasks: List[Task],
) -> None:
    print("\n" + "=" * 110)
    print("SP (Static Priority) Schedulability Analysis (Priority assigned by PCP: lower PCP = higher priority)")
    print("=" * 110)
    print(f"{'TaskID':<8} {'PCP':<5} {'Priority':<8} {'WCET':<10} {'Period':<10} "
          f"{'Deadline':<10} {'WCRT':<12} {'Sched':<8}")
    print("-" * 110)
    for task in sorted_tasks:
        wcrt, is_schedulable = results[task.task_id]
        wcrt_str = f"{wcrt:.6f}" if wcrt is not None else "N/A"
        sched_str = "✓ Yes" if is_schedulable else "✗ No"
        print(f"{task.task_id:<8} {task.pcp:<5} {task.priority:<8} {task.wcet:<10.6f} "
              f"{task.period:<10.6f} {task.deadline:<10.6f} {wcrt_str:<12} {sched_str:<8}")
    print("-" * 110)
    all_schedulable = all(is_sched for _, is_sched in results.values())
    status = "✓ SCHEDULABLE" if all_schedulable else "✗ NOT SCHEDULABLE"
    print(f"Status: {status}")
    print("=" * 110)



if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python sp.py <streams.json>")
        sys.exit(1)
    json_path = sys.argv[1]
    tasks = load_streams_from_json(json_path)
    all_schedulable, results, sorted_tasks = analyze_sp_schedulability(tasks)
    print_sp_analysis(tasks, results, sorted_tasks)
