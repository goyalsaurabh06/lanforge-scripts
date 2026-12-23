#!/usr/bin/env python3
"""
Run the toolbox workflow from one Python script: client sets, every L3 / L4 / ping suite, and the test combinations
(with port reset), all under one run ID. Each step prints the workflow command it runs.

ACTIONS (run in the order given; any subset, any later time, same run ID):
    clients      client set #1 = virtual stations (--stations N new, or --existing ports),
                 client set #2 = real devices (--real names; --connect_real configures them on --ssid first)
    suites       create the suites that do not exist yet: tcp udp ping qos mcast http ftp tcp6 udp6
                 (CXs on every client set, saved and kept stopped)

    single tests (any of them, in any order; a missing suite is created first, which needs --upstream):
    tcp  udp  ping  qos  mcast (or multicast)  http  ftp  tcp6  udp6
                 --parallel (default): all tests named in the call run together as one round
                 --series:             one round per test, in the order given
                 --port_reset:         port-reset --reset_clients while the round(s) run
                 --create_only:        only create the CXs of the tests named (saved, kept stopped); run later

    named rounds:
    tcp-ping     round: tcp + ping
    l3           round: tcp, udp, qos, mcast together
    l4           round: http, ftp together
    ping-reset   round: ping while --reset_clients are port-reset
    ipv6         round: tcp6, udp6
    all          round: every suite together, with port reset
    combinations every round above, one after another
    report       one report of every completed round
    info         everything saved under the run ID (client sets, suites, rounds, reports)
    discard      drop an incomplete step you do not want to retry (its folder is kept)

    clients is skipped when the run ID already has client sets, and existing suites are never created twice,
    so the script can be run again.
    If a step stops partway, fix the cause and repeat the action with --retry, or use the discard action.

EXAMPLES:
    cd lanforge-scripts/py-scripts/codex_toolbox
    export WIFI_PASSWORD='...'

    # Everything in one go: existing stations + real laptops, all suites, all combinations, report
    python3 examples/workflow_api_example.py --run-id asus-002 --mgr 192.168.245.117 --upstream 1.1.eth3 \\
        --existing 1.1.sta0000,1.1.sta0001,1.1.sta0002,1.1.sta0003 \\
        --real test99-Latitude-5480,user-HP-ProBook-445R-G6,mackbooir02sAir,lanforges-MBP \\
        clients suites combinations report

    # Step by step: 4 new stations on the SSID, then suites, then chosen rounds later
    python3 examples/workflow_api_example.py --run-id asus-003 --mgr 192.168.245.117 --upstream 1.1.eth3 \\
        --stations 4 --radio 1.1.wiphy0 --ssid ASUS_70_GT6 clients
    python3 examples/workflow_api_example.py --run-id asus-003 --upstream 1.1.eth3 suites
    python3 examples/workflow_api_example.py --run-id asus-003 l3 l4 --duration 60s
    python3 examples/workflow_api_example.py --run-id asus-003 ping-reset --reset_clients 1,2
    python3 examples/workflow_api_example.py --run-id asus-003 report info

    # Create the CXs of chosen tests first, run them later
    python3 examples/workflow_api_example.py --run-id asus-003 --upstream 1.1.eth3 tcp udp multicast --create_only
    python3 examples/workflow_api_example.py --run-id asus-003 tcp udp --series

    # Single tests: together in one round, or one round each, with or without port reset
    python3 examples/workflow_api_example.py --run-id asus-003 --upstream 1.1.eth3 tcp udp multicast --parallel
    python3 examples/workflow_api_example.py --run-id asus-003 --upstream 1.1.eth3 tcp udp multicast --series
    python3 examples/workflow_api_example.py --run-id asus-003 udp --port_reset --reset_clients 1,5
"""
import argparse
import getpass
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))  # the codex_toolbox folder

import toolbox_scenario  # noqa: E402
from toolbox_workflow import Workflow, WorkflowError  # noqa: E402

# Every test the script can run; the "suites" action creates them in this order. Their own settings follow.
TESTS = ["tcp", "udp", "ping", "qos", "mcast", "http", "ftp", "tcp6", "udp6"]
ALIASES = {"multicast": "mcast"}
SUITES = ",".join(TESTS)
L3_SETTINGS = {"tcp": {"download": "5M"}, "udp": {"download": "2M"}, "qos": {"download": "2M", "tos": "VO,VI,BE,BK"},
               "tcp6": {"download": "5M"}, "udp6": {"download": "2M"}}
