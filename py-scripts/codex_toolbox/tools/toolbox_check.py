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
import json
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
        "suite", "interactive", "scenario", "workflow", "roam", "set_radio", "vap", "vlan", "sniff")] + \
        [["lf_l3_l4_toolbox.py", "workflow", "--run-id", "check", stage] for stage in
         ("stations", "clients", "connect", "create", "suite", "run", "report", "status", "suites", "info",
          "discard", "set_radio", "vap", "vlan", "sniff")] + \
        [["lf_l3_l4_toolbox.py", "roam", m] for m in ("attenuators", "robot")] + \
        [["lf_create_station.py"]] + [["lf_create_station.py", c] for c in
                                      ("list", "radios", "create", "connect", "disconnect", "delete", "groups",
                                       "profiles", "dut", "set_radio", "vap", "vlan", "sniff")] + \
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


def lab_ports(tb):
    """set_radio / vap / vlan / sniff on a fake LANforge: payloads, toolbox wrapper, JSON scenario step."""
    import json, tempfile
    cs = tb.lf_create_station
    posts = []

    class LF:
        lfclient_url = "http://fake:8080"

        def __init__(self, *a, **k):
            pass

        def json_post(self, url, data, **k):
            posts.append((url.rsplit("/", 1)[-1], data))

        def json_get(self, url, **k):
            return {"1.1.wiphy0": {"country": 840}} if url.startswith("/radiostatus") else {}

        def admin_up(self, port):
            posts.append(("up", port))

        def admin_down(self, port):
            posts.append(("down", port))

        def rm_port(self, port, check_exists=True):
            posts.append(("rm", port))

    saved = (cs.time.sleep, cs.LFUtils.wait_until_ports_appear, cs.LFUtils.wait_until_ports_disappear, cs.ssh_run,
             tb.Realm)
    cs.time.sleep, tb.Realm = (lambda *_: None), LF
    cs.LFUtils.wait_until_ports_appear = cs.LFUtils.wait_until_ports_disappear = lambda *a, **k: True
    cs.ssh_run = lambda host, user, pw, cmds, port=22, get=None: posts.append(("ssh", cmds)) or (
        get and open(get[1], "w").write("pcap"))
    try:
        assert (cs.channel_freq("6"), cs.channel_freq("36"), cs.channel_freq("37e")) == (2437, 5180, 6135)
        assert (cs.center_freq(5180, 80), cs.center_freq(6135, 80), cs.center_freq(2437, 40)) == (5210, 6145, 2447)
        assert cs.vap_flags("wpa2", "100", "160") == 0x400 | 0x40 | 0x20000 | 0x10000000 | 0x100000000
        run = lambda argv: tb.SCENARIOS[argv[0]](LF(), tb.parse_args(["--mgr", "fake"] + argv))  # noqa: E731
        run(["set_radio", "--radio", "1.1.wiphy0", "--channel", "AUTO", "--antenna", "2x2"])
        assert posts[-1] == ("set_wifi_radio", {"shelf": 1, "resource": 1, "radio": "wiphy0", "country": 840,
                                                "channel": "AUTO", "frequency": "AUTO", "antenna": 4}), posts
        posts.clear()
        run(["vap", "--radio", "1.1.wiphy0", "--ssid", "ap", "--security", "wpa3", "--passwd", "pw"])
        vap = posts[0][1]
        assert posts[0][0] == "add_vap" and vap["ap_name"] == "vap0000" and vap["ieee80211w"] == 2, posts
        assert vap["flags"] == 0x10000000000 and ("up", "1.1.vap0000") in posts
        posts.clear()
        run(["vlan", "--port", "1.1.eth1", "--vid", "10", "--ip", "10.1.1.2"])
        assert posts[0] == ("add_vlan", {"shelf": 1, "resource": 1, "port": "eth1", "vid": "10"}), posts
        assert posts[1][1]["port"] == "eth1.10" and posts[1][1]["ip_addr"] == "10.1.1.2"
        posts.clear()
        with tempfile.TemporaryDirectory() as tmp:
            plan = os.path.join(tmp, "plan.json")
            with open(plan, "w") as f:
                json.dump({"manager": "fake", "steps": [{"id": "cap", "action": "sniff", "args": [
                    "--radio", "1.1.wiphy0", "--channel", "37e", "--bandwidth", "80", "--duration", "1"]}]}, f)
            argv = ["scenario", plan, "--output", os.path.join(tmp, "out")]
            code = __import__("toolbox_scenario").run_scenario(tb, tb.parse_args(argv))
            state = json.load(open(os.path.join(tmp, "out", "scenario_state.json")))
            result = state["steps"]["cap"]["result"]
            assert code == 0 and result["artifact"] == "steps/cap/attempt-1/capture.pcap", (code, result)
        kinds = [p[0] for p in posts]
        assert kinds[:3] == ["set_wifi_radio", "add_monitor", "up"] and "sniff_port" in kinds and kinds[-1] == "rm"
        assert ("ssh", [". lanforge.profile; sudo iw dev moni0 set freq 6135 80 6145"]) in posts, posts
    finally:
        (cs.time.sleep, cs.LFUtils.wait_until_ports_appear, cs.LFUtils.wait_until_ports_disappear, cs.ssh_run,
         tb.Realm) = saved
    return "channel / center freq / VAP flags, set_radio, vap, vlan, sniff scenario step (pcap artifact)"


