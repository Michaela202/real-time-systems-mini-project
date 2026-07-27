"""
Gantt Chart Visualizer for Real-Time Scheduling Traces

This module provides functionality to render simulation traces as text-based Gantt charts.
"""

from typing import List, Dict
from simulator import SimulationResult, EventType, TraceEvent


def plot_gantt_chart(res: SimulationResult, max_width: int = 100):
    """
    Plots a text-based Gantt chart from simulation events.
    """
    if not res.events:
        print("No events to plot.")
        return

    # Filter events to only include the duration of the simulation
    # and sort by time
    events = sorted(res.events, key=lambda e: e.time)
    start_time = 0
    end_time = events[-1].time

    if end_time == start_time:
        print("Simulation duration too short to plot.")
        return

    duration = end_time - start_time
    scale = max_width / duration

    print("\n" + "=" * (max_width + 15))
    print(f"GANTT CHART (Simulation Time: 0.00 to {end_time:.2f})")
    print("=" * (max_width + 15))
    
    # Track intervals for tasks and overhead
    task_intervals: Dict[str, List[tuple]] = {tid: [] for tid in res.max_response_times.keys()}
    overhead_intervals: List[tuple] = []
    
    current_active: Dict[str, float] = {} # task_id -> start_time
    overhead_start: float = None
    
    for i, event in enumerate(events):
        # Handle Task Execution
        if event.event_type in [EventType.START, EventType.RESUME]:
            current_active[event.task_id] = event.time
        elif event.event_type in [EventType.FINISH, EventType.PREEMPT]:
            if event.task_id in current_active:
                start = current_active.pop(event.task_id)
                task_intervals[event.task_id].append((start, event.time))
        
        # Handle Overhead
        elif event.event_type == EventType.OVERHEAD:
            # Overhead starts at event.time and ends at the next event's time
            if i + 1 < len(events):
                overhead_intervals.append((event.time, events[i+1].time))

    # Print a row for each task
    for tid in sorted(task_intervals.keys()):
        row = [" "] * (max_width + 1)
        for start, end in task_intervals[tid]:
            start_idx = int((start - start_time) * scale)
            end_idx = int((end - start_time) * scale)
            if start_idx == end_idx and start_idx < max_width:
                end_idx = start_idx + 1
            
            for i in range(min(start_idx, max_width), min(end_idx, max_width + 1)):
                row[i] = "█"
        
        print(f"{tid:<10} |{''.join(row)}|")

    # Print Overhead Row if there are overheads
    if overhead_intervals:
        row = [" "] * (max_width + 1)
        for start, end in overhead_intervals:
            start_idx = int((start - start_time) * scale)
            end_idx = int((end - start_time) * scale)
            if start_idx == end_idx and start_idx < max_width:
                end_idx = start_idx + 1
            for i in range(min(start_idx, max_width), min(end_idx, max_width + 1)):
                row[i] = "░"
        print(f"{'OVERHEAD':<10} |{''.join(row)}|")

    # Print timeline axis
    axis = ["-"] * (max_width + 1)
    for i in range(0, max_width + 1, max_width // 10):
        axis[i] = "+"
    print(f"{'Time':<10} |{''.join(axis)}|")
    
    # Print labels
    labels = [" "] * (max_width + 15)
    for i in range(0, 11):
        pos = int(i * (max_width / 10))
        val = f"{i * (duration / 10):.0f}"
        start_pos = pos + 12 - (len(val) // 2)
        for j, char in enumerate(val):
            if start_pos + j < len(labels):
                labels[start_pos + j] = char
    
    print("".join(labels))
    print("=" * (max_width + 15))
    print("Legend: █ = Executing | ░ = Context Switch Overhead")

