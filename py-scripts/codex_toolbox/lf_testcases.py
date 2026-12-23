#!/usr/bin/env python3
"""
NAME: lf_testcases.py

PURPOSE:
    Test cases as classes: each test case is one readable flow of steps built on the toolbox functions
    (lf_l3_l4_toolbox.py). A flow is a list of step names that run in order; clean-up always runs at the end,
    also after an error or Ctrl+C, and removes only what the test case itself created.

        TestCase          the base class: the step runner, logging, results folder, report and clean-up
        ClientTestCase    adds the client choice every test case here shares: --clients virtual | real | mixed,
                          --device_list, and new virtual stations with --num
        WifiCapacity      Wi-Fi capacity: for each traffic type (tcp, udp, or both, one after another)
                          create the CXs -> start -> sample for --duration -> stop -> evaluate -> delete the CXs
        PortReset         port reset: reset the clients --resets times, --interval apart, and time how long each
                          takes to come back with an IP (optionally while TCP or UDP traffic runs)

    To change a flow, edit its STEPS list or override one step method. To add a test case, write a class with
    NAME, SUMMARY, STEPS, add_args() and one method per step, and add it to TESTCASES at the end of this file.

    Every toolbox option a test case passes on is checked by the toolbox's own parser (lf_l3_l4_toolbox.py
    suite), so a test case can never build a command the toolbox would refuse. The last line of a run is
    "Logs saved in: <folder>": the run's folder, with its CSVs and report.html.

EXAMPLES:
    # every test case and its flow
    ./lf_testcases.py list

    # what a run would use, read-only: clients picked, stations to create, traffic, duration
    ./lf_testcases.py --mgr 10.28.3.53 wifi_capacity --clients virtual --upstream 1.1.eth3 --dry_run

    # Wi-Fi capacity on the existing virtual stations, TCP then UDP, 2 minutes each
    ./lf_testcases.py --mgr 10.28.3.53 wifi_capacity --clients virtual --upstream 1.1.eth3 \
        --traffic both --download 10M --upload 1M --duration 2m

    # Wi-Fi capacity on one station only
    ./lf_testcases.py --mgr 10.28.3.53 wifi_capacity --clients virtual --device_list 1.1.sta0002 \
        --upstream 1.1.eth3 --traffic tcp --duration 30s

    # mixed: every real device plus 10 new virtual stations, removed again at the end
    ./lf_testcases.py --mgr 192.168.245.117 wifi_capacity --clients mixed --num 10 --radio 1.1.wiphy0 \
        --ssid lab --security wpa2 --passwd secret --upstream 1.1.eth2 --duration 1m

    # port reset: 5 resets, 10 s apart, 60 s for each client to come back with an IP
    ./lf_testcases.py --mgr 10.28.3.53 port_reset --clients virtual --resets 5 --interval 10 --timeout 60

    # port reset while TCP runs (the resets show as dips in the traffic)
    ./lf_testcases.py --mgr 10.28.3.53 port_reset --clients virtual --upstream 1.1.eth3 --traffic tcp \
        --resets 5 --interval 20 --duration 3m

USE FROM OTHER SCRIPTS:
    See the commented Python function-call examples at the end of this file.

COPYRIGHT:
    Copyright (C) 2020-2026 Candela Technologies Inc
    License: Free to distribute and modify. LANforge systems must be licensed.
"""
import argparse
import logging
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))  # the toolbox scripts import each other by name
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import lf_l3_l4_toolbox as tb  # noqa: E402  (after the path: it sets up lanforge-scripts' own imports)

logger = logging.getLogger(__name__)


class TestCaseError(Exception):
    """A test case cannot run with the inputs it was given (the message says why and what to change)."""


# Toolbox options a test case passes on as they are (--set OPTION=VALUE): every traffic, sampling, clean-up,
# attenuation and group option of the toolbox's `suite`, so a caller can use any of them without this file
# growing one argument per option. Each is still checked by the toolbox's own parser. The options a test case
# sets itself (--device_list, --upstream, --duration, --download, --upload, --execution, --csv, the reset and
# new-station options) are not here, so --set cannot contradict them.
FORWARDED = (
    # layer 4: http, ftp, browser, video
    "path", "dir", "file_size", "url_rate", "max_speed", "browser_url", "video_url", "media_source",
    "media_quality", "l4",
    # layer 3: tcp, udp, tcp6, udp6, qos, mcast
    "load_mode", "upload_pdu", "download_pdu", "multicon", "cx_cnt", "tos", "multicast_tos", "l3", "ip_port",
    "mcast_group", "mcast_port", "mcast_rate",
    # ping
    "ping_dest", "ping_interval",
    # sampling and the run
    "interval", "no_wifi_msgs", "connect", "pre_cleanup", "post_cleanup_all", "reset_clients", "mode",
    # attenuation steps
    "atten_steps", "atten", "atten_settle",
    # client groups: different tests on different clients
    "group", "group_name", "group_tests",
)
FORWARDED_SWITCHES = ("no_wifi_msgs", "connect", "pre_cleanup", "post_cleanup_all")
SECRET_OPTIONS = ("--passwd", "--password", "--ftp_passwd")


def masked(argv):
    """argv with the value after any password option replaced, for logs."""
    shown = []
    hide = False
    for item in argv:
        shown.append("********" if hide else item)
        hide = item in SECRET_OPTIONS
    return shown


# ---- the base class: a flow of steps, with clean-up that always runs ----

