#!/usr/bin/env python3
"""
NAME: lf_l3_l4_toolbox.py

PURPOSE:
    Codex Toolbox for LANforge. A run selects clients, creates Layer 3, Layer 4 and Generic traffic, starts it,
    and samples all active layers and Port Manager with one monitor. The reporting script reads the resulting
    files and evaluates each endpoint and client. Suites can run in parallel or one at a time.
    Clients are picked with --device_list exactly as in lf_create_station.py: virtual and real
    clients mix freely (all | virtual | real | OS | SSID | resource | port | hostname | serial).
    Only connected clients (port up with an IP) are tested.

    Working command lines (verified, with results) and every option: lf_l3_l4_toolbox_CLI.md

EXAMPLES:
    # new virtual stations: radios auto-picked from the Resource Manager, plan confirmed first
    ./lf_l3_l4_toolbox.py --mgr 192.168.1.10 stations --num 4 --ssid lab --security wpa2 --passwd secret

    # endpoints on any clients (URL / side B from the upstream port); Windows gets NUL as dest
    ./lf_l3_l4_toolbox.py --mgr 192.168.1.10 create --device_list all --upstream 1.1.eth1 --proto http --dir dl
    ./lf_l3_l4_toolbox.py --mgr 192.168.1.10 create --device_list 1.1.sta0000,android,lin-16 \
        --url "dl https://example.com/ /dev/null"
    ./lf_l3_l4_toolbox.py --mgr 192.168.1.10 create --device_list 1.1.sta0000 --upstream 1.1.eth1 --proto udp

    # control / inspect (no names = every L4 endpoint + every toolbox L3 / multicast endpoint)
    ./lf_l3_l4_toolbox.py --mgr 192.168.1.10 start 1_sta0000_http_l4 1_sta0000_udp_l3
    ./lf_l3_l4_toolbox.py --mgr 192.168.1.10 list --kind l3
    ./lf_l3_l4_toolbox.py --mgr 192.168.1.10 stop 1_sta0000_http_l4 1_sta0000_udp_l3
    ./lf_l3_l4_toolbox.py --mgr 192.168.1.10 delete 1_sta0000_http_l4 1_sta0000_udp_l3

    # monitor: every second, all endpoint + Port Manager + probe stats per endpoint -> CSV (Ctrl+C to stop)
    ./lf_l3_l4_toolbox.py --mgr 192.168.1.10 monitor 1_sta0000_http_l4 1_sta0000_udp_l3 --csv mon.csv

    # test: monitor + PASS/FAIL per endpoint (rules: --pass_pct)
    ./lf_l3_l4_toolbox.py --mgr 192.168.1.10 test 1_sta0000_http_l4 --duration 1m --pass_pct 90

    # run tests by name - same --device_list for every test, every test on every client
    # L4: one endpoint per client (<res>_<port>_<test>_l4); Android phones are split between browser/video
    ./lf_l3_l4_toolbox.py --mgr 192.168.1.10 suite http,ftp --device_list Testing_wpa2 --upstream 1.1.eth2 --duration 1m
    ./lf_l3_l4_toolbox.py --mgr 192.168.1.10 suite video --device_list android --duration 2m --media_quality 4k
    # L3: one CX per client, side A = client, side B = --upstream; rates in bps (K/M/G), MIN-MAX = bursty
    ./lf_l3_l4_toolbox.py --mgr 192.168.1.10 suite tcp,udp --device_list 1.1.sta0000,1.2.sta10 --upstream 1.1.eth3 \
        --upload 2M --download 10M
    # QoS + multi-endpoint + multi-conn: one CX per ToS x --cx_cnt per client, --multicon connections each
    ./lf_l3_l4_toolbox.py --mgr 192.168.1.10 suite udp --device_list Test_Wifi --upstream 1.1.eth3 --tos BE,VI,VO \
        --cx_cnt 2 --download 5M --load_mode intended
    # each L3 suite with its own settings (--l3 "SUITE key=value ..."): qos = one UDP CX per VO / VI / BE / BK
    ./lf_l3_l4_toolbox.py --mgr 192.168.1.10 suite mcast,qos,tcp,udp --device_list Test_Wifi --upstream 1.1.eth3 \
        --l3 "mcast tos=VO" --l3 "qos tos=VO,VI,BE,BK" --l3 "tcp tos=VO multiconn=4 multiendp=10" \
        --l3 "udp tos=VO multiconn=4 multiendp=10"
    # multicast: one sender on --upstream, a receiver on every client
    ./lf_l3_l4_toolbox.py --mgr 192.168.1.10 suite mcast --device_list 1.1.sta0000 --upstream 1.1.eth3 --mcast_rate 5M

    # everything at the same time on the same clients -> one CSV (one row per client per second)
    ./lf_l3_l4_toolbox.py --mgr 192.168.1.10 suite http,ftp,browser,video,tcp,udp,mcast \
        --device_list 1.1.sta0001,1.30.wlan0,1.154.en0 --upstream 1.1.eth2 --duration 5m --csv all.csv

    # one-shot: [new stations on --ssid] + [existing clients as they are] -> endpoints -> test -> cleanup
    ./lf_l3_l4_toolbox.py --mgr 192.168.1.10 run --num 4 --device_list real --ssid lab \
        --security wpa2 --passwd secret --yes --upstream 1.1.eth1 --duration 30s --proto udp
    # add --connect to also move the --device_list clients onto --ssid first

    # Generic tab: ping (lfping / ping per OS) or any command (--gen_cmd) on every client, like any other test
    ./lf_l3_l4_toolbox.py --mgr 192.168.1.10 suite udp,ping --device_list all --upstream 1.1.eth1 --duration 2m
    ./lf_l3_l4_toolbox.py --mgr 192.168.1.10 suite generic --device_list 1.1.sta0000 --upstream 1.1.eth1 \
        --gen_cmd "iperf3 -c {dest} -t 0 -B {ip}"

    # port reset (real + virtual clients) during the traffic, or on its own with --execution series
    ./lf_l3_l4_toolbox.py --mgr 192.168.1.10 suite http,udp,port_reset --device_list all --upstream 1.1.eth1 \
        --duration 5m --reset_count 10 --reset_interval 20 --reset_clients android,virtual

    # groups of clients, each on its own profile (SSID / BSSID, e.g. one DUT radio) and with its own tests
    # (as DeviceConfig --file_name/--group_name/--profile_name; files toolbox_groups.csv / toolbox_profiles.csv)
    ./lf_l3_l4_toolbox.py --mgr 192.168.1.10 suite --group_name g5,g2 --profile_name dut5g,dut2g \
        --group_tests g5=http,udp --group_tests g2=tcp --upstream 1.1.eth1 --duration 1m --yes
    ./lf_l3_l4_toolbox.py --mgr 192.168.1.10 suite udp --group "g5=1.1.sta0000,+4@1.2" --group "g2=android" \
        --profile "dut5g ssid=lab security=wpa2 passwd=secret bssid=aa:bb:cc:dd:ee:01" --group_name g5,g2 \
        --profile_name dut5g --execution series --upstream 1.1.eth1 --yes

    # roaming under traffic (calls toolbox_roaming_standalone.py): hops of attenuators or a robot, --cycles
    ./lf_l3_l4_toolbox.py --mgr 192.168.1.10 roam attenuators --hop "hop1=1.1.3253:0-1" --hop "hop2=1.1.3257" \
        --cycles 2 --tests udp --device_list Test_Wifi --upstream 1.1.eth3
    ./lf_l3_l4_toolbox.py --mgr 192.168.1.10 roam robot --robot_ip 10.28.3.238 --waypoints 1,2 --tests udp \
        --device_list 1.1.sta0000 --upstream 1.1.eth3

USE FROM OTHER SCRIPTS:
    See the commented Python function-call examples at the end of this file.

COPYRIGHT:
    Copyright (C) 2020-2026 Candela Technologies Inc
    License: Free to distribute and modify. LANforge systems must be licensed.
"""
import argparse
import importlib
import logging
import os
import re
import shlex
import sys
import threading
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))  # this folder: the toolbox scripts import each other by name
ROOT = os.path.abspath(os.environ.get("LANFORGE_SCRIPTS") or os.path.join(HERE, "..", ".."))  # lanforge-scripts
for _p in (HERE, ROOT):
    if _p not in sys.path:
        sys.path.insert(0 if _p == HERE else len(sys.path), _p)
if not os.path.isdir(os.path.join(ROOT, "py-json")):
    raise SystemExit("lanforge-scripts not found at %s: keep this folder in lanforge-scripts/py-scripts/ or set "
                     "LANFORGE_SCRIPTS=/path/to/lanforge-scripts" % ROOT)

LFUtils = importlib.import_module("py-json.LANforge.LFUtils")
realm = importlib.import_module("py-json.realm")
lf_logger_config = importlib.import_module("py-scripts.lf_logger_config")
lf_create_station = importlib.import_module("lf_create_station")  # same folder
rp = importlib.import_module("lf_l3_l4_report")  # reporting from saved run files
Monitor = importlib.import_module("lf_l3_l4_monitor").Monitor
Realm = realm.Realm

# names other scripts use through this module (tb.kind_of, tb.list_clients ...)
_num = rp._num
kind_of = rp.kind_of            # "1_sta0000_http_l4" -> "l4"
token_of = rp.token_of          # "1_sta0000_udp-VO-c2_l3" -> "udp-VO-c2"
write_csv = rp.write_csv
append_csv = rp.append_csv
fields_query = rp.fields_query  # ?fields=... for LANforge list requests
# station creation (virtual + real clients) lives in lf_create_station.py
each = lf_create_station.each                      # each(function, items): runs it on every item in parallel
keyed = lf_create_station.keyed                    # LANforge list reply -> {name: row}
list_clients = lf_create_station.list_clients
select_clients = lf_create_station.select_clients
wifi_port = lf_create_station.wifi_port            # {port: client} / {port: client[field]}

logger = logging.getLogger(__name__)


class RuntimeLFRequestFilter(logging.Filter):
    """Hide verbose LANforge response blocks from the console; file handlers still receive the full records."""

    def filter(self, record):
        return os.path.basename(getattr(record, "pathname", "")) != "LFRequest.py"


def filter_runtime_lanforge_errors(enabled=True):
    """Apply the LFRequest filter only to terminal handlers, never to run-file handlers."""
    if not enabled:
        return
    for handler in logging.getLogger().handlers:
        if isinstance(handler, logging.StreamHandler) and not isinstance(handler, logging.FileHandler):
            handler.addFilter(RuntimeLFRequestFilter())
RESULTS_DIR = os.path.join(HERE, "l3_l4_toolbox_results")


def split_commas(text):
    """'VO, VI,BE' -> ['VO', 'VI', 'BE']. A list is returned as it is, None gives []."""
    if isinstance(text, list):
        return text
    words = []
    for word in str(text or "").split(","):
        word = word.strip()
        if word:
            words.append(word)
    return words


# ---- traffic layers: one class per layer, same interface ----

