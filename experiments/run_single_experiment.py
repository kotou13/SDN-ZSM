#!/usr/bin/env python3
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

try:
    import pexpect
except ImportError:
    print("ERROR: Python module 'pexpect' is missing.")
    print("Install it with: sudo apt update && sudo apt install -y python3-pexpect")
    sys.exit(2)

def sh(cmd, cwd=None, check=False, env=None):
    return subprocess.run(cmd, shell=True, cwd=cwd, check=check, env=env)

def ensure_sudo(project_root):
    print("[RUN] Refreshing sudo credentials...")
    rc = subprocess.call("sudo -v", shell=True, cwd=str(project_root))
    if rc != 0:
        print("ERROR: sudo authentication failed.")
        sys.exit(1)

def clean_state(project_root):
    sh("sudo pkill -f iperf3 2>/dev/null || true", cwd=project_root)
    sh("sudo pkill -f ryu-manager 2>/dev/null || true", cwd=project_root)
    sh("sudo mn -c >/dev/null 2>&1 || true", cwd=project_root)
    time.sleep(2)

def start_controller(project_root, run_dir, run_name, automation):
    env = os.environ.copy()
    env["PYTHONPATH"] = str(project_root)
    env["ZSM_AUTOMATION"] = "1" if automation else "0"
    env["ZSM_RUN"] = run_name

    log = open(run_dir / "controller.log", "w")
    cmd = [
        "ryu-manager",
        "--ofp-tcp-listen-port", "6653",
        "controller.zsm_closed_loop_py2",
    ]
    p = subprocess.Popen(cmd, cwd=str(project_root), env=env, stdout=log, stderr=subprocess.STDOUT)
    (run_dir / "controller.pid").write_text(str(p.pid), encoding="utf-8")
    time.sleep(4)
    return p, log

def stop_controller(p, log):
    try:
        if p.poll() is None:
            p.terminate()
            try:
                p.wait(timeout=3)
            except subprocess.TimeoutExpired:
                p.kill()
    except Exception:
        pass
    try:
        log.close()
    except Exception:
        pass
    sh("sudo pkill -f ryu-manager 2>/dev/null || true")
    sh("sudo pkill -f iperf3 2>/dev/null || true")

def copy_controller_outputs(project_root, run_dir, run_name):
    mapping = [
        (project_root / "results" / f"{run_name}_events.csv", run_dir / "events.csv"),
        (project_root / "results" / f"{run_name}_telemetry.csv", run_dir / "telemetry.csv"),
    ]
    for src, dst in mapping:
        if src.exists():
            shutil.copy2(str(src), str(dst))

def run_mininet(project_root, run_dir):
    mininet_log = open(run_dir / "mininet.log", "w", encoding="utf-8", errors="ignore")
    print("[RUN] Starting Mininet via pexpect...")

    command = "python topology/topo_zsm.py" if os.geteuid() == 0 else "sudo python topology/topo_zsm.py"

    child = pexpect.spawn(
        command,
        cwd=str(project_root),
        encoding="utf-8",
        timeout=120,
        logfile=mininet_log,
    )

    def expect_prompt(timeout=120):
        child.expect("mininet>", timeout=timeout)

    def cmd(line, timeout=120):
        print("[MN]", line)
        child.sendline(line)
        expect_prompt(timeout=timeout)

    try:
        expect_prompt(timeout=120)

        cmd("nodes")
        cmd("net")
        cmd("links")
        cmd("dump")

        cmd("sh sleep 5", timeout=20)

        cmd("h1 ping -c 4 10.0.0.4", timeout=30)
        cmd("h2 ping -c 4 10.0.0.3", timeout=30)

        cmd(f"sh bash ./experiments/snapshot_ovs_state.sh {run_dir}/pre_ovs_snapshot.txt", timeout=40)

        cmd(f"h4 iperf3 -s -1 -p 5001 > {run_dir}/h4_server.txt 2>&1 &", timeout=20)
        cmd(f"h3 iperf3 -s -1 -p 5002 > {run_dir}/h3_server.txt 2>&1 &", timeout=20)

        cmd("sh sleep 2", timeout=20)

        cmd(f"h1 ping -D -i 0.2 -c 220 10.0.0.4 > {run_dir}/ping.txt 2>&1 &", timeout=20)

        sh(f"date +%s.%N > {run_dir}/critical_start_epoch.txt")
        cmd(f"h1 iperf3 -c 10.0.0.4 -p 5001 -t 45 -i 1 -J > {run_dir}/critical.json 2>&1 &", timeout=20)

        cmd("sh sleep 8", timeout=30)

        sh(f"date +%s.%N > {run_dir}/background_start_epoch.txt")
        cmd(f"h2 iperf3 -c 10.0.0.3 -p 5002 -u -b 9M -t 25 -i 1 -J > {run_dir}/background.json 2>&1 &", timeout=20)

        cmd("sh sleep 15", timeout=40)
        cmd(f"sh bash ./experiments/snapshot_ovs_state.sh {run_dir}/after_action_ovs_snapshot.txt", timeout=40)

        cmd("sh sleep 35", timeout=80)

        print("[MN] exit")
        child.sendline("exit")
        child.expect(pexpect.EOF, timeout=60)
        status = 0
    except Exception as e:
        status = 1
        print("[ERROR] Mininet interaction failed:", repr(e))
        try:
            child.sendline("exit")
            child.expect(pexpect.EOF, timeout=10)
        except Exception:
            try:
                child.close(force=True)
            except Exception:
                pass
    finally:
        mininet_log.close()
    return status

