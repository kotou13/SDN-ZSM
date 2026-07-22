# SDN-ZSM PoC Python2-compatible package

This package is for older Ubuntu/Mininet VMs where:
- Mininet imports work with `python`, not `python3`.
- `ryu-manager` runs on Python 2.7 / Ryu 4.15.

Important controller launch form:

```bash
PYTHONPATH=$PWD ryu-manager --ofp-tcp-listen-port 6653 controller.zsm_closed_loop_py2
```

Do not launch the Ryu app with a filename path on this VM.

## Start baseline

Terminal 1:

```bash
cd ~/sdn-zsm-poc
./experiments/run_baseline_controller.sh
```

Terminal 2:

```bash
cd ~/sdn-zsm-poc
sudo python topology/topo_zsm.py
```

Mininet CLI:

```text
wait
source experiments/baseline.mn
```

## Start closed loop

Terminal 1:

```bash
cd ~/sdn-zsm-poc
./experiments/run_closedloop_controller.sh
```

Terminal 2:

```bash
cd ~/sdn-zsm-poc
sudo python topology/topo_zsm.py
```

Mininet CLI:

```text
wait
source experiments/closedloop.mn
```

## Evidence snapshots

Before/during/after:

```bash
./experiments/snapshot.sh baseline_pre
./experiments/snapshot.sh baseline_during
./experiments/snapshot.sh baseline_post
```

For closed loop after `[ACT]`:

```bash
./experiments/snapshot.sh closedloop_after_action
```
