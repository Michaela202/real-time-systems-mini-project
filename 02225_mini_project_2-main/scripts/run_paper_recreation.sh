#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

CASES_DIR="$ROOT_DIR/recreating-plots-from-paper/generated_cases"
RESULTS_DIR="$ROOT_DIR/results/paper_reproduction"

RUN_SCRIPT="$ROOT_DIR/scripts/run_comparisons.py"
SWITCH_CFG="$ROOT_DIR/switch_config.json"

mkdir -p "$RESULTS_DIR"

echo "========================================="
echo "Generating comparison.csv for all figures"
echo "========================================="

find "$CASES_DIR" -mindepth 2 -maxdepth 2 -type d | sort | while read -r CASE_DIR; do

    FIGURE_NAME="$(basename "$(dirname "$CASE_DIR")")"
    CASE_NAME="$(basename "$CASE_DIR")"

    OUTPUT_DIR="$RESULTS_DIR/$FIGURE_NAME"

    mkdir -p "$OUTPUT_DIR"

    echo
    echo "=== Figure: $FIGURE_NAME | Case: $CASE_NAME ==="

    python3 "$RUN_SCRIPT" \
        --case-dir "$CASE_DIR" \
        --switch-config "$SWITCH_CFG" \
        --output-dir "$OUTPUT_DIR"

done

echo
echo "========================================="
echo "All comparison CSVs generated successfully"
echo "Results stored in:"
echo "$RESULTS_DIR"
echo "========================================="