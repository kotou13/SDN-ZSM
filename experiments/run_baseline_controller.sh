#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${PROJECT_ROOT}"

mkdir -p results
rm -f results/baseline_controller.log \
      results/baseline_events.csv \
      results/baseline_telemetry.csv

echo "Starting Ryu in BASELINE mode (monitoring enabled, automatic ACT disabled)"
echo "Controller port: 6653"
echo

export ZSM_AUTOMATION=0
export ZSM_RUN=baseline
export PYTHONPATH="${PROJECT_ROOT}:${PYTHONPATH:-}"

ryu-manager \
    --ofp-tcp-listen-port 6653 \
    controller.zsm_closed_loop_py2 \
    2>&1 | tee results/baseline_controller.log