class TestCase:
    """One test case: a named flow of steps over the toolbox functions.

    STEPS lists the step methods in the order they run. run() calls each one, logs it as
    "Step N of M: <name>", and always calls cleanup() at the end, also after an error. A step keeps what later
    steps need on self (clients, traffic names, results). A subclass sets NAME, SUMMARY and STEPS, adds its own
    options in add_args(), and writes one method per step.
    """

    NAME = ""
    SUMMARY = ""
    STEPS = []

    def __init__(self, args):
        self.args = args            # this test case's own command line
        self.lf = None              # the LANforge connection (connect step)
        self.toolbox_args = None    # the toolbox `suite` options, checked by the toolbox's parser
        self.csv_file = None        # main CSV of the run; its folder holds every file and report.html
        self.created_stations = []  # virtual stations this test case created (only these are deleted)
        self.live_traffic = []      # traffic names created and not deleted yet
        self.results = {}           # {endpoint or client: passed}
        self.summary = []           # summary rows of every round
        self.rounds_done = []       # the rounds that finished, in order
        self.reports = []           # report files written

    @classmethod
    def add_args(cls, parser):
        """Add this test case's own options to its sub-command parser."""
        return parser

    def toolbox_argv(self):
        """The toolbox `suite` command line this test case runs with (without --mgr): override in a subclass."""
        return []

    def toolbox_command(self):
        """The toolbox command and its options: `suite` + toolbox_argv() unless a test case drives another one
        (e.g. `roam robot`)."""
        return ["suite"] + self.toolbox_argv()

    def run(self):
        """Run every step in STEPS, then clean up. Returns the exit code (see exit_code)."""
        logger.info("Test case %s: %s", self.NAME, self.SUMMARY)
        number = 0
        try:
            for step in self.STEPS:
                number += 1
                logger.info("Step %d of %d: %s", number, len(self.STEPS), step)
                getattr(self, step)()
        finally:
            logger.info("Clean-up: %s", self.NAME)
            self.cleanup()
            self.say_where()
        return self.exit_code()

    # ---- steps every test case can use ----

    def connect(self):
        """Connect to the LANforge and check the toolbox accepts the options (its own parser)."""
        argv = ["--mgr", self.args.mgr, "--mgr_port", str(self.args.mgr_port), "--workers", self.args.workers] \
            + self.toolbox_command() + ["--csv", self.results_csv()]
        try:
            self.toolbox_args = tb.parse_args(argv)
        except SystemExit:
            raise TestCaseError("the toolbox refused these options: %s" % " ".join(masked(argv)))
        # setup logs the command line into the run's .log, which sits in the results folder a caller may share:
        # with --passwd as given, the network's password was written there in plain text
        tb.setup(self.toolbox_args, masked(argv))  # workers, background scan, results folder and log file
        self.csv_file = self.toolbox_args.csv
        self.attach_live_logs()
        self.lf = tb.Realm(self.args.mgr, self.args.mgr_port)

    def attach_live_logs(self):
        """Also write the run's log to <folder>/log/log_a.txt (what it is doing) and log_b.txt (every detail).

        Readable while the run goes, by anything following it from outside (the lab chatbot's run card reads
        these two names); the toolbox's own <stem>.log beside the CSV stays as it is.
        """
        folder = os.path.join(os.path.dirname(os.path.abspath(self.csv_file)), "log")
        os.makedirs(folder, exist_ok=True)
        form = logging.Formatter("%(asctime)s %(levelname)-8s %(message)s")
        for name, level in (("log_a.txt", logging.INFO), ("log_b.txt", logging.DEBUG)):
            handler = logging.FileHandler(os.path.join(folder, name))
            handler.setLevel(level)
            handler.setFormatter(form)
            logging.getLogger().addHandler(handler)

    def report(self):
        """Write the combined summary (several rounds) and report.html from the saved run files."""
        if len(self.rounds_done) > 1 and self.summary:
            summary_file = os.path.splitext(self.csv_file)[0] + "_summary.csv"
            tb.write_csv(summary_file, self.summary)
            logger.info("Wrote the combined summary of %d rounds to %s", len(self.rounds_done), summary_file)
        self.reports = tb.write_reports(self.toolbox_args)

    def cleanup(self):
        """Stop and delete any traffic still left, then the stations this test case created (unless kept)."""
        if self.lf is None:
            return
        if self.live_traffic and not self.args.keep_traffic:
            logger.info("Deleting %d traffic name(s) left by this run", len(self.live_traffic))
            try:
                tb.stop_traffic(self.lf, self.live_traffic)
                tb.delete_traffic(self.lf, self.live_traffic)
                self.live_traffic = []
            except Exception:
                logger.exception("Could not delete the traffic; delete it with: lf_l3_l4_toolbox.py delete %s",
                                 " ".join(self.live_traffic))
        if self.created_stations and not self.args.keep_stations:
            logger.info("Deleting the %d virtual station(s) this test case created", len(self.created_stations))
            tb.lf_create_station.delete_stations(self.lf, self.created_stations)

    # ---- helpers ----

    def say_where(self):
        """Print the run's folder as the last line, for whoever started the run (e.g. a chat or a CI job)."""
        if self.csv_file:
            print("Logs saved in: %s" % os.path.dirname(os.path.abspath(self.csv_file)), flush=True)

    def results_csv(self):
        """<results>/<date_time>_testcase_<name>[_<variant>]/<name>.csv: one folder per run."""
        if self.args.csv:
            return self.args.csv
        folder = "%s_testcase_%s" % (time.strftime("%Y-%m-%d_%H-%M-%S"), self.NAME)
        variant = self.variant()
        if variant:
            folder = folder + "_" + variant
        return os.path.join(tb.RESULTS_DIR, folder, self.NAME + ".csv")

    def variant(self):
        """A word for the results folder name (e.g. the client mode); none by default."""
        return ""

    def nothing_measured(self):
        """Whether every endpoint of the run ended with no samples at all (the traffic never ran)."""
        endpoints = [row for row in self.summary if row.get("level") == "endpoint"]
        if not endpoints:
            return False
        for row in endpoints:
            if str(row.get("basis") or "") != "no samples":
                return False
        return True

    def exit_code(self):
        """0 when every result passed, 1 when any failed or nothing was evaluated.

        --measure_only: 0 whenever results were produced, whatever the clients scored. A low score is a
        measurement of the lab, not a failure of the run; a caller that reads the summary wants to know the
        run worked.
        """
        if not self.results:
            return 1
        if self.nothing_measured():
            # Not a measurement of the lab: no traffic ever ran. Seen on a LANforge timing out its own commands
            # (set_cx_state, add_l4_endp): every endpoint "no samples", and the run was reported a success.
            print("Test case failed: no endpoint collected a single sample -- the traffic never ran. Check the "
                  "LANforge (its log shows each command it refused or timed out)", flush=True)
            return 1
        if getattr(self.args, "measure_only", False):
            return 0
        for passed in self.results.values():
            if not passed:
                return 1
        return 0


# ---- the client choice shared by every test case here ----

