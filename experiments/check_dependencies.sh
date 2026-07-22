#!/usr/bin/env bash
set -u

echo "===== SDN/ZSM PoC dependency check ====="
MISSING=0
check_cmd() {
    local cmd="$1"
    if command -v "$cmd" >/dev/null 2>&1; then
        printf "[OK]      %-15s %s\n" "$cmd" "$(command -v "$cmd")"
    else
        printf "[MISSING] %-15s\n" "$cmd"
        MISSING=1
    fi
}
check_cmd python
check_cmd python3
check_cmd mn
check_cmd ovs-vsctl
check_cmd ovs-ofctl
check_cmd ryu-manager
check_cmd iperf3
check_cmd tc
if [[ "$MISSING" -eq 1 ]]; then
    echo "One or more dependencies are missing."
    echo "For iperf3 on Ubuntu: sudo apt update && sudo apt install -y iperf3"
    exit 1
fi
echo "All required commands are present."
