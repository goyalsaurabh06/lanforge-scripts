#!/usr/bin/env python3
"""
Run the toolbox workflow from one Python script: client sets, every L3 / L4 / ping suite, and the test combinations
(with port reset), all under one run ID. Each step prints the workflow command it runs.

RUN ID (--run-id, optional):
    Without --run-id, a call with the clients action starts a new run named by date and time
    (run-20261214-213000), and every other call continues the latest run. Each call prints the run ID it uses.
    Give --run-id to name a new run or to go back to an older one.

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
    run          one round of the saved suites given by number with --suites 1,8 (default every suite)
    report       one report of every completed round
    info         everything saved under the run ID (client sets, suites, rounds, reports)
    discard      drop an incomplete step you do not want to retry (its folder is kept)

    lab setup and capture (each one saved as setup #N / capture #N under the run ID):
    radio        configure --radio: --channel (36, 37e, AUTO), --antenna (1x1 .. 4x4, all), --txpower, --country
    vap          virtual AP(s) on --radio broadcasting --ssid (--security, --password), --vap_num, --channel,
                 --bandwidth, --vap_ip / --vap_netmask; with clients after it, the stations join that AP
    vlan         802.1Q VLANs --vlan_ids on --vlan_port, DHCP (or --vlan_ip / --vlan_netmask)
    sniff        capture on --sniff_radio at --sniff_channel (--bandwidth, --sniff_duration, --sniff_filter);
                 the pcap is saved in the step folder

TESTCASE SETTINGS (used when a suite is created):
    --l3 'TEST key=value ...'  tcp udp qos mcast tcp6 udp6: download, upload, multiconn, multiendp, tos, ttl ...
                               (over the script's own: tcp/tcp6 download=5M, udp/udp6/qos download=2M,
                               qos tos=VO,VI,BE,BK)
    --l4 'TEST key=value ...'  http ftp: url_rate, path, dir, url, max_speed, timeout ... (over http url_rate=120,
                               ftp url_rate=60)
    --ping_dest --ping_interval --mcast_group --mcast_port --multicast_tos --file_size
    --clients 2                only these client sets (default every set)
    --again                    create the tests named as new suites even when they are saved (new numbers);
                               their round runs the new suites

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

    # Lab setup: radio channel, a WPA2 VAP + 4 stations on it, VLANs, then a capture during a round
    python3 examples/workflow_api_example.py --run-id lab-004 --mgr 192.168.245.117 --radio 1.1.wiphy0 \
        --channel 36 --antenna 2x2 radio
    python3 examples/workflow_api_example.py --run-id lab-004 --radio 1.1.wiphy0 --ssid lab-ap --channel 36 \
        --bandwidth 80 --password '<wifi-password>' vap
    python3 examples/workflow_api_example.py --run-id lab-004 --stations 4 --radio 1.1.wiphy1 --ssid lab-ap \
        --password '<wifi-password>' clients
    python3 examples/workflow_api_example.py --run-id lab-004 --vlan_port 1.1.eth1 --vlan_ids 10,20 vlan
    python3 examples/workflow_api_example.py --run-id lab-004 --sniff_radio 1.1.wiphy3 --sniff_channel 36 \
        --bandwidth 80 --sniff_duration 30 sniff

    # Single tests: together in one round, or one round each, with or without port reset
    python3 examples/workflow_api_example.py --run-id asus-003 --upstream 1.1.eth3 tcp udp multicast --parallel
    python3 examples/workflow_api_example.py --run-id asus-003 --upstream 1.1.eth3 tcp udp multicast --series
    python3 examples/workflow_api_example.py --run-id asus-003 udp --port_reset --reset_clients 1,5
"""
import argparse
import getpass
import os
import shlex
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))  # the codex_toolbox folder

import toolbox_scenario  # noqa: E402
import toolbox_workflow  # noqa: E402
from toolbox_workflow import Workflow, WorkflowError  # noqa: E402

# Every test the script can run; the "suites" action creates them in this order. Their own settings follow.
TESTS = ["tcp", "udp", "ping", "qos", "mcast", "http", "ftp", "tcp6", "udp6"]
ALIASES = {"multicast": "mcast"}
SUITES = ",".join(TESTS)
L3_SETTINGS = {"tcp": {"download": "5M"}, "udp": {"download": "2M"}, "qos": {"download": "2M", "tos": "VO,VI,BE,BK"},
               "tcp6": {"download": "5M"}, "udp6": {"download": "2M"}}
