"""
Task Set Parser for Real-Time Systems

This module provides functionality to parse and manage task sets for real-time
scheduling analysis. It reads task parameters from CSV files and validates them.
"""

import csv
from dataclasses import dataclass
from typing import List, Optional


@dataclass
class Task:
    """
    Represents a real-time task with its scheduling parameters.
    
    Attributes:
        task_id: Unique identifier for the task
        wcet: Worst-Case Execution Time (C)
        bcet: Best-Case Execution Time (C_min)
        period: Task period (T)
        deadline: Relative deadline (D)
        phase: Release phase (Φ), defaults to 0
        jitter: Release jitter (J), defaults to 0
        priority: Task priority (lower value = higher priority)
    """
    task_id: str
    wcet: float
    bcet: float
    period: float
    deadline: float
    phase: float = 0.0
    jitter: float = 0.0
    priority: Optional[int] = None
    
    def __post_init__(self):
        """Validate task parameters."""
        if self.wcet <= 0:
            raise ValueError(f"Task {self.task_id}: WCET must be positive")
        if self.bcet < 0:
            raise ValueError(f"Task {self.task_id}: BCET cannot be negative")
        if self.bcet > self.wcet:
            raise ValueError(f"Task {self.task_id}: BCET cannot exceed WCET")
        if self.period <= 0:
            raise ValueError(f"Task {self.task_id}: Period must be positive")
        if self.deadline <= 0:
            raise ValueError(f"Task {self.task_id}: Deadline must be positive")
        if self.wcet > self.deadline:
            raise ValueError(f"Task {self.task_id}: WCET cannot exceed deadline")
        if self.deadline > self.period:
            raise ValueError(f"Task {self.task_id}: Deadline cannot exceed period")
        if self.phase < 0:
            raise ValueError(f"Task {self.task_id}: Phase must be non-negative")
        if self.jitter < 0:
            raise ValueError(f"Task {self.task_id}: Jitter must be non-negative")
    
    def utilization(self) -> float:
        """
        Calculate task utilization (U_i = C_i / T_i).
        
        Note: Division by zero is prevented by __post_init__ validation
        which ensures period > 0.
        """
        return self.wcet / self.period


def parse_task_set_csv(filepath: str) -> List[Task]:
    """
    Parse a CSV file containing task set information from the real dataset.
    
    Required CSV columns:
    - TaskID: Unique identifier for the task
    - Jitter: Release jitter (J)
    - BCET: Best-Case Execution Time (ignored by this parser)
    - WCET: Worst-Case Execution Time
    - Period: Task period
    - Deadline: Relative deadline
    - PE: Processing element/core assignment (ignored by this parser)
    
    Phase is assumed to be 0.
    Jitter is read from the Jitter column.

    Tasks are assigned priorities using Rate Monotonic
    (shorter period = higher priority).
    
    Args:
        filepath: Path to the CSV file
        
    Returns:
        List of Task objects sorted by priority (highest priority first)
        
    Raises:
        FileNotFoundError: If the CSV file doesn't exist
        ValueError: If the CSV format is invalid or task parameters are invalid
    """
    tasks = []
    
    try:
        with open(filepath, 'r') as csvfile:
            reader = csv.DictReader(csvfile)
            
            # Validate required columns
            fieldnames = set(reader.fieldnames or [])
            task_id_column = 'TaskID' if 'TaskID' in fieldnames else 'Name' if 'Name' in fieldnames else None
            required_columns = {'Jitter', 'BCET', 'WCET', 'Period', 'Deadline', 'PE'}
            if task_id_column is None or not required_columns.issubset(fieldnames):
                raise ValueError(
                    f"CSV must contain columns: {required_columns | {'TaskID or Name'}}. "
                    f"Found: {reader.fieldnames}"
                )
            
            for row_num, row in enumerate(reader, start=2):  # Start at 2 (1 is header)
                try:
                    task = Task(
                        task_id=row[task_id_column].strip(),
                        wcet=float(row['WCET']),
                        bcet=float(row['BCET']),
                        period=float(row['Period']),
                        deadline=float(row['Deadline']),
                        phase=0.0,
                        jitter=float(row['Jitter'])
                    )
                    tasks.append(task)
                except (ValueError, KeyError) as e:
                    raise ValueError(f"Error in row {row_num}: {e}")
    
    except FileNotFoundError:
        raise FileNotFoundError(f"CSV file not found: {filepath}")
    
    # Sort tasks by period (Rate Monotonic priority assignment)
    tasks.sort(key=lambda t: t.period)
    
    # Assign priorities (1 = highest priority)
    for idx, task in enumerate(tasks, start=1):
        task.priority = idx
    
    return tasks


def calculate_total_utilization(tasks: List[Task]) -> float:
    """
    Calculate the total system utilization.
    
    Args:
        tasks: List of Task objects
        
    Returns:
        Total utilization (sum of all task utilizations)
    """
    return sum(task.utilization() for task in tasks)


def calculate_hyperperiod(tasks: List[Task]) -> int:
    """
    Calculate the hyperperiod (LCM of all periods).
    The hyperperiod is the time after which the task schedule repeats.
    """
    def gcd(a: int, b: int) -> int:
        while b:
            a, b = b, a % b
        return a
    
    def lcm(a: int, b: int) -> int:
        if a == 0 or b == 0:
            return 0
        return abs(a * b) // gcd(a, b)
    
    if not tasks:
        return 0
    
    result = int(tasks[0].period)
    for task in tasks[1:]:
        result = lcm(result, int(task.period))
        # Prevent overflow for very large hyperperiods
        if result > 1e9:
            return int(1e9)
    
    return result


def print_task_set(tasks: List[Task]) -> None:
    """
    Print task set information in a formatted table.
    
    Args:
        tasks: List of Task objects
    """
    if not tasks:
        print("No tasks to display")
        return
    
    print("\nTask Set Information:")
    print("-" * 95)
    print(f"{'TaskID':<10} {'Priority':<10} {'BCET':<10} {'WCET':<10} {'Period':<12} {'Deadline':<12} {'Utilization':<12}")
    print("-" * 95)
    
    for task in tasks:
        print(f"{task.task_id:<10} {task.priority:<10} {task.bcet:<10.2f} {task.wcet:<10.2f} "
              f"{task.period:<12.2f} {task.deadline:<12.2f} {task.utilization():<12.4f}")
    
    print("-" * 95)
    print(f"Total Utilization: {calculate_total_utilization(tasks):.4f}")
    print()
