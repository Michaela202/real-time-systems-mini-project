"""
Discrete-Event Simulator for Real-Time Scheduling (DM and EDF)

This module simulates the execution of periodic tasks over a given time horizon.
It tracks response times, deadline misses, and core utilization.
"""

import heapq
from dataclasses import dataclass, field
from typing import List, Dict, Optional, Tuple, Any
from enum import Enum, auto
from task_set_parser import Task
import random


class EventType(Enum):
    RELEASE = auto()
    START = auto()
    PREEMPT = auto()
    RESUME = auto()
    FINISH = auto()
    IDLE = auto()
    OVERHEAD = auto()

@dataclass
class TraceEvent:
    time: float
    event_type: EventType
    task_id: Optional[str] = None

@dataclass(order=False)
class Job:
    """Represents a specific instance (invocation) of a task."""
    release_time: float # Actual release time (including jitter)
    deadline: float     # Absolute deadline
    remaining_wcet: float
    task_id: str
    priority: int = 0  # Lower value = higher priority
    nominal_release_time: float = 0.0 # Release time without jitter
    is_started: bool = False # Track if job has started executing
    
    # Used for sorting in the ready queue (priority first, then actual release time)
    sort_key: Any = field(init=False)
    
    def __post_init__(self):
        # Default sort key for fixed priority
        self.sort_key = (self.priority, self.release_time, self.task_id)

    def __lt__(self, other):
        return self.sort_key < other.sort_key


class SimulationResult:
    def __init__(self, task_ids: List[str]):
        self.max_response_times: Dict[str, float] = {tid: 0.0 for tid in task_ids}
        self.all_response_times: Dict[str, List[float]] = {tid: [] for tid in task_ids}
        self.deadline_misses: Dict[str, int] = {tid: 0 for tid in task_ids}
        self.total_jobs: Dict[str, int] = {tid: 0 for tid in task_ids}
        self.preemptions: int = 0
        self.cpu_busy_time: float = 0.0
        self.preemptions: int = 0
        self.simulation_time: float = 0.0
        self.events: List[TraceEvent] = []

    def record_job_completion(self, task_id: str, response_time: float, deadline_met: bool):
        self.all_response_times[task_id].append(response_time)
        if response_time > self.max_response_times[task_id]:
            self.max_response_times[task_id] = response_time
        
        self.total_jobs[task_id] += 1
        if not deadline_met:
            self.deadline_misses[task_id] += 1

    def add_event(self, time: float, event_type: EventType, task_id: Optional[str] = None):
        self.events.append(TraceEvent(time, event_type, task_id))

    def record_preemption(self) -> None:
        self.preemptions += 1

    @property
    def total_deadline_misses(self) -> int:
        return sum(self.deadline_misses.values())


