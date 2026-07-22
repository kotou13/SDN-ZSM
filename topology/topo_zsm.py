#!/usr/bin/env python3

from mininet.net import Mininet
from mininet.node import RemoteController, OVSSwitch
from mininet.link import TCLink
from mininet.cli import CLI
from mininet.log import setLogLevel, info


def main():
    """
    Diamond topology for the SDN/ZSM PoC.

    Critical flow:
        h1 (10.0.0.1) -> h4 (10.0.0.4)

    Background flow:
        h2 (10.0.0.2) -> h3 (10.0.0.3)

    Primary path:
        s1 -> s2 -> s4

    Backup path:
        s1 -> s3 -> s4

    Important design choice:
        h1-s1 is limited to 5 Mbps. Therefore, the critical flow alone stays
        below the 7 Mbps congestion threshold. Congestion is induced only
        after the 9 Mbps background flow starts on the shared primary path.
    """
    net = Mininet(
        controller=None,
        switch=OVSSwitch,
        link=TCLink,
        autoSetMacs=False,
        autoStaticArp=True
    )

    net.addController(
        "c0",
        controller=RemoteController,
        ip="127.0.0.1",
        port=6653
    )

    # Hosts with deterministic IP/MAC addresses.
    h1 = net.addHost(
        "h1",
        ip="10.0.0.1/24",
        mac="00:00:00:00:00:01"
    )
    h2 = net.addHost(
        "h2",
        ip="10.0.0.2/24",
        mac="00:00:00:00:00:02"
    )
    h3 = net.addHost(
        "h3",
        ip="10.0.0.3/24",
        mac="00:00:00:00:00:03"
    )
    h4 = net.addHost(
        "h4",
        ip="10.0.0.4/24",
        mac="00:00:00:00:00:04"
    )

    # OpenFlow 1.3 switches with deterministic DPIDs.
    s1 = net.addSwitch(
        "s1",
        dpid="0000000000000001",
        protocols="OpenFlow13",
        failMode="secure"
    )
    s2 = net.addSwitch(
        "s2",
        dpid="0000000000000002",
        protocols="OpenFlow13",
        failMode="secure"
    )
    s3 = net.addSwitch(
        "s3",
        dpid="0000000000000003",
        protocols="OpenFlow13",
        failMode="secure"
    )
    s4 = net.addSwitch(
        "s4",
        dpid="0000000000000004",
        protocols="OpenFlow13",
        failMode="secure"
    )

    # Access links.
    # h1 is intentionally limited to 5 Mbps for experimental validity.
    net.addLink(
        h1, s1,
        port2=1,
        bw=5,
        delay="1ms",
        max_queue_size=100
    )

    net.addLink(
        h2, s1,
        port2=2,
        bw=100,
        delay="1ms"
    )

    # PRIMARY PATH
    # s1 port 3 <-> s2 port 1
    # s2 port 2 <-> s4 port 3
    net.addLink(
        s1, s2,
        port1=3,
        port2=1,
        bw=10,
        delay="5ms",
        max_queue_size=100
    )

    net.addLink(
        s2, s4,
        port1=2,
        port2=3,
        bw=10,
        delay="5ms",
        max_queue_size=100
    )

    # BACKUP PATH
    # s1 port 4 <-> s3 port 1
    # s3 port 2 <-> s4 port 4
    net.addLink(
        s1, s3,
        port1=4,
        port2=1,
        bw=10,
        delay="5ms",
        max_queue_size=100
    )

    net.addLink(
        s3, s4,
        port1=2,
        port2=4,
        bw=10,
        delay="5ms",
        max_queue_size=100
    )

    # Destination-side access links.
    net.addLink(
        h3, s4,
        port2=1,
        bw=100,
        delay="1ms"
    )

    net.addLink(
        h4, s4,
        port2=2,
        bw=100,
        delay="1ms"
    )

    info("*** Starting network\n")
    net.start()

    info("\n*** SDN/ZSM PoC topology started\n")
    info("*** Critical flow : h1 (10.0.0.1) -> h4 (10.0.0.4)\n")
    info("*** Background    : h2 (10.0.0.2) -> h3 (10.0.0.3)\n")
    info("*** Primary path  : s1 -> s2 -> s4\n")
    info("*** Backup path   : s1 -> s3 -> s4\n")
    info("*** Monitored link: s1 port 3 -> s2\n")
    info("*** Run 'wait' before the first test if needed.\n\n")

    try:
        CLI(net)
    finally:
        info("*** Stopping network\n")
        net.stop()


if __name__ == "__main__":
    setLogLevel("info")
    main()