class Traffic:
    """Shared by every layer. Names: <res>_<port>_<token>_<kind>, token = <test>[-<variant>...]; CX = CX_<name>.
    A layer sets kind / TESTS (its suite table: one row of settings per suite) / KEYS (settings --<kind> and
    create_traffic() may change) / SIDES, and writes settings(suite), prepare(test, ports, per_client, cfg) (once
    per suite: server side; returns endpoints it made), add(port, os_of, test, name, tos, cfg) (one client's
    endpoint(s) + CX) and stats() ({name: row} of its endpoints)."""
    kind = ""
    TESTS = {}
    KEYS = ()
    NUMBERS = ()  # KEYS read as a number
    LISTS = ()    # KEYS read as a comma list
    SIDES = ("",)  # endpoints behind one name: <name><side> (L3: -A / -B)
    FIELDS = ["rx rate", "tx rate", "rx bytes", "tx bytes"]  # `list` default columns
    # verdict targets, filled by each layer's add() -> _run.json (report): {name: L3 {"conns": TCP connections,
    # "tos": ToS, "a" / "b": bps that CX side should carry in total}, multicast {"tx" sender / "rx" receiver bps},
    # L4 {"min_rate": explicitly requested payload rate in bps}}
    CONNS = {}

    def __init__(self, lf, args=None, **override):
        self.lf = lf
        self.args = args          # the parsed CLI: only creating endpoints needs it
        self.override = override  # create_traffic() keyword settings: they win over everything else

    @classmethod
    def is_suite(cls, name):
        """True if `name` is a suite of this layer."""
        return name in cls.TESTS

    def suite_options(self, suite):
        """The --<kind> "SUITE key=value ..." settings of one suite, e.g. --l3 "tcp tos=VO multiconn=4" ->
        {"tos": ["VO"], "multiconn": 4}. NUMBERS are read as int (0x.. = hex), LISTS as a comma list, the rest as
        text. Every --<kind> value is checked, not only this suite's; a later value for the same key wins."""
        option = "--" + self.kind
        specs = getattr(self.args, self.kind, None) or []
        found = {}
        for spec in specs:
            words = shlex.split(spec)
            if words:
                name = words[0]
            else:
                name = ""
            if not self.is_suite(name):
                raise SystemExit("%s '%s': '%s' is not a suite of this layer" % (option, spec, name))
            for pair in words[1:]:
                key, sep, value = pair.partition("=")
                if not sep or key not in self.KEYS:
                    raise SystemExit("%s '%s': '%s' is not key=value, key one of %s"
                                     % (option, spec, pair, ", ".join(self.KEYS)))
                if key in self.LISTS:
                    value = split_commas(value)
                elif key in self.NUMBERS:
                    if value.lower().startswith("0x"):
                        value = int(value, 16)
                    else:
                        value = int(value, 10)
                if name == suite:
                    found[key] = value
        return found

    def settings(self, suite):
        """The settings one suite runs with (Generic tab; L4 and L3 have their own):
          1. the suite's row in TESTS   2. --<kind> "SUITE key=value ..."   3. create_traffic() keyword settings"""
        cfg = dict(self.TESTS.get(suite) or {})
        cfg.update(self.suite_options(suite))
        for key, value in self.override.items():
            if value is not None:
                cfg[key] = value
        return cfg

    def port_ip(self, port):
        """IP of a LANforge port (1.1.eth2) or None."""
        shelf, resource, name = LFUtils.name_to_eid(port)[:3]
        reply = self.lf.json_get("/port/%s/%s/%s?fields=ip" % (shelf, resource, name)) or {}
        return reply.get("interface", {}).get("ip")

    def add_cx(self, name, tx, rx="NA", timer=True):
        """CX_<name> over endpoints tx / rx (rx NA = one-sided: L4, Generic); timer = 1 s stats (default 5 s)."""
        if timer:
            self.lf.json_post("/cli-json/set_endp_report_timer", {"endp_name": tx, "milliseconds": 1000})
        if rx == "NA":
            suppress = True
        else:
            suppress = None
        self.lf.json_post("/cli-json/add_cx", {"alias": "CX_" + name, "test_mgr": "default_tm", "tx_endp": tx,
                                               "rx_endp": rx}, suppress_related_commands_=suppress)

    def endpoint_variants(self, test, cfg):
        """Layer 4 and Generic use one endpoint per client."""
        return [(test, None)]

    def endpoint_name(self, port, token):
        resource, port_name = LFUtils.name_to_eid(port)[1:3]
        tag = getattr(self.args, "scenario_tag", None)
        suffix = "_p" + tag if tag else ""
        return f"{resource}_{port_name}_{token}{suffix}_{self.kind}"

    def endpoint_jobs(self, ports, variants):
        jobs = []
        for port in ports:
            for token, tos in variants:
                jobs.append((port, self.endpoint_name(port, token), tos))
        return jobs

    def create(self, ports, os_of, test):
        """Every endpoint of one suite on `ports`: the layer's prepare() once (server side), then add() per client
        per variant, in parallel. Returns the names once LANforge lists them."""
        cfg = self.settings(test)
        variants = self.endpoint_variants(test, cfg)
        ports = list(ports)
        per_client = len(variants)
        logger.info("Preparing %s (%s) for %d client port(s), %d endpoint job(s) per client",
                    test, self.kind, len(ports), per_client)

        jobs = self.endpoint_jobs(ports, variants)

        names = self.prepare(test, ports, per_client, cfg)
        logger.info("Creating %d %s endpoint job(s)", len(jobs), test)

        def add_one(job):
            port, name, tos = job
            logger.debug("Creating %s on %s", name, port)
            return self.add(port, os_of, test, name, tos, cfg)

        names.extend(each(add_one, jobs))
        logger.info("Waiting for LANforge to list %d %s traffic name(s)", len(names), test)
        self.wait(names)
        return names

    def control(self, names, action):
        """start / stop / delete endpoints by toolbox name. Behind a name: CX_<name> over the endpoints <name><side>
        (SIDES: L3 '-A' / '-B', others the name itself); multicast endpoints have no CX (start_endp / stop_endp).
        delete: every CX first, then the endpoints (an endpoint removed right after its CX is still 'in' it)."""
        cx_names = []         # CX_<name> of every name with a CX
        lone_endpoints = []   # multicast endpoints: no CX, started / stopped one by one
        endpoints = []        # every endpoint behind the names
        for name in names:
            if token_of(name).startswith("mcast"):
                lone_endpoints.append(name)
                endpoints.append(name)
            else:
                cx_names.append("CX_" + name)
                for side in self.SIDES:
                    endpoints.append(name + side)

        if action == "delete":
            each(self.lf.rm_cx, cx_names)
            each(self.lf.rm_endp, endpoints)
            return

        if action == "start":
            state = "RUNNING"
        else:
            state = "STOPPED"

        def set_cx_state(cx):
            # A CX started ~0.1 s after LANforge first lists it can be refused (rv 22, Invalid argument): ping
            # (Generic, started first) never ran in a tcp,udp,ping round and scored 0 %. Refused starts are retried.
            for attempt in range(6 if action == "start" else 1):
                if attempt:
                    time.sleep(1)
                    logger.info("Starting %s again: LANforge refused the start", cx)
                answer = self.lf.json_post("/cli-json/set_cx_state",
                                           {"test_mgr": "default_tm", "cx_name": cx, "cx_state": state})
                if answer is not None:
                    return
            if action == "start":
                logger.warning("LANforge refused to start %s", cx)

        def start_or_stop_endpoint(endpoint):
            self.lf.json_post("/cli-json/%s_endp" % action, {"endp_name": endpoint})

        each(set_cx_state, cx_names)
        each(start_or_stop_endpoint, lone_endpoints)

        if action == "start":
            # a started endpoint's stats stay old (run False, 0s) for ~15 s unless LANforge is asked to refresh
            def refresh(endpoint):
                self.lf.json_post("/cli-json/show_endpoints", {"endpoint": endpoint})
            each(refresh, endpoints)

    def existing(self):
        """The names LANforge lists for this layer; None when it refuses the list (its GUI tab hidden)."""
        stats = self.stats()
        if stats is None:
            return None
        return set(stats)

    def wait(self, names, timeout=30):
        """Wait until the endpoints are listed (Realm.wait_until_cxs_appear can't see L4: /cx is L3-only). A layer
        LANforge will not list (e.g. the Generics tab hidden: ping runs but cannot be read) is not waited for."""
        end = time.time() + timeout
        expected = set(names)
        missing = expected
        while time.time() < end:
            have = self.existing()
            if have is None:
                logger.warning("%s endpoints cannot be listed (GUI tab hidden): not waiting for them", self.kind)
                return False
            missing = expected - have
            if not missing:
                logger.info("LANforge lists all %d %s traffic name(s)", len(expected), self.kind)
                return True
            time.sleep(1)
        logger.warning("%s endpoints not visible after %ds: %s", self.kind, timeout, sorted(missing))
        return False


# ---- Layer 4 ----


class L4Test(Traffic):
    """Layer-4 (add_l4_endp): one endpoint + CX per client, <res>_<port>_<suite>_l4. Android runs browser / video in
    the WE-CAN app (it reads the endpoint); Windows writes to NUL."""
    kind = "l4"
    # one row per suite:
    #   proto   curl protocol (http, https, ftp, sftp, scp, tftp, smtp ...); any name without a row runs as that proto
    #   server  True = switch on LANforge's HTTP / FTP service on --upstream; URL = <dir> <proto>://[user:pw@]<ip><path>
    #   site    take the URL from this CLI option instead (--browser_url / --video_url)
    #   app     True = Android runs it in the WE-CAN app, other clients fetch the same URL with curl
    #   fields  extra add_l4_endp fields for the app clients;  media  True = set_l4_endp media source / quality
    TESTS = {
        "http":    {"proto": "http", "server": True, "path": "/"},
        "ftp":     {"proto": "ftp", "server": True, "path": "/ftp_test.txt"},  # made if missing (2 MB, --file_size)
        "browser": {"proto": "http", "site": "browser_url", "app": True,
                    "fields": {"proxy_auth_type": 0x2200, "timeout": 1000}},              # 0x2200 = real browser
        "video":   {"proto": "http", "site": "video_url", "app": True, "media": True,
                    "fields": {"proxy_auth_type": 0x12200, "timeout": 1000,                # 0x12200 = video player
                               "ssl_cert_fname": "ca-bundle.crt", "proxy_port": 0}},
    }
    # this run: what each L4 suite fetched, its direction, and any explicitly requested minimum rate
    # -> _run.json "suites" (report)
    RUN_INFO = {}
    # Layer-4 (Layer-4 tab) fields written per endpoint (user, 2026-11-12 / 2026-11-17)
    STAT_FIELDS = (
        "total-urls", "total-err", "bytes-rd", "bytes-wr", "rx rate (last)", "tx rate (last)", "status", "type",
        "urls/s", "timeout", "bad-proto", "bad-url", "nf (4xx)", "other-err", "redir", "read", "rpt timer",
        "time-stamp", "total-buffers", "total-rebuffers", "total-wait-time", "uc-avg", "uc-max", "uc-min",
        "audio-format-bitrate", "video-format-bitrate", "video-quality",
        "rslv-h", "!conn", "acc. denied", "login-denied",  # why a URL failed: DNS, connection, denied, login
        # not written for now - uncomment to add them back: "ftp-host", "ftp-port", "ftp-stor", "tx rate", "rx rate",
        # "rslv-p", "eid", "entity id", "elapsed", "write", "fb-avg", "fb-max", "fb-min", "frame-rate", "http-p",
        # "http-r", "http-t", "dns-avg", "dns-max", "dns-min",
    )
    # video (--media_source / --media_quality): set_l4_endp codes, and the bps a stream needs (L4 verdict)
    MEDIA_SOURCE = {"dash": "1", "smooth_streaming": "2", "hls": "3", "progressive": "4", "rtsp": "5"}
    MEDIA_QUALITY = {"4k": "0", "8k": "1", "1080p": "2", "720p": "3", "360p": "4"}
    FTP_FILE_SIZE = "2MB"  # made when the FTP download file is missing
    # the LANforge service switched on for a server suite: (set_port current_flags, interest)
    SERVER_FLAGS = {"http": (0x200000000000, 0x8000000), "ftp": (0x400000000000, 0x10000000)}
    # --l4 / create_traffic keys; EXTRA = add_l4_endp fields sent only when set: timeout (connect, ms, default 10000),
    # ip_addr (local / secondary IP), user_agent (or SMTP-TO list), dns_cache_timeout (s), proxy_server / proxy_port /
    # proxy_userpwd (user:passwd) / proxy_auth_type (bits, default 0x200), http_auth_type (bits), ssl_cert_fname
    # (https default ca-bundle.crt), quiesce_after (URLs) / quiesce_after_sec, block_size (TFTP), smtp_from
    EXTRA = ("timeout", "ip_addr", "user_agent", "dns_cache_timeout", "proxy_server", "proxy_port", "proxy_userpwd",
             "proxy_auth_type", "http_auth_type", "ssl_cert_fname", "quiesce_after", "quiesce_after_sec", "block_size",
             "smtp_from")
    KEYS = ("proto", "url", "dir", "path", "url_rate", "max_speed", "min_rate") + EXTRA
    NUMBERS = ("url_rate", "max_speed", "min_rate", "timeout", "dns_cache_timeout", "proxy_port", "proxy_auth_type",
               "http_auth_type", "quiesce_after", "quiesce_after_sec", "block_size")
    FIELDS = ["status", "urls/s", "total-urls", "bytes-rd", "bytes-wr", "rx rate (last)", "tx rate (last)", "total-err"]
    # older LANforge builds (e.g. 10.28.3.53) have no '(last)' rate columns on the Layer-4 tab, only these
    OLD_RATES = {"rx rate (last)": "rx rate", "tx rate (last)": "tx rate"}
    _old_rates = set()  # managers that refused the '(last)' columns

    @classmethod
    def is_suite(cls, name):
        """Anything that is not an L3 / Generic test or port_reset is a curl proto."""
        if not name:
            return False
        if name in L3Test.TESTS or name in GenTest.TESTS or name == PortReset.NAME:
            return False
        return True

    def settings(self, suite):
        """The settings one L4 suite runs with. A later step wins for the keys it sets:
          1. the suite's row in TESTS (a suite without a row: that curl proto, path /)
          2. the L4 options given on the command line (--url, --dir, --path, --url_rate, --max_speed)
          3. --l4 "SUITE key=value ..."
          4. create_traffic() keyword settings"""
        a = self.args
        if suite in self.TESTS:
            cfg = dict(self.TESTS[suite])
        else:
            cfg = {"proto": suite, "path": "/"}

        given = {"dir": a.dir, "path": a.path, "url_rate": a.url_rate, "max_speed": a.max_speed}
        if not cfg.get("site"):  # --url is not for browser / video: they open their site
            given["url"] = a.url
        for key, value in given.items():
            if value is not None:
                cfg[key] = value

        cfg.update(self.suite_options(suite))

        for key, value in self.override.items():
            if value is not None:
                cfg[key] = value
        return cfg

    def prepare(self, test, ports, per_client, cfg=None):
        """Once per suite: the server on --upstream (HTTP / FTP service, FTP file) and the URL every client fetches."""
        a = self.args
        if cfg is None:
            cfg = self.settings(test)
        info = {"proto": cfg["proto"]}
        L4Test.RUN_INFO[test] = info  # what it fetches -> _run.json "suites"

        # LANforge's own HTTP / FTP server on the upstream port
        if cfg.get("server") and a.upstream and not cfg.get("url"):
            shelf, resource, port = LFUtils.name_to_eid(a.upstream)[:3]
            flags, interest = self.SERVER_FLAGS[cfg["proto"]]
            self.lf.json_post("/cli-json/set_port", {"shelf": shelf, "resource": resource, "port": port,
                                                     "current_flags": flags, "interest": interest})
            logger.info("Enabled the %s service on upstream port %s", cfg["proto"].upper(), a.upstream)
            if cfg["proto"] == "ftp":  # download file checked (2 MB if missing); --file_size recreates it
                host = getattr(a, "mgr", None) or self.lf.lfclient_host
                info["file_size"] = self.ftp_file(host, a.file_size, cfg["path"], a.ftp_user, a.ftp_passwd)

        # the URL every client fetches
        if cfg.get("url"):
            self.url = cfg["url"]
        elif cfg.get("site"):
            site = getattr(a, cfg["site"])
            if "://" not in site:
                site = "http://" + site
            self.url = "dl %s /dev/null" % site
        elif a.upstream:
            ip = self.port_ip(a.upstream)
            if cfg["proto"] in ("ftp", "sftp", "scp"):
                auth = "%s:%s@" % (a.ftp_user, a.ftp_passwd)
            else:
                auth = ""
            dest = a.dest or "/dev/null"
            self.url = "%s %s://%s%s%s %s" % (cfg["dir"], cfg["proto"], auth, ip, cfg["path"], dest)
        else:
            sys.exit("%s needs --url or --upstream" % test)
        info["url"] = re.sub(r"(://[^:/@\s]+:)[^@\s]+@", r"\1****@", self.url)  # FTP password masked
        info["direction"] = "ul" if self.url.split()[:1] == ["ul"] else "dl"

        if cfg.get("media"):
            info["source"] = a.media_source
            info["quality"] = a.media_quality
        if cfg.get("min_rate"):
            info["min_rate"] = cfg["min_rate"]
        return []

    @staticmethod
    def ftp_file(host, size, path, user="lanforge", passwd="lanforge"):
        """Make sure the FTP download file is in the user's home on the LANforge (fallocate, as lf_ftp.py does).
        size None = keep an existing file, create an L4Test.FTP_FILE_SIZE one if missing; a size = always
        recreate it. Returns its size in bytes."""
        import paramiko
        ssh = paramiko.SSHClient()
        ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
        ssh.connect(host, username=user, password=passwd, timeout=15)
        try:
            file_name = "~/" + path.lstrip("/")
            # fallocate never shrinks an existing file, so remove it first
            make = "rm -f %s && fallocate -l %s %s" % (file_name, size or L4Test.FTP_FILE_SIZE, file_name)
            if size:
                cmd = make
            else:
                cmd = "if [ -e %s ]; then echo kept; else %s && echo created; fi" % (file_name, make)
            cmd = cmd + "; stat -c %%s %s" % file_name  # + its size in bytes (report)
            _, out, err = ssh.exec_command(cmd)
            if out.channel.recv_exit_status():
                raise RuntimeError("fallocate failed: %s" % err.read().decode().strip())
            lines = out.read().decode().split()
            nbytes = None
            if lines and lines[-1].isdigit():
                nbytes = int(lines[-1])
            if len(lines) > 1:
                what = lines[0]  # kept / created
            else:
                what = "created %s" % size
            logger.info("ftp file %s on %s: %s, %s bytes", file_name, host, what, nbytes)
            return nbytes
        finally:
            ssh.close()

    def add(self, port, os_of, test, name, tos, cfg=None):
        """One client's endpoint + CX. App fields only where the app runs (Android); Windows writes to NUL."""
        a = self.args
        if cfg is None:
            cfg = self.settings(test)
        client_os = os_of.get(port)
        app = not cfg.get("app") or client_os == "Android"
        url = self.url
        if client_os == "Windows":
            url = url.replace(" /dev/null", " NUL")

        shelf, resource, port_name = LFUtils.name_to_eid(port)[:3]
        endp = {"alias": name, "type": "l4_generic", "url": url, "url_rate": cfg["url_rate"],
                "max_speed": cfg["max_speed"], "timeout": 10000, "proxy_auth_type": 0x200,
                "shelf": shelf, "resource": resource, "port": port_name}
        if "https://" in url:
            endp["ssl_cert_fname"] = "ca-bundle.crt"
        if app:
            endp.update(cfg.get("fields", {}))
        for key in self.EXTRA:  # --l4 extras win over the app fields
            if key in cfg:
                endp[key] = cfg[key]
        self.lf.json_post("/cli-json/add_l4_endp", endp, suppress_related_commands_=True)

        want = cfg.get("min_rate")
        if want:
            Traffic.CONNS[name] = {"min_rate": want}
        else:
            Traffic.CONNS.pop(name, None)

        if app and cfg.get("media"):
            self.lf.json_post("/cli-json/set_l4_endp", {"alias": name,
                                                        "media_source": self.MEDIA_SOURCE[a.media_source],
                                                        "media_quality": self.MEDIA_QUALITY[a.media_quality]})
        self.add_cx(name, name)
        return name

    def control(self, names, action, check=10):
        """As Traffic.control; start: an L4 endpoint started within seconds of creation can sit in 'Run' with
        0 URLs / 0 errors until it is stopped and started again (LANforge 5.5.3/5.5.4): check after `check` s,
        restart the idle ones."""
        super().control(names, action)
        if action != "start" or not names:
            return
        logger.info("Giving %d Layer 4 endpoint(s) %g s to begin making requests", len(names), check)
        time.sleep(check)
        stats = self.stats(["total-urls", "total-err", "bytes-rd", "bytes-wr"])
        idle = []
        for name in names:
            row = stats.get(name, {})
            if not any(rp._num(row.get(field)) > 0 for field in ("total-urls", "total-err", "bytes-rd", "bytes-wr")):
                idle.append(name)
        if idle:
            logger.info("Restarting %d idle Layer 4 endpoint(s)", len(idle))
            logger.debug("Idle Layer 4 endpoints: %s", idle)
            super().control(idle, "stop")
            time.sleep(2)
            super().control(idle, "start")

    def stats(self, fields=None):
        """{name: row} with STAT_FIELDS (or `fields`; [] = names only), asked from LANforge as a field list. A manager
        that refuses the '(last)' rate columns is asked for 'rx rate' / 'tx rate' instead (remembered), stored under the
        '(last)' names so verdicts and reports read them the same way."""
        if fields is None:
            fields = self.STAT_FIELDS
        want = ["name"] + list(fields)
        manager = self.lf.lfclient_url

        if manager not in L4Test._old_rates:
            reply = self.lf.json_get("/layer4/list" + fields_query(want))
            asks_last_rates = False
            for field in want:
                if field in self.OLD_RATES:
                    asks_last_rates = True
                    break
            if reply is not None or not asks_last_rates:
                return keyed((reply or {}).get("endpoint"))
            logger.info("LANforge %s has no '(last)' L4 rate columns: using 'rx rate' / 'tx rate'", manager)
            L4Test._old_rates.add(manager)

        # an older build: ask for 'rx rate' / 'tx rate', give them back under the '(last)' names
        old_fields = []
        back = {}  # old name -> '(last)' name
        for field in want:
            if field in self.OLD_RATES:
                old_fields.append(self.OLD_RATES[field])
                back[self.OLD_RATES[field]] = field
            else:
                old_fields.append(field)
        reply = self.lf.json_get("/layer4/list" + fields_query(old_fields))
        rows = {}
        for name, row in keyed((reply or {}).get("endpoint")).items():
            renamed = {}
            for key, value in row.items():
                renamed[back.get(key, key)] = value
            rows[name] = renamed
        return rows

    def existing(self):
        return set(self.stats([]))


