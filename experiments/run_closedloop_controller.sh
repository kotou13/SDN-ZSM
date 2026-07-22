#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${PROJECT_ROOT}"

mkdir -p results
rm -f results/closedloop_controller.log \
      results/closedloop_events.csv \
      results/closedloop_telemetry.csv

echo "Starting Ryu in CLOSED-LOOP mode (OBSERVE -> ANALYZE -> DECIDE -> ACT)"
echo "Controller port: 6653"
echo

export ZSM_AUTOMATION=1
export ZSM_RUN=closedloop
export PYTHONPATH="${PROJECT_ROOT}:${PYTHONPATH:-}"

ryu-manager \
    --ofp-tcp-listen-port 6653 \
    controller.zsm_closed_loop_py2 \
    2>&1 | tee results/closedloop_controller.log