def simulate(tasks: List[Task], 
             duration: float, 
             algorithm: str = "DM",
             use_wcet: bool = True,
             use_jitter: bool = True,
             overhead: float = 0.0,
             stress_test: bool = False,
             stop_on_stable_wcrt: bool = False,
             stability_threshold: Optional[float] = None) -> SimulationResult:
    """
    Simulate task execution.
    algorithm: "DM" or "EDF"
    use_wcet: If True, always use WCET. If False, use random between BCET and WCET.
    use_jitter: If True, apply random release offset up to task.jitter.
    overhead: Context switching overhead added whenever the CPU switches tasks.
    stress_test: If True, force WCET and MAX jitter for all tasks to hit the worst case.
    stop_on_stable_wcrt: If True, stop if no task's max response time increases for stability_threshold.
    stability_threshold: Time duration to wait for a new WCRT before stopping.
    """
    res = SimulationResult([t.task_id for t in tasks])
    res.simulation_time = duration
    
    # Priority assignment for DM
    if algorithm == "DM":
        sorted_tasks = sorted(tasks, key=lambda t: t.deadline)
        for i, t in enumerate(sorted_tasks):
            t.priority = i + 1
    
    # Ready queue (priority queue)
    ready_queue: List[Job] = []
    
    # Future releases (priority queue of (actual_release_time, nominal_release_time, task_idx, task))
    future_releases = []
    for i, t in enumerate(tasks):
        # Initial release at phase + jitter
        nominal_rel = t.phase
        # In stress test, force max jitter
        jitter_val = t.jitter if stress_test else (random.uniform(0, t.jitter) if use_jitter else 0)
        actual_rel = nominal_rel + jitter_val
        heapq.heappush(future_releases, (actual_rel, nominal_rel, i, t))
        
    current_time = 0.0
    active_job: Optional[Job] = None
    last_task_id: Optional[str] = None
    
    # Track stability
    last_wcrt_update_time = 0.0
    if stability_threshold is None:
        # Default stability threshold: 2 * max period if not specified
        stability_threshold = 2 * max(t.period for t in tasks) if tasks else 1000.0

    eps = 1e-9

    while current_time < duration or ready_queue or active_job:
        # Check stability condition
        if stop_on_stable_wcrt and (current_time - last_wcrt_update_time) > stability_threshold:
            # Only stop if we have at least processed some jobs for each task
            if all(res.total_jobs[t.task_id] > 0 for t in tasks):
                break

        # 1. Handle all new releases at current_time
        while future_releases and future_releases[0][0] <= current_time:
            actual_rel, nominal_rel, task_idx, task = heapq.heappop(future_releases)
            
            # For EDF, priority is the absolute deadline (nominal release + relative deadline)
            prio = (nominal_rel + task.deadline) if algorithm == "EDF" else task.priority
            
            # Determine actual execution time
            if stress_test or use_wcet:
                exec_time = task.wcet
            else:
                exec_time = random.uniform(task.bcet, task.wcet)
            
            new_job = Job(
                release_time=actual_rel,
                nominal_release_time=nominal_rel,
                deadline=nominal_rel + task.deadline,
                remaining_wcet=exec_time,
                task_id=task.task_id,
                priority=prio
            )
            # Update sort key for EDF if needed
            if algorithm == "EDF":
                new_job.sort_key = (new_job.deadline, new_job.task_id)
            
            heapq.heappush(ready_queue, new_job)
            res.add_event(actual_rel, EventType.RELEASE, task.task_id)
            
            # Schedule next release
            next_nominal = nominal_rel + task.period
            jitter_val = task.jitter if stress_test else (random.uniform(0, task.jitter) if use_jitter else 0)
            next_actual = next_nominal + jitter_val
            if next_actual < duration:
                heapq.heappush(future_releases, (next_actual, next_nominal, task_idx, task))

        # 2. Check for preemption
        if active_job and ready_queue:
            if ready_queue[0].sort_key < active_job.sort_key:
                # Preempt active job
                res.record_preemption()
                res.add_event(current_time, EventType.PREEMPT, active_job.task_id)
                heapq.heappush(ready_queue, active_job)
                active_job = None

        # 3. If no active job, pick from ready queue
        if not active_job and ready_queue:
            active_job = heapq.heappop(ready_queue)
            
            # Add context switch overhead if task is different from last one
            if active_job.task_id != last_task_id and overhead > 0:
                res.add_event(current_time, EventType.OVERHEAD)
                current_time += overhead
                res.cpu_busy_time += overhead
                
            last_task_id = active_job.task_id
            
            if active_job.is_started:
                res.add_event(current_time, EventType.RESUME, active_job.task_id)
            else:
                res.add_event(current_time, EventType.START, active_job.task_id)
                active_job.is_started = True

        # 4. Determine how long to run
        if active_job:
            # Time until next release
            next_event_time = future_releases[0][0] if future_releases else float('inf')
            time_to_next_release = next_event_time - current_time

            # Time to complete active job
            run_duration = min(active_job.remaining_wcet, time_to_next_release)
            
            # Advance time
            current_time += run_duration
            active_job.remaining_wcet -= run_duration
            res.cpu_busy_time += run_duration
            
            # Job completed?
            if active_job.remaining_wcet <= eps:
                finish_time = current_time
                res.add_event(finish_time, EventType.FINISH, active_job.task_id)
                # Response time is measured from the nominal release time
                resp_time = finish_time - active_job.nominal_release_time
                
                # Check if this is a new max RT
                if resp_time > res.max_response_times[active_job.task_id] + eps:
                    last_wcrt_update_time = current_time

                res.record_job_completion(
                    active_job.task_id, 
                    resp_time, 
                    finish_time <= active_job.deadline
                )
                active_job = None
        else:
            # CPU Idle, skip to next release
            if future_releases:
                idle_start = current_time
                current_time = future_releases[0][0]
                if current_time > idle_start:
                    res.add_event(idle_start, EventType.IDLE)
                last_task_id = None # CPU went idle
            else:
                break # No more events
                
    res.simulation_time = current_time
    return res

def verify_simulation_results(res: SimulationResult, dm_results: Dict[str, Tuple[Optional[float], bool]]):
    """
    Verify that observed maximum response times do not exceed analytical WCRT.
    """
    print("\n" + "=" * 90)
    print("VERIFICATION: OBSERVED vs. ANALYTICAL WCRT")
    print("=" * 90)
    print(f"{'TaskID':<10} {'Obs Max RT':<15} {'Analytical':<15} {'Status':<10}")
    print("-" * 90)
    
    all_passed = True
    for tid in sorted(res.max_response_times.keys()):
        obs_rt = res.max_response_times[tid]
        # dm_results maps task_id -> (wcrt, is_schedulable)
        analytical_wcrt, _ = dm_results.get(tid, (None, False))
        
        status = "PASSED"
        if analytical_wcrt is not None:
            if obs_rt > analytical_wcrt + 1e-5: # Small epsilon for float comparison
                status = "FAILED"
                all_passed = False
        else:
            status = "N/A (No WCRT)"
            
        wcrt_str = f"{analytical_wcrt:.2f}" if analytical_wcrt is not None else "N/A"
        print(f"{tid:<10} {obs_rt:<15.2f} {wcrt_str:<15} {status:<10}")
    
    print("-" * 90)
    if all_passed:
        print("VERIFICATION RESULT: SUCCESS - All observed response times are within theoretical bounds.")
    else:
        print("VERIFICATION RESULT: FAILURE - One or more tasks exceeded their analytical WCRT.")
    print("=" * 90)

def print_simulation_results(res: SimulationResult, algorithm: str):
    print("\n" + "=" * 90)
    print(f"SIMULATION RESULTS: {algorithm}")
    print("=" * 90)
    print(f"{'TaskID':<10} {'Jobs':<10} {'Max RT':<10} {'Misses':<10}")
    print("-" * 90)
    
    for tid in sorted(res.max_response_times.keys()):
        print(f"{tid:<10} {res.total_jobs[tid]:<10} "
              f"{res.max_response_times[tid]:<10.2f} {res.deadline_misses[tid]:<10}")
    
    print("-" * 90)
    util = (res.cpu_busy_time / res.simulation_time) * 100 if res.simulation_time > 0 else 0
    print(f"Total Deadline Misses: {res.total_deadline_misses}")
    print(f"Observed CPU Utilization: {util:.2f}%")
    print("=" * 90)
