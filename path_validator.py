#!/usr/bin/env python3
"""
SDN Path Tracing Tool - Path Validator
Runs ping/traceroute-style tests and validates paths via the REST API.

Usage:
    python3 path_validator.py [--api http://localhost:8080] [--auto]
"""

import requests
import subprocess
import argparse
import json
import time
import sys
from datetime import datetime


BASE_URL = "http://localhost:8080"

COLORS = {
    'green': '\033[92m',
    'red': '\033[91m',
    'yellow': '\033[93m',
    'cyan': '\033[96m',
    'bold': '\033[1m',
    'reset': '\033[0m',
}

def c(color, text):
    return f"{COLORS.get(color,'')}{text}{COLORS['reset']}"


def get_hosts():
    try:
        r = requests.get(f"{BASE_URL}/api/hosts", timeout=5)
        return r.json().get('hosts', [])
    except Exception as e:
        print(c('red', f"[ERROR] Cannot reach API: {e}"))
        return []


def get_switches():
    try:
        r = requests.get(f"{BASE_URL}/api/switches", timeout=5)
        return r.json().get('switches', [])
    except Exception as e:
        return []


def get_flow_rules(dpid=None):
    try:
        url = f"{BASE_URL}/api/flows/{dpid}" if dpid else f"{BASE_URL}/api/flows"
        r = requests.get(url, timeout=5)
        return r.json()
    except Exception as e:
        return {}


def trace_path(src_mac, dst_mac):
    try:
        r = requests.post(f"{BASE_URL}/api/trace",
                          json={'src_mac': src_mac, 'dst_mac': dst_mac},
                          timeout=5)
        return r.json()
    except Exception as e:
        return {'error': str(e)}


def print_banner():
    print(c('cyan', """
╔══════════════════════════════════════════════════════╗
║       SDN PATH TRACING TOOL - Validator CLI          ║
║       Mininet + Ryu OpenFlow 1.3                     ║
╚══════════════════════════════════════════════════════╝
"""))


def print_topology():
    """Display current network topology."""
    print(c('bold', "\n[ TOPOLOGY ]"))
    switches = get_switches()
    hosts = get_hosts()

    print(f"  Switches: {len(switches)}")
    for sw in switches:
        print(f"    → s{sw['dpid']}  |  flows: {sw['flow_count']}")

    print(f"\n  Hosts: {len(hosts)}")
    for h in hosts:
        print(f"    → MAC: {h['mac']}  |  Switch: {h['switch']}  |  Port: {h['port']}")
    print()


def print_flow_rules():
    """Display all flow rules across all switches."""
    print(c('bold', "\n[ FLOW RULES ]"))
    rules = get_flow_rules()
    if not rules:
        print(c('yellow', "  No flow rules found yet. Generate traffic first."))
        return
    for dpid, entries in rules.items():
        print(f"\n  Switch s{dpid} ({len(entries)} rules):")
        for i, e in enumerate(entries[-10:]):  # show last 10
            print(f"    [{i+1}] pri={e['priority']} | match={e['match'][:60]}...")
            print(f"         actions={e['actions'][:60]}  @ {e['timestamp']}")


def print_traced_path(result):
    """Pretty print a traced path result."""
    if 'error' in result:
        print(c('red', f"  ✗ Error: {result['error']}"))
        return

    path = result.get('path', [])
    print(c('green', f"\n  ✓ Path traced ({result['hop_count']} switch hops):"))
    print()
    for i, node in enumerate(path):
        icon = '●' if node['type'] == 'host' else '◆'
        color = 'cyan' if node['type'] == 'host' else 'yellow'
        connector = '  │\n  │\n' if i < len(path) - 1 else ''
        print(f"  {c(color, icon)} {c('bold', node['node'])}")
        print(f"     {node['detail']}")
        if connector:
            print(connector, end='')
    print()
    print(f"  Timestamp: {result['timestamp']}")


