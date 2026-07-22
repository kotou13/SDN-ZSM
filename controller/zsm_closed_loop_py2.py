#!/usr/bin/env python
# -*- coding: utf-8 -*-

import csv
import json
import os
import time

from ryu.base import app_manager
from ryu.controller import ofp_event
from ryu.controller.handler import (
    CONFIG_DISPATCHER,
    MAIN_DISPATCHER,
    DEAD_DISPATCHER,
    set_ev_cls,
)
from ryu.lib import hub
from ryu.ofproto import ofproto_v1_3


class ZSMClosedLoop(app_manager.RyuApp):
    """Python 2 compatible Ryu 4.15 controller for the SDN/ZSM PoC."""

    OFP_VERSIONS = [ofproto_v1_3.OFP_VERSION]

    def __init__(self, *args, **kwargs):
        super(ZSMClosedLoop, self).__init__(*args, **kwargs)

        self.project_root = os.path.abspath(
            os.path.join(os.path.dirname(__file__), os.pardir)
        )
        default_policy = os.path.join(self.project_root, "policies", "policy.json")
        policy_path = os.environ.get("ZSM_POLICY", default_policy)

        with open(policy_path, "r") as file_handle:
            self.policy = json.load(file_handle)

        self.automation_enabled = os.environ.get("ZSM_AUTOMATION", "0") == "1"
        self.run_name = os.environ.get(
            "ZSM_RUN",
            "closedloop" if self.automation_enabled else "baseline",
        )

        self.results_dir = os.path.join(self.project_root, "results")
        if not os.path.isdir(self.results_dir):
            os.makedirs(self.results_dir)

        self.telemetry_file = os.path.join(
            self.results_dir, "%s_telemetry.csv" % self.run_name
        )
        self.events_file = os.path.join(
            self.results_dir, "%s_events.csv" % self.run_name
        )

        self.datapaths = {}
        self.previous_stats = {}
        self.primary_installed = False
        self.rerouted = False
        self.baseline_decision_logged = False
        self.consecutive_over_threshold = 0

        monitoring = self.policy["monitoring"]
        thresholds = self.policy["thresholds"]
        self.monitor_dpid = int(monitoring["switch_dpid"])
        self.monitor_port = int(monitoring["port_no"])
        self.poll_interval = float(monitoring["poll_interval_sec"])
        self.threshold_mbps = float(thresholds["congestion_mbps"])
        self.required_samples = int(thresholds["consecutive_samples"])

        self._initialize_result_files()

        mode = "CLOSED_LOOP_AUTOMATION" if self.automation_enabled else "BASELINE_NO_AUTOMATION"
        self._event(
            "INIT",
            "run=%s mode=%s threshold=%sMbps required_samples=%s"
            % (self.run_name, mode, self.threshold_mbps, self.required_samples),
        )
        self.monitor_thread = hub.spawn(self._monitor)

    def _initialize_result_files(self):
        if not os.path.exists(self.telemetry_file):
            with open(self.telemetry_file, "w") as file_handle:
                writer = csv.writer(file_handle)
                writer.writerow([
                    "timestamp_epoch", "run", "automation_enabled", "dpid", "port_no",
                    "rx_mbps", "tx_mbps", "rx_packets", "tx_packets", "active_path"
                ])
        if not os.path.exists(self.events_file):
            with open(self.events_file, "w") as file_handle:
                writer = csv.writer(file_handle)
                writer.writerow(["timestamp_epoch", "run", "stage", "message"])

    def _event(self, stage, message):
        timestamp = time.time()
        self.logger.info("[%s] %.6f %s", stage, timestamp, message)
        with open(self.events_file, "a") as file_handle:
            writer = csv.writer(file_handle)
            writer.writerow(["%.6f" % timestamp, self.run_name, stage, message])

    @set_ev_cls(ofp_event.EventOFPSwitchFeatures, CONFIG_DISPATCHER)
    def switch_features_handler(self, ev):
        datapath = ev.msg.datapath
        self.datapaths[datapath.id] = datapath
        self._install_table_miss_drop(datapath)
        self._event("SDN", "switch_connected dpid=%s" % datapath.id)
        self._maybe_install_primary_paths()

    @set_ev_cls(ofp_event.EventOFPStateChange, [MAIN_DISPATCHER, DEAD_DISPATCHER])
    def state_change_handler(self, ev):
        datapath = ev.datapath
        if ev.state == MAIN_DISPATCHER:
            self.datapaths[datapath.id] = datapath
            self._maybe_install_primary_paths()
        elif ev.state == DEAD_DISPATCHER:
            if datapath.id in self.datapaths:
                del self.datapaths[datapath.id]
            self._event("SDN", "switch_disconnected dpid=%s" % datapath.id)

    def _install_table_miss_drop(self, datapath):
        parser = datapath.ofproto_parser
        mod = parser.OFPFlowMod(
            datapath=datapath,
            priority=0,
            match=parser.OFPMatch(),
            instructions=[],
        )
        datapath.send_msg(mod)

    def _add_ipv4_flow(self, dpid, src_ip, dst_ip, out_port, priority, cookie):
        datapath = self.datapaths[dpid]
        parser = datapath.ofproto_parser
        ofproto = datapath.ofproto
        match = parser.OFPMatch(eth_type=0x0800, ipv4_src=src_ip, ipv4_dst=dst_ip)
        actions = [parser.OFPActionOutput(out_port)]
        instructions = [parser.OFPInstructionActions(ofproto.OFPIT_APPLY_ACTIONS, actions)]
        mod = parser.OFPFlowMod(
            datapath=datapath,
            cookie=cookie,
            priority=priority,
            match=match,
            instructions=instructions,
        )
        datapath.send_msg(mod)

    def _maybe_install_primary_paths(self):
        required_dpids = set([1, 2, 3, 4])
        if self.primary_installed:
            return
        if not required_dpids.issubset(set(self.datapaths.keys())):
            return

        critical = self.policy["critical_flow"]
        background = self.policy["background_flow"]
        csrc = critical["src"]
        cdst = critical["dst"]
        bsrc = background["src"]
        bdst = background["dst"]

        # Critical primary: h1 -> s1 -> s2 -> s4 -> h4
        self._add_ipv4_flow(1, csrc, cdst, out_port=3, priority=100, cookie=0xC1)
        self._add_ipv4_flow(2, csrc, cdst, out_port=2, priority=100, cookie=0xC1)
        self._add_ipv4_flow(4, csrc, cdst, out_port=2, priority=100, cookie=0xC1)
        # Critical reverse
        self._add_ipv4_flow(4, cdst, csrc, out_port=3, priority=100, cookie=0xC1)
        self._add_ipv4_flow(2, cdst, csrc, out_port=1, priority=100, cookie=0xC1)
        self._add_ipv4_flow(1, cdst, csrc, out_port=1, priority=100, cookie=0xC1)

        # Background primary: h2 -> s1 -> s2 -> s4 -> h3
        self._add_ipv4_flow(1, bsrc, bdst, out_port=3, priority=100, cookie=0xB1)
        self._add_ipv4_flow(2, bsrc, bdst, out_port=2, priority=100, cookie=0xB1)
        self._add_ipv4_flow(4, bsrc, bdst, out_port=1, priority=100, cookie=0xB1)
        # Background reverse
        self._add_ipv4_flow(4, bdst, bsrc, out_port=3, priority=100, cookie=0xB1)
        self._add_ipv4_flow(2, bdst, bsrc, out_port=1, priority=100, cookie=0xB1)
        self._add_ipv4_flow(1, bdst, bsrc, out_port=2, priority=100, cookie=0xB1)

        self.primary_installed = True
        self._event(
            "SDN",
            "primary_rules_installed critical_path=s1-s2-s4 background_path=s1-s2-s4",
        )

    def _install_backup_path(self):
        critical = self.policy["critical_flow"]
        src_ip = critical["src"]
        dst_ip = critical["dst"]

        # Critical backup: h1 -> s1 -> s3 -> s4 -> h4, priority 200.
        self._add_ipv4_flow(1, src_ip, dst_ip, out_port=4, priority=200, cookie=0xC2)
        self._add_ipv4_flow(3, src_ip, dst_ip, out_port=2, priority=200, cookie=0xC2)
        self._add_ipv4_flow(4, src_ip, dst_ip, out_port=2, priority=200, cookie=0xC2)
        # Reverse backup
        self._add_ipv4_flow(4, dst_ip, src_ip, out_port=4, priority=200, cookie=0xC2)
        self._add_ipv4_flow(3, dst_ip, src_ip, out_port=1, priority=200, cookie=0xC2)
        self._add_ipv4_flow(1, dst_ip, src_ip, out_port=1, priority=200, cookie=0xC2)

        for dpid in (1, 3, 4):
            datapath = self.datapaths[dpid]
            parser = datapath.ofproto_parser
            datapath.send_msg(parser.OFPBarrierRequest(datapath))

        self.rerouted = True
        self._event(
            "ACT",
            "backup_rules_installed critical_path=s1-s3-s4 cookie=0xC2 priority=200",
        )

    def _monitor(self):
        hub.sleep(1)
        while True:
            for datapath in list(self.datapaths.values()):
                self._request_port_stats(datapath)
            hub.sleep(self.poll_interval)

    def _request_port_stats(self, datapath):
        parser = datapath.ofproto_parser
        ofproto = datapath.ofproto
        request = parser.OFPPortStatsRequest(datapath, 0, ofproto.OFPP_ANY)
        datapath.send_msg(request)

    @set_ev_cls(ofp_event.EventOFPPortStatsReply, MAIN_DISPATCHER)
    def port_stats_reply_handler(self, ev):
        datapath = ev.msg.datapath
        now = time.time()
        for stat in ev.msg.body:
            if stat.port_no > 0xFFFFFF00:
                continue
            key = (datapath.id, stat.port_no)
            previous = self.previous_stats.get(key)
            self.previous_stats[key] = {
                "timestamp": now,
                "rx_bytes": stat.rx_bytes,
                "tx_bytes": stat.tx_bytes,
            }
            if previous is None:
                continue
            delta_time = now - previous["timestamp"]
            if delta_time <= 0:
                continue
            delta_rx = max(0, stat.rx_bytes - previous["rx_bytes"])
            delta_tx = max(0, stat.tx_bytes - previous["tx_bytes"])
            rx_mbps = delta_rx * 8 / delta_time / 1000000.0
            tx_mbps = delta_tx * 8 / delta_time / 1000000.0
            active_path = "backup" if self.rerouted else "primary"
            with open(self.telemetry_file, "a") as file_handle:
                writer = csv.writer(file_handle)
                writer.writerow([
                    "%.6f" % now,
                    self.run_name,
                    int(self.automation_enabled),
                    datapath.id,
                    stat.port_no,
                    "%.6f" % rx_mbps,
                    "%.6f" % tx_mbps,
                    stat.rx_packets,
                    stat.tx_packets,
                    active_path,
                ])
            if datapath.id == self.monitor_dpid and stat.port_no == self.monitor_port:
                self._evaluate_primary_link(tx_mbps)

    def _evaluate_primary_link(self, tx_mbps):
        self._event(
            "OBSERVE",
            "dpid=%s port=%s tx_rate=%.3fMbps threshold=%.3fMbps"
            % (self.monitor_dpid, self.monitor_port, tx_mbps, self.threshold_mbps),
        )
        if tx_mbps >= self.threshold_mbps:
            self.consecutive_over_threshold += 1
            self._event(
                "ANALYZE",
                "threshold_exceeded sample=%s/%s"
                % (self.consecutive_over_threshold, self.required_samples),
            )
        else:
            self.consecutive_over_threshold = 0
            return
        if self.consecutive_over_threshold < self.required_samples:
            return
        if self.rerouted:
            return
        self._event(
            "ANALYZE",
            "persistent_congestion_confirmed tx_rate=%.3fMbps" % tx_mbps,
        )
        if self.automation_enabled:
            self._event("DECIDE", "policy_match=reroute_critical_flow_to_backup")
            self._install_backup_path()
        elif not self.baseline_decision_logged:
            self._event("DECIDE", "congestion_detected_but_automatic_execution_disabled")
            self.baseline_decision_logged = True
