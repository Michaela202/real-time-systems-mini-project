"""
DM (Deadline Monotonic) Schedulability Analysis

Implements Response Time Analysis (RTA) for Deadline Monotonic priority assignment.
DM assigns priorities based on relative deadlines: shorter deadline = higher priority.

Based on Buttazzo's real-time systems book, page 94.
"""

import math
from typing import List, Dict, Optional, Tuple
from task_set_parser import Task


def assign_dm_priorities(tasks: List[Task]) -> List[Task]:
    """
    Assign Deadline Monotonic priorities to tasks.
    Tasks with shorter deadlines get higher priority (lower priority number).
    """
    # Sort by deadline (ascending)
    sorted_tasks = sorted(tasks, key=lambda t: t.deadline)
    
    # Assign priorities
    for idx, task in enumerate(sorted_tasks, start=1):
        task.priority = idx
    
    return sorted_tasks


def calculate_wcrt_dm(
    task: Task,
    higher_priority_tasks: List[Task],
    max_iterations: int = 1000,
    convergence_threshold: float = 0.001,
    use_jitter: bool = False,
) -> Optional[float]:
    """
    Calculate WCRT for a task under Deadline Monotonic scheduling with Jitter.
    Uses jitter-aware RTA formula:
    w_i^(k) = C_i + Σ_{j∈HP(i)} ⌈(w_i^(k-1) + J_j) / T_j⌉ * C_j 
    R_i = w_i + J_i
    
    Where:
    - w_i is the queuing delay (busy period)
    - J_j is the jitter of higher priority task j
    - J_i is the jitter of the task under analysis
    - R_i is the response time relative to nominal release

    When use_jitter is True, uses release jitter (J) per Buttazzo Sec. 4.5.2:
    w_i = C_i + sum(ceil((w_i + J_j)/T_j) * C_j) for j in HP(i)
    R_i = w_i + J_i

    Returns WCRT (including J_i when enabled) if schedulable, None if deadline is missed
    """
    # Initial guess: w_i^(0) = C_i
    w = task.wcet
    
    for _ in range(max_iterations):
        # Calculate interference from all higher priority tasks including their jitter
        interference = 0.0
        for hp_task in higher_priority_tasks:
            # Number of preemptions from higher priority task
            if use_jitter:
                num_preemptions = math.ceil((w + hp_task.jitter) / hp_task.period)
            else:
                num_preemptions = math.ceil(w / hp_task.period)
                
            interference += num_preemptions * hp_task.wcet
        
        # New queuing delay estimate
        new_w = task.wcet + interference
        
        # Check for convergence
        if abs(new_w - w) < convergence_threshold:
            # Converged - check if schedulable
            final_response_time = new_w + (task.jitter if use_jitter else 0.0)
            if final_response_time <= task.deadline:
                return final_response_time
            else:
                return None
        
        # Update for next iteration
        w = new_w
        
        # Early termination if response time exceeds deadline
        if w + (task.jitter if use_jitter else 0.0) > task.deadline:
            return None
    
    # Did not converge
    raise ValueError(
        f"Response time calculation for task {task.task_id} did not converge "
        f"after {max_iterations} iterations"
    )


def analyze_dm_schedulability(
    tasks: List[Task],
    use_jitter: bool = False,
) -> Tuple[bool, Dict[str, Tuple[Optional[float], bool]], List[Task]]:
    """
    Run DM schedulability analysis using exact RTA.
    When use_jitter is True, includes release jitter in the analysis.
    """
    # Assign DM priorities (sort by deadline)
    sorted_tasks = assign_dm_priorities(tasks.copy())
    
    results = {}
    all_schedulable = True
    
    for idx, task in enumerate(sorted_tasks):
        # Get all higher priority tasks (those with shorter deadlines)
        higher_priority_tasks = sorted_tasks[:idx]
        
        try:
            wcrt = calculate_wcrt_dm(task, higher_priority_tasks, use_jitter=use_jitter)
            is_schedulable = wcrt is not None and wcrt <= task.deadline
            results[task.task_id] = (wcrt, is_schedulable)
            
            if not is_schedulable:
                all_schedulable = False
                
        except ValueError:
            # Response time didn't converge
            results[task.task_id] = (None, False)
            all_schedulable = False
    
    return all_schedulable, results, sorted_tasks


def calculate_liu_layland_bound(n: int) -> float:
    if n <= 0:
        return 0.0
    return n * (2 ** (1/n) - 1)


def print_dm_analysis(
    tasks: List[Task],
    results: Dict[str, Tuple[Optional[float], bool]],
    sorted_tasks: List[Task],
    use_jitter: bool = False,
) -> None:
    print("\n" + "=" * 90)
    print("DM (Deadline Monotonic) Schedulability Analysis")
    print("=" * 90)
    if use_jitter:
        print(f"{'TaskID':<10} {'Priority':<10} {'WCET':<10} {'Period':<10} "
              f"{'Deadline':<10} {'Jitter':<10} {'WCRT':<10} {'Sched':<10}")
    else:
        print(f"{'TaskID':<10} {'Priority':<10} {'WCET':<10} {'Period':<10} "
              f"{'Deadline':<10} {'WCRT':<10} {'Sched':<10}")
    print("-" * 90)
    
    for task in sorted_tasks:
        wcrt, is_schedulable = results[task.task_id]
        wcrt_str = f"{wcrt:.2f}" if wcrt is not None else "N/A"
        sched_str = "✓ Yes" if is_schedulable else "✗ No"
        if use_jitter:
            print(f"{task.task_id:<10} {task.priority:<10} {task.wcet:<10.2f} "
                  f"{task.period:<10.2f} {task.deadline:<10.2f} {task.jitter:<10.2f} "
                  f"{wcrt_str:<10} {sched_str:<10}")
        else:
            print(f"{task.task_id:<10} {task.priority:<10} {task.wcet:<10.2f} "
                  f"{task.period:<10.2f} {task.deadline:<10.2f} {wcrt_str:<10} {sched_str:<10}")
    
    print("-" * 90)
    
    # Calculate utilization
    total_util = sum(t.wcet / t.period for t in tasks)
    ll_bound = calculate_liu_layland_bound(len(tasks))
    
    all_schedulable = all(is_sched for _, is_sched in results.values())
    status = "✓ SCHEDULABLE" if all_schedulable else "✗ NOT SCHEDULABLE"
    
    print(f"Total Utilization: {total_util:.4f}")
    print(f"Liu & Layland Bound: {ll_bound:.4f}")
    print(f"Status: {status}")
    print("=" * 90)
