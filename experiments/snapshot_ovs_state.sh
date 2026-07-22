#!/usr/bin/env bash
set -uo pipefail

OUT="${1:-}"
if [[ -z "$OUT" ]]; then
  echo "Usage: $0 <output_file>"
  exit 1
fi

{
  echo "===== SNAPSHOT ====="
  date --iso-8601=ns 2>/dev/null || date

  echo
  echo "===== OVS DATABASE STATE ====="
  ovs-vsctl show 2>&1 || true

  for sw in s1 s2 s3 s4; do
    echo
    echo "===== ${sw} FLOWS ====="
    ovs-ofctl -O OpenFlow13 dump-flows "$sw" 2>&1 || true

    echo
    echo "===== ${sw} PORTS ====="
    ovs-ofctl -O OpenFlow13 dump-ports "$sw" 2>&1 || true
  done

  echo
  echo "===== TC QDISC ====="
  tc -s qdisc show 2>&1 || true
} > "$OUT"