def interactive_trace():
    """Interactive path tracing."""
    hosts = get_hosts()
    if len(hosts) < 2:
        print(c('yellow', "  Not enough hosts discovered. Run 'pingall' in Mininet first."))
        return

    print(c('bold', "\n[ PATH TRACE ]"))
    print("  Known hosts:")
    for i, h in enumerate(hosts):
        print(f"    [{i}] MAC={h['mac']}  Switch={h['switch']}")

    try:
        src_idx = int(input("\n  Select source host index: "))
        dst_idx = int(input("  Select destination host index: "))
        src_mac = hosts[src_idx]['mac']
        dst_mac = hosts[dst_idx]['mac']
        print(f"\n  Tracing path from {src_mac} → {dst_mac} ...")
        result = trace_path(src_mac, dst_mac)
        print_traced_path(result)
    except (ValueError, IndexError) as e:
        print(c('red', f"  Invalid selection: {e}"))


def auto_validate():
    """Automatically validate all host pairs."""
    print(c('bold', "\n[ AUTO VALIDATION ]"))
    hosts = get_hosts()
    if len(hosts) < 2:
        print(c('yellow', "  Not enough hosts. Run pingall in Mininet CLI first."))
        return

    passed = 0
    failed = 0
    print(f"  Testing {len(hosts) * (len(hosts)-1)} host pairs...\n")
    for src in hosts:
        for dst in hosts:
            if src['mac'] == dst['mac']:
                continue
            result = trace_path(src['mac'], dst['mac'])
            if 'error' in result:
                print(c('red', f"  ✗ {src['mac']} → {dst['mac']}: {result['error']}"))
                failed += 1
            else:
                hops = result.get('hop_count', '?')
                print(c('green', f"  ✓ {src['mac']} → {dst['mac']}: {hops} hops"))
                passed += 1
            time.sleep(0.1)

    print(f"\n  Results: {c('green', str(passed))} passed, {c('red', str(failed))} failed")


def show_history():
    """Show path trace history."""
    print(c('bold', "\n[ TRACE HISTORY ]"))
    try:
        r = requests.get(f"{BASE_URL}/api/history", timeout=5)
        history = r.json().get('history', [])
        if not history:
            print(c('yellow', "  No traces yet."))
            return
        for i, entry in enumerate(history[-20:]):
            status = c('green', '✓') if entry['status'] == 'traced' else c('red', '✗')
            print(f"  [{i+1}] {status} {entry['src_mac']} → {entry['dst_mac']} "
                  f"| {entry.get('hop_count','?')} hops | {entry['timestamp']}")
    except Exception as e:
        print(c('red', f"  Error: {e}"))


def main():
    parser = argparse.ArgumentParser(description='SDN Path Tracer Validator')
    parser.add_argument('--api', default='http://localhost:8080', help='API base URL')
    parser.add_argument('--auto', action='store_true', help='Run automatic validation')
    args = parser.parse_args()

    global BASE_URL
    BASE_URL = args.api

    print_banner()

    if args.auto:
        print_topology()
        print_flow_rules()
        auto_validate()
        show_history()
        return

    # Interactive menu
    while True:
        print(c('bold', "\n[ MENU ]"))
        print("  1) Show topology")
        print("  2) Show flow rules")
        print("  3) Trace a path")
        print("  4) Auto validate all pairs")
        print("  5) Show trace history")
        print("  0) Exit")
        choice = input("\n  Choice: ").strip()

        if choice == '1':
            print_topology()
        elif choice == '2':
            print_flow_rules()
        elif choice == '3':
            interactive_trace()
        elif choice == '4':
            auto_validate()
        elif choice == '5':
            show_history()
        elif choice == '0':
            print(c('cyan', "\n  Goodbye!\n"))
            sys.exit(0)
        else:
            print(c('yellow', "  Invalid choice."))


if __name__ == '__main__':
    main()