#!/usr/bin/env python3
"""
NAME: toolbox_check.py

PURPOSE:
    Check the toolbox folder works where it is (e.g. after moving it): the scripts import, every command's --help
    parses, and the core logic gives known answers on fixed data. With --mgr it also reads (never changes) the
    LANforge: clients, endpoints, attenuators; with --robot_ip the robot's pose / battery.
    Exit 0 when every check passed.

EXAMPLES:
    tools/toolbox_check.py                                   # offline only
    tools/toolbox_check.py --mgr 10.28.3.23 --robot_ip 10.28.3.238
    LANFORGE_SCRIPTS=/path/to/lanforge-scripts tools/toolbox_check.py   # folder moved outside lanforge-scripts
"""
import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # the toolbox (this file is in toolbox/tools/)
ROOT = os.path.abspath(os.environ.get("LANFORGE_SCRIPTS") or os.path.join(HERE, "..", ".."))  # lanforge-scripts
for _p in (HERE, ROOT):
    if _p not in sys.path:
        sys.path.insert(0 if _p == HERE else len(sys.path), _p)
if not os.path.isdir(os.path.join(ROOT, "py-json")):
    raise SystemExit("lanforge-scripts not found at %s: keep this folder in lanforge-scripts/py-scripts/ or set "
                     "LANFORGE_SCRIPTS=/path/to/lanforge-scripts" % ROOT)

RESULTS = []


def check(name, fn):
    """Run one check; a check passes when fn() returns something truthy without raising."""
    try:
        detail = fn()
        ok = bool(detail)
    except BaseException as e:  # SystemExit from argparse / scripts counts as a failure too
        ok, detail = False, "%s: %s" % (type(e).__name__, e)
    RESULTS.append(ok)
    print("%-4s %-44s %s" % ("PASS" if ok else "FAIL", name, "" if detail is True else str(detail)[:110]))
    return ok


def helps():
    """Every command of every toolbox script answers --help (exit 0)."""
    cmds = [["lf_l3_l4_toolbox.py"]] + [["lf_l3_l4_toolbox.py", c] for c in (
        "stations", "groups", "profiles", "dut", "create", "start", "stop", "delete", "list", "monitor", "test", "run",
        "suite", "roam")] + \
        [["lf_l3_l4_toolbox.py", "roam", m] for m in ("attenuators", "robot")] + \
        [["lf_create_station.py"]] + [["lf_create_station.py", c] for c in
                                      ("list", "radios", "create", "connect", "disconnect", "delete", "groups",
                                       "profiles", "dut")] + \
        [["toolbox_roaming_standalone.py", m] for m in ("attenuators", "robot")] + [["lf_l3_l4_report.py"]]
    bad = [" ".join(c) for c in cmds if subprocess.run(
        [sys.executable, os.path.join(HERE, c[0])] + c[1:] + ["--help"],
        capture_output=True).returncode != 0]
    return "all %d" % len(cmds) if not bad else (_ for _ in ()).throw(AssertionError("failed: %s" % bad))