class ClientTestCase(TestCase):
    """A test case on a set of clients: virtual stations, real devices, or both.

    --clients virtual | real | mixed picks the kind; --device_list narrows it to given clients (ports, OS,
    SSID, hostname ... as the toolbox's --device_list). --num creates new virtual stations first (virtual and
    mixed only). Only connected clients with an IP take part.
    """

    MODES = ("virtual", "real", "mixed")

    def __init__(self, args):
        TestCase.__init__(self, args)
        self.ports = []      # the clients that take part
        self.os_of = {}      # {port: OS}

    @classmethod
    def add_client_args(cls, parser):
        g = parser.add_argument_group("clients")
        g.add_argument("--clients", choices=cls.MODES, default="virtual",
                       help="virtual stations, real devices, or both (default virtual)")
        g.add_argument("--device_list",
                       help="only these existing clients (ports, OS, SSID, ... as the toolbox's --device_list); "
                            "default: every connected client of the --clients kind")
        g.add_argument("--num", default=0,
                       help="new virtual stations to create first, or max (virtual / mixed only)")
        g.add_argument("--radio", default="auto", help="radios / resources for the new stations (default auto)")
        g.add_argument("--ssid", help="network of the new stations")
        g.add_argument("--security", default="open", help="security of the new stations (default open)")
        g.add_argument("--passwd", default="[BLANK]", help="password of the new stations")
        g.add_argument("--bssid", help="lock the new stations to this AP radio (BSSID)")
        g.add_argument("--new_only", action="store_true",
                       help="test only the stations --num creates, none of the existing clients")
        g = parser.add_argument_group("any other toolbox option")
        g.add_argument("--set", action="append", default=[], metavar="OPTION=VALUE",
                       help="pass one more toolbox option on, checked by the toolbox's own parser (repeat): "
                            "OPTION is one of %s; a switch takes true, e.g. --set tos=VO,VI --set connect=true "
                            "--set 'l3=tcp multiconn=4'" % ", ".join(sorted(FORWARDED)))
        return parser

    def client_argv(self):
        """The toolbox options for the clients: --device_list, and the new stations when asked for."""
        argv = []
        if not self.args.new_only:
            argv += ["--device_list", self.device_words()]
        if self.new_station_count():
            argv += ["--num", str(self.args.num), "--radio", self.args.radio, "--ssid", self.args.ssid,
                     "--security", self.args.security, "--passwd", self.args.passwd]
            if self.args.bssid:
                argv += ["--bssid", self.args.bssid]
        elif self.forwarded_switch("connect"):
            # --connect moves the --device_list clients onto --ssid: the network goes with it
            argv += ["--ssid", self.args.ssid or "", "--security", self.args.security, "--passwd", self.args.passwd]
            if self.args.bssid:
                argv += ["--bssid", self.args.bssid]
        return argv + self.forwarded_argv()

    def forwarded(self):
        """[(option, value)] from --set, refused when the option is not one the test cases pass on."""
        pairs = []
        for item in self.args.set or ():
            option, sep, value = str(item).partition("=")
            option = option.strip().lstrip("-")
            if not sep or option not in FORWARDED:
                raise TestCaseError("--set %s: give OPTION=VALUE, OPTION one of %s"
                                    % (item, ", ".join(sorted(FORWARDED))))
            pairs.append((option, value.strip()))
        return pairs

    def forwarded_switch(self, option):
        return any(name == option and value.lower() in ("true", "yes", "1") for name, value in self.forwarded())

    def forwarded_argv(self):
        """The --set options as the toolbox takes them: a switch alone, any other option with its value."""
        argv = []
        for option, value in self.forwarded():
            if option in FORWARDED_SWITCHES:
                if value.lower() in ("true", "yes", "1"):
                    argv.append("--" + option)
            else:
                argv += ["--" + option, value]
        return argv

    def device_words(self):
        """--device_list as given, else the word for the --clients kind (virtual, real, all)."""
        if self.args.device_list:
            return self.args.device_list
        if self.args.clients == "mixed":
            return "all"
        return self.args.clients

    def new_station_count(self):
        """The --num given (a number or max); 0 when none."""
        text = str(self.args.num or "0").strip()
        if text == "max":
            return "max"
        try:
            return int(text)
        except ValueError:
            raise TestCaseError("--num must be a number or max, not '%s'" % text)

    def check_clients(self):
        """Refuse a client choice that cannot work, before anything on the LANforge changes."""
        count = self.new_station_count()
        if count and self.args.clients == "real":
            raise TestCaseError("--clients real cannot create stations: drop --num, or use --clients mixed")
        if count and not self.args.ssid:
            raise TestCaseError("--num needs --ssid (and --security / --passwd) for the new stations")
        if self.args.new_only and not count:
            raise TestCaseError("--new_only needs --num: it tests only the stations --num creates")
        if self.forwarded_switch("connect") and not self.args.ssid:
            raise TestCaseError("--set connect=true moves the clients onto a network: give it with --ssid "
                                "(and --security / --passwd)")

    def pick_clients(self, lf, created=()):
        """The connected clients of the --clients kind matching --device_list: ([port], {port: OS}, {kind: n}).

        With --new_only, only the stations this run created (`created`) that came up with an IP.
        """
        clients = tb.list_clients(lf)
        words = self.device_words()
        if self.args.new_only:
            if not created:
                return [], {}, {}
            words = ",".join(created)
        elif created and self.args.device_list:
            # The new stations are part of the run too: given only the existing clients by name (as a caller that
            # planned them does), the 6 stations --num created were left out and only the 1 named was tested.
            words = words + "," + ",".join(created)
        try:
            ports, os_of = tb.target_ports(clients, words)
        except SystemExit as exc:
            raise TestCaseError(str(exc))
        kinds = tb.wifi_port(clients, "kind")
        picked = []
        counts = {}
        for port in ports:
            kind = kinds.get(port, "virtual" if port in created else "")
            if self.args.clients == "mixed" or kind == self.args.clients:
                picked.append(port)
                counts[kind or "virtual"] = counts.get(kind or "virtual", 0) + 1
        return picked, os_of, counts

    # ---- step ----

    def select_clients(self):
        """Create the new stations (if asked), then pick the connected clients of the --clients kind."""
        # The test-case runner calls run_rounds directly, bypassing run_tests.
        # Run its pre-cleanup here, before calculating free radio slots.
        tb.pre_cleanup(self.lf, self.toolbox_args)
        if self.new_station_count():
            logger.info("Creating %s new virtual station(s) on %s (radio %s)", self.args.num, self.args.ssid,
                        self.args.radio)
            self.created_stations = tb.create_station(self.lf, self.toolbox_args)
            logger.info("Created %d station(s)", len(self.created_stations))
        if self.toolbox_args.connect and self.toolbox_args.device_list:
            selected = tb.select_clients(tb.list_clients(self.lf), self.toolbox_args.device_list)
            tb.lf_create_station.connect(self.lf, selected, vars(self.toolbox_args),
                                         tb.lf_create_station.app_server(self.lf, self.toolbox_args))
        if self.args.new_only and self.created_stations:
            # Said as what happened: "nothing matches the device list" named the symptom, not the cause.
            connected = tb.lf_create_station.connected(
                [c for c in tb.list_clients(self.lf) if c.get("port") in self.created_stations])
            if not connected:
                raise TestCaseError(
                    "none of the %d new station(s) on radio %s got an IP on %s. Check the radio can reach that "
                    "network (band) and the password, or use another radio (--radio)"
                    % (len(self.created_stations), self.args.radio, self.args.ssid))
        picked, os_of, counts = self.pick_clients(self.lf, self.created_stations)
        if not picked:
            raise TestCaseError("no connected %s client matches '%s'" % (self.args.clients, self.device_words()))
        if self.args.clients == "mixed" and len(counts) < 2:
            logger.warning("--clients mixed found only %s clients", ", ".join(counts))
        logger.info("Clients: %d (%s)", len(picked),
                    ", ".join("%d %s" % (n, kind) for kind, n in sorted(counts.items())))
        logger.debug("Client ports: %s", picked)
        self.ports = picked
        self.os_of = os_of

    def cleanup(self):
        """Apply requested client cleanup even when testing or reporting raises."""
        try:
            TestCase.cleanup(self)
        finally:
            if self.lf is not None and self.toolbox_args is not None:
                tb.post_cleanup(self.lf, self.toolbox_args, self.ports, [])

    # ---- dry run: what would be used, read-only ----

    def dry_run(self):
        """Print the flow and the clients it would use; creates, starts and deletes nothing."""
        self.check_inputs()
        lf = tb.Realm(self.args.mgr, self.args.mgr_port)
        try:
            picked, _, _ = self.pick_clients(lf)
        except TestCaseError:
            picked = []  # said below as "nothing to test", not as an error
        print("Test case : %s -- %s" % (self.NAME, self.SUMMARY))
        print("Flow      : %s -> clean-up" % " -> ".join(self.STEPS))
        print("Clients   : %s, %d connected now: %s" % (self.args.clients, len(picked), ", ".join(picked) or "none"))
        if self.new_station_count():
            print("New       : %s virtual station(s) on %s (radio %s), deleted at the end%s"
                  % (self.args.num, self.args.ssid, self.args.radio,
                     " -- kept (--keep_stations)" if self.args.keep_stations else ""))
        for line in self.describe():
            print(line)
        print("Toolbox   : lf_l3_l4_toolbox.py --mgr %s %s" % (self.args.mgr, " ".join(self.toolbox_command())))
        if not picked and not self.new_station_count():
            print("Nothing to test: no connected %s client matches '%s'." % (self.args.clients, self.device_words()))
            return 1
        return 0

    def describe(self):
        """Lines saying what the run does, for the dry run: override in a subclass."""
        return []