# ---- Layer 3 ----


class L3Test(Traffic):
    """Layer-3 (add_endp), as create_l3.py / WiFi Capacity / multicast_profile. CX suites: per client one CX per ToS
    x multiendp, <res>_<port>_<suite>[-<ToS>][-c<n>]_l3, side A (-A) on the client, side B (-B) on --upstream.
    mcast: sender <res>_<port>_mcast-tx_l3 on --upstream + a receiver per client, no CX."""
    kind = "l3"
    # one row per suite:
    #   proto      tcp | udp | tcp6 | udp6 (per client: side A on the client, side B on --upstream, one CX)
    #              or mcast (one sender on --upstream, a receiver on every client, no CX)
    #   tos        one CX per value per client (BE | BK | VI | VO | Voice | Video | number); [] = no ToS
    #   multiconn  TCP connections per endpoint (UDP / multicast: 1);  multiendp  CXs per client per ToS value
    TESTS = {
        "tcp":   {"proto": "tcp",   "tos": [], "multiconn": 10, "multiendp": 1},  # 10 connections as WiFi Capacity
        "udp":   {"proto": "udp",   "tos": [], "multiconn": 1,  "multiendp": 1},
        "tcp6":  {"proto": "tcp6",  "tos": [], "multiconn": 10, "multiendp": 1},
        "udp6":  {"proto": "udp6",  "tos": [], "multiconn": 1,  "multiendp": 1},
        "qos":   {"proto": "udp",   "tos": ["VO", "VI", "BE", "BK"], "multiconn": 1, "multiendp": 1},  # one CX per AC
        "mcast": {"proto": "mcast", "tos": ["VO"], "multiconn": 1,  "multiendp": 1},  # VO unless --multicast_tos /
        # --l3 "mcast tos=..." (one stream: the first value, on the sender and every receiver; one receiver per client)
    }
    # LANforge endpoint type per proto
    ENDP_TYPE = {"tcp": "lf_tcp", "udp": "lf_udp", "tcp6": "lf_tcp6", "udp6": "lf_udp6", "mcast": "mc_udp"}
    # Layer-3 /endp fields written per endpoint (user, 2026-11-17); a CX's two sides as a.<field> / b.<field>
    STAT_FIELDS = (
        "tx rate (last)", "rx rate (last)", "type",
        # read by the toolbox / report: endpoint name, running (rates count only then), RTT (delay of side A + side B),
        # rx / tx drop %
        "name", "run", "delay", "rx drop %",
        # not written for now - uncomment to add them back (PASS/FAIL targets come from <stem>_run.json; rx bytes would
        # let the report restart an endpoint's averages when its counters go back to 0 after a restart): "rx bytes",
        # "jitter", "cx active", "min rate", "max rate", "tx bytes", "rx pkts ll", "tx pkts ll", "dropped", "ooo pkts",
        # "dup pkts", "rx rate", "tx rate", "pattern", "tcp rtx", "cwnd", "source addr", "destination addr", "eid",
        # "group rate",
    )
    # --l3 / create_traffic keys; EXTRA = add_endp fields sent only when set: payload_pattern (increasing | decreasing
    # | random | zeros | ones | PRBS_11_8_10 ...), use_checksum (YES | NO), ttl (multicast default 32),
    # send_bad_crc_per_million
    EXTRA = ("payload_pattern", "use_checksum", "ttl", "send_bad_crc_per_million")
    KEYS = ("proto", "tos", "multiconn", "multiendp", "upload", "download") + EXTRA
    NUMBERS = ("multiconn", "multiendp", "ttl", "send_bad_crc_per_million")
    LISTS = ("tos",)
    FIELDS = ["a.rx rate (last)", "b.rx rate (last)", "a.run", "a.delay", "rx rate (last)", "tx rate (last)"]
    SIDES = ("-A", "-B")  # side A on the client, side B on --upstream
    UNITS = {"": 1, "K": 1e3, "M": 1e6, "G": 1e9}

    @staticmethod
    def span(value):
        """'1M' -> (1000000, 1000000), '1M-5M' -> (1000000, 5000000), '-1' -> (-1, -1); K/M/G = 10^3/6/9."""
        m = re.match(r"^\s*(-?[\d.]+)([KMG]?)(?:\s*-\s*([\d.]+)([KMG]?))?\s*$", str(value), re.I)
        if not m:
            raise SystemExit("bad rate/size '%s' (e.g. 1M, 500K-2M, 1472, 64-1472)" % value)
        low = int(float(m.group(1)) * L3Test.UNITS[m.group(2).upper()])
        if m.group(3):
            high = int(float(m.group(3)) * L3Test.UNITS[m.group(4).upper()])
        else:
            high = low
        return low, high

    def settings(self, suite):
        """The settings one L3 suite runs with. A later step wins for the keys it sets:
          1. the suite's row in TESTS
          2. the L3 options given on the command line (--tos or --multicast_tos for mcast, --multicon, --cx_cnt,
             --upload, --download)
          3. --l3 "SUITE key=value ..."
          4. create_traffic() keyword settings
        then checked: proto must stay a CX proto (or mcast for mcast); UDP / multicast carry one connection."""
        a = self.args
        row = self.TESTS[suite]
        cfg = dict(row)

        if row["proto"] == "mcast":
            tos = split_commas(a.multicast_tos)
        else:
            tos = split_commas(a.tos)
        given = {"tos": tos or None, "multiconn": a.multicon, "multiendp": a.cx_cnt, "upload": a.upload,
                 "download": a.download}
        for key, value in given.items():
            if value is not None:
                cfg[key] = value

        cfg.update(self.suite_options(suite))

        for key, value in self.override.items():
            if value is not None:
                cfg[key] = value

        proto = cfg["proto"]
        if proto not in self.ENDP_TYPE or (proto == "mcast") != (row["proto"] == "mcast"):
            raise SystemExit("--l3 proto=%s: one of tcp, udp, tcp6, udp6 (mcast only for mcast)" % proto)
        cfg["tos"] = split_commas(cfg["tos"])
        cfg["etype"] = self.ENDP_TYPE[proto]
        if "tcp" not in proto:
            cfg["multiconn"] = 1  # UDP / multicast endpoints carry one flow
        return cfg

    def endpoint_variants(self, test, cfg):
        """Create one variant per ToS and endpoint number, or one multicast receiver per client."""
        tos_values = cfg["tos"] or [None]
        if cfg["proto"] == "mcast":
            logger.info("Layer 3 %s uses one multicast sender and one receiver per client, ToS %s",
                        test, tos_values[0] or "default")
            return [(test, tos_values[0])]

        count = cfg["multiendp"]
        logger.info("Layer 3 %s uses %s, %d endpoint(s) per ToS and client, %d connection(s) per endpoint",
                    test, ", ".join(map(str, tos_values)) if cfg["tos"] else "default ToS", count, cfg["multiconn"])
        variants = []
        for tos in tos_values:
            token = test
            if tos:
                token += "-" + tos
            for number in range(1, count + 1):
                if count > 1:
                    variants.append(("%s-c%d" % (token, number), tos))
                else:
                    variants.append((token, tos))
        return variants

    def prepare(self, test, ports, per_client, cfg=None):
        """Once per suite: the multicast sender, or the rate split for the CX suites (per_client = CXs per client)."""
        a = self.args
        if cfg is None:
            cfg = self.settings(test)
        if not a.upstream:
            raise SystemExit("%s needs --upstream (side B / multicast sender)" % test)
        if cfg["proto"] == "mcast":
            sender = self.multicast_sender_name(a.upstream)
            if cfg["tos"]:
                tos = cfg["tos"][0]
            else:
                tos = None
            self.mcast(sender, a.upstream, self.span(a.mcast_rate), self.span(a.download_pdu), -1, "NO", tos, cfg)
            return [sender]
        # as WiFi Capacity: a client's rate (per_client) or total / clients (intended) is split over the client's
        # CXs (ToS x multiendp) and, for TCP, its connections; per_cx = every connection the full rate
        if a.load_mode == "per_cx":
            self.share = 1
        elif a.load_mode == "intended":
            self.share = per_client * len(ports)
        else:
            self.share = per_client
        return []

    def multicast_sender_name(self, upstream):
        return self.endpoint_name(upstream, "mcast-tx")

    def add_endp(self, alias, port, etype, rate=(0, 0), pdu=(-1, -1), multi_conn=1, ip_port=-1, tos=None,
                 flags=(), **extra):
        """One L3 / multicast endpoint (add_endp). rate/pdu = (min, max): max > min = bursty rate / random size."""
        shelf, resource, port_name = LFUtils.name_to_eid(port)[:3]
        endp = {"alias": alias, "shelf": shelf, "resource": resource, "port": port_name, "type": etype,
                "ip_port": ip_port, "min_rate": rate[0], "max_rate": max(rate), "min_pkt": pdu[0],
                "multi_conn": multi_conn}
        if rate[1] > rate[0]:
            endp["is_rate_bursty"] = "YES"
        else:
            endp["is_rate_bursty"] = "NO"
        if pdu[1] > pdu[0] > 0:
            endp["is_pkt_sz_random"] = "YES"
        else:
            endp["is_pkt_sz_random"] = "NO"
        if pdu[1] > pdu[0]:
            endp["max_pkt"] = pdu[1]
        else:
            endp["max_pkt"] = 0
        for key, value in extra.items():
            if value is not None:
                endp[key] = value
        self.lf.json_post("/cli-json/add_endp", endp, suppress_related_commands_=True)
        for flag in flags:
            self.lf.json_post("/cli-json/set_endp_flag", {"name": alias, "flag": flag, "val": 1})
        self.lf.json_post("/cli-json/set_endp_report_timer", {"endp_name": alias, "milliseconds": 1000})  # default 5 s
        if tos:
            self.lf.set_endp_tos(alias, tos)  # BE / BK / VI / VO / Voice / Video or a number

    def add(self, port, os_of, test, name, tos, cfg=None):
        """One client's endpoints for one variant: a multicast receiver, or side A + side B + their CX."""
        a = self.args
        if cfg is None:
            cfg = self.settings(test)
        if cfg["proto"] == "mcast":
            return self.mcast(name, port, (0, 0), self.span(a.upload_pdu), a.mcast_port, "YES", tos, cfg)

        tcp = "tcp" in cfg["proto"]
        conns = cfg["multiconn"]
        if a.ip_port is not None:
            ip_port = a.ip_port
        elif tcp and conns > 1:
            ip_port = 0
        else:
            ip_port = -1
        if tcp:
            flags = ("AutoHelper",)
        else:
            flags = ("AutoHelper", "UseAutoNAT")
        # the rate set = the client's total: split over its CXs (share) and, unless per_cx, its connections
        if a.load_mode != "per_cx":
            split = self.share * conns
        else:
            split = self.share
        extra = {}
        for key in self.EXTRA:
            if key in cfg:
                extra[key] = cfg[key]

        # what each side of this CX should carry in total (rate per connection x connections): the verdict's
        # target (Android runs 1 connection at that total rate, so LANforge's min rate x conns would count it twice)
        Traffic.CONNS[name] = {"conns": conns, "tos": tos}
        sides = (("-A", port, cfg["upload"], a.upload_pdu, ip_port),
                 ("-B", a.upstream, cfg["download"], a.download_pdu, -1))
        for side, where, rate, pdu, side_ip_port in sides:
            rates = []
            for r in self.span(rate):
                if r:
                    r = max(1, round(r / split))
                rates.append(r)
            rates = tuple(rates)
            Traffic.CONNS[name][side[1].lower()] = rates[0] * conns
            self.add_endp(name + side, where, cfg["etype"], rates, self.span(pdu), conns, side_ip_port, tos, flags,
                          **extra)
        self.add_cx(name, name + "-A", name + "-B", timer=False)  # add_endp set both timers
        return name

    def mcast(self, name, port, rate, pdu, ip_port, rcv, tos, cfg):
        """One multicast endpoint: the sender on --upstream (rcv NO) or a receiver on a client (rcv YES)."""
        a = self.args
        # verdict targets (_run.json): the sender sends its rate, every receiver should get the sender's rate
        if rcv == "NO":
            Traffic.CONNS[name] = {"tx": rate[0], "conns": 1, "tos": tos}
        else:
            Traffic.CONNS[name] = {"rx": self.span(a.mcast_rate)[0], "conns": 1, "tos": tos}
        extra = {}
        for key in self.EXTRA:
            if key in cfg:
                extra[key] = cfg[key]
        self.add_endp(name, port, "mc_udp", rate, pdu, 1, ip_port, tos, (), **extra)
        self.lf.json_post("/cli-json/set_mc_endp", {"name": name, "ttl": cfg.get("ttl") or 32,
                                                    "mcast_group": a.mcast_group, "mcast_dest_port": a.mcast_port,
                                                    "rcv_mcast": rcv})
        return name

    def stats(self):
        """{name: row} from /endp with STAT_FIELDS: a CX's two endpoints in one row (a. / b. fields); multicast
        endpoints as they are."""
        reply = self.lf.json_get("/endp/list" + fields_query(("name",) + self.STAT_FIELDS)) or {}
        rows = {}
        for name, row in keyed(reply.get("endpoint")).items():
            m = re.search(r"_l3(-[AB])?$", name)
            if not m:
                continue  # not a toolbox endpoint
            if m.group(1):
                side = m.group(1)[1].lower()  # -A -> a.<field>, -B -> b.<field>: both sides in one row
                cx_name = name[:-2]
                if cx_name not in rows:
                    rows[cx_name] = {}
                for key, value in row.items():
                    rows[cx_name]["%s.%s" % (side, key)] = value
            else:
                rows[name] = dict(row)
        return rows


