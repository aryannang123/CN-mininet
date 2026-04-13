#!/usr/bin/env python3
"""
SDN Path Tracing Tool - Ryu Controller
Features:
  - Track flow rules per switch
  - Identify forwarding path between hosts
  - Display route hop-by-hop
  - Validate paths using ping/traceroute tests
"""

from ryu.base import app_manager
from ryu.controller import ofp_event
from ryu.controller.handler import CONFIG_DISPATCHER, MAIN_DISPATCHER, set_ev_cls
from ryu.ofproto import ofproto_v1_3
from ryu.lib.packet import packet, ethernet, ipv4, arp
from ryu.app.wsgi import WSGIApplication, ControllerBase, route
from ryu.lib import dpid as dpid_lib
import json
import time
from collections import defaultdict

PATH_TRACER_INSTANCE_NAME = 'path_tracer_app'

class PathTracerController(app_manager.RyuApp):
    OFP_VERSIONS = [ofproto_v1_3.OFP_VERSION]
    _CONTEXTS = {'wsgi': WSGIApplication}

    def __init__(self, *args, **kwargs):
        super(PathTracerController, self).__init__(*args, **kwargs)
        self.mac_to_port = {}          # {dpid: {mac: port}}
        self.mac_to_dpid = {}          # {mac: dpid}  - which switch a host is on
        self.datapaths = {}            # {dpid: datapath}
        self.flow_rules = defaultdict(list)  # {dpid: [flow_entries]}
        self.topology_links = []       # [(src_dpid, src_port, dst_dpid, dst_port)]
        self.host_locations = {}       # {mac: (dpid, port)}
        self.path_history = []         # list of traced paths

        wsgi = kwargs['wsgi']
        wsgi.register(PathTracerAPI, {PATH_TRACER_INSTANCE_NAME: self})

    @set_ev_cls(ofp_event.EventOFPSwitchFeatures, CONFIG_DISPATCHER)
    def switch_features_handler(self, ev):
        datapath = ev.msg.datapath
        ofproto = datapath.ofproto
        parser = datapath.ofproto_parser
        self.datapaths[datapath.id] = datapath
        self.logger.info("Switch connected: dpid=%s", datapath.id)

        # Install table-miss flow entry
        match = parser.OFPMatch()
        actions = [parser.OFPActionOutput(ofproto.OFPP_CONTROLLER,
                                          ofproto.OFPCML_NO_BUFFER)]
        self.add_flow(datapath, 0, match, actions)

    def add_flow(self, datapath, priority, match, actions, idle_timeout=0, hard_timeout=0):
        ofproto = datapath.ofproto
        parser = datapath.ofproto_parser
        inst = [parser.OFPInstructionActions(ofproto.OFPIT_APPLY_ACTIONS, actions)]
        mod = parser.OFPFlowMod(
            datapath=datapath, priority=priority, match=match,
            instructions=inst, idle_timeout=idle_timeout, hard_timeout=hard_timeout
        )
        datapath.send_msg(mod)

        # Record flow rule
        flow_entry = {
            'dpid': datapath.id,
            'priority': priority,
            'match': str(match),
            'actions': str(actions),
            'timestamp': time.strftime('%H:%M:%S')
        }
        self.flow_rules[datapath.id].append(flow_entry)

    @set_ev_cls(ofp_event.EventOFPPacketIn, MAIN_DISPATCHER)
    def packet_in_handler(self, ev):
        msg = ev.msg
        datapath = msg.datapath
        ofproto = datapath.ofproto
        parser = datapath.ofproto_parser
        in_port = msg.match['in_port']

        pkt = packet.Packet(msg.data)
        eth = pkt.get_protocols(ethernet.ethernet)[0]

        if eth.ethertype == 0x88cc:  # LLDP
            return

        dst = eth.dst
        src = eth.src
        dpid = datapath.id

        self.mac_to_port.setdefault(dpid, {})
        self.mac_to_port[dpid][src] = in_port
        self.host_locations[src] = (dpid, in_port)

        if dst in self.mac_to_port[dpid]:
            out_port = self.mac_to_port[dpid][dst]
        else:
            out_port = ofproto.OFPP_FLOOD

        actions = [parser.OFPActionOutput(out_port)]

        if out_port != ofproto.OFPP_FLOOD:
            match = parser.OFPMatch(in_port=in_port, eth_dst=dst, eth_src=src)
            if msg.buffer_id != ofproto.OFP_NO_BUFFER:
                self.add_flow(datapath, 1, match, actions,
                              idle_timeout=30, hard_timeout=60)
            else:
                self.add_flow(datapath, 1, match, actions,
                              idle_timeout=30, hard_timeout=60)

        data = None
        if msg.buffer_id == ofproto.OFP_NO_BUFFER:
            data = msg.data

        out = parser.OFPPacketOut(
            datapath=datapath, buffer_id=msg.buffer_id,
            in_port=in_port, actions=actions, data=data
        )
        datapath.send_msg(out)

    def get_flow_rules(self, dpid=None):
        if dpid:
            return self.flow_rules.get(int(dpid), [])
        result = {}
        for d, rules in self.flow_rules.items():
            result[str(d)] = rules
        return result

    def trace_path(self, src_mac, dst_mac):
        """Trace the forwarding path from src to dst based on learned MACs."""
        path = []
        if src_mac not in self.host_locations:
            return {'error': f'Source {src_mac} not found in network'}
        if dst_mac not in self.host_locations:
            return {'error': f'Destination {dst_mac} not found in network'}

        src_dpid, src_port = self.host_locations[src_mac]
        dst_dpid, dst_port = self.host_locations[dst_mac]

        path.append({'node': f'Host ({src_mac})', 'type': 'host', 'detail': f'Source'})
        path.append({'node': f'Switch s{src_dpid}', 'type': 'switch',
                     'detail': f'Entry port: {src_port}', 'dpid': src_dpid})

        # Simple BFS over learned topology
        visited = {src_dpid}
        queue = [(src_dpid, [src_dpid])]
        found_path = None

        if src_dpid == dst_dpid:
            found_path = [src_dpid]
        else:
            while queue:
                current, p = queue.pop(0)
                for (s1, p1, s2, p2) in self.topology_links:
                    next_hop = None
                    if s1 == current and s2 not in visited:
                        next_hop = s2
                    elif s2 == current and s1 not in visited:
                        next_hop = s1
                    if next_hop is not None:
                        visited.add(next_hop)
                        new_path = p + [next_hop]
                        if next_hop == dst_dpid:
                            found_path = new_path
                            break
                        queue.append((next_hop, new_path))
                if found_path:
                    break

        if found_path and len(found_path) > 1:
            for sw in found_path[1:]:
                path.append({'node': f'Switch s{sw}', 'type': 'switch',
                             'detail': f'Forwarding...', 'dpid': sw})

        path.append({'node': f'Host ({dst_mac})', 'type': 'host', 'detail': 'Destination'})

        result = {
            'src_mac': src_mac,
            'dst_mac': dst_mac,
            'path': path,
            'hop_count': len([p for p in path if p['type'] == 'switch']),
            'timestamp': time.strftime('%Y-%m-%d %H:%M:%S'),
            'status': 'traced'
        }
        self.path_history.append(result)
        return result


