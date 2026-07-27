<div align="center">

# ⏱️ Real-Time Systems — Mini Projects

**Schedulability analysis, discrete-event simulation, and empirical validation
for real-time systems — from a single CPU core to a Time-Sensitive Network.**

*DTU 02225 — Real-Time Systems*

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Tests](https://img.shields.io/badge/unit%20tests-14%20passing-2ea44f)](#-testing)
[![Task sets](https://img.shields.io/badge/task%20sets-3800%2B-blue)](#-datasets)
[![License](https://img.shields.io/badge/license-academic-lightgrey)](#-license)

</div>

---

## 📖 Table of Contents

- [What's inside](#-whats-inside)
- [Repository layout](#-repository-layout)
- [Quick start](#-quick-start)
- [Mini Project 1 — DM vs EDF on a uniprocessor](#-mini-project-1--dm-vs-edf-on-a-uniprocessor)
  - [The theory it implements](#the-theory-it-implements)
  - [Command reference](#command-reference)
  - [Example run](#example-run)
  - [CSV task-set format](#csv-task-set-format)
  - [Batch experiments & report pipeline](#batch-experiments--report-pipeline)
- [Mini Project 2 — SP vs CBS in a TSN network](#-mini-project-2--sp-vs-cbs-in-a-tsn-network)
  - [How the pipeline fits together](#how-the-pipeline-fits-together)
  - [Command reference](#command-reference-1)
  - [Switch configuration](#switch-configuration)
  - [Output columns](#output-columns)
  - [Reproducing the paper figures](#reproducing-the-paper-figures)
- [Results at a glance](#-results-at-a-glance)
- [Testing](#-testing)
- [Known gaps & gotchas](#-known-gaps--gotchas)
- [References](#-references)

---

## 🧭 What's inside

Two self-contained mini projects. Both follow the same scientific pattern: **derive an
analytical bound → simulate the real system → check that the bound is safe and measure
how pessimistic it is.**

| | Mini Project 1 | Mini Project 2 |
| :-- | :-- | :-- |
| **Domain** | Single-core CPU scheduling | Time-Sensitive Networking (IEEE 802.1) |
| **Contenders** | **DM** (fixed priority) vs **EDF** (dynamic priority) | **SP** (Strict Priority) vs **CBS** (Credit-Based Shaper) |
| **Analysis** | Response Time Analysis (RTA) · Processor Demand Criterion (PDC) | Fixed-point SP WCRT · CBS single-link WCRT bound |
| **Simulation** | Discrete-event scheduler with jitter, BCET–WCET variability, context-switch overhead | End-to-end, path-aware network simulator with per-port queues and credit dynamics |
| **Scale** | 3,801 task sets across 5 families | 3 teacher cases + 3 load levels + 38 generated paper cases |
| **Folder** | [`-02225_mini_project_1-main/`](-02225_mini_project_1-main/) | [`02225_mini_project_2-main/`](02225_mini_project_2-main/) |

---

## 🗂 Repository layout

```text
real-time-systems-mini-project/
│
├── -02225_mini_project_1-main/        ← MP1: uniprocessor DM vs EDF
│   ├── main.py                        CLI entry point (analysis + simulation)
│   ├── task_set_parser.py             CSV → Task objects, hyperperiod, utilization
│   ├── dm_scheduler.py                DM priority assignment + jitter-aware RTA
│   ├── edf_scheduler.py               PDC / dbf(L), L*, exact EDF WCRT generator
│   ├── simulator.py                   Discrete-event engine (releases, preemption, misses)
│   ├── visualizer.py                  Text-based Gantt chart of a simulation trace
│   ├── scheduler_comparison.py        Side-by-side DM/EDF verdicts
│   ├── generate_batch_results.py      Sweep thousands of task sets → CSV
│   ├── dm_experiments.py              The four report experiments (tests 1–5)
│   ├── generate_report.py             Summary CSVs + matplotlib figures
│   ├── dm_edf_generator.py            Generator for DM-hostile task sets
│   ├── batch_preemption_experiment.py Buttazzo-style preemption-count study
│   ├── success_rate_analysis.py       Schedulability success-rate curves
│   ├── run_all_tasksets.sh            Bash driver over a task-set tree
│   ├── tests/                         14 unit tests (RTA + PDC)
│   ├── task-sets/                     automotive · uunifast · uniform · util-sweep
│   ├── task-sets-high-util/           600 constrained-deadline stress sets
│   ├── edf-test-cases-results/        EDF validation CSVs
│   └── report/{output,figures}/       Generated CSVs and PNGs
│
└── 02225_mini_project_2-main/         ← MP2: TSN SP vs CBS
    ├── tsn_models.py                  Stream, Link, Switch, EndSystem, Topology
    ├── wcrt.py                        Analytical WCRT (SP fixed point + CBS bound)
    ├── cbs.py                         Credit-Based Shaper credit model
    ├── sp.py                          Standalone SP analysis directly on streams.json
    ├── switch_config.json             PCP → queue mapping + CBS slopes
    ├── infra/
    │   ├── adapters.py                Generator JSON → internal models & routes
    │   ├── network_simulator.py       Event-driven per-port simulator
    │   └── switch_config.py           Config parsing / PCP resolution
    ├── scripts/
    │   ├── generate_cases.py          Drive the vendored case generator
    │   ├── run_comparisons.py         Run SP + CBS on identical traffic → CSVs
    │   ├── generate_report.py         All figures
    │   ├── save_load_comparison_csvs.sh
    │   └── run_paper_recreation.sh
    ├── recreating-plots-from-paper/   Case builder + 38 generated experiments
    ├── teacher-examples-updated/      test_case_1..3 (streams/topology/routes)
    ├── diff-load-simulation/          low / medium / high load variants
    ├── vendor/tsn-test-cases-main/    Course test-case generator (vendored)
    ├── results/                       comparison.csv · analytical_wcrt.csv
    └── report/figures/                Generated PNGs
```

> [!NOTE]
> The MP1 folder name starts with a hyphen. Shell tools read that as a flag, so always
> prefix it: `cd ./-02225_mini_project_1-main` (or `cd -- -02225_mini_project_1-main`).

---

## 🚀 Quick start

**Prerequisites:** Python **3.10+** (MP2 uses `dataclass(slots=True)` and PEP 604 unions).
The core analysis and simulators are pure standard library — you only need third-party
packages for plotting and batch aggregation.

```bash
git clone https://github.com/Michaela202/real-time-systems-mini-project.git
cd real-time-systems-mini-project

# Optional but recommended
python3 -m venv .venv && source .venv/bin/activate

# Only needed for generate_report.py / plotting / batch aggregation
pip install matplotlib numpy pandas
# Only needed for dm_edf_generator.py
pip install docopt
```

Sixty-second smoke test:

```bash
cd ./-02225_mini_project_1-main
python3 -m unittest discover tests                                    # 14 tests, ~0.1 s
python3 main.py task-sets-high-util/dm-edf-stress-sim/10-task/0.90-util/tasksets/dm-edf-stress-sim_2.csv --brief
```

```bash
cd ../02225_mini_project_2-main
python3 scripts/run_comparisons.py --case-dir teacher-examples-updated/test_case_1
```

---

## 🖥 Mini Project 1 — DM vs EDF on a uniprocessor

A toolkit that answers one question for any periodic task set: **will every job meet its
deadline?** — first by proof, then by experiment.

### The theory it implements

#### Deadline Monotonic — exact Response Time Analysis

Priorities are assigned by relative deadline (shortest deadline wins). The worst-case
response time is the fixed point of

$$w_i^{(k+1)} = C_i + \sum_{j \in hp(i)} \left\lceil \frac{w_i^{(k)} + J_j}{T_j} \right\rceil C_j$$

$$R_i = w_i + J_i$$

Iteration starts at $w_i^{(0)} = C_i$ and stops on convergence, on
$R_i > D_i$ (unschedulable), or after 1000 iterations. The jitter terms
$J_j, J_i$ are only included with `--use-jitter`
(Buttazzo §4.5.2).

*Implemented in [`dm_scheduler.py`](-02225_mini_project_1-main/dm_scheduler.py).*

#### EDF — Processor Demand Criterion

EDF with constrained deadlines ($D_i \le T_i$) is schedulable **iff** the processor
demand never exceeds the interval length:

$$\forall L:\quad dbf(L) = \sum_i \left\lfloor \frac{L + T_i - D_i}{T_i} \right\rfloor C_i \le L$$

Only deadline points need checking, and only up to

$$L^{\ast} = \frac{\sum_i (T_i - D_i)\,U_i}{1 - U}$$

capped by the hyperperiod ($U = 1$ falls back to the hyperperiod directly).
An independent synchronous-schedule generator produces **exact** EDF WCRTs without
touching the simulator — a genuinely independent cross-check.

*Implemented in [`edf_scheduler.py`](-02225_mini_project_1-main/edf_scheduler.py).*

#### Simulation

The **simulator** ([`simulator.py`](-02225_mini_project_1-main/simulator.py)) is a separate
event-driven engine that models job releases, preemption, completion, per-job execution
sampled from $[BCET, WCET]$, release jitter, and optional context-switch overhead. Every
run is verified against the analytical bound: observed $R_{obs}$ must never exceed the
computed $WCRT$ — if it does, something is wrong with the maths.

### Command reference

| Goal | Command |
| :-- | :-- |
| Analyze one task set (DM + EDF) | `python3 main.py <csv>` |
| One scheduler only | `python3 main.py <csv> --scheduler dm` (or `edf`) |
| Summary verdict only | `python3 main.py <csv> --brief` |
| Add simulation | `python3 main.py <csv> --simulate` |
| Monte-Carlo over execution variability | `python3 main.py <csv> --simulate --iterations 50` |
| Jitter-aware analysis + simulation | `python3 main.py <csv> --simulate --use-jitter` |
| Stress mode (force WCET + max jitter) | `python3 main.py <csv> --simulate --stress` |
| Context-switch overhead | `python3 main.py <csv> --simulate --overhead 0.5` |
| Text Gantt chart | `python3 main.py <csv> --simulate --plot` |
| Custom horizon | `python3 main.py <csv> --simulate --duration 100000` |
| Early stop on stable WCRT | `python3 main.py <csv> --simulate --stop-on-stable-wcrt` |
| Walk a whole directory tree | `./run_all_tasksets.sh --path task-sets --brief` |
| Unit tests | `python3 -m unittest discover tests` |

Simulation defaults to **one hyperperiod, capped at 100,000 time units**; if the cap
truncates the hyperperiod the tool prints a loud warning that $R_{obs}$ may understate the
true worst case.

### Example run

```console
$ python3 main.py task-sets-high-util/dm-edf-stress-sim/10-task/0.90-util/tasksets/dm-edf-stress-sim_2.csv --brief

Loading task set from: .../dm-edf-stress-sim_2.csv
Number of tasks: 10

==========================================================================================
REAL-TIME TASK SET SCHEDULABILITY ANALYSIS
==========================================================================================

Task Set Information:
  Number of tasks: 10
  Total utilization: 0.9232

Task Details:
TaskID     WCET       Period       Deadline     Utilization
------------------------------------------------------------------------------------------
0          1.00       10.00        7.00         0.1000
1          1.00       10.00        8.00         0.1000
2          1.00       10.00        6.00         0.1000
...
6          13.00      40.00        25.00        0.3250

==========================================================================================
SCHEDULER COMPARISON SUMMARY
==========================================================================================
Number of tasks: 10
Total Utilization: 0.9232
Liu & Layland Bound (DM/RM): 0.7177
EDF Utilization: 0.9232 / 1.0000 (92.32% of theoretical maximum)
------------------------------------------------------------------------------------------
DM (Deadline Monotonic):     ✗ NOT SCHEDULABLE
EDF (Earliest Deadline First): ✓ SCHEDULABLE
------------------------------------------------------------------------------------------
Result: EDF succeeds where DM fails (EDF is more efficient).
==========================================================================================
```

That gap is the whole point of the [`task-sets-high-util/`](-02225_mini_project_1-main/task-sets-high-util/)
dataset: constrained deadlines ($D < T$) at high utilization, precisely where a fixed-priority
order runs out of room and EDF's optimality still holds.

### CSV task-set format

```csv
TaskID,Jitter,BCET,WCET,Period,Deadline,PE
0,0,43,432,10000,10000,0
1,0,0,5,10000,10000,0
```

| Column | Symbol | Meaning |
| :-- | :-- | :-- |
| `TaskID` | $\tau_i$ | Task identifier |
| `Jitter` | $J_i$ | Maximum release jitter (only used with `--use-jitter`) |
| `BCET` | $C_i^{best}$ | Best-case execution time — lower bound for simulated variability |
| `WCET` | $C_i$ | Worst-case execution time — the value all analysis uses |
| `Period` | $T_i$ | Activation period |
| `Deadline` | $D_i$ | Relative deadline (constrained: $D_i \le T_i$) |
| `PE` | — | Processing element; always `0`, ignored (single-core) |

### Batch experiments & report pipeline

```bash
# 1. Sweep a dataset family (writes report/output/*.csv)
python3 generate_batch_results.py --tasksets-root task-sets/automotive-utilDist
python3 generate_batch_results.py --tasksets-root task-sets/uunifast-utilDist

# 2. Build summary CSVs + figures (writes report/output and report/figures)
python3 generate_report.py

# 3. The four report experiments
python3 dm_experiments.py
```

Useful `generate_batch_results.py` flags:

| Flag | Effect |
| :-- | :-- |
| `--max-tasksets-per-util` | Cap the sample size per utilization bin |
| `--sim-max-duration` | Ceiling on simulated time per task set |
| `--sim-jobs-per-task` | Alternative horizon expressed in jobs |
| `--use-jitter` | Jitter-aware analysis and simulation |
| `--stress-test` | Force WCET and maximum jitter for every job |
| `--filter-out-overutilized-tasksets` | Skip sets with $U > 1$ *(default: on)* |
| `--no-filter-out-overutilized-tasksets` | Keep them in the batch |

**Generated artefacts** — [`report/output/`](-02225_mini_project_1-main/report/output/):

| File | Contents |
| :-- | :-- |
| `batch_taskset_results.csv` | One row per task set: analytic + simulated verdicts, misses, preemption counts, $U$, Liu–Layland bound |
| `batch_taskset_responses.csv` | One row per simulated job (response times) |
| `conservatism_dm_points.csv` | Analytic $WCRT$ vs simulated $R_{obs}$ — the pessimism scatter |
| `preemption_summary_by_{task_count,utilization}.csv` | Buttazzo-style preemption comparison |
| `dm_test1_validation.csv` … `dm_test5_exec_time_variability.csv` | The report experiments (plus `*_random_phases.csv` variants) |

**Figures** — [`report/figures/`](-02225_mini_project_1-main/report/figures/):
`schedulability_success.png` · `schedulability_success_high_utl.png` ·
`edf_vs_dm_preemptions_vs_{task_count,utilization}.png` ·
`edf_vs_dm_deadline_misses_vs_{task_count,utilization}.png`

---

## 🌐 Mini Project 2 — SP vs CBS in a TSN network

Same question, harder system: **can every Ethernet frame reach its destination before its
deadline?** Streams are classified by PCP, forwarded hop by hop through switch output
ports, and shaped either by strict priority or by IEEE 802.1Qav credit-based shaping.

### How the pipeline fits together

```mermaid
flowchart LR
    A["streams.json<br/>topology.json<br/>routes.json"] --> B["infra/adapters.py<br/>JSON → models"]
    C["switch_config.json<br/>PCP → queue, CBS slopes"] --> D
    B --> D["scripts/run_comparisons.py"]
    D --> E["Analytical WCRT<br/>wcrt.py · cbs.py"]
    D --> F["Simulation<br/>infra/network_simulator.py"]
    E --> G["analytical_wcrt.csv"]
    E --> H["comparison.csv"]
    F --> H
    H --> I["scripts/generate_report.py<br/>→ report/figures/*.png"]
```

**The two bounds** ([`wcrt.py`](02225_mini_project_2-main/wcrt.py)):

- **Strict Priority** — a fixed-point iteration, structurally the same as CPU RTA, with
  non-preemptive blocking $B_i$ from a lower-priority frame already in transmission:

  $$R_i = C_i + B_i + \sum_{j \in hp(i)} \left\lceil \frac{R_i}{T_j} \right\rceil C_j$$

- **CBS** — a single-link bound assembled from four terms:
  same-priority interference (scaled by $1 + |sendSlope| / idleSlope$), higher-priority
  interference from Class A credit drain, lower-priority blocking, and the frame's own
  transmission time $C_i = 8 \cdot \text{size} / \text{bandwidth}$.

Both are compared against a simulator that maintains real per-port queues and updates CBS
credit on every event ([`cbs.py`](02225_mini_project_2-main/cbs.py): credit accrues at
`idleSlope` while frames wait, drains at `sendSlope` while transmitting, and resets to zero
when the queue empties with positive credit).

The runner is **path-aware**: it reads *every* path in `routes.json`, computes analytical
WCRT per path and takes the maximum, and sends one simulated copy per path — so redundant
routing is handled correctly.

### Command reference

```bash
# Generate cases with the vendored course generator
python3 scripts/generate_cases.py --config path/to/gen_config.json

# Run SP + CBS on one case (end-to-end, all paths)
python3 scripts/run_comparisons.py --case-dir teacher-examples-updated/test_case_1

# Compare low / medium / high traffic load
bash scripts/save_load_comparison_csvs.sh

# Build every figure
python3 scripts/generate_report.py
```

| Flag | Purpose |
| :-- | :-- |
| `--case-dir` | **Required.** Directory holding `streams.json`, `topology.json`, `routes.json` |
| `--switch-config` | Path to the switch config (default `switch_config.json`) |
| `--output-dir` | Where CSVs land (default `results/`) |
| `--multicast-mode {min,expand}` | How multi-destination streams are handled |
| `--hyperperiod-multiplier N` | Extend simulated time by N× the hyperperiod |
| `--mtu-bytes N` | MTU used for lower-priority blocking (`0` = use observed frame sizes only) |
| `--wcrt-include-propagation` | Include link propagation in `analytical_wcrt.csv` (internal maths always includes it) |
| `--cbs-slope-mode {config,utilization}` | `config`: fixed slopes from JSON. `utilization`: derive each class's idle slope from actual per-link load, $sendSlope = idleSlope - bandwidth$. Affects the **formula only** — simulation always uses the configured slopes |
| `--verbose` | Enable logging |

### Switch configuration

All queue and shaper parameters live in
[`switch_config.json`](02225_mini_project_2-main/switch_config.json) — never hardcoded in
the maths or the simulator (see
[`API_CONTRACT.md`](02225_mini_project_2-main/API_CONTRACT.md)):

```json
{
  "total_queues": 8,
  "queue_assignments": [
    { "queue_index": 7, "shaper_type": "CBS", "PCP_list": [2],
      "params": "idle_slope_percent=50; send_slope_percent=50" },
    { "queue_index": 6, "shaper_type": "CBS", "PCP_list": [1],
      "params": "idle_slope_percent=50; send_slope_percent=50" },
    { "queue_index": 0, "shaper_type": "StrictPriority", "PCP_list": [0] }
  ]
}
```

PCP 2 → Class A (highest), PCP 1 → Class B, PCP 0 → best effort. Internally everything is
**seconds and bytes**; the infrastructure layer does the µs → s conversion at the boundary.

### Output columns

`results/<case>/comparison.csv` — one row per stream:

| Column group | Columns |
| :-- | :-- |
| Identity | `stream_id`, `pcp`, `period_s`, `deadline_s` |
| Analytical | `analytical_sp_s`, `analytical_cbs_s` |
| Simulated | `sim_sp_max_s`, `sim_sp_avg_s`, `sim_cbs_max_s`, `sim_cbs_avg_s` |
| Verdicts | `deadline_miss_sp`, `deadline_miss_cbs`, `sp_safe`, `cbs_safe`, `deadline_met`, `infeasible` |
| Quality of the bound | `pessimism_sp`, `pessimism_cbs`, `max_link_util` |

`analytical_wcrt.csv` is the deliverable-format file: `stream_id, wcrt_us`.

**Figures** — [`report/figures/`](02225_mini_project_2-main/report/figures/):

| Figure | What it shows |
| :-- | :-- |
| `scatter_analysis_vs_sim.png` | Analytical vs simulated delay — every point must sit below $y = x$ |
| `wcrt_validation.png` | CBS bound vs simulated max for Class A/B — simulated bars must be shorter |
| `pessimism.png` | Bound ÷ simulated max, grouped by traffic class |
| `delay_comparison.png` | SP vs CBS simulated max delay per stream |
| `deadline_satisfaction.png` | Streams meeting/missing deadline under each scheduler |
| `utilization_vs_delay.png` | Delay against maximum link utilization |
| `latency_cdf.png` | Latency distribution |
| `per_class_latency_by_load.png` | Class A / Class B / BE across low, medium, high load |
| `deadline_misses_by_load.png` | Misses by traffic class and load level |

### Reproducing the paper figures

```bash
python3 recreating-plots-from-paper/recreate-test-cases-used-in-papers.py   # 38 experiment dirs
bash scripts/run_paper_recreation.sh                                        # → results/paper_reproduction/
python3 scripts/generate_report.py                                          # → report/figures/
```

| Figure | Experiment |
| :-- | :-- |
| `paper_figure6.png` | Increasing high-priority streams ($n_H$: 1 → 20) vs medium-priority delay |
| `paper_figure7.png` | Increasing medium-priority streams ($n_M$: 1 → 50) vs medium-priority delay |
| `paper_figure8.png` | Mixed high + medium priority stress ($n_M$: 1 → 100) |

---

## 📊 Results at a glance

Analytical pass rates over the 600 constrained-deadline stress task sets
(50 sets per cell, generated by [`dm_edf_generator.py`](-02225_mini_project_1-main/dm_edf_generator.py)):

| Bin | Actual $U$ range | DM pass | EDF pass |
| :-- | :-- | --: | --: |
| 5-task / 0.70 | 0.670 – 0.728 | 100 % | 100 % |
| 5-task / 0.80 | 0.771 – 0.830 | 76 % | 96 % |
| 5-task / 0.90 | 0.870 – 0.930 | 22 % | 68 % |
| 10-task / 0.70 | 0.674 – 0.729 | 100 % | 100 % |
| 10-task / 0.80 | 0.770 – 0.828 | 96 % | 100 % |
| 10-task / 0.90 | 0.870 – 0.930 | 24 % | 94 % |
| 15-task / 0.70 | 0.676 – 0.730 | 100 % | 100 % |
| 15-task / 0.80 | 0.772 – 0.829 | 96 % | 100 % |
| 15-task / 0.90 | 0.870 – 0.929 | 42 % | 100 % |
| 20-task / 0.70 | 0.674 – 0.730 | 100 % | 100 % |
| 20-task / 0.80 | 0.771 – 0.828 | 100 % | 100 % |
| 20-task / 0.90 | 0.873 – 0.930 | 30 % | 98 % |

The 0.70 bins are the control: both schedulers cope. At 0.90 the fixed-priority order
collapses while EDF stays near-perfect. EDF's own failures (mostly at $n = 5$) are the
reminder that with $D < T$, $U \le 1$ is **necessary but not sufficient**.

## 🗃 Datasets

| Dataset | Sets | Description |
| :-- | --: | :-- |
| `task-sets/automotive-utilDist/` | 1,001 | Automotive period distribution, 25 tasks, 1 core, `0-jitter` and `10-jitter` variants, $U$ from 0.10 to 1.00 |
| `task-sets/uunifast-utilDist/` | 1,000 | UUniFast utilization distribution with uniform-discrete periods, same 25-task / 1-core layout |
| `task-sets/uniform-u90-1to100/` | 650 | Uniform periods 1–100 at $U = 0.90$, task counts 0 → 24 in steps of 2 |
| `task-sets/util-sweep-10-task/` | 550 | 10-task utilization sweep, $U$ from 0.50 to 1.00 in steps of 0.05 |
| `task-sets-high-util/` | 600 | Constrained-deadline DM-vs-EDF stress sets (see table above) |
| **Total** | **3,801** | |

Layout convention: `<family>/…/<n>-task/<util>-util/tasksets/<name>.csv`, with a
`summary.csv` per utilization bin.

---

## 🧪 Testing

```bash
cd ./-02225_mini_project_1-main
python3 -m unittest discover tests          # 14 tests

python3 -m unittest tests.test_dm_rta       # RTA fixed point, priority order, jitter
python3 -m unittest tests.test_edf_rta      # dbf(L), L*, exact EDF WCRT
```

```console
Ran 14 tests in 0.001s

OK
```

Beyond unit tests, the project self-validates in two ways: every simulated run asserts
$R_{obs} \le WCRT_{analytic}$, and MP2's `sp_safe` / `cbs_safe` columns flag any stream
whose simulated delay exceeds its analytical bound.

---

## ⚠️ Known gaps & gotchas

| Item | Detail |
| :-- | :-- |
| `batch_summary.py` | Referenced by `run_all_tasksets.sh --summary-csv` and by the MP1 sub-README, but not present in the repo. Use `generate_batch_results.py` for batch runs. |
| `dm_edf_generator.py` | Imports `lib.generator_Emberson` (`StaffordRandFixedSum`, `gen_periods`) and `docopt`. The `lib/` package is not vendored — drop in the course task-set generator's `lib/` to regenerate datasets. The generated sets themselves are already committed. |
| MP2 report script | Lives at `scripts/generate_report.py`; the MP2 sub-README shows a bare `python3 generate_report.py` in one place. |
| Plotting dependencies | `matplotlib`, `numpy`, `pandas` are not bundled — install them before running any `generate_report.py`. |
| Leading-hyphen folder | Always write `./-02225_mini_project_1-main`, never the bare name. |
| Simulation horizon | Capped at 100,000 time units by default; below the hyperperiod, observed response times are a lower bound only. |

---

## 📚 References

- G. C. Buttazzo, *Hard Real-Time Computing Systems*, 3rd ed. — RTA (§4.5.2, p. 94), the
  Processor Demand Criterion and $L^{\ast}$ (§4.6.2), and the preemption-count experiment
  reproduced in `batch_preemption_experiment.py`.
- C. L. Liu and J. W. Layland, *Scheduling Algorithms for Multiprogramming in a Hard-Real-Time
  Environment*, JACM 1973 — the $n(2^{1/n} - 1)$ utilization bound reported alongside every analysis.
- K. Tindell, *Response time analysis with release jitter* — the jitter-aware DM formulation.
- IEEE 802.1Qav / 802.1Q — Credit-Based Shaper and PCP-to-queue priority mapping.
- Course test-case generator, vendored under
  [`02225_mini_project_2-main/vendor/tsn-test-cases-main/`](02225_mini_project_2-main/vendor/tsn-test-cases-main/).

## 📄 License

Coursework for DTU 02225 Real-Time Systems. The vendored generator under
`02225_mini_project_2-main/vendor/` keeps its own upstream license.