def groups(tb, cs):
    """Groups / profiles: inline + files (written to a temp folder), DeviceConfig profile.csv, per-group tests."""
    import tempfile
    d = tempfile.mkdtemp()
    a = argparse.Namespace(group_file=d + "/g.csv", profile_file=d + "/p.csv", mgr="10.0.0.1", group_name="g5,g2",
                           profile_name="p5", group=["g5=1.1.sta0000,android,+4@1.2", "g2=lin-16"],
                           profile=['p5 ssid=lab security=wpa2 passwd="a b" bssid=2E:B7:7C:E1:BC:4B mode=12'])
    cs.save_groups_profiles(a, *cs.load_groups(a))
    a.group, a.profile, a.use_bssid = None, None, None  # from the files now
    assert all("bssid" not in e["cfg"] for e in cs.group_plan(a))  # BSSID stored, used only with --use_bssid
    a.use_bssid = "all"
    plan = cs.group_plan(a)
    a.use_bssid = "g2"
    assert ["bssid" in e["cfg"] for e in cs.group_plan(a)] == [False, True]
    assert [(e["group"], e["members"], e["new"], e["cfg"]["passwd"], e["cfg"]["bssid"]) for e in plan] == [
        ("g5", ["1.1.sta0000", "android"], [(4, "1.2")], "a b", "2E:B7:7C:E1:BC:4B"),
        ("g2", ["lin-16"], [], "a b", "2E:B7:7C:E1:BC:4B")]
    with open(d + "/profile.csv", "w") as f:  # DeviceConfig's layout, rows of two LANforges
        f.write("Profile,Lanforge,enc,ssid,passwd,key_management\nn1,10.0.0.1,wpa2,lab,pw,DEFAULT\nn2,9.9.9.9,open,x,,\n")
    assert cs.read_profiles(d + "/profile", "10.0.0.1") == {"n1": {"profile": "n1", "security": "wpa2",
                                                                   "passwd": "pw", "ieee80211w": 1, "ssid": "lab"}}
    t = argparse.Namespace(group_name="g5,g2", group_tests=["g5=http,video"], tests=["udp"])
    tb.plan_tests(t)
    t.group_ports = {"g5": ["1.1.sta0000", "1.9.wlan0"], "g2": ["1.16.sta0"]}
    assert tb.test_targets(t, t.tests, [], {"1.9.wlan0": "Android"}) == [
        ("udp", ["1.16.sta0"]), ("http", ["1.1.sta0000", "1.9.wlan0"]), ("video", ["1.9.wlan0"])]  # app: Android
    assert tb.test_targets(t, t.tests, [], {}) == [  # no phone: video left out
        ("udp", ["1.16.sta0"]), ("http", ["1.1.sta0000", "1.9.wlan0"])]
    clients = [{"kind": "virtual", "os": "LANforge", "port": "1.1.sta0000", "name": "sta0000", "ssid": "lab"},
               {"kind": "real", "os": "Android", "port": "1.30.wlan0", "name": "pixel", "serial": "R5CT1"},
               {"kind": "real", "os": "Linux", "port": "1.16.wlan0", "name": "lin-16"}]
    assert cs.pick_members(clients, "3,1-2 android +2@1.2") == ["1.16.wlan0", "1.1.sta0000", "R5CT1", "+2@1.2"]
    assert cs.pick_members(clients, "lab") == ["1.1.sta0000"]
    a = argparse.Namespace(dut_name="AP1", ssid="lab", passwd="pw", security="wpa2", bssid=None, ssid_idx=1,
                           as_profile=None, lanforge=False)
    assert cs.make_dut(None, a)["AP1-1"]["dut"] == "AP1"
    return "groups, picks, DUT, profiles, DeviceConfig profile.csv, per-group tests"


def port_reset(tb):
    """PortReset on a fake LANforge: a virtual station down 1 s, a Windows laptop never back, one that never drops."""
    import tempfile
    import time
    down = {"1.1.sta0000": 1.0, "1.40.wlan0": 99, "1.1.sta0001": 0}

    class LF:
        t = {}

        def reset_port(self, p):
            self.t[p] = time.time()
        admin_down = reset_port

        def admin_up(self, p):
            pass

        def json_get(self, url):
            return {"interfaces": [{p: {"ip": "0.0.0.0" if p in self.t and time.time() - self.t[p] < d else "10.0.0.5",
                                        "ssid": "lab"}} for p, d in down.items()]}
    clients = [{"kind": "virtual", "os": "LANforge", "port": "1.1.sta0000", "name": "a"},
               {"kind": "real", "os": "Windows", "port": "1.40.wlan0", "name": "b"},
               {"kind": "virtual", "os": "LANforge", "port": "1.1.sta0001", "name": "c"}]
    cs = tb.lf_create_station  # wifi_port reads the clients through lf_create_station.list_clients
    orig, tb.list_clients = tb.list_clients, lambda lf: clients
    orig_cs, cs.list_clients = cs.list_clients, tb.list_clients
    try:
        args = argparse.Namespace(reset_count=1, reset_interval=0, reset_timeout=3, reset_clients=None)
        pr = tb.PortReset(LF(), args, [c["port"] for c in clients], tempfile.mkdtemp() + "/r.csv")
        pr.run()
        ok, rows = tb.rp.port_reset_summary(pr.rows, [c["port"] for c in pr.clients], 80)
    finally:
        tb.list_clients, cs.list_clients = orig, orig_cs
    assert ok == {"1.1.sta0000 port_reset": True, "1.40.wlan0 port_reset": False, "1.1.sta0001 port_reset": True}
    assert 0.9 <= rows[0]["max reconnect s"] <= 2.5 and rows[2]["max reconnect s"] == ""
    return "reset_port / admin down-up, reconnect time, not back, no drop"


