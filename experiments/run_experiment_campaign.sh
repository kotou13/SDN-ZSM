#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

RUNS="${1:-20}"

mkdir -p results_repeated_runs/analysis

echo "===== Repeated-run Experiment Campaign ====="
echo "Runs per scenario: ${RUNS}"
echo "Expected total runs: $((RUNS * 2))"
echo "Start: $(date --iso-8601=seconds)"
echo

if [[ -x experiments/capture_environment.sh ]]; then
  ./experiments/capture_environment.sh || true
  mkdir -p results_repeated_runs
  [[ -f results/environment.txt ]] && cp results/environment.txt results_repeated_runs/environment.txt
fi

MANIFEST="results_repeated_runs/manifest.csv"
echo "campaign_order,scenario,run_id,start_time,end_time,status" > "$MANIFEST"

ORDER=0

for i in $(seq 1 "$RUNS"); do
  RUN_ID="$(printf "%03d" "$i")"

  if (( i % 2 == 1 )); then
    SCENARIOS=("baseline" "closedloop")
  else
    SCENARIOS=("closedloop" "baseline")
  fi

  for SCENARIO in "${SCENARIOS[@]}"; do
    ORDER=$((ORDER + 1))
    START="$(date --iso-8601=seconds)"
    echo
    echo "================================================"
    echo "Campaign order ${ORDER}: ${SCENARIO} run ${RUN_ID}"
    echo "================================================"

    STATUS="ok"
    if ! ./experiments/run_single_experiment.sh "$SCENARIO" "$RUN_ID"; then
      STATUS="failed"
      echo "[ERROR] ${SCENARIO} run ${RUN_ID} failed"
    fi

    END="$(date --iso-8601=seconds)"
    echo "${ORDER},${SCENARIO},${RUN_ID},${START},${END},${STATUS}" >> "$MANIFEST"
  done
done

echo
echo "===== Running analysis ====="
python3 experiments/analyze_repeated_runs.py || true

echo
echo "===== Repeated-run experiment campaign complete ====="
echo "End: $(date --iso-8601=seconds)"
echo "Results: ${PROJECT_ROOT}/results_repeated_runs"