def extended_stats(rp):
    """Extended Port Manager: /wifi-stats/all/ counter deltas (radio counted once, reset counter) and the report
    sections drawn only when there is data."""
    import tempfile
    rows_ = [{"port": "1.1.sta0", "source": "1.1.sta0", "v_rx_bw_80": "10", "v_rx_bw_160": "0"},
             {"port": "1.1.sta1", "source": "1.1.wiphy0", "v_rx_bw_80": "5", "v_rx_bw_160": "0"},
             {"port": "1.1.sta2", "source": "1.1.wiphy0", "v_rx_bw_80": "5", "v_rx_bw_160": "0"},
             {"port": "1.1.sta0", "source": "1.1.sta0", "v_rx_bw_80": "40", "v_rx_bw_160": "30"},
             {"port": "1.1.sta1", "source": "1.1.wiphy0", "v_rx_bw_80": "2", "v_rx_bw_160": "4"}]
    d = rp.counter_deltas(rows_)
    assert d == {"1.1.sta0": {"v_rx_bw_80": 30, "v_rx_bw_160": 30}, "1.1.wiphy0": {"v_rx_bw_80": 2, "v_rx_bw_160": 4}}, d
    with tempfile.TemporaryDirectory() as tmp:
        stem = os.path.join(tmp, "udp_parallel")
        assert rp.extended_section(stem) == ""  # no files: no section
        rp.write_csv(stem + "_wifi_stats.csv", [dict(r, timestamp="2026-12-23 10:00:0%d" % i) for i, r in enumerate(rows_)])
        rp.write_csv(stem + "_mlo.csv", [
            {"timestamp": "2026-12-23 10:00:0%d" % i, "port": "1.1.sta0", "link": "1.1.25.%d.sta0" % k,
             "active": "True", "channel": "36", "bandwidth": "160", "nss": "2", "rx signal": "-40",
             "rx rate (last)": "4e8", "tx rate (last)": "5e7", "rx bytes": str(i * 1e8), "tx bytes": "0"}
            for i in range(3) for k in range(2)])
        html = rp.extended_section(stem, {"1.1.sta0": "laptop"})
    assert "<h2>Wi-Fi stats" in html and "<h2>MLO links" in html and html.count('class="ext-svg"') == 3, html[:300]
    assert "laptop · link 1 (ch 36)" in html
    return "counter deltas (shared radio once, reset), Wi-Fi stats + MLO sections only with data"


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
    assert tb.dynamic_csv_name(named) == "http-ftp-tcp_parallel.csv"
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
    # one endpoint missing from the stats: only its row is left out, the sample is kept for everyone else
    partial_monitor = object.__new__(tb.Monitor)
    partial_monitor.name_kinds = {"1_sta0000_http_l4": "l4", "30_wlan0_ping_gen": "gen"}
    partial_monitor.pmap = {"1_sta0000_http_l4": "1.1.sta0000", "30_wlan0_ping_gen": "1.30.wlan0"}
    partial_monitor.sample_sources = [("1_sta0000_http_l4", "l4", "http", "1.1.sta0000"),
                                      ("30_wlan0_ping_gen", "gen", "ping", "1.30.wlan0"),
                                      ("", "", "port_reset", "1.1.sta0001")]
    partial_monitor.client_names, partial_monitor.groups = {}, {}
    partial_monitor.unavailable, partial_monitor.events = set(), []
    partial_monitor.faults, partial_monitor.missing_streak, partial_monitor.faults_dirty = {}, {}, False
    partial_monitor.missing_logged, partial_monitor.fault_csv = set(), "x_faults.csv"
    partial_monitor.multithread, partial_monitor.wifi_on = False, False
    partial_monitor.stats = lambda poll_wifi=False: ({"1_sta0000_http_l4": {"bytes-rd": 5}}, {})
    partial_rows = partial_monitor.sample()
    assert [r["endpoint"] for r in partial_rows] == ["1_sta0000_http_l4", ""]
    assert partial_rows[0]["l4.bytes-rd"] == 5 and partial_monitor.faults["30_wlan0_ping_gen"]["occurrences"] == 1
    partial_monitor.sample()
    assert len(partial_monitor.events) == 1  # same missing set: warned once, not every second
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


def station_cleanup(tb):
    """Check radio-scoped deletion and station creation without a live manager."""
    from unittest.mock import patch

    cs = tb.lf_create_station
    radio = "1.1.wiphy0"
    other_radio = "1.1.wiphy1"
    target, other, real = "1.1.sta0000", "1.1.sta0001", "1.1.wlan0"
    clients = [{"kind": "virtual", "port": target, "radio": radio},
               {"kind": "virtual", "port": other, "radio": other_radio},
               {"kind": "real", "port": real, "radio": radio}]
    full = {"radio": radio, "max": 2, "free": 0, "used": 2}
    empty_slot = {"radio": radio, "max": 2, "free": 1, "used": 1}
    untouched = {"radio": other_radio, "max": 4, "free": 3, "used": 1}
    events = []

    class FakeManager:
        def json_get(self, url):
            responses = {
                "/resource/all": {"resource": {"eid": "1.1", "entity id": "NA", "ct-kernel": True}},
                "/port/all": {"interfaces": [
                    {target: {"alias": "sta0000", "port type": "WIFI-STA", "parent dev": "wiphy0"}},
                    {other: {"alias": "sta0001", "port type": "WIFI-STA", "parent dev": "wiphy1"}},
                ]},
                "/adb/all": {},
                "/radiostatus/all": {
                    radio: {"max_sta": "2", "stations_up": "2"},
                    other_radio: {"max_sta": "4", "stations_up": "1"},
                },
                "/port/all?fields=alias,port": {"interfaces": [
                    {target: {"port": "1.1.3"}}, {other: {"port": "1.1.4"}}, {real: {"port": "1.1.5"}},
                ]},
                "/endp/all?fields=name,eid": {"endpoint": [
                    {"target-a": {"eid": "1.1.3.1"}}, {"other-a": {"eid": "1.1.4.1"}},
                ]},
                "/layer4/all?fields=name,eid": {"endpoint": [{"real-l4": {"eid": "1.1.5.1"}}]},
                "/generic/list?fields=name,eid": {"endpoint": [{"target-ping": {"eid": "1.1.3.1"}}]},
                "/cx/all": {"target-cx": {"endpoints": ["target-a", "target-b"]},
                            "other-cx": {"endpoints": ["other-a", "other-b"]}},
            }
            return responses[url]

        def stop_cx(self, name):
            events.append(("stop", name))

        def rm_cx(self, name):
            events.append(("remove CX", name))

        def rm_endp(self, name):
            events.append(("remove endpoint", name))

    def delete(lf, ports):
        events.append(("remove stations", ports))
        return True

    def create(lf, plan, *options):
        events.append(("create", plan))
        return [target]

    lf = FakeManager()
    radios = cs.list_radios(lf)
    assert [row["radio"] for row in radios] == [radio, other_radio]
    assert cs.station_cleanup_plan(lf, radios, radio)[1] == [target]
    with patch.object(lf, "json_get", return_value={"resources": [{"1.1": {"ct-kernel": True}},
                                                                {"1.2": {"ct-kernel": False}}]}):
        assert list(cs.list_resources(lf)) == ["1.1", "1.2"]
    invalid = tb.parse_args(["stations", "--num", "1", "--radio", "1.1.wiphy9", "--ssid", "Lab", "--precleanup"])
    try:
        tb.scenario_stations(lf, invalid)
        raise AssertionError("An unknown radio should fail before starting cleanup")
    except SystemExit as error:
        assert "Unknown radio or resource '1.1.wiphy9'" in str(error), error
        assert f"Available radios: {radio}, {other_radio}" in str(error), error
    assert not events

    options = ["--num", "max", "--radio", radio, "--ssid", "Lab"]
    args = tb.parse_args(["stations", *options, "--precleanup"])
    assert args.station_pre_cleanup
    assert tb.parse_args(["workflow", "--run-id", "batch", "stations", *options, "--pre_cleanup"]).station_pre_cleanup
    assert cs.parse_args(["create", *options, "--pre_cleanup"]).station_pre_cleanup
    with patch.object(cs, "list_radios", side_effect=[[full, untouched], [empty_slot, untouched]]), \
            patch.object(cs, "list_clients", return_value=clients), patch.object(cs, "confirm_plan", return_value=True), \
            patch.object(cs, "delete_stations", side_effect=delete), patch.object(cs, "create_on_radios", side_effect=create), \
            patch.object(cs, "each", side_effect=lambda fn, items: [fn(item) for item in items]):
        assert tb.create_station(lf, args) == [target]
    assert events == [("stop", "CX_target-ping"), ("stop", "target-cx"),
                      ("remove CX", "CX_target-ping"), ("remove CX", "target-cx"),
                      ("remove endpoint", "target-a"), ("remove endpoint", "target-b"), ("remove endpoint", "target-ping"),
                      ("remove stations", [target]), ("create", {radio: 1})]

    with patch.object(cs, "list_radios", return_value=[full, untouched]), \
            patch.object(cs, "list_clients", return_value=clients), patch.object(cs, "confirm_plan", return_value=False), \
            patch.object(cs, "delete_traffic") as traffic, patch.object(cs, "delete_stations") as stations, \
            patch.object(cs, "create_on_radios") as create_stations:
        assert tb.create_station(lf, args) == []
        oversized = tb.parse_args(["stations", *options, "--num", "3", "--precleanup"])
        try:
            tb.create_station(lf, oversized)
            raise AssertionError("Cleanup should reject an oversized plan before deleting stations")
        except SystemExit as error:
            assert "need 3" in str(error), error
        assert not traffic.called and not stations.called and not create_stations.called
    with patch.object(cs, "list_radios", return_value=[full, untouched]), \
            patch.object(cs, "list_clients", return_value=clients), patch.object(cs, "confirm_plan", return_value=True), \
            patch.object(cs, "delete_traffic", return_value=([], [])), \
            patch.object(cs, "delete_stations", return_value=False), patch.object(cs, "create_on_radios") as create_stations:
        try:
            tb.create_station(lf, args)
            raise AssertionError("Station creation should stop when removal cannot be confirmed")
        except RuntimeError as error:
            assert "confirm removal" in str(error), error
        assert not create_stations.called
    return "CLI flags, selected radio only, associated traffic removal, count validation, confirmation"