def generic(tb):
    """Generic tab: ping command per OS (as GenCreationGUI), --gen_cmd placeholders, ping verdict."""
    class LF:
        cmds = []

        def json_post(self, url, data, **kw):
            if url.endswith("set_gen_cmd"):
                self.cmds.append(data["command"])

        def json_get(self, url):
            return {"interface": {"ip": "192.168.1.1" if "eth3" in url else "10.0.0.7"}}
    a = argparse.Namespace(ping_dest=None, upstream="1.1.eth3", ping_interval=1, gen_cmd="iperf3 -c {dest} -B {ip}")
    g = tb.GenTest(LF(), a)
    g.wait = lambda names: True
    assert g.create(["1.1.sta0000", "1.30.wlan0", "1.40.wlan0", "1.50.en0"], {
        "1.30.wlan0": "Android", "1.40.wlan0": "Windows", "1.50.en0": "macOS"}, "ping")[0] == "1_sta0000_ping_gen"
    g.create(["1.1.sta0000"], {}, "generic")
    assert LF.cmds == ["lfping -I sta0000 -i 1 192.168.1.1", "ping -i 1 192.168.1.1",
                       "py lfping.py -S 10.0.0.7 -n -1 -dest_ip 192.168.1.1", "lfping -b en0 -i 1 192.168.1.1",
                       "iperf3 -c 192.168.1.1 -B 10.0.0.7"]
    v = tb.rp.verdict_gen({"first": {"gen.tx pkts": 10}, "last": {"gen.tx pkts": 70, "gen.rx pkts": 57,
                                                                  "gen.last results": "x time=2.0 ms\ny time=4.0 ms"}})
    assert (round(v["pct"]), v["rtt ms"], "ping" in tb.GenTest.TESTS, tb.kind_of("1_sta0000_ping_gen")) == (
        95, 3.0, True, "gen")
    return "ping per OS, --gen_cmd, verdict"


