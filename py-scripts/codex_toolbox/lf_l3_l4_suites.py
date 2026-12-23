#!/usr/bin/env python3
"""
NAME: lf_l3_l4_suites.py

PURPOSE:
    The L3/L4 toolbox as Python calls, for any other script. Every call runs the same code as the toolbox's own
    command line, with the same options, defaults and checks, and returns results instead of an exit code.

      suites      one function per suite (http, ftp, browser, video, tcp, udp, tcp6, udp6, qos, mcast, ping,
                  generic, port_reset) and run() for any mix: clients -> traffic -> PASS/FAIL -> cleanup -> reports
                  (lf_l3_l4_toolbox.py suite)
      roaming     roam_robot(), roam_attenuators(): the suites while a robot drives the clients round its waypoints,
                  or attenuators move them hop to hop (lf_l3_l4_toolbox.py roam robot | attenuators)
      clients     clients(), radios(): what the LANforge has, as data; create_stations(), connect() (real and
                  virtual clients onto a network, or each group on its profile), disconnect(), delete()
                  (lf_create_station.py)
      groups      groups(), profiles(), dut(): list / define / save groups of clients and their network profiles
                  (lf_create_station.py groups | profiles | dut); any suite or roam takes them too: group=[...],
                  profile=[...], group_name=, profile_name=

    Keyword options are the command's own options without the dashes (lf_l3_l4_toolbox.py suite -h, roam robot -h,
    lf_create_station.py connect -h ...), checked against that command's parser:
        True / False     a flag on / off            connect=True                    -> --connect
        a list           repeated for a repeatable  group=["g1=1.1.sta0000", "g2=android"]
                         option, else a comma list  -> --group g1=... --group g2=... ;  tos=["VO", "VI"] -> --tos VO,VI
        a dict           per-suite settings         l3={"tcp": {"multiconn": 4}}    -> --l3 "tcp multiconn=4"
        anything else    its value                  upload="2M"                     -> --upload 2M
    log_level / workers go before the command, as on the command line. An option the command does not have raises
    ValueError naming the ones it has.

EXAMPLES:
    import lf_l3_l4_suites as lf

    res = lf.http("192.168.245.117", "1.11.wlan0,1.1.sta0000", upstream="1.1.eth2", duration="60s")
    res["passed"], res["endpoints"]          # True / {"11_wlan0_http_l4": True, ...}
    res["summary"], res["folder"], res["reports"]

    lf.run(["tcp", "ping"], mgr, "all", upstream="1.1.eth2", duration="2m", execution="series",
           l3={"tcp": {"multiconn": 4}})
    lf.run("http,ftp", mgr, "", upstream="1.1.eth2", group=["g1=1.11.wlan0,+4@1.1"], group_name="g1",
           profile=["lab ssid=Lab security=wpa2 passwd=secret"], profile_name="lab")   # a group on its profile

    lf.roam_robot(mgr, "10.28.3.238", ["1", "2"], tests="ftp,ping", clients="all", upstream="1.1.eth2", dwell=60)
    lf.roam_attenuators(mgr, ["hop1=1.1.3253:0-1", "hop2=1.1.3264:2-3"], tests="udp", clients="1.1.sta0000",
                        upstream="1.1.eth2", cycles=2)

    lf.clients(mgr, "real")                  # [{"kind": "real", "os": "Android", "port": "1.11.wlan0", ...}, ...]
    lf.radios(mgr)                           # [{"radio": "1.1.wiphy0", "max": 64, "free": 60, ...}, ...]
    lf.create_stations(mgr, num=4, radio="1.1.wiphy0", ssid="Lab", security="wpa2", passwd="secret")
    lf.connect(mgr, "android,1.1.sta0000", ssid="Lab", security="wpa2", passwd="secret")
    lf.connect(mgr, group_name="g1,g2", profile_name="lab,lab5", yes=True)
    lf.groups(mgr, group=["g1=android"], save=True);  lf.profiles(mgr);  lf.dut(mgr, list=True)
    lf.delete(mgr, "1.1.sta0000,1.1.sta0001", cx=True)

    python3 lf_l3_l4_suites.py --list        # the suites, by layer

COPYRIGHT:
    Copyright (C) 2020-2026 Candela Technologies Inc
    License: Free to distribute and modify. LANforge systems must be licensed.
"""
import argparse
import csv
import glob
import logging
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))  # the toolbox scripts import each other by name
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import lf_l3_l4_toolbox as tb  # noqa: E402  (after the path: it sets up lanforge-scripts' own imports)

cs = tb.lf_create_station
logger = logging.getLogger(__name__)

GLOBAL_OPTIONS = ("log_level", "debug", "workers")  # given before the command on both command lines


# ---- keyword options -> the command line, checked against the command's own parser ----

def _subparser(parser, path):
    """The (sub)parser of a command path, e.g. ["roam", "robot"]."""
    for name in path:
        sub = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
        parser = sub.choices[name]
    return parser


def _options(parser):
    """{name: action} of a parser's options, by every spelling without dashes and by dest."""
    out = {}
    for a in parser._actions:
        for o in a.option_strings:
            out[o.lstrip("-")] = a
        if a.option_strings:
            out.setdefault(a.dest, a)
    return out


def option_argv(parser, options, label):
    """Keyword options -> the argv of one (sub)parser, checked against that parser's options. `label` names the
    command in the error, e.g. "lf_l3_l4_toolbox.py workflow run"."""
    known, argv = _options(parser), []
    for key, value in options.items():
        action = known.get(key)
        if action is None:
            raise ValueError("%s has no option --%s; it has: %s" % (label, key, ", ".join(sorted(
                {o for a in known.values() for o in a.option_strings if o.startswith("--")}))))
        opt = "--" + key if "--" + key in action.option_strings else action.option_strings[0]  # as the caller named it
        if value is None or value is False:
            continue
        if value is True or isinstance(action, (argparse._StoreTrueAction, argparse._StoreConstAction)):
            argv.append(opt)
            continue
        if isinstance(value, dict):  # --l3 / --l4 / --gen: one "SUITE key=value ..." per suite
            value = [" ".join([suite] + ["%s=%s" % (k, ",".join(map(str, v)) if isinstance(v, (list, tuple)) else v)
                                         for k, v in settings.items()]) for suite, settings in value.items()]
        if isinstance(value, (list, tuple)) and isinstance(action, argparse._AppendAction):
            for v in value:
                argv += [opt, str(v)]
        else:
            argv += [opt, ",".join(map(str, value)) if isinstance(value, (list, tuple)) else str(value)]
    return argv


def command_line(script, path, mgr, mgr_port=8080, positional=(), **options):
    """The command line of `script` ("toolbox" | "stations") for a command path and keyword options."""
    parser = (tb if script == "toolbox" else cs).build_parser()
    label = "%s %s" % ("lf_l3_l4_toolbox.py" if script == "toolbox" else "lf_create_station.py", " ".join(path))
    top = {k: v for k, v in options.items() if k in GLOBAL_OPTIONS}
    cmd = {k: v for k, v in options.items() if k not in GLOBAL_OPTIONS}
    head = ["--mgr", str(mgr), "--mgr_port", str(mgr_port)] + option_argv(parser, top, label)
    tail = list(path) + [str(p) for p in positional if p]
    return head + tail + option_argv(_subparser(parser, path), cmd, label)


def argv_for(names, mgr, clients="all", upstream=None, duration="60s", mgr_port=8080, **options):
    """The toolbox command line of a suite run (what `lf_l3_l4_toolbox.py suite ...` is given)."""
    names = [names] if isinstance(names, str) else list(names)
    return command_line("toolbox", ["suite"], mgr, mgr_port, [",".join(names)],
                        **_run_options(clients, upstream, duration, options))


def _run_options(clients, upstream, duration, options):
    base = {"device_list": clients if isinstance(clients, str) else ",".join(clients or [])}
    base.update(upstream=upstream, duration=duration)
    return dict({k: v for k, v in base.items() if v}, **options)


# ---- running a command ----

def read_summary(folder):
    """Every <stem>_summary.csv row of a run folder (not the roam summary); several with --atten_steps."""
    rows = []
    for path in sorted(glob.glob(os.path.join(folder, "*_summary.csv"))):
        if not path.endswith("_roam_summary.csv"):
            rows += _rows(path)
    return rows


