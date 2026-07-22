# Repeated-Run Experiment Automation

This automation runs repeated baseline and closed-loop experiments for the SDN/ZSM Proof of Concept.

## Requirements

- Ubuntu / Mininet environment used by the project
- Ryu controller available as `ryu-manager`
- `iperf3`
- Python 3 with `pexpect`

Install pexpect if needed:

```bash
python3 -c "import pexpect" || sudo apt update && sudo apt install -y python3-pexpect
```

## Install scripts

```bash
cd ~/sdn-zsm-poc
unzip -o ~/Downloads/repeated_run_automation.zip
chmod +x experiments/run_single_experiment.sh experiments/run_experiment_campaign.sh experiments/snapshot_ovs_state.sh
```

## Test run

```bash
sudo -E env USER=your_user HOME=/home/your_user ./experiments/run_experiment_campaign.sh 1
```

## Full repeated-run campaign

```bash
sudo -E env USER=your_user HOME=/home/your_user ./experiments/run_experiment_campaign.sh 20 | tee repeated_run_campaign_20runs.log
```

## Analyze results

```bash
python3 experiments/analyze_repeated_runs.py
cat results_repeated_runs/analysis/repeated_run_statistics.md
```

## Archive results

```bash
zip -r sdn-zsm-repeated-run-results.zip results_repeated_runs repeated_run_campaign_20runs.log
```
