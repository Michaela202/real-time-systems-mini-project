# 02225_mini_project_2

Infrastructure and comparison tooling for a TSN WCRT project (SP vs CBS).

## Structure (current)

- `infra/` — Core infrastructure (adapters, network simulator, switch config parser)
- `scripts/` — CLI entrypoints (generate cases, run comparisons)
- `vendor/tsn-test-cases-main/` — Course test‑case generator (vendored)
- `results/` — Output CSVs from runs
- `switch_config.json` — PCP→queue mapping and CBS parameters
- `wcrt.py` — Analytical WCRT helpers (single‑link SP/CBS)
- `cbs.py` — Credit‑Based Shaper model
- `tsn_models.py` — Core data classes and simplified JSON loaders

See `STRUCTURE.md` for a detailed breakdown.

## Python version

Use Python 3.10+.

## Generator + Comparison Workflow

Generate cases using the course generator (from `vendor/tsn-test-cases-main`):

```bash
python3 scripts/generate_cases.py --config path/to/gen_config.json
```

Run SP vs CBS comparisons for a test case (end‑to‑end, path‑aware):

```bash
python3 scripts/run_comparisons.py --case-dir vendor/tsn-test-cases-main/examples/test_case_1
```

Outputs are written to `results/<case-name>/comparison.csv` and `results/<case-name>/analytical_wcrt.csv`.

Notes:
- The comparison runner is path‑aware: it evaluates all paths in `routes.json` and uses the maximum WCRT/latency.
- Propagation delay is included in internal calculations, but `analytical_wcrt.csv` excludes it by default (use `--wcrt-include-propagation` to include).

## Common CLI flags

- `--multicast-mode {min|expand}`: how to handle multi‑destination streams.
- `--hyperperiod-multiplier N`: extend simulation time by N× hyperperiod.
- `--mtu-bytes N`: optional MTU for LPI (0 = use observed lower‑priority sizes only).
- `--wcrt-include-propagation`: include link propagation in `analytical_wcrt.csv`.
- `--cbs-slope-mode {config|utilization}`: how CBS idle/send slopes are set for the **analytical formula** (the simulation always uses the fixed config slopes).
  - `config` (default): both AVB classes use the fixed `idle_slope_percent` / `send_slope_percent` from `switch_config.json`.
  - `utilization`: each class's idle slope is derived from its actual per‑link traffic load (`Σ size×8/period` for streams of that class on that port), with `send_slope = idle_slope − bandwidth`. 
- `--verbose`: enable logging.

## Load Comparison Workflow

To compare SP vs CBS across low, medium, and high traffic loads, use the helper script:

```bash
bash scripts/save_load_comparison_csvs.sh
```

This runs `run_comparisons.py` on three pre-configured test cases (one per load level) and saves the results to:

```
results/load_comparison/low_load.csv
results/load_comparison/medium_load.csv
results/load_comparison/high_load.csv
```

The three test cases should share the same network topology, only the stream sets differ. Edit the paths inside `save_load_comparison_csvs.sh` to point at your chosen test case directories. 

## Report Generation

Once the load comparison CSVs exist, generate all figures with:

```bash
python3 generate_report.py
```

Figures are written to `report/figures/`. The script produces two groups of plots:

**Single test-case plots** (uses `results/test_case_1/comparison.csv`, can be changed programatically):
- `scatter_analysis_vs_sim.png` — analytical vs simulated delay scatter; all points should lie below the y = x line confirming the bounds are conservative.
- `pessimism.png` — ratio of analytical bound to simulated max per stream, grouped by traffic class.
- `delay_comparison.png` — SP vs CBS simulated max delay per stream with class boundaries marked.
- `deadline_satisfaction.png` — stacked bar showing how many streams met or missed their deadline under each scheduler.
- `utilization_vs_delay.png` — scatter of simulated delay against max link utilization.
- `wcrt_validation.png` — bars of analytical CBS WCRT bound vs simulated max delay for Class A and B streams, simulated bars should always be shorter, confirming the bounds are conservative.

**Multi-load plots** (uses `results/load_comparison/*.csv`; skipped if files are missing):
- `per_class_latency_by_load.png` — three subplots (Class A / Class B / BE), each showing SP vs CBS average max delay at low, medium, and high load. 
- `deadline_misses_by_load.png` — grouped bar chart of streams with at least one simulation deadline miss, broken down by traffic class and load level.

### Paper Figure Recreation Pipeline

This project includes a pipeline for recreating the paper evaluation figures comparing Strict Priority (SP) and Credit-Based Shaping (CBS).

#### Pipeline

```text
recreate-test-cases-used-in-papers.py
            ↓
run_paper_recreation.sh
            ↓
generate_report.py
```

---

#### 1. Generate Test Cases

```bash
python3 recreating-plots-from-paper/recreate-test-cases-used-in-papers.py
```

Generates experiment configurations under:

```text
recreating-plots-from-paper/generated_cases/
```

---

#### 2. Run Simulations + Analysis

```bash
bash scripts/run_paper_recreation.sh
```

This script:

- Iterates over all generated experiments
- Runs `scripts/run_comparisons.py`
- Produces:
  - `comparison.csv`
  - `analytical_wcrt.csv`

Outputs are saved to:

```text
results/paper_reproduction/
```

---

#### 3. Generate Figures

```bash
python3 scripts/generate_report.py
```

Generated figures are written to:

```text
report/figures/
```

---

#### Recreated Paper Figures

| Figure | Description |
|---|---|
| `paper_figure6.png` | Impact of increasing high-priority streams (`n_H`) on medium-priority delay |
| `paper_figure7.png` | Impact of increasing medium-priority streams (`n_M`) on medium-priority delay |
| `paper_figure8.png` | Mixed high + medium priority stress scenario |

---

#### Full Workflow

```bash
python3 recreating-plots-from-paper/recreate-test-cases-used-in-papers.py

bash scripts/run_paper_recreation.sh

python3 scripts/generate_report.py
```