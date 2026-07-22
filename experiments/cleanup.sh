#!/usr/bin/env bash
set -u
echo "Cleaning Mininet and leftover iperf3 processes..."
sudo mn -c
sudo pkill -f iperf3 2>/dev/null || true
echo "Cleanup complete."
