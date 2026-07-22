#!/usr/bin/env python3
import csv, json, math, re, statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results_repeated_runs"
ANALYSIS = RESULTS / "analysis"
ANALYSIS.mkdir(parents=True, exist_ok=True)

def load_json(path):
    try:
        text = path.read_text(errors="ignore").strip()
        start, end = text.find("{"), text.rfind("}")
        if start >= 0 and end >= start:
            return json.loads(text[start:end+1])
    except Exception:
        return None

def parse_critical(path):
    data = load_json(path)
    out = {}
    if not data: return out
    end = data.get("end", {})
    sr = end.get("sum_received", {})
    ss = end.get("sum_sent", {})
    if sr: out["critical_receiver_mbps"] = sr.get("bits_per_second", 0)/1e6
    if ss:
        out["critical_sender_mbps"] = ss.get("bits_per_second", 0)/1e6
        out["critical_retransmits"] = ss.get("retransmits", "")
    return out

def parse_background(path):
    data = load_json(path)
    out = {}
    if not data: return out
    udp = data.get("end", {}).get("sum") or data.get("end", {}).get("sum_received") or {}
    if udp:
        out["background_mbps"] = udp.get("bits_per_second", 0)/1e6
        out["background_jitter_ms"] = udp.get("jitter_ms", "")
        out["background_lost_packets"] = udp.get("lost_packets", "")
        out["background_packets"] = udp.get("packets", "")
        out["background_lost_percent"] = udp.get("lost_percent", "")
    return out

def parse_ping(path):
    out = {}
    try: text = path.read_text(errors="ignore")
    except Exception: return out
    m = re.search(r"(\d+)\s+packets transmitted,\s+(\d+)\s+received.*?(\d+(?:\.\d+)?)%\s+packet loss", text, re.S)
    if m:
        out["ping_tx"], out["ping_rx"], out["ping_loss_percent"] = int(m.group(1)), int(m.group(2)), float(m.group(3))
    m = re.search(r"(?:rtt|round-trip) min/avg/max/(?:mdev|stddev)\s+=\s+([\d.]+)/([\d.]+)/([\d.]+)/([\d.]+)\s+ms", text)
    if m:
        out["ping_min_ms"], out["ping_avg_ms"], out["ping_max_ms"], out["ping_mdev_ms"] = map(float, m.groups())
    rtts = sorted(float(x) for x in re.findall(r"time=([\d.]+)\s*ms", text))
    if rtts:
        out["ping_median_ms"] = statistics.median(rtts)
        def pct(p):
            k=(len(rtts)-1)*p; f=math.floor(k); c=math.ceil(k)
            return rtts[int(k)] if f==c else rtts[f]*(c-k)+rtts[c]*(k-f)
        out["ping_p95_ms"] = pct(0.95)
        out["ping_p99_ms"] = pct(0.99)
    return out

def parse_events(path):
    out = {}
    try:
        rows=list(csv.DictReader(path.open(newline="")))
    except Exception:
        return out
    first=persist=decision=act=None
    for r in rows:
        try: ts=float(r.get("timestamp_epoch",""))
        except Exception: continue
        stage=r.get("stage",""); msg=r.get("message","")
        if stage=="ANALYZE" and "threshold_exceeded sample=1/" in msg and first is None: first=ts
        if stage=="ANALYZE" and "persistent_congestion_confirmed" in msg and persist is None:
            persist=ts
            m=re.search(r"tx_rate=([\d.]+)Mbps", msg)
            if m: out["persistent_tx_rate_mbps"]=float(m.group(1))
        if stage=="DECIDE" and decision is None:
            decision=ts; out["decision_message"]=msg
        if stage=="ACT" and act is None:
            act=ts; out["act_message"]=msg
    out.update({"t_first_threshold_exceed":first,"t_persistent_confirmed":persist,"t_decision":decision,"t_act":act,"act_seen":bool(act)})
    if first and persist: out["first_exceed_to_persistent_sec"]=persist-first
    if persist and decision: out["persistent_to_decision_sec"]=decision-persist
    if decision and act: out["decision_to_act_sec"]=act-decision
    if first and act: out["first_exceed_to_act_sec"]=act-first
    return out

