#!/usr/bin/env bash
set -u
PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="${PROJECT_ROOT}/results/environment.txt"
mkdir -p "${PROJECT_ROOT}/results"
{
    echo "===== DATE ====="; date --iso-8601=seconds
    echo; echo "===== OS ====="; lsb_release -a 2>&1 || cat /etc/os-release 2>&1
    echo; echo "===== KERNEL ====="; uname -a
    echo; echo "===== PYTHON ====="; python --version 2>&1; python3 --version 2>&1
    echo; echo "===== MININET ====="; mn --version
    echo; echo "===== OVS ====="; ovs-vsctl --version
    echo; echo "===== RYU ====="; ryu-manager --version
    echo; echo "===== IPERF3 ====="; iperf3 --version
    echo; echo "===== TRAFFIC CONTROL ====="; tc -V
} 2>&1 | tee "${OUT}"
echo; echo "Saved: ${OUT}"