def scenario_workflow(tb):
    """Exercise the scenario CLI, scheduling, endpoint selection, and CSV mapping offline."""
    from contextlib import redirect_stderr, redirect_stdout
    import csv
    from datetime import datetime, timedelta, timezone
    from io import StringIO
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from types import SimpleNamespace
    from unittest.mock import patch

    import toolbox_scenario as scenario

    class Clock(datetime):
        current = datetime(2026, 12, 14, 8, tzinfo=timezone.utc)

        @classmethod
        def now(cls, tz):
            return cls.current.astimezone(tz)

    port = "1.1.sta0000"
    existing_port = "1.2.wlan0"
    inventory = [
        {"name": "sta0000", "port": port, "ip": "192.0.2.10", "os": "Linux", "kind": "virtual",
         "radio": "1.1.wiphy0"},
        {"name": "laptop", "port": existing_port, "ip": "192.0.2.11", "os": "Linux", "kind": "real",
         "radio": "1.2.wiphy0"},
    ]
    endpoints, rounds = set(), []

    def sleep(seconds):
        Clock.current += timedelta(seconds=seconds)

    def create(lf, args, test, picked, os_of):
        layer = tb.L3Test(lf, args)
        variants = layer.endpoint_variants(test, layer.settings(test))
        names = [name for _, name, _ in layer.endpoint_jobs(picked, variants)]
        endpoints.update(names)
        return names

    def sample(lf, args, names, path, resetter, *, strict_reset):
        rounds.append((Clock.current, names))
        tb.write_csv(path, [{"endpoint": name} for name in names])
        summary = Path(path).with_name("samples_summary.csv")
        tb.write_csv(str(summary), [{"endpoint": name} for name in names])
        sleep(2)
        return SimpleNamespace(saved=True, interrupted=False, evaluate=lambda pct: dict.fromkeys(names, True))

    def report(folder):
        path = Path(folder) / "report.html"
        path.write_text("<!doctype html><title>Round report</title>", encoding="utf-8")
        return [str(path)]

    def profile(key, clients, rate):
        return {"id": key, "action": "create", "clients": clients,
                "args": ["--proto", "tcp", "--upstream", "1.1.eth2", "--download", rate]}

    steps = [
        {"id": "stations", "action": "stations", "args": ["--num", "1", "--ssid", "Lab"]},
        {"id": "existing", "action": "clients", "names": ["laptop"]},
        profile("tcp-low", ["stations", "existing"], "1M"),
        profile("tcp-high", "stations", "5M"),
        {"id": "all-traffic", "action": "run", "cx": "all", "start_at": "2026-12-14T13:30:05+05:30"},
        {"id": "subset", "action": "run", "cx": ["tcp-high"], "delay": 10},
        {"id": "final-report", "action": "report", "manual": True},
    ]

    with TemporaryDirectory() as directory, patch.object(scenario, "datetime", Clock), \
            patch.object(scenario, "sleep", sleep), patch.object(scenario.Scenario, "manager", return_value=object()), \
            patch.object(tb, "create_station", return_value=[port]) as stations, \
            patch.object(tb, "list_clients", return_value=inventory), \
            patch.object(tb, "create_traffic", side_effect=create), \
            patch.object(tb.L3Test, "existing", return_value=endpoints), \
            patch.object(tb, "result_file"), patch.object(tb, "sample_round", side_effect=sample), \
            patch.object(tb.rp, "reports", side_effect=report):
        plan, output = Path(directory) / "plan.json", Path(directory) / "output"

        def launch(*flags, expected=0):
            args = tb.parse_args(["scenario", str(plan), "--output", str(output), *flags])
            log = StringIO()
            with redirect_stdout(log), redirect_stderr(log):
                status = scenario.run_scenario(tb, args)
            assert status == expected, log.getvalue()

        scenario.write_json(plan, {"steps": steps})
        launch("--run-id", "batch-one", "--step", "stations")
        assert stations.call_count == 1 and not endpoints
        launch("--through", "tcp-high")
        assert len(endpoints) == 3 and not rounds
        with patch.object(scenario, "sleep", side_effect=KeyboardInterrupt):
            launch("--step", "all-traffic", expected=130)
        state_path = output / "scenario_state.json"
        assert "all-traffic" not in scenario.read_json(state_path)["steps"]
        launch("--step", "all-traffic")
        assert rounds[0][0].isoformat() == "2026-12-14T08:00:05+00:00"
        assert len(rounds[0][1]) == 3
        assert all(tb.token_of(name) == "tcp" and tb.kind_of(name) == "l3" for name in endpoints)
        assert {tb.rp.NAME_RE.match(name).group(2) for name in endpoints} == {"sta0000", "wlan0"}

        sleep(6)  # A gap between invocations counts toward the next round's delay.
        launch()
        assert rounds[1][0].isoformat() == "2026-12-14T08:00:17+00:00"
        assert rounds[1][1] == [rounds[0][1][-1]]
        assert not (output / "steps/final-report").exists()
        steps.insert(-1, {"id": "extra", "action": "run", "cx": "tcp-low", "delay": 0})
        scenario.write_json(plan, {"steps": steps})
        launch("--through", "extra")
        (output / "runs.csv").unlink()
        launch("--step", "final-report")
        with (output / "runs.csv").open(newline="") as csv_file:
            rows = list(csv.DictReader(csv_file))
        assert [row["step"] for row in rows] == ["all-traffic", "subset", "extra"]
        assert all(row["run_id"] == "batch-one" and (output / row["csv"]).exists() for row in rows)
        assert json.loads(rows[1]["profile_endpoints"]) == {"tcp-high": rounds[1][1]}
        final = output / "steps/final-report/attempt-1"
        with (final / "scenario_summary.csv").open(newline="") as csv_file:
            assert len(list(csv.DictReader(csv_file))) == 3
        assert "Run ID batch-one" in (final / "report.html").read_text()
        launch("--run-id", "different", "--status", expected=1)
        assert stations.call_count == 1

        with patch.object(tb, "RESULTS_DIR", directory):
            def workflow(*flags, expected=0):
                args = tb.parse_args(["workflow", "--run-id", "cli-batch", *flags])
                log = StringIO()
                with redirect_stdout(log), redirect_stderr(log):
                    status = scenario.run_workflow(tb, args)
                assert status == expected, log.getvalue()
                return log.getvalue()

            workflow("status", expected=1)
            listing = workflow("--mgr", "192.0.2.20", "--mgr_port", "8081", "clients", "--available")
            assert "192.0.2.20:8081" in listing and port in listing and existing_port in listing
            listing = workflow("clients", "--available", "--device_list", "real")
            assert existing_port in listing and port not in listing
            assert not (Path(directory) / "workflows/cli-batch").exists()
            saved = workflow("--mgr", "192.0.2.20", "--mgr_port", "8081",
                             "stations", "--num", "1", "--ssid", "Lab", "--passwd", "test-only-password", "--precleanup")
            assert "Client set #1 saved: 1 clients" in saved
            assert stations.call_args.args[1].station_pre_cleanup
            saved = workflow("clients", "--names", "laptop")
            assert "Client set #2 saved: 1 clients" in saved
            listing = " ".join(workflow("clients").split())
            assert f"1 1 {port} sta0000" in listing and f"2 1 {existing_port} laptop" in listing
            created = workflow("create", "--clients", "1,2", "--proto", "tcp", "--upstream", "1.1.eth2")
            assert "Suite #1 (tcp) created: 2 endpoints on 2 clients" in created
            created = workflow("create", "--device_list", existing_port, "--proto", "udp", "--upstream", "1.1.eth2")
            assert "Suite #2 (udp) created" in created
            listing = workflow("suites")
            assert "1 tcp 2 2 None" in " ".join(listing.split())
            assert "2 udp 1 1 None" in " ".join(listing.split())
            assert "suite numbers" in workflow("run", "--suites", "9", expected=1)
            before = Clock.current
            workflow("run", "--suites", "1", "--duration", "20s", "--interval", "2")
            assert [tb.token_of(name) for name in rounds[-1][1]] == ["tcp", "tcp"]
            listing = " ".join(workflow("suites").split())
            assert "1 tcp 2 2 #1" in listing and "2 udp 1 1 None" in listing
            with patch.object(tb, "sample_round", side_effect=ValueError("mock collection error")):
                workflow("run", "--suites", "2", "--delay", "10", "--duration", "20s", expected=1)
            workflow("report", expected=1)
            with patch.object(tb, "sample_round", side_effect=ValueError("mock collection error")):
                workflow("--retry", "run", "--suites", "2", "--delay", "10", "--duration", "20s", expected=1)
            assert "Discarded incomplete round #2" in workflow("discard")
            again = workflow("run", "--suites", "2", "--delay", "10", "--duration", "20s")  # its old folders stay
            assert "steps/round-2/attempt-3" in again, again
            assert rounds[-1][0] == before + timedelta(seconds=12)
            assert [tb.token_of(name) for name in rounds[-1][1]] == ["udp"]
            workflow("suite", "tcp,typo", "--clients", "1", "--upstream", "1.1.eth2", expected=1)
            assert "Unknown client set" in workflow("suite", "tcp", "--clients", "9", "--upstream", "1.1.eth2",
                                                    expected=1)
            created = workflow("suite", "tcp,udp", "--clients", "1", "--upstream", "1.1.eth2",
                               "--l3", "tcp download=5M", "--l3", "udp download=2M")
            assert "Suite #3 (tcp) created" in created and "Suite #4 (udp) created" in created
            assert "Several saved suites run 'tcp': #1, #3" in workflow("run", "tcp", "--duration", "20s",
                                                                          expected=1)
            workflow("run", "3,1", "--duration", "20s")
            assert len(rounds[-1][1]) == 3
            workflow("report")

            def fail_second(lf, args, test, picked, os_of):
                if test == "udp":
                    raise ValueError("mock setup error")
                return create(lf, args, test, picked, os_of)

            with patch.object(tb, "create_traffic", side_effect=fail_second):
                workflow("suite", "tcp,udp", "--clients", "1", "--upstream", "1.1.eth2", expected=1)
            listing = " ".join(workflow("suites").split())
            assert "5 tcp 1 1 None" in listing and " 6 udp" not in listing
            workflow("--retry", "suite", "tcp", "--clients", "1", "--upstream", "1.1.eth2", expected=1)
            backup = scenario.read_json(Path(directory) / "workflows/cli-batch/scenario_state.json")
            assert "Discarded incomplete suite #6 (udp)" in workflow("discard")
            assert "There is no incomplete step" in workflow("discard", expected=1)
            scenario.write_json(Path(directory) / "workflows/cli-batch/scenario_state.json", backup)  # retry it below
            created = workflow("--retry", "suite", "udp", "--clients", "1", "--upstream", "1.1.eth2")
            assert "Suite #6 (udp) created" in created
            workflow("status")
            workflow("--mgr", "192.0.2.99", "status", expected=1)

            output = Path(directory) / "workflows/cli-batch"
            checkpoint = output / "scenario_state.json"
            assert "test-only-password" not in checkpoint.read_text()
            state = scenario.read_json(checkpoint)
            assert (state["manager"], state["manager_port"]) == ("192.0.2.20", 8081)
            assert state["steps"]["round-2"]["attempt"] == 3
            assert list(state["steps"]) == ["set-1", "set-2", "suite-1", "suite-2", "round-1", "round-2", "suite-3",
                                            "suite-4", "round-3", "report-1", "suite-5", "suite-6"]
            client_set = scenario.read_json(output / state["steps"]["set-1"]["result"]["artifact"])
            assert client_set["run_id"] == "cli-batch" and client_set["client_set_number"] == 1
            assert client_set["client_set_id"] == "set-1" and "port_numbers" not in client_set
            cx = scenario.read_json(output / state["steps"]["suite-1"]["result"]["artifact"])
            assert cx["run_id"] == "cli-batch" and cx["suite_id"] == "suite-1" and cx["suite_number"] == 1
            assert cx["client_sets"] == {"set-1": 1, "set-2": 2}
            failed_plan = scenario.read_json(output / "steps/suite-6/attempt-1/planned-cx.json")
            retried_cx = scenario.read_json(output / state["steps"]["suite-6"]["result"]["artifact"])
            assert failed_plan["suite_number"] == retried_cx["suite_number"] == 6
            with (output / "runs.csv").open(newline="") as csv_file:
                rows = list(csv.DictReader(csv_file))
            assert [row["step"] for row in rows] == ["round-1", "round-2", "round-3"]
            assert [json.loads(row["suite_numbers"]) for row in rows] == [{"suite-1": 1}, {"suite-2": 2}, {"suite-1": 1, "suite-3": 3}]
            assert all(row["run_id"] == "cli-batch" for row in rows)
            assert (output / state["steps"]["report-1"]["result"]["report"]).exists()
            aliases = {"tcp-baseline": state["steps"]["suite-1"], "udp-load": state["steps"]["suite-2"]}
            selected = tb.parse_args(["workflow", "--run-id", "cli-batch", "run", "tcp,udp"])
            assert scenario.workflow_step(tb, selected, aliases)["cx"] == ["tcp-baseline", "udp-load"]
            aliases["tcp-alternate"] = state["steps"]["suite-3"]
            try:
                scenario.workflow_step(tb, selected, aliases)
                raise AssertionError("An ambiguous testcase should require a suite number")
            except ValueError as error:
                assert "#1, #3" in str(error), error
            aliases["tcp"] = state["steps"]["suite-1"]
            assert scenario.workflow_step(tb, selected, aliases)["cx"] == ["tcp", "udp-load"]

            config_events = []

            def cleanup_clients(lf, ports):
                config_events.append(("cleanup", ports))
                return ["old-cx"], ["old-endpoint"]

            def connect_clients(lf, clients, cfg, server_ip, timeout):
                config_events.append(("connect", [client["port"] for client in clients], cfg["ssid"], server_ip, timeout))
                assert cfg["passwd"] == "connect-test-password"
                return {client["port"]: client["ip"] for client in clients}

            with patch.object(tb.lf_create_station, "delete_traffic", side_effect=cleanup_clients), \
                    patch.object(tb.lf_create_station, "connect", side_effect=connect_clients):
                workflow("connect", "--names", "laptop,sta0000", "--ssid", "Lab 2", "--security", "wpa2",
                         "--passwd", "connect-test-password", "--server_ip", "192.0.2.1",
                         "--timeout", "30", "--precleanup")
                assert config_events == [("cleanup", [existing_port, port]),
                                         ("connect", [existing_port, port], "Lab 2", "192.0.2.1", 30)]
                workflow("suite", "tcp", "--clients", "3", "--upstream", "1.1.eth2")
                workflow("connect", "--device_list", "real,missing", "--ssid", "Lab 2",
                         "--precleanup", expected=1)
                assert len(config_events) == 2
            assert "connect-test-password" not in checkpoint.read_text()
            state = scenario.read_json(checkpoint)
            configured = state["steps"]["set-3"]["result"]
            assert configured["ports"] == [existing_port, port] and configured["ssid"] == "Lab 2"
            assert configured["client_set_number"] == 3
            assert state["steps"]["suite-7"]["result"]["client_sets"] == {"set-3": 3}
            info = scenario.workflow_info(state, output)
            assert [item["number"] for item in info["client_sets"]] == [1, 2, 3]
            assert [(item["number"], item["test"]) for item in info["suites"]][-1] == (7, "tcp")
            assert [item["number"] for item in info["rounds"]] == [1, 2, 3] and info["reports"][0]["rounds"] == [1, 2, 3]
            assert info["client_sets"][0]["ports"] == [{"number": 1, "port": port, "name": "sta0000"}]
            assert "Client sets" in workflow("info") and json.loads(workflow("info", "--json"))["run_id"] == "cli-batch"
            try:
                with redirect_stderr(StringIO()):
                    tb.parse_args(["workflow", "--run-id", "cli-batch", "run", "--id", "named"])
                raise AssertionError("CLI workflow steps take no --id: the run ID is the only name")
            except SystemExit:
                pass
    return "CLI and JSON, station setup, timed rounds, retry, CSV index, manual report"