L4_SETTINGS = {"http": {"url_rate": 120}, "ftp": {"url_rate": 60}}
L3_TESTS, L4_TESTS = ["tcp", "udp", "qos", "mcast", "tcp6", "udp6"], ["http", "ftp"]
# Test-specific toolbox options the script passes through when given (each applies only to its own test)
PASS_THROUGH = ["ping_dest", "ping_interval", "mcast_group", "mcast_port", "multicast_tos", "file_size"]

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
    """--password, else --password-env, else asked. The toolbox gets it by variable name; echoed commands mask it."""
    value = args.password or os.environ.get(args.password_env) or getpass.getpass("Wi-Fi password for %s: " % args.ssid)
    os.environ[args.password_env] = value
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


def latest_file():
    return Path(toolbox_workflow.tb.RESULTS_DIR) / "workflows" / ".latest_run_id"


def choose_run_id(args, actions):
    """--run-id if given; else a new run for clients (named by date and time), else the latest run."""
    if args.run_id:
        return args.run_id, ""
    if "clients" in actions and not args.retry:
        return datetime.now().strftime("run-%Y%m%d-%H%M%S"), " (new run)"
    latest = latest_file()
    if latest.exists():
        return latest.read_text().strip(), " (latest run)"
    saved = sorted(latest.parent.glob("*/scenario_state.json"), key=lambda path: path.stat().st_mtime)
    if saved:
        return saved[-1].parent.name, " (latest run)"
    sys.exit("No run yet: start one with the clients action, or give --run-id")


def overrides(items, allowed, flag):
    """--l3 / --l4 values "TEST key=value ..." -> {test: {key: value}}; a value with spaces stays one value."""
    result = {}
    for item in items or []:
        words = shlex.split(item)
        test = ALIASES.get(words[0], words[0]) if words else ""
        if test not in allowed or len(words) < 2 or not all("=" in word for word in words[1:]):
            sys.exit("%s needs 'TEST key=value ...' with TEST one of %s, not %r" % (flag, " ".join(allowed), item))
        result.setdefault(test, {}).update((key, shlex.quote(value)) for key, value in
                                           (word.split("=", 1) for word in words[1:]))
    return result


def make_suites(wf, args, tests=TESTS):
    """Create the suites of `tests` that the run ID does not have yet (all of them with --again), on every client set
    or --clients. Returns the numbers of the suites created."""
    saved = [suite["test"] for suite in wf.suites()]
    missing = list(tests) if args.again else [test for test in tests if test not in saved]
    if not missing:
        print("Suites already saved under %s: %s" % (wf.run_id, ", ".join(sorted(set(tests), key=TESTS.index))))
        return []
    if not wf.client_sets():
        sys.exit("Make client sets first (the clients action)")
    if not args.upstream:
        sys.exit("Creating the %s suite(s) needs --upstream (e.g. 1.1.eth3)" % ",".join(missing))
    l3, l4 = {}, {}
    for chosen, fixed, extra in ((l3, L3_SETTINGS, args.l3), (l4, L4_SETTINGS, args.l4)):
        for test in missing:
            settings = dict(fixed.get(test, {}), **extra.get(test, {}))
            if settings:
                chosen[test] = settings
    options = {key: getattr(args, key) for key in PASS_THROUGH if getattr(args, key) is not None}
    created = wf.suite(",".join(missing), clients=args.clients, upstream=args.upstream, upload=args.upload,
                       mcast_rate=args.mcast_rate, l3=l3 or None, l4=l4 or None, **options)
    for suite in created:
        print("suite #%d %-6s %3d endpoints on %d clients" % (suite["number"], suite["test"],
                                                            len(suite["endpoints"]), len(suite["ports"])))
    return [suite["number"] for suite in created]


def run_tests(wf, args, tests, name, with_reset):
    """One round of `tests` (testcase names), after creating any missing suite (with --again: new suites, run by
    their numbers)."""
    created = make_suites(wf, args, TESTS if tests == ["all"] else tests)
    run_suites(wf, args, created if args.again else tests, name, with_reset)


def run_suites(wf, args, suites, name, with_reset):
    """One round of saved suites (testcase names or numbers)."""
    # Port-reset rounds default to 90 s: time for every reset and its reconnection.
    options = {"duration": args.duration or ("90s" if with_reset else "30s"), "interval": args.interval,
               "select": args.select, "pass_pct": args.pass_pct}
    if with_reset:
        options.update(reset_clients=args.reset_clients, reset_count=args.reset_count,
                       reset_interval=args.reset_interval, reset_timeout=args.reset_timeout)
    result = wf.run(",".join(map(str, suites)), **options)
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


