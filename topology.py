#!/usr/bin/env python3
"""
SDN Path Tracing Tool - Mininet Topology
Creates a multi-switch topology and connects to Ryu controller.

Usage:
    sudo python3 topology.py

Topology:
         h1        h2
          \        /
           s1----s2
           |      |
           s3----s4
          /        \
         h3        h4
"""

from mininet.net import Mininet
from mininet.node import RemoteController, OVSSwitch
from mininet.link import TCLink
from mininet.log import setLogLevel, info
from mininet.cli import CLI
import subprocess
import time
import sys


def create_topology():
    """Create a ring/mesh topology for path tracing demonstration."""
    setLogLevel('info')

    net = Mininet(
        controller=RemoteController,
        switch=OVSSwitch,
        link=TCLink,
        autoSetMacs=True
    )

    info('*** Adding controller (Ryu on localhost:6633)\n')
    c0 = net.addController('c0',
                            controller=RemoteController,
                            ip='127.0.0.1',
                            port=6633)

    info('*** Adding switches\n')
    s1 = net.addSwitch('s1', protocols='OpenFlow13')
    s2 = net.addSwitch('s2', protocols='OpenFlow13')
    s3 = net.addSwitch('s3', protocols='OpenFlow13')
    s4 = net.addSwitch('s4', protocols='OpenFlow13')

    info('*** Adding hosts\n')
    h1 = net.addHost('h1', ip='10.0.0.1/24', mac='00:00:00:00:00:01')
    h2 = net.addHost('h2', ip='10.0.0.2/24', mac='00:00:00:00:00:02')
    h3 = net.addHost('h3', ip='10.0.0.3/24', mac='00:00:00:00:00:03')
    h4 = net.addHost('h4', ip='10.0.0.4/24', mac='00:00:00:00:00:04')

    info('*** Creating links\n')
    # Host links
    net.addLink(h1, s1, bw=100)
    net.addLink(h2, s2, bw=100)
    net.addLink(h3, s3, bw=100)
    net.addLink(h4, s4, bw=100)

    # Switch mesh links (creates multiple paths)
    net.addLink(s1, s2, bw=1000, delay='2ms')
    net.addLink(s2, s4, bw=1000, delay='2ms')
    net.addLink(s4, s3, bw=1000, delay='2ms')
    net.addLink(s3, s1, bw=1000, delay='2ms')
    net.addLink(s1, s4, bw=1000, delay='5ms')  # diagonal shortcut

    info('*** Starting network\n')
    net.build()
    c0.start()
    for sw in [s1, s2, s3, s4]:
        sw.start([c0])

    info('*** Waiting for controller to initialize...\n')
    time.sleep(3)

    info('*** Testing basic connectivity\n')
    net.pingAll()

    info('\n*** SDN Path Tracing Tool is ready!\n')
    info('*** Ryu REST API: http://localhost:8080/api/\n')
    info('*** Open the web dashboard: path_tracer_dashboard.html\n')
    info('\n*** Useful CLI commands:\n')
    info('    h1 ping h4        - generate traffic to learn paths\n')
    info('    h1 traceroute h4  - traceroute between hosts\n')
    info('\n')

    CLI(net)
    net.stop()


if __name__ == '__main__':
    create_topology()