# ---- Wi-Fi capacity: virtual, real or mixed clients ----

class WifiCapacity(ClientTestCase):
    """Wi-Fi capacity: Layer 3 traffic on many clients at once, TCP and / or UDP, one round per traffic type.

    Clients (--clients):
        virtual   virtual stations only: the existing ones (or --device_list), plus --num new ones
        real      real devices only (phones, laptops): the existing ones (or --device_list); --num is refused
        mixed     real devices and virtual stations together, plus --num new virtual stations
    Each traffic type is its own round, as LANforge's Wi-Fi Capacity test: its own CSV and summary, and the
    CXs are deleted before the next round starts. TCP uses 10 connections per endpoint (toolbox default, as
    Wi-Fi Capacity) and --load_mode per_client splits each client's rate over them.
    """

    NAME = "wifi_capacity"
    SUMMARY = "TCP / UDP traffic on many clients at once (virtual, real or mixed), one round per traffic type"
    STEPS = ["check_inputs", "connect", "select_clients", "run_rounds", "report"]
    TRAFFIC = {"tcp": ["tcp"], "udp": ["udp"], "both": ["tcp", "udp"]}

    @classmethod
    def add_args(cls, parser):
        cls.add_client_args(parser)
        g = parser.add_argument_group("traffic")
        g.add_argument("--upstream", required=True, help="LANforge wired port on the DUT's network, e.g. 1.1.eth2")
        g.add_argument("--traffic", choices=sorted(cls.TRAFFIC), default="both",
                       help="tcp, udp, or both one after another (default both)")
        g.add_argument("--download", default="10M", help="rate to each client, e.g. 10M (default 10M)")
        g.add_argument("--upload", default="1M", help="rate from each client, e.g. 1M (default 1M)")
        g.add_argument("--load_mode", choices=("per_client", "intended", "per_cx"), default="per_client",
                       help="per_client (default): the rates are each client's; intended: totals for all")
        g.add_argument("--multiconn", type=int, help="TCP connections per endpoint (toolbox default 10)")
        g.add_argument("--tos", help="traffic class, e.g. VO or BE")
        g.add_argument("--duration", default="1m", help="length of each round, e.g. 30s, 2m (default 1m)")
        g.add_argument("--interval", type=int, default=1, help="seconds between samples (default 1)")
        g.add_argument("--pass_pct", type=float, default=80,
                       help="a client passes when it received this %% of its rate (default 80)")
        return parser

    def variant(self):
        return self.args.clients + "_" + self.args.traffic

    def toolbox_argv(self):
        """The toolbox `suite` options for this run (traffic list, clients, rates, new stations)."""
        argv = [",".join(self.TRAFFIC[self.args.traffic])] + self.client_argv() + [
            "--upstream", self.args.upstream,
            "--download", self.args.download,
            "--upload", self.args.upload,
            "--load_mode", self.args.load_mode,
            "--duration", self.args.duration,
            "--interval", str(self.args.interval),
            "--pass_pct", str(self.args.pass_pct),
            "--execution", "series"]
        if self.args.multiconn:
            argv += ["--multiconn", str(self.args.multiconn)]
        if self.args.tos:
            argv += ["--tos", self.args.tos]
        return argv

    def describe(self):
        return ["Traffic   : %s, download %s, upload %s per client (%s), upstream %s"
                % (" then ".join(self.TRAFFIC[self.args.traffic]), self.args.download, self.args.upload,
                   self.args.load_mode, self.args.upstream),
                "Duration  : %s per round, PASS at %g%% of the rate" % (self.args.duration, self.args.pass_pct)]

    # ---- steps ----

    def check_inputs(self):
        """Refuse inputs that cannot work before anything on the LANforge changes."""
        self.check_clients()
        if self.args.upstream.count(".") < 2:
            raise TestCaseError("--upstream must be a port such as 1.1.eth2, not '%s'" % self.args.upstream)

    def run_rounds(self):
        """One round per traffic type: create -> start -> sample -> stop -> evaluate -> delete."""
        stem, ext = os.path.splitext(self.csv_file)
        suites = self.TRAFFIC[self.args.traffic]
        for suite in suites:
            if len(suites) > 1:
                round_csv = "%s_%s%s" % (stem, suite, ext)
            else:
                round_csv = self.csv_file
            self.run_one_round(suite, round_csv)

    def run_one_round(self, suite, round_csv):
        """Create the round's CXs, run them for --duration, evaluate them and delete them."""
        args = self.toolbox_args
        logger.info("Round %s: creating CXs on %d client(s)", suite, len(self.ports))
        names = tb.create_traffic(self.lf, args, suite, self.ports, self.os_of)
        self.live_traffic.extend(names)
        if not names:
            logger.warning("Round %s: no CX was created", suite)
            return
        samples = None
        try:
            logger.info("Round %s: starting %d traffic name(s), sampling %s into %s", suite, len(names),
                        args.duration, round_csv)
            tb.start_traffic(self.lf, names)
            samples = tb.monitor(self.lf, args, names, round_csv, duration=args.duration)
        finally:
            logger.info("Round %s: stopping traffic", suite)
            tb.stop_traffic(self.lf, names)
        logger.info("Round %s: evaluating with a %g%% pass threshold", suite, args.pass_pct)
        self.results.update(samples.evaluate(args.pass_pct))
        self.summary.extend(samples.summary)
        self.rounds_done.append(suite)
        if not self.args.keep_traffic:
            logger.info("Round %s: deleting %d traffic name(s)", suite, len(names))
            tb.delete_traffic(self.lf, names)
            for name in names:
                if name in self.live_traffic:
                    self.live_traffic.remove(name)


# ---- port reset: virtual, real or mixed clients, optionally under traffic ----

