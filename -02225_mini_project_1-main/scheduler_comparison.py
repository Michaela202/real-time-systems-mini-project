"""
Unified Scheduler Comparison Module

Compares DM (Deadline Monotonic) and EDF (Earliest Deadline First) 
schedulability analysis side-by-side.
"""

from typing import List, Dict
from task_set_parser import Task, calculate_total_utilization
from dm_scheduler import analyze_dm_schedulability, print_dm_analysis, calculate_liu_layland_bound
from edf_scheduler import processor_demand_criterion, print_edf_analysis


def compare_schedulers(
    tasks: List[Task],
    verbose: bool = False,
    use_jitter: bool = False,
) -> Dict[str, any]:
    """
    Compare DM and EDF schedulability for the same task set.
    """
    if not tasks:
        return {
            'dm_schedulable': True,
            'edf_schedulable': True,
            'utilization': 0.0
        }
    
    # Run DM analysis
    dm_schedulable, dm_results, dm_sorted_tasks = analyze_dm_schedulability(
        tasks,
        use_jitter=use_jitter,
    )
    
    # Run EDF analysis
    edf_schedulable, edf_info = processor_demand_criterion(tasks, verbose=False, use_jitter=use_jitter)
    
    # Calculate metrics
    utilization = calculate_total_utilization(tasks)
    ll_bound = calculate_liu_layland_bound(len(tasks))
    
    comparison = {
        'dm_schedulable': dm_schedulable,
        'edf_schedulable': edf_schedulable,
        'utilization': utilization,
        'liu_layland_bound': ll_bound,
        'dm_results': dm_results,
        'dm_sorted_tasks': dm_sorted_tasks,
        'edf_info': edf_info,
        'num_tasks': len(tasks)
    }
    
    if verbose:
        print_comparison_summary(comparison)
    
    return comparison


def print_comparison_summary(comparison: Dict[str, any]) -> None:
    print("\n" + "=" * 90)
    print("SCHEDULER COMPARISON SUMMARY")
    print("=" * 90)
    print(f"Number of tasks: {comparison['num_tasks']}")
    utilization = comparison['utilization']
    ll_bound = comparison['liu_layland_bound']
    edf_percentage = utilization * 100
    print(f"Total Utilization: {utilization:.4f}")
    print(f"Liu & Layland Bound (DM/RM): {ll_bound:.4f}")
    print(f"EDF Utilization: {utilization:.4f} / 1.0000 ({edf_percentage:.2f}% of theoretical maximum)")
    print("-" * 90)
    
    dm_status = "✓ SCHEDULABLE" if comparison['dm_schedulable'] else "✗ NOT SCHEDULABLE"
    edf_status = "✓ SCHEDULABLE" if comparison['edf_schedulable'] else "✗ NOT SCHEDULABLE"
    
    print(f"DM (Deadline Monotonic):     {dm_status}")
    print(f"EDF (Earliest Deadline First): {edf_status}")
    print("-" * 90)
    
    # Interpretation
    if comparison['edf_schedulable'] and comparison['dm_schedulable']:
        print("Result: Both schedulers can handle this task set.")
    elif comparison['edf_schedulable'] and not comparison['dm_schedulable']:
        print("Result: EDF succeeds where DM fails (EDF is more efficient).")
    elif not comparison['edf_schedulable'] and comparison['dm_schedulable']:
        print("Result: DM succeeds but EDF fails (unusual - verify task constraints).")
    else:
        print("Result: Neither scheduler can handle this task set.")
    
    print("=" * 90)


def run_full_analysis(
    tasks: List[Task],
    show_details: bool = True,
    use_jitter: bool = False,
) -> None:
    if not tasks:
        print("No tasks to analyze.")
        return
    
    print("\n" + "=" * 90)
    print("REAL-TIME TASK SET SCHEDULABILITY ANALYSIS")
    print("=" * 90)
    
    # Task set info
    utilization = calculate_total_utilization(tasks)
    print(f"\nTask Set Information:")
    print(f"  Number of tasks: {len(tasks)}")
    print(f"  Total utilization: {utilization:.4f}")
    
    # Quick summary
    print(f"\nTask Details:")
    print(f"{'TaskID':<10} {'WCET':<10} {'Period':<12} {'Deadline':<12} {'Utilization':<12}")
    print("-" * 90)
    for task in sorted(tasks, key=lambda t: t.task_id):
        util = task.wcet / task.period
        print(f"{task.task_id:<10} {task.wcet:<10.2f} {task.period:<12.2f} "
              f"{task.deadline:<12.2f} {util:<12.4f}")
    
    # Run analyses
    print("\n" + "=" * 90)
    print("RUNNING SCHEDULABILITY TESTS")
    print("=" * 90)
    
    # DM Analysis
    dm_schedulable, dm_results, dm_sorted_tasks = analyze_dm_schedulability(
        tasks,
        use_jitter=use_jitter,
    )
    if show_details:
        print_dm_analysis(tasks, dm_results, dm_sorted_tasks, use_jitter=use_jitter)
    
    # EDF Analysis
    edf_schedulable, edf_info = processor_demand_criterion(tasks, verbose=False, use_jitter=use_jitter)
    if show_details:
        print_edf_analysis(tasks, edf_schedulable, edf_info)
    
    # Comparison
    comparison = {
        'dm_schedulable': dm_schedulable,
        'edf_schedulable': edf_schedulable,
        'utilization': utilization,
        'liu_layland_bound': calculate_liu_layland_bound(len(tasks)),
        'num_tasks': len(tasks)
    }
    print_comparison_summary(comparison)


def analyze_single_scheduler(
    tasks: List[Task],
    scheduler: str = "DM",
    use_jitter: bool = False,
) -> bool:
    if scheduler.upper() == "DM":
        dm_schedulable, dm_results, dm_sorted_tasks = analyze_dm_schedulability(
            tasks,
            use_jitter=use_jitter,
        )
        print_dm_analysis(tasks, dm_results, dm_sorted_tasks, use_jitter=use_jitter)
        return dm_schedulable
    elif scheduler.upper() == "EDF":
        edf_schedulable, edf_info = processor_demand_criterion(tasks, verbose=True, use_jitter=use_jitter)
        print_edf_analysis(tasks, edf_schedulable, edf_info)
        return edf_schedulable
    else:
        raise ValueError(f"Unknown scheduler: {scheduler}. Use 'DM' or 'EDF'.")