def _rows(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def _execute(script, argv):
    """Parse + run one command of a script as its main() would; (args, exit code, error text). The run's own log file
    handler is removed afterwards, and the log level lifted to INFO while it runs (the report reads its log)."""
    try:
        args = (tb if script == "toolbox" else cs).parse_args(argv)
    except SystemExit as e:  # argparse already printed the usage line saying what is wrong
        raise ValueError("refused: %s" % " ".join(argv)) from e
    root = logging.getLogger()
    level, handlers = root.level, list(root.handlers)
    if root.getEffectiveLevel() > logging.INFO:
        root.setLevel(logging.INFO)
    code, error = 1, None
    try:
        if script == "toolbox" and args.cmd in ("workflow", "scenario"):  # own folder, checkpoint and log
            import toolbox_scenario
            run = toolbox_scenario.run_workflow if args.cmd == "workflow" else toolbox_scenario.run_scenario
            code = run(tb, args)
        elif script == "toolbox":
            tb.setup(args, argv)
            code = tb.execute(args) or 0
        else:
            code = cs.execute(args) or 0
    except SystemExit as e:  # the command stopping a run it cannot do (no client matches, nothing created ...)
        code, error = (e.code, None) if isinstance(e.code, int) else (1, str(e.code))
    finally:
        root.setLevel(level)
        for h in root.handlers[:]:  # this run's log file only: the next run writes its own
            if h not in handlers:
                root.removeHandler(h)
                h.close()
    return args, code, error


def _results(args, code, error, argv):
    """A suite / roam run's results from its folder."""
    folder = os.path.dirname(os.path.abspath(args.csv)) if getattr(args, "csv", None) else None
    summary = read_summary(folder) if folder else []
    endpoints = {r["endpoint"]: r["result"] == "PASS" for r in summary if r.get("level") == "endpoint"}
    verdicts = list(endpoints.values())
    for row in summary:
        if row.get("level") == "client" and row.get("test") == tb.PortReset.NAME:
            verdicts.append(row.get("result") == "PASS")
    out = {"passed": code == 0 and bool(verdicts) and all(verdicts), "exit": code, "error": error,
           "endpoints": endpoints, "summary": summary, "folder": folder,
           "reports": sorted(glob.glob(os.path.join(folder, "*.html"))) if folder else [], "argv": argv}
    for name in ("roam_summary", "roams", "positions"):  # roaming runs: per client, every roam, per robot position
        found = sorted(glob.glob(os.path.join(folder, "*_%s.csv" % name))) if folder else []
        if found:
            out[name] = _rows(found[0])
    return out


def toolbox(path, mgr, positional=(), mgr_port=8080, **options):
    """Any lf_l3_l4_toolbox.py command, e.g. toolbox(["roam", "robot"], mgr, robot_ip=..., ...): its results (suite /
    run / roam) or {"exit", "error", "argv"}."""
    path = [path] if isinstance(path, str) else list(path)
    argv = command_line("toolbox", path, mgr, mgr_port, positional, **options)
    args, code, error = _execute("toolbox", argv)
    if path[0] in ("suite", "run", "roam"):
        return _results(args, code, error, argv)
    return {"exit": code, "error": error, "argv": argv}


def stations(cmd, mgr, mgr_port=8080, **options):
    """Any lf_create_station.py command (create, connect, disconnect, delete, groups, profiles, dut): {"exit",
    "error", "argv"}; "exit" 0 = every client ended where it was meant to be."""
    argv = command_line("stations", [cmd], mgr, mgr_port, **options)
    _, code, error = _execute("stations", argv)
    return {"exit": code, "error": error, "argv": argv}


# ---- suites ----

def suites():
    """{suite: layer} of every suite the toolbox runs: l4 / l3 / gen, and port_reset (no endpoints)."""
    return dict({t: kind for kind, layer in tb.LAYERS.items() for t in layer.TESTS}, **{tb.PortReset.NAME: "reset"})


def run(names, mgr, clients="all", upstream=None, duration="60s", mgr_port=8080, **options):
    """Run suites (one name, a comma list or a list) on `clients` as `lf_l3_l4_toolbox.py suite` does.

        Args: names (http, ftp, ... or 'http,tcp'), mgr (LANforge), clients (device_list: all | virtual | real |
        OS | SSID | resource | ports, comma list), upstream (wired port, e.g. 1.1.eth2), duration ('60s', '5m'),
        mgr_port (8080).
        Returns {"passed": bool, "exit": 0 | 1, "error": text or None, "endpoints": {endpoint: passed},
        "summary": [summary rows], "folder": results folder, "reports": [report paths], "argv": [command line]};
        a run that cannot start (no client matches, nothing created) returns passed False with the error.

        Options (keyword = the `suite` option without dashes):
        general:
            no_report= (True)            skip the reports written by default at the end of the run
                (lf_l3_l4_report.reports: report.html, + the floor-plan report after a robot roam)
            num= (default 0)             total new virtual stations, or max to fill every currently free slot
            radio= (default auto)        auto (default: dynamically use all radios by free capacity), resources (1.2),
                or exact radios (1.1.wiphy0)
            prefix= (default sta)        station name prefix (default sta) -> <prefix>NNNN
            start= (default auto)        station numbering (default auto: choose the first unused number); or a lowest
                number
            mode= (default 0)            add_sta mode: 0 auto, 1 a, 2 b, 3 g, 5 abgn, 8 abgnAC, 12 abgnAX, 13 bgnAX ...
            yes= (True)                  accept the radio plan automatically (default)
            confirm= (True)              ask before accepting the radio plan
            ssid=                        network name (case-sensitive)
            security= (open|owe|owe_advanced|psk|psk2|psk3|...) same value for every client kind; *_enterprise uses the
                options below
            passwd= (default [BLANK])    passphrase (personal) or EAP password (enterprise)
            bssid=                       join only this AP radio (BSSID, e.g. the DUT's 5 GHz radio); default any AP of
                --ssid. Android cannot lock it: checked after connect
            bgscan=                      background scan while connected, for virtual stations and Linux laptops
                (wpa_supplicant bgscan): default "learn:30:-65:300" = scan every 30 s below -65 dBm, every 300 s above
                (learn also remembers the channels it saw), so clients roam / band-steer on their own; also e.g. ...
            server_ip=                   LANforge IP the Android WE-CAN app reports to, reachable from the phones'
                network (default: the --upstream port's IP, else --mgr)
            group_tests= ([...])         tests of one --group_name group (repeat), e.g. g5=http,ftp g2=tcp,udp; a group
                without it runs the common tests. Parallel = all at once, series = one test at a time on its groups
            interval= (default 1)        seconds between samples
            multithread= (True)          poll WiFi messages on their own thread alongside Layer 3, Layer 4, Generic, and
                Port Manager
            csv=                         optional output file name. When omitted, the name is generated from the command
                and selected suites inside the dated result folder. A path with a directory is used as given
            detailed_csv= (True)         write the combined CSV plus data split by test suite (<csv
                stem>_by_test/<suite>.csv: that suite's API fields + Port Manager) and by client (<csv
                stem>_by_client/<client>.csv: every API merged); enabled by default
            no_detailed_csv= (True)      write only the combined CSV
            no_probe= (True)             skip extended probe_port stats (they are not collected for now: the code is
                commented out in Monitor.sample)
            no_wifi_msgs= (True)         do not collect WiFi messages (default: every supplicant / driver message of the
                run's clients, GET /wifi-msgs, once into <csv stem>_wifi_msgs.csv, for debugging)
            no_extended_stats= (True)    do not collect the extended Port Manager stats (default: GET /wifi-stats/all/
                bandwidth / MCS / NSS / A-MPDU counters and GET /mlo/all MLO links of the run's clients every sample
                into <csv stem>_wifi_stats.csv / _mlo.csv, charted in the report when there is data)
            flush= (default 60)          seconds between CSV writes; memory is freed after each (0 = write only at the
                end)
            pass_pct= (default 80)       PASS threshold. L4 requires transferred bytes and checks the URL success
                percentage when counted, plus any explicit min_rate. L3 compares received bps with the rate set or the
                multicast sender rate. Generic commands can use the percentage of running samples.
            connect= (True)              also move the --device_list clients onto --ssid first (default: test them as
                they are)
            pre_cleanup= (True)          before the run: delete every CX / endpoint on the LANforge (L3, L4, Generic)
                and every virtual station except the --device_list clients this run uses. With --device_list real --num
                max, this rebuilds all virtual stations and leaves real clients untouched. Default: no cleanup
            post_cleanup_cx= (True)      after the run: delete the run's CXs / endpoints
            post_cleanup_all= (True)     after the run: delete the run's CXs, every virtual client it used and the real
                clients' WiFi profiles (Android: forget networks + WiFi off; laptops: WiFi port down). Default: no
                cleanup
            execution= (parallel|series) parallel = all tests at the same time; series = one test after another (given
                order), each for --duration, own CSV <csv>_<test>.csv + one combined _summary.csv
        enterprise / advanced:
            eap_method=                  EAP method: TTLS | PEAP | TLS | ... (EAP- prefix optional)
            eap_identity=                EAP identity / user name
            key_mgmt=                    key management, e.g. WPA-EAP, WPA-EAP-SHA256, SAE, FT-EAP
            pairwise=                    pairwise (and group) cipher, e.g. CCMP, GCMP-256
            anonymous_identity=          outer anonymous identity (TTLS/PEAP)
            phase1=                      phase1 (outer) options, e.g. peapver=0
            phase2=                      phase2 (inner) auth, e.g. auth=MSCHAPV2
            ca_cert=                     CA certificate path on the client
            private_key=                 private key path on the client (TLS)
            client_cert=                 client certificate path on the client (TLS)
            pk_passwd=                   private key password (TLS)
            pac_file=                    PAC file path (EAP-FAST)
            ieee80211w= (default 1)      0 disabled, 1 optional, 2 required
            ieee80211u= (True)           enable 802.11u (Interworking)
            enable_pkc= (True)           enable PMKSA / opportunistic key caching
            bss_transition= (True)       enable BSS transition (802.11v)
            power_save= (True)           enable power save
            disable_ofdma= (True)        disable OFDMA
            roam_ft_ds= (True)           roam with FT over DS (802.11r)
        groups and profiles:
            group_file=                  groups CSV: one column per group, one member per cell (DeviceConfig's
                --file_name works, name with or without .csv); default toolbox/toolbox_groups.csv
            profile_file=                profiles CSV: one row per profile, columns
                profile,ssid,security,passwd,bssid,mode,... (DeviceConfig's py-scripts/profile.csv works); default
                toolbox/toolbox_profiles.csv
            group= ([...])               define a group here (repeat): members = any --device_list items,
                +N[@radio|resource] = N new virtual stations, e.g. 'g5=1.1.sta0000,android,+4@1.2'
            profile= ([...])             define a profile here (repeat): ssid= security= passwd= bssid= mode= and any
                enterprise option, e.g. "dut5g ssid=lab security=wpa2 passwd=secret bssid=2e:b7:7c:e1:bc:4b"
            group_name=                  groups to use, comma list, e.g. g5,g2
            profile_name=                profile of each --group_name group, same order (one = every group; none = the
                groups' clients are used as they are)
            use_bssid=                   also use the profile's / DUT's BSSID: lock the clients to that AP radio and
                check it after connecting; alone = every group, or a comma list of groups. Default: the BSSID is stored
                but not used (clients join any AP of the SSID)
        port reset:
            reset_count= (default 5)     resets per client (default 5)
            reset_interval= (default 10) seconds to wait before each reset (default 10)
            reset_timeout= (default 60)  seconds a client has to come back up with an IP after a reset (default 60)
            reset_clients=               reset only these of the port_reset clients (--device_list words: virtual,
                android, 1.1.sta0000, ...); default all of them
        layer 4 (http, ftp, browser, video, any curl proto):
            url=                         raw L4 url, e.g. 'dl http://host/ /dev/null'
            proto= (default http)        create/run: http|https|ftp|sftp|scp|tftp|smtp ... or an L3 / multicast test:
                tcp|udp|tcp6|udp6|qos|mcast
            dir= (dl|ul)                 dl = download to client, ul = upload
            path=                        every L4 suite: path on the server (suite default: / , ftp /ftp_test.txt)
            dest=                        local file (default /dev/null)
            ftp_user= (default lanforge) FTP/SSH user on the LANforge serving the file
            ftp_passwd= (default lanforge) FTP/SSH password
            file_size=                   ftp: recreate the download file at this size, e.g. 10MB (default: keep it, or
                create a 2MB one if it is missing)
            url_rate= (default 600)      URLs per 10 minutes
            max_speed= (default 0)       bps, 0 = unlimited
            browser_url= (default www.google.com) browser: site the app opens
            video_url= (default https://test-streams.mux.dev/x36xhzz/x36xhzz.m3u8) video: stream the app plays
            media_source= (dash|smooth_streaming|hls|...) video
            media_quality= (4k|8k|1080p|720p|360p) video
            l4= ([...])                  settings of one L4 suite only (repeat per suite; wins over the common options):
                keys proto, url, dir, path, url_rate, max_speed, min_rate, timeout, ip_addr, user_agent,
                dns_cache_timeout, proxy_server, proxy_port, proxy_userpwd, proxy_auth_type, http_auth_type, ...
        layer 3:
            upload= (default 1M)         side A rate, e.g. 2M; MIN-MAX = bursty, 0 = none
            download= (default 1M)       side B rate, e.g. 10M; MIN-MAX = bursty, 0 = none
            load_mode= (per_client|intended|per_cx) per_client = --upload/--download are each client's total per test,
                split over its CXs (ToS x --cx_cnt) and TCP connections (as WiFi Capacity); intended = totals for all
                clients; per_cx = every CX connection runs at the full rate
            upload_pdu= (default -1)     side A payload bytes, -1 = MTU; MIN-MAX = random size
            download_pdu= (default -1)   side B payload bytes (multicast sender too)
            multicon=                    every L3 suite: TCP connections per endpoint (suite default: 10 for tcp / tcp6,
                as WiFi Capacity; UDP runs 1)
            cx_cnt=                      every L3 suite: CXs per client per ToS value, multi-endpoint (suite default 1)
            tos=                         CX suites (tcp, udp, tcp6, udp6, qos): BE | BK | VI | VO | Voice | Video |
                number; comma list = one CX per value, e.g. --tos VO,VI,BE,BK. Suite default: none, qos = VO,VI,BE,BK
            multicast_tos=               mcast: ToS of the multicast sender and receivers, e.g. VI (first value of a
                list; default VO)
            l3= ([...])                  settings of one L3 suite only (repeat per suite; wins over the common options
                above): keys proto, tos, multiconn, multiendp, upload, download, payload_pattern, use_checksum, ttl,
                send_bad_crc_per_million, e.g. --l3 "tcp tos=VO multiconn=4 multiendp=10" --l3 "qos tos=VO,VI,BE,BK" ...
            ip_port=                     side A port, -1 = any (default; 0 for tcp with --multicon > 1)
            mcast_group= (default 224.9.9.9) multicast group
            mcast_port= (default 9999)   multicast destination port
            mcast_rate= (default 1M)     multicast sender rate
        generic tab:
            ping_dest=                   ping target (default: the --upstream port's IP)
            ping_interval= (default 1)   seconds between pings (Windows: fixed by lfping.py)
            gen_cmd=                     generic: command on every client, {port} {ip} {dest} {interval} filled in, e.g.
                "iperf3 -c {dest} -t 0 -B {ip}"
        attenuation steps:
            atten_steps=                 dB levels, e.g. 20,50: every module of --atten set to each level in turn, then
                the tests run (own CSV <csv>_atten<dB>dB.csv + summary per level); the attenuators go back to their
                starting levels at the end
            atten= (default all)         attenuators for --atten_steps, e.g. 1.1.3253,1.1.3257 (default all on the
                LANforge)
            atten_settle= (default 20)   seconds after each attenuation change before the tests start (default 20)
    """
    names = names if isinstance(names, str) else ",".join(names)
    return toolbox("suite", mgr, [names], mgr_port, **_run_options(clients, upstream, duration, options))


def http(mgr, clients="all", **options):
    """HTTP downloads from LANforge's own web server on the upstream port (L4).

        Args: mgr, clients (as run()), upstream=, duration= ...

        Every run() option works here too (listed in run()); for this suite:
        layer 4 (http, ftp, browser, video, any curl proto):
            url=                         raw L4 url, e.g. 'dl http://host/ /dev/null'
            proto= (default http)        create/run: http|https|ftp|sftp|scp|tftp|smtp ... or an L3 / multicast test:
                tcp|udp|tcp6|udp6|qos|mcast
            dir= (dl|ul)                 dl = download to client, ul = upload
            path=                        every L4 suite: path on the server (suite default: / , ftp /ftp_test.txt)
            dest=                        local file (default /dev/null)
            ftp_user= (default lanforge) FTP/SSH user on the LANforge serving the file
            ftp_passwd= (default lanforge) FTP/SSH password
            file_size=                   ftp: recreate the download file at this size, e.g. 10MB (default: keep it, or
                create a 2MB one if it is missing)
            url_rate= (default 600)      URLs per 10 minutes
            max_speed= (default 0)       bps, 0 = unlimited
            browser_url= (default www.google.com) browser: site the app opens
            video_url= (default https://test-streams.mux.dev/x36xhzz/x36xhzz.m3u8) video: stream the app plays
            media_source= (dash|smooth_streaming|hls|...) video
            media_quality= (4k|8k|1080p|720p|360p) video
            l4= ([...])                  settings of one L4 suite only (repeat per suite; wins over the common options):
                keys proto, url, dir, path, url_rate, max_speed, min_rate, timeout, ip_addr, user_agent,
                dns_cache_timeout, proxy_server, proxy_port, proxy_userpwd, proxy_auth_type, http_auth_type, ...
    """
    return run("http", mgr, clients, **options)


def ftp(mgr, clients="all", **options):
    """FTP downloads of the FTP file (made on the LANforge if missing, file_size= recreates it) (L4).

        Args: mgr, clients (as run()), upstream=, duration= ...

        Every run() option works here too (listed in run()); for this suite:
        layer 4 (http, ftp, browser, video, any curl proto):
            url=                         raw L4 url, e.g. 'dl http://host/ /dev/null'
            proto= (default http)        create/run: http|https|ftp|sftp|scp|tftp|smtp ... or an L3 / multicast test:
                tcp|udp|tcp6|udp6|qos|mcast
            dir= (dl|ul)                 dl = download to client, ul = upload
            path=                        every L4 suite: path on the server (suite default: / , ftp /ftp_test.txt)
            dest=                        local file (default /dev/null)
            ftp_user= (default lanforge) FTP/SSH user on the LANforge serving the file
            ftp_passwd= (default lanforge) FTP/SSH password
            file_size=                   ftp: recreate the download file at this size, e.g. 10MB (default: keep it, or
                create a 2MB one if it is missing)
            url_rate= (default 600)      URLs per 10 minutes
            max_speed= (default 0)       bps, 0 = unlimited
            browser_url= (default www.google.com) browser: site the app opens
            video_url= (default https://test-streams.mux.dev/x36xhzz/x36xhzz.m3u8) video: stream the app plays
            media_source= (dash|smooth_streaming|hls|...) video
            media_quality= (4k|8k|1080p|720p|360p) video
            l4= ([...])                  settings of one L4 suite only (repeat per suite; wins over the common options):
                keys proto, url, dir, path, url_rate, max_speed, min_rate, timeout, ip_addr, user_agent,
                dns_cache_timeout, proxy_server, proxy_port, proxy_userpwd, proxy_auth_type, http_auth_type, ...
    """
    return run("ftp", mgr, clients, **options)


def browser(mgr, clients="all", **options):
    """Web browsing in the Android WE-CAN app (browser_url=); Android phones only (L4).

        Args: mgr, clients (as run()), upstream=, duration= ...

        Every run() option works here too (listed in run()); for this suite:
        layer 4 (http, ftp, browser, video, any curl proto):
            url=                         raw L4 url, e.g. 'dl http://host/ /dev/null'
            proto= (default http)        create/run: http|https|ftp|sftp|scp|tftp|smtp ... or an L3 / multicast test:
                tcp|udp|tcp6|udp6|qos|mcast
            dir= (dl|ul)                 dl = download to client, ul = upload
            path=                        every L4 suite: path on the server (suite default: / , ftp /ftp_test.txt)
            dest=                        local file (default /dev/null)
            ftp_user= (default lanforge) FTP/SSH user on the LANforge serving the file
            ftp_passwd= (default lanforge) FTP/SSH password
            file_size=                   ftp: recreate the download file at this size, e.g. 10MB (default: keep it, or
                create a 2MB one if it is missing)
            url_rate= (default 600)      URLs per 10 minutes
            max_speed= (default 0)       bps, 0 = unlimited
            browser_url= (default www.google.com) browser: site the app opens
            video_url= (default https://test-streams.mux.dev/x36xhzz/x36xhzz.m3u8) video: stream the app plays
            media_source= (dash|smooth_streaming|hls|...) video
            media_quality= (4k|8k|1080p|720p|360p) video
            l4= ([...])                  settings of one L4 suite only (repeat per suite; wins over the common options):
                keys proto, url, dir, path, url_rate, max_speed, min_rate, timeout, ip_addr, user_agent,
                dns_cache_timeout, proxy_server, proxy_port, proxy_userpwd, proxy_auth_type, http_auth_type, ...
    """
    return run("browser", mgr, clients, **options)


def video(mgr, clients="all", **options):
    """Video streaming in the Android WE-CAN app (video_url=, media_quality=); Android phones only (L4).

        Args: mgr, clients (as run()), upstream=, duration= ...

        Every run() option works here too (listed in run()); for this suite:
        layer 4 (http, ftp, browser, video, any curl proto):
            url=                         raw L4 url, e.g. 'dl http://host/ /dev/null'
            proto= (default http)        create/run: http|https|ftp|sftp|scp|tftp|smtp ... or an L3 / multicast test:
                tcp|udp|tcp6|udp6|qos|mcast
            dir= (dl|ul)                 dl = download to client, ul = upload
            path=                        every L4 suite: path on the server (suite default: / , ftp /ftp_test.txt)
            dest=                        local file (default /dev/null)
            ftp_user= (default lanforge) FTP/SSH user on the LANforge serving the file
            ftp_passwd= (default lanforge) FTP/SSH password
            file_size=                   ftp: recreate the download file at this size, e.g. 10MB (default: keep it, or
                create a 2MB one if it is missing)
            url_rate= (default 600)      URLs per 10 minutes
            max_speed= (default 0)       bps, 0 = unlimited
            browser_url= (default www.google.com) browser: site the app opens
            video_url= (default https://test-streams.mux.dev/x36xhzz/x36xhzz.m3u8) video: stream the app plays
            media_source= (dash|smooth_streaming|hls|...) video
            media_quality= (4k|8k|1080p|720p|360p) video
            l4= ([...])                  settings of one L4 suite only (repeat per suite; wins over the common options):
                keys proto, url, dir, path, url_rate, max_speed, min_rate, timeout, ip_addr, user_agent,
                dns_cache_timeout, proxy_server, proxy_port, proxy_userpwd, proxy_auth_type, http_auth_type, ...
    """
    return run("video", mgr, clients, **options)


def tcp(mgr, clients="all", **options):
    """TCP both ways client <-> upstream, 10 connections per endpoint as Wi-Fi Capacity (L3).

        Args: mgr, clients (as run()), upstream=, duration= ...

        Every run() option works here too (listed in run()); for this suite:
        layer 3:
            upload= (default 1M)         side A rate, e.g. 2M; MIN-MAX = bursty, 0 = none
            download= (default 1M)       side B rate, e.g. 10M; MIN-MAX = bursty, 0 = none
            load_mode= (per_client|intended|per_cx) per_client = --upload/--download are each client's total per test,
                split over its CXs (ToS x --cx_cnt) and TCP connections (as WiFi Capacity); intended = totals for all
                clients; per_cx = every CX connection runs at the full rate
            upload_pdu= (default -1)     side A payload bytes, -1 = MTU; MIN-MAX = random size
            download_pdu= (default -1)   side B payload bytes (multicast sender too)
            multicon=                    every L3 suite: TCP connections per endpoint (suite default: 10 for tcp / tcp6,
                as WiFi Capacity; UDP runs 1)
            cx_cnt=                      every L3 suite: CXs per client per ToS value, multi-endpoint (suite default 1)
            tos=                         CX suites (tcp, udp, tcp6, udp6, qos): BE | BK | VI | VO | Voice | Video |
                number; comma list = one CX per value, e.g. --tos VO,VI,BE,BK. Suite default: none, qos = VO,VI,BE,BK
            multicast_tos=               mcast: ToS of the multicast sender and receivers, e.g. VI (first value of a
                list; default VO)
            l3= ([...])                  settings of one L3 suite only (repeat per suite; wins over the common options
                above): keys proto, tos, multiconn, multiendp, upload, download, payload_pattern, use_checksum, ttl,
                send_bad_crc_per_million, e.g. --l3 "tcp tos=VO multiconn=4 multiendp=10" --l3 "qos tos=VO,VI,BE,BK" ...
            ip_port=                     side A port, -1 = any (default; 0 for tcp with --multicon > 1)
            mcast_group= (default 224.9.9.9) multicast group
            mcast_port= (default 9999)   multicast destination port
            mcast_rate= (default 1M)     multicast sender rate
    """
    return run("tcp", mgr, clients, **options)


def udp(mgr, clients="all", **options):
    """UDP both ways client <-> upstream (L3).

        Args: mgr, clients (as run()), upstream=, duration= ...

        Every run() option works here too (listed in run()); for this suite:
        layer 3:
            upload= (default 1M)         side A rate, e.g. 2M; MIN-MAX = bursty, 0 = none
            download= (default 1M)       side B rate, e.g. 10M; MIN-MAX = bursty, 0 = none
            load_mode= (per_client|intended|per_cx) per_client = --upload/--download are each client's total per test,
                split over its CXs (ToS x --cx_cnt) and TCP connections (as WiFi Capacity); intended = totals for all
                clients; per_cx = every CX connection runs at the full rate
            upload_pdu= (default -1)     side A payload bytes, -1 = MTU; MIN-MAX = random size
            download_pdu= (default -1)   side B payload bytes (multicast sender too)
            multicon=                    every L3 suite: TCP connections per endpoint (suite default: 10 for tcp / tcp6,
                as WiFi Capacity; UDP runs 1)
            cx_cnt=                      every L3 suite: CXs per client per ToS value, multi-endpoint (suite default 1)
            tos=                         CX suites (tcp, udp, tcp6, udp6, qos): BE | BK | VI | VO | Voice | Video |
                number; comma list = one CX per value, e.g. --tos VO,VI,BE,BK. Suite default: none, qos = VO,VI,BE,BK
            multicast_tos=               mcast: ToS of the multicast sender and receivers, e.g. VI (first value of a
                list; default VO)
            l3= ([...])                  settings of one L3 suite only (repeat per suite; wins over the common options
                above): keys proto, tos, multiconn, multiendp, upload, download, payload_pattern, use_checksum, ttl,
                send_bad_crc_per_million, e.g. --l3 "tcp tos=VO multiconn=4 multiendp=10" --l3 "qos tos=VO,VI,BE,BK" ...
            ip_port=                     side A port, -1 = any (default; 0 for tcp with --multicon > 1)
            mcast_group= (default 224.9.9.9) multicast group
            mcast_port= (default 9999)   multicast destination port
            mcast_rate= (default 1M)     multicast sender rate
    """
    return run("udp", mgr, clients, **options)


def tcp6(mgr, clients="all", **options):
    """TCP over IPv6 (L3).

        Args: mgr, clients (as run()), upstream=, duration= ...

        Every run() option works here too (listed in run()); for this suite:
        layer 3:
            upload= (default 1M)         side A rate, e.g. 2M; MIN-MAX = bursty, 0 = none
            download= (default 1M)       side B rate, e.g. 10M; MIN-MAX = bursty, 0 = none
            load_mode= (per_client|intended|per_cx) per_client = --upload/--download are each client's total per test,
                split over its CXs (ToS x --cx_cnt) and TCP connections (as WiFi Capacity); intended = totals for all
                clients; per_cx = every CX connection runs at the full rate
            upload_pdu= (default -1)     side A payload bytes, -1 = MTU; MIN-MAX = random size
            download_pdu= (default -1)   side B payload bytes (multicast sender too)
            multicon=                    every L3 suite: TCP connections per endpoint (suite default: 10 for tcp / tcp6,
                as WiFi Capacity; UDP runs 1)
            cx_cnt=                      every L3 suite: CXs per client per ToS value, multi-endpoint (suite default 1)
            tos=                         CX suites (tcp, udp, tcp6, udp6, qos): BE | BK | VI | VO | Voice | Video |
                number; comma list = one CX per value, e.g. --tos VO,VI,BE,BK. Suite default: none, qos = VO,VI,BE,BK
            multicast_tos=               mcast: ToS of the multicast sender and receivers, e.g. VI (first value of a
                list; default VO)
            l3= ([...])                  settings of one L3 suite only (repeat per suite; wins over the common options
                above): keys proto, tos, multiconn, multiendp, upload, download, payload_pattern, use_checksum, ttl,
                send_bad_crc_per_million, e.g. --l3 "tcp tos=VO multiconn=4 multiendp=10" --l3 "qos tos=VO,VI,BE,BK" ...
            ip_port=                     side A port, -1 = any (default; 0 for tcp with --multicon > 1)
            mcast_group= (default 224.9.9.9) multicast group
            mcast_port= (default 9999)   multicast destination port
            mcast_rate= (default 1M)     multicast sender rate
    """
    return run("tcp6", mgr, clients, **options)


def udp6(mgr, clients="all", **options):
    """UDP over IPv6 (L3).

        Args: mgr, clients (as run()), upstream=, duration= ...

        Every run() option works here too (listed in run()); for this suite:
        layer 3:
            upload= (default 1M)         side A rate, e.g. 2M; MIN-MAX = bursty, 0 = none
            download= (default 1M)       side B rate, e.g. 10M; MIN-MAX = bursty, 0 = none
            load_mode= (per_client|intended|per_cx) per_client = --upload/--download are each client's total per test,
                split over its CXs (ToS x --cx_cnt) and TCP connections (as WiFi Capacity); intended = totals for all
                clients; per_cx = every CX connection runs at the full rate
            upload_pdu= (default -1)     side A payload bytes, -1 = MTU; MIN-MAX = random size
            download_pdu= (default -1)   side B payload bytes (multicast sender too)
            multicon=                    every L3 suite: TCP connections per endpoint (suite default: 10 for tcp / tcp6,
                as WiFi Capacity; UDP runs 1)
            cx_cnt=                      every L3 suite: CXs per client per ToS value, multi-endpoint (suite default 1)
            tos=                         CX suites (tcp, udp, tcp6, udp6, qos): BE | BK | VI | VO | Voice | Video |
                number; comma list = one CX per value, e.g. --tos VO,VI,BE,BK. Suite default: none, qos = VO,VI,BE,BK
            multicast_tos=               mcast: ToS of the multicast sender and receivers, e.g. VI (first value of a
                list; default VO)
            l3= ([...])                  settings of one L3 suite only (repeat per suite; wins over the common options
                above): keys proto, tos, multiconn, multiendp, upload, download, payload_pattern, use_checksum, ttl,
                send_bad_crc_per_million, e.g. --l3 "tcp tos=VO multiconn=4 multiendp=10" --l3 "qos tos=VO,VI,BE,BK" ...
            ip_port=                     side A port, -1 = any (default; 0 for tcp with --multicon > 1)
            mcast_group= (default 224.9.9.9) multicast group
            mcast_port= (default 9999)   multicast destination port
            mcast_rate= (default 1M)     multicast sender rate
    """
    return run("udp6", mgr, clients, **options)


def qos(mgr, clients="all", **options):
    """UDP with one CX per access category VO / VI / BE / BK per client (L3).

        Args: mgr, clients (as run()), upstream=, duration= ...

        Every run() option works here too (listed in run()); for this suite:
        layer 3:
            upload= (default 1M)         side A rate, e.g. 2M; MIN-MAX = bursty, 0 = none
            download= (default 1M)       side B rate, e.g. 10M; MIN-MAX = bursty, 0 = none
            load_mode= (per_client|intended|per_cx) per_client = --upload/--download are each client's total per test,
                split over its CXs (ToS x --cx_cnt) and TCP connections (as WiFi Capacity); intended = totals for all
                clients; per_cx = every CX connection runs at the full rate
            upload_pdu= (default -1)     side A payload bytes, -1 = MTU; MIN-MAX = random size
            download_pdu= (default -1)   side B payload bytes (multicast sender too)
            multicon=                    every L3 suite: TCP connections per endpoint (suite default: 10 for tcp / tcp6,
                as WiFi Capacity; UDP runs 1)
            cx_cnt=                      every L3 suite: CXs per client per ToS value, multi-endpoint (suite default 1)
            tos=                         CX suites (tcp, udp, tcp6, udp6, qos): BE | BK | VI | VO | Voice | Video |
                number; comma list = one CX per value, e.g. --tos VO,VI,BE,BK. Suite default: none, qos = VO,VI,BE,BK
            multicast_tos=               mcast: ToS of the multicast sender and receivers, e.g. VI (first value of a
                list; default VO)
            l3= ([...])                  settings of one L3 suite only (repeat per suite; wins over the common options
                above): keys proto, tos, multiconn, multiendp, upload, download, payload_pattern, use_checksum, ttl,
                send_bad_crc_per_million, e.g. --l3 "tcp tos=VO multiconn=4 multiendp=10" --l3 "qos tos=VO,VI,BE,BK" ...
            ip_port=                     side A port, -1 = any (default; 0 for tcp with --multicon > 1)
            mcast_group= (default 224.9.9.9) multicast group
            mcast_port= (default 9999)   multicast destination port
            mcast_rate= (default 1M)     multicast sender rate
    """
    return run("qos", mgr, clients, **options)


def mcast(mgr, clients="all", **options):
    """Multicast: one sender on the upstream, a receiver on every client (L3).

        Args: mgr, clients (as run()), upstream=, duration= ...

        Every run() option works here too (listed in run()); for this suite:
        layer 3:
            upload= (default 1M)         side A rate, e.g. 2M; MIN-MAX = bursty, 0 = none
            download= (default 1M)       side B rate, e.g. 10M; MIN-MAX = bursty, 0 = none
            load_mode= (per_client|intended|per_cx) per_client = --upload/--download are each client's total per test,
                split over its CXs (ToS x --cx_cnt) and TCP connections (as WiFi Capacity); intended = totals for all
                clients; per_cx = every CX connection runs at the full rate
            upload_pdu= (default -1)     side A payload bytes, -1 = MTU; MIN-MAX = random size
            download_pdu= (default -1)   side B payload bytes (multicast sender too)
            multicon=                    every L3 suite: TCP connections per endpoint (suite default: 10 for tcp / tcp6,
                as WiFi Capacity; UDP runs 1)
            cx_cnt=                      every L3 suite: CXs per client per ToS value, multi-endpoint (suite default 1)
            tos=                         CX suites (tcp, udp, tcp6, udp6, qos): BE | BK | VI | VO | Voice | Video |
                number; comma list = one CX per value, e.g. --tos VO,VI,BE,BK. Suite default: none, qos = VO,VI,BE,BK
            multicast_tos=               mcast: ToS of the multicast sender and receivers, e.g. VI (first value of a
                list; default VO)
            l3= ([...])                  settings of one L3 suite only (repeat per suite; wins over the common options
                above): keys proto, tos, multiconn, multiendp, upload, download, payload_pattern, use_checksum, ttl,
                send_bad_crc_per_million, e.g. --l3 "tcp tos=VO multiconn=4 multiendp=10" --l3 "qos tos=VO,VI,BE,BK" ...
            ip_port=                     side A port, -1 = any (default; 0 for tcp with --multicon > 1)
            mcast_group= (default 224.9.9.9) multicast group
            mcast_port= (default 9999)   multicast destination port
            mcast_rate= (default 1M)     multicast sender rate
    """
    return run("mcast", mgr, clients, **options)


def ping(mgr, clients="all", **options):
    """Ping from every client to the upstream (or ping_dest=), per-OS ping command (Generic).

        Args: mgr, clients (as run()), upstream=, duration= ...

        Every run() option works here too (listed in run()); for this suite:
        generic tab:
            ping_dest=                   ping target (default: the --upstream port's IP)
            ping_interval= (default 1)   seconds between pings (Windows: fixed by lfping.py)
            gen_cmd=                     generic: command on every client, {port} {ip} {dest} {interval} filled in, e.g.
                "iperf3 -c {dest} -t 0 -B {ip}"
    """
    return run("ping", mgr, clients, **options)


def generic(mgr, clients="all", **options):
    """Any command on every client (gen_cmd=, with {port} {ip} {dest} {interval}) (Generic).

        Args: mgr, clients (as run()), upstream=, duration= ...

        Every run() option works here too (listed in run()); for this suite:
        generic tab:
            ping_dest=                   ping target (default: the --upstream port's IP)
            ping_interval= (default 1)   seconds between pings (Windows: fixed by lfping.py)
            gen_cmd=                     generic: command on every client, {port} {ip} {dest} {interval} filled in, e.g.
                "iperf3 -c {dest} -t 0 -B {ip}"
    """
    return run("generic", mgr, clients, **options)


def port_reset(mgr, clients="all", **options):
    """Resets every client's Wi-Fi (reset_count=, reset_interval=) and times how it comes back with an IP.

        Args: mgr, clients (as run()), upstream=, duration= ...

        Every run() option works here too (listed in run()); for this suite:
        port reset:
            reset_count= (default 5)     resets per client (default 5)
            reset_interval= (default 10) seconds to wait before each reset (default 10)
            reset_timeout= (default 60)  seconds a client has to come back up with an IP after a reset (default 60)
            reset_clients=               reset only these of the port_reset clients (--device_list words: virtual,
                android, 1.1.sta0000, ...); default all of them
    """
    return run("port_reset", mgr, clients, **options)


# ---- roaming: the suites while the clients move ----

def roam_robot(mgr, robot_ip, waypoints, tests="ftp", clients="all", upstream=None, mgr_port=8080, **options):
    """The suites while the robot drives the clients round `waypoints` (names it knows, or "x:y[:theta]"; a list
    or a comma list), turning to rotations= at each, dwell= s there, ending on its dock= (lf_l3_l4_toolbox.py roam
    robot). Results as run(), plus "roam_summary" / "roams" / "positions" rows; report.html has the robot section
    (the path and every disconnect / BSSID change on the floor plan of floorplan_json=).

        Options of `roam robot` (keyword = option without dashes):
            cycles= (default 1)          times round the waypoints, e.g. --waypoints 1,2,3 --cycles 2 = 1>2>3>1>2>3>1
                (default 1)
            max_wait_time= (default 60)  maximum seconds to wait for arrival on each robot move, including the dock
            floorplan_json=              JSON with the floor plan image and its points (name, x / y as fractions of the
                image, robot_pose x / y in metres), as candela-assist writes coordinates.json: the robot report draws
                the path and the disconnect / BSSID-change markers on that plan
            rotations=                   headings in degrees to turn to at every waypoint, --dwell s at each, e.g.
                0,90,180,270 (as lf_ftp.py --rotation); results per waypoint@angle in <stem>_positions.csv
            dock= (default DockingStation) the robot's charging dock (a saved point): every run ends there, also after
                an error / Ctrl+C (default DockingStation)
            dwell= (default 15)          seconds to stay after each leg / waypoint (default 15)
            settle= (default 10s)        wait at the start position before traffic starts
            max_roam_time= (default 5)   FAIL if a roam takes longer, s (default 5)
            min_roams=                   roams every client must make per sweep (attenuators default: legs of
                --roam_path, robot default: 0)

        Plus every run() option (traffic, clients, groups and profiles, ...; listed in run()).
    """
    return toolbox(["roam", "robot"], mgr, (), mgr_port, robot_ip=robot_ip,
                   waypoints=waypoints if isinstance(waypoints, str) else ",".join(map(str, waypoints)),
                   tests=tests if isinstance(tests, str) else ",".join(tests),
                   **_run_options(clients, upstream, None, options))


def roam_attenuators(mgr, hops, tests="udp", clients="all", upstream=None, mgr_port=8080, **options):
    """The suites while attenuators move the clients hop to hop: hops = ["hop1=1.1.3253:0-1", "hop2=1.1.3264"]
    (name = attenuators[:modules]), roam_path=, cycles=, min= / max= dB, step_db= ... (lf_l3_l4_toolbox.py roam
    attenuators). Results as run(), plus "roam_summary" / "roams" rows.

        Options of `roam attenuators` (keyword = option without dashes):
            roam_path=                   hops to roam to in turn (first = start), default one cycle in --hop order back
                to the first: hop1,hop2,..,hopN,hop1 (2 hops: hop1,hop2,hop1)
            cycles= (default 1)          times round the roam path, e.g. 3 = hop1>hop2>hop3>hop1 three times (default 1)
            min_db= (default 0.0)        attenuation in dB for the destination hop (default 0)
            max_db= (default 95.0)       attenuation in dB for every other hop (default 95)
            step_db= (default 5)         attenuation change per step, dB (default 5)
            step_up_db=                  dB added per step to a hop going far (default --step_db)
            step_down_db=                dB taken per step from the hop coming near (default --step_db)
            step_time= (default 1)       seconds between steps (default 1)
            dwell= (default 15)          seconds to stay after each leg / waypoint (default 15)
            settle= (default 10s)        wait at the start position before traffic starts
            max_roam_time= (default 5)   FAIL if a roam takes longer, s (default 5)
            min_roams=                   roams every client must make per sweep (attenuators default: legs of
                --roam_path, robot default: 0)

        Plus every run() option (traffic, clients, groups and profiles, ...; listed in run()).
    """
    return toolbox(["roam", "attenuators"], mgr, (), mgr_port, hop=list(hops),
                   tests=tests if isinstance(tests, str) else ",".join(tests),
                   **_run_options(clients, upstream, None, options))


# ---- clients: what is there, and putting them on a network ----

def clients(mgr, device_list="all", mgr_port=8080):
    """The Wi-Fi clients `device_list` selects (all | virtual | real | OS | SSID | resource | ports ...), as dicts:
    kind, os, eid, port, name, ssid, ap (BSSID), ip ... (lf_create_station.list_clients)."""
    lf = tb.Realm(mgr, mgr_port)
    return cs.select_clients(cs.list_clients(lf), device_list)


def radios(mgr, mgr_port=8080):
    """The LANforge's radios with their station slots: radio, driver, caps, max, used, free."""
    return cs.list_radios(tb.Realm(mgr, mgr_port))


def create_stations(mgr, mgr_port=8080, **options):
    """New virtual stations on auto-picked radios: num=, radio=, ssid= / security= / passwd= ... (lf_create_station.py
    create).

        Options of `lf_create_station.py create` (keyword = option without dashes):
        general:
            num= (default 0)             total new virtual stations, or max to fill every currently free slot
            radio= (default auto)        auto (default: dynamically use all radios by free capacity), resources (1.2),
                or exact radios (1.1.wiphy0)
            prefix= (default sta)        station name prefix (default sta) -> <prefix>NNNN
            start= (default auto)        station numbering (default auto: choose the first unused number); or a lowest
                number
            mode= (default 0)            add_sta mode: 0 auto, 1 a, 2 b, 3 g, 5 abgn, 8 abgnAC, 12 abgnAX, 13 bgnAX ...
            pre_cleanup= (True)          remove existing virtual stations and their traffic on the selected radios
                before creating
            yes= (True)                  accept the radio plan automatically (default)
            confirm= (True)              ask before accepting the radio plan
            ssid=                        network name (case-sensitive)
            security= (open|owe|owe_advanced|psk|psk2|psk3|...) same value for every client kind; *_enterprise uses the
                options below
            passwd= (default [BLANK])    passphrase (personal) or EAP password (enterprise)
            bssid=                       join only this AP radio (BSSID, e.g. the DUT's 5 GHz radio); default any AP of
                --ssid. Android cannot lock it: checked after connect
            bgscan=                      background scan while connected, for virtual stations and Linux laptops
                (wpa_supplicant bgscan): default "learn:30:-65:300" = scan every 30 s below -65 dBm, every 300 s above
                (learn also remembers the channels it saw), so clients roam / band-steer on their own; also e.g. ...
            server_ip=                   LANforge IP the Android WE-CAN app reports to, reachable from the phones'
                network (default: the --upstream port's IP, else --mgr)
        enterprise / advanced:
            eap_method=                  EAP method: TTLS | PEAP | TLS | ... (EAP- prefix optional)
            eap_identity=                EAP identity / user name
            key_mgmt=                    key management, e.g. WPA-EAP, WPA-EAP-SHA256, SAE, FT-EAP
            pairwise=                    pairwise (and group) cipher, e.g. CCMP, GCMP-256
            anonymous_identity=          outer anonymous identity (TTLS/PEAP)
            phase1=                      phase1 (outer) options, e.g. peapver=0
            phase2=                      phase2 (inner) auth, e.g. auth=MSCHAPV2
            ca_cert=                     CA certificate path on the client
            private_key=                 private key path on the client (TLS)
            client_cert=                 client certificate path on the client (TLS)
            pk_passwd=                   private key password (TLS)
            pac_file=                    PAC file path (EAP-FAST)
            ieee80211w= (default 1)      0 disabled, 1 optional, 2 required
            ieee80211u= (True)           enable 802.11u (Interworking)
            enable_pkc= (True)           enable PMKSA / opportunistic key caching
            bss_transition= (True)       enable BSS transition (802.11v)
            power_save= (True)           enable power save
            disable_ofdma= (True)        disable OFDMA
            roam_ft_ds= (True)           roam with FT over DS (802.11r)
    """
    return stations("create", mgr, mgr_port, **options)


def connect(mgr, device_list="", mgr_port=8080, **options):
    """Put clients -- real and virtual alike -- on a network: ssid= / security= / passwd= (enterprise options too),
    or each group_name= group on its profile_name= profile (lf_create_station.py connect).

        Options of `lf_create_station.py connect` (keyword = option without dashes):
        general:
            ssid=                        network name (case-sensitive)
            security= (open|owe|owe_advanced|psk|psk2|psk3|...) same value for every client kind; *_enterprise uses the
                options below
            passwd= (default [BLANK])    passphrase (personal) or EAP password (enterprise)
            bssid=                       join only this AP radio (BSSID, e.g. the DUT's 5 GHz radio); default any AP of
                --ssid. Android cannot lock it: checked after connect
            bgscan=                      background scan while connected, for virtual stations and Linux laptops
                (wpa_supplicant bgscan): default "learn:30:-65:300" = scan every 30 s below -65 dBm, every 300 s above
                (learn also remembers the channels it saw), so clients roam / band-steer on their own; also e.g. ...
            server_ip=                   LANforge IP the Android WE-CAN app reports to, reachable from the phones'
                network (default: the --upstream port's IP, else --mgr)
            timeout= (default 120)       seconds to wait for IPs
            yes= (True)                  accept the radio plan of a group's new stations automatically (default)
            confirm= (True)              ask before accepting the radio plan of a group's new stations
        enterprise / advanced:
            eap_method=                  EAP method: TTLS | PEAP | TLS | ... (EAP- prefix optional)
            eap_identity=                EAP identity / user name
            key_mgmt=                    key management, e.g. WPA-EAP, WPA-EAP-SHA256, SAE, FT-EAP
            pairwise=                    pairwise (and group) cipher, e.g. CCMP, GCMP-256
            anonymous_identity=          outer anonymous identity (TTLS/PEAP)
            phase1=                      phase1 (outer) options, e.g. peapver=0
            phase2=                      phase2 (inner) auth, e.g. auth=MSCHAPV2
            ca_cert=                     CA certificate path on the client
            private_key=                 private key path on the client (TLS)
            client_cert=                 client certificate path on the client (TLS)
            pk_passwd=                   private key password (TLS)
            pac_file=                    PAC file path (EAP-FAST)
            ieee80211w= (default 1)      0 disabled, 1 optional, 2 required
            ieee80211u= (True)           enable 802.11u (Interworking)
            enable_pkc= (True)           enable PMKSA / opportunistic key caching
            bss_transition= (True)       enable BSS transition (802.11v)
            power_save= (True)           enable power save
            disable_ofdma= (True)        disable OFDMA
            roam_ft_ds= (True)           roam with FT over DS (802.11r)
        groups and profiles:
            group_file=                  groups CSV: one column per group, one member per cell (DeviceConfig's
                --file_name works, name with or without .csv); default toolbox/toolbox_groups.csv
            profile_file=                profiles CSV: one row per profile, columns
                profile,ssid,security,passwd,bssid,mode,... (DeviceConfig's py-scripts/profile.csv works); default
                toolbox/toolbox_profiles.csv
            group= ([...])               define a group here (repeat): members = any --device_list items,
                +N[@radio|resource] = N new virtual stations, e.g. 'g5=1.1.sta0000,android,+4@1.2'
            profile= ([...])             define a profile here (repeat): ssid= security= passwd= bssid= mode= and any
                enterprise option, e.g. "dut5g ssid=lab security=wpa2 passwd=secret bssid=2e:b7:7c:e1:bc:4b"
            group_name=                  groups to use, comma list, e.g. g5,g2
            profile_name=                profile of each --group_name group, same order (one = every group; none = the
                groups' clients are used as they are)
            use_bssid=                   also use the profile's / DUT's BSSID: lock the clients to that AP radio and
                check it after connecting; alone = every group, or a comma list of groups. Default: the BSSID is stored
                but not used (clients join any AP of the SSID)
    """
    return stations("connect", mgr, mgr_port, **dict({"device_list": device_list} if device_list else {}, **options))


def disconnect(mgr, device_list, mgr_port=8080):
    """Take clients off their network.

        Options of `lf_create_station.py disconnect` (keyword = option without dashes):
    """
    return stations("disconnect", mgr, mgr_port, device_list=device_list)


def delete(mgr, device_list, cx=False, mgr_port=8080):
    """Delete virtual stations (real clients are never deleted); cx=True also removes the traffic on them.

        Options of `lf_create_station.py delete` (keyword = option without dashes):
        general:
            cx= (True)                   also stop and delete every CX / endpoint on those stations (L3, multicast, L4,
                Generic)
    """
    return stations("delete", mgr, mgr_port, device_list=device_list, cx=cx)


# ---- groups and profiles ----

def groups(mgr, mgr_port=8080, **options):
    """List groups and the clients they match now; group=[...] + save=True stores, pick= / delete= ... (groups).

        Options of `lf_create_station.py groups` (keyword = option without dashes):
        general:
            create= (True)               show every client on the system numbered, ask a group name (next free gN
                suggested) and the numbers; prints the inline --group options, saves on --save or 'y'
            pick= ([...])                same without questions (repeat), e.g. g1=1,3-5 g2=android,+4@1.2
            save= (True)                 write the groups / inline --group / --profile to the files
            delete=                      comma list of groups to remove from the file
        groups and profiles:
            group_file=                  groups CSV: one column per group, one member per cell (DeviceConfig's
                --file_name works, name with or without .csv); default toolbox/toolbox_groups.csv
            profile_file=                profiles CSV: one row per profile, columns
                profile,ssid,security,passwd,bssid,mode,... (DeviceConfig's py-scripts/profile.csv works); default
                toolbox/toolbox_profiles.csv
            group= ([...])               define a group here (repeat): members = any --device_list items,
                +N[@radio|resource] = N new virtual stations, e.g. 'g5=1.1.sta0000,android,+4@1.2'
            profile= ([...])             define a profile here (repeat): ssid= security= passwd= bssid= mode= and any
                enterprise option, e.g. "dut5g ssid=lab security=wpa2 passwd=secret bssid=2e:b7:7c:e1:bc:4b"
            group_name=                  groups to use, comma list, e.g. g5,g2
            profile_name=                profile of each --group_name group, same order (one = every group; none = the
                groups' clients are used as they are)
            use_bssid=                   also use the profile's / DUT's BSSID: lock the clients to that AP radio and
                check it after connecting; alone = every group, or a comma list of groups. Default: the BSSID is stored
                but not used (clients join any AP of the SSID)
    """
    return stations("groups", mgr, mgr_port, **options)


def profiles(mgr, mgr_port=8080, **options):
    """List network profiles; profile=["name ssid=... security=... passwd=..."] + save=True stores (profiles).

        Options of `lf_create_station.py profiles` (keyword = option without dashes):
        general:
            save= (True)                 write the inline --group / --profile into the files
            delete=                      comma list of profiles to remove from the file
        groups and profiles:
            group_file=                  groups CSV: one column per group, one member per cell (DeviceConfig's
                --file_name works, name with or without .csv); default toolbox/toolbox_groups.csv
            profile_file=                profiles CSV: one row per profile, columns
                profile,ssid,security,passwd,bssid,mode,... (DeviceConfig's py-scripts/profile.csv works); default
                toolbox/toolbox_profiles.csv
            group= ([...])               define a group here (repeat): members = any --device_list items,
                +N[@radio|resource] = N new virtual stations, e.g. 'g5=1.1.sta0000,android,+4@1.2'
            profile= ([...])             define a profile here (repeat): ssid= security= passwd= bssid= mode= and any
                enterprise option, e.g. "dut5g ssid=lab security=wpa2 passwd=secret bssid=2e:b7:7c:e1:bc:4b"
            group_name=                  groups to use, comma list, e.g. g5,g2
            profile_name=                profile of each --group_name group, same order (one = every group; none = the
                groups' clients are used as they are)
            use_bssid=                   also use the profile's / DUT's BSSID: lock the clients to that AP radio and
                check it after connecting; alone = every group, or a comma list of groups. Default: the BSSID is stored
                but not used (clients join any AP of the SSID)
    """
    return stations("profiles", mgr, mgr_port, **options)


def dut(mgr, mgr_port=8080, **options):
    """A DUT network as a profile: dut_name= ssid= passwd= security= [bssid=], lanforge=True adds it to
    LANforge's DUT database, list=True lists them (dut).

        Options of `lf_create_station.py dut` (keyword = option without dashes):
        general:
            dut_name=                    DUT name, e.g. AP1
            ssid=                        the DUT's SSID
            passwd=                      its password (not needed for open / owe)
            security= (open|owe|owe_advanced|psk|psk2|psk3|...) its encryption
            bssid=                       the radio's BSSID (optional: clients then join only that radio)
            ssid_idx= (default 0)        SSID slot of the DUT, 0-7 (one per band / SSID); profile name <DUT> for 0,
                <DUT>-<slot> otherwise
            as_profile=                  profile name instead of <DUT>[-<slot>]
            lanforge= (True)             also add / update the DUT in LANforge's DUT database (add_dut + add_dut_ssid)
            list= (True)                 list the DUT profiles
        groups and profiles:
            group_file=                  groups CSV: one column per group, one member per cell (DeviceConfig's
                --file_name works, name with or without .csv); default toolbox/toolbox_groups.csv
            profile_file=                profiles CSV: one row per profile, columns
                profile,ssid,security,passwd,bssid,mode,... (DeviceConfig's py-scripts/profile.csv works); default
                toolbox/toolbox_profiles.csv
            group= ([...])               define a group here (repeat): members = any --device_list items,
                +N[@radio|resource] = N new virtual stations, e.g. 'g5=1.1.sta0000,android,+4@1.2'
            profile= ([...])             define a profile here (repeat): ssid= security= passwd= bssid= mode= and any
                enterprise option, e.g. "dut5g ssid=lab security=wpa2 passwd=secret bssid=2e:b7:7c:e1:bc:4b"
            group_name=                  groups to use, comma list, e.g. g5,g2
            profile_name=                profile of each --group_name group, same order (one = every group; none = the
                groups' clients are used as they are)
            use_bssid=                   also use the profile's / DUT's BSSID: lock the clients to that AP radio and
                check it after connecting; alone = every group, or a comma list of groups. Default: the BSSID is stored
                but not used (clients join any AP of the SSID)
    """
    return stations("dut", mgr, mgr_port, **options)


# ---- lab setup: radios, virtual APs, VLANs, WiFi capture (as the webGUI) ----

def set_radio(mgr, radio, mgr_port=8080, **options):
    """Configure radios: channel, antennas (NSS), tx power, country, mode (set_radio).

        Options of `lf_create_station.py set_radio` (keyword = option without dashes):
        general:
            radio=                       radio EID(s), comma separated, e.g. 1.1.wiphy0,1.2.wiphy1
            channel=                     channel number (6, 36, 149), 6 GHz with e (37e), or AUTO
            antenna= (1x1|2x2|3x3|4x4|8x8|all) antennas / spatial streams in use (all = every one)
            txpower=                     tx power in dBm, or DEFAULT
            country=                     country code number (e.g. 840 = US); default: keep the radio's
            radio_mode= (a|a7|aAX|abg|abgn|abgn7|abgnAC|...) 802.11 mode the radio allows
    """
    return stations("set_radio", mgr, mgr_port, radio=radio, **options)


def vap(mgr, mgr_port=8080, **options):
    """Create virtual APs on radios (radio=, ssid=, num= ...), or delete= them (vap).

        Options of `lf_create_station.py vap` (keyword = option without dashes):
        general:
            radio=                       radio EID(s), comma separated, e.g. 1.1.wiphy0,1.2.wiphy1 (VAPs on each)
            num= (default 1)             VAPs per radio (default 1)
            ssid=                        SSID the VAPs broadcast
            security= (open|wep|wpa|wpa2|wpa3) default open
            passwd= (default [BLANK])    passphrase (not for open)
            channel=                     channel number (6, 36, 149), 6 GHz with e (37e), or AUTO; sets the radio first
                (default: keep the radio's)
            bandwidth= (20|40|80|160|320) channel width in MHz (default: the radio's widest)
            radio_mode= (a|a7|aAX|abg|abgn|abgn7|abgnAC|...) 802.11 mode of the VAP
            prefix= (default vap)        name prefix (default vap) -> vapNNNN
            start= (default auto)        numbering: auto (first unused) or a number
            delete=                      delete these VAPs instead, e.g. 1.1.vap0000,1.1.vap0001
            ip=                          static IP of the first port; the next ports count up from it
            netmask=                     static netmask (default 255.255.255.0)
            gateway=                     static gateway
    """
    return stations("vap", mgr, mgr_port, **options)


def vlan(mgr, mgr_port=8080, **options):
    """Create 802.1Q VLANs on a port (port=, vid=, dhcp= / ip= ...), or delete= them (vlan).

        Options of `lf_create_station.py vlan` (keyword = option without dashes):
        general:
            port=                        parent port, e.g. 1.1.eth1
            vid=                         VLAN IDs, comma separated, e.g. 10,20 -> 1.1.eth1.10, 1.1.eth1.20
            delete=                      delete these VLANs instead, e.g. 1.1.eth1.10
            ip=                          static IP of the first port; the next ports count up from it
            netmask=                     static netmask (default 255.255.255.0)
            gateway=                     static gateway
            dhcp= (True)                 use DHCP instead of a static IP
    """
    return stations("vlan", mgr, mgr_port, **options)


def sniff(mgr, radio, channel, mgr_port=8080, **options):
    """Capture WiFi frames on a radio for duration= s into a pcap on the LANforge (+ local_outfile=) (sniff).

        Options of `lf_create_station.py sniff` (keyword = option without dashes):
        general:
            radio=                       radio EID, e.g. 1.1.wiphy3
            channel=                     channel number (6, 36), 6 GHz with e (37e)
            bandwidth= (20|40|80|160|320) capture width in MHz (default 20)
            center_freq=                 center MHz for 40+ MHz (default: the standard channel block)
            duration= (default 60)       seconds (default 60)
            monitor_name= (default moni0) monitor port name (default moni0)
            outfile= (default /home/lanforge/capture.pcap) pcap path on the LANforge resource
            local_outfile=               also copy the pcap here (SFTP)
            filter=                      capture filter, e.g. "type mgt subtype beacon"
            snaplen=                     bytes kept per frame (default all)
            sniff_using= (default dumpcap) dumpcap (default) | tshark, comma list with mate_terminal / mate_xterm /
                mate_kill_dumpcap
            keep_monitor= (True)         leave the monitor port after the capture
            no_ssh= (True)               skip the SSH iw step (20 MHz on the radio's channel only; no --local_outfile)
            ssh_host=                    resource to SSH to (default: the radio's resource IP)
            ssh_user= (default lanforge)
            ssh_passwd= (default lanforge)
            ssh_port= (default 22)
    """
    return stations("sniff", mgr, mgr_port, radio=radio, channel=channel, **options)


__all__ = (["run", "suites", "toolbox", "stations", "command_line", "argv_for", "read_summary", "roam_robot",
            "roam_attenuators", "clients", "radios", "create_stations", "connect", "disconnect", "delete", "groups",
            "profiles", "dut"] + sorted(suites()))


def main():
    p = argparse.ArgumentParser(prog="lf_l3_l4_suites.py", description="The L3/L4 toolbox as Python calls",
                                formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    p.add_argument("--list", action="store_true", help="print the suites by layer")
    if p.parse_args().list:
        for suite, layer in suites().items():
            print("%-11s %s" % (suite, layer))
    else:
        p.print_help()


if __name__ == "__main__":
    main()