def workflow_api(tb):
    """Drive a workflow from Python (toolbox_workflow.Workflow) against a fake LANforge and read it back."""
    from contextlib import redirect_stderr, redirect_stdout
    from io import StringIO
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from types import SimpleNamespace
    from unittest.mock import patch

    import toolbox_scenario as scenario
    import toolbox_workflow as api

    port, laptop = "1.1.sta0000", "1.2.wlan0"
    inventory = [
        {"name": "sta0000", "port": port, "ip": "192.0.2.10", "os": "Linux", "kind": "virtual", "radio": "1.1.wiphy0"},
        {"name": "laptop", "port": laptop, "ip": "192.0.2.11", "os": "Linux", "kind": "real", "radio": "1.2.wiphy0"},
    ]
    endpoints, samples = set(), []

    def create(lf, args, test, picked, os_of):
        layer = tb.L3Test(lf, args) if test in tb.L3Test.TESTS else tb.GenTest(lf, args) if test in tb.GenTest.TESTS \
            else tb.L4Test(lf, args)
        names = [name for _, name, _ in layer.endpoint_jobs(picked, layer.endpoint_variants(test, layer.settings(test)))]
        if test == "mcast":
            names.append(layer.multicast_sender_name(args.upstream))
        endpoints.update(names)
        return names

    def sample(lf, args, names, path, resetter, *, strict_reset):
        samples.append(names)
        tb.write_csv(path, [{"endpoint": name} for name in names])
        tb.write_csv(str(Path(path).with_name("samples_summary.csv")), [{"endpoint": name} for name in names])
        verdicts = dict.fromkeys(names, True)
        if resetter is not None:  # one verdict per reset client, as the real round adds
            verdicts.update({"reset " + client["port"]: True for client in resetter.clients})
        return SimpleNamespace(saved=True, interrupted=False, evaluate=lambda pct: verdicts)

    class Resetter:
        NAME = tb.PortReset.NAME

        def __init__(self, lf, args, ports, csv_file):
            self.clients = [{"port": port} for port in ports]
            self.rows = [{"client": port, "result": "PASS"} for port in ports]

    def report(folder):
        path = Path(folder) / "report.html"
        path.write_text("<!doctype html><title>Round report</title>", encoding="utf-8")
        return [str(path)]

    argv = api.workflow_argv("demo", "run", mgr="192.0.2.20", top={"workers": 4}, suites="tcp,2", duration="30s")
    assert argv == ["--workers", "4", "workflow", "--run-id", "demo", "--mgr", "192.0.2.20", "run",
                    "--suites", "tcp,2", "--duration", "30s"], argv
    assert api.masked(["connect", "--passwd", "secret"]) == ["connect", "--passwd", "***"]
    try:
        api.workflow_argv("demo", "create", proto="tcp", bogus=1)
        raise AssertionError("an unknown option must be refused")
    except ValueError as error:
        assert "--bogus" in str(error)

    with TemporaryDirectory() as directory, patch.object(tb, "RESULTS_DIR", directory), \
            patch.object(scenario.Scenario, "manager", return_value=object()), \
            patch.object(tb, "create_station", return_value=[port]) as stations, \
            patch.object(tb, "list_clients", return_value=inventory), \
            patch.object(tb, "create_traffic", side_effect=create), \
            patch.object(tb.L3Test, "existing", return_value=endpoints), \
            patch.object(tb.L4Test, "existing", return_value=endpoints), \
            patch.object(tb.GenTest, "existing", return_value=endpoints), \
            patch.object(tb, "result_file"), patch.object(tb, "sample_round", side_effect=sample), \
            patch.object(tb, "PortReset", Resetter), \
            patch.object(tb.rp, "reports", side_effect=report), redirect_stdout(StringIO()), redirect_stderr(StringIO()):
        wf = api.Workflow("api-batch", mgr="192.0.2.20")
        made = wf.stations(num=1, ssid="Lab", security="wpa2", passwd="secret")
        assert made["number"] == 1 and made["ports"] == [{"number": 1, "port": port, "name": "sta0000"}], made
        assert "secret" not in " ".join(wf.last["argv"]) and stations.call_count == 1
        assert wf.save_clients(names=["laptop"])["number"] == 2
        tcp = wf.create("tcp", clients=[1, 2], upstream="1.1.eth2", download="1M")
        assert tcp["number"] == 1 and tcp["client_sets"] == [1, 2] and sorted(tcp["ports"]) == sorted([port, laptop])
        more = wf.suite("udp,tcp6", clients=1, upstream="1.1.eth2")
        assert [(item["number"], item["test"]) for item in more] == [(2, "udp"), (3, "tcp6")]

        later = api.Workflow("api-batch")  # a later script knows only the run ID
        assert [item["number"] for item in later.client_sets()] == [1, 2]
        assert later.client_sets()[1]["ports"][0]["name"] == "laptop"
        assert [(item["number"], item["test"]) for item in later.suites()] == [(1, "tcp"), (2, "udp"), (3, "tcp6")]
        assert later.suite_of("udp")["number"] == 2 and later.suite_of(1)["endpoints"]
        assert all(not item["step"].startswith(("tcp", "udp")) for item in later.suites())  # no named step keys

        done = later.run_rounds([{"suites": "tcp", "duration": "20s", "interval": 2},
                                 {"suites": [2, "tcp6"], "select": [1], "duration": "20s"}])
        assert [item["number"] for item in done] == [1, 2] and done[0]["success_pct"] == 100.0
        assert [suite["number"] for suite in done[1]["suites"]] == [2, 3] and len(samples) == 2
        assert later.suite_of("tcp")["rounds"] == [1] and Path(later.rounds()[0]["csv"]).exists()
        try:
            later.run("9", duration="20s")
            raise AssertionError("an unknown suite number must raise WorkflowError")
        except api.WorkflowError as error:
            assert error.result["exit"] == 1
        final = later.report([1, 2])
        assert final["number"] == 1 and final["rounds"] == [1, 2] and Path(final["report"]).exists()
        assert list(later.state()["steps"]) == ["set-1", "set-2", "suite-1", "suite-2", "suite-3", "round-1",
                                                "round-2", "report-1"]
        # The runnable example: every suite and every combination round, from its command line alone.
        sys.path.insert(0, os.path.join(HERE, "examples"))
        import workflow_api_example as example
        argv = ["workflow_api_example.py", "--run-id", "example-batch", "--mgr", "192.0.2.20",
                "--upstream", "1.1.eth2", "--existing", port, "--real", "laptop", "--duration", "20s",
                "--reset_interval", "5",
                "clients", "suites", "combinations", "report", "clients", "suites"]
        with patch.object(sys, "argv", argv), redirect_stdout(StringIO()) as out:
            example.main()
        log = out.getvalue()
        assert "$ python3 lf_l3_l4_toolbox.py workflow --run-id example-batch" in log, log[:500]
        assert "Client sets already saved" in log and "Suites already saved" in log
        done = api.Workflow("example-batch")
        assert [(item["number"], item["test"]) for item in done.suites()] == list(enumerate(
            example.SUITES.split(","), 1))
        assert len(done.rounds()) == len(example.ROUNDS) and done.reports()[0]["rounds"] == list(range(1, 7))
        assert done.rounds()[-1]["port_reset_clients"] == 1 and len(done.rounds()[-1]["suites"]) == 9

        def example_run(*flags):
            with patch.object(sys, "argv", ["workflow_api_example.py", *flags]), redirect_stdout(StringIO()) as out:
                example.main()
            return out.getvalue()

        # Single tests: --series = one round each, --parallel (default) = one round together, multicast = mcast.
        example_run("--run-id", "example-batch", "--duration", "20s", "tcp", "udp", "multicast", "--series")
        assert [[s["test"] for s in r["suites"]] for r in done.rounds()[-3:]] == [["tcp"], ["udp"], ["mcast"]]
        example_run("--run-id", "example-batch", "--duration", "20s", "tcp", "udp", "multicast")
        assert [s["test"] for s in done.rounds()[-1]["suites"]] == ["tcp", "udp", "mcast"]
        log = example_run("--run-id", "example-batch", "--duration", "20s", "--reset_interval", "5", "udp",
                          "--port_reset", "--reset_clients", "1,2", "info")
        assert done.rounds()[-1]["port_reset_clients"] == 2 and "Client sets" in log
        assert len(done.suites()) == 9  # nothing was created twice

        # A fresh run ID: suites are created on demand, only for the tests named.
        log = example_run("--run-id", "example-two", "--mgr", "192.0.2.20", "--upstream", "1.1.eth2",
                          "--existing", port, "--duration", "20s", "clients", "ping", "http", "--parallel")
        two = api.Workflow("example-two")
        assert [s["test"] for s in two.suites()] == ["ping", "http"] and len(two.rounds()) == 1, log[-800:]
        # --create_only: CXs of the named tests only, no round; a later call runs them.
        example_run("--run-id", "example-two", "--upstream", "1.1.eth2", "udp", "multicast", "ping", "--create_only")
        assert [s["test"] for s in two.suites()] == ["ping", "http", "udp", "mcast"] and len(two.rounds()) == 1
        example_run("--run-id", "example-two", "--duration", "20s", "udp", "mcast", "--series")
        assert [[s["test"] for s in r["suites"]] for r in two.rounds()[1:]] == [["udp"], ["mcast"]]
        # Testcase settings and a second suite of saved tests (--again), then a round of chosen suite numbers.
        log = example_run("--run-id", "example-two", "--upstream", "1.1.eth2", "--l3", "tcp download=20M multiconn=4",
                          "--l4", "http url_rate=30 url='dl http://192.0.2.9/ /dev/null'", "--ping_dest", "192.0.2.1",
                          "--clients", "1", "tcp", "http", "ping", "--again", "--create_only")
        assert [(s["number"], s["test"]) for s in two.suites()][4:] == [(5, "tcp"), (6, "http"), (7, "ping")], log
        for text in ("tcp download=20M multiconn=4", "http url_rate=30 url=", "--ping_dest 192.0.2.1", "--clients 1"):
            assert text in log, (text, log[-1500:])
        assert "download=5M" not in log  # the script's own tcp rate gave way to --l3
        log = example_run("--run-id", "example-two", "--duration", "20s", "--suites", "5,6", "--select", "1",
                          "--pass_pct", "90", "run")
        assert [s["number"] for s in two.rounds()[-1]["suites"]] == [5, 6] and "--pass_pct 90" in log, log[-800:]
        # No --run-id: clients starts a new run named by date and time, later calls continue the latest run.
        log = example_run("--mgr", "192.0.2.20", "--upstream", "1.1.eth2", "--existing", port, "--duration", "20s",
                          "clients", "ping")
        new_id = log.split("Run ID: ", 1)[1].split()[0]
        assert new_id.startswith("run-") and "(new run)" in log, log[:300]
        log = example_run("--duration", "20s", "ping")
        assert "Run ID: %s (latest run)" % new_id in log and len(api.Workflow(new_id).rounds()) == 2, log[:300]
        log = example_run("--run-id", "example-two", "info")
        assert "Run ID: example-two\n" in log and "Run ID: example-two" in example_run("info")
        try:
            example_run("--run-id", "example-two", "--l3", "ping count=3", "ping")
            raise AssertionError("--l3 for a test without L3 settings must be refused")
        except SystemExit as error:
            assert "--l3 needs" in str(error)
    return ("Workflow API + example script: numbered sets / suites / rounds, all combinations, testcase settings, "
            "--again, run --suites, read back by run ID")


