"""
EDF (Earliest Deadline First) Schedulability Analysis

Implements exact schedulability test using the Processor Demand Criterion (PDC)
based on Buttazzo's real-time systems book.
"""

import heapq
import math
from typing import Any, List, Set, Dict, Optional, Tuple
from task_set_parser import Task, calculate_hyperperiod


def calculate_utilization_bound(tasks: List[Task]) -> float:
    """
    Calculate total utilization for EDF schedulability.
    For EDF with D <= T, the system is schedulable if U <= 1.
    This is a necessary condition but not always sufficient when D < T.
    """
    return sum(task.wcet / task.period for task in tasks)


def demand_bound_function(tasks: List[Task], L: float, use_jitter: bool = False) -> float:
    """
    Calculate the Demand Bound Function (dbf) for a given interval L.
    dbf(L) = Σ floor((L + T_i - D_i) / T_i) * C_i
    """
    total_demand = 0.0
    
    for task in tasks:
        j = task.jitter if use_jitter else 0.0

        # Number of jobs with deadlines in [0, L]
        if L >= task.deadline - j:
            numerator = L + j + task.period - task.deadline
            num_jobs = math.floor(numerator / task.period)
            total_demand += num_jobs * task.wcet
    
    return total_demand


def get_deadline_points(tasks: List[Task], max_L: float, use_jitter: bool = False) -> Set[float]:
    """
    Generate all absolute deadline points up to max_L.
    For task i, deadlines occur at: D_i, D_i + T_i, D_i + 2*T_i, ...
    """
    deadline_points = set()
    
    for task in tasks:
        j = task.jitter if use_jitter else 0.0
        k = 0
        while True:
            deadline = task.deadline + k * task.period - j 
            if deadline > max_L:
                break
            if deadline > 0:
                deadline_points.add(deadline)
            k += 1
    
    return deadline_points


def processor_demand_criterion(tasks: List[Task], 
                               max_L: float = None,
                               verbose: bool = False, 
                               use_jitter: bool = False) -> Tuple[bool, Dict[str, Any]]:
    """
    Check EDF schedulability using the Processor Demand Criterion.
    
    A task set is schedulable by EDF if and only if:
    ∀L ∈ D, dbf(L) ≤ L
    """
    if not tasks:
        return True, {"utilization": 0.0, "max_demand_ratio": 0.0}
    
    # Calculate utilization (necessary condition for D <= T)
    utilization = calculate_utilization_bound(tasks)
    
    # Quick rejection: if U > 1, definitely not schedulable
    if utilization > 1.0:
        return False, {
            "utilization": utilization,
            "reason": "Utilization exceeds 1.0",
            "max_demand_ratio": None
        }
    
    # Determine max_L if not provided
    if max_L is None:
        hyperperiod = calculate_hyperperiod(tasks)
        d_max = max(t.deadline for t in tasks)

        # If utilization is exactly 1, L* is infinite and we check up to the hyperperiod
        if utilization == 1.0:
            max_L = hyperperiod
        else:
            L_star = calculate_l_star(tasks, utilization, use_jitter)
            max_L = min(hyperperiod, max(L_star, d_max)) 
    
    # Get all deadline points to check
    deadline_points = sorted(get_deadline_points(tasks, max_L, use_jitter))
    
    if verbose:
        print(f"Checking {len(deadline_points)} deadline points up to L={max_L}")
    
    # Check demand at each critical point
    max_demand_ratio = 0.0
    critical_L = 0.0
    
    for L in deadline_points:
        demand = demand_bound_function(tasks, L, use_jitter)
        demand_ratio = demand / L if L > 0 else 0.0
        
        if verbose and demand_ratio > 0.95:
            print(f"  L={L:.2f}: demand={demand:.2f}, ratio={demand_ratio:.4f}")
        
        if demand > L:
            # Found a point where demand exceeds time available
            return False, {
                "utilization": utilization,
                "reason": f"Demand exceeds available time at L={L}",
                "critical_L": L,
                "demand_at_critical_L": demand,
                "max_demand_ratio": demand / L
            }
        
        if demand_ratio > max_demand_ratio:
            max_demand_ratio = demand_ratio
            critical_L = L
    
    # All checks passed
    return True, {
        "utilization": utilization,
        "max_demand_ratio": max_demand_ratio,
        "critical_L": critical_L,
        "points_checked": len(deadline_points)
    }

def calculate_l_star(tasks: List[Task], utilization_bound: float, use_jitter: bool = False) -> float:
    """
    Calculate L* : max value of L for which the processor demand criterion needs to be checked.
    L* = (Σ (T_i - Di)*U_i)/ (1 - U) (as per Buttazzo 4.6.2)
    """
    num = sum((t.period - t.deadline + (t.jitter if use_jitter else 0.0)) * (t.wcet / t.period) for t in tasks)
    return num / (1.0 - utilization_bound)