class PortReset(ClientTestCase):
    """Port reset: reset every selected client --resets times, --interval seconds apart, and record how long
    each one takes to drop and to come back up with an IP (the toolbox's port_reset).

    Virtual stations are reset with reset_port; Linux / Windows / macOS go admin down -> up; Android phones
    have their WiFi turned off and on over ADB. A client not back within --timeout seconds fails that reset;
    a client passes when --pass_pct %% of its resets reconnected.

    --traffic tcp | udp also runs that traffic on the same clients while the resets happen (one round, so the
    resets show as dips in the traffic); --duration is then the traffic's length, and the resets stop when it
    ends. Without traffic every reset runs, however long that takes.
    """

    NAME = "port_reset"
    SUMMARY = "reset the clients N times and time how long each takes to come back (optionally under traffic)"
    STEPS = ["check_inputs", "connect", "select_clients", "reset_ports", "report"]
    TRAFFIC = ("none", "tcp", "udp")

    @classmethod
    def add_args(cls, parser):
        cls.add_client_args(parser)
        g = parser.add_argument_group("resets")
        g.add_argument("--resets", type=int, default=5, help="resets per client (default 5)")
        g.add_argument("--interval", type=float, default=10, help="seconds before each reset (default 10)")
        g.add_argument("--timeout", type=float, default=60,
                       help="seconds a client has to come back up with an IP (default 60)")
        g.add_argument("--reset_clients",
                       help="reset only these of the clients (virtual, android, 1.1.sta0000 ...); default all")
        g.add_argument("--pass_pct", type=float, default=80,
                       help="a client passes when this %% of its resets reconnected (default 80)")
        g = parser.add_argument_group("traffic during the resets (optional)")
        g.add_argument("--traffic", choices=cls.TRAFFIC, default="none",
                       help="none (default), or tcp / udp on the same clients while the resets run")
        g.add_argument("--upstream", help="LANforge wired port on the DUT's network (needed with --traffic)")
        g.add_argument("--download", default="1M", help="traffic rate to each client (default 1M)")
        g.add_argument("--upload", default="1M", help="traffic rate from each client (default 1M)")
        g.add_argument("--duration", default="2m", help="traffic length with --traffic (default 2m)")
        return parser

    def variant(self):
        return self.args.clients

    def tests(self):
        """The toolbox tests of the run: port_reset, and the traffic with it."""
        if self.args.traffic == "none":
            return ["port_reset"]
        return [self.args.traffic, "port_reset"]

    def toolbox_argv(self):
        argv = [",".join(self.tests())] + self.client_argv() + [
            "--reset_count", str(self.args.resets),
            "--reset_interval", str(self.args.interval),
            "--reset_timeout", str(self.args.timeout),
            "--pass_pct", str(self.args.pass_pct),
            "--execution", "parallel"]
        if self.args.reset_clients:
            argv += ["--reset_clients", self.args.reset_clients]
        if self.args.upstream:
            argv += ["--upstream", self.args.upstream]
        if self.args.traffic != "none":
            argv += ["--download", self.args.download, "--upload", self.args.upload,
                     "--duration", self.args.duration]
        return argv

    def describe(self):
        lines = ["Resets    : %d per client, %g s apart, %g s to come back, PASS at %g%% reconnected"
                 % (self.args.resets, self.args.interval, self.args.timeout, self.args.pass_pct)]
        if self.args.traffic != "none":
            lines.append("Traffic   : %s during the resets, download %s, upload %s, for %s, upstream %s"
                         % (self.args.traffic, self.args.download, self.args.upload, self.args.duration,
                            self.args.upstream))
        return lines

    # ---- steps ----

    def check_inputs(self):
        """Refuse inputs that cannot work before anything on the LANforge changes."""
        self.check_clients()
        if self.args.resets < 1:
            raise TestCaseError("--resets must be at least 1")
        if self.args.traffic != "none" and not self.args.upstream:
            raise TestCaseError("--traffic %s needs --upstream (the wired port on the DUT's network)"
                                % self.args.traffic)

    def reset_ports(self):
        """The resets, with any traffic in the same round (the toolbox's run_round): sample, evaluate, delete."""
        args = self.toolbox_args
        logger.info("Resetting %d client(s) %d time(s), %g s apart", len(self.ports), self.args.resets,
                    self.args.interval)
        # run_round deletes its own CXs when asked to: the traffic of this round is never left behind
        args.post_cleanup_cx = not self.args.keep_traffic
        results, summary = tb.run_round(self.lf, args, self.tests(), self.ports, self.os_of, self.csv_file)
        self.results.update(results)
        self.summary.extend(summary)
        self.rounds_done.append("port_reset")


# ---- any of the toolbox's suites, by name ----

