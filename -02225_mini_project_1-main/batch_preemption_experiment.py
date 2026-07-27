"""
Batch Preemption Experiment for All 0.9-Util Task Sets

This script:
- Finds all CSV files in 0.90-util/tasksets/ directories
- Parses each file into Task objects
- Runs DM and EDF simulations for each set
- Aggregates and visualizes average preemptions vs. number of tasks
"""

import glob
from pathlib import Path
import numpy as np
import matplotlib.pyplot as plt
from task_set_parser import parse_task_set_csv
from simulator import simulate

# Find all 0.9-util task set CSVs
csv_files = glob.glob(
    "task-sets/automotive-utilDist/*/*/*/*/0.90-util/tasksets/*.csv", recursive=True
)

results = {}

for csv_path in csv_files:
    try:
        tasks = parse_task_set_csv(csv_path)
    except Exception as e:
        print(f"[warn] Skipping {csv_path}: {e}")
        continue
    n = len(tasks)
    if n not in results:
        results[n] = {"dm": [], "edf": []}
    dm_sim = simulate(tasks, duration=1000, algorithm="DM", use_wcet=True, use_jitter=False)
    edf_sim = simulate(tasks, duration=1000, algorithm="EDF", use_wcet=True, use_jitter=False)
    results[n]["dm"].append(dm_sim.preemptions)
    results[n]["edf"].append(edf_sim.preemptions)

# Aggregate and plot (original style)
num_tasks = sorted(results.keys())
print(f"[info] Aggregated results for task counts: {num_tasks}")
avg_dm = [np.mean(results[n]["dm"]) for n in num_tasks]
avg_edf = [np.mean(results[n]["edf"]) for n in num_tasks]

plt.figure(figsize=(6,4))
plt.plot(num_tasks, avg_edf, label="EDF", marker="o", color="black", linewidth=0.8, linestyle="-")
plt.plot(num_tasks, avg_dm, label="DM", marker="x", color="black", linewidth=0.8, linestyle="--")
plt.xlabel("Number of tasks")
plt.ylabel("Average number of preemptions")
plt.title("Preemptions vs Number of Tasks (U=0.9)")
plt.legend(loc="upper left", frameon=True, fontsize=8)
plt.grid(True, linestyle=":", color="0.8")
plt.tight_layout(pad=1.0)
Path("report/figures").mkdir(parents=True, exist_ok=True)
plt.savefig("report/figures/dm_vs_edf_0.9util_batch.png", dpi=300, bbox_inches="tight")
plt.close()
print("[done] Batch preemption plot saved to report/figures/dm_vs_edf_0.9util_batch.png")