def logic(tb, rs):
    """Known answers: rate/size spans, endpoint names, verdicts, cycles, roam detection, attenuator steps."""
    import csv
    import os
    import tempfile
    import time
    cs = tb.lf_create_station
    radios = [{"radio": "1.1.wiphy0", "free": 3}, {"radio": "1.2.wiphy0", "free": 5}]
    assert cs.station_count("max") == "max" and cs.station_count("4") == 4
    assert cs.station_start("auto") == "auto" and cs.station_start("7") == 7
    assert sum(row["free"] for row in cs.selected_radios(radios, "1.2")) == 5
    parsed = tb.parse_args(["--mgr", "10.0.0.1", "suite", "http", "--num", "max", "--ssid", "lab"])
    assert (parsed.num, parsed.radio, parsed.prefix, parsed.start) == ("max", "auto", "sta", "auto")
    named = tb.parse_args(["--mgr", "10.0.0.1", "suite", "http,ftp,tcp", "--device_list", "all"])
    assert tb.dynamic_csv_name(named) == "l3_l4_suite_http-ftp-tcp_parallel.csv"
    class NamesLF:
        def json_get(self, url):
            return {"interfaces": [{"1.1.sta0000": {}}, {"1.1.sta0002": {}}]}
    assert cs.free_station_names(NamesLF(), "1.1.wiphy0", 2) == ["1.1.sta0001", "1.1.sta0003"]
    original_list_radios = cs.list_radios
    cs.list_radios = lambda lf: [{"radio": "1.1.wiphy0", "free": 0}]
    try:
        no_room = argparse.Namespace(num="max", radio="auto", yes=True, prefix="sta", start="auto", mode=0)
        assert cs.create_from_args(None, no_room) == []
    finally:
        cs.list_radios = original_list_radios

    class SlowLayer:
        def stats(self):
            time.sleep(0.1)
            return {"endpoint": {"value": 1}}

    class SlowLF:
        def json_get(self, url):
            time.sleep(0.1)
            return {"interfaces": [{"1.1.sta0000": {"alias": "sta0000"}}]}

    concurrent_monitor = object.__new__(tb.Monitor)
    concurrent_monitor.samplers = {"l3": SlowLayer(), "l4": SlowLayer()}
    concurrent_monitor.layers = {"l3": SlowLayer, "l4": SlowLayer}
    concurrent_monitor.unavailable = set()
    concurrent_monitor.lf = SlowLF()
    concurrent_monitor.events = []
    started = time.monotonic()
    endpoint_stats, port_stats = concurrent_monitor.stats()
    assert time.monotonic() - started < 0.22
    assert endpoint_stats and "1.1.sta0000" in port_stats
    fault_monitor = object.__new__(tb.Monitor)
    fault_monitor.pmap = {"1_sta0000_http_l4": "1.1.sta0000"}
    fault_monitor.client_names = {"1.1.sta0000": "sta0000"}
    fault_monitor.name_kinds = {"1_sta0000_http_l4": "l4"}
    fault_monitor.faults, fault_monitor.missing_streak, fault_monitor.faults_dirty = {}, {}, False
    fault_monitor.record_missing_endpoints(["1_sta0000_http_l4"], "2026-11-26 10:00:00")
    fault_monitor.record_missing_endpoints(["1_sta0000_http_l4"], "2026-11-26 10:00:01")
    fault_monitor.record_missing_endpoints([], "2026-11-26 10:00:02")
    fault = fault_monitor.faults["1_sta0000_http_l4"]
    assert (fault["client"], fault["traffic"], fault["occurrences"], fault["max consecutive"],
            fault["recovered"]) == ("1.1.sta0000", "http", 2, 2, "yes")
    fault_monitor.fault_csv = os.path.join(tempfile.mkdtemp(), "sample_faults.csv")
    fault_monitor.pings, fault_monitor.wifi, fault_monitor.rows, fault_monitor.events = [], [], [], []
    fault_monitor.save()
    with open(fault_monitor.fault_csv, newline="") as fault_file:
        written_fault = next(csv.DictReader(fault_file))
    assert written_fault["client name"] == "sta0000" and written_fault["reason"] == \
        "endpoint missing from LANforge stats"
    noisy = __import__("logging").LogRecord("lf", 40, "/tmp/LFRequest.py", 396, "full response", (), None)
    normal = __import__("logging").LogRecord("toolbox", 40, "/tmp/toolbox.py", 1, "error", (), None)
    assert not tb.RuntimeLFRequestFilter().filter(noisy) and tb.RuntimeLFRequestFilter().filter(normal)
    assert tb.L3Test.span("500K-2M") == (500000, 2000000) and tb.L3Test.span("-1") == (-1, -1)
    assert (tb.kind_of("2_sta10_udp-VO-c2_l3"), tb.token_of("2_sta10_udp-VO-c2_l3")) == ("l3", "udp-VO-c2")
    assert tb.kind_of("1_sta0000_http_l4") == "l4" and tb.token_of("1_eth3_mcast-tx_l3") == "mcast-tx"
    e = {"first": {}, "last": {"l3.a.min rate": 1e6, "l3.b.min rate": 2e6}, "rt": {
        "l3.a.rx rate (last)": (19e6, 10), "l3.b.rx rate (last)": (9.5e6, 10)}}
    assert round(tb.rp.verdict_l3(e)["pct"]) == 95
    counters = tb.rp.L4Counters()
    counters.add({"l4.bytes-rd": 1_000_000, "l4.total-urls": 20, "l4.total-err": 2}, at=0)
    counters.add({"l4.bytes-rd": 2_000_000, "l4.total-urls": 26, "l4.total-err": 3}, at=2)
    counters.add({}, at=5)  # a missing reply is not a reset
    counters.add({"l4.bytes-rd": 500_000, "l4.total-urls": 4, "l4.total-err": 0}, at=10)
    measured = tb.rp.verdict_l4({"l4": counters})
    assert measured["pct"] == 90 and measured["dl"][0] == 1_200_000
    assert counters.last["bytes-rd"] == 500_000 and counters.total["bytes-rd"] == 1_500_000
    assert tb.rp.verdict_l4({"l4": counters, "min_rate": 2_000_000})["pct"] == 60
    assert tb.rp.verdict_l4({"l4": counters, "test": "video"})["pct"] == 0  # playlist traffic
    assert tb.rp.verdict_l4({"l4": counters, "test": "video", "video_played": True})["pct"] == 90
    assert not tb.rp.verdict_l4({"l4": counters, "direction": "ul"})["verified"]
    counters = tb.rp.L4Counters()
    counters.add({"l4.bytes-rd": 0, "l4.bytes-wr": 0, "l4.total-urls": 0}, at=0)
    counters.add({"l4.bytes-rd": 100, "l4.bytes-wr": 500, "l4.total-urls": 0}, at=10)
    assert tb.rp.verdict_l4({"l4": counters, "test": "video"})["pct"] == 100  # app reports bytes without URLs
    assert tb.rp.verdict_l4({"l4": counters, "direction": "ul"})["ul"][0] == 400
    assert rs.cycle_path(["1", "2", "3"], None, 2) == ["1", "2", "3", "1", "2", "3", "1"]
    assert rs.cycle_path(["1", "2", "1"], None, 2) == ["1", "2", "1", "2", "1"]
    a, b = "AA:BB:CC:00:00:01", "AA:BB:CC:00:00:02"
    track = [{"time": i, "timestamp": i, "client": "c", "where": "", "ap": ap, "channel": "", "signal": "",
              "ip": "1.2.3.4" if ap.count(":") == 5 else "", "rx Mbps": rx}
             for i, (ap, rx) in enumerate([(a, 5), (a, 0), ("Not-Associated", 0), (b, 0), (b, 5)])]
    roam = rs.find_roams(track, "c")
    assert len(roam) == 1 and roam[0]["roam s"] == 2 and roam[0]["traffic gap s"] == 3

    class LF:  # fake LANforge: two attenuators, 4 modules each, at 7.0 dB
        def json_get(self, url):
            return {"attenuators": [{e: {"module %d" % i: "7.0" for i in range(1, 5)}} for e in ("1.1.1", "1.1.2")]}

        def json_post(self, url, data):
            pass

    args = argparse.Namespace(hop=["h1=1.1.1:0-1", "h2=1.1.2"], roam_path=None, cycles=1, min_db=0, max_db=60,
                              step_up_db=30, step_down_db=30, step_time=0, dwell=0)
    sweep = rs.AttenSweep(LF(), args)
    sleep, steps = rs.time.sleep, []
    rs.time.sleep = lambda s: None  # no waiting between steps here
    sweep.set = (lambda orig: lambda lv: (orig(lv), steps.append(dict(sweep.levels))))(sweep.set)
    try:
        sweep.start()
        sweep.sweep()
    finally:
        rs.time.sleep = sleep
    assert sweep.path == ["h1", "h2", "h1"] and steps[2] == {"h1": 60, "h2": 0} and steps[-1] == {"h1": 0, "h2": 60}
    return "parallel monitor/faults, max/free-full station slots, spans, names, verdicts, cycles, roams, attenuator steps"