class Suite(ClientTestCase):
    """The toolbox's own suites by name, alone or together, on virtual, real or mixed clients.

    --tests is a comma list of http, ftp, browser, video, tcp, udp, tcp6, udp6, qos, mcast, ping, port_reset.
    --execution parallel (default) runs them all at once in one round; series runs one after another, each for
    --duration, with its own CSV and one combined summary. browser / video run only on Android phones; port_reset
    resets the clients (--resets, --interval, --timeout) while the other suites run, or alone.
    """

    NAME = "suite"
    SUMMARY = "any of the toolbox's suites by name (http, ftp, tcp, udp, qos, mcast, ping, port_reset ...)"
    STEPS = ["check_inputs", "connect", "select_clients", "run_suites", "report"]

    @classmethod
    def suites(cls):
        """Every suite the toolbox has, from its own tables (generic needs a command, so it is left out)."""
        names = []
        for layer in tb.LAYERS.values():
            for name in layer.TESTS:
                if name != "generic":
                    names.append(name)
        names.append(tb.PortReset.NAME)
        return names

    @classmethod
    def add_args(cls, parser):
        cls.add_client_args(parser)
        g = parser.add_argument_group("suites")
        g.add_argument("--tests", required=True, help="comma list of suites: %s" % ", ".join(cls.suites()))
        g.add_argument("--upstream", help="LANforge wired port on the DUT's network (every suite but port_reset)")
        g.add_argument("--execution", choices=("parallel", "series"), default="parallel",
                       help="parallel (default): all at once; series: one after another, each for --duration")
        g.add_argument("--duration", default="1m", help="length of a round, e.g. 30s, 2m (default 1m)")
        g.add_argument("--download", default="1M", help="L3 rate to each client (default 1M)")
        g.add_argument("--upload", default="1M", help="L3 rate from each client (default 1M)")
        g.add_argument("--pass_pct", type=float, default=80, help="PASS threshold, %% (default 80)")
        g.add_argument("--resets", type=int, default=5, help="port_reset: resets per client (default 5)")
        g.add_argument("--interval", type=float, default=10, help="port_reset: seconds before each reset")
        g.add_argument("--timeout", type=float, default=60, help="port_reset: seconds to come back with an IP")
        g.add_argument("--atten_continuous", action="store_true",
                       help="keep parallel traffic active throughout the attenuation steps")
        g.add_argument("--verify_client_list", action="store_true",
                       help="require every planned existing client and every requested new client")
        return parser

    def tests(self):
        return tb.split_commas(self.args.tests)

    def variant(self):
        return "-".join(self.tests())

    def toolbox_argv(self):
        argv = [",".join(self.tests())] + self.client_argv() + [
            "--execution", self.args.execution,
            "--duration", self.args.duration,
            "--download", self.args.download,
            "--upload", self.args.upload,
            "--pass_pct", str(self.args.pass_pct)]
        if self.args.upstream:
            argv += ["--upstream", self.args.upstream]
        if tb.PortReset.NAME in self.tests():
            argv += ["--reset_count", str(self.args.resets), "--reset_interval", str(self.args.interval),
                     "--reset_timeout", str(self.args.timeout)]
        return argv

    def describe(self):
        lines = ["Suites    : %s (%s), %s each, download %s, upload %s, upstream %s"
                 % (", ".join(self.tests()), self.args.execution, self.args.duration, self.args.download,
                    self.args.upload, self.args.upstream or "-")]
        if self.args.set:
            lines.append("Options   : %s" % ", ".join(self.args.set))
        return lines

    # ---- steps ----

    def check_inputs(self):
        self.check_clients()
        unknown = [name for name in self.tests() if name not in self.suites()]
        if unknown or not self.tests():
            raise TestCaseError("unknown suite %s: the suites are %s"
                                % (", ".join(unknown) or "(none given)", ", ".join(self.suites())))
        traffic = [name for name in self.tests() if name != tb.PortReset.NAME]
        if traffic and not self.args.upstream:
            raise TestCaseError("%s need --upstream (the wired port on the DUT's network)" % ", ".join(traffic))
        if getattr(self.args, "atten_continuous", False) and (self.args.execution != "parallel"
                or tb.PortReset.NAME in self.tests()
                or not any(name == "atten_steps" and value for name, value in self.forwarded())):
            raise TestCaseError("continuous attenuation needs dB steps and parallel traffic tests without port reset")

    def select_clients(self):
        if self.toolbox_args.atten_steps:
            snapshot = tb.attenuation_snapshot(self.lf, self.toolbox_args.atten)
            self.toolbox_args.atten = ",".join(snapshot)
        verify = getattr(self.args, "verify_client_list", False)
        expected = set(tb.split_commas(self.args.device_list or "")) if verify else set()
        if expected:
            connected, _, _ = self.pick_clients(self.lf)
            missing = expected.difference(connected)
            if missing:
                raise TestCaseError("planned clients are no longer connected: %s" % ", ".join(sorted(missing)))
        super().select_clients()
        if verify:
            missing = expected.difference(self.ports)
            if missing:
                raise TestCaseError("planned clients did not stay connected: %s" % ", ".join(sorted(missing)))
            count = self.new_station_count()
            if isinstance(count, int) and count:
                connected_new = len(set(self.ports).intersection(self.created_stations))
                if connected_new != count:
                    raise TestCaseError("%d of %d requested new clients connected" % (connected_new, count))

    def run_suites(self):
        """The toolbox's own rounds (run_rounds): parallel = one round, series = one per suite.

        With --set atten_steps, the rounds once per attenuation level on the same clients, as the toolbox's
        run_tests does (<stem>_atten<dB>dB.csv each), and the attenuators back to their starting levels at the
        end, also after an error. Calling run_rounds alone, the steps were accepted and never made.
        """
        args = self.toolbox_args
        args.tests = self.tests()
        tb.plan_tests(args)
        # Resolve group membership against this run's selected clients. Calling
        # run_rounds directly otherwise runs every group's tests on every client.
        if args.group_name:
            groups, _ = tb.lf_create_station.load_groups(args)
            clients = tb.list_clients(self.lf)
            args.group_ports = {}
            for name in tb.split_commas(args.group_name):
                if name not in groups:
                    raise TestCaseError("unknown client group: %s" % name)
                members = tb.select_clients(clients, ",".join(groups[name]))
                args.group_ports[name] = [c["port"] for c in members if c["port"] in self.ports]
            args.group_of = {}
            for name, ports in args.group_ports.items():
                for port in ports:
                    args.group_of.setdefault(port, name)
        # run_rounds deletes each round's CXs when asked to: none is left behind
        args.post_cleanup_cx = not self.args.keep_traffic
        steps = [float(value) for value in str(getattr(args, "atten_steps", None) or "").split(",")
                 if value.strip()] or [None]
        if getattr(self.args, "atten_continuous", False):
            self.results, self.summary = tb.run_round(self.lf, args, args.tests, self.ports,
                                                      self.os_of, self.csv_file, attenuation_steps=steps)
            self.rounds_done.extend("atten %g dB" % db for db in steps)
            return
        before = tb.attenuation_snapshot(self.lf, args.atten) if steps[0] is not None else None
        target = ",".join(before) if before else None
        try:
            for number, db in enumerate(steps, 1):
                csv_file = self.csv_file
                if db is not None:
                    tb.set_attenuation(self.lf, target, db, args.atten_settle)
                    csv_file = "%s_atten%gdB.csv" % (os.path.splitext(self.csv_file)[0], db)
                    logger.info("attenuation step %g dB (%d of %d) -> %s", db, number, len(steps), csv_file)
                results, summary = tb.run_rounds(self.lf, args, self.ports, self.os_of, csv_file)
                for name, passed in results.items():
                    self.results[(db, name) if db is not None else name] = passed
                for row in summary:
                    if db is not None:
                        row = dict(row, atten_db=db)
                    self.summary.append(row)
                # run_rounds writes the combined summary of a series itself
                self.rounds_done.append("suite" if db is None else "atten %g dB" % db)
        finally:
            if before:
                tb.restore_attenuation(self.lf, target, before)


# ---- robot: the traffic while the robot drives the clients round its waypoints ----