L4_SETTINGS = {"http": {"url_rate": 120}, "ftp": {"url_rate": 60}}

# Rounds: name -> (suites by testcase name, uses port reset)
ROUNDS = {
    "tcp-ping":   ("tcp,ping", False),
    "l3":         ("tcp,udp,qos,mcast", False),
    "l4":         ("http,ftp", False),
    "ping-reset": ("ping", True),
    "ipv6":       ("tcp6,udp6", False),
    "all":        ("all", True),
}


def password(args):
    value = os.environ.get(args.password_env)
    if not value:
        value = getpass.getpass("Wi-Fi password for %s: " % args.ssid)
        os.environ[args.password_env] = value  # passed to the toolbox by variable name, never on the command line
    return args.password_env


def make_clients(wf, args):
    """Client set #1 (virtual stations) and #2 (real devices); skipped when the run ID already has client sets."""
    if wf.client_sets():
        print("Client sets already saved under %s: %d. Skipping." % (wf.run_id, len(wf.client_sets())))
        return
    if args.stations:
        if not args.ssid:
            sys.exit("--stations needs --ssid")
        wf.stations(num=args.stations, radio=args.radio, ssid=args.ssid, security=args.security,
                    password_env=password(args))
    elif args.existing:
        wf.save_clients(device_list=args.existing)
    if args.real:
        if args.connect_real:
            if not args.ssid:
                sys.exit("--connect_real needs --ssid")
            wf.connect(names=args.real, ssid=args.ssid, security=args.security, password_env=password(args),
                       server_ip=args.server_ip)
        else:
            wf.save_clients(names=args.real)
    if not wf.client_sets():
        sys.exit("Give --stations N, --existing PORTS and/or --real NAMES to make client sets")
    for item in wf.client_sets():
        print("client set #%d: %s" % (item["number"], ", ".join(port["name"] for port in item["ports"])))


def make_suites(wf, args, tests=TESTS):
    """Create the suites of `tests` that the run ID does not have yet, on every client set."""
    saved = [suite["test"] for suite in wf.suites()]
    missing = [test for test in tests if test not in saved]
    if not missing:
        print("Suites already saved under %s: %s" % (wf.run_id, ", ".join(sorted(set(tests), key=TESTS.index))))
        return
    if not wf.client_sets():
        sys.exit("Make client sets first (the clients action)")
    if not args.upstream:
        sys.exit("Creating the %s suite(s) needs --upstream (e.g. 1.1.eth3)" % ",".join(missing))
    l3 = {test: settings for test, settings in L3_SETTINGS.items() if test in missing}
    l4 = {test: settings for test, settings in L4_SETTINGS.items() if test in missing}
    for suite in wf.suite(",".join(missing), upstream=args.upstream, upload=args.upload, mcast_rate=args.mcast_rate,
                          l3=l3 or None, l4=l4 or None):
        print("suite #%d %-6s %3d endpoints on %d clients" % (suite["number"], suite["test"],
                                                            len(suite["endpoints"]), len(suite["ports"])))


def run_tests(wf, args, tests, name, with_reset):
    """One round of `tests` (testcase names), after creating any missing suite."""
    make_suites(wf, args, TESTS if tests == ["all"] else tests)
    # Port-reset rounds default to 90 s: time for every reset and its reconnection.
    options = {"duration": args.duration or ("90s" if with_reset else "30s"), "interval": args.interval}
    if with_reset:
        options.update(reset_clients=args.reset_clients, reset_count=args.reset_count,
                       reset_interval=args.reset_interval, reset_timeout=args.reset_timeout)
    result = wf.run(",".join(tests), **options)
    print("round #%d (%s): %s, %s%%" % (result["number"], name, result["verdicts"], result["success_pct"]))


def run_round(wf, args, name):
    suites, with_reset = ROUNDS[name]
    run_tests(wf, args, suites.split(","), name, with_reset)


