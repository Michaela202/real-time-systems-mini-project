#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

usage() {
  cat <<EOF
Usage: $(basename "$0") [options]

Options:
  --scheduler <dm|edf|both>   Scheduler to run (default: both)
  --brief                     Summary-only output
  --use-jitter                Enable jitter-aware DM RTA
  --simulate                  Run simulation in addition to analysis
  --duration <n>              Simulation duration (time units)
  --path <dir>                Root directory to search for CSVs (default: task-sets)
  --summary-csv <file>        Write summary CSV report (no per-file logs)

Examples:
  $(basename "$0")
  $(basename "$0") --scheduler dm --brief
  $(basename "$0") --use-jitter --simulate --duration 10000
  $(basename "$0") --summary-csv batch_summary.csv
EOF
}

SCHEDULER="both"
BRIEF=""
USE_JITTER=""
SIMULATE=""
DURATION=""
SEARCH_DIR="$ROOT_DIR/task-sets"
SUMMARY_CSV=""

while [[ $# -gt 0 ]]; do
  case "$1" in
    --scheduler)
      SCHEDULER="${2:-}"
      shift 2
      ;;
    --brief)
      BRIEF="--brief"
      shift
      ;;
    --use-jitter)
      USE_JITTER="--use-jitter"
      shift
      ;;
    --simulate)
      SIMULATE="--simulate"
      shift
      ;;
    --duration)
      DURATION="--duration ${2:-}"
      shift 2
      ;;
    --path)
      SEARCH_DIR="${2:-}"
      shift 2
      ;;
    --summary-csv)
      SUMMARY_CSV="${2:-}"
      shift 2
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown option: $1"
      usage
      exit 1
      ;;
  esac
done

if [[ ! -d "$SEARCH_DIR" ]]; then
  echo "Directory not found: $SEARCH_DIR"
  exit 1
fi

if [[ -n "$SUMMARY_CSV" ]]; then
  python3 "$ROOT_DIR/batch_summary.py" \
    --path "$SEARCH_DIR" \
    --scheduler "$SCHEDULER" \
    $USE_JITTER \
    --out "$SUMMARY_CSV"
  exit 0
fi

echo "Searching for CSVs under: $SEARCH_DIR"
echo "Scheduler: $SCHEDULER"
[[ -n "$BRIEF" ]] && echo "Brief: enabled"
[[ -n "$USE_JITTER" ]] && echo "Jitter: enabled"
[[ -n "$SIMULATE" ]] && echo "Simulation: enabled"
[[ -n "$DURATION" ]] && echo "Duration: ${DURATION#--duration }"

find "$SEARCH_DIR" -type f -name "*.csv" -print0 | while IFS= read -r -d '' f; do
  echo
  echo "=== $f ==="
  python3 "$ROOT_DIR/main.py" \
    --scheduler "$SCHEDULER" \
    $BRIEF \
    $USE_JITTER \
    $SIMULATE \
    $DURATION \
    "$f"
done
