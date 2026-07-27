# Repository Structure

This repo is organized into three layers: infrastructure, scripts, and inputs/outputs.

## Infrastructure
- `infra/adapters.py` — Convert generator JSON into internal models and routes.
- `infra/network_simulator.py` — End-to-end simulator with per-port scheduling.
- `infra/switch_config.py` — Parse `switch_config.json` and resolve PCP mappings.

## Scripts
- `scripts/generate_cases.py` — Run the course test-case generator.
- `scripts/run_comparisons.py` — Run SP + CBS on identical traffic and write CSVs.

## Core Models and Analysis
- `tsn_models.py` — Core data classes and simplified JSON loaders.
- `wcrt.py` — Analytical WCRT helpers (single-link SP/CBS).
- `cbs.py` — Credit-Based Shaper model.

## Inputs and Outputs
- `switch_config.json` — PCP mapping and CBS parameters.
- `vendor/tsn-test-cases-main/` — Course generator and examples (vendored).
- `results/` — Output CSVs from runs (`comparison.csv`, `analytical_wcrt.csv`).

## Path Awareness
The comparison runner is path-aware:
- It reads all paths from `routes.json`.
- Analytical WCRT is computed per path and aggregated as the maximum.
- Simulation sends one copy per path and aggregates the max observed latency.
This supports redundant routes and aligns with the file format specification.

## Common Commands
- Generate cases:
  ```bash
  python3 scripts/generate_cases.py --config path/to/gen_config.json
  ```
- Run comparisons:
  ```bash
  python3 scripts/run_comparisons.py --case-dir vendor/tsn-test-cases-main/examples/test_case_1
  ```