def calculate_edf_wcrt(tasks: List[Task]) -> Dict[str, float]:
    """
    Compute exact EDF WCRT via an independent mathematical schedule generator.

    Constructs the deterministic synchronous EDF schedule over one hyperperiod
    (phase=0, jitter=0, execution=WCET for every job) without calling the
    simulator. 

    Tie-breaking when two jobs share the same absolute deadline is resolved
    by task_id. 
    """

    class _Job:
        """Heap entry for a job in the EDF schedule."""
        __slots__ = ('deadline', 'task_id', 'release', 'remaining')

        def __init__(self, deadline: float, task_id: str,
                     release: float, remaining: float) -> None:
            self.deadline = deadline
            self.task_id = task_id
            self.release = release
            self.remaining = remaining

        def __lt__(self, other: '_Job') -> bool:
            return (self.deadline, self.task_id) < (other.deadline, other.task_id)

    hyperperiod = calculate_hyperperiod(tasks)

    # Generate every job released in [0, hyperperiod), sorted by release time.
    all_releases = sorted(
        (k * t.period, k * t.period + t.deadline, t.wcet, t.task_id)
        for t in tasks
        for k in range(hyperperiod // int(t.period))
    )

    max_rts: Dict[str, float] = {t.task_id: 0.0 for t in tasks}
    ready: list = []
    rel_idx = 0
    current = 0.0
    active: Optional[_Job] = None

    while rel_idx < len(all_releases) or ready or active is not None:
        # Admit all jobs whose release time has been reached.
        while rel_idx < len(all_releases) and all_releases[rel_idx][0] <= current + 1e-9:
            rel, dl, wcet, tid = all_releases[rel_idx]
            heapq.heappush(ready, _Job(deadline=dl, task_id=tid, release=rel, remaining=wcet))
            rel_idx += 1

        # CPU idle and nothing ready: jump forward to the next release.
        if active is None and not ready:
            if rel_idx < len(all_releases):
                current = all_releases[rel_idx][0]
                continue
            break

        if active is None:
            active = heapq.heappop(ready)

        # Preempt when the highest-priority ready job beats the active job under
        # the (deadline, task_id) key — the same comparison used at dispatch.
        if ready and ready[0] < active:
            heapq.heappush(ready, active)
            active = heapq.heappop(ready)

        # Run until completion or the next release, whichever comes first.
        next_rel = all_releases[rel_idx][0] if rel_idx < len(all_releases) else math.inf
        run = min(active.remaining, max(0.0, next_rel - current))

        current += run
        active.remaining -= run

        if active.remaining <= 1e-9:
            rt = current - active.release
            if rt > max_rts[active.task_id]:
                max_rts[active.task_id] = rt
            active = None

    return max_rts
 
def calculate_edf_wcrt_estimates(tasks: List[Task], use_jitter: bool = False) -> Dict[str, float]:
    """
    Calculate WCRT estimates for each task under EDF scheduling.
    This is a simplified estimation based on the interference from higher priority tasks.
    Note: This is not an exact WCRT calculation, but can provide insights.
    """
    results = {}
    # pick a target task to find the WRCT for
    for target_task in tasks:
        # start with their own execution time as the initial WCRT estimate
        j_target = target_task.jitter if use_jitter else 0.0
        workload_at_deadline = target_task.wcet + j_target

        #check every other task to see how much it interferes with the target task
        for interfering_task in tasks:

            if target_task.task_id == interfering_task.task_id:
                continue

            j_interfering = interfering_task.jitter if use_jitter else 0.0
            if target_task.deadline - j_target >= interfering_task.deadline - j_interfering:
                # calculate how many jobs of the interfering task would execute before the target's deadline
                num_jobs = math.floor((target_task.deadline - j_target + j_interfering - interfering_task.deadline) / interfering_task.period) + 1
                workload_at_deadline += num_jobs * interfering_task.wcet
        
        results[target_task.task_id] = workload_at_deadline
        
    return results

# this function is not used btw, should we remove it or call it somewhere as a wrapper for processor_demand_criterion function?
def analyze_edf_schedulability(tasks: List[Task], verbose: bool = False, use_jitter: bool = False) -> bool:
    is_schedulable, info = processor_demand_criterion(tasks, verbose=verbose, use_jitter=use_jitter)

    if verbose:
        print("\n=== EDF Schedulability Analysis ===")
        print(f"Total Utilization: {info['utilization']:.4f}")
        
        if is_schedulable:
            print(f"Status: SCHEDULABLE")
            print(f"Max Demand Ratio: {info['max_demand_ratio']:.4f} at L={info.get('critical_L', 0):.2f}")
            print(f"Points Checked: {info.get('points_checked', 0)}")
        else:
            print(f"Status: NOT SCHEDULABLE")
            print(f"Reason: {info.get('reason', 'Unknown')}")
            if 'critical_L' in info:
                print(f"Failed at L={info['critical_L']:.2f}")
                print(f"Demand={info['demand_at_critical_L']:.2f}, Demand/L={info['max_demand_ratio']:.4f}")
    
    return is_schedulable


def print_edf_analysis(tasks: List[Task], is_schedulable: bool, 
                      info: Dict[str, Any]) -> None:
    print("\n" + "=" * 90)
    print("EDF (Earliest Deadline First) Schedulability Analysis")
    print("=" * 90)
    print(f"Number of tasks: {len(tasks)}")
    utilization = info['utilization']
    percentage = utilization * 100
    print(f"Utilization: {utilization:.4f} / 1.0000 ({percentage:.2f}% of theoretical maximum)")
    print("-" * 90)
    
    if is_schedulable:
        print(f"Status: ✓ SCHEDULABLE")
        print(f"Max Demand Ratio: {info.get('max_demand_ratio', 0):.4f}")
        print(f"Critical Point: L = {info.get('critical_L', 0):.2f}")
        print(f"Deadline Points Checked: {info.get('points_checked', 0)}")
    else:
        print(f"Status: ✗ NOT SCHEDULABLE")
        print(f"Reason: {info.get('reason', 'Unknown')}")
        if 'critical_L' in info:
            print(f"Failed at L = {info['critical_L']:.2f}")
            print(f"Demand at L = {info['demand_at_critical_L']:.2f}")
            print(f"Demand/L ratio = {info['max_demand_ratio']:.4f}")    
    
    print("=" * 90)