def live(tb, cs, mgr):
    """Read-only: clients, toolbox endpoints, attenuators on the LANforge."""
    lf = tb.Realm(mgr, 8080)
    clients = cs.list_clients(lf)
    check("live: clients", lambda: "%d clients, %d connected" % (len(clients), len(cs.connected(clients))))
    check("live: endpoints", lambda: "l4 %d, l3 %d" % tuple(len(L(lf).existing()) for L in (tb.L4Test, tb.L3Test)))
    check("live: attenuators", lambda: "%d found" % len((lf.json_get("/atten/list") or {}).get("attenuators", [])))


def suites_api(su, tb):
    """lf_l3_l4_suites: a function per suite, and keyword options -> the command line the toolbox parses."""
    missing = [n for n in su.suites() if not callable(getattr(su, n, None))]
    assert not missing, "no function for %s" % missing
    argv = su.argv_for(["tcp", "ping"], "10.0.0.1", ["1.1.sta0000", "1.11.wlan0"], upstream="1.1.eth2",
                       duration="2m", execution="series", l3={"tcp": {"multiconn": 4, "tos": ["VO", "VI"]}},
                       connect=True, pass_pct=90, debug=True)
    a = tb.parse_args(argv)
    assert (a.cmd, a.test, a.device_list, a.execution, a.l3, a.connect, a.pass_pct, a.log_level) == \
        ("suite", "tcp,ping", "1.1.sta0000,1.11.wlan0", "series", ["tcp multiconn=4 tos=VO,VI"], True, 90.0,
         "debug"), a
    try:
        su.run("http", "10.0.0.1", bogus_option=1)
        raise AssertionError("an unknown option was not refused")
    except ValueError:
        pass
    a = tb.parse_args(su.command_line("toolbox", ["roam", "attenuators"], "10.0.0.1",
                                      hop=["h1=1.1.3253", "h2=1.1.3264"], tests="udp", device_list="all",
                                      min_db=5, max_db=60))
    assert a.hop == ["h1=1.1.3253", "h2=1.1.3264"], a.hop  # a repeatable option is repeated, not comma-joined
    assert (a.min_db, a.max_db) == (5.0, 60.0), a
    a = tb.parse_args(su.command_line("toolbox", ["roam", "robot"], "10.0.0.1", robot_ip="10.0.0.2", waypoints="1,2",
                                      tests="ftp", device_list="all", max_wait_time=90))
    assert (a.robot_ip, a.waypoints, a.max_wait_time) == ("10.0.0.2", "1,2", 90), a
    a = tb.lf_create_station.parse_args(su.command_line("stations", ["connect"], "10.0.0.1", group_name="g1",
                                                        profile_name="lab", group=["g1=android"], yes=True))
    assert (a.group, a.group_name, a.yes) == (["g1=android"], "g1", True), a
    try:
        su.command_line("stations", ["connect"], "10.0.0.1", ssdi="Lab")
        raise AssertionError("an unknown option was not refused")
    except ValueError:
        pass
    # every call's docstring lists exactly the options its command takes (regenerate with tools/gen_suites_docs.py)
    import inspect
    import re

    def keys(parser, skip=()):
        return {next((o for o in a.option_strings if o.startswith("--")), "--" + a.dest).lstrip("-")
                for a in parser._actions if a.option_strings and a.dest not in {"help", "mgr", "mgr_port", "test"}
                and a.dest not in skip}

    def documented(func):  # an option line: indented "name=" then its (kind) or the column padding
        return set(re.findall(r"^ {4,}(\w+)=(?: \(| {2,})", inspect.getdoc(func) or "", re.M))  # name= (kind) / padding
    cs = tb.lf_create_station
    suite_p = su._subparser(tb.build_parser(), ["suite"])
    expect = {"run": keys(suite_p, {"device_list", "upstream", "duration"})}
    for name, cmd in (("create_stations", "create"), ("connect", "connect"), ("disconnect", "disconnect"),
                      ("delete", "delete"), ("groups", "groups"), ("profiles", "profiles"), ("dut", "dut")):
        expect[name] = keys(su._subparser(cs.build_parser(), [cmd]), {"device_list"} if name in (
            "connect", "disconnect", "delete") else ())
    for name, path, own in (("roam_robot", ["roam", "robot"], {"robot_ip", "waypoints", "tests"}),
                            ("roam_attenuators", ["roam", "attenuators"], {"hop", "tests"})):
        expect[name] = keys(su._subparser(tb.build_parser(), path), own) - keys(suite_p)
    drift = {n: sorted(documented(getattr(su, n)) ^ k) for n, k in expect.items() if documented(getattr(su, n)) != k}
    assert not drift, "docstrings out of date (run tools/gen_suites_docs.py): %s" % drift
    return "%d suites, roam / stations / groups options -> CLI, docstrings list every option" % len(su.suites())


