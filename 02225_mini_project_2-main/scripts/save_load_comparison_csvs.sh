#!/usr/bin/env bash
# Generate load_comparison CSVs from three test cases:
#   low    → diff-load-simulation/low-load/test_case_1    (30 streams)
#   medium → diff-load-simulation/medium-load/test_case_1 (80 streams)
#   high   → diff-load-simulation/high-load/test_case_1   (160 streams)
#
# Usage:  bash scripts/save_load_comparison_csvs.sh

set -e
cd "$(dirname "$0")/.."

mkdir -p results/load_comparison results/_tmp_low results/_tmp_medium results/_tmp_high

python3 scripts/run_comparisons.py \
    --case-dir diff-load-simulation/low-load/test_case_1 \
    --output-dir results/_tmp_low

python3 scripts/run_comparisons.py \
    --case-dir diff-load-simulation/medium-load/test_case_1 \
    --output-dir results/_tmp_medium

python3 scripts/run_comparisons.py \
    --case-dir diff-load-simulation/high-load/test_case_1 \
    --output-dir results/_tmp_high

cp results/_tmp_low/test_case_1/comparison.csv    results/load_comparison/low_load.csv
cp results/_tmp_medium/test_case_1/comparison.csv results/load_comparison/medium_load.csv
cp results/_tmp_high/test_case_1/comparison.csv   results/load_comparison/high_load.csv

rm -rf results/_tmp_low results/_tmp_medium results/_tmp_high

echo "Saved:"
echo "  results/load_comparison/low_load.csv"
echo "  results/load_comparison/medium_load.csv"
echo "  results/load_comparison/high_load.csv"