def overall_report(rp):
    """Known answers for the overall report: verdicts from each round's per-client rows (endpoints, port resets),
    the multicast sender kept apart, per-test and per-client percentages, both CSVs and each round embedded."""
    import tempfile
    head = ["level", "client", "client name", "test", "endpoints", "pass", "result", "dl got Mbps", "rtt ms",
            "rssi avg dBm"]
    one = [["client", "1.1.sta0", "sta0", "qos", "4", "3", "FAIL", "2.0", "", ""],
           ["client", "1.9.wlan0", "laptop", "qos", "4", "4", "PASS", "4.0", "", ""],
           ["client", "1.1.eth3", "1.1.eth3", "mcast", "1", "1", "PASS", "1.0", "", ""],
           ["endpoint", "1.1.eth3", "", "mcast-tx", "1", "1", "PASS", "", "", ""],
           ["client-total", "1.1.sta0", "sta0", "", "", "", "", "", "", "-40"]]
    two = [["client", "1.1.sta0", "sta0", "ping", "1", "1", "PASS", "", "10", ""],
           ["client", "1.9.wlan0", "laptop", "ping", "1", "0", "FAIL", "", "30", ""],
           ["client", "1.1.sta0", "sta0", "port_reset", "", "", "PASS", "", "", ""],
           ["client-total", "1.1.sta0", "sta0", "", "", "", "", "", "", "-50"]]
    with tempfile.TemporaryDirectory() as folder:
        rounds = []
        for number, table in enumerate((one, two), 1):
            path = os.path.join(folder, "r%d_summary.csv" % number)
            rp.write_csv(path, [dict(zip(head, row)) for row in table])
            rounds.append({"label": "Round #%d" % number, "summary": path, "tests": "#%d" % number,
                           "files": [("Report", "r%d/report.html" % number)]})
        tests, clients = rp.overall_tables(rounds)
        got = [(t["round"], t["test"], t["passed"], t["verdicts"], t["success %"]) for t in tests]
        assert got == [("Round #1", "mcast", 1, 1, 100.0), ("Round #1", "qos", 7, 8, 87.5),
                       ("Round #2", "ping", 1, 2, 50.0), ("Round #2", "port_reset", 1, 1, 100.0)], got
        assert tests[1]["dl Mbps"] == 3.0 and tests[2]["rtt ms"] == 20.0
        assert [c["role"] for c in clients if c["client"] == "1.1.eth3"] == ["multicast sender"]
        assert {c["rssi avg dBm"] for c in clients if c["client"] == "1.1.sta0"} == {-40.0, -50.0}
        frames = [("Round #1", "<!doctype html><title>one</title>"), ("Round #2", "<p>two</p>")]
        page = open(rp.write_overall(folder, "Candela Report · Overall · demo", "Run ID demo", rounds, frames)).read()
        for text in ("Candela Report · Overall · demo", "83.3%", "10 of 12 verdicts passed", ">2</div>", "multicast sender",
                     "4 tests · + 1 multicast sender", "Port resets", "Full report per round", "&lt;p&gt;two",
                     'href="r1/report.html"', '"colors": 8'):
            assert text in page, text
        for name in ("overall_by_test.csv", "overall_by_client.csv"):
            assert len(rp.rows(os.path.join(folder, name))) == (4 if "test" in name else 6), name
    return "%d tests, %d client rows, 83.3%% overall" % (len(tests), len(clients))