def parse_telemetry(path):
    out={}
    try:
        vals=[]
        for r in csv.DictReader(path.open(newline="")):
            if r.get("dpid")=="1" and r.get("port_no")=="3":
                try: vals.append(float(r.get("tx_mbps","")))
                except Exception: pass
    except Exception:
        return out
    if vals:
        out["monitored_tx_mean_mbps"]=statistics.mean(vals)
        out["monitored_tx_max_mbps"]=max(vals)
        out["monitored_samples"]=len(vals)
        out["monitored_samples_above_7mbps"]=sum(v>=7 for v in vals)
    return out

def parse_ovs(path):
    out={}
    try: text=path.read_text(errors="ignore")
    except Exception: return out
    out["cookie_c2_present"]="cookie=0xc2" in text
    packets=[]; bytes_=[]
    for line in text.splitlines():
        if "cookie=0xc2" in line:
            mp=re.search(r"n_packets=(\d+)",line); mb=re.search(r"n_bytes=(\d+)",line)
            if mp: packets.append(int(mp.group(1)))
            if mb: bytes_.append(int(mb.group(1)))
    out["cookie_c2_total_packets"]=sum(packets)
    out["cookie_c2_total_bytes"]=sum(bytes_)
    return out

def collect():
    rows=[]
    for scenario in ["baseline","closedloop"]:
        d=RESULTS/scenario
        if not d.exists(): continue
        for rd in sorted(d.glob("run_*")):
            row={"scenario":scenario,"run_id":rd.name.replace("run_",""),"run_dir":str(rd.relative_to(ROOT))}
            for fn, file in [(parse_critical,"critical.json"),(parse_background,"background.json"),(parse_ping,"ping.txt"),(parse_events,"events.csv"),(parse_telemetry,"telemetry.csv"),(parse_ovs,"after_action_ovs_snapshot.txt")]:
                row.update(fn(rd/file))
            rows.append(row)
    return rows

def stat(vals):
    vals=[float(v) for v in vals if v not in ("",None)]
    if not vals: return None
    n=len(vals); mean=statistics.mean(vals); med=statistics.median(vals); sd=statistics.stdev(vals) if n>1 else 0.0; ci=1.96*sd/math.sqrt(n) if n>1 else 0.0
    return n,mean,med,sd,min(vals),max(vals),ci

rows=collect()
keys=sorted({k for r in rows for k in r})
with (ANALYSIS/"repeated_run_summary.csv").open("w",newline="") as f:
    w=csv.DictWriter(f,fieldnames=keys); w.writeheader(); w.writerows(rows)

metrics=["critical_receiver_mbps","background_lost_percent","ping_avg_ms","ping_median_ms","ping_p95_ms","monitored_tx_max_mbps","first_exceed_to_persistent_sec","decision_to_act_sec","first_exceed_to_act_sec","cookie_c2_total_packets","cookie_c2_total_bytes"]
lines=["# Repeated-Run Experiment Statistics\n",f"Collected runs: {len(rows)}\n"]
for m in metrics:
    lines += [f"\n## {m}\n","| Scenario | n | mean | median | std | min | max | 95% CI ± |","|---|---:|---:|---:|---:|---:|---:|---:|"]
    for s in ["baseline","closedloop"]:
        st=stat([r.get(m) for r in rows if r["scenario"]==s])
        if st:
            n,mean,med,sd,mn,mx,ci=st
            lines.append(f"| {s} | {n} | {mean:.6g} | {med:.6g} | {sd:.6g} | {mn:.6g} | {mx:.6g} | {ci:.6g} |")
        else:
            lines.append(f"| {s} | 0 | - | - | - | - | - | - |")
(ANALYSIS/"repeated_run_statistics.md").write_text("\n".join(lines),encoding="utf-8")
print(f"Collected {len(rows)} runs")
print(f"Wrote {ANALYSIS/'repeated_run_summary.csv'}")
print(f"Wrote {ANALYSIS/'repeated_run_statistics.md'}")