class PathTracerAPI(ControllerBase):
    def __init__(self, req, link, data, **config):
        super(PathTracerAPI, self).__init__(req, link, data, **config)
        self.app = data[PATH_TRACER_INSTANCE_NAME]

    @route('pathtracer', '/api/switches', methods=['GET'])
    def list_switches(self, req, **kwargs):
        switches = [{'dpid': dpid, 'name': f's{dpid}',
                     'flow_count': len(self.app.flow_rules.get(dpid, []))}
                    for dpid in self.app.datapaths.keys()]
        return self._json_response({'switches': switches})

    @route('pathtracer', '/api/flows', methods=['GET'])
    def list_flows(self, req, **kwargs):
        return self._json_response(self.app.get_flow_rules())

    @route('pathtracer', '/api/flows/{dpid}', methods=['GET'])
    def list_flows_by_switch(self, req, dpid, **kwargs):
        return self._json_response({'dpid': dpid,
                                    'flows': self.app.get_flow_rules(dpid)})

    @route('pathtracer', '/api/hosts', methods=['GET'])
    def list_hosts(self, req, **kwargs):
        hosts = [{'mac': mac, 'dpid': loc[0], 'port': loc[1],
                  'switch': f's{loc[0]}'}
                 for mac, loc in self.app.host_locations.items()]
        return self._json_response({'hosts': hosts})

    @route('pathtracer', '/api/trace', methods=['POST'])
    def trace_path(self, req, **kwargs):
        try:
            body = json.loads(req.body)
            src = body.get('src_mac')
            dst = body.get('dst_mac')
            if not src or not dst:
                return self._json_response({'error': 'src_mac and dst_mac required'}, 400)
            result = self.app.trace_path(src, dst)
            return self._json_response(result)
        except Exception as e:
            return self._json_response({'error': str(e)}, 500)

    @route('pathtracer', '/api/history', methods=['GET'])
    def path_history(self, req, **kwargs):
        return self._json_response({'history': self.app.path_history})

    @route('pathtracer', '/api/topology', methods=['GET'])
    def topology(self, req, **kwargs):
        switches = list(self.app.datapaths.keys())
        hosts = [{'mac': mac, 'dpid': loc[0], 'port': loc[1]}
                 for mac, loc in self.app.host_locations.items()]
        return self._json_response({
            'switches': switches,
            'hosts': hosts,
            'links': self.app.topology_links
        })

    def _json_response(self, data, status=200):
        from webob import Response
        res = Response(content_type='application/json',
                       charset='utf-8', status=status)
        res.body = json.dumps(data, default=str).encode('utf-8')
        return res