class RobotRoam(ClientTestCase):
    """Traffic while a robot carries the clients from waypoint to waypoint (toolbox `roam robot`).

    The robot (--robot_ip, Reeman API) must have > 20 %% battery and know every --waypoints name (or x:y[:theta]
    in metres / degrees). One cycle goes from the first waypoint round the list and back to it; --cycles repeats
    it; --dwell seconds at each, --time_to_reach seconds per leg. Every second the clients' AP (BSSID), signal and
    received rate are recorded with the robot's position; a BSSID change is a roam. The run always ends on the
    charging dock (--dock), also after an error. Existing clients only (the ones riding the robot): --num is
    refused.
    """

    NAME = "robot_roam"
    SUMMARY = "traffic while the robot drives the clients round its waypoints, ending on the dock"
    STEPS = ["check_inputs", "connect", "drive", "report"]

    def __init__(self, args):
        ClientTestCase.__init__(self, args)
        self.roam_code = None

    @classmethod
    def add_args(cls, parser):
        cls.add_client_args(parser)
        g = parser.add_argument_group("robot")
        g.add_argument("--robot_ip", required=True, help="the robot's IP (Reeman API)")
        g.add_argument("--waypoints", required=True,
                       help="waypoint names the robot knows and / or x:y[:theta], e.g. 1,2,3")
        g.add_argument("--cycles", type=int, default=1, help="times round the waypoints (default 1)")
        g.add_argument("--dwell", type=float, default=15, help="seconds at each waypoint (default 15)")
        g.add_argument("--time_to_reach", type=int, default=90, help="seconds allowed per leg (default 90)")
        g.add_argument("--dock", default="DockingStation", help="charging dock the run ends on")
        g.add_argument("--settle", default="10s", help="wait at the start position before traffic (default 10s)")
        g.add_argument("--max_roam_time", type=float, default=5, help="a slower roam fails, s (default 5)")
        g.add_argument("--min_roams", type=int, help="roams each client must make (default 0)")
        g.add_argument("--rotations", default="",
                       help="headings in degrees to turn to at every waypoint, --dwell s at each, e.g. 0,90,180,270")
        g = parser.add_argument_group("traffic during the drive")
        g.add_argument("--tests", default="udp", help="suites during the drive, e.g. udp or tcp,ping (default udp)")
        g.add_argument("--upstream", required=True, help="LANforge wired port on the DUT's network")
        g.add_argument("--download", default="2M", help="rate to each client (default 2M)")
        g.add_argument("--upload", default="0", help="rate from each client (default 0)")
        g.add_argument("--execution", choices=("parallel", "series"), default="parallel",
                       help="parallel (default): one drive with every suite; series: one drive per suite")
        g.add_argument("--pass_pct", type=float, default=80, help="PASS threshold, %% (default 80)")
        return parser

    def variant(self):
        return self.args.tests.replace(",", "-")

    def toolbox_command(self):
        argv = ["roam", "robot", "--robot_ip", self.args.robot_ip, "--waypoints", self.args.waypoints,
                "--cycles", str(self.args.cycles), "--dwell", str(self.args.dwell),
                "--max_wait_time", str(self.args.time_to_reach), "--dock", self.args.dock,
                "--settle", self.args.settle, "--max_roam_time", str(self.args.max_roam_time),
                "--tests", self.args.tests, "--upstream", self.args.upstream,
                "--download", self.args.download, "--upload", self.args.upload,
                "--execution", self.args.execution, "--pass_pct", str(self.args.pass_pct)] + self.client_argv()
        if self.args.min_roams is not None:
            argv += ["--min_roams", str(self.args.min_roams)]
        if self.args.rotations:
            argv += ["--rotations", self.args.rotations]
        return argv

    def toolbox_argv(self):
        return self.toolbox_command()[2:]

    def describe(self):
        return ["Robot     : %s, waypoints %s x%d, %g s at each, %d s per leg, ends on %s"
                % (self.args.robot_ip, self.args.waypoints, self.args.cycles, self.args.dwell,
                   self.args.time_to_reach, self.args.dock),
                "Traffic   : %s during the drive, download %s, upload %s, upstream %s"
                % (self.args.tests, self.args.download, self.args.upload, self.args.upstream)]

    # ---- steps ----

    def check_inputs(self):
        self.check_clients()
        if self.new_station_count():
            raise TestCaseError("the robot carries the clients it tests: use existing ones (drop --num)")

    def drive(self):
        """The toolbox's robot roam: clients, traffic, the drive, roams, PASS/FAIL; always ends on the dock."""
        args = self.toolbox_args
        args.post_cleanup_cx = not self.args.keep_traffic
        self.roam_code = tb.scenario_roam(self.lf, args)
        self.results["robot_roam"] = self.roam_code == 0

    def dry_run(self):
        """The flow, the clients and the robot's waypoints; moves nothing."""
        code = ClientTestCase.dry_run(self)
        print("Note      : the robot really drives; clear its path. It checks battery and waypoints first.")
        return code


# ---- attenuators: the traffic while attenuation moves the clients from AP to AP ----

class AttenRoam(ClientTestCase):
    """Traffic while attenuators move the clients from one AP (hop) to the next (toolbox `roam attenuators`).

    Every hop is an AP (or place) behind its own attenuator modules (--hop NAME=ATTENUATORS[:MODULES], repeat).
    The hop being roamed to steps down to --min dB, every other hop up to --max dB, --step_db at a time,
    --step_time seconds apart; --dwell seconds after each leg. Every second the clients' AP (BSSID), signal and
    received rate are recorded; a BSSID change is a roam, and one slower than --max_roam_time fails. The
    attenuators go back to their starting levels at the end, also after an error.
    """

    NAME = "atten_roam"
    SUMMARY = "traffic while attenuators move the clients from AP to AP, roams timed"
    STEPS = ["check_inputs", "connect", "sweep", "report"]

    def __init__(self, args):
        ClientTestCase.__init__(self, args)
        self.roam_code = None

    @classmethod
    def add_args(cls, parser):
        cls.add_client_args(parser)
        g = parser.add_argument_group("attenuators")
        g.add_argument("--hop", action="append", required=True,
                       help="hop = attenuators[:modules] (repeat), modules 0-based N, N-M, N+M (none = all), e.g. "
                            "--hop 'ap1=1.1.3253:0-1' --hop 'ap2=1.1.3264'")
        g.add_argument("--roam_path", help="hops to roam to in turn, first = start (default every hop and back)")
        g.add_argument("--cycles", type=int, default=1, help="times round the roam path (default 1)")
        g.add_argument("--min", type=float, help="dB for the hop roamed to (default the attenuator minimum)")
        g.add_argument("--max", type=float, help="dB for every other hop (default the attenuator maximum)")
        g.add_argument("--step_db", type=float, default=5, help="dB change per step (default 5)")
        g.add_argument("--step_time", type=float, default=1, help="seconds between steps (default 1)")
        g.add_argument("--dwell", type=float, default=15, help="seconds after each leg (default 15)")
        g.add_argument("--settle", default="10s", help="wait at the start hop before traffic (default 10s)")
        g.add_argument("--max_roam_time", type=float, default=5, help="a slower roam fails, s (default 5)")
        g.add_argument("--min_roams", type=int, help="roams each client must make (default: legs of the path)")
        g = parser.add_argument_group("traffic during the roam")
        g.add_argument("--tests", default="udp", help="suites during the roam, e.g. udp or tcp,ping (default udp)")
        g.add_argument("--upstream", required=True, help="LANforge wired port on the DUT's network")
        g.add_argument("--download", default="2M", help="rate to each client (default 2M)")
        g.add_argument("--upload", default="0", help="rate from each client (default 0)")
        g.add_argument("--execution", choices=("parallel", "series"), default="parallel",
                       help="parallel (default): one sweep with every suite; series: one sweep per suite")
        g.add_argument("--pass_pct", type=float, default=80, help="PASS threshold, %% (default 80)")
        return parser

    def variant(self):
        return self.args.tests.replace(",", "-")

    def toolbox_command(self):
        argv = ["roam", "attenuators"]
        for hop in self.args.hop:
            argv += ["--hop", hop]
        for name, option in (("roam_path", "--roam_path"), ("min", "--min_db"), ("max", "--max_db")):
            value = getattr(self.args, name)
            if value is not None:
                argv += [option, str(value)]
        argv += ["--cycles", str(self.args.cycles), "--step_db", str(self.args.step_db),
                 "--step_time", str(self.args.step_time), "--dwell", str(self.args.dwell),
                 "--settle", self.args.settle, "--max_roam_time", str(self.args.max_roam_time),
                 "--tests", self.args.tests, "--upstream", self.args.upstream,
                 "--download", self.args.download, "--upload", self.args.upload,
                 "--execution", self.args.execution, "--pass_pct", str(self.args.pass_pct)] + self.client_argv()
        if self.args.min_roams is not None:
            argv += ["--min_roams", str(self.args.min_roams)]
        return argv

    def toolbox_argv(self):
        return self.toolbox_command()[2:]

    def describe(self):
        return ["Hops      : %s, path %s x%d, %s-%s dB in %g dB steps every %g s, %g s after each leg"
                % ("; ".join(self.args.hop), self.args.roam_path or "every hop and back", self.args.cycles,
                   "min" if self.args.min is None else "%g" % self.args.min,
                   "max" if self.args.max is None else "%g" % self.args.max, self.args.step_db,
                   self.args.step_time, self.args.dwell),
                "Traffic   : %s during the roam, download %s, upload %s, upstream %s"
                % (self.args.tests, self.args.download, self.args.upload, self.args.upstream)]

    # ---- steps ----

    def check_inputs(self):
        self.check_clients()
        if "port_reset" in tb.split_commas(self.args.tests):
            raise TestCaseError("port_reset does not run while roaming: the roam drops the clients itself")

    def sweep(self):
        """The toolbox's attenuator roam: clients, traffic, the sweep, roams, PASS/FAIL; levels restored."""
        args = self.toolbox_args
        args.post_cleanup_cx = not self.args.keep_traffic
        self.roam_code = tb.scenario_roam(self.lf, args)
        self.results["atten_roam"] = self.roam_code == 0