def lab_setup(wf, args, action):
    """radio / vap / vlan / sniff: one workflow step each (setup #N, capture #N)."""
    def given(**options):
        return {key: value for key, value in options.items() if value is not None}
    if action == "radio":
        if args.radio == "auto":
            sys.exit("radio needs --radio, e.g. 1.1.wiphy0")
        wf.set_radio(args.radio, **given(channel=args.channel, antenna=args.antenna, txpower=args.txpower,
                                         country=args.country))
    elif action == "vap":
        if args.radio == "auto" or not args.ssid:
            sys.exit("vap needs --radio and --ssid")
        secret = password(args) if args.security != "open" else None
        wf.vap(args.radio, args.ssid, **given(num=args.vap_num, security=args.security, password_env=secret,
                                              channel=args.channel, bandwidth=args.bandwidth, ip=args.vap_ip,
                                              netmask=args.vap_netmask))
    elif action == "vlan":
        if not (args.vlan_port and args.vlan_ids):
            sys.exit("vlan needs --vlan_port and --vlan_ids")
        wf.vlan(args.vlan_port, args.vlan_ids, **given(dhcp=not args.vlan_ip or None, ip=args.vlan_ip,
                                                       netmask=args.vlan_netmask))
    elif action == "sniff":
        radio, channel = args.sniff_radio or args.radio, args.sniff_channel or args.channel
        if radio == "auto" or not channel:
            sys.exit("sniff needs --sniff_radio and --sniff_channel")
        wf.sniff(radio, channel, **given(bandwidth=args.bandwidth, duration=args.sniff_duration,
                                         filter=args.sniff_filter))
    done = wf.last["steps"]
    print("%s: %s" % (action, ", ".join(toolbox_scenario.workflow_label(wf.state()["steps"], key) for key in done)))