def main():
    p = argparse.ArgumentParser(description="Check the toolbox folder works where it is", epilog=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--mgr", help="LANforge to read (read-only), e.g. 10.28.3.23")
    p.add_argument("--robot_ip", help="robot to read (read-only), e.g. 10.28.3.238")
    args = p.parse_args()
    print("folder %s\nlanforge-scripts %s\n" % (HERE, ROOT))
    mods = {}
    for name in ("lf_create_station", "lf_l3_l4_report", "lf_l3_l4_toolbox", "toolbox_roaming_standalone",
                 "lf_l3_l4_suites"):
        check("import " + name, lambda n=name: mods.setdefault(n, __import__(n)) and True)
    check("--help of every command", helps)
    if len(mods) == 5:
        check("logic on fixed data", lambda: logic(mods["lf_l3_l4_toolbox"], mods["toolbox_roaming_standalone"]))
        check("groups and profiles", lambda: groups(mods["lf_l3_l4_toolbox"], mods["lf_create_station"]))
        check("port reset (fake LANforge)", lambda: port_reset(mods["lf_l3_l4_toolbox"]))
        check("generic tab: ping / generic", lambda: generic(mods["lf_l3_l4_toolbox"]))
        check("suites API (lf_l3_l4_suites)", lambda: suites_api(mods["lf_l3_l4_suites"], mods["lf_l3_l4_toolbox"]))
        if args.mgr:
            live(mods["lf_l3_l4_toolbox"], mods["lf_create_station"], args.mgr)
    if args.robot_ip:
        import requests
        check("live: robot", lambda: "pose %s battery %s" % (
            requests.get("http://%s/reeman/pose" % args.robot_ip, timeout=5).json(),
            requests.get("http://%s/reeman/base_encode" % args.robot_ip, timeout=5).json().get("battery")))
    print("\n%d/%d checks passed" % (sum(RESULTS), len(RESULTS)))
    sys.exit(0 if all(RESULTS) else 1)


if __name__ == "__main__":
    main()
