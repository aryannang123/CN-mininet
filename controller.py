from pox.core import core
import pox.openflow.libopenflow_01 as of
from pox.lib.addresses import EthAddr
from collections import deque

mac_to_port = {}
host_locations = {}
adj = {}
printed = set()

class PathTracer:
    def __init__(self):
        core.openflow.addListeners(self)
        core.openflow_discovery.addListeners(self)

    def _handle_ConnectionUp(self, event):
        print(f"[+] Switch s{event.dpid} connected")

        # Table-miss → send packets to controller
        msg = of.ofp_flow_mod()
        msg.priority = 0
        msg.actions.append(of.ofp_action_output(port=of.OFPP_CONTROLLER))
        event.connection.send(msg)

    def _handle_LinkEvent(self, event):
        if event.added:
            s1 = event.link.dpid1
            s2 = event.link.dpid2

            # Avoid duplicate entries
            adj.setdefault(s1, set()).add(s2)
            adj.setdefault(s2, set()).add(s1)

            print(f"[+] Link: s{s1} <-> s{s2}")

    def _handle_PacketIn(self, event):
        pkt = event.parsed
        if not pkt.parsed:
            return

        # Ignore LLDP (topology discovery packets)
        if pkt.type == 0x88cc:
            return

        # 🚫 Block DNS packets (fixes spam error)
        ip = pkt.find('ipv4')
        if ip:
            udp = pkt.find('udp')
            if udp and (udp.dstport == 53 or udp.srcport == 53):
                return

        # Only process ICMP + ARP
        if not pkt.find('icmp') and not pkt.find('arp'):
            return

        src = str(pkt.src)
        dst = str(pkt.dst)
        dpid = event.dpid
        in_port = event.port

        # Learn MAC → port
        mac_to_port.setdefault(dpid, {})
        mac_to_port[dpid][src] = in_port
        host_locations[src] = (dpid, in_port)

        # ✅ Print path only after topology is fully learned
        if pkt.find('icmp'):
            if src in host_locations and dst in host_locations:
                if len(adj) >= 3:   # enough links learned (s1-s2, s2-s3, s3-s4)
                    pair = (src, dst)
                    if pair not in printed:
                        printed.add(pair)
                        self.print_path(src, dst)

        # Flood if destination unknown
        if dst not in mac_to_port.get(dpid, {}):
            self.flood(event)
            return

        out_port = mac_to_port[dpid][dst]

        # Install flow
        msg = of.ofp_flow_mod()
        msg.match = of.ofp_match(
            in_port=in_port,
            dl_dst=EthAddr(dst)
        )
        msg.priority = 10
        msg.idle_timeout = 60
        msg.hard_timeout = 120
        msg.actions.append(of.ofp_action_output(port=out_port))
        event.connection.send(msg)

        # Forward packet
        self.forward(event, out_port)

    def flood(self, event):
        msg = of.ofp_packet_out()
        msg.data = event.ofp
        msg.in_port = event.port
        msg.actions.append(of.ofp_action_output(port=of.OFPP_FLOOD))
        event.connection.send(msg)

    def forward(self, event, port):
        msg = of.ofp_packet_out()
        msg.data = event.ofp
        msg.in_port = event.port
        msg.actions.append(of.ofp_action_output(port=port))
        event.connection.send(msg)

    def print_path(self, src, dst):
        src_dpid, _ = host_locations[src]
        dst_dpid, _ = host_locations[dst]

        path = self.bfs(src_dpid, dst_dpid)
        if not path:
            print("Topology not ready. Try again.")
            return

        print("\n" + "="*40)
        print(f"PATH: {src} -> {dst}")
        print("="*40)

        print(f"Host ({src})")
        for sw in path:
            print("  ↓")
            print(f"Switch s{sw}")
        print("  ↓")
        print(f"Host ({dst})")
        print("="*40 + "\n")

    def bfs(self, start, goal):
        visited = set([start])
        queue = deque([(start, [start])])

        while queue:
            node, path = queue.popleft()

            if node == goal:
                return path

            for nbr in adj.get(node, []):
                if nbr not in visited:
                    visited.add(nbr)
                    queue.append((nbr, path + [nbr]))

        return None


def launch():
    core.registerNew(PathTracer)