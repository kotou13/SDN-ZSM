#!/usr/bin/env bash
set -u
PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LABEL="${1:-snapshot}"
OUT="${PROJECT_ROOT}/results/${LABEL}_ovs_snapshot.txt"
mkdir -p "${PROJECT_ROOT}/results"
{
    echo "================================================"
    echo "SNAPSHOT: ${LABEL}"
    echo "================================================"
    date --iso-8601=ns
    echo; echo "===== OVS DATABASE STATE ====="; sudo ovs-vsctl show
    for SW in s1 s2 s3 s4; do
        echo; echo "================================================"; echo "SWITCH: ${SW}"; echo "================================================"
        echo; echo "----- OpenFlow port mapping -----"; sudo ovs-ofctl -O OpenFlow13 show "${SW}"
        echo; echo "----- Flow table -----"; sudo ovs-ofctl -O OpenFlow13 dump-flows "${SW}"
        echo; echo "----- Port statistics -----"; sudo ovs-ofctl -O OpenFlow13 dump-ports "${SW}"
    done
    echo; echo "================================================"; echo "PRIMARY LINK QDISC: s1-eth3"; echo "================================================"
    sudo tc -s qdisc show dev s1-eth3 || true
} 2>&1 | tee "${OUT}"
echo; echo "Saved: ${OUT}"