# ---- the test cases this file offers: name -> class ----

TESTCASES = {
    WifiCapacity.NAME: WifiCapacity,
    PortReset.NAME: PortReset,
    Suite.NAME: Suite,
    RobotRoam.NAME: RobotRoam,
    AttenRoam.NAME: AttenRoam,
}


# ---- command line ----

def build_parser():
    parser = argparse.ArgumentParser(prog="lf_testcases.py", description="Test cases as flows over the toolbox",
                                     formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    parser.add_argument("--mgr", default="localhost", help="LANforge manager IP/hostname (GUI JSON API)")
    parser.add_argument("--mgr_port", type=int, default=8080, help="LANforge JSON API port")
    parser.add_argument("--log_level", default="info", help="debug | info | warning | error")
    parser.add_argument("--debug", dest="log_level", action="store_const", const="debug",
                        help="shorthand for --log_level debug")
    parser.add_argument("--workers", default="auto", help="LANforge requests at the same time (default auto)")
    sub = parser.add_subparsers(dest="testcase", required=True)
    sub.add_parser("list", help="every test case and its flow")
    for name, case in TESTCASES.items():
        p = sub.add_parser(name, help=case.SUMMARY, description=case.__doc__,
                           formatter_class=argparse.RawDescriptionHelpFormatter)
        case.add_args(p)
        g = p.add_argument_group("run")
        g.add_argument("--dry_run", action="store_true",
                       help="show the flow and the clients it would use; change nothing")
        g.add_argument("--keep_stations", action="store_true",
                       help="keep the virtual stations this test case created (default: deleted at the end)")
        g.add_argument("--keep_traffic", action="store_true",
                       help="keep the CXs / endpoints after each round (default: deleted)")
        g.add_argument("--measure_only", action="store_true",
                       help="exit 0 whenever results were produced, whatever the clients scored")
        g.add_argument("--csv", help="main CSV path (default: a new dated folder in l3_l4_toolbox_results)")
    return parser


def list_testcases():
    for name, case in TESTCASES.items():
        print("%-16s %s" % (name, case.SUMMARY))
        print("%-16s flow: %s -> clean-up" % ("", " -> ".join(case.STEPS)))
    return 0


def stop_on_sigterm():
    """SIGTERM ends a run like Ctrl+C: the step stops and clean-up still runs.

    A caller that stops a run at its time limit (the lab chatbot sends SIGTERM, then SIGKILL 10 s later) used to
    end Python on the spot, and the run's traffic stayed on the LANforge, still running.
    """
    import signal

    def stop(signum, frame):
        raise KeyboardInterrupt("stopped by SIGTERM")

    try:
        signal.signal(signal.SIGTERM, stop)
    except ValueError:  # not the main thread (e.g. called from another script's worker): leave it alone
        pass


def main(argv=None):
    stop_on_sigterm()
    args = build_parser().parse_args(argv)
    tb.lf_logger_config.lf_logger_config().set_level(level=args.log_level)
    tb.filter_runtime_lanforge_errors(enabled=args.log_level.lower() != "debug")
    if args.testcase == "list":
        return list_testcases()
    case = TESTCASES[args.testcase](args)
    try:
        if args.dry_run:
            return case.dry_run()
        return case.run()
    except TestCaseError as exc:
        logger.error("%s: %s", args.testcase, exc)
        print("Test case failed: %s" % exc, flush=True)
        return 2
    except KeyboardInterrupt as exc:
        # run()'s finally has already cleaned up and said where the results are
        print("Test case failed: stopped before it finished (%s)" % (exc or "Ctrl+C"), flush=True)
        return 3


# ---- Python function-call examples ----
# Copy the sections you need into a script in the codex_toolbox folder.
#
# import lf_testcases as tc
#
# Run a test case exactly as its command line would (returns the exit code):
# code = tc.main(["--mgr", "10.28.3.53", "wifi_capacity", "--clients", "virtual",
#                 "--upstream", "1.1.eth3", "--traffic", "tcp", "--duration", "30s"])
# code = tc.main(["--mgr", "10.28.3.53", "port_reset", "--clients", "virtual", "--resets", "3"])
#
# Or build it and keep the results afterwards:
# args = tc.build_parser().parse_args(["--mgr", "10.28.3.53", "wifi_capacity", "--clients", "mixed",
#                                      "--upstream", "1.1.eth3", "--duration", "1m"])
# case = tc.WifiCapacity(args)
# code = case.run()
# print(case.results)       # {endpoint: passed}
# print(case.csv_file)      # main CSV; report.html is in its folder
#
# A changed flow: a subclass with its own steps, e.g. UDP only and no report.
# class WifiCapacityQuick(tc.WifiCapacity):
#     NAME = "wifi_capacity_quick"
#     STEPS = ["check_inputs", "connect", "select_clients", "run_rounds"]
# tc.TESTCASES[WifiCapacityQuick.NAME] = WifiCapacityQuick


if __name__ == "__main__":
    sys.exit(main())