def toolbox_steps(tb):
    """examples/toolbox_steps.py with a fake LANforge: every step, --out_file / @file hand-off, --replace by exact
    name, toolbox options passed to create, and del_stations refusing a real client's port."""
    import tempfile
    from contextlib import redirect_stdout
    from io import StringIO
    from unittest.mock import patch
    sys.path.insert(0, os.path.join(HERE, "examples"))
    import toolbox_steps as steps
    calls = []
    clients = [{"port": "1.1.sta0000", "kind": "virtual"}, {"port": "1.93.wlan0", "kind": "real"}]

    def created(lf, args):
        calls.append(("stations", args.num, args.radio, args.ssid, args.yes))
        return ["1.1.sta0000"]

    def traffic(lf, args, proto, ports, os_of):
        calls.append(("create", proto, tuple(ports), args.upstream, args.download, args.upload, args.multicon))
        return ["1_sta0000_udp_l3"]

    def sampled(lf, args, names, csv_file, duration=None, watch=None):
        calls.append(("monitor", tuple(names), csv_file, duration, tuple(watch or ())))

    fakes = {"Realm": lambda *a: object(), "list_clients": lambda lf: clients, "create_station": created,
             "create_traffic": traffic, "monitor": sampled,
             "target_ports": lambda found, device_list: (device_list.split(","), {}),
             "start_traffic": lambda lf, n: calls.append(("start", tuple(n))),
             "stop_traffic": lambda lf, n: calls.append(("stop", tuple(n))),
             "delete_traffic": lambda lf, n: calls.append(("delete", tuple(n)))}
    with tempfile.TemporaryDirectory() as folder, patch.multiple(steps.tb, **fakes), \
            patch.object(steps.tb.rp, "reports", lambda f: []), \
            patch.object(steps.lf_create_station, "delete_traffic",
                         lambda lf, ports: calls.append(("clean", tuple(ports))) or ([], [])), \
            patch.object(steps.lf_create_station, "delete_stations",
                         lambda lf, ports: calls.append(("rm", tuple(ports))) or True), \
            redirect_stdout(StringIO()):
        stations, cxs = os.path.join(folder, "stations.txt"), os.path.join(folder, "cxs.txt")
        run = lambda *argv: steps.main(["--mgr", "192.0.2.20", *argv])  # noqa: E731
        run("create_stations", "--radio", "1.1.wiphy3", "--num_stations", "1", "--ssid", "lab", "--passwd", "x",
            "--replace", "--out_file", stations)
        assert open(stations).read() == "1.1.sta0000\n" and calls[-1] == ("stations", 1, "1.1.wiphy3", "lab", True)
        run("create_stations", "--radio", "1.1.wiphy3", "--ssid", "lab", "--passwd", "x", "--replace",
            "--out_file", stations)  # --replace: the stations of the last time go first, by exact name
        assert [c[0] for c in calls[-3:]] == ["clean", "rm", "stations"] and calls[-2] == ("rm", ("1.1.sta0000",))
        run("create_cx", "--upstream", "1.1.eth2", "--stations", "@" + stations, "--traffic_type", "lf_udp",
            "--rate_down", "10M", "--rate_up", "1M", "--multicon", "4", "--out_file", cxs)
        assert calls[-1] == ("create", "udp", ("1.1.sta0000",), "1.1.eth2", "10M", "1M", 4), calls[-1]
        assert open(cxs).read() == "1_sta0000_udp_l3\n"
        run("start_cx", "--cx", "@" + cxs)
        run("monitor", "--cx", "@" + cxs, "--stations", "@" + stations, "--duration", "20", "--csv_dir",
            os.path.join(folder, "out"), "--tag", "run1")
        assert calls[-1] == ("monitor", ("1_sta0000_udp_l3",), os.path.join(folder, "out", "run1.csv"), "20s",
                             ("1.1.sta0000",)), calls[-1]
        run("stop_cx", "--cx", "@" + cxs)
        run("del_cx", "--cx", "@" + cxs)
        assert [c[0] for c in calls[-5:]] == ["start", "monitor", "stop", "stop", "delete"], calls[-5:]
        run("del_stations", "--stations", "@" + stations)
        assert calls[-2:] == [("clean", ("1.1.sta0000",)), ("rm", ("1.1.sta0000",))]
        for argv, text in ((("del_stations", "--stations", "1.93.wlan0"), "Not virtual stations"),
                           (("start_cx", "--cx", "a", "--multicon", "4"), "Unknown option")):
            try:
                run(*argv)
                raise AssertionError("must be refused: %s" % (argv,))
            except SystemExit as error:
                assert text in str(error), error
        assert not any(c[0] == "rm" and "1.93.wlan0" in c[1] for c in calls)
    return "create_stations / create_cx / start / monitor / stop / del_cx / del_stations, @file and --out_file"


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
        check("station pre-cleanup (fake LANforge)", lambda: station_cleanup(mods["lf_l3_l4_toolbox"]))
        check("staged scenario (fake LANforge)", lambda: scenario_workflow(mods["lf_l3_l4_toolbox"]))
        check("workflow Python API (fake LANforge)", lambda: workflow_api(mods["lf_l3_l4_toolbox"]))
        check("overall report on fixed data", lambda: overall_report(mods["lf_l3_l4_report"]))
        check("step script (fake LANforge)", lambda: toolbox_steps(mods["lf_l3_l4_toolbox"]))
        check("radios / VAP / VLAN / sniff (fake LANforge)", lambda: lab_ports(mods["lf_l3_l4_toolbox"]))
        check("extended Port Manager stats + charts", lambda: extended_stats(mods["lf_l3_l4_report"]))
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
