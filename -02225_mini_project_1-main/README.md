# Batch Preemption Experiment

To run the batch preemption experiment and generate the preemption plot for DM and EDF:

1. **Select the dataset folder** (e.g., automotive or uunifast):
  - For automotive:
    ```shell
    python3 generate_batch_results.py --tasksets-root task-sets/automotive-utilDist
    ```
  - For uunifast:
    ```shell
    python3 generate_batch_results.py --tasksets-root task-sets/uunifast-utilDist-generated
    ```

  The number of runs is determined by the number of CSV files in the selected folder.

2. **Generate the report and plots:**
  ```shell
  python3 generate_report.py
  ```
  This will create summary CSVs and figures in `./report/output` and `./report/figures`.

3. **Run a custom batch experiment script:**
  If you want to run the experiment directly and plot preemptions for a specific folder, edit the path in `batch_preemption_experiment.py`:
  ```python
  csv_files = glob.glob(
     "task-sets/your-folder/**/*.csv",
     recursive=True
  )
  ```
  Then run:
  ```shell
  python3 batch_preemption_experiment.py
  ```

The average is computed over all CSV files in the folder (e.g., 100 runs if there are 100 CSVs). In the original Buttazzo experiment, the average was over 1000 runs.
# Real-Time Scheduling Analysis & Simulator Tool

A comprehensive toolkit for analyzing and simulating real-time task sets under **Deadline Monotonic (DM)** and **Earliest Deadline First (EDF)** scheduling policies. This tool provides both formal analytical verification and empirical discrete-event simulation.

## 🚀 Key Features

- **Multi-Algorithm Analysis**:
  - **DM Scheduler**: Fixed-priority scheduling using iterative **Response Time Analysis (RTA)**.
  - **EDF Scheduler**: Dynamic priority scheduling using the **Processor Demand Criterion (PDC)**.
- **High-Fidelity Simulator**:
  - Discrete-event engine modeling preemption, task releases, and completion.
  - Support for **Execution Variability**: Models $C_{act} \in [BCET, WCET]$.
  - Support for **Release Jitter**: Models $J_i$ offsets from nominal release times.
  - Support for **Context Switch Overhead**: Configurable time cost per task switch.
- **Batch Processing**: Recursively process thousands of task sets and generate summary reports.
- **Visualization**: Text-based Gantt charts to inspect scheduling decisions and preemption.
- **Verification**: Automatically compares analytical $WCRT$ against simulated $R_{obs}$.

## ⚡ Quick Commands Reference

| Goal | Command |
| :--- | :--- |
| **Analyze CSV** | `python3 main.py <path_to_csv>` |
| **Run Simulation** | `python3 main.py <csv> --simulate` |
| **Gantt Chart** | `python3 main.py <csv> --simulate --plot` |
| **Stress Test** | `python3 main.py <csv> --simulate --stress` |
| **Batch Run** | `python3 batch_summary.py --path <dir>` |
| **Run Tests** | `python3 -m unittest discover tests` |

## 📦 Prerequisites

- **Python 3.8+**



## 🛠️ Usage Guide

### 1. Single Task Set Analysis
Analyze a specific CSV task set with both analytical tests and simulation:

```bash
# Basic analysis (analytical only)
python3 main.py task-sets/path/to/taskset.csv

# Analysis + Simulation (10 iterations)
python3 main.py task-sets/path/to/taskset.csv --simulate --iterations 10

# Include Release Jitter in both analysis and simulation
python3 main.py task-sets/path/to/taskset.csv --simulate --use-jitter
```

### 2. Batch Processing
Process all task sets in a directory (e.g., the Automotive or Uunifast datasets) and generate a CSV summary:

```bash
# Process all CSVs in a folder and its subfolders
python3 batch_summary.py --path task-sets/automotive-utilDist --out results.csv

# Run batch analysis with simulation enabled (slower but more detailed)
python3 batch_summary.py --path task-sets/automotive-utilDist --use-jitter
```

### 3. Advanced Simulation Options
Fine-tune the simulation behavior for different scenarios:

```bash
# Add context switch overhead (e.g., 0.5 time units per switch)
python3 main.py <csv_path> --simulate --overhead 0.5

# Stress Test: Force WCET and Maximum Jitter for every job
python3 main.py <csv_path> --simulate --stress

# Visualization: Plot a text-based Gantt chart of the simulation trace
python3 main.py <csv_path> --simulate --plot
```

---

## 📊 Data Format (CSV)

The tool expects task sets in the following format:

| TaskID | Jitter | BCET | WCET | Period | Deadline | PE |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| T1 | 0 | 100 | 1000 | 5000 | 5000 | 0 |

- **WCET**: Worst-Case Execution Time (used for analysis).
- **BCET**: Best-Case Execution Time (used as lower bound for simulation variability).
- **Jitter**: Maximum release jitter $J_i$.
- **Deadline**: Relative deadline $D_i$ (must be $\le$ Period).

---

## 🧪 Testing

Run the comprehensive unit test suite to verify the RTA and PDC engines:

```bash
# Run all tests
python3 -m unittest discover tests

# Run specific tests
python3 -m unittest tests/test_dm_rta.py
python3 -m unittest tests/test_edf_rta.py
```

Schedulable if `dbf(L) ≤ L` for all deadline points up to hyperperiod.

## Running tasksets and generating report
### Running specific tasksets
To run all tasksets located in specific directory the following `--taksets-root` param can be used:

- automotive
```shell
python3 generate_batch_results.py --tasksets-root task-sets/automotive-utilDist
```

- uunifast
```shell
python3 generate_batch_results.py --tasksets-root task-sets/uunifast-utilDist
```

This script writes the results to the `./report/output` directory which is then used to generate the report

### Other params of generate_batch_results.py
- `--max-tasksets-per-util`
- `--sim-max-duration`
- `--sim-jobs-per-task`
- `--use-jitter`
- `--stress-test`
- `--filter-out-overutilized-tasksets` (default: enabled) — skip task sets whose computed utilization > 1.0 when scanning the dataset.
- `--no-filter-out-overutilized-tasksets` — disable the filter and include over-utilized task sets in the batch.

### Generating report
The following script generates report assets and puts them into `./report/figures` and `./report/output`
```shell
python3 generate_report.py
```

Please check out the `generate_batch_results.py` files to see all the options available

### Additional outputs
When a batch is executed, the runner generates several CSV files under `report/output` including:

- `batch_taskset_results.csv` — per-taskset aggregated results used for summaries.
- `conservatism_dm_points.csv` — analytic vs simulated conservatism points for DM.
- `batch_taskset_responses.csv` — per-job response-time rows (one row per simulated job).

## DM Experiments (Report Tables)
Generate the four DM experiments (deterministic validation, unschedulable case, pessimism, DM vs EDF comparison):
```shell
python3 dm_experiments.py
```
Outputs are written to `report/output/`:
- `dm_test1_validation.csv`
- `dm_test2_unschedulable.csv`
- `dm_test3_pessimism.csv`
- `dm_test4_dm_vs_edf.csv`
- `dm_test5_exec_time_variability.csv`
- `dm_test3b_pessimism_random_phases.csv`
- `dm_test4b_dm_vs_edf_random_phases.csv`