# ---- Generic (ping, any command) ----

class GenTest(Traffic):
    """Generic tab (add_gen_endp + set_gen_cmd, as gen_cxprofile / lf_interop_ping.py): one generic endpoint + CX per
    client running a command on it. ping = the GUI's ping command per OS (GenCreationGUI): virtual / Linux
    'lfping -I <port> -i <interval> <dest>', macOS 'lfping -b <port> ...', Android 'ping -i <interval> <dest>',
    Windows 'py lfping.py -S <client ip> -n -1 -dest_ip <dest>'; dest = --ping_dest or the --upstream IP.
    generic = --gen_cmd on every client, with {port} {ip} {dest} {interval} filled in per client."""
    kind = "gen"
    # one row per suite: cmd = {OS: command} ("*" = any other OS); none = --gen_cmd. {port} {ip} {dest} {interval}
    # are filled in per client
    TESTS = {"ping": {"cmd": {"Windows": "py lfping.py -S {ip} -n -1 -dest_ip {dest}",
                              "macOS": "lfping -b {port} -i {interval} {dest}",
                              "Android": "ping -i {interval} {dest}",
                              "*": "lfping -I {port} -i {interval} {dest}"}},
             "generic": {}}
    FIELDS = ["status", "tx pkts", "rx pkts", "dropped", "last results"]
    HIDDEN = "requires Generics tab"  # the GUI's Generics tab is hidden: /generic/list refuses (seen on .23)

    def prepare(self, test, ports, per_client, cfg=None):
        """Once per suite: the ping target (--ping_dest or the --upstream IP) and every client's IP in one request."""
        a = self.args
        if self.tab_hidden():
            logger.warning("%s: the Generics tab is hidden in this LANforge's GUI, so its stats cannot be read: "
                           "%s runs but is not measured (show the tab: GUI Control > Show Tabs > Generic)", test, test)
        has_cmd = bool(self.TESTS[test].get("cmd"))
        if not has_cmd and not a.gen_cmd:
            sys.exit("%s needs --gen_cmd, e.g. \"iperf3 -c {dest} -t 0 -B {ip}\"" % test)
        if a.ping_dest:
            self.dest = a.ping_dest
        elif a.upstream:
            self.dest = self.port_ip(a.upstream)
        else:
            self.dest = None
        if not self.dest and (has_cmd or "{dest}" in (a.gen_cmd or "")):
            sys.exit("%s needs --ping_dest or --upstream" % test)
        # every client's IP in one request
        reply = self.lf.json_get("/port/all?fields=port,alias,ip") or {}
        self.ips = {}
        for eid, row in keyed(reply.get("interfaces")).items():
            self.ips[eid] = row.get("ip")
        return []

    def add(self, port, os_of, test, name, tos, cfg=None):
        """One client's generic endpoint running the suite's command for its OS (or --gen_cmd) + CX."""
        a = self.args
        cmds = self.TESTS[test].get("cmd")
        shelf, resource, port_name = LFUtils.name_to_eid(port)[:3]
        if cmds:
            cmd = cmds.get(os_of.get(port), cmds["*"])
        else:
            cmd = a.gen_cmd
        ip = self.ips.get(port) or self.port_ip(port)
        cmd = cmd.format(port=port_name, ip=ip, dest=self.dest, interval=a.ping_interval)
        self.lf.json_post("/cli-json/add_gen_endp", {"alias": name, "shelf": shelf, "resource": resource,
                                                     "port": port_name, "type": "gen_generic"})
        self.lf.json_post("/cli-json/set_endp_flag", {"name": name, "flag": "ClearPortOnStart", "val": 1})
        self.lf.json_post("/cli-json/set_gen_cmd", {"name": name, "command": cmd})
        self.add_cx(name, name)
        logger.debug("%s: %s", name, cmd)
        return name

    def tab_hidden(self):
        """True if LANforge refuses /generic/list because the GUI hides the Generics tab (raw reply: json_get only
        gives None on an error)."""
        base = getattr(self.lf, "lfclient_url", None)
        if not base:
            return False
        req = urllib.request.Request(base + "/generic/list?fields=name", headers={"Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                body = r.read().decode(errors="replace")
        except urllib.error.HTTPError as e:
            body = e.read().decode(errors="replace")
        except OSError:
            return False
        return self.HIDDEN in body

    def stats(self):
        """{name: row} of the toolbox's generic endpoints (others on the Generic tab are left alone); None when
        LANforge refuses (Generics tab hidden in the GUI): the sampler then leaves this layer out."""
        reply = self.lf.json_get("/generic/list?fields=name,status,tx+pkts,rx+pkts,dropped,last+results")
        if reply is None and self.tab_hidden():
            return None
        reply = reply or {}
        rows = {}
        for name, row in keyed(reply.get("endpoints") or reply.get("endpoint")).items():
            if name and name.endswith("_gen"):
                rows[name] = row
        return rows


LAYERS = {"l4": L4Test, "l3": L3Test, "gen": GenTest}  # kind (the end of an endpoint name) -> its layer


# ---- one generic call for every suite of every layer (the same path the toolbox runs use) ----

def _traffic_args(args):
    """Accept a parsed CLI namespace or traffic options over the CLI defaults."""
    if not isinstance(args, argparse.Namespace):  # option values over the CLI defaults (no parsed CLI)
        parser = argparse.ArgumentParser(add_help=False)
        add_traffic_args(parser)
        values = vars(parser.parse_args([]))
        values.update(args or {})
        args = argparse.Namespace(**values)
    return args


def create_station(lf, args):
    """Plan, confirm, and create virtual stations. Return their port names."""
    return lf_create_station.create_from_args(lf, args)


def create_l3(lf, args, suite, clients, os_of=None, **settings):
    """Create TCP/UDP (IPv4 or IPv6), QoS, or multicast on the given client ports.

    Use multiconn for TCP connections per endpoint, multiendp for endpoints per ToS and client, and
    tos for traffic classes. Multicast creates one sender on the upstream and one receiver per client.
    Return the names for start_l3, stop_l3, or delete_traffic.
    """
    return L3Test(lf, _traffic_args(args), **settings).create(clients, os_of, suite)


def create_l4(lf, args, suite, clients, os_of=None, **settings):
    """Create Layer 4 endpoints for HTTP, FTP, browser, video, or a curl protocol."""
    if os_of is None:
        os_of = wifi_port(lf, "os")
    return L4Test(lf, _traffic_args(args), **settings).create(clients, os_of, suite)


def create_generic(lf, args, suite, clients, os_of=None, **settings):
    """Create Generic endpoints for OS-specific ping or a configured generic command."""
    if os_of is None:
        os_of = wifi_port(lf, "os")
    return GenTest(lf, _traffic_args(args), **settings).create(clients, os_of, suite)


def start_l3(lf, names, args=None):
    """Start Layer 3 cross-connects and standalone multicast endpoints."""
    L3Test(lf, args).control(names, "start")


def stop_l3(lf, names, args=None):
    """Stop Layer 3 cross-connects and standalone multicast endpoints."""
    L3Test(lf, args).control(names, "stop")


def start_l4(lf, names, args=None):
    """Start Layer 4 traffic and retry endpoints that fail to leave idle."""
    L4Test(lf, args).control(names, "start")


def stop_l4(lf, names, args=None):
    """Stop Layer 4 traffic."""
    L4Test(lf, args).control(names, "stop")


def start_generic(lf, names, args=None):
    """Start Generic traffic."""
    GenTest(lf, args).control(names, "start")


def stop_generic(lf, names, args=None):
    """Stop Generic traffic."""
    GenTest(lf, args).control(names, "stop")


def create_traffic(lf, args, suite, clients, os_of=None, **settings):
    """Create one suite on the given client ports, using the matching layer's create function."""
    if suite in L3Test.TESTS:
        return create_l3(lf, args, suite, clients, os_of, **settings)
    if suite in GenTest.TESTS:
        return create_generic(lf, args, suite, clients, os_of, **settings)
    return create_l4(lf, args, suite, clients, os_of, **settings)


def each_layer(lf, names, method, args=None):
    """start / stop / delete names of any layers (Traffic.control, each layer its share). L4 goes last: its start
    waits ~10 s for idle endpoints, so L3 / multicast are already running steadily when sampling begins."""
    names_of = {}  # kind -> its names, in the order given
    for name in names:
        kind = kind_of(name)
        if kind not in names_of:
            names_of[kind] = []
        names_of[kind].append(name)
    kinds = sorted(names_of)
    if "l4" in kinds:
        kinds.remove("l4")
        kinds.append("l4")
    if method == "start":
        controls = {"l3": start_l3, "l4": start_l4, "gen": start_generic}
        for kind in kinds:
            controls[kind](lf, names_of[kind], args)
    elif method == "stop":
        controls = {"l3": stop_l3, "l4": stop_l4, "gen": stop_generic}
        for kind in kinds:
            controls[kind](lf, names_of[kind], args)
    else:
        for kind in kinds:
            LAYERS[kind](lf, args).control(names_of[kind], method)


def start_traffic(lf, names):
    """Start a mix of Layer 3, Layer 4 and Generic traffic by name."""
    each_layer(lf, names, "start")


def stop_traffic(lf, names):
    """Stop a mix of Layer 3, Layer 4 and Generic traffic by name."""
    each_layer(lf, names, "stop")


def delete_traffic(lf, names):
    """Delete a mix of stopped cross-connects and endpoints by name."""
    each_layer(lf, names, "delete")


# ---- port reset (no endpoints: resets the clients' WiFi while the other tests run, or on its own) ----

class PortReset:
    """Port reset test for real and virtual clients, as LANforge's Port Reset test (virtual stations) and
    lf_interop_port_reset_test.py (real clients, the webGUI's port_reset): --reset_count times, every
    --reset_interval s, all its clients are reset at the same time:
      virtual station           reset_port (LANforge)
      Linux / Windows / macOS   admin down -> admin up
      Android                   WE-CAN stop -> WiFi off -> WiFi on -> WE-CAN start
    then each client is polled every 0.5 s until it is back up with an IP: reconnect time, SSID, BSSID. A reset
    counts as reconnected within --reset_timeout s; PASS per client if >= --pass_pct % of its resets reconnected.
    One thread: its own next to the round's traffic sampling (parallel), or the main thread (series / alone)."""
    NAME = rp.PORT_RESET
    WECAN = lf_create_station.WECAN
    DROP_WAIT = 20  # s to see the client drop after a reset (macOS drops 13-17 s after admin down); not seen =
    # it stayed up (or came back within one read); a drop after that still counts (the assumed 'back' is undone)

    def __init__(self, lf, args, ports, csv_file):
        known = wifi_port(lf)  # {port: client}
        if args.reset_clients:
            picked = set()
            for client in select_clients(list(known.values()), args.reset_clients):
                picked.add(client["port"])
        else:
            picked = set(ports)
        self.clients = []
        no_adb = []
        for port in ports:
            if port not in known or port not in picked:
                continue
            client = known[port]
            if client["os"] == "iOS":
                continue  # no way to reset an iPhone
            if client["os"] == "Android" and not client.get("serial"):
                no_adb.append(port)  # an Android is reset over ADB (WE-CAN app + WiFi off / on)
                continue
            self.clients.append(client)
        if no_adb:
            logger.warning("port reset needs ADB on Android: %s left out (no ADB device on this LANforge)", no_adb)
        self.client_names = lf_create_station.client_display_names(lf, [client["port"] for client in self.clients])
        self.lf = lf
        self.args = args
        self.csv = csv_file
        self.rows = []
        self.groups = getattr(args, "group_of", None) or {}
        self.stop = threading.Event()

    def do(self, action, client):
        """One step of a reset on one client."""
        port = client["port"]
        if action == "reset_port":
            self.lf.reset_port(port)
        elif action == "admin_down":
            self.lf.admin_down(port)
        elif action == "admin_up":
            self.lf.admin_up(port)
        elif action == "wecan_stop":
            lf_create_station._adb(self.lf, client, "shell am force-stop " + self.WECAN)
        elif action == "wifi_off":
            lf_create_station._adb(self.lf, client, "shell svc wifi disable")
        elif action == "wifi_on":
            lf_create_station._adb(self.lf, client, "shell svc wifi enable")
        elif action == "wecan_start":
            lf_create_station._adb(self.lf, client, "shell am start --es auto_start 1 -n %s/%s.StartupActivity"
                                   % (self.WECAN, self.WECAN))

    def reset_all(self, n):
        """Run the steps and watch every client (every 0.5 s, from the first step) until each is back up with an IP
        or --reset_timeout. Rows for reset n."""
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
        t0 = time.time()
        virtual = []
        phones = []
        laptops = []
        ports = []
        # Keep the first time each client drops and the port row when it comes back.
        state = {}
        for client in self.clients:
            port = client["port"]
            ports.append(port)
            state[port] = {"dropped": False, "down_at": None, "back": None, "p": {}, "last": None}
            if client["kind"] == "virtual":
                virtual.append(client)
            elif client["kind"] == "real" and client["os"] == "Android":
                phones.append(client)
            else:
                laptops.append(client)
        logger.info("Port reset %d/%d on %d client(s)", n, self.args.reset_count, len(ports))
        logger.debug("Port reset %d/%d clients: %s", n, self.args.reset_count, ports)

        # Steps are listed in the order they become due, in seconds after t0.
        steps = [
            (0, "reset_port", virtual),
            (0, "admin_down", laptops),
            (0, "wecan_stop", phones),
            (1, "wifi_off", phones),
            (2, "admin_up", laptops),
            (2, "wifi_on", phones),
            (3, "wecan_start", phones),
        ]
        pending = []
        for step in steps:
            if step[2]:
                pending.append(step)

        while True:
            waiting = False
            for s in state.values():
                if s["back"] is None:
                    waiting = True
                    break
            if not pending and not (waiting and time.time() - t0 < self.args.reset_timeout):
                break

            # the steps that are due
            while pending and time.time() - t0 >= pending[0][0]:
                _, action, clients = pending.pop(0)
                logger.debug("Port reset step %s for %d client(s)", action, len(clients))

                def do_step(client, action=action):
                    self.do(action, client)
                each(do_step, clients)

            reply = self.lf.json_get("/port/all?fields=alias,ip,ssid,ap,down,phantom") or {}
            port_rows = keyed(reply.get("interfaces"), key="alias")
            now = time.time() - t0
            for port, s in state.items():
                p = port_rows.get(port, {})
                # phantom = LANforge lost the client (Android: WE-CAN stopped, WiFi off) while it shows its old IP
                up = lf_create_station._has_ip(p) and not p.get("down") and not p.get("phantom")
                if not up and s["down_at"] is None:
                    s["down_at"] = now  # first read that shows it down / without an IP
                    if s["back"] is not None:  # assumed it stayed up, but it dropped late: wait for it to return
                        s["back"] = None
                if not up:
                    s["dropped"] = True
                if up:
                    s["last"] = p
                else:
                    s["last"] = None
                if s["back"] is None and up and (s["dropped"] or now >= self.DROP_WAIT):
                    s["back"] = now
                    s["p"] = p
            time.sleep(0.5)

        for s in state.values():  # never seen down and up at the end: it stayed connected
            if s["back"] is None and not s["dropped"] and s["last"]:
                s["back"] = time.time() - t0
                s["p"] = s["last"]

        rows = []
        timeout = self.args.reset_timeout
        for c in self.clients:
            s = state[c["port"]]
            back = s["back"] is not None
            row = {"reset": n, "timestamp": timestamp, "group": self.groups.get(c["port"], ""), "client": c["port"],
                   "kind": c["kind"], "os": c["os"], "name": self.client_names.get(c["port"], c["name"]),
                   "drop seen": int(s["dropped"]),
                   "drop s": "", "down to back s": "", "reconnect s": "",
                   "result": "PASS" if back else "FAIL", "ssid": s["p"].get("ssid", ""),
                   "bssid": s["p"].get("ap", ""), "ip": s["p"].get("ip", "")}
            if s["down_at"] is not None:
                row["drop s"] = round(s["down_at"], 1)
            if back and s["dropped"]:
                row["reconnect s"] = round(s["back"], 1)
                if s["down_at"] is not None:
                    row["down to back s"] = round(s["back"] - s["down_at"], 1)
            rows.append(row)

            if back and s["dropped"]:
                what = "down at %.1f s, back at %.1f s (down %.1f s)" % (s["down_at"], s["back"],
                                                                         s["back"] - s["down_at"])
            elif back:
                what = "no drop seen"
            else:
                what = "NOT BACK in %d s" % timeout
            logger.debug("  %-14s %-8s %-8s %s %s %s",
                         self.client_names.get(c["port"], c["port"]), c["kind"], c["os"], what, row["ssid"],
                         row["bssid"])
        return rows

    def run(self, deadline=None):
        """--reset_count resets, --reset_interval s before each; ends early at `deadline` (the round's end) or
        stop(). Rows go to <csv stem>_port_reset.csv."""
        if not self.clients:
            logger.warning("port_reset: no client to reset")
            return self.rows
        logger.info("Port reset is scheduled %d time(s), %g s apart, on %d client(s)",
                    self.args.reset_count, self.args.reset_interval, len(self.clients))
        try:
            for n in range(1, self.args.reset_count + 1):
                wait = self.args.reset_interval
                if deadline and time.time() + wait > deadline:
                    logger.warning("port_reset: round ends, %d of %d resets done", n - 1, self.args.reset_count)
                    break
                if self.stop.wait(wait):
                    break
                self.rows.extend(self.reset_all(n))
        finally:
            if self.rows:
                write_csv(self.csv, self.rows)
        return self.rows


def port_reset(lf, args, ports, csv_file, deadline=None):
    """Reset eligible client ports and write their reconnect results to csv_file."""
    return PortReset(lf, args, ports, csv_file).run(deadline)


# ---- common traffic and Port Manager sampler ----

def monitor(lf, args, names, csv_file=None, *, duration=None, stop=None, watch=None,
            on_ready=None, on_sample=None):
    """Collect Layer 3, Layer 4, Generic and Port Manager stats into one CSV.

    watch adds clients with no endpoints, such as port-reset clients. A background action can
    start in on_ready after the initial stats and WiFi baseline are read. on_sample can use
    each set of rows to record extra data, such as robot position. Return the saved Monitor.
    """
    sampler = Monitor(lf, list(names), csv_file or args.csv, args.interval, not args.no_probe, args.flush,
                      getattr(args, "group_of", None), dut_bssids(args), watch=watch,
                      detailed=args.detailed_csv, wifi_msgs=not args.no_wifi_msgs, layers=LAYERS,
                      multithread=getattr(args, "multithread", False))
    if on_ready is not None:
        on_ready()
    sampler.run(duration, stop=stop, on_sample=on_sample)
    return sampler


# ---- runs ----

def dut_bssids(args):
    """{BSSID: DUT} of the DUT profiles (`dut` command / --profile_file rows with dut + bssid); {} if none."""
    profiles = lf_create_station.read_profiles(getattr(args, "profile_file", None), getattr(args, "mgr", None))
    duts = {}
    for profile in profiles.values():
        if profile.get("dut") and profile.get("bssid"):
            duts[profile["bssid"]] = profile["dut"]
    return duts


def target_ports(clients, device_list):
    """WiFi ports of clients (virtual or real) picked by --device_list; unmatched 'x.y.port' items used as-is
    (e.g. eth ports). Returns ([port], {port: os})."""
    os_of = wifi_port(clients, "os")

    # the clients --device_list picks: with a WiFi port (or a phone whose app is offline: logged), not iPhones
    candidates = []
    for c in select_clients(clients, device_list):
        if (c.get("port") or c.get("app_offline")) and c["os"] != "iOS":
            candidates.append(c)
    picked = lf_create_station.connected(candidates)

    # 'x.y.port' items that name no client (e.g. 1.1.eth2) are used as they are
    known = set()
    for c in clients:
        for field in lf_create_station.SELECT_FIELDS:
            known.add(str(c.get(field) or "").lower())
    gone = set()  # resources of phones whose app is offline: no live port, not even a raw one
    for c in clients:
        if c.get("app_offline") and c.get("eid"):
            gone.add(c["eid"])
    raw = []
    for item in device_list.split(","):
        item = item.strip()
        if item.count(".") == 2 and item.lower() not in known and item.rsplit(".", 1)[0] not in gone:
            raw.append(item)

    ports = []
    described = []
    for c in picked:
        if c["port"] not in ports:
            ports.append(c["port"])
        described.append("%s %s %s @%s" % (c["kind"], c["os"], c["port"], c["ssid"]))
    for port in raw:
        if port not in ports:
            ports.append(port)
    if not ports:
        raise SystemExit("Nothing with a WiFi port matches --device_list '%s'" % device_list)
    logger.info("Selected %d target client(s)", len(ports))
    logger.debug("Target clients: %s", described + raw)
    return ports, os_of


def plan_tests(args):
    """Which tests run where. args.tests (suite list / --proto / roam --tests) run on every client, or with
    --group_name on every group that has no --group_tests GROUP=t1,t2 of its own. Sets args.tests_of {group: tests}
    and args.tests = every test once, in the order given (each runs on the clients of the groups that have it)."""
    groups = split_commas(getattr(args, "group_name", None))
    own = {}  # group -> its --group_tests
    for text in getattr(args, "group_tests", None) or []:
        group, _, tests = text.partition("=")
        own[group.strip()] = split_commas(tests)
    not_groups = []
    for group in own:
        if group not in groups:
            not_groups.append(group)
    if not_groups:
        raise SystemExit("--group_tests for %s: not in --group_name %s" % (", ".join(not_groups),
                                                                        ",".join(groups) or "-"))

    args.tests_of = {}
    for group in groups:
        args.tests_of[group] = own.get(group) or args.tests
    every_test = []
    for test in args.tests:
        if test not in every_test:
            every_test.append(test)
    for tests in args.tests_of.values():
        for test in tests:
            if test not in every_test:
                every_test.append(test)
    args.tests = every_test

    known = []
    for layer in LAYERS.values():
        for test in layer.TESTS:
            known.append(test)
    known.append(PortReset.NAME)
    empty = []
    for group, tests in args.tests_of.items():
        if not tests:
            empty.append(group)
    unknown = sorted(set(args.tests) - set(known))
    if empty:
        problem = "no tests for group " + ", ".join(empty)
    elif unknown:
        problem = "unknown test " + ", ".join(unknown)
    elif not args.tests:
        problem = "no tests given"
    else:
        return
    raise SystemExit("%s (tests: %s; a group without --group_tests runs the common tests)"
                     % (problem, ", ".join(known)))


def test_targets(args, tests, ports, os_of):
    """[(test, clients)] for one round: each test on every client, or on its groups' clients (--group_tests).
    The app tests browser / video run only on Android phones (elsewhere they would only fetch the URL), shared out
    between them (the app plays one at a time); an app test without a phone is left out."""
    group_ports = getattr(args, "group_ports", None)
    clients_of = {}  # test -> its clients
    app_tests = set()
    choices = {}  # phone -> eligible app tests in test order
    for test in tests:
        if group_ports:
            on = []
            for group, members in group_ports.items():
                if test not in args.tests_of[group]:
                    continue
                for port in members:
                    if port not in on:
                        on.append(port)
        else:
            on = list(ports)
        clients_of[test] = on
        if not L4Test.TESTS.get(test, {}).get("app"):
            continue
        app_tests.add(test)
        seen = set()
        for port in on:
            if os_of.get(port) == "Android" and port not in seen:
                seen.add(port)
                if port not in choices:
                    choices[port] = []
                choices[port].append(test)
    owner = {}  # phone -> the one app test it runs (the app plays one at a time)
    for i, (phone, eligible) in enumerate(choices.items()):
        owner[phone] = eligible[i % len(eligible)]

    out = []
    for test in tests:
        if test not in app_tests:
            out.append((test, clients_of[test]))
            continue
        mine = []
        skipped = []
        for port in clients_of[test]:
            if owner.get(port) == test:
                mine.append(port)
            if os_of.get(port) != "Android":
                skipped.append(port)
        if skipped:
            logger.info("%s runs in the Android app on %d phone(s); %d other client(s) left out", test, len(mine),
                        len(skipped))
            logger.debug("%s Android clients: %s", test, mine)
        if not mine:
            logger.warning("%s: no Android phone for it, left out", test)
            continue
        out.append((test, mine))
    return out


def setup_clients(lf, args):
    """New --num stations (+ --connect of --device_list clients onto --ssid), or each --group_name group on its
    --profile_name (lf_create_station.apply_groups: args.group_ports {group: ports}, args.group_of {port: group})
    -> (ports, {port: os}, new stations)."""
    if args.group_name:
        if args.num or args.device_list:
            raise SystemExit("--group_name replaces --num / --device_list: put those clients in a group "
                             "(members, +N for new stations)")
        plan = lf_create_station.group_plan(args)
        stations = lf_create_station.apply_groups(lf, args, plan)
        args.group_ports = {}
        args.group_of = {}
        for entry in plan:
            args.group_ports[entry["group"]] = entry["ports"]
            for port in entry["ports"]:
                if port not in args.group_of:
                    args.group_of[port] = entry["group"]
        ports = list(args.group_of)
        if not ports:
            raise SystemExit("no group has a connected client")
        for group, tests in args.tests_of.items():
            logger.info("Group %-10s runs %-24s on %d client(s)", group, ",".join(tests),
                        len(args.group_ports[group]))
            logger.debug("Group %s clients: %s", group, args.group_ports[group])
        return ports, wifi_port(lf, "os"), stations

    if not (args.num or args.device_list):
        raise SystemExit("needs --num (new virtual stations), --device_list (existing clients) or --group_name")
    if (args.num or args.connect) and not args.ssid:
        raise SystemExit("--num / --connect need --ssid")
    # step 1: every client is created / configured and waited for before step 2 (any traffic CX) begins
    if args.num:
        stations = create_station(lf, args)
    else:
        stations = []
    if args.device_list and args.connect:  # same WiFi inputs: put the selected clients on --ssid first
        selected = select_clients(list_clients(lf), args.device_list)
        lf_create_station.connect(lf, selected, vars(args), lf_create_station.app_server(lf, args))
    clients = list_clients(lf)
    if args.device_list:
        ports, os_of = target_ports(clients, args.device_list)
    else:
        ports, os_of = [], {}

    new = []
    for c in clients:
        if c.get("port") in stations:
            new.append(c)
    ready = set()  # a new station without an IP gets no traffic
    for c in lf_create_station.connected(new):
        ready.add(c["port"])
    os_of.update(wifi_port(new, "os"))

    all_ports = []
    for port in stations:
        if port in ready and port not in all_ports:
            all_ports.append(port)
    for port in ports:
        if port not in all_ports:
            all_ports.append(port)
    logger.info("Clients ready: %d (%d new stations, %d existing); traffic CXs next", len(all_ports), len(ready),
                len(all_ports) - len(ready))
    return all_ports, os_of, stations


def run_round(lf, args, tests, ports, os_of, csv_file, attenuation_steps=None):
    """Create traffic, sample one round, and report its verdicts."""
    names = []
    try:
        return _run_round(lf, args, tests, ports, os_of, csv_file, names, attenuation_steps)
    except BaseException:
        # Includes cancellation and errors while creating a later suite.
        if names:
            try:
                stop_traffic(lf, names)
            except Exception:
                logger.exception("Could not stop the round's traffic after an error")
        raise
    finally:
        if names and (args.post_cleanup_cx or args.post_cleanup_all):
            try:
                delete_traffic(lf, names)
            except Exception:
                logger.exception("Could not delete the round's traffic")


def _run_round(lf, args, tests, ports, os_of, csv_file, names, attenuation_steps=None):
    """Run a round while its caller retains the traffic names for cleanup."""
    resetter = None
    for test, clients in test_targets(args, tests, ports, os_of):
        if not clients:
            logger.warning("%s skipped because it has no eligible clients", test)
            continue
        logger.info("%s will run on %d client(s)", test, len(clients))
        logger.debug("%s clients: %s", test, clients)
        if test == PortReset.NAME:
            reset_csv = os.path.splitext(csv_file)[0] + "_port_reset.csv"
            resetter = PortReset(lf, args, clients, reset_csv)
            logger.info("Port reset selected %d eligible client(s). Results go to %s",
                        len(resetter.clients), reset_csv)
        else:
            names.extend(create_traffic(lf, args, test, clients, os_of))
    if not names and resetter is None:
        logger.warning("No traffic or port resets to run for %s", ", ".join(tests))
        return {}, []

    samples = sample_round(lf, args, names, csv_file, resetter, attenuation_steps=attenuation_steps)
    if names and attenuation_steps:
        return samples  # sample_attenuation already evaluated every level
    logger.info("Evaluating %s with a %g%% pass threshold", ", ".join(tests), args.pass_pct)
    results = samples.evaluate(args.pass_pct)
    return results, samples.summary


def sample_round(lf, args, names, csv_file, resetter=None, *, strict_reset=False, attenuation_steps=None):
    """Start, sample and stop traffic, with optional concurrent port resets. Returns the Monitor, or with
    attenuation_steps sample_attenuation's (results, summary)."""
    duration = args.duration if names else None
    watch = []
    reset_done = None
    reset_thread = None
    start_resets = None
    reset_errors = []
    if resetter is not None:
        for client in resetter.clients:
            watch.append(client["port"])
        reset_done = threading.Event()

        def run_resets():
            try:
                deadline = None
                if duration:
                    deadline = time.time() + Realm.duration_time_to_seconds(duration)
                resetter.run(deadline)
            except Exception as error:
                reset_errors.append(error)
                logger.exception("Port reset ended before all resets completed")
            finally:
                reset_done.set()

        reset_thread = threading.Thread(target=run_resets, daemon=True)
        start_resets = reset_thread.start

    try:
        if names:
            logger.info("Starting %d traffic name(s)", len(names))
            start_traffic(lf, names)
            if attenuation_steps:
                return sample_attenuation(lf, args, names, csv_file, attenuation_steps)
            logger.info("Sampling every %g s for %s into %s", args.interval, duration, csv_file)
            stop_sampling = None
        else:
            logger.info("Sampling into %s every %g s until port resets finish", csv_file, args.interval)
            stop_sampling = reset_done
        samples = monitor(lf, args, names, csv_file, duration=duration, stop=stop_sampling,
                          watch=watch, on_ready=start_resets)
    finally:
        if reset_thread is not None and reset_thread.ident is not None:
            resetter.stop.set()
            reset_thread.join()  # let an in-progress reset finish before stopping traffic
        if names:
            logger.info("Stopping %d traffic name(s)", len(names))
            stop_traffic(lf, names)

    if strict_reset and reset_errors:
        raise RuntimeError("Port reset could not complete") from reset_errors[0]
    return samples


def run_rounds(lf, args, ports, os_of, csv_file):
    """Run one round for parallel execution or a separate round and CSV per suite in series."""
    if args.execution == "parallel":
        rounds = [args.tests]
    else:
        rounds = []
        for test in args.tests:
            rounds.append([test])
    stem, ext = os.path.splitext(csv_file)
    results = {}
    summary = []

    for number, tests in enumerate(rounds, 1):
        if len(rounds) > 1:
            round_csv = "%s_%s%s" % (stem, tests[0], ext)
        else:
            round_csv = csv_file
        logger.info("Round %d of %d (%s) runs %s", number, len(rounds), args.execution, ", ".join(tests))
        round_results, round_summary = run_round(lf, args, tests, ports, os_of, round_csv)
        results.update(round_results)
        summary.extend(round_summary)

    if len(rounds) > 1 and summary:
        summary_file = stem + "_summary.csv"
        write_csv(summary_file, summary)
        logger.info("Wrote the combined summary for %d round(s) to %s", len(rounds), summary_file)
    return results, summary


def listed_names(lf, url, key):
    """The names in a LANforge list reply (the Generic tab lists unnamed entries by id: those are skipped)."""
    names = []
    for item_key, row in keyed((lf.json_get(url) or {}).get(key)).items():
        if isinstance(row, dict):
            name = row.get("name", item_key)
        else:
            name = item_key
        if name:
            names.append(name)
    return names


def pre_cleanup(lf, args):
    """--pre_cleanup before a run: every CX and endpoint on the LANforge (L3 / multicast,
    L4, Generic tab) and every virtual station, except the --device_list clients this run uses; then waits until
    they are gone (new endpoints reuse the same names)."""
    if not args.pre_cleanup:
        return
    cxs = []
    for key in lf.json_get("/cx/all") or {}:
        if key not in ("handler", "uri", "warnings", "", "empty"):
            cxs.append(key)
    l3 = listed_names(lf, "/endp/all?fields=name", "endpoint")
    l4 = listed_names(lf, "/layer4/all?fields=name", "endpoint")
    gen = listed_names(lf, "/generic/list?fields=name", "endpoints")
    if not gen:
        gen = listed_names(lf, "/generic/list?fields=name", "endpoint")

    clients = list_clients(lf)
    keep = set()
    if getattr(args, "device_list", None):
        for c in select_clients(clients, args.device_list):
            keep.add(c["port"])
    virtual = []
    for c in clients:
        if c["kind"] == "virtual" and c.get("port") and c["port"] not in keep:
            virtual.append(c["port"])
    logger.info("Pre-cleanup: %d CXs, %d L3 / %d L4 / %d Generic endpoints, %d virtual stations (keeping %s)",
                len(cxs), len(l3), len(l4), len(gen), len(virtual), sorted(keep) or "none")

    cx_names = list(cxs)
    for name in l4 + gen:  # L4 / Generic CXs are CX_<endpoint> (they are not in /cx)
        cx_names.append("CX_" + name)
    each(lf.rm_cx, cx_names)
    each(lf.rm_endp, l3 + l4 + gen)
    lf_create_station.delete_stations(lf, virtual)

    deleted = set(l3 + l4)
    end = time.time() + 60
    left = set()
    while time.time() < end:
        still = listed_names(lf, "/endp/all?fields=name", "endpoint") + \
            listed_names(lf, "/layer4/all?fields=name", "endpoint")
        left = set(still) & deleted
        if not left:
            break
        time.sleep(1)
    if left:
        logger.warning("Pre-cleanup: %d endpoints still listed after 60 s: %s", len(left), sorted(left)[:10])


def post_cleanup(lf, args, ports, stations):
    """--post_cleanup_all after a run: every virtual client it used (new + --device_list) deleted, the real
    clients' WiFi profiles removed (Android: forget networks + WiFi off; laptops: WiFi port down; LANforge has no
    profile delete for laptops). The run's CXs were deleted at the end of each round."""
    if not args.post_cleanup_all:
        return
    clients = wifi_port(lf)
    virtual = []
    for port in stations + ports:
        if port in virtual:
            continue
        if port in stations or clients.get(port, {}).get("kind") == "virtual":
            virtual.append(port)
    real = []
    for port in ports:
        if port in clients and clients[port]["kind"] == "real":
            real.append(clients[port])
    logger.info("Post-cleanup: deleting %d virtual clients, removing WiFi profiles of %d real clients", len(virtual),
                len(real))
    lf_create_station.delete_stations(lf, virtual)
    lf_create_station.disconnect(lf, real)


def attenuators(lf):
    """{attenuator eid: [module dB, ...]} from the Attenuators tab (modules the attenuator has)."""
    reply = lf.json_get("/atten/list") or {}
    items = reply.get("attenuators") or reply.get("attenuator") or []
    if not isinstance(items, list):
        items = [items]
    out = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        # A unit with ONE attenuator answers {"attenuator": {"entity id": ..., "module 1": ...}}: the fields
        # themselves, not {eid: fields} as in the list of several. Read field by field it raised
        # "'str' object has no attribute 'get'" and every attenuation run on such a unit stopped at once.
        if "entity id" in item or "module 1" in item:
            item = {item.get("entity id") or item.get("name"): item}
        for eid, row in item.items():
            if not eid or not isinstance(row, dict):
                continue
            if str(row.get("state", "")).strip().lower() == "phantom":
                continue
            modules = []
            for i in range(1, 9):
                value = row.get("module %d" % i)
                modules.append(None if value in (None, "") else float(value))
            while modules and modules[-1] is None:
                modules.pop()
            if modules:
                out[eid] = modules
    return out


def attenuation_snapshot(lf, spec):
    """Read the selected attenuators and preserve the real module indices."""
    now = attenuators(lf)
    eids = list(now) if not spec or spec == "all" else split_commas(spec)
    unknown = sorted(set(eids) - set(now))
    if not eids or unknown:
        raise SystemExit("No connected attenuator for %s (available: %s)"
                         % (", ".join(unknown) or spec or "all", ", ".join(now) or "none"))
    return {eid: now[eid] for eid in eids}


def sample_attenuation(lf, args, names, csv_file, steps):
    """Measure each dB level while the same traffic endpoints keep running."""
    before = attenuation_snapshot(lf, args.atten)
    target = ",".join(before)
    results = {}
    summary = []
    try:
        for index, db in enumerate(steps, 1):
            set_attenuation(lf, target, db, args.atten_settle)
            step_csv = "%s_atten%gdB_%d.csv" % (os.path.splitext(csv_file)[0], db, index)
            logger.info("Attenuation %g dB (%d of %d) with traffic active", db, index, len(steps))
            samples = monitor(lf, args, names, step_csv, duration=args.duration)
            for name, passed in samples.evaluate(args.pass_pct).items():
                results[(index, name)] = passed
            summary.extend(dict(row, atten_db=db) for row in samples.summary)
    finally:
        restore_attenuation(lf, target, before)
    return results, summary


def restore_attenuation(lf, spec, before):
    already_failed = sys.exc_info()[0] is not None
    try:
        set_attenuation(lf, spec, before)
    except (Exception, SystemExit):
        if not already_failed:
            raise
        logger.exception("Could not restore the attenuators after the run failed")


def set_attenuation(lf, spec, levels, settle=0):
    """--atten: every module of the listed attenuators ('all' = every one) to `levels` (one dB value for all, or
    {eid: [dB per module]} to restore), then wait for the read-back (it lags a few s) and `settle` s for the clients.
    Returns the levels they had before."""
    now = attenuation_snapshot(lf, spec)
    eids = list(now)

    want = {}  # eid -> dB per module
    for eid in eids:
        if isinstance(levels, dict):
            want[eid] = levels[eid]
        else:
            want[eid] = [levels if current is not None else None for current in now[eid]]
    for eid, dbs in want.items():
        shelf, resource, serno = LFUtils.name_to_eid(eid)[:3]
        for idx, db in enumerate(dbs):
            if db is None:
                continue
            lf.json_post("/cli-json/set_attenuator", {"shelf": shelf, "resource": resource, "serno": serno,
                                                       "atten_idx": idx, "val": int(round(db * 10))})  # ddB

    deadline = time.time() + 20  # the read-back lags a few seconds
    while time.time() < deadline:
        read = attenuators(lf)
        settled = True
        for eid, dbs in want.items():
            actual = read.get(eid, [])
            for idx, wanted in enumerate(dbs):
                if wanted is None:
                    continue
                if idx >= len(actual) or actual[idx] is None or abs(actual[idx] - wanted) > 0.6:
                    settled = False
        if settled:
            break
        time.sleep(1)
    else:
        raise SystemExit("Attenuators did not reach the requested levels: " + ", ".join(eids))

    if isinstance(levels, dict):
        to = "restored"
    else:
        to = levels
    if settle:
        wait = ", clients settle %g s" % settle
    else:
        wait = ""
    logger.info("attenuators %s -> %s dB%s", ", ".join(eids), to, wait)
    time.sleep(settle)
    before = {}
    for eid in eids:
        before[eid] = now[eid]
    return before


def run_tests(lf, args):
    """pre_cleanup -> plan_tests -> setup_clients -> run_rounds -> post_cleanup. 0 if every endpoint passed.
    --atten_steps: the rounds once per attenuation level on the same clients (<csv>_atten<dB>dB.csv each), the
    attenuators back to their starting levels afterwards."""
    pre_cleanup(lf, args)
    plan_tests(args)
    logger.info("Setting up clients for %s", ", ".join(args.tests))
    ports, os_of, stations = setup_clients(lf, args)

    steps = []
    for value in str(getattr(args, "atten_steps", None) or "").split(","):
        if value.strip():
            steps.append(float(value))
    if not steps:
        steps = [None]  # no attenuation steps: one pass

    results = {}
    before = None  # the attenuators' starting levels, once they were changed
    try:
        for number, db in enumerate(steps, 1):
            csv_file = args.csv
            if db is not None:
                if before is None:
                    before = set_attenuation(lf, args.atten, db, args.atten_settle)
                else:
                    set_attenuation(lf, args.atten, db, args.atten_settle)
                csv_file = "%s_atten%gdB.csv" % (os.path.splitext(args.csv)[0], db)
                logger.info("attenuation step %g dB (%d of %d) -> %s", db, number, len(steps), csv_file)
            round_results, _ = run_rounds(lf, args, ports, os_of, csv_file)
            for name, passed in round_results.items():
                results[(db, name)] = passed
    finally:
        if before:
            set_attenuation(lf, args.atten, before)
    post_cleanup(lf, args, ports, stations)
    if not results:
        raise SystemExit("no endpoints created")
    passed_count = 0
    for passed in results.values():
        if passed:
            passed_count += 1
    failed_count = len(results) - passed_count
    logger.info("Run complete with %d passed and %d failed", passed_count, failed_count)
    if failed_count:
        return 1
    return 0


# ---- CLI ----

def add_traffic_args(p, *, include_proto=True):
    g = p.add_argument_group("layer 4 (http, ftp, browser, video, any curl proto)")
    g.add_argument("--url", help="raw L4 url, e.g. 'dl http://host/ /dev/null'")
    g.add_argument("--upstream", help="server port: L4 URL host, L3 side B, multicast sender, e.g. 1.1.eth1")
    if include_proto:
        g.add_argument("--proto", default="http", help="create/run: http|https|ftp|sftp|scp|tftp|smtp ... or an L3 / "
                                                       "multicast test: tcp|udp|tcp6|udp6|qos|mcast")
    g.add_argument("--dir", default="dl", choices=["dl", "ul"], help="dl = download to client, ul = upload")
    g.add_argument("--path", help="every L4 suite: path on the server (suite default: / , ftp /ftp_test.txt)")
    g.add_argument("--dest", help="local file (default /dev/null)")
    g.add_argument("--ftp_user", default="lanforge", help="FTP/SSH user on the LANforge serving the file")
    g.add_argument("--ftp_passwd", default="lanforge", help="FTP/SSH password")
    g.add_argument("--file_size", help="ftp: recreate the download file at this size, e.g. 10MB (default: keep it, "
                                       "or create a %s one if it is missing)" % L4Test.FTP_FILE_SIZE)
    g.add_argument("--url_rate", type=int, default=600, help="URLs per 10 minutes")
    g.add_argument("--max_speed", type=int, default=0, help="bps, 0 = unlimited")
    g.add_argument("--browser_url", default="www.google.com", help="browser: site the app opens")
    g.add_argument("--video_url", default="https://test-streams.mux.dev/x36xhzz/x36xhzz.m3u8",
                   help="video: stream the app plays")
    g.add_argument("--media_source", default="hls", type=str.lower, choices=list(L4Test.MEDIA_SOURCE), help="video")
    g.add_argument("--media_quality", default="1080p", type=str.lower, choices=list(L4Test.MEDIA_QUALITY), help="video")
    g.add_argument("--l4", action="append", metavar='"SUITE key=value ..."',
                   help="settings of one L4 suite only (repeat per suite; wins over the common options): keys %s, "
                        "e.g. --l4 \"ftp path=/big.bin url_rate=60\" --l4 \"http dir=ul\" "
                        "--l4 \"http proxy_server=10.0.0.1 proxy_port=3128 timeout=5000\" "
                        "--l4 \"https url='dl https://example.com/ /dev/null'\". Suites: %s or any curl proto"
                        % (", ".join(L4Test.KEYS), ", ".join(L4Test.TESTS)))

    g = p.add_argument_group("layer 3 (tcp, udp, tcp6, udp6, qos) and multicast (mcast); side A = client, "
                             "side B = --upstream; rates in bps with K/M/G")
    g.add_argument("--upload", default="1M", help="side A rate, e.g. 2M; MIN-MAX = bursty, 0 = none")
    g.add_argument("--download", default="1M", help="side B rate, e.g. 10M; MIN-MAX = bursty, 0 = none")
    g.add_argument("--load_mode", default="per_client", choices=["per_client", "intended", "per_cx"],
                   help="per_client = --upload/--download are each client's total per test, split over its CXs "
                        "(ToS x --cx_cnt) and TCP connections (as WiFi Capacity); intended = totals for all "
                        "clients; per_cx = every CX connection runs at the full rate")
    g.add_argument("--upload_pdu", default="-1", help="side A payload bytes, -1 = MTU; MIN-MAX = random size")
    g.add_argument("--download_pdu", default="-1", help="side B payload bytes (multicast sender too)")
    g.add_argument("--multicon", "--multiconn", type=int,
                   help="every L3 suite: TCP connections per endpoint (suite default: 10 for tcp / tcp6, as WiFi "
                        "Capacity; UDP runs 1)")
    g.add_argument("--cx_cnt", "--multiendp", type=int,
                   help="every L3 suite: CXs per client per ToS value, multi-endpoint (suite default 1)")
    g.add_argument("--tos", help="CX suites (tcp, udp, tcp6, udp6, qos): BE | BK | VI | VO | Voice | Video | number; "
                                 "comma list = one CX per value, e.g. --tos VO,VI,BE,BK. Suite default: none, "
                                 "qos = VO,VI,BE,BK")
    g.add_argument("--multicast_tos", help="mcast: ToS of the multicast sender and receivers, e.g. VI (first value "
                                           "of a list; default VO)")
    g.add_argument("--l3", action="append", metavar='"SUITE key=value ..."',
                   help="settings of one L3 suite only (repeat per suite; wins over the common options above): "
                        "keys %s, e.g. --l3 \"tcp tos=VO multiconn=4 multiendp=10\" --l3 \"qos tos=VO,VI,BE,BK\" "
                        "--l3 \"mcast tos=VO ttl=8\" --l3 \"qos proto=tcp\" --l3 \"tcp payload_pattern=increasing\". "
                        "Suites: %s" % (", ".join(L3Test.KEYS),
                                                                                     ", ".join(L3Test.TESTS)))
    g.add_argument("--ip_port", type=int, help="side A port, -1 = any (default; 0 for tcp with --multicon > 1)")
    g.add_argument("--mcast_group", default="224.9.9.9", help="multicast group")
    g.add_argument("--mcast_port", type=int, default=9999, help="multicast destination port")
    g.add_argument("--mcast_rate", default="1M", help="multicast sender rate")

    g = p.add_argument_group("generic tab (ping, generic): one generic endpoint per client running a command")
    g.add_argument("--ping_dest", help="ping target (default: the --upstream port's IP)")
    g.add_argument("--ping_interval", type=float, default=1, help="seconds between pings (Windows: fixed by lfping.py)")
    g.add_argument("--gen_cmd", help="generic: command on every client, {port} {ip} {dest} {interval} filled in, e.g. "
                                     "\"iperf3 -c {dest} -t 0 -B {ip}\"")


def add_monitor_args(p, test=False, *, include_csv=True):
    """Sampling / CSV options; test=True adds --pass_pct and a 1m default --duration."""
    p.add_argument("--duration", default="1m" if test else None, help="e.g. 30s, 5m (monitor default: until Ctrl+C)")
    p.add_argument("--interval", type=int, default=1, help="seconds between samples")
    p.add_argument("--multithread", action="store_true",
                   help="poll WiFi messages on their own thread alongside Layer 3, Layer 4, Generic, and Port Manager")
    if include_csv:
        p.add_argument("--csv", help="optional output file name. When omitted, the name is generated from the command "
                                     "and selected suites inside the dated result folder. A path with a directory is "
                                     "used as given")
    p.add_argument("--detailed_csv", action="store_true", default=True,
                   help="write the combined CSV plus data split by test suite (<csv stem>_by_test/<suite>.csv: that "
                        "suite's API fields + Port Manager) and by client (<csv stem>_by_client/<client>.csv: every "
                        "API merged); enabled by default")
    p.add_argument("--no_detailed_csv", dest="detailed_csv", action="store_false",
                   help="write only the combined CSV")
    p.add_argument("--no_probe", action="store_true", help="skip extended probe_port stats (they are not collected "
                                                           "for now: the code is commented out in Monitor.sample)")
    p.add_argument("--no_wifi_msgs", action="store_true",
                   help="do not collect WiFi messages (default: every supplicant / driver message of the run's clients, GET /wifi-msgs, once into <csv stem>_wifi_msgs.csv, for debugging)")
    p.add_argument("--flush", type=int, default=60,
                   help="seconds between CSV writes; memory is freed after each (0 = write only at the end)")
    if test:
        p.add_argument("--pass_pct", type=float, default=80,
                       help="PASS threshold. L4 requires transferred bytes and checks the URL success percentage "
                            "when counted, plus any explicit min_rate. L3 compares received bps with the rate set "
                            "or the multicast sender rate. Generic commands can use the percentage of running samples.")


def add_run_args(p):
    p.add_argument("--no_report", action="store_true",
                   help="skip the reports written by default at the end of the run (lf_l3_l4_report.reports: "
                        "report.html, + the floor-plan report after a robot roam)")
    lf_create_station.add_device_arg(p, default="")
    lf_create_station.add_create_args(p, required=False)
    lf_create_station.add_group_args(p)
    g = p.add_argument_group("port reset (test name port_reset: with other tests = during their traffic, or on its "
                             "own; real and virtual clients)")
    g.add_argument("--reset_count", "--iterations", type=int, default=5, help="resets per client (default 5)")
    g.add_argument("--reset_interval", "--time_int", type=float, default=10,
                   help="seconds to wait before each reset (default 10)")
    g.add_argument("--reset_timeout", type=float, default=60,
                   help="seconds a client has to come back up with an IP after a reset (default 60)")
    g.add_argument("--reset_clients", help="reset only these of the port_reset clients (--device_list words: "
                                           "virtual, android, 1.1.sta0000, ...); default all of them")
    p.add_argument("--group_tests", action="append", metavar="GROUP=TESTS",
                   help="tests of one --group_name group (repeat), e.g. g5=http,ftp g2=tcp,udp; a group without it "
                        "runs the common tests. Parallel = all at once, series = one test at a time on its groups")
    add_traffic_args(p)
    add_monitor_args(p, test=True)
    p.add_argument("--connect", action="store_true",
                   help="also move the --device_list clients onto --ssid first (default: test them as they are)")
    p.add_argument("--pre_cleanup", action="store_true",
                   help="before the run: delete every CX / endpoint on the LANforge (L3, L4, Generic) and every "
                        "virtual station except the --device_list clients this run uses. With --device_list real "
                        "--num max, this rebuilds all virtual stations and leaves real clients untouched. "
                        "Default: no cleanup")
    p.add_argument("--post_cleanup_cx", action="store_true", help="after the run: delete the run's CXs / endpoints")
    p.add_argument("--post_cleanup_all", action="store_true",
                   help="after the run: delete the run's CXs, every virtual client it used and the real clients' WiFi "
                        "profiles (Android: forget networks + WiFi off; laptops: WiFi port down). "
                        "Default: no cleanup")
    p.add_argument("--execution", default="parallel", choices=["parallel", "series"],
                   help="parallel = all tests at the same time; series = one test after another (given order), "
                        "each for --duration, own CSV <csv>_<test>.csv + one combined _summary.csv")
    g = p.add_argument_group("attenuation steps (the whole run once per level, same clients)")
    g.add_argument("--atten_steps", help="dB levels, e.g. 20,50: every module of --atten set to each level in turn, "
                                         "then the tests run (own CSV <csv>_atten<dB>dB.csv + summary per level); "
                                         "the attenuators go back to their starting levels at the end")
    g.add_argument("--atten", default="all", help="attenuators for --atten_steps, e.g. 1.1.3253,1.1.3257 "
                                                  "(default all on the LANforge)")
    g.add_argument("--atten_settle", type=float, default=20,
                   help="seconds after each attenuation change before the tests start (default 20)")


def build_parser():
    """The whole command line (lf_l3_l4_suites.py reads its options to build calls)."""
    parser = argparse.ArgumentParser(prog="lf_l3_l4_toolbox.py", description="LANforge L4 / L3 / multicast toolbox",
                                     formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    parser.add_argument("--mgr", default="localhost", help="LANforge manager IP/hostname (GUI JSON API)")
    parser.add_argument("--mgr_port", type=int, default=8080, help="LANforge JSON API port")
    parser.add_argument("--log_level", default="info", help="debug | info | warning | error")
    parser.add_argument("--debug", dest="log_level", action="store_const", const="debug",
                        help="show verbose per-client, per-endpoint, command, and sampling-cycle logs")
    parser.add_argument("--workers", default="auto", help=lf_create_station.WORKERS_HELP)
    sub = parser.add_subparsers(dest="cmd", required=True)
    names_help = "endpoint names, e.g. 1_sta0000_http_l4 1_sta0000_udp_l3 (none = all)"

    lf_create_station.add_create_args(sub.add_parser("stations", help="new virtual stations (radio plan + confirm)"),
                                      allow_cleanup=True)
    lf_create_station.add_group_parsers(sub)  # groups / profiles / dut, as lf_create_station.py

    p = sub.add_parser("create", help="create endpoints of --proto on clients (virtual or real)")
    lf_create_station.add_device_arg(p)
    add_traffic_args(p)

    for cmd in ("start", "stop", "delete"):
        sub.add_parser(cmd, help="%s endpoints (none = all)" % cmd).add_argument("names", nargs="*", help=names_help)

    p = sub.add_parser("list", help="show endpoint stats")
    p.add_argument("--kind", default="all", choices=["all"] + list(LAYERS), help="l4 | l3 (incl. multicast) | all")
    p.add_argument("--fields", help="comma separated (default: a few per layer)")

    p = sub.add_parser("monitor", help="CSV of all endpoint + Port Manager + probe stats (none = all)")
    p.add_argument("names", nargs="*", help=names_help)
    add_monitor_args(p)

    p = sub.add_parser("test", help="monitor endpoints, PASS/FAIL per endpoint (--pass_pct)")
    p.add_argument("names", nargs="*", help=names_help)
    p.add_argument("--no_start", action="store_true", help="assume they are already running")
    add_monitor_args(p, test=True)

    add_run_args(sub.add_parser("run", help="[new stations] + [existing clients] -> --proto -> test -> cleanup"))

    p = sub.add_parser("suite", help="run tests by name at the same time on every client: %s"
                                     % " | ".join([t for c in LAYERS.values() for t in c.TESTS] + [PortReset.NAME]))
    p.add_argument("test", nargs="?", default="",
                   help="one test or a comma list, e.g. http,ftp,tcp,udp,mcast: at the same time, or one after "
                        "another with --execution series (optional when every group has --group_tests)")
    add_run_args(p)
    sub.add_parser("interactive", help="select suites by number, review or edit defaults, and run a suite",
                   description="Select tests by number or name, enter client settings, then review the plan. "
                               "Use the numbered edit choices to change defaults, r to run, or q to cancel.")
    from toolbox_scenario import add_parser as add_scenario_parser, add_workflow_parser

    add_scenario_parser(sub)
    add_workflow_parser(sub, lf_create_station, add_traffic_args, add_monitor_args)

    # roaming under traffic lives in toolbox_roaming_standalone.py (it imports this file, so it is loaded here)
    roam = importlib.import_module("toolbox_roaming_standalone")
    roam.add_parsers(sub.add_parser("roam", help="roaming under traffic (toolbox_roaming_standalone.py): move "
                                                 "clients hop to hop by attenuators or a robot while the tests run")
                     .add_subparsers(dest="mover", required=True))
    return parser


def parse_args(argv=None):
    """The command line (argv None = sys.argv); lf_l3_l4_suites.py builds one from keyword options."""
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.cmd == "roam":
        importlib.import_module("toolbox_roaming_standalone").check_args(args, parser.error)
    return args


def dynamic_csv_name(args):
    """Readable default CSV name from the command, mover, selected suites, and execution mode."""
    parts = ["l3_l4", args.cmd]
    if args.cmd == "roam" and getattr(args, "mover", None):
        parts.append(args.mover)
    tests = getattr(args, "test", None) or getattr(args, "tests", None) or getattr(args, "proto", None)
    if tests:
        parts.append(str(tests).replace(",", "-"))
    if args.cmd in ("suite", "run") and getattr(args, "execution", None):
        parts.append(args.execution)
    safe = "_".join(parts)
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "-", safe).strip("-._")
    return safe + ".csv"


def result_file(csv_file, args, argv=None):
    """Each run gets its own folder RESULTS_DIR/<date_time>_<cmd>[_<tests>]/ with the CSV and the run's log
    (<csv stem>.log). --csv with a directory is used as given. argv = the command line the run was given (None =
    sys.argv), logged as its Command: line (the HTML report reads it)."""
    if not csv_file or not os.path.dirname(csv_file):
        folder = time.strftime("%Y-%m-%d_%H-%M-%S") + "_" + args.cmd
        if args.cmd in ("suite", "run"):
            tests = getattr(args, "test", None) or getattr(args, "proto", None)
            if tests:
                folder = folder + "_" + tests.replace(",", "-")
        if not csv_file:
            csv_file = dynamic_csv_name(args)
        csv_file = os.path.join(RESULTS_DIR, folder, csv_file)
    os.makedirs(os.path.dirname(os.path.abspath(csv_file)), exist_ok=True)

    log = logging.FileHandler(os.path.splitext(csv_file)[0] + ".log")
    log.setFormatter(logging.Formatter("%(asctime)s %(levelname)-8s %(message)s"))
    logging.getLogger().addHandler(log)
    if argv is not None:
        command = shlex.join(["lf_l3_l4_toolbox.py"] + list(argv))
    else:
        command = shlex.join([os.path.basename(sys.argv[0])] + sys.argv[1:])
    logger.info("Command: python3 %s", command)
    logger.info("Results: %s (+ .log)", csv_file)
    return csv_file


# ---- scenarios: one function per CLI command; main() only picks one (SCENARIOS) ----
# Every scenario takes (lf, args) and returns the exit code (None = 0), so other scripts can call it directly, e.g.
# tb.run_tests(lf, args) or tb.scenario_test(lf, args).

def endpoint_names(lf, args):
    """The endpoint names given, or every L4 endpoint + every toolbox L3 / Generic endpoint."""
    given = getattr(args, "names", None)
    if given:
        return given
    names = []
    for layer in LAYERS.values():
        listed = layer(lf).existing() or set()
        names.extend(sorted(listed))
    return names


def scenario_stations(lf, args):
    """New virtual stations (radio plan + confirm)."""
    try:
        create_station(lf, args)
    except (ValueError, RuntimeError) as error:
        raise SystemExit(f"Station creation: {error}") from error


def scenario_groups(lf, args):
    """groups / profiles / dut, as lf_create_station.py."""
    return lf_create_station.group_command(lf, args)


def scenario_create(lf, args):
    """Endpoints of --proto (any suite / curl proto) on the --device_list clients; they are left stopped."""
    ports, os_of = target_ports(list_clients(lf), args.device_list)
    names = create_traffic(lf, args, args.proto, ports, os_of)
    logger.info("Created %d traffic name(s)", len(names))
    logger.debug("Created traffic names: %s", names)


def scenario_control(lf, args):
    """start / stop / delete (stop first) endpoints by name (none = all)."""
    names = endpoint_names(lf, args)
    if args.cmd == "delete":
        logger.info("Stopping %d traffic name(s) before deleting them", len(names))
        stop_traffic(lf, names)
        delete_traffic(lf, names)
    elif args.cmd == "start":
        logger.info("Starting %d traffic name(s)", len(names))
        start_traffic(lf, names)
    elif args.cmd == "stop":
        logger.info("Stopping %d traffic name(s)", len(names))
        stop_traffic(lf, names)


def list_traffic(lf, kind="all", fields=None):
    """Return endpoint stats by name across the selected layers."""
    endpoints = {}
    for layer_kind, layer in LAYERS.items():
        if kind not in ("all", layer_kind):
            continue
        selected_fields = fields or layer.FIELDS
        stats = layer(lf).stats() or {}
        for name in sorted(stats):
            row = stats[name]
            shown = {}
            for field in selected_fields:
                if field in row:
                    shown[field] = row[field]
            endpoints[name] = shown
    return endpoints


def scenario_list(lf, args):
    """Print each layer's endpoints with --fields (default: a few per layer)."""
    fields = args.fields.split(",") if args.fields else None
    for name, stats in list_traffic(lf, args.kind, fields).items():
        print(name, stats)


def scenario_monitor(lf, args, verdict=False, names=None):
    """Sample the endpoints into the CSV for --duration (none = until Ctrl+C); verdict=True: PASS/FAIL too."""
    if names is None:
        names = endpoint_names(lf, args)
    logger.info("Sampling %d traffic name(s) into %s every %g s", len(names), args.csv, args.interval)
    report = monitor(lf, args, names, duration=args.duration)
    if not verdict:
        return 0
    results = report.evaluate(args.pass_pct)
    for passed in results.values():
        if not passed:
            return 1
    return 0


def scenario_test(lf, args):
    """Start the endpoints (unless --no_start), monitor them, PASS/FAIL per endpoint; 1 if any failed."""
    args.names = endpoint_names(lf, args)  # once, for the start and the monitor
    if not args.no_start:
        logger.info("Starting %d traffic name(s) before sampling", len(args.names))
        start_traffic(lf, args.names)
    return scenario_monitor(lf, args, verdict=True, names=args.names)


def scenario_tests(lf, args):
    """suite <tests> / run --proto: clients -> traffic -> PASS/FAIL -> cleanup (run_tests)."""
    if args.cmd == "run":
        args.tests = [args.proto]
    else:
        args.tests = split_commas(args.test)
    # generic with a plain ping command only repeats the ping suite (which binds each client's port per OS and is
    # judged on replies) -> drop it when ping runs too, else run ping in its place
    gen_words = (getattr(args, "gen_cmd", None) or "").split()
    gen_is_ping = bool(gen_words) and os.path.basename(gen_words[0]) in ("ping", "lfping", "ping6", "lfping.py")
    if "generic" in args.tests and gen_is_ping:
        if "ping" in args.tests:
            logger.info("generic --gen_cmd '%s' is a ping: already covered by the ping suite, skipping generic",
                        args.gen_cmd)
            args.tests.remove("generic")
        else:
            logger.info("generic --gen_cmd '%s' is a ping: running the ping suite instead", args.gen_cmd)
            args.tests[args.tests.index("generic")] = "ping"
    return run_tests(lf, args)


def scenario_roam(lf, args):
    """Roaming under traffic: toolbox_roaming_standalone.py."""
    return importlib.import_module("toolbox_roaming_standalone").start(lf, args)


SCENARIOS = {
    "stations": scenario_stations,
    "create": scenario_create,
    "start": scenario_control,
    "stop": scenario_control,
    "delete": scenario_control,
    "list": scenario_list,
    "monitor": scenario_monitor,
    "test": scenario_test,
    "suite": scenario_tests,
    "run": scenario_tests,
    "roam": scenario_roam,
}
for _cmd in lf_create_station.GROUP_CMDS:  # groups / profiles / dut
    SCENARIOS[_cmd] = scenario_groups


def setup(args, argv=None):
    """Before a command runs: workers, background scan, and the run's results folder + log (result_file)."""
    lf_create_station.set_workers(args.workers)
    lf_create_station.set_bgscan(getattr(args, "bgscan", None))
    if hasattr(args, "csv"):
        args.csv = result_file(args.csv, args, argv)


def execute(args):
    """Run one parsed command (SCENARIOS): its exit code. After a suite / run / roam -- also after an error --
    whatever the run wrote is reported (lf_l3_l4_report.reports, unless --no_report)."""
    try:
        lf = Realm(args.mgr, args.mgr_port)
        code = SCENARIOS[args.cmd](lf, args)
        return code or 0
    finally:
        if args.cmd in ("suite", "run", "roam"):
            write_reports(args)


def write_reports(args):
    """Generate HTML from the saved files, unless --no_report was passed."""
    if getattr(args, "no_report", False):
        return []
    folder = os.path.dirname(os.path.abspath(args.csv))
    return rp.reports(folder, getattr(args, "floorplan_json", None))


def main():
    args = parse_args()
    if args.cmd == "interactive":
        from toolbox_interactive import choose_suite

        args = choose_suite(sys.modules[__name__], args)
        if args is None:
            print("Suite cancelled.")
            return
    lf_logger_config.lf_logger_config().set_level(level=args.log_level)
    filter_runtime_lanforge_errors(enabled=args.log_level.lower() != "debug")
    if args.cmd == "scenario":
        from toolbox_scenario import run_scenario

        sys.exit(run_scenario(sys.modules[__name__], args))
    if args.cmd == "workflow":
        from toolbox_scenario import run_workflow

        sys.exit(run_workflow(sys.modules[__name__], args))
    setup(args)
    sys.exit(execute(args))


# ---- Python function-call examples ----
# Copy the sections you need into a script in the codex_toolbox folder.
# Replace the manager address, station port, upstream port, and SSID with your lab values.
#
# from pathlib import Path
# import lf_l3_l4_toolbox as tb
#
# manager = "192.0.2.20"
# lf = tb.Realm(manager, 8080)
# ports = ["1.1.sta0000"]
# traffic_options = {"upstream": "1.1.eth2", "download": "10M"}
#
# Optional station creation. The function prints the radio plan and asks for confirmation.
# station_args = tb.parse_args([
#     "--mgr", manager, "stations", "--num", "2", "--ssid", "lab-open", "--security", "open",
# ])
# ports = tb.create_station(lf, station_args)
#
# Layer 3. TCP uses four connections per endpoint and two endpoints per ToS and client.
# l3_names = tb.create_l3(
#     lf, traffic_options, "tcp", ports, tos=["VO", "VI"], multiconn=4, multiendp=2,
# )
# l3_names += tb.create_l3(lf, traffic_options, "qos", ports)  # VO, VI, BE and BK
# l3_names += tb.create_l3(lf, traffic_options, "mcast", ports, tos=["VO"])  # sender plus receivers
#
# Layer 4 and Generic. HTTP and ping both use the upstream port.
# l4_names = tb.create_l4(lf, traffic_options, "http", ports)
# generic_names = tb.create_generic(lf, traffic_options, "ping", ports)
#
# To control a single layer, run the matching start call, then the stop call when finished.
# tb.start_l3(lf, l3_names)
# tb.stop_l3(lf, l3_names)
# tb.start_l4(lf, l4_names)
# tb.stop_l4(lf, l4_names)
# tb.start_generic(lf, generic_names)
# tb.stop_generic(lf, generic_names)
#
# Mixed traffic. List the endpoints, start all three layers, and collect 30 seconds of samples.
# print(tb.list_traffic(lf))
# names = l3_names + l4_names + generic_names
# monitor_args = tb.parse_args(["--mgr", manager, "monitor", "--csv", "./mixed_demo/samples.csv"])
# try:
#     tb.start_traffic(lf, names)
#     samples = tb.monitor(lf, monitor_args, names, duration="30s")
# finally:
#     tb.stop_traffic(lf, names)
# print(samples.evaluate(pass_pct=80))
# print(tb.write_reports(monitor_args))
# tb.delete_traffic(lf, names)
#
# Port reset. Run one reset and write the reconnect results for the selected ports.
# reset_dir = Path("./reset_demo")
# reset_dir.mkdir(parents=True, exist_ok=True)
# reset_args = tb.parse_args(["--mgr", manager, "suite", "port_reset", "--reset_count", "1"])
# reset_rows = tb.port_reset(lf, reset_args, ports, str(reset_dir / "measurements_port_reset.csv"))
#
# Complete suite run. execute() handles client selection, traffic, monitoring, cleanup, and reporting.
# suite_argv = [
#     "--mgr", manager, "suite", "tcp,http,ping", "--device_list", ",".join(ports),
#     "--upstream", traffic_options["upstream"], "--duration", "30s", "--post_cleanup_cx",
# ]
# suite_args = tb.parse_args(suite_argv)
# tb.setup(suite_args, suite_argv)
# exit_code = tb.execute(suite_args)


if __name__ == "__main__":
    main()