LAB_ACTIONS = ["radio", "vap", "vlan", "sniff"]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("actions", nargs="+", metavar="ACTION",
                   choices=["clients", "suites"] + TESTS + list(ALIASES) + list(ROUNDS)
                   + ["combinations", "run", "report", "info", "discard"] + LAB_ACTIONS,
                   help="clients, suites, single tests (%s, multicast), named rounds (%s), combinations, report, "
                        "run, info, discard" % (", ".join(TESTS), ", ".join(ROUNDS)))
    p.add_argument("--run-id", help="the run to use (default: a new run for clients, else the latest run)")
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
    g.add_argument("--password", help="Wi-Fi password for --ssid (or set --password-env; asked if neither)")
    g.add_argument("--password-env", default="WIFI_PASSWORD",
                   help="environment variable holding the Wi-Fi password (default WIFI_PASSWORD; asked if unset)")
    g.add_argument("--server_ip", help="LANforge IP reachable from Android phones (with --connect_real)")
    g = p.add_argument_group("lab setup and capture (radio, vap, vlan, sniff)")
    g.add_argument("--channel", help="radio / VAP channel: 6, 36, 149, 37e (6 GHz) or AUTO")
    g.add_argument("--antenna", help="radio antennas in use: 1x1, 2x2, 3x3, 4x4, 8x8 or all")
    g.add_argument("--txpower", help="radio tx power in dBm, or DEFAULT")
    g.add_argument("--country", type=int, help="radio country code number, e.g. 840 (default: keep)")
    g.add_argument("--bandwidth", help="VAP / capture width in MHz: 20, 40, 80, 160, 320")
    g.add_argument("--vap_num", type=int, help="VAPs on --radio (default 1)")
    g.add_argument("--vap_ip", help="static IP of the first VAP (the next ones count up)")
    g.add_argument("--vap_netmask", help="VAP netmask (default 255.255.255.0)")
    g.add_argument("--vlan_port", help="parent port for VLANs, e.g. 1.1.eth1")
    g.add_argument("--vlan_ids", help="VLAN IDs, e.g. 10,20")
    g.add_argument("--vlan_ip", help="static IP of the first VLAN (default DHCP)")
    g.add_argument("--vlan_netmask", help="VLAN netmask (default 255.255.255.0)")
    g.add_argument("--sniff_radio", help="radio to capture on, e.g. 1.1.wiphy3 (default --radio)")
    g.add_argument("--sniff_channel", help="capture channel (default --channel)")
    g.add_argument("--sniff_duration", type=int, help="capture seconds (default 60)")
    g.add_argument("--sniff_filter", help='capture filter, e.g. "type mgt subtype beacon"')
    g = p.add_argument_group("suites")
    g.add_argument("--upstream", help="upstream port for the suites, e.g. 1.1.eth3")
    g.add_argument("--upload", default="1M", help="upload rate per client (default 1M)")
    g.add_argument("--mcast_rate", default="1M", help="multicast rate (default 1M)")
    g.add_argument("--l3", action="append", metavar="'TEST key=value ...'",
                   help="L3 settings for one test (tcp udp qos mcast tcp6 udp6), e.g. 'tcp download=20M multiconn=4'; "
                        "repeat per test")
    g.add_argument("--l4", action="append", metavar="'TEST key=value ...'",
                   help="L4 settings for one test (http ftp), e.g. 'ftp url_rate=30 path=/big.bin'; repeat per test")
    g.add_argument("--ping_dest", help="ping destination (default the --upstream port's IP)")
    g.add_argument("--ping_interval", type=float, help="seconds between pings (default 1)")
    g.add_argument("--mcast_group", help="multicast group (default 224.9.9.9)")
    g.add_argument("--mcast_port", type=int, help="multicast UDP port (default 9999)")
    g.add_argument("--multicast_tos", help="multicast marking (default VO)")
    g.add_argument("--file_size", help="ftp: recreate the upstream test file at this size, e.g. 10MB")
    g.add_argument("--clients", help="client set numbers for new suites, e.g. 2 (default every set)")
    g.add_argument("--again", action="store_true",
                   help="create the tests named as new suites even when they are saved; their round runs them")
    g = p.add_argument_group("rounds")
    mode = g.add_mutually_exclusive_group()
    mode.add_argument("--parallel", action="store_true", help="single tests named together run as one round (default)")
    mode.add_argument("--series", action="store_true", help="single tests run one round each, in the order given")
    g.add_argument("--port_reset", action="store_true", help="port-reset --reset_clients during single-test rounds")
    g.add_argument("--create_only", action="store_true",
                   help="only create the CXs of the single tests named (kept stopped); run them in a later call")
    g.add_argument("--duration", help="sampling time per round (default 30s; 90s with port reset)")
    g.add_argument("--interval", type=float, default=2, help="seconds between samples (default 2)")
    g.add_argument("--select", help="client positions for the round, e.g. 1,5 (default every client)")
    g.add_argument("--pass_pct", type=float, help="success threshold %% for the round (default 80)")
    g.add_argument("--suites", help="suite numbers for the run action, e.g. 1,8 (default every suite)")
    g.add_argument("--reset_clients", default="1", help="client positions to port-reset (default 1)")
    g.add_argument("--reset_count", type=int, default=2, help="resets per client (default 2)")
    g.add_argument("--reset_interval", type=float, default=20, help="seconds before each reset (default 20)")
    g.add_argument("--reset_timeout", type=float, default=60, help="seconds allowed to reconnect (default 60)")
    args = p.parse_intermixed_args()  # actions may come before, between, or after the options
    args.l3, args.l4 = overrides(args.l3, L3_TESTS, "--l3"), overrides(args.l4, L4_TESTS, "--l4")

    actions = [ALIASES.get(action, action) for action in args.actions]
    run_id, note = choose_run_id(args, actions)
    wf = Workflow(run_id, mgr=args.mgr, echo=True, retry_incomplete=args.retry)
    print("Run ID: %s%s" % (run_id, note))
    latest_file().parent.mkdir(parents=True, exist_ok=True)
    latest_file().write_text(run_id + "\n")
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
            elif action == "run":
                run_suites(wf, args, (args.suites or "all").split(","), "suites " + (args.suites or "all"),
                           args.port_reset)
            elif action == "combinations":
                for name in ROUNDS:
                    run_round(wf, args, name)
            elif action == "report":
                print("report #%d: %s" % (wf.report()["number"], wf.reports()[-1]["report"]))
            elif action == "info":
                toolbox_scenario.print_workflow_info(wf.state(), wf.folder)
            elif action == "discard":
                wf.discard()
            elif action in LAB_ACTIONS:
                lab_setup(wf, args, action)
    except WorkflowError as error:
        sys.exit("\n%s\nFix the cause and run the same action again with --retry, or drop the step with the "
                 "discard action." % error)


if __name__ == "__main__":
    main()