def json_valid(path):
    try:
        with open(path) as f:
            json.load(f)
        return True
    except Exception:
        return False

def validate(run_dir, scenario, run_id):
    controller = (run_dir / "controller.log").read_text(errors="ignore") if (run_dir / "controller.log").exists() else ""
    snapshot = (run_dir / "after_action_ovs_snapshot.txt").read_text(errors="ignore") if (run_dir / "after_action_ovs_snapshot.txt").exists() else ""

    lines = [
        "===== VALIDATION =====",
        f"scenario={scenario}",
        f"run_id={run_id}",
        f"critical_json_valid={'yes' if json_valid(run_dir / 'critical.json') else 'no'}",
        f"background_json_valid={'yes' if json_valid(run_dir / 'background.json') else 'no'}",
        f"events_csv_present={'yes' if (run_dir / 'events.csv').exists() else 'no'}",
        f"telemetry_csv_present={'yes' if (run_dir / 'telemetry.csv').exists() else 'no'}",
        f"pre_snapshot_present={'yes' if (run_dir / 'pre_ovs_snapshot.txt').exists() else 'no'}",
        f"after_snapshot_present={'yes' if (run_dir / 'after_action_ovs_snapshot.txt').exists() else 'no'}",
        f"act_seen={'yes' if '[ACT]' in controller else 'no'}",
        f"cookie_c2_seen={'yes' if 'cookie=0xc2' in snapshot else 'no'}",
    ]
    (run_dir / "validation.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("scenario", choices=["baseline", "closedloop"])
    ap.add_argument("run_id")
    args = ap.parse_args()

    project_root = Path(__file__).resolve().parents[1]
    run_id_num = int(args.run_id)
    run_id = f"{run_id_num:03d}"
    run_name = f"repeated_{args.scenario}_run{run_id}"
    run_dir = project_root / "results_repeated_runs" / args.scenario / f"run_{run_id}"
    run_dir.mkdir(parents=True, exist_ok=True)
    (project_root / "results").mkdir(exist_ok=True)

    print("=" * 48)
    print("Repeated-run experiment")
    print(f"Scenario : {args.scenario}")
    print(f"Run ID   : {run_id}")
    print(f"Run name : {run_name}")
    print(f"Run dir  : {run_dir}")
    print("=" * 48)

    ensure_sudo(project_root)
    clean_state(project_root)

    ctrl, ctrl_log = start_controller(project_root, run_dir, run_name, args.scenario == "closedloop")
    status = 1
    try:
        status = run_mininet(project_root, run_dir)
    finally:
        stop_controller(ctrl, ctrl_log)
        copy_controller_outputs(project_root, run_dir, run_name)

    metadata = {
        "scenario": args.scenario,
        "run_id": run_id,
        "run_name": run_name,
        "automation_enabled": args.scenario == "closedloop",
        "critical_duration_sec": 45,
        "background_duration_sec": 25,
        "background_udp_rate": "9M",
        "threshold_mbps": 7,
        "polling_interval_sec": 2,
        "critical_start_delay_sec": 0,
        "background_start_delay_sec": 8,
        "cleanup_before_run": True,
        "mininet_interaction_status": status,
    }
    (run_dir / "metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    sh("sudo mn -c >/dev/null 2>&1 || true", cwd=project_root)
    sh(f"sudo chown -R $USER:$USER {project_root}/results_repeated_runs {project_root}/results 2>/dev/null || true", cwd=project_root)
    validate(run_dir, args.scenario, run_id)

    print(f"[DONE] Completed {args.scenario} run {run_id}")
    sys.exit(status)

if __name__ == "__main__":
    main()