def run_single_tests(wf, args, tests):
    """The single tests named in this call: one round together (--parallel) or one round each (--series)."""
    if args.series:
        for test in tests:
            run_tests(wf, args, [test], test, args.port_reset)
    else:
        run_tests(wf, args, tests, "+".join(tests), args.port_reset)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("actions", nargs="+", metavar="ACTION",
                   choices=["clients", "suites"] + TESTS + list(ALIASES) + list(ROUNDS)
                   + ["combinations", "report", "info", "discard"],
                   help="clients, suites, single tests (%s, multicast), named rounds (%s), combinations, report, "
                        "info, discard" % (", ".join(TESTS), ", ".join(ROUNDS)))
    p.add_argument("--run-id", required=True, help="the one name for this run; every later call uses it")
    p.add_argument("--mgr", help="LANforge manager (first call only; saved under the run ID)")
    p.add_argument("--retry", action="store_true", help="the first action repeats the step that was interrupted")
    g = p.add_argument_group("clients")
    g.add_argument("--stations", type=int, help="create this many new virtual stations (client set #1)")
    g.add_argument("--radio", default="auto", help="radio(s) for new stations, e.g. 1.1.wiphy0 (default auto)")
    g.add_argument("--existing", help="existing virtual station ports instead of new ones, comma-separated")
    g.add_argument("--real", help="real devices by name, port or serial, comma-separated (next client set)")
    g.add_argument("--connect_real", action="store_true", help="configure the real devices on --ssid first")
    g.add_argument("--ssid", help="network for new stations / --connect_real")
    g.add_argument("--security", default="wpa2", help="open | wpa2 | wpa3 ... (default wpa2)")
    g.add_argument("--password-env", default="WIFI_PASSWORD",
                   help="environment variable holding the Wi-Fi password (default WIFI_PASSWORD; asked if unset)")
    g.add_argument("--server_ip", help="LANforge IP reachable from Android phones (with --connect_real)")
    g = p.add_argument_group("suites")
    g.add_argument("--upstream", help="upstream port for the suites, e.g. 1.1.eth3")
    g.add_argument("--upload", default="1M", help="upload rate per client (default 1M)")
    g.add_argument("--mcast_rate", default="1M", help="multicast rate (default 1M)")
    g = p.add_argument_group("rounds")
    mode = g.add_mutually_exclusive_group()
    mode.add_argument("--parallel", action="store_true", help="single tests named together run as one round (default)")
    mode.add_argument("--series", action="store_true", help="single tests run one round each, in the order given")
    g.add_argument("--port_reset", action="store_true", help="port-reset --reset_clients during single-test rounds")
    g.add_argument("--create_only", action="store_true",
                   help="only create the CXs of the single tests named (kept stopped); run them in a later call")
    g.add_argument("--duration", help="sampling time per round (default 30s; 90s with port reset)")
    g.add_argument("--interval", type=float, default=2, help="seconds between samples (default 2)")
    g.add_argument("--reset_clients", default="1", help="client positions to port-reset (default 1)")
    g.add_argument("--reset_count", type=int, default=2, help="resets per client (default 2)")
    g.add_argument("--reset_interval", type=float, default=20, help="seconds before each reset (default 20)")
    g.add_argument("--reset_timeout", type=float, default=60, help="seconds allowed to reconnect (default 60)")
    args = p.parse_intermixed_args()  # actions may come before, between, or after the options

    wf = Workflow(args.run_id, mgr=args.mgr, echo=True, retry_incomplete=args.retry)
    actions = [ALIASES.get(action, action) for action in args.actions]
    singles = list(dict.fromkeys(action for action in actions if action in TESTS))
    try:
        for index, action in enumerate(actions):
            if action in TESTS:
                if actions.index(action) == index and action == singles[0]:  # all single tests run here, once
                    if args.create_only:
                        print("\n=== create %s (CXs only, kept stopped) ===" % " ".join(singles))
                        make_suites(wf, args, singles)
                    else:
                        mode = "series" if args.series else "parallel"
                        print("\n=== %s (%s%s) ===" % (" ".join(singles), mode,
                                                       ", port reset" if args.port_reset else ""))
                        run_single_tests(wf, args, singles)
                continue
            print("\n=== %s ===" % action)
            if action == "clients":
                make_clients(wf, args)
            elif action == "suites":
                make_suites(wf, args)
            elif action in ROUNDS:
                run_round(wf, args, action)
            elif action == "combinations":
                for name in ROUNDS:
                    run_round(wf, args, name)
            elif action == "report":
                print("report #%d: %s" % (wf.report()["number"], wf.reports()[-1]["report"]))
            elif action == "info":
                toolbox_scenario.print_workflow_info(wf.state(), wf.folder)
            elif action == "discard":
                wf.discard()
    except WorkflowError as error:
        sys.exit("\n%s\nFix the cause and run the same action again with --retry, or drop the step with the "
                 "discard action." % error)


if __name__ == "__main__":
    main()
